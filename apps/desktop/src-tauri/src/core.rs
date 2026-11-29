use std::{
    io::{self, BufRead, BufReader, Read, Write},
    net::{Ipv4Addr, SocketAddr, TcpStream},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        Arc, Mutex,
        mpsc::{self, Receiver, Sender, TryRecvError},
    },
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};

use crate::windows_process::{Handle, session_token, spawn_owned};
use tauri::utils::config::parse::parse_json_value;

const STARTUP: Duration = Duration::from_secs(10);
const HEALTH: Duration = Duration::from_secs(2);
const SHUTDOWN: Duration = Duration::from_secs(25);
const MAX_HANDSHAKE: u64 = 256;
const MAX_RESPONSE: usize = 64 * 1024;

pub struct Supervisor {
    state: Arc<Mutex<&'static str>>,
    stop: Sender<()>,
    worker: Mutex<Option<JoinHandle<()>>>,
}

impl Supervisor {
    pub fn start(project: PathBuf) -> io::Result<Self> {
        let state = Arc::new(Mutex::new("STARTING"));
        let (stop, signal) = mpsc::channel();
        let shared = state.clone();
        let worker = thread::Builder::new()
            .name("core-supervisor".into())
            .spawn(move || supervise(&project, &shared, &signal))?;
        Ok(Self { state, stop, worker: Mutex::new(Some(worker)) })
    }

    pub fn state(&self) -> &'static str {
        *self.state.lock().unwrap_or_else(|error| error.into_inner())
    }

    pub fn close(&self) {
        let _ = self.stop.send(());
        let worker = self.worker.lock().unwrap_or_else(|error| error.into_inner()).take();
        if let Some(worker) = worker {
            let _ = worker.join();
        }
    }
}

fn update(state: &Mutex<&'static str>, value: &'static str) {
    *state.lock().unwrap_or_else(|error| error.into_inner()) = value;
}

fn stop_requested(signal: &Receiver<()>) -> bool {
    signal.try_recv() != Err(TryRecvError::Empty)
}

fn supervise(project: &Path, state: &Mutex<&'static str>, signal: &Receiver<()>) {
    for _ in 0..=2 {
        if stop_requested(signal) {
            update(state, "STOPPED");
            return;
        }
        update(state, "STARTING");
        match Core::start(project) {
            Ok(mut core) => {
                let outcome = core.run(state, signal);
                if outcome.is_ok() {
                    update(state, "STOPPING");
                }
                core.close();
                match outcome {
                    Ok(()) => {
                        update(state, "STOPPED");
                        return;
                    }
                    Err(code) => eprintln!("core event={code}"),
                }
            }
            Err(error) => eprintln!("core event=start_failed kind={:?} os={:?}", error.kind(), error.raw_os_error()),
        }
        update(state, "FAILED");
        if signal.recv_timeout(Duration::from_millis(500)) != Err(mpsc::RecvTimeoutError::Timeout) {
            update(state, "STOPPED");
            return;
        }
    }
}

struct Core {
    child: Child,
    _job: Handle,
    token: String,
    handshake: Receiver<io::Result<u16>>,
}

impl Core {
    fn start(project: &Path) -> io::Result<Self> {
        let python = project.join(".venv-i1-core/Scripts/python.exe");
        let script = project.join("services/core/prts_core.py");
        let temp = project.join("data/i1/core-tmp");
        for input in [&python, &script] {
            if !input.is_file() || input.is_symlink() {
                return Err(io::Error::other("Core runtime is missing"));
            }
        }
        std::fs::create_dir_all(&temp)?;
        let token = session_token()?;
        let mut command = Command::new(python);
        command
            .current_dir(project.join("services/core"))
            .args(["-I", "-B", "-u"])
            .arg(script)
            .arg("--postgres")
            .env_clear()
            .envs(std::env::vars_os().filter(|(key, _)| key.eq_ignore_ascii_case("SystemRoot")))
            .env("TEMP", &temp)
            .env("TMP", &temp)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        let (child, job) = spawn_owned(&mut command)?;
        let (reply, handshake) = mpsc::channel();
        let mut core = Self { child, _job: job, token, handshake };
        if let Err(error) = writeln!(core.child.stdin.as_mut().expect("piped stdin"), "{}", core.token) {
            core.close();
            return Err(error);
        }
        let stdout = core.child.stdout.take().expect("piped stdout");
        thread::spawn(move || {
            let _ = reply.send(read_handshake(stdout));
        });
        Ok(core)
    }

