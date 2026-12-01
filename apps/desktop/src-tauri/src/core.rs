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
const MAX_CATALOG_BYTES: usize = 2 * 1024 * 1024;
const MAX_STATION_ENVELOPE_BYTES: usize = 64;
const MAX_STATION_REQUEST: usize = MAX_CATALOG_BYTES + MAX_STATION_ENVELOPE_BYTES;

pub struct Supervisor {
    state: Arc<Mutex<&'static str>>,
    session: Arc<Mutex<Option<Session>>>,
    stop: Sender<()>,
    worker: Mutex<Option<JoinHandle<()>>>,
}

#[derive(Clone)]
struct Session {
    port: u16,
    token: String,
}

pub enum Call {
    ReadSettings,
    SaveSettings { compact: bool, revision: u64 },
    Diagnostics,
    DataStation(String),
}

#[derive(Clone, Copy)]
pub enum Launch {
    #[cfg(test)]
    I1,
    I1Validation,
    I2,
    I2Validation,
}

impl Launch {
    pub(crate) fn paths(self) -> (&'static str, &'static str) {
        match self {
            #[cfg(test)]
            Self::I1 => ("--postgres", "data/i1/core-tmp"),
            Self::I1Validation => ("--postgres-validation", ".cache/i1/b4-benchmark-final-01/core-tmp"),
            Self::I2 => ("--postgres-i2", "data/i2/core-tmp"),
            Self::I2Validation => ("--postgres-i2-validation", "build/i2/validation/core-tmp"),
        }
    }
}

impl Supervisor {
    #[cfg(test)]
    pub fn start(project: PathBuf, validation: bool) -> io::Result<Self> {
        Self::launch(project, if validation { Launch::I1Validation } else { Launch::I1 })
    }

    pub fn launch(project: PathBuf, mode: Launch) -> io::Result<Self> {
        let state = Arc::new(Mutex::new("STARTING"));
        let (stop, signal) = mpsc::channel();
        let shared = state.clone();
        let session = Arc::new(Mutex::new(None));
        let route = session.clone();
        let worker = thread::Builder::new()
            .name("core-supervisor".into())
            .spawn(move || supervise(&project, mode, &shared, &route, &signal))?;
        Ok(Self { state, session, stop, worker: Mutex::new(Some(worker)) })
    }

