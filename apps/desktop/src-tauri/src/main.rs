#![windows_subsystem = "windows"]

mod core;
mod validation;
mod windows_process;

use std::{fs, io::{self, Write}, os::windows::fs::MetadataExt, path::{Path, PathBuf},
          sync::{Arc, atomic::{AtomicBool, Ordering}}, time::{SystemTime, UNIX_EPOCH}};
use tauri::{Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent, webview::NewWindowResponse};
use tauri::utils::config::parse::parse_json_value;

use crate::core::{Call, Launch, Supervisor};

struct Closing {
    started: AtomicBool,
    failed: AtomicBool,
}

struct ProfileExports {
    project: PathBuf,
    relative: &'static str,
}

fn create_station_directory(project: &Path, relative: &str) -> io::Result<PathBuf> {
    let mut path = project.to_path_buf();
    for component in Path::new(relative).components() {
        path.push(component.as_os_str());
        match fs::symlink_metadata(&path) {
            Ok(meta) if meta.is_dir() && meta.file_attributes() & 0x400 == 0 => (),
            Ok(_) => return Err(io::Error::other("I2 directory must not be a reparse point")),
            Err(error) if error.kind() == io::ErrorKind::NotFound => fs::create_dir(&path)?,
            Err(error) => return Err(error),
        }
    }
    Ok(path)
}

#[tauri::command]
fn app_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

#[tauri::command]
fn core_status(core: State<'_, Arc<Supervisor>>) -> &'static str {
    core.state()
}

async fn call(core: Arc<Supervisor>, command: Call) -> Result<String, &'static str> {
    tauri::async_runtime::spawn_blocking(move || core.call(command))
        .await.map_err(|_| "SERVICE_UNAVAILABLE")?
}

#[tauri::command]
async fn read_settings(core: State<'_, Arc<Supervisor>>) -> Result<String, &'static str> {
    call(core.inner().clone(), Call::ReadSettings).await
}

#[tauri::command]
async fn save_settings(core: State<'_, Arc<Supervisor>>, compact: bool, revision: u64) -> Result<String, &'static str> {
    call(core.inner().clone(), Call::SaveSettings { compact, revision }).await
}

#[tauri::command]
async fn read_diagnostics(core: State<'_, Arc<Supervisor>>) -> Result<String, &'static str> {
    call(core.inner().clone(), Call::Diagnostics).await
}

#[tauri::command]
async fn data_station(core: State<'_, Arc<Supervisor>>, payload: String) -> Result<String, &'static str> {
    call(core.inner().clone(), Call::DataStation(payload)).await
}

fn safe_id(value: &str) -> bool {
    value.len() <= 64 && value.as_bytes().first().is_some_and(u8::is_ascii_alphanumeric)
        && value.bytes().all(|byte| byte.is_ascii_alphanumeric() || b"_.-".contains(&byte))
}

#[tauri::command]
async fn export_profile(core: State<'_, Arc<Supervisor>>, exports: State<'_, ProfileExports>,
                        profile_id: String, catalog_version: String) -> Result<String, &'static str> {
    if !safe_id(&profile_id) || !safe_id(&catalog_version) {
        return Err("INVALID_DATA");
    }
    let request = format!(r#"{{"action":"profile_read","profile_id":"{profile_id}","catalog_version":"{catalog_version}"}}"#);
    let result = call(core.inner().clone(), Call::DataStation(request)).await?;
    let response = parse_json_value(&result, Path::new("profile.json")).map_err(|_| "INVALID_RESPONSE")?;
    let profile = response.get("profile").filter(|value| value.is_object()).ok_or("INVALID_RESPONSE")?;
    let json = profile.to_string();
    let project = exports.project.clone();
    let relative = exports.relative;
    tauri::async_runtime::spawn_blocking(move || {
        let directory = create_station_directory(&project, relative).map_err(|_| "EXPORT_FAILED")?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH).map_err(|_| "EXPORT_FAILED")?.as_millis();
        let name = format!("prts-{profile_id}-{now}.json");
        let temporary = directory.join(format!("{name}.part"));
        let destination = directory.join(&name);
        let mut file = fs::OpenOptions::new().write(true).create_new(true).open(&temporary).map_err(|_| "EXPORT_FAILED")?;
        let written = file.write_all(json.as_bytes()).and_then(|()| file.sync_all());
        drop(file);
        let published = written.and_then(|()| fs::hard_link(&temporary, &destination));
        let _ = fs::remove_file(&temporary);
        published.map_err(|_| "EXPORT_FAILED")?;
        Ok(format!("{relative}/{name}"))
    }).await.map_err(|_| "EXPORT_FAILED")?
}

fn main() {
    let mode = validation::Mode::from_arguments().expect("invalid workbench arguments");
    let Some(_instance) = windows_process::single_instance().expect("could not acquire workbench instance") else {
        return;
    };
    tauri::Builder::default()
        .manage(Closing { started: AtomicBool::new(false), failed: AtomicBool::new(false) })
        .invoke_handler(tauri::generate_handler![app_version, core_status, read_settings, save_settings,
                                                 read_diagnostics, data_station, export_profile])
        .on_window_event(move |window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                if window.state::<Closing>().started.swap(true, Ordering::AcqRel) {
                    return;
                }
                let app = window.app_handle().clone();
                let core = window.state::<Arc<Supervisor>>().inner().clone();
                tauri::async_runtime::spawn_blocking(move || {
                    if mode.active() {
                        println!("I1_STOPPING");
                    }
                    let clean = core.close();
                    let failed = app.state::<Closing>().failed.load(Ordering::Acquire);
                    if mode.active() {
                        println!("I1_CLOSE {}", if clean { "CONFIRMED" } else { "FAILED" });
                    }
                    app.exit(if !clean { 3 } else if failed { 4 } else { 0 });
                });
            }
        })
        .setup(move |app| {
            let project = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .ancestors().nth(3).expect("expected a project build path").to_path_buf();
            let (launch, profile, title) = match mode {
                validation::Mode::Standard => (Launch::I2, "data/i2/webview", "PRTS Copilot"),
                validation::Mode::DataStation => (Launch::I2Validation, "build/i2/validation/webview",
                                                  "PRTS Copilot - I2 隔离验收"),
                _ => (Launch::I1Validation, "build/i1/desktop-dev/validation-webview",
                      "PRTS Copilot - I1 隔离验收"),
            };
            let profile = if mode.station() {
                let (_, scratch) = launch.paths();
                create_station_directory(&project, scratch)?;
                let relative = if mode.active() { "build/i2/validation/exports" } else { "data/i2/exports" };
                app.manage(ProfileExports { project: project.clone(), relative });
                create_station_directory(&project, profile)?
            } else {
                let profile = project.join(profile);
                fs::create_dir_all(&profile)?;
                profile
            };
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title(title)
                .inner_size(1100.0, 720.0)
                .min_inner_size(680.0, 500.0)
                .data_directory(profile)
                .devtools(false)
                .on_navigation(|url| {
                    url.scheme() == "http" && url.host_str() == Some("tauri.localhost")
                })
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .build()?;
            let supervisor = Arc::new(Supervisor::launch(project, launch)?);
            app.manage(supervisor.clone());
            mode.exercise(window, supervisor);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("could not start PRTS Copilot");
}
