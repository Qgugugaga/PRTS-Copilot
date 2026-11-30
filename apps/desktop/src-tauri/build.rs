fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new()
            .app_manifest(tauri_build::AppManifest::new().commands(&[
                "app_version", "core_status", "read_settings", "save_settings", "read_diagnostics",
                "data_station", "export_profile",
            ])),
    )
    .expect("could not prepare desktop resources and permissions");
}
