#[tauri::command]
fn record_metrics(window:tauri::WebviewWindow, payload:String)->Result<(),String>{
 if window.url().map(|u|u.scheme()!="tauri" || u.host_str()!=Some("localhost")).unwrap_or(true) || payload.len()>32768 {return Err("denied".into())}
 let path=std::env::var("PFRT_M03_METRICS").map_err(|_|"no output")?;
 std::fs::write(path,payload).map_err(|_|"write failed".into())
}
fn main(){tauri::Builder::default().invoke_handler(tauri::generate_handler![record_metrics]).run(tauri::generate_context!()).expect("native PoC failed")}
