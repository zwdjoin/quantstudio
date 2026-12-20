// Session IPC is limited to the bundled main WebView; no filesystem/shell commands.
#[tauri::command]
fn market_session(webview: tauri::WebviewWindow) -> Result<String,String> {
    let url=webview.url().map_err(|_| "url")?;
    if webview.label() != "main" || url.scheme() != "tauri" || url.host_str() != Some("localhost") { return Err("untrusted origin".into()); }
    let token = std::env::var("PFRT_NATIVE_TOKEN").map_err(|_| "session unavailable")?;
    if token.len() < 32 { return Err("invalid session".into()); }
    Ok(token)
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
                if let Some(image)=image.as_ref() {
                    if let Some(data)=image.TIFFRepresentation() {
                        let ok=data.writeToFile_atomically(&objc2_foundation::NSString::from_str(&path),true);
                        println!("M12_SNAPSHOT:{}",ok);
                    }
                }
            });
            view.takeSnapshotWithConfiguration_completionHandler(None,&block);
        }).map_err(|_| "snapshot dispatch")?;
    }
    Ok(())
}
fn main() {
    let builder = tauri::Builder::default();
    #[cfg(feature="review-probe")]
    let builder = builder.invoke_handler(tauri::generate_handler![market_session, market_observation]).on_page_load(|webview, payload| {
        if matches!(payload.event(), tauri::webview::PageLoadEvent::Finished) {
            let _ = webview.eval(include_str!("../../../scripts/m12_native_probe.js"));
        }
    });
    #[cfg(not(feature="review-probe"))]
    let builder = builder.invoke_handler(tauri::generate_handler![market_session]);
    builder
        .run(tauri::generate_context!())
        .expect("PFRT shell failed");
}
