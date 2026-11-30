#![cfg(windows)]
#![allow(dead_code)]

mod core {
    include!("../src/core.rs");

    pub fn wire_session(supervisor: &Supervisor) -> Option<(u16, String)> {
        let route = supervisor.session.lock().unwrap();
        route.as_ref().map(|session| (session.port, session.token.clone()))
    }
}
#[path = "../src/windows_process.rs"]
mod windows_process;

use std::{
    env, fs,
    io::{Read, Seek, SeekFrom, Write},
    net::{TcpListener, TcpStream},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::Mutex,
    thread::{scope, sleep},
    time::{Duration, Instant},
};

use core::{Call, Supervisor};

static ISOLATED_DATABASE: Mutex<()> = Mutex::new(());

fn fixture_root() -> PathBuf {
    let project = Path::new(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap();
    let batch = env::var("PRTS_I1_SUPERVISOR_BATCH").expect("Set a fresh approved evidence label");
    assert!(!batch.is_empty() && batch.bytes().all(|byte| byte.is_ascii_lowercase() || byte.is_ascii_digit() || byte == b'-'));
    project.join(".cache").join("i1").join(format!("supervisor-{batch}"))
}

fn prepare(name: &str) -> PathBuf {
    let project = Path::new(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap();
    let batch = fixture_root();
    fs::create_dir_all(&batch).unwrap();
    let canonical = batch.canonicalize().unwrap();
    assert_eq!(canonical.to_string_lossy().trim_start_matches(r"\\?\"), batch.to_string_lossy());
    let scenario = batch.join(name);
    fs::create_dir(&scenario).unwrap();
    let child = scenario.join(".venv-i1-core/Scripts");
    fs::create_dir_all(&child).unwrap();
    fs::copy(project.join(".venv-i1-core/Scripts/python.exe"), child.join("python.exe")).unwrap();
    fs::copy(project.join(".venv-i1-core/pyvenv.cfg"), child.join("../pyvenv.cfg")).unwrap();
    let service = scenario.join("services/core");
    fs::create_dir_all(&service).unwrap();
    fs::write(service.join("case.txt"), name).unwrap();
    if name != "missing-runtime" {
        fs::write(service.join("prts_core.py"), include_str!("supervisor_fixture.py")).unwrap();
    }
    scenario
}

fn until(timeout: Duration, mut check: impl FnMut() -> bool) {
    let started = Instant::now();
    while !check() {
        assert!(started.elapsed() < timeout, "firm test deadline");
        sleep(Duration::from_millis(40));
    }
}

fn wait_failed(core: &Supervisor, timeout: Duration) -> (Duration, bool) {
    let mut failed_since = None;
    let mut degraded = false;
    let start = Instant::now();
    until(timeout, || {
        let state = core.state();
        degraded |= state == "DEGRADED";
        if state != "FAILED" {
            failed_since = None;
            return false;
        }
        failed_since.get_or_insert_with(Instant::now).elapsed() >= Duration::from_millis(800)
    });
    assert!(core.close());
    (start.elapsed(), degraded)
}

fn check_ports(scenario: &Path) {
    let ports = fs::read_to_string(scenario.join("services/core/port.txt")).unwrap();
    for port in ports.lines() {
        let address = format!("127.0.0.1:{port}");
        until(Duration::from_secs(2), || TcpStream::connect(&address).is_err());
    }
}

fn attempts(scenario: &Path, file: &str) -> usize {
    fs::read_to_string(scenario.join("services/core").join(file)).unwrap().lines().count()
}

#[test]
fn startup_faults_and_owned_loopback_cleanup() {
    let missing = prepare("missing-runtime");
    let (elapsed, _) = wait_failed(&Supervisor::start(missing, false).unwrap(), Duration::from_secs(6));
    println!("missing-runtime terminal_ms={}", elapsed.as_millis());

    let bad = prepare("bad-handshake");
    let (elapsed, _) = wait_failed(&Supervisor::start(bad.clone(), false).unwrap(), Duration::from_secs(10));
    assert_eq!(attempts(&bad, "attempts.log"), 3);
    println!("bad-handshake attempts=3 terminal_ms={}", elapsed.as_millis());

    let clash = prepare("collision");
    let external = TcpListener::bind("127.0.0.1:0").unwrap();
    let addr = external.local_addr().unwrap();
    fs::write(clash.join("services/core/reserved.txt"), addr.port().to_string()).unwrap();
    wait_failed(&Supervisor::start(clash.clone(), false).unwrap(), Duration::from_secs(10));
    assert_eq!(attempts(&clash, "collision.log"), 3);
    assert!(TcpStream::connect(addr).is_ok());
    println!("collision attempts=3 original_listener_preserved=true");

    let silent = prepare("silent-start");
    let (elapsed, _) = wait_failed(&Supervisor::start(silent.clone(), false).unwrap(), Duration::from_secs(40));
    assert_eq!(attempts(&silent, "attempts.log"), 3);
    assert!(elapsed >= Duration::from_secs(30));
    println!("silent-start attempts=3 terminal_ms={}", elapsed.as_millis());
}

#[test]
fn checks_health_timeout_and_shutdown_ack() {
    let silent = prepare("silent-health");
    let (elapsed, degraded) = wait_failed(&Supervisor::start(silent.clone(), false).unwrap(), Duration::from_secs(24));
    assert!(degraded);
    assert_eq!(attempts(&silent, "attempts.log"), 3);
    check_ports(&silent);
    println!("silent-health attempts=3 degraded=true terminal_ms={}", elapsed.as_millis());

    for mode in ["missing-ack", "slow-close"] {
        let fixture = prepare(mode);
        let core = Supervisor::start(fixture.clone(), false).unwrap();
        until(Duration::from_secs(8), || core.state() == "READY");
        assert!(core.call(Call::Diagnostics).is_ok());
        let start = Instant::now();
        assert!(!core.close());
        assert_eq!(core.state(), "FAILED");
        if mode == "slow-close" {
            assert!(start.elapsed() >= Duration::from_secs(25));
            assert!(start.elapsed() < Duration::from_secs(28));
        }
        check_ports(&fixture);
        println!("{mode} confirmed=false clean_port=true close_ms={}", start.elapsed().as_millis());
    }
}

#[test]
#[ignore = "child fixture; invoked by the ownership test"]
fn synthetic_owner() {
    let fixture = fixture_root().join("parent-exit");
    let core = Supervisor::start(fixture, false).unwrap();
    until(Duration::from_secs(8), || core.state() == "READY");
    sleep(Duration::from_secs(20));
    core.close();
}

#[test]
fn closes_owned_job_when_host_exits() {
    let fixture = prepare("parent-exit");
    let address_file = fixture.join("services/core/port.txt");
    let mut simulated_host = Command::new(env::current_exe().unwrap())
        .args(["--exact", "synthetic_owner", "--ignored"])
        .stdout(Stdio::null()).stderr(Stdio::null()).spawn().unwrap();
    let port = (|| {
        let mut selected = None;
        until(Duration::from_secs(8), || {
            selected = fs::read_to_string(&address_file).ok().and_then(|contents| contents.trim().parse::<u16>().ok());
            selected.is_some_and(|p| TcpStream::connect(("127.0.0.1", p)).is_ok())
        });
        selected.unwrap()
    })();
    simulated_host.kill().unwrap();
    simulated_host.wait().unwrap();
    until(Duration::from_secs(4), || TcpStream::connect(("127.0.0.1", port)).is_err());
    println!("parent-exit released_owned_job=true");
}

#[test]
fn authenticates_restarted_owned_core_and_rejects_invalid_requests() {
    let _isolated = ISOLATED_DATABASE.lock().unwrap();
    let scenario = prepare("actual-core");
    let mut sessions = Vec::new();
    for _ in 0..2 {
        let supervisor = Supervisor::start(scenario.clone(), false).unwrap();
        until(Duration::from_secs(12), || supervisor.state() == "READY" && core::wire_session(&supervisor).is_some());
        assert!(supervisor.call(Call::Diagnostics).is_ok());
        assert!(supervisor.call(Call::ReadSettings).is_ok());
        assert_eq!(supervisor.call(Call::SaveSettings { compact: true, revision: u64::MAX }), Err("INVALID_SETTINGS"));
        let session = core::wire_session(&supervisor).unwrap();
        if let Some((_, old)) = sessions.last() {
            assert!(old != &session.1, "a new token is required");
            let home = Path::new(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap();
            let probe_script = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/core_wire_probe.py");
            let mut probe = Command::new(home.join(".venv-i1-core/Scripts/python.exe"))
                .args(["-I", "-B"]).arg(probe_script)
                .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap();
            let mut input = probe.stdin.take().unwrap();
            writeln!(input, "{}\n{}\n{}", session.0, session.1, old).unwrap();
            drop(input);
            let result = probe.wait_with_output().unwrap();
            assert!(result.status.success(), "owned Core request checks failed");
            print!("{}", String::from_utf8(result.stdout).unwrap());
        }
        assert!(supervisor.close());
        sessions.push(session);
    }
    for (port, _) in sessions {
        until(Duration::from_secs(2), || TcpStream::connect(("127.0.0.1", port)).is_err());
    }
}

#[test]
fn observes_windows_memory_and_injects_guard_signals_with_real_postgres() {
    let _isolated = ISOLATED_DATABASE.lock().unwrap();
    let scenario = prepare("memory-phase");
    let mode = scenario.join("services/core/memory-mode.txt");
    fs::write(&mode, "hold").unwrap();
    let supervisor = Supervisor::start(scenario.clone(), false).unwrap();
    until(Duration::from_secs(8), || supervisor.state() == "DEGRADED" && core::wire_session(&supervisor).is_some());
    sleep(Duration::from_millis(1400));
    assert_eq!(supervisor.state(), "DEGRADED");
    assert_eq!(supervisor.call(Call::ReadSettings), Err("SERVICE_UNAVAILABLE"));

    fs::write(&mode, "clear").unwrap();
    until(Duration::from_secs(10), || supervisor.state() == "READY");
    let settings = supervisor.call(Call::ReadSettings).unwrap();
    fs::write(&mode, "pressure").unwrap();
    until(Duration::from_secs(6), || supervisor.state() == "DEGRADED");
    assert_eq!(supervisor.call(Call::SaveSettings { compact: true, revision: 0 }), Err("SERVICE_UNAVAILABLE"));
    assert!(supervisor.call(Call::Diagnostics).unwrap().contains("memory_pressure"));

    let since_clear = Instant::now();
    fs::write(&mode, "clear").unwrap();
    sleep(Duration::from_millis(14_500));
    assert_eq!(supervisor.state(), "DEGRADED");
    until(Duration::from_secs(6), || supervisor.state() == "READY");
    let recovery_ms = since_clear.elapsed().as_millis();
    assert!(recovery_ms >= 15_000);
    assert_eq!(supervisor.call(Call::ReadSettings).unwrap(), settings);
    assert_eq!(supervisor.call(Call::Diagnostics).unwrap().matches("memory_recovered").count(), 1);
    assert!(supervisor.close());
    let bytes = fs::read_to_string(scenario.join("services/core/memory-observed.log")).unwrap();
    let samples: Vec<u64> = bytes.lines().map(|value| value.parse().unwrap()).collect();
    assert_eq!(samples.len(), 4);
    println!("memory actual_windows_min_bytes={} injected_recovery_ms={recovery_ms} recoveries=1", samples.iter().min().unwrap());
}

#[test]
fn rejects_graceful_confirmation_on_real_postgres_drain_timeout() {
    let _isolated = ISOLATED_DATABASE.lock().unwrap();
    let scenario = prepare("drain-timeout");
    let project = Path::new(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap();
    let log = project.join(".cache/i1/b4-benchmark-final-01/logs/core.jsonl");
    let from = fs::metadata(&log).unwrap().len();
    let supervisor = Supervisor::start(scenario.clone(), false).unwrap();
    until(Duration::from_secs(12), || supervisor.state() == "READY");
    let before = supervisor.call(Call::ReadSettings).unwrap();
    let parsed = tauri::utils::config::parse::parse_json_value(&before, Path::new("settings.json")).unwrap();
    let revision = parsed["revision"].as_u64().unwrap();
    let new_value = !parsed["compact"].as_bool().unwrap();
    scope(|scope| {
        let write = scope.spawn(|| supervisor.call(Call::SaveSettings { compact: new_value, revision }));
        until(Duration::from_secs(3), || scenario.join("services/core/write-pending.txt").is_file());
        assert!(!supervisor.close());
        assert_eq!(supervisor.state(), "FAILED");
        assert_eq!(write.join().unwrap(), Err("SERVICE_UNAVAILABLE"));
    });
    let mut raw = String::new();
    let mut log_file = fs::File::open(&log).unwrap();
    log_file.seek(SeekFrom::Start(from)).unwrap();
    log_file.read_to_string(&mut raw).unwrap();
    assert!(raw.contains("transaction_drain_timeout") && raw.contains("postgres_stopped"));
    assert!(!raw.contains("settings_saved") && !raw.contains("core_stopped"));
    let normal = Supervisor::start(prepare("actual-core"), false).unwrap();
    until(Duration::from_secs(12), || normal.state() == "READY");
    assert_eq!(normal.call(Call::ReadSettings).unwrap(), before);
    assert!(normal.close());
    println!("drain_timeout confirmed=false returned_write_error=true restart_preserved_settings=true");
}
