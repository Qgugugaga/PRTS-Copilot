#![windows_subsystem = "windows"]

mod core;
mod windows_process;

use std::{path::PathBuf, sync::{Arc, atomic::{AtomicBool, Ordering}}};
use tauri::{Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent, webview::NewWindowResponse};

use crate::core::{Call, Supervisor};

struct Closing(AtomicBool);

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
    let Some(_instance) = windows_process::single_instance().expect("could not acquire workbench instance") else {
        return;
    };
    tauri::Builder::default()
        .manage(Closing(AtomicBool::new(false)))
        .invoke_handler(tauri::generate_handler![app_version, core_status, read_settings, save_settings, read_diagnostics])
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                if window.state::<Closing>().0.swap(true, Ordering::AcqRel) {
                    return;
                }
                let app = window.app_handle().clone();
                let core = window.state::<Arc<Supervisor>>().inner().clone();
                tauri::async_runtime::spawn_blocking(move || {
                    let clean = core.close();
                    app.exit(if clean { 0 } else { 3 });
                });
            }
        })
        .setup(|app| {
            let project = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .ancestors().nth(3).expect("expected a project build path").to_path_buf();
            let profile = project.join("data/i1/webview");
            std::fs::create_dir_all(&profile)?;
            WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("PRTS Copilot")
                .inner_size(1100.0, 720.0)
                .min_inner_size(680.0, 500.0)
                .data_directory(profile)
                .devtools(false)
                .on_navigation(|url| {
                    url.scheme() == "http" && url.host_str() == Some("tauri.localhost")
                })
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .build()?;
            app.manage(Arc::new(Supervisor::start(project)?));
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("could not start PRTS Copilot");
}
