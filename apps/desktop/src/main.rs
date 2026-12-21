use std::{env, fs::File, io::{Read, Write, BufRead, BufReader}, net::TcpStream, process::{Child, Command, Stdio}, sync::Mutex, time::{Duration, Instant}};
use tauri::Manager;
use std::os::unix::fs::PermissionsExt;

struct Runtime { token: String, status: String, child: Mutex<Option<Child>> }

fn random_token() -> Result<String, String> {
    let mut bytes = [0u8; 32];
    File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut bytes)).map_err(|_| "RUNTIME_RANDOM_UNAVAILABLE".to_string())?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

fn service_opted_in(value: Option<&str>) -> bool { value == Some("1") }

fn wait_until_ready(child: &mut Child, token: &str) -> Result<(), String> {
    let deadline = Instant::now() + Duration::from_secs(8);
    while Instant::now() < deadline {
        if child.try_wait().map_err(|_| "RUNTIME_START_FAILED".to_string())?.is_some() { return Err("RUNTIME_START_FAILED".into()); }
        if let Ok(mut stream) = TcpStream::connect_timeout(&"127.0.0.1:8785".parse().unwrap(), Duration::from_millis(150)) {
            let request = format!("GET /api/v1/preferences HTTP/1.1\r\nHost: 127.0.0.1:8785\r\nOrigin: tauri://localhost\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n\r\n");
            if stream.write_all(request.as_bytes()).is_ok() {
                let mut line = String::new();
                if BufReader::new(stream).read_line(&mut line).is_ok() {
                    if line.starts_with("HTTP/1.1 200") { return Ok(()); }
                    if line.starts_with("HTTP/1.1 401") || line.starts_with("HTTP/1.1 403") {
                        return Err("RUNTIME_AUTH_REJECTED".into());
                    }
                }
            }
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    Err("RUNTIME_START_TIMEOUT".into())
}

fn service_arguments(center: &str, day_root: &str, day_source: &str, worker: bool) -> Result<Vec<String>, String> {
    for path in [center, day_root, day_source] {
        if !std::path::Path::new(path).is_absolute() { return Err("RUNTIME_PATH_INVALID".into()); }
    }
    let mut args = vec!["-m".into(), "pfrt.market.serve".into(), "--root".into(), center.into(),
        "--local-day-root".into(), day_root.into(), "--local-day-source".into(), day_source.into()];
    if worker { args.push("--run-local-worker".into()); }
    Ok(args)
}

fn start_local_service() -> Result<Runtime, String> {
    if !service_opted_in(env::var("PFRT_LOCAL_SERVICE_DEV").ok().as_deref()) {
        return Ok(Runtime { token: String::new(), status: "LOCAL_SERVICE_DISABLED".into(), child: Mutex::new(None) });
    }
    let center = env::var("PFRT_CENTER_ROOT").map_err(|_| "RUNTIME_CONFIG_MISSING".to_string())?;
    let day_root = env::var("PFRT_LOCAL_DAY_ROOT").map_err(|_| "RUNTIME_CONFIG_MISSING".to_string())?;
    let day_source = env::var("PFRT_LOCAL_DAY_SOURCE").map_err(|_| "RUNTIME_CONFIG_MISSING".to_string())?;
    let python = env::var("PFRT_BACKEND_PYTHON").map_err(|_| "RUNTIME_CONFIG_MISSING".to_string())?;
    let python_path = std::path::Path::new(&python);
    if !python_path.is_absolute() || !python_path.is_file() || python_path.metadata().map_err(|_| "RUNTIME_PYTHON_INVALID".to_string())?.permissions().mode() & 0o111 == 0 { return Err("RUNTIME_PYTHON_INVALID".into()); }
    let native = random_token()?;
    let web = random_token()?;
    let mut command = Command::new(python);
    let worker = env::var("PFRT_RUN_LOCAL_WORKER").as_deref() == Ok("1");
    command.args(service_arguments(&center, &day_root, &day_source, worker)?);
    let mut child = command.env("PFRT_NATIVE_TOKEN", &native).env("PFRT_WEB_ENROLLMENT", &web)
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn()
        .map_err(|_| "RUNTIME_START_FAILED".to_string())?;
    if let Err(error) = wait_until_ready(&mut child, &native) { let _=child.kill();let _=child.wait();return Err(error); }
    Ok(Runtime { token: native, status: "LOCAL_SERVICE_STARTED".into(), child: Mutex::new(Some(child)) })
}

#[tauri::command]
fn market_session(webview: tauri::WebviewWindow, state: tauri::State<'_, Runtime>) -> Result<String,String> {
    let url=webview.url().map_err(|_| "url")?;
    if webview.label() != "main" || url.scheme() != "tauri" || url.host_str() != Some("localhost") { return Err("untrusted origin".into()); }
    if state.token.is_empty() { return Err(state.status.clone()); }
    Ok(state.token.clone())
}

#[cfg(feature="review-probe")]
#[tauri::command]
fn market_observation(webview: tauri::WebviewWindow, payload: String) -> Result<(),String> {
    if webview.label() != "main" || payload.len() > 200000 { return Err("observation limit".into()); }
    println!("M12_OBSERVATION:{}",payload);
    #[cfg(target_os="macos")]
    {
        let root=std::env::current_dir().map_err(|_| "cwd")?.join("docs/quality/m12-runs").canonicalize().map_err(|_| "root")?;
        let dir=std::path::PathBuf::from(std::env::var("PFRT_M12_NATIVE_CAPTURE").map_err(|_| "capture dir")?).canonicalize().map_err(|_| "capture path")?;
        if !dir.starts_with(root) { return Err("capture boundary".into()); }
        let path=dir.join("native-snapshot.tiff").to_string_lossy().to_string();
        webview.with_webview(move |platform| unsafe {
            let view=&*(platform.inner() as *const objc2_web_kit::WKWebView);
            let block=block2::RcBlock::new(move |image: *mut objc2_app_kit::NSImage, _error: *mut objc2_foundation::NSError| {
                if let Some(image)=image.as_ref() { if let Some(data)=image.TIFFRepresentation() { let _=data.writeToFile_atomically(&objc2_foundation::NSString::from_str(&path),true); } }
            });
            view.takeSnapshotWithConfiguration_completionHandler(None,&block);
        }).map_err(|_| "snapshot dispatch")?;
    }
    Ok(())
}

fn main() {
    let runtime = start_local_service().unwrap_or_else(|error| Runtime { token: String::new(), status: error, child: Mutex::new(None) });
    let builder = tauri::Builder::default().manage(runtime);
    #[cfg(feature="review-probe")]
    let builder = builder.invoke_handler(tauri::generate_handler![market_session, market_observation]).on_page_load(|webview, payload| {
        if matches!(payload.event(), tauri::webview::PageLoadEvent::Finished) { let _=webview.eval(include_str!("../../../scripts/m12_native_probe.js")); }
    });
    #[cfg(not(feature="review-probe"))]
    let builder = builder.invoke_handler(tauri::generate_handler![market_session]);
    builder.build(tauri::generate_context!()).expect("PFRT shell build failed").run(|app, event| {
        if let tauri::RunEvent::Exit = event { if let Ok(mut slot)=app.state::<Runtime>().child.lock() { if let Some(mut process)=slot.take() { let _=process.kill(); let _=process.wait(); } } }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn stop(child: &mut Option<Child>) {
        if let Some(mut process) = child.take() { let _=process.kill(); let _=process.wait(); }
    }

    #[test]
    fn service_arguments_require_absolute_explicit_roots_and_worker_is_opt_in() {
        assert!(!service_opted_in(None));
        assert!(!service_opted_in(Some("0")));
        assert!(service_opted_in(Some("1")));
        let args=service_arguments("/center", "/day", "/source", false).unwrap();
        assert!(!args.iter().any(|a| a=="--run-local-worker"));
        let enabled=service_arguments("/center", "/day", "/source", true).unwrap();
        assert_eq!(enabled.last().unwrap(), "--run-local-worker");
        assert_eq!(service_arguments("relative", "/day", "/source", false).unwrap_err(), "RUNTIME_PATH_INVALID");
    }

    #[test]
    fn child_is_terminated_and_reaped_on_shutdown() {
        let mut child = Some(Command::new("/bin/sleep").arg("30").spawn().unwrap());
        stop(&mut child);
        assert!(child.is_none());
    }
}