    fn run(&mut self, state: &Mutex<&'static str>, signal: &Receiver<()>) -> Result<(), &'static str> {
        let start = Instant::now();
        let port = loop {
            if stop_requested(signal) {
                return Ok(());
            }
            if self.exited() {
                if let Ok(Some(status)) = self.child.try_wait() {
                    eprintln!("core event=early_exit status={:?}", status.code());
                }
                return Err("startup_exit");
            }
            if start.elapsed() >= STARTUP {
                return Err("startup_timeout");
            }
            match self.handshake.recv_timeout(Duration::from_millis(100)) {
                Ok(Ok(port)) => break port,
                Err(mpsc::RecvTimeoutError::Timeout) => {}
                _ => return Err("handshake_rejected"),
            }
        };
        let mut misses = 0;
        loop {
            if self.exited() {
                return Err("unexpected_exit");
            }
            match request_health(port, &self.token) {
                Ok(status) => {
                    misses = 0;
                    update(state, status);
                }
                Err(error) => {
                    misses += 1;
                    update(state, "DEGRADED");
                    if misses >= 2 {
                        eprintln!("core event=health_failed kind={:?} os={:?}", error.kind(), error.raw_os_error());
                        return Err("health_timeout_or_invalid");
                    }
                }
            }
            if signal.recv_timeout(Duration::from_secs(1)) != Err(mpsc::RecvTimeoutError::Timeout) {
                return Ok(());
            }
        }
    }

    fn exited(&mut self) -> bool {
        !matches!(self.child.try_wait(), Ok(None))
    }

    fn close(&mut self) {
        drop(self.child.stdin.take());
        let start = Instant::now();
        while !self.exited() && start.elapsed() < SHUTDOWN {
            thread::sleep(Duration::from_millis(30));
        }
        if !self.exited() {
            let _ = self.child.kill();
            let _ = self.child.wait();
        }
    }
}

fn read_handshake(stream: impl Read) -> io::Result<u16> {
    let mut line = String::new();
    BufReader::new(stream.take(MAX_HANDSHAKE)).read_line(&mut line)?;
    if !line.ends_with('\n') {
        return Err(io::Error::other("incomplete Core handshake"));
    }
    let doc = parse_json_value(&line, Path::new("handshake.json")).map_err(|_| io::Error::other("invalid handshake"))?;
    if doc.as_object().map(|object| object.len()) != Some(3)
        || doc["protocol_version"].as_u64() != Some(1)
        || doc["host"].as_str() != Some("127.0.0.1")
    {
        return Err(io::Error::other("unrecognized Core handshake"));
    }
    doc["port"].as_u64().and_then(|p| u16::try_from(p).ok()).filter(|p| *p != 0)
        .ok_or_else(|| io::Error::other("invalid Core port"))
}

fn request_health(port: u16, token: &str) -> io::Result<&'static str> {
    let deadline = Instant::now() + HEALTH;
    let address = SocketAddr::from((Ipv4Addr::LOCALHOST, port));
    let mut socket = TcpStream::connect_timeout(&address, HEALTH)?;
    socket.set_write_timeout(Some(deadline.saturating_duration_since(Instant::now()).max(Duration::from_millis(1))))?;
    write!(socket, "GET /api/v1/health HTTP/1.1\r\nHost: {address}\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n\r\n")?;
    let mut data = Vec::new();
    let mut block = [0u8; 4096];
    loop {
        let left = deadline.saturating_duration_since(Instant::now());
        if left.is_zero() {
            return Err(io::Error::new(io::ErrorKind::TimedOut, "health deadline"));
        }
        socket.set_read_timeout(Some(left))?;
        let n = socket.read(&mut block)?;
        if n == 0 {
            break;
        }
        if data.len() + n > MAX_RESPONSE {
            return Err(io::Error::other("health response too large"));
        }
        data.extend_from_slice(&block[..n]);
    }
    let response = std::str::from_utf8(&data).map_err(|_| io::Error::other("invalid health encoding"))?;
    let (headers, body) = response.split_once("\r\n\r\n").ok_or_else(|| io::Error::other("invalid health response"))?;
    if !headers.starts_with("HTTP/1.1 200 ")
        || !headers.lines().any(|header| header.eq_ignore_ascii_case("content-type: application/json"))
    {
        return Err(io::Error::other("Core did not return authenticated JSON health"));
    }
    let doc = parse_json_value(body, Path::new("health.json")).map_err(|_| io::Error::other("invalid health JSON"))?;
    if doc["protocol_version"].as_u64() != Some(1)
        || doc["application_version"].as_str() != Some(env!("CARGO_PKG_VERSION"))
        || doc["request_id"].as_str().is_none_or(|id| id.len() != 24 || !id.bytes().all(|b| b.is_ascii_hexdigit()))
    {
        return Err(io::Error::other("invalid health version or structure"));
    }
    match doc["state"].as_str() {
        Some("READY") => Ok("READY"),
        Some("DEGRADED") => Ok("DEGRADED"),
        _ => Err(io::Error::other("invalid Core health state")),
    }
}
