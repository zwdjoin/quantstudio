fn main() { tauri::Builder::default().run(tauri::generate_context!()).expect("PoC shell failed"); }
