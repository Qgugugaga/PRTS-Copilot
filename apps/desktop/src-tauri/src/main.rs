#![windows_subsystem = "windows"]

mod core;
mod windows_process;

use std::path::PathBuf;
use tauri::{Manager, RunEvent, State, WebviewUrl, WebviewWindowBuilder, webview::NewWindowResponse};

use crate::core::Supervisor;

#[tauri::command]
fn app_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

#[tauri::command]
fn core_status(core: State<'_, Supervisor>) -> &'static str {
    core.state()
}

fn main() {
    let Some(_instance) = windows_process::single_instance().expect("could not acquire workbench instance") else {
        return;
    };
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![app_version, core_status])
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
            app.manage(Supervisor::start(project)?);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("could not start PRTS Copilot")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<Supervisor>().close();
            }
        });
}
