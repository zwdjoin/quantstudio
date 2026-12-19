#[tauri::command]
fn record_metrics(window:tauri::WebviewWindow, payload:String)->Result<(),String>{
 if window.url().map(|u|u.scheme()!="tauri" || u.host_str()!=Some("localhost")).unwrap_or(true) || payload.len()>32768 {return Err("denied".into())}
 let path=std::env::var("PFRT_M04_METRICS").map_err(|_|"no output")?;
 std::fs::write(path,payload).map_err(|_|"write failed".into())
}
#[tauri::command]
fn get_test_session(window:tauri::WebviewWindow)->Result<String,String>{
 if window.url().map(|u|u.scheme()!="tauri" || u.host_str()!=Some("localhost")).unwrap_or(true){return Err("denied".into())}
 std::env::var("PFRT_M04_TOKEN").map_err(|_|"missing session".into())
}
fn main(){tauri::Builder::default().invoke_handler(tauri::generate_handler![record_metrics,get_test_session]).run(tauri::generate_context!()).expect("native PoC failed")}
