#![windows_subsystem = "windows"]

mod core;
mod validation;
mod windows_process;

use std::{path::PathBuf, sync::{Arc, atomic::{AtomicBool, Ordering}}};
use tauri::{Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent, webview::NewWindowResponse};

use crate::core::{Call, Supervisor};

struct Closing {
    started: AtomicBool,
    failed: AtomicBool,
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

fn main() {
    let mode = validation::Mode::from_arguments().expect("invalid workbench arguments");
    let Some(_instance) = windows_process::single_instance().expect("could not acquire workbench instance") else {
        return;
    };
    tauri::Builder::default()
        .manage(Closing { started: AtomicBool::new(false), failed: AtomicBool::new(false) })
        .invoke_handler(tauri::generate_handler![app_version, core_status, read_settings, save_settings, read_diagnostics])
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
            let profile = project.join(if mode.active() { "build/i1/desktop-dev/validation-webview" }
                                       else { "data/i1/webview" });
            std::fs::create_dir_all(&profile)?;
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title(if mode.active() { "PRTS Copilot - I1 隔离验收" } else { "PRTS Copilot" })
                .inner_size(1100.0, 720.0)
                .min_inner_size(680.0, 500.0)
                .data_directory(profile)
                .devtools(false)
                .on_navigation(|url| {
                    url.scheme() == "http" && url.host_str() == Some("tauri.localhost")
                })
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .build()?;
            let supervisor = Arc::new(Supervisor::start(project, mode.active())?);
            app.manage(supervisor.clone());
            mode.exercise(window, supervisor);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("could not start PRTS Copilot");
}
