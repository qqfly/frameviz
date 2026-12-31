use rand::{rngs::OsRng, RngCore};
use std::{
    env, fs,
    net::TcpListener,
    path::PathBuf,
    process::{Child, Command, Stdio},
    thread,
    time::Duration,
};
use tauri::{WebviewUrl, WebviewWindowBuilder};
use tokio::sync::watch;
const ROBOT: bool = matches!(env!("CARGO_PKG_NAME").as_bytes(), b"urdf-robot-app");
fn random() -> String {
    let mut b = [0u8; 32];
    OsRng.fill_bytes(&mut b);
    b.iter().map(|v| format!("{:02x}", v)).collect()
}
struct Session {
    dir: PathBuf,
    backend: Option<Child>,
    stop: watch::Sender<bool>,
    worker: Option<thread::JoinHandle<()>>,
}
impl Drop for Session {
    fn drop(&mut self) {
        if let Some(mut p) = self.backend.take() {
            let _ = p.kill();
            let _ = p.wait();
        }
        let _ = self.stop.send(true);
        if let Some(t) = self.worker.take() {
            let _ = t.join();
        }
        let _ = fs::remove_dir_all(&self.dir);
    }
}
static INTERRUPTED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
#[cfg(unix)]
extern "C" fn interrupt(_: i32) {
    INTERRUPTED.store(true, std::sync::atomic::Ordering::Relaxed);
}
fn launch() -> Result<i32, Box<dyn std::error::Error>> {
    let probe = env::args().any(|a| a == "--check");
    let name = if ROBOT {
        "FrameViz · Six-axis Robot"
    } else {
        "FrameViz · Simple Slider"
    };
    #[cfg(windows)]
    tauri::webview_version().map_err(|_| {
        "Microsoft Edge WebView2 Runtime is required. Check the runtime and reopen the application."
    })?;
    let exe = env::current_exe()?;
    let bin = exe.parent().ok_or("No application directory")?;
    let bname = if ROBOT {
        "urdf_robot_backend"
    } else {
        "simple_slider_backend"
    };
    let backend = bin.join(format!("{}{}", bname, env::consts::EXE_SUFFIX));
    if !backend.is_file() {
        return Err("Missing backend. Extract the complete folder first.".into());
    }

    let resources = if cfg!(target_os = "macos") {
        bin.join("../Resources")
    } else {
        bin.to_path_buf()
    };
    if ROBOT {
        for link in [
            "base_link",
            "link_1",
            "link_2",
            "link_3",
            "link_4",
            "link_5",
            "link_6",
        ] {
            for (dir, ext) in [("visual", "dae"), ("collision", "stl")] {
                if !resources
                    .join(format!(
                        "data/models/sample_robot/meshes/{dir}/{link}.{ext}"
                    ))
                    .is_file()
                {
                    return Err("Missing robot mesh. Extract the complete application.".into());
                }
            }
        }
    }
    #[cfg(unix)]
    unsafe {
        libc::signal(libc::SIGINT, interrupt as *const () as libc::sighandler_t);
    }
    let dir = env::temp_dir().join(format!("frameviz-demo-{}", random()));
    let mut builder = fs::DirBuilder::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::DirBuilderExt;
        builder.mode(0o700);
    }
    builder.create(&dir)?;
    let (stop, rx) = watch::channel(false);
    let mut session = Session {
        dir: dir.clone(),
        backend: None,
        stop,
        worker: None,
    };
    env::set_var("FRAMEVIZ_HOME", &dir);
    env::set_var("FRAMEVIZ_DISCOVERY_PATH", dir.join("host.json"));
    env::set_var("FRAMEVIZ_LOG_DIR", dir.join("logs"));
    env::remove_var("FRAMEVIZ_AUTH_TOKEN");
    env::remove_var("FRAMEVIZ_HOST");
    let listener = TcpListener::bind(("127.0.0.1", 0))?;
    listener.set_nonblocking(true)?;
    let port = listener.local_addr()?.port();
    let diag = frameviz_server::build_diagnostics(port).with_sharing("off", None);
    session.worker = Some(thread::spawn(move || {
        let rt = tokio::runtime::Builder::new_multi_thread()
            .worker_threads(3)
            .enable_all()
            .build()
            .expect("runtime");
        rt.block_on(async move {
            if let Ok(l) = tokio::net::TcpListener::from_std(listener) {
                let _ = frameviz_server::websocket::run_server_on_listener(l, diag, rx).await;
            }
        });
    }));
    let token = (0..200)
        .find_map(|_| {
            thread::sleep(Duration::from_millis(25));
            frameviz_server::websocket::local_auth_token(port)
        })
        .ok_or("Cannot start the embedded Host")?;
    let business = random();
    let mut tries = 0;
    let (bus_port, closed) = loop {
        tries += 1;
        let bus_port = TcpListener::bind(("127.0.0.1", 0))?.local_addr()?.port();
        let host_url = format!("ws://127.0.0.1:{}", port);
        let mut cmd = Command::new(&backend);
        cmd.current_dir(&resources)
            .env("FRAMEVIZ_BUSINESS_TOKEN", &business)
            .env("FRAMEVIZ_AUTH_TOKEN", &token)
            .env("FRAMEVIZ_HOST", &host_url)
            .env("URDF_ROBOT_RESET_CAMERA", "1")
            .arg("--ui-port")
            .arg(bus_port.to_string())
            .stdin(Stdio::null());
        if ROBOT {
            cmd.args(["--path", "data/models/sample_robot"]);
        } else {
            cmd.args(["--frameviz-url", &host_url]);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }

        // Only the child that inherited our pipe can acknowledge its listener.
        use std::io::{BufRead, BufReader};
        let mut child = cmd.stdout(Stdio::piped()).spawn()?;
        let pipe = child.stdout.take().unwrap();
        session.backend = Some(child);
        let (send, recv) = std::sync::mpsc::channel();
        let (done, closed) = std::sync::mpsc::channel();
        thread::spawn(move || {
            for line in BufReader::new(pipe).lines().map_while(Result::ok) {
                if line.starts_with("FRAMEVIZ_READY ") {
                    let _ = send.send(line);
                }
            }
            let _ = done.send(());
        });
        let expected = format!(
            "FRAMEVIZ_READY {} {} {}",
            env!("CARGO_PKG_VERSION"),
            if ROBOT { "urdf_robot" } else { "simple_slider" },
            bus_port
        );
        match recv.recv_timeout(Duration::from_secs(4)) {
            Ok(line) if line == expected => break (bus_port, closed),
            Ok(_) => {
                return Err("Incompatible backend. Use the matching application folder.".into())
            }
            Err(_) if tries < 3 && TcpListener::bind(("127.0.0.1", bus_port)).is_err() => {
                let mut old = session.backend.take().unwrap();
                let _ = old.kill();
                let _ = old.wait();
            }
            _ => {
                return Err(
                    "Backend did not acknowledge startup. Check the backend and model files."
                        .into(),
                )
            }
        }
    };
    if probe {
        println!(
            "DEMO_READY {} {} {}",
            port,
            bus_port,
            session.backend.as_ref().unwrap().id()
        );
    }
    let mut init=format!("window.__FRAMEVIZ_WS_PORT__={};window.__FRAMEVIZ_AUTH_TOKEN__='{}';window.__DEMO_PORT__={};window.__DEMO_KEY__='{}';",port,token,bus_port,business);
    if probe {
        init.push_str("window.__DEMO_TEST__=true;");
    }
    let setup = move |app: &mut tauri::App| -> Result<(), Box<dyn std::error::Error>> {
        let win = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
            .initialization_script(init)
            .focused(!probe)
            .title(if probe {
                format!("W03 test {name}")
            } else {
                if frameviz_server::language::chinese() {
                    if ROBOT { "URDF 机器人查看器" } else { "滑块控制示例" }.to_owned()
                } else { name.to_owned() }
            })
            .inner_size(if ROBOT { 1280. } else { 1120. }, 760.)
            .min_inner_size(760., 480.)
            .center()
            .on_page_load(move |_, p| {
                if probe {
                    println!("page {:?}", p.event());
                }
            })
            .on_navigation(move |u| {
                if probe {
                    println!("nav {} {:?}", u.scheme(), u.host_str());
                }
                matches!(
                    (u.scheme(), u.host_str()),
                    ("tauri", Some("localhost")) | ("http" | "https", Some("tauri.localhost"))
                )
            });
        #[cfg(windows)]
        let win = win.data_directory(dir.join("webview"));

        let w = win.build().map_err(|e| {
            format!("Cannot create the WebView. On Windows check WebView2 Runtime and Loader. {e}")
        })?;
        let handle = app.handle().clone();
        thread::spawn(move || {
            let start = std::time::Instant::now();
            let mut loaded = false;
            let mut mounted = false;
            let mut checked = None;
            let mut step = 0;
            loop {
                thread::sleep(Duration::from_millis(150));
                if INTERRUPTED.load(std::sync::atomic::Ordering::Relaxed) {
                    handle.exit(130);
                    return;
                }
                let error = if closed.try_recv().is_ok() {
                    Some("Backend stopped. Reopen the complete example.")
                } else if !loaded && start.elapsed() > Duration::from_secs(12) {
                    Some(if mounted {
                        "Viewer or scene unavailable. Check backend and assets."
                    } else {
                        "Page did not load. Reopen this example."
                    })
                } else {
                    None
                };
                if let Some(message) = error {
                    eprintln!("{message}");
                    let _ = w.set_title(if frameviz_server::language::chinese() {
                        "视图或场景不可用，请检查后端服务和模型文件。"
                    } else { "View or scene unavailable. Check the backend and model files." });
                    thread::sleep(Duration::from_secs(2));
                    handle.exit(1);
                    return;
                }
                if !loaded {
                    let (send, recv) = std::sync::mpsc::channel();
                    let _=w.eval_with_callback("document.documentElement.dataset.demoReady ? 2 : document.documentElement.dataset.vueMounted ? 1 : 0",move|s|{let _=send.send(s);});
                    if let Ok(s) = recv.recv_timeout(Duration::from_millis(200)) {
                        if probe {
                            println!("STAGE {} {}", start.elapsed().as_millis(), s);
                        }
                        mounted |= s == "1";
                        loaded = s == "2";
                        if loaded && probe {
                            checked = Some(std::time::Instant::now());
                        }
                    }
                }
                if let Some(t) = checked {
                    let now = t.elapsed().as_millis();
                    if now > 9000 {
                        let _ = w.close();
                        return;
                    }
                    if (now / 2000) as usize > step {
                        step += 1;
                        let _ = w.eval_with_callback(include_str!("probe.js"), move |v| {
                            println!("FRAME {now} {v}")
                        });
                    }
                }
            }
        });
        Ok(())
    };
    let app = tauri::Builder::default()
        .setup(setup)
        .build(tauri::generate_context!())?;
    let code = app.run_return(|_, _| {});
    drop(session);
    Ok(code)
}
fn main() {
    match launch() {
        Ok(code) => std::process::exit(code),
        Err(e) => {
            eprintln!("Startup failed: {}", e);
            if env::args().any(|a| a == "--check") {
                std::process::exit(1);
            }
            let detail = if frameviz_server::language::chinese() {
                format!("视图启动失败，请重新打开视图。\n{e}")
            } else { format!("The viewer could not start. Reopen the view.\n{e}") };
            #[cfg(target_os = "macos")]
            {
                let _ = Command::new("/usr/bin/osascript")
                    .args([
                        "-e",
                        "on run argv",
                        "-e",
                        "display alert \"FrameViz\" message (item 1 of argv) giving up after 15",
                        "-e",
                        "end run",
                        &detail,
                    ])
                    .status();
            }
            #[cfg(windows)]
            unsafe {
                #[link(name = "user32")]
                extern "system" {
                    fn MessageBoxW(h: isize, m: *const u16, t: *const u16, k: u32) -> i32;
                }
                let msg: Vec<u16> = format!("FrameViz: {}\0", detail).encode_utf16().collect();
                let title: Vec<u16> = "FrameViz demo\0".encode_utf16().collect();
                MessageBoxW(0, msg.as_ptr(), title.as_ptr(), 16);
            }
            std::process::exit(1)
        }
    }
}