    pub fn state(&self) -> &'static str {
        *self.state.lock().unwrap_or_else(|error| error.into_inner())
    }

    pub fn close(&self) -> bool {
        let previous = self.state();
        update(&self.state, "STOPPING");
        let _ = self.stop.send(());
        let worker = self.worker.lock().unwrap_or_else(|error| error.into_inner()).take();
        if let Some(worker) = worker {
            if worker.join().is_err() {
                update(&self.state, "FAILED");
            } else if previous == "FAILED" && self.state() == "STOPPING" {
                update(&self.state, "STOPPED");
            }
        }
        self.state() == "STOPPED"
    }

    pub fn call(&self, call: Call) -> Result<String, &'static str> {
        let session = self.session.lock().map_err(|_| "SERVICE_UNAVAILABLE")?
            .clone().ok_or("SERVICE_UNAVAILABLE")?;
        if matches!(self.state(), "STOPPING" | "STOPPED" | "FAILED") {
            return Err("SERVICE_UNAVAILABLE");
        }
        let (method, path, payload) = match call {
            Call::ReadSettings => ("GET", "/api/v1/settings", None),
            Call::Diagnostics => ("GET", "/api/v1/diagnostics", None),
            Call::SaveSettings { compact, revision } if revision < 9_007_199_254_740_991 => (
                "PATCH", "/api/v1/settings", Some(format!(r#"{{"compact":{compact},"revision":{revision}}}"#))),
            Call::DataStation(payload) if payload.len() <= MAX_STATION_REQUEST => (
                "POST", "/api/v1/data", Some(payload)),
            Call::DataStation(_) => return Err("DATA_TOO_LARGE"),
            _ => return Err("INVALID_SETTINGS"),
        };
        let (code, body) = request_json(&session, method, path, payload.as_deref())
            .map_err(|_| "SERVICE_UNAVAILABLE")?;
        let body = parse_json_value(&body, Path::new("response.json"))
            .map_err(|_| "INVALID_RESPONSE")?;
        if path == "/api/v1/data" {
            return match (code, body["code"].as_str()) {
                (200, _) if body.is_object() => Ok(body.to_string()),
                (409, Some("revision_conflict")) => Err("REVISION_CONFLICT"),
                (409, Some("version_conflict")) => Err("VERSION_CONFLICT"),
                (409, Some("profile_version_conflict")) => Err("PROFILE_VERSION_CONFLICT"),
                (404, _) => Err("DATA_NOT_FOUND"),
                (413, _) => Err("DATA_TOO_LARGE"),
                (422, Some("invalid_loadout" | "invalid_actual" | "operator_unknown")) => Err("INVALID_LOADOUT"),
                (415 | 422, _) => Err("INVALID_DATA"),
                _ => Err("SERVICE_UNAVAILABLE"),
            };
        }
        match code {
            200 if body.is_object() => Ok(body.to_string()),
            409 if body["code"].as_str() == Some("revision_conflict") => Err("REVISION_CONFLICT"),
            422 | 415 => Err("INVALID_SETTINGS"),
            _ => Err("SERVICE_UNAVAILABLE"),
        }
    }
}

fn update(state: &Mutex<&'static str>, value: &'static str) {
    *state.lock().unwrap_or_else(|error| error.into_inner()) = value;
}

fn stop_requested(signal: &Receiver<()>) -> bool {
    signal.try_recv() != Err(TryRecvError::Empty)
}

fn supervise(project: &Path, mode: Launch, state: &Mutex<&'static str>, route: &Mutex<Option<Session>>, signal: &Receiver<()>) {
    for _ in 0..=2 {
        if stop_requested(signal) {
            update(state, "STOPPED");
            return;
        }
        update(state, "STARTING");
        match Core::start(project, mode) {
            Ok(mut core) => {
                let outcome = core.run(state, route, signal);
                if outcome.is_ok() {
                    update(state, "STOPPING");
                }
                *route.lock().unwrap_or_else(|error| error.into_inner()) = None;
                let clean = core.close();
                match outcome {
                    Ok(()) => {
                        update(state, if clean { "STOPPED" } else { "FAILED" });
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
    if stop_requested(signal) {
        update(state, "STOPPED");
    }
}

struct Core {
    child: Child,
    _job: Handle,
    token: String,
    handshake: Receiver<io::Result<u16>>,
    stopped: Receiver<bool>,
}

impl Core {
    fn start(project: &Path, mode: Launch) -> io::Result<Self> {
        let python = project.join(".venv-i1-core/Scripts/python.exe");
        let script = project.join("services/core/prts_core.py");
        let (flag, scratch) = mode.paths();
        let temp = project.join(scratch);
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
            .arg(flag)
            .env_clear()
            .envs(std::env::vars_os().filter(|(key, _)| key.eq_ignore_ascii_case("SystemRoot")))
            .env("TEMP", &temp)
            .env("TMP", &temp)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        let (child, job) = spawn_owned(&mut command)?;
        let (reply, handshake) = mpsc::channel();
        let (notice, stopped) = mpsc::channel();
        let mut core = Self { child, _job: job, token, handshake, stopped };
        if let Err(error) = writeln!(core.child.stdin.as_mut().expect("piped stdin"), "{}", core.token) {
            core.close();
            return Err(error);
        }
        let stdout = core.child.stdout.take().expect("piped stdout");
        thread::spawn(move || {
            let mut reader = BufReader::new(stdout);
            let _ = reply.send(read_handshake(&mut reader));
            let _ = notice.send(read_line(&mut reader, 16)
                .is_ok_and(|value| matches!(value.as_str(), "STOPPED\n" | "STOPPED\r\n")));
        });
        Ok(core)
    }

    fn run(&mut self, state: &Mutex<&'static str>, route: &Mutex<Option<Session>>, signal: &Receiver<()>) -> Result<(), &'static str> {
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
        let session = Session { port, token: self.token.clone() };
        let mut misses = 0;
        loop {
            if self.exited() {
                return Err("unexpected_exit");
            }
            let health = request_health(&session);
            if stop_requested(signal) {
                return Ok(());
            }
            match health {
                Ok(status) => {
                    misses = 0;
                    update(state, status);
                    *route.lock().unwrap_or_else(|error| error.into_inner()) = Some(session.clone());
                }
                Err(error) => {
                    misses += 1;
                    update(state, "DEGRADED");
                    *route.lock().unwrap_or_else(|error| error.into_inner()) = None;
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

    fn close(&mut self) -> bool {
        drop(self.child.stdin.take());
        let start = Instant::now();
        while !self.exited() && start.elapsed() < SHUTDOWN {
            thread::sleep(Duration::from_millis(30));
        }
        if !self.exited() {
            eprintln!("core event=shutdown_deadline");
            return false;
        }
        self.child.try_wait().ok().flatten().is_some_and(|status| status.success())
            && self.stopped.recv_timeout(Duration::from_millis(500)) == Ok(true)
    }
}

fn read_line(reader: impl BufRead, limit: u64) -> io::Result<String> {
    let mut line = String::new();
    reader.take(limit).read_line(&mut line)?;
    if !line.ends_with('\n') {
        return Err(io::Error::other("incomplete Core control line"));
    }
    Ok(line)
}

fn read_handshake(reader: impl BufRead) -> io::Result<u16> {
    let line = read_line(reader, MAX_HANDSHAKE)?;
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

fn request_json(session: &Session, method: &str, path: &str, payload: Option<&str>) -> io::Result<(u16, String)> {
    let deadline = Instant::now() + HEALTH;
    let address = SocketAddr::from((Ipv4Addr::LOCALHOST, session.port));
    let mut socket = TcpStream::connect_timeout(&address, HEALTH)?;
    socket.set_write_timeout(Some(deadline.saturating_duration_since(Instant::now()).max(Duration::from_millis(1))))?;
    let token = &session.token;
    write!(socket, "{method} {path} HTTP/1.1\r\nHost: {address}\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n")?;
    if let Some(body) = payload {
        write!(socket, "Content-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}", body.len())?;
    } else {
        socket.write_all(b"\r\n")?;
    }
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
    if !headers.lines().any(|header| header.eq_ignore_ascii_case("content-type: application/json"))
    {
        return Err(io::Error::other("Core did not return JSON"));
    }
    let code = headers.lines().next().and_then(|line| line.strip_prefix("HTTP/1.1 "))
        .and_then(|line| line.split_once(' ')).and_then(|(code, _)| code.parse::<u16>().ok())
        .ok_or_else(|| io::Error::other("invalid Core status line"))?;
    Ok((code, body.to_owned()))
}

fn request_health(session: &Session) -> io::Result<&'static str> {
    let (code, body) = request_json(session, "GET", "/api/v1/health", None)?;
    if code != 200 {
        return Err(io::Error::other("Core did not accept authenticated health"));
    }
    let doc = parse_json_value(&body, Path::new("health.json")).map_err(|_| io::Error::other("invalid health JSON"))?;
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
