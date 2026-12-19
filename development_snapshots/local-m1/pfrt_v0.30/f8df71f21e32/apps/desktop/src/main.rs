// No filesystem, shell, credential or authentication IPC exposed.
fn main() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("PFRT shell failed");
}
