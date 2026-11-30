use std::{io, path::{Path, PathBuf}, sync::Arc, time::{Duration, Instant}};
use tauri::{Manager, WebviewWindow, Wry, utils::config::parse::parse_json_value};

use crate::core::{Call, Supervisor};

#[derive(Clone, Copy)]
pub enum Mode {
    Standard,
    Interactive,
    Timed(u64),
    Pending,
    DataStation,
}

impl Mode {
    pub fn from_arguments() -> io::Result<Self> {
        let args: Vec<_> = std::env::args_os().skip(1).collect();
        if args.is_empty() {
            return Ok(Self::Standard);
        }
        if cfg!(debug_assertions) && args.len() == 1 && args[0] == "--i2-validation" {
            return Ok(Self::DataStation);
        }
        if cfg!(debug_assertions) && args[0] == "--i1-validation" {
            if args.len() == 1 {
                return Ok(Self::Interactive);
            }
            if args.len() == 2 && args[1] == "pending" {
                return Ok(Self::Pending);
            }
            if args.len() == 2 && let Some(seconds) = args[1].to_str().and_then(|value| value.parse::<u64>().ok())
                && (3..=1800).contains(&seconds)
            {
                return Ok(Self::Timed(seconds));
            }
        }
        Err(io::Error::other("unsupported workbench arguments"))
    }

    pub fn active(self) -> bool {
        !matches!(self, Self::Standard)
    }

    pub fn station(self) -> bool {
        matches!(self, Self::Standard | Self::DataStation)
    }

    pub fn exercise(self, window: WebviewWindow<Wry>, core: Arc<Supervisor>) {
        tauri::async_runtime::spawn_blocking(move || {
            let result = match self {
                Self::Timed(seconds) => observe(&core, seconds),
                Self::Pending => return pending(window, core),
                Self::Interactive | Self::Standard | Self::DataStation => return,
            };
            if let Err(error) = result {
                eprintln!("i1_validation failed: {error}");
                window.state::<super::Closing>().failed.store(true, std::sync::atomic::Ordering::Release);
            }
            let _ = window.close();
        });
    }
}

fn marker(name: &str) -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../.cache/i1/b4-benchmark-final-01").join(name)
}

fn wait_marker(name: &str, timeout: Duration) -> bool {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if marker(name).is_file() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(15));
    }
    false
}

fn pending(window: WebviewWindow<Wry>, core: Arc<Supervisor>) {
    let result = (|| -> io::Result<()> {
        wait_ready(&core)?;
        println!("I1_LOCK_READY");
        if !wait_marker("fixture-locked", Duration::from_secs(6)) {
            return Err(io::Error::other("fixture failed to acquire the lock"));
        }
        let (revision, compact) = settings(&core)?;
        let writer = core.clone();
        let work = std::thread::spawn(move || writer.call(Call::SaveSettings { compact: !compact, revision }));
        if !wait_marker("fixture-close", Duration::from_secs(3)) {
            let _ = work.join();
            return Err(io::Error::other("fixture never observed the active write"));
        }
        window.close().map_err(io::Error::other)?;
        let deadline = Instant::now() + Duration::from_millis(500);
        while core.state() != "STOPPING" && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(5));
        }
        if core.state() != "STOPPING"
            || core.call(Call::SaveSettings { compact, revision }) != Err("SERVICE_UNAVAILABLE")
        {
            return Err(io::Error::other("new write was not refused during shutdown"));
        }
        println!("I1_NEW_WRITE_REFUSED");
        let response = work.join().map_err(|_| io::Error::other("validation writer panicked"))?;
        if response.is_err() {
            return Err(io::Error::other("in-flight write did not complete"));
        }
        println!("I1_PENDING_WRITE_COMMITTED");
        Ok(())
    })();
    if let Err(error) = result {
        eprintln!("i1_validation pending failed: {error}");
        window.state::<super::Closing>().failed.store(true, std::sync::atomic::Ordering::Release);
        let _ = window.close();
    }
}

fn settings(core: &Supervisor) -> io::Result<(u64, bool)> {
    let json = core.call(Call::ReadSettings).map_err(io::Error::other)?;
    let value = parse_json_value(&json, Path::new("settings.json")).map_err(io::Error::other)?;
    let revision = value["revision"].as_u64().ok_or_else(|| io::Error::other("missing revision"))?;
    let compact = value["compact"].as_bool().ok_or_else(|| io::Error::other("missing compact"))?;
    Ok((revision, compact))
}

fn wait_ready(core: &Supervisor) -> io::Result<Instant> {
    let admitted = Instant::now();
    while core.state() != "READY" {
        if admitted.elapsed() >= Duration::from_secs(27) || matches!(core.state(), "FAILED" | "STOPPING") {
            return Err(io::Error::other("Core did not reach READY"));
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    Ok(admitted)
}

fn observe(core: &Supervisor, seconds: u64) -> io::Result<()> {
    let admitted = wait_ready(core)?;
    let (revision, compact) = settings(core)?;
    let written = core.call(Call::SaveSettings { compact: !compact, revision }).map_err(io::Error::other)?;
    if settings(core)? != (revision + 1, !compact) || written.is_empty() {
        return Err(io::Error::other("persisted setting mismatch"));
    }
    if core.call(Call::SaveSettings { compact, revision }) != Err("REVISION_CONFLICT") {
        return Err(io::Error::other("stale settings revision was not rejected"));
    }
    core.call(Call::Diagnostics).map_err(io::Error::other)?;
    println!("I1_READY {} {} {}", admitted.elapsed().as_millis(), revision, revision + 1);
    let start = Instant::now();
    let duration = Duration::from_secs(seconds);
    while start.elapsed() < duration {
        let remaining = duration.saturating_sub(start.elapsed());
        let next = Instant::now() + remaining.min(Duration::from_secs(30));
        while Instant::now() < next {
            if marker("stop-request").is_file() {
                return Err(io::Error::other("validation stopped by resource guard"));
            }
            std::thread::sleep(next.saturating_duration_since(Instant::now()).min(Duration::from_millis(250)));
        }
        let (current, _) = settings(core)?;
        if current != revision + 1 || core.state() != "READY" {
            return Err(io::Error::other("unexpected configuration or service change"));
        }
        if seconds >= 30 {
            core.call(Call::Diagnostics).map_err(io::Error::other)?;
        }
        println!("I1_SAMPLE {} {}", start.elapsed().as_millis(), current);
    }
    Ok(())
}
