//! WebSocket Server for FrameViz (Rust host).
//!
//! Relays protocol commands between Python clients and web viewer clients.

use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine;
use crate::host::{BufferSnapshot, Host, HostError, LogEntry, SceneSnapshot};
use futures_util::{Sink, SinkExt, StreamExt};
use once_cell::sync::Lazy;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::Write;
use std::net::TcpListener as StdTcpListener;
use std::net::TcpStream as StdTcpStream;
use std::path::{Path, PathBuf};
use std::sync::mpsc as std_mpsc;
use std::sync::Arc;
use std::thread;
use std::time::Duration as StdDuration;
use tokio::net::{TcpListener, TcpStream};
use tokio::sync::{mpsc, watch, Mutex, Notify, OwnedSemaphorePermit, Semaphore};
use tokio::time::{self, Duration};
use tokio_tungstenite::tungstenite::handshake::server::{Request, Response};
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::accept_hdr_async_with_config;
use tokio_tungstenite::tungstenite::protocol::WebSocketConfig;
use url::form_urlencoded;

use crate::RegisteredViewer;
use crate::version::{compatible, client_version_error};


mod shares;

pub const PROTOCOL_VERSION: &str = "0.7.0";
static DISPATCH: Lazy<Mutex<()>> = Lazy::new(|| Mutex::new(()));

const BUFFER_UPLOAD_TIMEOUT_MS: u64 = 2000;
const AUTH_TOKEN_LENGTH: usize = 32;  // P0-2: Token length in bytes

#[derive(Clone)]
struct LogWriter {
    sender: std_mpsc::Sender<String>,
}

impl LogWriter {
    fn new(path: PathBuf) -> Option<Self> {
        if let Some(parent) = path.parent() {
            if fs::create_dir_all(parent).is_err() {
                return None;
            }
        }
        rotate_log_if_needed(&path);
        let (tx, rx) = std_mpsc::channel::<String>();
        let path_clone = path.clone();
        thread::spawn(move || {
            if let Ok(mut file) = fs::OpenOptions::new().create(true).append(true).open(&path_clone) {
                while let Ok(line) = rx.recv() {
                    let _ = writeln!(file, "{}", line);
                }
            }
        });
        Some(Self { sender: tx })
    }

    fn log(&self, level: &str, msg: &str, fields: Value) {
        let payload = json!({
            "ts_ms": now_ms(),
            "level": level,
            "msg": msg,
            "fields": fields,
        });
        let _ = self.sender.send(payload.to_string());
    }
}

/// An SDK launch keeps stdin open until the launching process releases it.
pub fn sdk_owner_release() -> Option<watch::Receiver<bool>> {
    if std::env::var_os("FRAMEVIZ_SDK_MANAGED").as_deref() != Some("1".as_ref()) {
        return None;
    }
    let (released, receiver) = watch::channel(false);
    thread::spawn(move || {
        let _ = std::io::copy(&mut std::io::stdin().lock(), &mut std::io::sink());
        let _ = released.send(true);
    });
    Some(receiver)
}

pub struct ServerDiagnostics {
    sharing: (String, Option<String>),
    log_writer: Option<LogWriter>,
    log_path: Option<PathBuf>,
    discovery_path: Option<PathBuf>,
    http_port: Option<u16>,
    control_port: Option<u16>,
    owner_release: Option<watch::Receiver<bool>>,
}

impl ServerDiagnostics {
    /// Select before accepting any connections. Unknown policies deny requests.
    pub fn with_sharing(mut self, policy: &str, manager: Option<String>) -> Self {
        self.sharing = (policy.into(), manager);
        self
    }

    /// A loopback control listener already bound by this desktop process.
    pub fn with_control_port(mut self, port: Option<u16>) -> Self {
        self.control_port = port;
        self
    }

    pub fn with_owner_release(mut self, release: Option<watch::Receiver<bool>>) -> Self {
        self.owner_release = release;
        self
    }

    /// Publish the standalone Viewer's HTTP port in the initial discovery record.
    pub fn with_http_port(mut self, port: u16) -> Self {
        self.http_port = Some(port);
        self
    }
}

pub fn select_available_port_avoiding(
    preferred: u16,
    attempts: u16,
    avoid: &[u16],
) -> Option<u16> {
    for offset in 0..attempts {
        let port = preferred.saturating_add(offset);
        if avoid.contains(&port) {
            continue;
        }
        if StdTcpListener::bind(("127.0.0.1", port)).is_ok() {
            return Some(port);
        }
    }
    None
}

pub fn build_diagnostics(port: u16) -> ServerDiagnostics {
    let log_path = resolve_log_path(port);
    let log_writer = log_path.clone().and_then(LogWriter::new);
    let discovery_path = resolve_discovery_path();
    ServerDiagnostics {
        log_writer,
        log_path,
        discovery_path,
        http_port: None,
        control_port: None,
        owner_release: None, sharing: ("development".into(), None),
    }
}

#[derive(Clone, Debug, PartialEq)]
enum ClientType {
    Protocol,
    Viewer,
}

#[derive(Clone, Debug)]
struct PendingUpload {
    buffer_id: String,
    offset_bytes: usize,
    chunk_bytes: usize,
    command_id: String,
}

const CLIENT_QUEUE_MESSAGES: usize = 32;
// Allow a full Host scene (512 MiB of raw buffers) plus its metadata.
const CLIENT_QUEUE_BYTES: usize = 640 * 1024 * 1024;

#[derive(Clone)]
struct BufferTransfer {
    id: String,
    descriptor: Option<BufferSnapshot>,
    data: Arc<Vec<u8>>,
}

struct Outbound {
    before: Vec<Message>,
    buffers: Vec<BufferTransfer>,
    after: Option<Message>,
    bytes: usize,
}

impl Outbound {
    fn new(before: Vec<Message>, buffers: Vec<BufferTransfer>, after: Option<Message>) -> Arc<Self> {
        let bytes = before.iter().chain(after.iter()).map(Message::len).sum::<usize>()
            + buffers.iter().map(|buffer| buffer.data.len()).sum::<usize>();
        Arc::new(Self { before, buffers, after, bytes })
    }

    async fn write(&self, sink: &mut (impl Sink<Message> + Unpin)) -> Result<(), ()> {
        for message in &self.before {
            Self::write_message(sink, message.clone()).await?;
        }
        for buffer in &self.buffers {
            if let Some(info) = &buffer.descriptor {
                let message = json!({"type":"sync", "command":"create_buffer",
                    "args":info, "result":{"buffer_id":buffer.id}});
                Self::write_message(sink, Message::Text(message.to_string())).await?;
            }
            const CHUNK_BYTES: usize = 1024 * 1024;
            for (index, bytes) in buffer.data.chunks(CHUNK_BYTES).enumerate() {
                let message = json!({"type":"cmd", "name":"upload_buffer_chunk", "args":{
                    "buffer_id":buffer.id, "offset_bytes":index * CHUNK_BYTES,
                    "chunk_bytes":bytes.len(), "data_base64":BASE64.encode(bytes)
                }});
                Self::write_message(sink, Message::Text(message.to_string())).await?;
            }
        }
        if let Some(message) = &self.after {
            Self::write_message(sink, message.clone()).await?;
        }
        Ok(())
    }

    async fn write_message(sink: &mut (impl Sink<Message> + Unpin), message: Message) -> Result<(), ()> {
        match time::timeout(Duration::from_secs(5), sink.send(message)).await {
            Ok(Ok(())) => Ok(()),
            _ => Err(()),
        }
    }
}

type QueuedOutbound = (Arc<Outbound>, OwnedSemaphorePermit);

// The dispatcher only enqueues complete packets. Slow peers disconnect on
// overflow, preserving FIFO for healthy peers and requiring a fresh snapshot.
#[derive(Clone)]
struct ClientSender {
    queue: mpsc::Sender<QueuedOutbound>,
    budget: Arc<Semaphore>,
    cancel: tokio::sync::watch::Sender<bool>,
}

impl ClientSender {
    fn enqueue(&self, packet: Arc<Outbound>) -> Result<(), ()> {
        if *self.cancel.borrow() { return Err(()); }
        let queued = u32::try_from(packet.bytes).ok()
            .and_then(|bytes| self.budget.clone().try_acquire_many_owned(bytes).ok())
            .is_some_and(|permit| self.queue.try_send((packet, permit)).is_ok());
        queued.then_some(()).ok_or(())
    }
}

#[derive(Clone)]
struct ClientState {
    client_type: ClientType,
    view_id: Option<String>,
    browser_session: Option<String>,
    scene_id: Option<String>,
    scene_refs: HashSet<String>,
    sender: ClientSender,
    pending_upload: Option<PendingUpload>,
    authenticated: bool,  // P0-2: Track authentication status
    ended: Arc<std::sync::atomic::AtomicBool>,
    snapshot_end: bool,
    viewer_initialized: bool,
    camera_v2: bool,
    model_status: bool,
    camera_input_since: u64,
    read_only: bool,
}

// NOTE: RegisteredViewer is provided by this crate (frameviz-server)

pub struct LanViewerEndpoint {
    pub listener: TcpListener,
    pub http_origin: String,
}

struct LanGrant {
    scene: String,
    token: String,
}

mod bindings;
mod model_status;
#[cfg(target_os = "macos")]
pub use bindings::native_activity;
pub use bindings::{native_child_closed, native_view_key};

struct ServerState {
    control_port: Option<u16>,
    bindings: bindings::Bindings,
    model_queries: HashMap<String, model_status::Query>,
    host: Host,
    clients: HashMap<usize, ClientState>,
    next_client_id: usize,
    closing: bool,
    client_left: Arc<Notify>,
    revision: u64,
    view_to_scene: HashMap<String, String>,
    ready_views: HashSet<String>,
    view_camera_commands: HashMap<String, u64>,
    captures: HashMap<String, (usize, Arc<Outbound>)>,
    log_writer: Option<LogWriter>,
    log_path: Option<PathBuf>,
    discovery_path: Option<PathBuf>,
    port: u16,
    auth_token: String,  // P0-2: Authentication token
    lan_endpoint: Option<(String, u16)>,
    shares: shares::Shares,
    policy: String,
    manager: Option<String>,
    lan_grants: HashMap<String, LanGrant>,
    viewer_registry: HashMap<String, RegisteredViewer>,  // Viewer name -> info
}

impl ServerState {
    fn new(host: Host, diagnostics: ServerDiagnostics, port: u16) -> Self {
        Self {
            host,
            control_port: diagnostics.control_port,
            bindings: Default::default(),
            model_queries: HashMap::new(),
            clients: HashMap::new(),
            next_client_id: 1,
            closing: false,
            client_left: Arc::new(Notify::new()),
            revision: 0,
            view_to_scene: HashMap::new(),
            ready_views: HashSet::new(),
            view_camera_commands: HashMap::new(),
            captures: HashMap::new(),
            log_writer: diagnostics.log_writer,
            log_path: diagnostics.log_path,
            discovery_path: diagnostics.discovery_path,
            port,
            auth_token: generate_auth_token(),
            lan_endpoint: None,
            policy: diagnostics.sharing.0,
            manager: diagnostics.sharing.1,
            shares: Default::default(),
            lan_grants: HashMap::new(),
            viewer_registry: HashMap::new(),
        }
    }

    fn note_camera_command(&mut self, command: &CommandEnvelope) {
        if !matches!(command.name.as_str(), "set_camera_pose" | "set_camera_view" |
            "set_camera_controls" | "set_view" | "reset_camera" | "attach_scene") { return; }
        if let Some(view) = command.args["view_id"].as_str() {
            self.view_camera_commands.insert(view.to_owned(), self.revision);
        }
    }

    fn remove_client(&mut self, id: usize) {
        self.bindings.native.remove(&id);
        self.shares.clients.remove(&id);
        self.shares.dynamic.remove(&id);
        if let Some(client) = self.clients.remove(&id) {
            self.model_queries.retain(|_, query| query.requester != id);
            if let Some(view) = client.view_id.as_deref().filter(|_| client.viewer_initialized && !client.read_only) {
                self.publish_viewer_status(view, client.scene_id.as_deref());
            }
            let views: Vec<_> = self.captures.iter().filter(|(_, (owner,_))| *owner == id)
                .map(|(view,_)| view.clone()).collect();
            for view in views {
                self.captures.remove(&view);
                self.forget_view(&view);
                let scene = self.view_to_scene.remove(&view);
                self.view_camera_commands.remove(&view);
                let _ = self.host.handle_command("destroy_view", &mut json!({"view_id":view}));
                let viewers: Vec<_> = self.clients.iter()
                    .filter(|(_, client)| client.view_id.as_deref() == Some(&view))
                    .map(|(&id, _)| id).collect();
                for id in viewers { self.cancel_client(id); }
                self.publish_viewer_status(&view, scene.as_deref());
            }
            self.release_client(id);
            self.client_left.notify_one();
        }
    }

    fn cancel_client(&mut self, id: usize) {
        let Some(client) = self.clients.get(&id) else { return; };
        client.sender.cancel.send_replace(true);
        // Publish while holding the state lock. A replacement can authenticate
        // before the cancelled connection's reader task finishes.
        if let Some(view) = client.view_id.clone().filter(|_| client.viewer_initialized && !client.read_only) {
            let scene = client.scene_id.clone();
            self.publish_viewer_status(&view, scene.as_deref());
        }
    }

    fn enqueue_to_client(&mut self, id: usize, packet: Arc<Outbound>) -> Result<(), ()> {
        let result = self.clients.get(&id).ok_or(())?.sender.enqueue(packet);
        if result.is_err() {
            self.cancel_client(id);
        }
        result
    }

    fn viewer_has_snapshot(&self, client: &ClientState) -> bool {
        client.client_type == ClientType::Viewer && client.authenticated
            && client.viewer_initialized && !*client.sender.cancel.borrow()
            && client.view_id.as_ref().and_then(|view| self.view_to_scene.get(view))
                .is_some_and(|scene| client.scene_id.as_ref() == Some(scene))
    }

    fn viewer_ready(&self, view: &str) -> bool {
        self.clients.values().any(|client|
            !client.read_only && client.view_id.as_deref() == Some(view) && self.viewer_has_snapshot(client))
    }

    fn publish_viewer_status(&mut self, view: &str, former_scene: Option<&str>) {
        self.invalidate_model_queries(view);
        let ready = self.viewer_ready(view);
        let changed = if ready {
            self.ready_views.insert(view.to_owned())
        } else {
            self.ready_views.remove(view)
        };
        if changed {
            let scene = self.view_to_scene.get(view).map(String::as_str).or(former_scene);
            self.broadcast_protocol_event("viewer_status", json!({
                "view_id": view, "scene_id": scene, "ready": ready
            }));
        }
    }

    fn broadcast_protocol_event(&self, name: &str, data: Value) {
        let payload = json!({
            "protocol_version": PROTOCOL_VERSION,
            "type": "event",
            "name": name,
            "data": data
        });
        let packet = Outbound::new(vec![Message::Text(payload.to_string())], Vec::new(), None);
        for (&id, client) in self.clients.iter().filter(|(_, client)|
            client.client_type == ClientType::Protocol && client.authenticated)
        {
            // Preserve the source, independently stamp the receiver's write target.
            let delivery = if let Some(target) = self.subscriber(id).filter(|_| matches!(name,
                "picked" | "key_down" | "transformed" | "widget_changed" | "object_ready" | "object_failed" |
                "camera_pose_response" | "pick_info_response" | "pick_config_response")) {
                let mut message = payload.clone();
                message["data"]["_target"] = target.clone();
                Outbound::new(vec![Message::Text(message.to_string())], Vec::new(), None)
            } else { packet.clone() };
            if client.sender.enqueue(delivery).is_err() {
                // Protocol peers do not contribute to View readiness.
                client.sender.cancel.send_replace(true);
            }
        }
    }

    fn next_id(&mut self) -> usize {
        let id = self.next_client_id;
        self.next_client_id += 1;
        id
    }
}

type SharedState = Arc<Mutex<ServerState>>;

async fn wait_for_managed_shutdown(
    state: &SharedState,
    release: Option<watch::Receiver<bool>>,
) {
    let Some(mut release) = release else { return std::future::pending().await; };
    if release.wait_for(|released| *released).await.is_err() {
        return std::future::pending().await;
    }
    let client_left = state.lock().await.client_left.clone();
    loop {
        {
            let mut guard = state.lock().await;
            if guard.clients.values().all(|c| c.read_only) {
                // Decide and close admission under the same lock used to
                // register a connection, so a new client cannot race shutdown.
                guard.closing = true;
                return;
            }
        }
        client_left.notified().await;
    }
}

pub async fn run_server(
    port: u16,
    diagnostics: ServerDiagnostics,
    shutdown_rx: tokio::sync::watch::Receiver<bool>,
) -> Result<(), Box<dyn std::error::Error>> {
    let addr = format!("127.0.0.1:{}", port);
    let listener = TcpListener::bind(&addr).await?;
    run_server_on_listener(listener, diagnostics, shutdown_rx).await
}

/// Run on an already-bound socket so standalone startup can reserve WebSocket
/// before allocating the HTTP port, without a port-probe/rebind race.
pub async fn run_server_on_listener(
    listener: TcpListener,
    diagnostics: ServerDiagnostics,
    shutdown_rx: tokio::sync::watch::Receiver<bool>,
) -> Result<(), Box<dyn std::error::Error>> {
    run_server_with_lan(listener, diagnostics, shutdown_rx, None).await
}

pub async fn run_server_with_lan(
    listener: TcpListener,
    mut diagnostics: ServerDiagnostics,
    mut shutdown_rx: tokio::sync::watch::Receiver<bool>,
    lan: Option<LanViewerEndpoint>,
) -> Result<(), Box<dyn std::error::Error>> {
    let addr = listener.local_addr()?;
    let port = addr.port();
    println!("[WS] Server listening on ws://{}", addr);

    let http_port = diagnostics.http_port;
    let owner_release = diagnostics.owner_release.take();
    if http_port.is_some() && diagnostics.discovery_path.is_none() {
        return Err("Cannot resolve the standalone Host state directory".into());
    }
    let (log_tx, mut log_rx) = mpsc::unbounded_channel::<LogEntry>();
    if diagnostics.sharing.0 != "development" && lan.is_some() {
        return Err("Restricted sharing forbids persistent LAN".into());
    }
    let mut initial = ServerState::new(Host::new(Some(log_tx)), diagnostics, port);
    if let Some(endpoint) = &lan {
        initial.lan_endpoint = Some((endpoint.http_origin.clone(), endpoint.listener.local_addr()?.port()));
    }
    let state = Arc::new(Mutex::new(initial));
    bindings::register_host(port, &state);

    {
        let state_guard = state.lock().await;
        if let Some(writer) = &state_guard.log_writer {
            writer.log("info", "ws_server_started", json!({ "addr": addr }));
        }
        if let Some(path) = &state_guard.discovery_path {
            // Standalone knows its HTTP port before accepting clients. Embedded
            // callers can still use update_discovery_http_port as before.
            if let Err(err) = write_discovery_file(path, port, state_guard.log_path.as_ref(), &state_guard.auth_token, http_port) {
                if http_port.is_some() {
                    return Err(format!("Cannot write standalone Host discovery: {err}").into());
                }
                if let Some(writer) = &state_guard.log_writer {
                    writer.log(
                        "warn",
                        "discovery_write_failed",
                        json!({ "error": err.to_string() }),
                    );
                }
            }
        }
    }

    let state_clone = state.clone();
    tokio::spawn(async move {
        while let Some(entry) = log_rx.recv().await {
            let data = serde_json::to_value(entry).unwrap_or_else(|_| json!({}));
            if let Some(writer) = {
                let guard = state_clone.lock().await;
                guard.log_writer.clone()
            } {
                let mut fields = match data.get("fields") {
                    Some(value) => value.clone(),
                    None => json!({}),
                };
                if let Some(obj) = fields.as_object_mut() {
                    obj.insert(
                        "logger".to_string(),
                        data.get("logger").cloned().unwrap_or_else(|| json!("host")),
                    );
                }
                let level = data.get("level").and_then(|v| v.as_str()).unwrap_or("info");
                let msg = data.get("msg").and_then(|v| v.as_str()).unwrap_or("host_log");
                writer.log(level, msg, fields);
            }
            broadcast_event_to_protocol(&state_clone, "log", data).await;
        }
    });

    let managed_shutdown = wait_for_managed_shutdown(&state, owner_release);
    tokio::pin!(managed_shutdown);
    loop {
        tokio::select! {
            _ = &mut managed_shutdown => break,
            _ = shutdown_rx.changed() => {
                if *shutdown_rx.borrow() {
                    break;
                }
            }
            accept_result = listener.accept() => {
                let Ok((stream, _)) = accept_result else {
                    break;
                };
                let state_clone = state.clone();
                tokio::spawn(async move {
                    if let Err(err) = handle_connection(stream, state_clone, None, false).await {
                        // Skip logging for handshake failures (normal for port probes)
                        let err_str = err.to_string();
                        if !err_str.contains("handshake") && !err_str.contains("Handshake") {
                            eprintln!("[WS] Connection error: {}", err);
                        }
                    }
                });
            }
            remote = async {
                match &lan {
                    Some(endpoint) => endpoint.listener.accept().await,
                    None => std::future::pending().await,
                }
            } => {
                let Ok((stream, _)) = remote else { break; };
                let state_clone = state.clone();
                let origin = lan.as_ref().map(|endpoint| endpoint.http_origin.clone());
                tokio::spawn(async move {
                    let _ = handle_connection(stream, state_clone, origin, false).await;
                });
            }
        }
    }

    {
        let mut guard = state.lock().await;
        guard.prune(|_,_| true);
        if let Some(path) = &guard.discovery_path {
            for candidate in [path.clone(), discovery_record_path(path, port)] {
                if discovery_record_owned(&candidate, port, &guard.auth_token) {
                    let _ = fs::remove_file(candidate);
                }
            }
        }
    }

    Ok(())
}

struct ConnectionGuard {
    state: SharedState,
    client_id: usize,
    writer: Option<tokio::task::JoinHandle<()>>,
}

impl Drop for ConnectionGuard {
    fn drop(&mut self) {
        if let Some(writer) = self.writer.take() { writer.abort(); }
        let state = self.state.clone();
        let id = self.client_id;
        tokio::spawn(async move {
            let _dispatch = DISPATCH.lock().await;
            state.lock().await.remove_client(id);
        });
    }
}

async fn handle_connection(stream: TcpStream, state: SharedState, remote_origin: Option<String>, dynamic: bool) -> Result<(), String> {
    let read_only = remote_origin.is_some();
    let info = Arc::new(std::sync::Mutex::new(ClientHello::default()));
    let info_clone = info.clone();

    let config = read_only.then(|| WebSocketConfig {
        max_message_size: Some(64 * 1024),
        max_frame_size: Some(64 * 1024),
        ..WebSocketConfig::default()
    });
    let handshake = accept_hdr_async_with_config(stream, move |req: &Request, resp: Response| {
        if dynamic && !req.headers().contains_key("origin") {
            return Err(tokio_tungstenite::tungstenite::http::Response::builder().status(403).body(Some("Origin required".into())).unwrap());
        }
        if let Some(origin) = req.headers().get("origin") {
            let allowed = origin.to_str().ok().is_some_and(|origin| {
                if let Some(expected) = &remote_origin { return origin == expected; }
                url::Url::parse(origin).ok().is_some_and(|url| {
                    matches!(url.host_str(), Some("localhost" | "127.0.0.1" | "[::1]" | "tauri.localhost"))
                })
            });
            if !allowed { return Err(tokio_tungstenite::tungstenite::http::Response::builder().status(403).body(Some("Origin denied".into())).unwrap()); }
        }
        if let Ok(mut guard) = info_clone.lock() {
            *guard = parse_client_hello(req);
        }
        Ok(resp)
    }, config);
    let ws_stream = if read_only {
        time::timeout(Duration::from_secs(5), handshake).await
            .map_err(|_| "LAN handshake timed out".to_string())?
    } else {
        handshake.await
    }.map_err(|err| format!("handshake failed: {}", err))?;

    let hello = Arc::try_unwrap(info)
        .map_err(|_| "hello unwrap failed".to_string())?
        .into_inner()
        .map_err(|_| "hello lock failed".to_string())?;

    let (queue, receiver) = mpsc::channel(CLIENT_QUEUE_MESSAGES);
    let (cancel, mut cancelled) = tokio::sync::watch::channel(false);
    let sender = ClientSender { queue, cancel, budget: Arc::new(Semaphore::new(CLIENT_QUEUE_BYTES)) };
    let ended = Arc::new(std::sync::atomic::AtomicBool::new(false));
    let client_id = {
        let mut state_guard = state.lock().await;
        if state_guard.closing {
            return Err("Host is shutting down".into());
        }
        let limit = if read_only { 16 } else { 64 };
        if state_guard.clients.values().filter(|client| client.read_only == read_only).count() >= limit {
            return Err("Client limit reached".into());
        }
        let id = state_guard.next_id();
        if hello.mac_webview && !read_only && hello.client_type == ClientType::Viewer {
            if let Some(view) = hello.view_id.as_deref() {
                state_guard.bindings.track_native(id, view);
            }
        }
        state_guard.clients.insert(
            id,
            ClientState {
                client_type: hello.client_type.clone(),
                view_id: hello.view_id.clone(),
                browser_session: if hello.client_type == ClientType::Viewer && !read_only { hello.browser_session.clone() } else { None },
                scene_id: hello.scene_id.clone(),
                scene_refs: HashSet::new(),
                sender: sender.clone(),
                pending_upload: None,
                authenticated: false, ended: ended.clone(), snapshot_end: false,
                viewer_initialized: false, camera_v2: false, model_status: false, camera_input_since: 0,
                read_only,
            },
        );
        id
    };

    let mut connection = ConnectionGuard { state: state.clone(), client_id, writer: None };
    log_event(
        &state,
        "info",
        "client_connected",
        json!({
            "client_id": client_id,
            "type": match hello.client_type {
                ClientType::Protocol => "protocol",
                ClientType::Viewer => "viewer",
            },
            "view_id": hello.view_id,
        }),
    )
    .await;

    let (mut ws_sender, mut ws_receiver) = ws_stream.split();
    let mut outgoing = receiver;

    if dynamic { state.lock().await.shares.dynamic.insert(client_id); }
    let mut reader_cancelled = sender.cancel.subscribe();
    let writer_state = state.clone();
    let auth_deadline = time::Instant::now() + Duration::from_secs(5);
    let write_task = tokio::spawn(async move {
        loop {
            let (packet, _permit) = tokio::select! {
                biased;
                _ = cancelled.changed() => {
                    // Only emit a terminal close between packets. Never flush a partial transfer.
                    if ended.load(std::sync::atomic::Ordering::Acquire) {
                        use tokio_tungstenite::tungstenite::protocol::{CloseFrame,frame::coding::CloseCode};
                        let close = Message::Close(Some(CloseFrame {code: CloseCode::Library(4003),reason:"Share ended".into()}));
                        let _ = time::timeout(Duration::from_millis(100),ws_sender.send(close)).await;
                    }
                    break;
                }
                message = outgoing.recv() => match message {
                    Some(packet) => packet,
                    None => break,
                }
            };
            let result = tokio::select! {
                biased;
                _ = cancelled.changed() => break,
                result = packet.write(&mut ws_sender) => result,
            };
            if result.is_err() {
                writer_state.lock().await.cancel_client(client_id);
                break;
            }
        }
    });

    connection.writer = Some(write_task);
    loop {
        let authenticated = { state.lock().await.clients.get(&client_id).map_or(false, |c| c.authenticated) };
        let message = tokio::select! {
            _ = reader_cancelled.changed() => None,
            _ = time::sleep_until(auth_deadline), if !authenticated => None,
            message = ws_receiver.next() => message,
        };
        let Some(msg) = message else { break; };
        match msg {
            Ok(Message::Text(text)) => {
                handle_text_message(&state, client_id, text).await;
            }
            Ok(Message::Binary(data)) => {
                handle_binary_message(&state, client_id, data).await;
            }
            Ok(Message::Close(_)) => {
                break;
            }
            _ => {}
        }
    }

    if dynamic && *reader_cancelled.borrow() {
        if let Some(writer) = connection.writer.as_mut() {
            let _ = time::timeout(Duration::from_millis(120), writer).await;
        }
    }
    // A transport disconnect (including page refresh) does not destroy a view.
    // A pending native child close can now complete if this was the final page.
    let _dispatch = DISPATCH.lock().await;
    state.lock().await.remove_client(client_id);

    log_event(
        &state,
        "info",
        "client_disconnected",
        json!({ "client_id": client_id }),
    )
    .await;

    drop(connection);
    Ok(())
}

async fn handle_text_message(state: &SharedState, client_id: usize, text: String) {
    let _dispatch = DISPATCH.lock().await;
    if text.len() > 24 * 1024 * 1024 { return; }
    let (client_type, authenticated, read_only) = {
        let state_guard = state.lock().await;
        match state_guard.clients.get(&client_id) {
            Some(c) if !*c.sender.cancel.borrow() => (Some(c.client_type.clone()), c.authenticated, c.read_only),
            _ => (None, false, false),
        }
    };
    let Some(client_type) = client_type else {
        return;
    };

    if read_only && text.len() > 16 * 1024 { return; }

    let parsed: Value = match serde_json::from_str(&text) {
        Ok(value) => value,
        Err(_) => return,
    };

    // P0-2: Handle authentication for Protocol clients
    if !authenticated {
        if let Some(msg_type) = parsed.get("type").and_then(|v| v.as_str()) {
            if msg_type == "auth" {
                if let Some(token) = parsed.get("token").and_then(|v| v.as_str()) {
                    let allowed = {
                        let mut guard = state.lock().await;
                        if read_only {
                            guard.authorize_guest(client_id, token)
                        } else {
                            same_token(token, &guard.auth_token)
                        }
                    };
                    if allowed {
                        // Mark client as authenticated
                        {
                            let mut state_guard = state.lock().await;
                            if let Some(client) = state_guard.clients.get_mut(&client_id) {
                                client.authenticated = true;
                                client.snapshot_end = read_only && parsed["snapshot_end"] == true;
                                client.camera_v2 = parsed["camera_view_v2"].as_bool() == Some(true);
                                client.model_status = parsed["model_status"].as_bool() == Some(true);
                            }
                        }
                        // Send success response
                        send_auth_response(state, client_id, true, None).await;
                        log_event(state, "info", "client_authenticated", json!({ "client_id": client_id })).await;
                        let sender = state.lock().await.clients.get(&client_id).map(|c| c.sender.clone());
                        if sender.is_some() {
    if client_type == ClientType::Viewer {
        let bound_view = { state.lock().await.clients.get(&client_id).and_then(|c| c.view_id.clone()) };
        if let Some(view_id) = bound_view {
            let scene_id = {
                let state_guard = state.lock().await;
                state_guard.view_to_scene.get(&view_id).cloned()
            };
            if let Some(scene_id) = scene_id {
                {
                    let mut state_guard = state.lock().await;
                    if let Some(client) = state_guard.clients.get_mut(&client_id) {
                        client.scene_id = Some(scene_id.clone());
                    }
                }
                if send_init_and_snapshot(state, client_id, &view_id, &scene_id).await.is_ok() && !read_only {
                    broadcast_event_to_protocol(state, "viewer_ready", json!({ "view_id": view_id, "scene_id": scene_id })).await;
                }
            } else if !read_only {
                let status = json!({"type": "view_unavailable", "view_id": view_id});
                send_to_client(state, client_id, Message::Text(status.to_string())).await;
            }
        }
    }

                        }
                        return;
                    }
                }
                // Auth failed
                send_auth_response(state, client_id, false, Some("Invalid token")).await;
                log_event(state, "warn", "auth_failed", json!({ "client_id": client_id })).await;
                return;
            }
        }
        // Non-auth message from unauthenticated client - ignore
        log_event(state, "warn", "unauthenticated_message", json!({ "client_id": client_id })).await;
        return;
    }

    if matches!(parsed.get("type").and_then(Value::as_str), Some("cmd" | "event")) {
        {
            if let Some(error) = client_version_error(parsed.get("protocol_version").and_then(Value::as_str), PROTOCOL_VERSION) {
                if let Some(id) = parsed.get("id").and_then(Value::as_str) {
                    send_error_response(state, client_id, id, "ERR_PROTOCOL_VERSION", &error).await;
                } else {
                    state.lock().await.cancel_client(client_id);
                }
                return;
            }
        }
    }
    if read_only {
        if let Some(command) = parse_command_envelope(&parsed) {
            send_error_response(state, client_id, &command.id, "ERR_FORBIDDEN",
                "LAN viewers have read-only access").await;
        }
        return;
    }

    if client_type == ClientType::Viewer {
        if let Some(message_type) = parsed.get("type").and_then(|v| v.as_str()) {
            if message_type == "event" {
                if let Some(name) = parsed.get("name").and_then(|v| v.as_str()) {
                    let mut data = parsed.get("data").cloned().unwrap_or_else(|| json!({}));
                    {
                        let guard = state.lock().await;
                        if guard.bindings.presentations.get(&client_id).map(String::as_str)
                            .is_none_or(|p| Some(p) != parsed["presentation"].as_str()) { return; }
                    }
                    if name == "model_status_response" {
                        state.lock().await.answer_model_query(client_id, &data);
                        return;
                    }
                    if name == "camera_view_changed" {
                        let mut guard = state.lock().await;
                        let binding = guard.clients.get(&client_id)
                            .filter(|client| guard.viewer_has_snapshot(client))
                            .and_then(|client| Some((client.view_id.clone()?, client.camera_input_since)));
                        if let Some((view, since)) = binding {
                            if guard.captures.contains_key(&view) { return; }
                            // A legacy embedded Viewer may omit the View ID. Its input
                            // still needs the revision of a snapshot in this binding.
                            if data.get("view_id").is_some() && data["view_id"].as_str() != Some(&view) {
                                return;
                            }
                            if data.get("scene_id").is_some()
                                && data["scene_id"].as_str() != guard.view_to_scene.get(&view).map(String::as_str) {
                                return;
                            }
                            let command_revision = guard.view_camera_commands.get(&view).copied().unwrap_or(0);
                            let current = data["revision"].as_u64().is_some_and(|rev|
                                (since.max(command_revision)..=guard.revision).contains(&rev));
                            if current && guard.host.update_view_camera_from_renderer(&view, &data) {
                                guard.revision += 1;
                                let state = guard.host.view_snapshot(&view);
                                let msg = json!({"type":"sync","command":"set_camera_view",
                                    "args":{"camera_view":state["camera_view"]},"revision":guard.revision});
                                let packet = Outbound::new(vec![Message::Text(msg.to_string())], Vec::new(), None);
                                let peers: Vec<_> = guard.clients.iter().filter(|(id,c)| **id != client_id
                                    && guard.viewer_has_snapshot(c) && !c.read_only
                                    && c.view_id.as_deref() == Some(&view)).map(|(&id,_)| id).collect();
                                for id in peers { let _ = guard.enqueue_to_client(id, packet.clone()); }
                            }
                        }
                        return;
                    }
                    if !matches!(name, "picked" | "transformed" | "camera_pose_response" | "pick_config_response" | "pick_info_response" | "object_ready" | "object_failed" | "key_down" | "view_destroyed") { return; }
                    let mut guard = state.lock().await;
                    if !data.is_object() {
                        guard.cancel_client(client_id);
                        return;
                    }
                    let Some(client) = guard.clients.get(&client_id) else { return; };
                    if name == "view_destroyed" {
                        if client.view_id.is_none() || client.scene_id.is_some() { return; }
                    } else if !guard.viewer_has_snapshot(client) {
                        return;
                    }
                    if matches!(name, "picked" | "transformed" | "pick_info_response") {
                        let Some(scene_id) = client.view_id.as_ref().and_then(|id| guard.view_to_scene.get(id)) else { return; };
                        if !guard.host.annotate_interaction(scene_id, name, &mut data) { return; }
                    }
                    if let Some(t) = client.view_id.as_deref().and_then(|v| guard.target(v)) {
                        data["binding_epoch"] = t["epoch"].clone();
                    }
                    data.as_object_mut().unwrap().remove("_target");
                    data["view_id"] = json!(client.view_id);
                    data["scene_id"] = json!(client.scene_id);
                    drop(guard);
                    broadcast_event_to_protocol(state, name, data).await;
                }
                return;
            }
            if message_type == "cmd" {
                if let Some(cmd) = parse_command_envelope(&parsed) {
                    handle_viewer_command(state, client_id, cmd, parsed["presentation"].as_str()).await;
                } else if let Some(cmd_id) = parsed.get("id").and_then(|v| v.as_str()) {
                    send_error_response(state, client_id, cmd_id, "ERR_INVALID_ARGS", "Invalid protocol envelope.").await;
                }
                return;
            }
        }
        return;
    }

    let Some(command) = parse_command_envelope(&parsed) else {
        if let Some(cmd_id) = parsed.get("id").and_then(|v| v.as_str()) {
            send_error_response(state, client_id, cmd_id, "ERR_INVALID_ARGS", "Invalid protocol envelope.").await;
        }
        return;
    };

    handle_protocol_command(state, client_id, command).await;
}

async fn handle_binary_message(state: &SharedState, client_id: usize, data: Vec<u8>) {
    let _dispatch = DISPATCH.lock().await;
    // P0-2: Check authentication for Protocol clients before processing binary frames
    let (client_type, authenticated, pending) = {
        let mut state_guard = state.lock().await;
        match state_guard.clients.get_mut(&client_id) {
            Some(client) => (
                Some(client.client_type.clone()),
                client.authenticated,
                client.pending_upload.take(),
            ),
            None => (None, false, None),
        }
    };
    
    let Some(_client_type) = client_type else {
        return;
    };
    
    // Reject binary frames from unauthenticated Protocol clients
    if !authenticated {
        log_event(state, "warn", "binary_from_unauthenticated", json!({ "client_id": client_id })).await;
        return;
    }
    
    let Some(pending) = pending else {
        return;
    };

    if data.len() != pending.chunk_bytes {
        send_error_response(
            state,
            client_id,
            &pending.command_id,
            "ERR_BUFFER_SIZE_MISMATCH",
            &format!("Expected {} bytes, got {}", pending.chunk_bytes, data.len()),
        )
        .await;
        return;
    }

    let store_result = {
        let mut state_guard = state.lock().await;
        state_guard
            .host
            .store_buffer_data(&pending.buffer_id, pending.offset_bytes, &data)
    };
    match store_result {
        Ok(_) => {
            send_ok_response(state, client_id, &pending.command_id, json!({})).await;
        }
        Err(err) => {
            send_error_response(state, client_id, &pending.command_id, &err.code, &err.message).await;
        }
    }
}

fn same_token(candidate: &str, expected: &str) -> bool {
    candidate.len() == expected.len() && candidate.bytes().zip(expected.bytes())
        .fold(0, |difference, (a, b)| difference | (a ^ b)) == 0
}

fn lan_link(state: &mut ServerState, view: &str) -> Result<Value, HostError> {
    let (origin, ws_port) = state.lan_endpoint.clone().ok_or_else(||
        HostError::new("ERR_LAN_DISABLED", "LAN sharing is disabled for this runtime"))?;
    let scene = state.view_to_scene.get(view).cloned().ok_or_else(||
        HostError::new("ERR_NOT_FOUND", "View is not attached to a scene"))?;
    let grant = state.lan_grants.entry(view.to_owned())
        .or_insert_with(|| LanGrant { scene, token: generate_auth_token() });
    let mut url = url::Url::parse(&origin).map_err(|_| HostError::new("ERR_INTERNAL", "Invalid LAN Viewer address"))?;
    url.query_pairs_mut().append_pair("remote", "1").append_pair("view_id", view)
        .append_pair("ws_port", &ws_port.to_string());
    url.set_fragment(Some(&format!("token={}", grant.token)));
    Ok(json!({"url": url.to_string()}))
}

fn rendering_endpoint(state: &ServerState) -> Option<String> {
    let path = state.discovery_path.as_ref()?;
    let value = [path.clone(), discovery_record_path(path, state.port)]
        .into_iter().filter_map(|path| read_discovery_record(&path))
        .find(|value| value["pid"].as_u64() == Some(u64::from(std::process::id()))
            && value["token"].as_str() == Some(state.auth_token.as_str())
            && value["viewer_url"].is_string())?;
    let endpoint = url::Url::parse(value["viewer_url"].as_str()?).ok()?;
    if endpoint.scheme() != "http"
        || !matches!(endpoint.host_str(), Some("localhost" | "127.0.0.1" | "[::1]"))
        || !endpoint.username().is_empty() || endpoint.password().is_some()
        || endpoint.fragment().is_some() {
        return None;
    }
    Some(endpoint.to_string())
}

async fn handle_protocol_command(state: &SharedState, client_id: usize, mut command: CommandEnvelope) {
    let name = command.name.clone();

    // handle_text_message holds DISPATCH through check_target, execution and binding registration.
    let scope = {
        let mut guard = state.lock().await;
        guard.check_target(client_id, &mut command).and_then(|_| {
            if matches!(name.as_str(), "observe_view" | "allow_external_attach" | "check_binding") {
                guard.binding_command(client_id, &command).map(Some)
            } else { Ok(None) }
        })
    };
    match scope {
        Err(e) => return send_error_response(state, client_id, &command.id, &e.code, &e.message).await,
        Ok(Some(value)) => return send_ok_response(state, client_id, &command.id, value).await,
        Ok(None) => {}
    }
    if name == "present_view" {
        handle_present_view(state, client_id, &command).await;
        return;
    }

    if matches!(name.as_str(), "share_readonly" | "list_shares" | "revoke_share") {
        let result = state.lock().await.manage(state, &command);
        return match result {
            Ok(value) => send_ok_response(state, client_id, &command.id, value).await,
            Err(e) => send_error_response(state, client_id, &command.id, &e.code, &e.message).await,
        };
    }
    if name == "get_sharing_policy" {
        let policy = state.lock().await.policy.clone();
        return send_ok_response(state, client_id, &command.id, json!({"policy":policy})).await;
    }
    if name == "get_lan_view_link" {
        let result = {
            let mut guard = state.lock().await;
            match command.args["view_id"].as_str() {
                Some(view) => lan_link(&mut guard, view),
                None => Err(HostError::new("ERR_INVALID_ARGS", "view_id is required")),
            }
        };
        match result {
            Ok(link) => send_ok_response(state, client_id, &command.id, link).await,
            Err(error) => send_error_response(state, client_id, &command.id, &error.code, &error.message).await,
        }
        return;
    }

    if name == "get_model_status" {
        let result = state.lock().await.request_model_status(state, client_id, &command);
        if let Err(e) = result {
            send_error_response(state, client_id, &command.id, &e.code, &e.message).await;
        }
        return;
    }

    if name == "get_render_endpoint" {
        let endpoint = {
            let guard = state.lock().await;
            rendering_endpoint(&guard)
        };
        if let Some(url) = endpoint {
            send_ok_response(state, client_id, &command.id, json!({"viewer_url": url})).await;
        } else {
            send_error_response(state, client_id, &command.id, "ERR_RENDERER_UNAVAILABLE",
                "This runtime has no matching local Viewer endpoint").await;
        }
        return;
    }

    if name == "get_viewer_status" {
        let status = {
            let guard = state.lock().await;
            let ready = command.args["view_id"].as_str().is_some_and(|view| guard.viewer_ready(view));
            let mut status = json!({"ready": ready, "notifications": true});
            if let Some(port) = guard.control_port { status["control_port"] = json!(port); }
            status
        };
        send_ok_response(state, client_id, &command.id, status).await;
        return;
    }

    if name == "get_resource_counts" {
        let counts = {
            let guard = state.lock().await;
            let mut counts = guard.host.resource_counts(); counts["connections"] = json!(guard.clients.len()); counts
        };
        send_ok_response(state, client_id, &command.id, counts).await; return;
    }
    if name == "abandon_upload" {
        state.lock().await.abandon_upload(client_id, None, command.args["upload_id"].as_str());
        return send_ok_response(state, client_id, &command.id, json!({})).await;
    }
    if name == "upload_buffer_chunk" {
        handle_upload_buffer_chunk(state, client_id, &mut command).await;
        return;
    }

    // Handle shared memory buffer upload (local optimization)
    if name == "load_buffer_shm" {
        handle_load_buffer_shm(state, client_id, &command).await;
        return;
    }

    // ================== Viewer Registration Commands (Embedded UI) ==================
    
    // get_viewer_by_name: SDK queries for a named Viewer
    if name == "get_viewer_by_name" {
        let viewer_name = command.args.get("viewer_name")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        
        let result = {
            let state_guard = state.lock().await;
            state_guard.viewer_registry.get(viewer_name).cloned()
        };
        
        if let Some(viewer) = result {
            send_ok_response(state, client_id, &command.id, json!({
                "view_id": viewer.view_id,
                "scene_id": viewer.scene_id,
                "viewer_name": viewer.viewer_name,
            })).await;
        } else {
            send_error_response(state, client_id, &command.id, 
                "ERR_NOT_FOUND", 
                &format!("Viewer '{}' not registered", viewer_name)).await;
        }
        return;
    }
    
    // list_viewers: SDK queries all registered Viewers
    if name == "list_viewers" {
        let viewers: Vec<Value> = {
            let state_guard = state.lock().await;
            state_guard.viewer_registry.values().map(|v| {
                json!({
                    "viewer_name": v.viewer_name,
                    "view_id": v.view_id,
                    "scene_id": v.scene_id,
                })
            }).collect()
        };
        
        send_ok_response(state, client_id, &command.id, json!({
            "viewers": viewers,
        })).await;
        return;
    }

    if name == "set_widget_value" {
        command.args["source"] = json!("program");
    }

    let mut target_view_id = command
        .args
        .get("view_id")
        .and_then(|v| v.as_str())
        .map(|s| s.to_string());

    if matches!(name.as_str(), "set_widget_value" | "clear_scene") { target_view_id = None; }
    let viewer_query = matches!(name.as_str(), "get_camera_pose" | "get_pick_config" | "get_picked_info");
    if viewer_query {
        let available = {
            let guard = state.lock().await;
            target_view_id.as_ref().is_some_and(|view| !guard.captures.contains_key(view)
                && guard.clients.values().any(|c| !c.read_only && c.view_id.as_ref() == Some(view)
                    && guard.viewer_has_snapshot(c)))
        };
        if !available { send_error_response(state, client_id, &command.id, "ERR_VIEWER_UNAVAILABLE", "No initialized viewer for this view").await; return; }
        command.args["request_id"] = json!(format!("{}:{}", client_id, command.id));
    }
    let response = {
        let mut state_guard = state.lock().await;
        execute_protocol_command(&mut state_guard, client_id, &mut command)
    };

    match response {
        Ok(mut result) => {
            let target_scene_id = command
                .args
                .get("scene_id")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string());

            let widget_event = if name == "set_widget_value" { result.as_object_mut().and_then(|r| r.remove("event")) } else { None };
            if viewer_query { result["request_id"] = command.args["request_id"].clone(); }
            send_ok_response(state, client_id, &command.id, result.clone()).await;
            // Destruction must reach the current subscribers before their bindings are removed.
            if matches!(name.as_str(), "destroy_scene" | "destroy_view") {
                forward_sync_to_viewers(state, &command, &result, target_scene_id.as_deref(), target_view_id.as_deref()).await;
                handle_mapping_updates(state, client_id, &command, &result).await;
            } else {
                handle_mapping_updates(state, client_id, &command, &result).await;
                forward_sync_to_viewers(state, &command, &result, target_scene_id.as_deref(), target_view_id.as_deref()).await;
            }
            #[cfg(target_os = "macos")]
            if name == "get_camera_pose" {
                if let Some(view) = target_view_id.as_deref() {
                    let guard = state.lock().await;
                    for (&id, client) in &guard.clients {
                        if !client.read_only && client.view_id.as_deref() == Some(view) && guard.viewer_has_snapshot(client) {
                            guard.bindings.notify_native(view, id);
                        }
                    }
                }
            }
            if let Some(event) = widget_event { broadcast_widget_change(state, event).await; }
        }
        Err(err) => {
            send_error_response(state, client_id, &command.id, &err.code, &err.message).await;
        }
    }
}

fn valid_browser_session(label: &str) -> bool {
    !label.is_empty() && label.len() <= 128
        && label.bytes().all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b'-'))
}

async fn handle_present_view(state: &SharedState, client_id: usize, command: &CommandEnvelope) {
    let label = command.args.get("browser_session").and_then(Value::as_str);
    let view = command.args.get("view_id").and_then(Value::as_str);
    if command.args.as_object().map_or(true, |args| args.len() != 2)
        || label.map_or(true, |s| !valid_browser_session(s))
        || view.map_or(true, |v| v.trim().is_empty()) {
        send_error_response(state, client_id, &command.id, "ERR_INVALID_ARGS", "present_view requires a browser_session label and view_id").await;
        return;
    }
    let (label, view) = (label.unwrap(), view.unwrap());
    let presentation = {
        let mut guard = state.lock().await;
        present_view(&mut guard, label, view)
    };
    match presentation {
        Ok((scene, count)) => {
            for _ in 0..count {
                broadcast_event_to_protocol(state, "viewer_ready", json!({"view_id":view,"scene_id":scene})).await;
            }
            send_ok_response(state, client_id, &command.id, json!({"viewer_count":count})).await;
        }
        Err(err) => send_error_response(state, client_id, &command.id, &err.code, &err.message).await,
    }
}

fn present_view(state: &mut ServerState, label: &str, view: &str) -> Result<(String, usize), HostError> {
    let scene = state.view_to_scene.get(view).cloned()
        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Destination view does not exist"))?;
    if state.captures.contains_key(view) {
        return Err(HostError::new("ERR_INVALID_SCOPE", "A capture View cannot be presented"));
    }
    let ids: Vec<_> = state.clients.iter()
        .filter(|(_, client)| client.authenticated && client.client_type == ClientType::Viewer
            && !*client.sender.cancel.borrow() && client.browser_session.as_deref() == Some(label))
        .map(|(&id, _)| id).collect();
    for id in &ids {
        check_camera_viewer(state, &state.clients[id], view)?;
    }
    let mut previous_views = HashSet::new();
    for id in &ids {
        let client = state.clients.get_mut(id).unwrap();
        if client.view_id.as_deref() != Some(view) {
            if let Some(previous) = client.view_id.take().filter(|_| client.viewer_initialized && !client.read_only) {
                previous_views.insert(previous);
            }
            client.viewer_initialized = false;
        }
        client.view_id = Some(view.to_owned());
        client.scene_id = Some(scene.clone());
    }
    for previous in previous_views {
        state.publish_viewer_status(&previous, None);
    }
    if !ids.is_empty() { state.revision += 1; }
    let count = ids.into_iter()
        .filter(|&id| enqueue_view_snapshot(state, id, view, &scene).is_ok()).count();
    state.collect_unused();
    Ok((scene, count))
}

async fn handle_viewer_command(state: &SharedState, client_id: usize, mut command: CommandEnvelope, presentation: Option<&str>) {
    let (view_id, scene_id) = {
        let state_guard = state.lock().await;
        let client_info = match state_guard.clients.get(&client_id) {
            Some(info) => info,
            None => return,
        };
        let view_id = client_info.view_id.clone();
        let scene_id = view_id
            .as_ref()
            .and_then(|view| state_guard.view_to_scene.get(view).cloned());
        (view_id, scene_id)
    };

    for (key, bound) in [("view_id", &view_id), ("scene_id", &scene_id)] {
        if let Some(requested) = command.args.get(key) {
            if requested.as_str().is_none_or(str::is_empty)
                || (command.name != "register_viewer" || key != "scene_id")
                    && bound.as_ref().is_some_and(|b| requested.as_str() != Some(b.as_str())) {
                send_error_response(state, client_id, &command.id, "ERR_INVALID_SCOPE", "Viewer cannot change its scope").await;
                return;
            }
        }
    }
    let read_only_command = matches!(command.name.as_str(),
        "get_camera_controls" | "get_view_config" | "get_scene_snapshot" |
        "get_widget" | "list_widgets" | "get_camera_view" | "get_display_state");
    if !read_only_command && command.name != "register_viewer" && !matches!(command.name.as_str(),
        "set_transform" | "set_object_transforms" | "set_camera_pose" | "set_camera_controls" |
        "set_view_config" | "set_widget_value" | "set_camera_view" |
        "set_view" | "reset_camera" | "set_render_mode" | "set_performance_mode" |
        "set_pick_config" | "clear_pick_highlight" | "attach_gizmo" | "set_gizmo_mode" | "detach_gizmo") {
        send_error_response(state, client_id, &command.id, "ERR_FORBIDDEN", "Command is not allowed for a viewer").await; return;
    }
    // ================== Viewer Registration (Embedded UI) ==================
    // Viewer clients can register themselves with a name
    if command.name == "register_viewer" {
        let Some(name) = command.args["viewer_name"].as_str().filter(|name| !name.is_empty()) else {
            send_error_response(state, client_id, &command.id, "ERR_INVALID_ARGS", "viewer_name is required").await;
            return;
        };
        let requested_scene = command.args["scene_id"].as_str();
        let registration = {
            let mut guard = state.lock().await;
            register_viewer(&mut guard, client_id, name, view_id.as_deref(), requested_scene)
                .map(|(view, scene, changed)| {
                    let response = ok_response(&command.id,
                        json!({"view_id":view,"scene_id":scene,"viewer_name":name}));
                    let _ = guard.enqueue_to_client(client_id, Outbound::new(vec![response], Vec::new(), None));
                    let ready = enqueue_view_snapshot(&mut guard, client_id, &view, &scene).is_ok();
                    (view, scene, changed && ready)
                })
        };
        match registration {
            Ok((view, scene, true)) => broadcast_event_to_protocol(
                state, "viewer_ready", json!({"view_id":view,"scene_id":scene})).await,
            Ok(_) => (),
            Err(error) => send_error_response(state, client_id, &command.id, &error.code, &error.message).await,
        }
        return;
    }

    if view_id.is_none() || scene_id.is_none() {
        send_error_response(state, client_id, &command.id, "ERR_INVALID_SCOPE", "Register viewer first").await; return;
    }
    if command.args.get("scene_id").is_none() {
        if let Some(scene_id) = &scene_id {
            if let Some(map) = command.args.as_object_mut() {
                map.insert("scene_id".to_string(), Value::String(scene_id.clone()));
            }
        }
    }
    if command.args.get("view_id").is_none() {
        if let Some(view_id) = &view_id {
            if let Some(map) = command.args.as_object_mut() {
                map.insert("view_id".to_string(), Value::String(view_id.clone()));
            }
        }
    }

    if command.name == "set_widget_value" {
        command.args["source"] = json!("user");
        command.args["emit"] = json!(true);
    }

    let response = {
        let mut guard = state.lock().await;
        // A View can be rebound while this command waits for the Host lock.
        // Validate its current binding and readiness where the command executes.
        let current = guard.clients.get(&client_id).filter(|client|
            client.view_id == view_id && client.scene_id == scene_id
                && client.view_id.as_ref().and_then(|view| guard.view_to_scene.get(view)) == scene_id.as_ref());
        match current {
            None => Err(HostError::new("ERR_INVALID_SCOPE", "Viewer binding changed")),
            Some(client) if !read_only_command && !guard.viewer_has_snapshot(client) =>
                Err(HostError::new("ERR_VIEWER_UNAVAILABLE", "Viewer initialization is required")),
            Some(_) if !read_only_command && guard.bindings.presentations.get(&client_id)
                .is_none_or(|p| Some(p.as_str()) != presentation) => Err(HostError::new(
                    "ERR_VIEW_REBOUND", "Presentation changed. Apply the latest snapshot or upgrade the Viewer.")),
            Some(_) => execute_protocol_command(&mut guard, client_id, &mut command),
        }
    };
    match response {
        Ok(mut result) => {
            let widget_event = if command.name == "set_widget_value" { result.as_object_mut().and_then(|r| r.remove("event")) } else { None };
            let target_view = if matches!(command.name.as_str(), "set_transform" | "set_object_transforms" | "set_widget_value") { None } else { view_id.as_deref() };
            forward_sync_to_viewers(state, &command, &result, scene_id.as_deref(), target_view).await;
            send_ok_response(state, client_id, &command.id, result).await;
            if let Some(event) = widget_event { broadcast_widget_change(state, event).await; }
        }
        Err(err) => {
            send_error_response(state, client_id, &command.id, &err.code, &err.message).await;
        }
    }
}

async fn handle_upload_buffer_chunk(state: &SharedState, client_id: usize, command: &mut CommandEnvelope) {
    let args = command.args.as_object().cloned().unwrap_or_default();
    let buffer_id = args.get("buffer_id").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let offset_bytes = args.get("offset_bytes").and_then(|v| v.as_u64()).unwrap_or(0) as usize;
    let chunk_bytes = args.get("chunk_bytes").and_then(|v| v.as_u64()).unwrap_or(0) as usize;

    if buffer_id.is_empty() || chunk_bytes == 0 || chunk_bytes > 16 * 1024 * 1024 {
        send_error_response(
            state,
            client_id,
            &command.id,
            "ERR_INVALID_ARGS",
            "buffer_id and chunk_bytes are required",
        )
        .await;
        return;
    }

    if let Some(data_base64) = args.get("data_base64").and_then(|v| v.as_str()) {
        match BASE64.decode(data_base64) {
            Ok(data) => {
                if data.len() != chunk_bytes {
                    send_error_response(
                        state,
                        client_id,
                        &command.id,
                        "ERR_BUFFER_SIZE_MISMATCH",
                        &format!("Expected {} bytes, got {}", chunk_bytes, data.len()),
                    )
                    .await;
                    return;
                }
                let store_result = {
                    let mut state_guard = state.lock().await;
                    state_guard
                        .host
                        .store_buffer_data(&buffer_id, offset_bytes, &data)
                };
                match store_result {
                    Ok(_) => {
                        send_ok_response(state, client_id, &command.id, json!({})).await;
                    }
                    Err(err) => send_error_response(state, client_id, &command.id, &err.code, &err.message).await,
                }
            }
            Err(_) => {
                send_error_response(state, client_id, &command.id, "ERR_INVALID_ARGS", "Base64 decode failed").await;
            }
        }
        return;
    }

    let pending = PendingUpload {
        buffer_id,
        offset_bytes,
        chunk_bytes,
        command_id: command.id.clone(),
    };

    let mut already_pending = false;
    {
        let mut state_guard = state.lock().await;
        if let Some(client) = state_guard.clients.get_mut(&client_id) {
            if client.pending_upload.is_some() {
                already_pending = true;
            } else {
                client.pending_upload = Some(pending.clone());
            }
        }
    }

    if already_pending {
        send_error_response(
            state,
            client_id,
            &command.id,
            "ERR_BUFFER_UPLOAD_CONFLICT",
            "Previous buffer upload is still pending; wait for it to finish.",
        )
        .await;
        return;
    }

    schedule_upload_timeout(state.clone(), client_id, pending);
}

/// Handle shared memory buffer upload (local optimization for large data).
/// Python writes data to shared memory, we read it directly without network transfer.
async fn handle_load_buffer_shm(state: &SharedState, client_id: usize, command: &CommandEnvelope) {
    send_error_response(state, client_id, &command.id, "ERR_UNSUPPORTED", "Shared memory upload disabled; use chunked WebSocket upload").await;
}

async fn handle_mapping_updates(state: &SharedState, _client_id: usize, command: &CommandEnvelope, result: &Value) {
    if command.name == "create_view" || command.name == "attach_scene" {
        let view_id = result.get("view_id").and_then(|v| v.as_str());
        let scene_id = result.get("scene_id").and_then(|v| v.as_str());
        if let (Some(view_id), Some(scene_id)) = (view_id, scene_id) {
            let recipients = {
                let mut guard = state.lock().await;
                map_view_to_scene(&mut guard, view_id, scene_id);
                if guard.captures.contains_key(view_id) { return; }
                let mut ids: Vec<usize> = guard.clients.iter()
                    .filter(|(_, c)| c.authenticated && !c.read_only && c.client_type == ClientType::Viewer
                        && !*c.sender.cancel.borrow() && c.view_id.as_deref() == Some(view_id))
                    .map(|(id, _)| *id).collect();
                if ids.is_empty() {
                    if let Some((&id, _)) = guard.clients.iter().find(|(_, c)| c.authenticated && !c.read_only
                        && c.client_type == ClientType::Viewer && !*c.sender.cancel.borrow()
                        && c.view_id.is_none() && check_camera_viewer(&guard, c, view_id).is_ok()) {
                        ids.push(id);
                    }
                }
                for id in &ids {
                    let client = guard.clients.get_mut(id).unwrap();
                    if client.scene_id.as_deref() != Some(scene_id) {
                        client.viewer_initialized = false;
                    }
                    client.view_id = Some(view_id.to_string());
                    client.scene_id = Some(scene_id.to_string());
                }
                // Install the snapshot before exposing a changed binding to
                // event handlers, without publishing a temporary disconnect.
                let initialized = ids.into_iter()
                    .filter(|&id| enqueue_view_snapshot(&mut guard, id, view_id, scene_id).is_ok())
                    .count();
                guard.publish_viewer_status(view_id, None);
                initialized
            };
            for _ in 0..recipients {
                broadcast_event_to_protocol(state, "viewer_ready", json!({ "view_id": view_id, "scene_id": scene_id })).await;
            }
        }
    }

    if command.name == "destroy_scene" {
        if let Some(scene_id) = command.args.get("scene_id").and_then(|v| v.as_str()) {
            let mut state_guard = state.lock().await;
            state_guard.forget_scene(scene_id);
            let removed_views: HashSet<String> = state_guard
                .view_to_scene
                .iter()
                .filter(|(view, value)| value.as_str() == scene_id && !state_guard.captures.contains_key(*view))
                .map(|(view_id, _)| view_id.clone())
                .collect();
            for view in &removed_views {
                revoke_lan_view(&mut state_guard, view);
            }
            state_guard.viewer_registry.retain(|_, registered| !removed_views.contains(&registered.view_id));
            state_guard
                .view_to_scene
                .retain(|view, _| !removed_views.contains(view));
            for client in state_guard.clients.values_mut() {
                if let Some(view_id) = &client.view_id {
                    if removed_views.contains(view_id) {
                        client.scene_id = None;
                        client.viewer_initialized = false;
                    }
                }
                client.scene_refs.remove(scene_id);
            }
            for view in removed_views {
                state_guard.publish_viewer_status(&view, Some(scene_id));
            }
        }
    }

    if command.name == "destroy_view" {
        if let Some(view_id) = command.args.get("view_id").and_then(|v| v.as_str()) {
            let mut state_guard = state.lock().await;
            state_guard.forget_view(view_id);
            revoke_lan_view(&mut state_guard, view_id);
            let scene = state_guard.view_to_scene.remove(view_id);
            state_guard.view_camera_commands.remove(view_id);
            state_guard.captures.remove(view_id);
            state_guard.viewer_registry.retain(|_, registered| registered.view_id != view_id);
            for client in state_guard.clients.values_mut() {
                if client.view_id.as_deref() == Some(view_id) {
                    client.scene_id = None;
                    client.viewer_initialized = false;
                }
            }
            state_guard.publish_viewer_status(view_id, scene.as_deref());
        }
    }
    if matches!(command.name.as_str(), "destroy_view" | "attach_scene" | "destroy_scene") {
        state.lock().await.collect_unused();
    }
}

fn register_viewer(
    state: &mut ServerState,
    client_id: usize,
    name: &str,
    requested_view: Option<&str>,
    requested_scene: Option<&str>,
) -> Result<(String, String, bool), HostError> {
    let registered = state.viewer_registry.get(name);
    if let (Some(existing), Some(requested)) = (registered, requested_view) {
        if existing.view_id != requested {
            return Err(HostError::new("ERR_INVALID_SCOPE", "Viewer name belongs to another view"));
        }
    }
    let existing_view = registered.map(|viewer| viewer.view_id.as_str()).or(requested_view);
    if let Some(view) = existing_view {
        if state.captures.contains_key(view) {
            return Err(HostError::new("ERR_INVALID_SCOPE", "A capture View cannot be registered"));
        }
        check_camera_viewer(state, &state.clients[&client_id], view)?;
    }
    let binding = existing_view.and_then(|view| state.view_to_scene.get(view).map(|scene| (view, scene)));
    let (view, scene) = if let Some((view, scene)) = binding {
        // Re-registration can carry stale application props after an explicit attach_scene.
        if registered.is_none() && requested_scene.is_some_and(|requested| requested != scene) {
            return Err(HostError::new("ERR_INVALID_SCOPE", "View is already bound to another scene"));
        }
        (view.to_owned(), scene.clone())
    } else if let Some(view) = existing_view.filter(|view| state.host.has_view(view)) {
        let scene = match requested_scene {
            Some(scene) => scene.to_owned(),
            None => state.host.handle_command("create_scene", &mut json!({}))?["scene_id"]
                .as_str().unwrap().to_owned(),
        };
        state.host.handle_command("attach_scene", &mut json!({"view_id":view,"scene_id":scene}))?;
        (view.to_owned(), scene)
    } else {
        let mut args = json!({});
        if let Some(view) = existing_view { args["view_id"] = json!(view); }
        if let Some(scene) = requested_scene { args["scene_id"] = json!(scene); }
        let result = state.host.handle_command("create_view", &mut args)?;
        (result["view_id"].as_str().unwrap().to_owned(), result["scene_id"].as_str().unwrap().to_owned())
    };
    state.viewer_registry.insert(name.to_owned(), RegisteredViewer {
        viewer_name: name.to_owned(), view_id: view.clone(), scene_id: scene.clone(), client_id: client_id as u64,
    });
    state.register_binding(&view, &scene, None);
    map_view_to_scene(state, &view, &scene);
    let client = state.clients.get_mut(&client_id).expect("registered socket exists");
    let changed = client.view_id.as_ref() != Some(&view) || client.scene_id.as_ref() != Some(&scene);
    let previous = client.view_id.clone().filter(|_| changed && client.viewer_initialized);
    if changed {
        client.viewer_initialized = false;
        state.revision += 1;
    }
    client.view_id = Some(view.clone());
    client.scene_id = Some(scene.clone());
    if let Some(previous) = previous {
        state.publish_viewer_status(&previous, None);
    }
    Ok((view, scene, changed))
}

fn map_view_to_scene(state: &mut ServerState, view: &str, scene: &str) {
    let previous = state.view_to_scene.insert(view.to_owned(), scene.to_owned());
    for registered in state.viewer_registry.values_mut().filter(|entry| entry.view_id == view) {
        registered.scene_id = scene.to_owned();
    }
    if previous.as_deref().is_some_and(|old| old != scene) {
        revoke_lan_view(state, view);
    }
}

fn revoke_lan_view(state: &mut ServerState, view: &str) {
    state.prune(|_, v| v == view);
    state.lan_grants.remove(view);
    for client in state.clients.values_mut() {
        if client.read_only && client.view_id.as_deref() == Some(view) {
            client.authenticated = false;
            client.sender.cancel.send_replace(true);
        }
    }
}

fn lan_display_message(message: &Value) -> bool {
    if message["type"].as_str() == Some("cmd") {
        return message["name"].as_str() == Some("upload_buffer_chunk");
    }
    matches!(message["command"].as_str(), Some(
        "create_buffer" | "add_node" | "add_primitive" | "add_points" | "add_lines" |
        "add_mesh" | "load_mesh" | "add_instances" | "update_instances" | "update_points" |
        "add_text_3d" | "update_text_3d" | "remove_text_3d" |
        "add_text_2d" | "update_text_2d" | "remove_text_2d" |
        "set_transform" | "set_object_transforms" | "set_parent" | "set_geometry_scale" |
        "set_color" | "set_alpha" | "set_visible" | "set_object_colors" | "set_object_alphas" |
        "set_object_visibilities" | "set_object_metadata" | "clone_object" | "remove_object" |
        "remove_objects" | "clear_scene" | "destroy_scene" | "set_environment" | "set_view_config" | "set_performance_mode" | "set_render_mode" |
        "set_keyboard_shortcuts"
    ))
}

fn redact_guest(value: &mut Value) {
    match value {
        Value::Object(map) => {
            for field in ["tags","_target","_callback","manager_key","token","binding_epoch","view_key","scene_key"] {
                map.remove(field);
            }
            // A URL containing credentials cannot be replayed safely without them.
            if map.get("url").and_then(Value::as_str).is_some_and(|s|
                s.contains(['?', '#']) || url::Url::parse(s).is_ok_and(|u|
                    !u.username().is_empty() || u.password().is_some() || u.scheme()=="file")) {
                map.insert("url".into(), json!("blocked.private"));
            }
            for child in map.values_mut() { redact_guest(child); }
        }
        Value::Array(values) => values.iter_mut().for_each(redact_guest),
        _ => {}
    }
}

async fn forward_sync_to_viewers(
    state: &SharedState,
    command: &CommandEnvelope,
    result: &Value,
    target_scene_id: Option<&str>,
    target_view_id: Option<&str>,
) {
    // Host-only reads have no viewer side effects or synchronization frames.
    if (command.name.starts_with("get_") || command.name.starts_with("list_") || command.name.starts_with("is_"))
        && !matches!(command.name.as_str(), "get_camera_pose" | "get_pick_config" | "get_picked_info") { return; }
    // Uploads stay on Host until attached to geometry. Never broadcast unrelated producer buffers.
    if matches!(command.name.as_str(), "create_buffer" | "free_buffer") { return; }
    let (revision, buffers) = {
        let guard = state.lock().await;
        let buffers = if matches!(command.name.as_str(), "add_points" | "add_lines" | "add_mesh" | "add_instances" | "update_instances" | "update_points") {
            guard.host.command_buffers(&command.args).into_iter()
                .map(|(id, descriptor, data)| BufferTransfer { id, descriptor: Some(descriptor), data })
                .collect()
        } else { Vec::new() };
        (guard.revision, buffers)
    };
    let mut message = json!({
        "revision": revision,
        "type": "sync",
        "command": command.name,
        "args": command.args,
        "result": result
    });
    let lan_visible = lan_display_message(&message);
    let packet = Outbound::new(Vec::new(), buffers, Some(Message::Text(message.to_string())));
    let guest = if lan_visible && state.lock().await.clients.values().any(|c| c.read_only) {
        redact_guest(&mut message);
        Some(Outbound::new(Vec::new(), packet.buffers.clone(), Some(Message::Text(message.to_string()))))
    } else { None };
    // Existing LAN pages mirror the owner's shortcuts. Timed invitations never do.
    let legacy_only = command.name == "set_keyboard_shortcuts";
    forward_to_viewers(state, packet, guest, legacy_only, target_scene_id, target_view_id).await;
}

async fn forward_to_viewers(
    state: &SharedState,
    packet: Arc<Outbound>,
    guest: Option<Arc<Outbound>>,
    legacy_only: bool,
    target_scene_id: Option<&str>,
    target_view_id: Option<&str>,
) {
    let mut state_guard = state.lock().await;
    let recipients: Vec<_> = {
        state_guard
            .clients
            .iter()
            .filter_map(|(&id, client)| {
                if !state_guard.viewer_has_snapshot(client) {
                    return None;
                }
                if client.view_id.as_ref().is_some_and(|view| state_guard.captures.contains_key(view)) {
                    return None; // A capture renders its immutable snapshot.
                }
                if client.read_only {
                    let view = client.view_id.as_deref()?;
                    let bound = state_guard.view_to_scene.get(view)?;
                    if !state_guard.guest_allowed(id, view, bound)
                        || guest.is_none()
                        || (legacy_only && state_guard.shares.dynamic.contains(&id))
                        || (target_scene_id.is_none() && target_view_id.is_none())
                        || target_scene_id.is_some_and(|scene| scene != bound) {
                        return None;
                    }
                }
                if let Some(view_id) = target_view_id {
                    if client.view_id.as_deref() != Some(view_id) {
                        return None;
                    }
                } else if let Some(scene_id) = target_scene_id {
                    let view_id = client.view_id.as_deref()?;
                    let mapped_scene = state_guard.view_to_scene.get(view_id)?;
                    if mapped_scene != scene_id {
                        return None;
                    }
                }
                Some(id)
            })
            .collect()
    };
    for id in recipients {
        let outgoing = if state_guard.clients[&id].read_only { guest.as_ref().unwrap() } else { &packet };
        let _ = state_guard.enqueue_to_client(id, outgoing.clone());
    }
}


async fn broadcast_widget_change(state: &SharedState, mut data: Value) {
    if data.is_null() { return; }
    data["revision"] = json!(state.lock().await.revision);
    broadcast_event_to_protocol(state, "widget_changed", data).await;
}

async fn broadcast_event_to_protocol(state: &SharedState, name: &str, data: Value) {
    state.lock().await.broadcast_protocol_event(name, data);
}

fn snapshot_packet(
    state: &ServerState, view_id: &str, scene_id: &str, read_only: bool, trusted: bool, snapshot_end: bool, presentation: &str,
) -> Result<Arc<Outbound>, HostError> {
    let snapshot = state.host.build_scene_snapshot(scene_id)?;
    let binaries = collect_snapshot_binaries(state, &snapshot);
    let mut view = state.host.view_snapshot(view_id);
    if read_only {
        view["camera_view"] = state.host.camera_view(view_id)?;
        if trusted {
            // Only the world camera and optics belong to the shared presentation.
            // Keep the browser's own input defaults, including its platform mouse preset.
            view["camera_controls"] = json!({});
            view["keyboard_shortcuts"] = json!(true);
        }
    }
    let init = json!({"type":"init","trusted":trusted,"snapshot_end":snapshot_end, "view_id":view_id, "scene_id":scene_id, "read_only":read_only});
    let mut controls = view["camera_controls"].clone();
    if let Some(fov) = view["camera_view"]["projection"].get("fov") {
        controls["fov"] = fov.clone(); // Older 0.5 viewers apply the legacy snapshot fields.
    }
    let mut message = json!({
        "type":"scene_snapshot", "revision":state.revision, "presentation":presentation,
        "binding_epoch":state.target(view_id).map(|t| t["epoch"].clone()),
        "environment":snapshot.environment, "scene_id":snapshot.scene_id, "objects":snapshot.objects, "buffers":snapshot.buffers,
        "widgets":if read_only { Vec::new() } else { snapshot.widgets },
        "view_config":view["view_config"], "camera_controls":controls, "overlays":view["overlays"],
        "camera_pose":view["camera_pose"], "camera_view":view["camera_view"],
        "render_mode":view["render_mode"], "keyboard_shortcuts":view["keyboard_shortcuts"],
        "pick_config": if read_only { json!({}) } else { view["pick_config"].clone() },
    });
    if read_only { redact_guest(&mut message); }
    let end = snapshot_end.then(|| Message::Text(json!({"type":"snapshot_end"}).to_string()));
    Ok(Outbound::new(vec![Message::Text(init.to_string()), Message::Text(message.to_string())], binaries, end))
}

fn execute_protocol_command(
    state: &mut ServerState, client_id: usize, command: &mut CommandEnvelope,
) -> Result<Value, HostError> {
    if command.name == "set_camera_view" {
        let camera = &command.args["camera_view"];
        let advanced = camera.get("position").is_some()
            || camera.get("reference_frame").is_some_and(|v| !v.is_null())
            || camera.get("clipping").is_some_and(|v| v != "auto")
            || camera.get("projection").is_some_and(|v| v["type"] != "perspective");
        if advanced && state.clients.values().any(|c| c.authenticated && c.viewer_initialized
            && c.client_type == ClientType::Viewer && !c.camera_v2
            && c.view_id.as_deref() == command.args["view_id"].as_str()) {
            return Err(HostError::new("ERR_UNSUPPORTED", "Update the Viewer to use these camera settings"));
        }
    }
    if command.name == "attach_scene" && command.args["view_id"].as_str().is_some_and(|view| state.captures.contains_key(view)) {
        return Err(HostError::new("ERR_INVALID_SCOPE", "A capture View has a frozen scene"));
    }
    let capture = command.name == "create_view" && command.args.get("capture_from").is_some();
    let mut result = state.host.handle_command(&command.name, &mut command.args)?;
    if command.name == "destroy_view" {
        if let Some(port) = state.control_port { result["control_port"] = json!(port); }
        result["viewer_online"] = json!(command.args["view_id"].as_str().is_some_and(|v| state.viewer_ready(v)));
    }
    if capture {
        let view = result["view_id"].as_str().unwrap();
        let scene = result["scene_id"].as_str().unwrap();
        let packet = snapshot_packet(state, view, scene, false, false, false, "")?;
        let queued: usize = state.captures.values().map(|(_,packet)| packet.bytes).sum();
        if packet.bytes.saturating_add(queued) > CLIENT_QUEUE_BYTES {
            state.host.handle_command("destroy_view", &mut json!({"view_id":view}))?;
            return Err(HostError::new("ERR_RESOURCE_LIMIT", "Too much scene data in pending captures"));
        }
        state.captures.insert(view.into(), (client_id,packet));
    }
    let name = command.name.as_str();
    if !name.starts_with("get_") && !name.starts_with("list_") && !name.starts_with("is_") {
        state.revision += 1;
    }
    state.note_camera_command(command);
    state.record_command(client_id, command, &mut result);
    // Still under the dispatch lock. Expose only the comparison value, never the keys.
    if name == "get_display_state" {
        if let Some(target) = command.args["view_id"].as_str().and_then(|v| state.target(v)) {
            result["binding_epoch"] = target["epoch"].clone();
        }
    }
    if name == "get_scene_snapshot" { result["revision"] = json!(state.revision); }
    Ok(result)
}

fn check_camera_viewer(state: &ServerState, client: &ClientState, view_id: &str) -> Result<(), HostError> {
    if !client.camera_v2 && state.host.needs_camera_v2(view_id) {
        return Err(HostError::new("ERR_UNSUPPORTED", "Update this Viewer for the camera settings"));
    }
    Ok(())
}

async fn send_init_and_snapshot(
    state: &SharedState, client_id: usize, view_id: &str, scene_id: &str,
) -> Result<(), HostError> {
    let mut guard = state.lock().await;
    enqueue_view_snapshot(&mut guard, client_id, view_id, scene_id)
}

fn enqueue_view_snapshot(
    guard: &mut ServerState, client_id: usize, view_id: &str, scene_id: &str,
) -> Result<(), HostError> {
    let client = guard.clients.get(&client_id)
        .filter(|c| c.authenticated && c.client_type == ClientType::Viewer
            && c.view_id.as_deref() == Some(view_id) && c.scene_id.as_deref() == Some(scene_id))
        .ok_or_else(|| HostError::new("ERR_INVALID_SCOPE", "Authenticated viewer binding required"))?;
    let read_only = client.read_only;
    if read_only && !guard.guest_allowed(client_id, view_id, scene_id) {
        return Err(HostError::new("ERR_FORBIDDEN", "LAN view link was revoked"));
    }
    if let Err(error) = check_camera_viewer(guard, client, view_id) {
        let msg = json!({"type":"view_unavailable","view_id":view_id,"error":error.message});
        let _ = guard.enqueue_to_client(client_id, Outbound::new(
            vec![Message::Text(msg.to_string())], Vec::new(), None));
        return Err(error);
    }
    let presentation = bindings::identity();
    let packet = if let Some((_, packet)) = guard.captures.get(view_id) {
        packet.clone()
    } else {
        snapshot_packet(guard, view_id, scene_id, read_only, guard.shares.dynamic.contains(&client_id), client.snapshot_end, &presentation)?
    };
    guard.enqueue_to_client(client_id, packet)
        .map_err(|_| HostError::new("ERR_VIEWER_DISCONNECTED", "Viewer cannot keep up with its scene"))?;
    if let Some(client) = guard.clients.get_mut(&client_id) {
        guard.bindings.presentations.insert(client_id, presentation);
        client.viewer_initialized = true;
        client.camera_input_since = guard.revision;
        if !read_only { guard.publish_viewer_status(view_id, None); }
    }
    Ok(())
}

fn collect_snapshot_binaries(state: &ServerState, snapshot: &SceneSnapshot) -> Vec<BufferTransfer> {
    snapshot.buffers.iter().filter_map(|(id, info)| {
        if info.data_base64.is_some() { return None; }
        state.host.shared_buffer_data(id)
            .map(|data| BufferTransfer { id: id.clone(), descriptor: None, data })
    }).collect()
}

fn ok_response(id: &str, result: Value) -> Message {
    let payload = json!({
        "protocol_version": PROTOCOL_VERSION,
        "type": "resp",
        "id": id,
        "ok": true,
        "result": result,
        "error": null
    });
    Message::Text(payload.to_string())
}

async fn send_ok_response(state: &SharedState, client_id: usize, id: &str, result: Value) {
    send_to_client(state, client_id, ok_response(id, result)).await;
}

async fn send_error_response(
    state: &SharedState,
    client_id: usize,
    id: &str,
    code: &str,
    message: &str,
) {
    send_to_client(state, client_id, error_response(id, code, message)).await;
}

fn error_response(id: &str, code: &str, message: &str) -> Message {
    let payload = json!({
        "protocol_version": PROTOCOL_VERSION,
        "type": "resp",
        "id": id,
        "ok": false,
        "result": null,
        "error": { "code": code, "message": message }
    });
    Message::Text(payload.to_string())
}

// P0-2: Send authentication response
async fn send_auth_response(state: &SharedState, client_id: usize, success: bool, error_msg: Option<&str>) {
    let payload = if success {
        json!({
            "protocol_version": PROTOCOL_VERSION,
            "type": "auth_resp",
            "ok": true
        })
    } else {
        json!({
            "protocol_version": PROTOCOL_VERSION,
            "type": "auth_resp",
            "ok": false,
            "error": error_msg.unwrap_or("Authentication failed")
        })
    };
    send_to_client(state, client_id, Message::Text(payload.to_string())).await;
}

async fn send_to_client(state: &SharedState, client_id: usize, message: Message) {
    let packet = Outbound::new(vec![message], Vec::new(), None);
    let mut guard = state.lock().await;
    if guard.clients.contains_key(&client_id) && guard.enqueue_to_client(client_id, packet).is_err() {
        drop(guard);
        log_event(state, "warn", "client_backpressure_disconnect", json!({ "client_id": client_id })).await;
    }
}

async fn log_event(state: &SharedState, level: &str, msg: &str, fields: Value) {
    let writer = {
        let guard = state.lock().await;
        guard.log_writer.clone()
    };
    if let Some(writer) = writer {
        writer.log(level, msg, fields);
    }
}

fn parse_command_envelope(value: &Value) -> Option<CommandEnvelope> {
    if value.get("type").and_then(|v| v.as_str()) != Some("cmd") {
        return None;
    }
    let id = value.get("id").and_then(|v| v.as_str())?.to_string();
    let name = value.get("name").and_then(|v| v.as_str())?.to_string();
    let args = value.get("args").cloned().unwrap_or_else(|| json!({}));
    if !args.is_object() { return None; }
    Some(CommandEnvelope { id, name, args })
}

fn parse_client_hello(req: &Request) -> ClientHello {
    let mut hello = ClientHello::default();
    // Lifecycle hint only. Authentication and origin checks are unchanged.
    hello.mac_webview = cfg!(target_os = "macos") &&
        req.headers().get("origin").is_some_and(|o| o == "tauri://localhost");
    if let Some(query) = req.uri().query() {
        for (key, value) in form_urlencoded::parse(query.as_bytes()) {
            match key.as_ref() {
                "type" => {
                    if value == "viewer" {
                        hello.client_type = ClientType::Viewer;
                    }
                }
                "view_id" => {
                    hello.view_id = Some(value.to_string());
                }
                "browser_session" if valid_browser_session(&value) => {
                    hello.browser_session = Some(value.to_string());
                }
                _ => {}
            }
        }
    }
    hello
}

#[derive(Default)]
struct ClientHello {
    mac_webview: bool,
    client_type: ClientType,
    view_id: Option<String>,
    browser_session: Option<String>,
    scene_id: Option<String>,
}

impl Default for ClientType {
    fn default() -> Self {
        ClientType::Protocol
    }
}

#[derive(Clone)]
struct CommandEnvelope {
    id: String,
    name: String,
    args: Value,
}

fn schedule_upload_timeout(state: SharedState, client_id: usize, pending: PendingUpload) {
    tokio::spawn(async move {
        time::sleep(Duration::from_millis(BUFFER_UPLOAD_TIMEOUT_MS)).await;
        let mut should_timeout = false;
        {
            let mut state_guard = state.lock().await;
            if let Some(client) = state_guard.clients.get_mut(&client_id) {
                if let Some(existing) = &client.pending_upload {
                    if existing.command_id == pending.command_id {
                        client.pending_upload = None;
                        should_timeout = true;
                    }
                }
            }
        }
        if should_timeout {
            state.lock().await.abandon_upload(client_id, Some(&pending.buffer_id), None);
            send_error_response(
                &state,
                client_id,
                &pending.command_id,
                "ERR_BUFFER_UPLOAD_TIMEOUT",
                "Binary frame not received within 2000ms",
            )
            .await;
        }
    });
}

fn chrono_stamp() -> u64 {
    use std::time::{SystemTime, UNIX_EPOCH};
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn now_ms() -> u64 {
    chrono_stamp()
}

fn resolve_log_path(port: u16) -> Option<PathBuf> {
    if let Ok(value) = std::env::var("FRAMEVIZ_LOG_DIR") {
        let dir = PathBuf::from(value);
        return Some(dir.join(format!("frameviz_ws_{}_{}.log", std::process::id(), port)));
    }

    let base = std::env::var_os("FRAMEVIZ_HOME").map(PathBuf::from)
        .or_else(|| home_dir().map(|home| home.join(".local/share/qqfly/frameviz")));
    base.map(|dir| dir.join(format!("frameviz_ws_{}_{}.log", std::process::id(), port)))
}

pub fn resolve_discovery_path() -> Option<PathBuf> {
    if let Ok(value) = std::env::var("FRAMEVIZ_DISCOVERY_PATH") {
        return Some(PathBuf::from(value));
    }

    if let Some(base) = std::env::var_os("FRAMEVIZ_HOME") {
        return Some(PathBuf::from(base).join("host.json"));
    }
    if cfg!(target_os = "macos") {
        return home_dir()
            .map(|home| home.join(".local/share/qqfly/frameviz").join("host.json"));
    }
    if cfg!(target_os = "windows") {
        return std::env::var("LOCALAPPDATA")
            .or_else(|_| std::env::var("APPDATA"))
            .ok()
            .map(|base| PathBuf::from(base).join("qqfly").join("FrameViz").join("host.json"));
    }
    // Linux: use ~/.frameviz/host.json (consistent with macOS)
    home_dir().map(|home| home.join(".local/share/qqfly/frameviz").join("host.json"))
}

fn discovery_record_path(path: &Path, port: u16) -> PathBuf {
    path.with_extension("hosts").join(format!("{port}.json"))
}

fn read_discovery_record(path: &Path) -> Option<Value> {
    serde_json::from_str(&fs::read_to_string(path).ok()?).ok()
}

fn discovery_record_owned(path: &Path, port: u16, token: &str) -> bool {
    read_discovery_record(path).is_some_and(|value| {
        value["pid"].as_u64() == Some(u64::from(std::process::id()))
            && value["port"].as_u64() == Some(u64::from(port))
            && value["token"].as_str() == Some(token)
    })
}

fn write_discovery_file(
    path: &PathBuf,
    port: u16,
    log_path: Option<&PathBuf>,
    auth_token: &str,
    http_port: Option<u16>,
) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let mut payload = json!({
        "port": port,
        "host": "127.0.0.1",
        "ws_url": format!("ws://127.0.0.1:{}", port),
        "pid": std::process::id(),
        "started_at_ms": now_ms(),
        "log": log_path.map(|p| p.to_string_lossy().to_string()),
        "version": PROTOCOL_VERSION,
        "token": auth_token,  // P0-2: Authentication token
    });

    // Add HTTP port for browser mode support
    if let Some(http_port) = http_port {
        payload["http_port"] = json!(http_port);
        payload["viewer_url"] = json!(format!("http://127.0.0.1:{}/", http_port));
    }

    let bytes = payload.to_string();
    atomic_discovery_write(path, bytes.as_bytes())?;
    let record = discovery_record_path(path, port);
    if let Err(error) = fs::create_dir_all(record.parent().unwrap())
        .and_then(|_| atomic_discovery_write(&record, bytes.as_bytes())) {
        eprintln!("[FrameViz] Cannot write Host registry record: {error}");
    }

    if let Some(http_port) = http_port {
        println!("[FrameViz] Viewer HTTP port {http_port}. Obtain your private URL from the SDK.");
    }

    Ok(())
}

fn apply_restrictive_discovery_permissions(path: &PathBuf) -> std::io::Result<()> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let perms = std::fs::Permissions::from_mode(0o600);
        fs::set_permissions(path, perms)?;
    }

    Ok(())
}

fn atomic_discovery_write(path: &PathBuf, contents: &[u8]) -> std::io::Result<()> {
    let temporary=path.with_file_name(format!(".frameviz-{}-{:x}.tmp",std::process::id(),rand::random::<u64>()));
    let mut options=fs::OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)] {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let mut file=options.open(&temporary)?;
    let written=(|| {
        apply_restrictive_discovery_permissions(&temporary)?;
        file.write_all(contents)?;
        file.sync_all()
    })();
    drop(file);
    let result=written.and_then(|_|fs::rename(&temporary,path));
    if result.is_err() { let _=fs::remove_file(&temporary); }
    result
}

fn rotate_log_if_needed(path: &PathBuf) {
    let Ok(metadata) = fs::metadata(path) else {
        return;
    };
    const MAX_BYTES: u64 = 20 * 1024 * 1024;
    if metadata.len() <= MAX_BYTES {
        return;
    }
    let rotated = path.with_extension(format!("log.{}", now_ms()));
    let _ = fs::rename(path, rotated);
}

fn home_dir() -> Option<PathBuf> {
    if let Ok(home) = std::env::var("HOME") {
        return Some(PathBuf::from(home));
    }
    std::env::var("USERPROFILE").ok().map(PathBuf::from)
}

/// Check if a FrameViz server is already running by reading the discovery file.
/// Returns the WebSocket port if a valid server is running.
pub fn discovery_port_if_running() -> Option<u16> {
    let path = resolve_discovery_path()?;
    let text = fs::read_to_string(&path).ok()?;
    let data: Value = serde_json::from_str(&text).ok()?;

    // Verify protocol version matches
    let version = data.get("version").and_then(|v| v.as_str())?;
    if !compatible(version, PROTOCOL_VERSION) {
        // A different live runtime is not stale and must not lose its token.
        return None;
    }

    let port = data.get("port").and_then(|v| v.as_u64())? as u16;
    let pid = data.get("pid").and_then(|v| v.as_u64())? as u32;

    if !pid_is_running(pid) {
        // PID not running - clean up stale file
        let _ = fs::remove_file(&path);
        return None;
    }

    // Check if the port is actually responding
    let addr = format!("127.0.0.1:{}", port);
    let timeout = StdDuration::from_millis(200);
    if StdTcpStream::connect_timeout(&addr.parse().ok()?, timeout).is_ok() {
        return Some(port);
    }

    // Port not responding but PID exists - could be a stale file or the process
    // crashed after writing the file. Clean up.
    let _ = fs::remove_file(&path);
    None
}

/// Update the discovery file with HTTP server port information.
/// This should be called after starting the HTTP server.
pub fn update_discovery_http_port(http_port: u16) -> Result<(), String> {
    let path = resolve_discovery_path().ok_or("no discovery path")?;
    if !path.exists() {
        return Err("discovery file does not exist".to_string());
    }

    let text = fs::read_to_string(&path).map_err(|e| e.to_string())?;
    let mut data: Value = serde_json::from_str(&text).map_err(|e| e.to_string())?;

    if data.get("pid").and_then(Value::as_u64) != Some(std::process::id() as u64) {
        return Err("discovery file belongs to another runtime".into());
    }
    // Add HTTP port information
    data["http_port"] = json!(http_port);
    data["viewer_url"] = json!(format!("http://127.0.0.1:{}/", http_port));

    let bytes = data.to_string();
    atomic_discovery_write(&path, bytes.as_bytes()).map_err(|e| e.to_string())?;
    if let Some(port) = data["port"].as_u64().and_then(|port| u16::try_from(port).ok()) {
        let record = discovery_record_path(&path, port);
        if data["token"].as_str().is_some_and(|token| discovery_record_owned(&record, port, token)) {
            atomic_discovery_write(&record, bytes.as_bytes()).map_err(|e| e.to_string())?;
        }
    }
    println!("[FrameViz] Updated discovery file with HTTP port: {}", http_port);
    Ok(())
}

/// Clean up stale discovery file if it exists.
#[cfg(test)]
mod discovery_owner_tests {
    use super::*;
    #[test]
    fn http_update_preserves_another_runtime_record() {
        let path=std::env::temp_dir().join(format!("frameviz-http-owner-{}.json",std::process::id()));
        let before=json!({"pid":std::process::id()+1,"http_port":12345,"token":"synthetic-owner-test"}).to_string();
        fs::write(&path,&before).unwrap();
        let old=std::env::var_os("FRAMEVIZ_DISCOVERY_PATH");
        std::env::set_var("FRAMEVIZ_DISCOVERY_PATH",&path);
        let result=update_discovery_http_port(23456);
        let after=fs::read_to_string(&path).unwrap();
        match old {Some(value)=>std::env::set_var("FRAMEVIZ_DISCOVERY_PATH",value),None=>std::env::remove_var("FRAMEVIZ_DISCOVERY_PATH")};
        fs::remove_file(&path).unwrap();
        assert!(result.is_err(),"another runtime's HTTP metadata was modified: {after}");
        assert_eq!(before,after);
    }

    #[cfg(unix)]
    #[test]
    fn discovery_write_failure_leaves_the_old_record_intact() {
        use std::os::unix::fs::PermissionsExt;
        assert_ne!(unsafe { libc::geteuid() },0,"permission acceptance requires a non-root user");
        let directory=std::env::temp_dir().join(format!("frameviz-atomic-discovery-{}",std::process::id()));
        fs::create_dir_all(&directory).unwrap();
        let path=directory.join("host.json");let before="synthetic-previous-record";
        fs::write(&path,before).unwrap();
        fs::set_permissions(&directory,fs::Permissions::from_mode(0o500)).unwrap();
        let result=write_discovery_file(&path,12345,None,"synthetic-new-token",Some(23456));
        fs::set_permissions(&directory,fs::Permissions::from_mode(0o700)).unwrap();
        let after=fs::read_to_string(&path).unwrap();
        fs::remove_dir_all(&directory).unwrap();
        assert!(result.is_err(),"discovery was not replaced atomically");
        assert_eq!(before,after);
    }
}

/// Clean up stale discovery file if it exists.
/// This should be called at startup to handle cases where the previous
/// process crashed without cleaning up.
pub fn cleanup_stale_discovery() {
    let Some(path) = resolve_discovery_path() else {
        return;
    };

    if !path.exists() {
        return;
    }

    let text = match fs::read_to_string(&path) {
        Ok(t) => t,
        Err(_) => {
            // Can't read - try to remove
            let _ = fs::remove_file(&path);
            return;
        }
    };

    let data: Value = match serde_json::from_str(&text) {
        Ok(d) => d,
        Err(_) => {
            // Invalid JSON - remove
            let _ = fs::remove_file(&path);
            return;
        }
    };

    // Check version
    let version = data.get("version").and_then(|v| v.as_str()).unwrap_or("");
    if !compatible(version, PROTOCOL_VERSION) {
        return;
    }

    // Check PID
    let pid = data.get("pid").and_then(|v| v.as_u64()).unwrap_or(0) as u32;
    if pid == 0 || !pid_is_running(pid) {
        println!("[FrameViz] Cleaning up stale discovery file (PID {} not running)", pid);
        let _ = fs::remove_file(&path);
        return;
    }

    // Check port connectivity
    let port = data.get("port").and_then(|v| v.as_u64()).unwrap_or(0) as u16;
    if port > 0 {
        let addr = format!("127.0.0.1:{}", port);
        let timeout = StdDuration::from_millis(200);
        if StdTcpStream::connect_timeout(&addr.parse().unwrap(), timeout).is_err() {
            println!("[FrameViz] Cleaning up stale discovery file (port {} not responding)", port);
            let _ = fs::remove_file(&path);
        }
    }
}

#[cfg(unix)]
fn pid_is_running(pid: u32) -> bool {
    if pid == 0 {
        return false;
    }
    let result = unsafe { libc::kill(pid as libc::pid_t, 0) };
    if result == 0 {
        return true;
    }
    let err = std::io::Error::last_os_error();
    matches!(err.raw_os_error(), Some(libc::EPERM))
}

#[cfg(not(unix))]
fn pid_is_running(_pid: u32) -> bool {
    true
}

// P0-2: Generate cryptographically secure authentication token
fn generate_auth_token() -> String {
    use rand::RngCore;
    
    let mut bytes = [0u8; AUTH_TOKEN_LENGTH];
    rand::rngs::OsRng.fill_bytes(&mut bytes);
    
    // Convert to hex string
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}

/// Read this user's local credential only when it belongs to the selected endpoint.
pub fn local_auth_token(port: u16) -> Option<String> {
    let path = resolve_discovery_path()?;
    for candidate in [path.clone(), discovery_record_path(&path, port)] {
        if let Some(value) = read_discovery_record(&candidate) {
            let url = value["ws_url"].as_str().and_then(|url| url::Url::parse(url).ok());
            if url.is_some_and(|url| url.port() == Some(port)) {
                return value["token"].as_str().map(str::to_owned);
            }
        }
    }
    None
}

#[cfg(test)]
mod backpressure_tests {
    use super::*;

    fn add_peer(state: &mut ServerState, client_type: ClientType, view: Option<&str>) -> (usize, mpsc::Receiver<QueuedOutbound>, watch::Receiver<bool>) {
        let id = state.next_id();
        let (queue, receiver) = mpsc::channel(CLIENT_QUEUE_MESSAGES);
        let (cancel, cancelled) = watch::channel(false);
        state.clients.insert(id, ClientState {
            client_type, view_id: view.map(str::to_owned), browser_session: view.map(str::to_owned),
            scene_id: view.map(|_| "original".into()), scene_refs: HashSet::new(),
            sender: ClientSender { queue, cancel, budget: Arc::new(Semaphore::new(CLIENT_QUEUE_BYTES)) },
            pending_upload: None, authenticated: true, ended: Default::default(), snapshot_end: false, viewer_initialized: false, camera_v2: false, model_status: false, camera_input_since: 0, read_only: false,
        });
        (id, receiver, cancelled)
    }

    async fn check_reconnect_on_full_queue(remove_first: bool) {
        let diagnostics = ServerDiagnostics {
            log_writer: None, log_path: None, discovery_path: None, http_port: None, control_port: None, owner_release: None, sharing: ("development".into(), None),
        };
        let mut state = ServerState::new(Host::new(None), diagnostics, 0);
        let (sdk, mut events, _sdk_cancelled) = add_peer(&mut state, ClientType::Protocol, None);
        let state = Arc::new(Mutex::new(state));
        handle_protocol_command(&state, sdk, CommandEnvelope {
            name: "create_view".into(), id: "create".into(),
            args: json!({"view_id": "view", "scene_id": "original"}),
        }).await;
        let (slow, _paused_receiver, cancelled) = add_peer(&mut *state.lock().await, ClientType::Viewer, Some("view"));
        assert!(!state.lock().await.viewer_ready("view"));
        // Pause the writer while sending complete snapshots into its real queue.
        for _ in 0..CLIENT_QUEUE_MESSAGES {
            send_init_and_snapshot(&state, slow, "view", "original").await.unwrap();
        }
        assert!(state.lock().await.viewer_ready("view"));
        handle_protocol_command(&state, sdk, CommandEnvelope {
            name: "attach_scene".into(), id: "attach".into(),
            args: json!({"view_id": "view", "scene_id": "new"}),
        }).await;
        assert!(*cancelled.borrow());
        assert!(!state.lock().await.viewer_ready("view"));

        if remove_first { state.lock().await.remove_client(slow); }
        let (replacement, _receiver, _replacement_cancelled) = {
            let mut guard = state.lock().await;
            let peer = add_peer(&mut guard, ClientType::Viewer, Some("view"));
            guard.clients.get_mut(&peer.0).unwrap().authenticated = false;
            peer
        };
        let token = state.lock().await.auth_token.clone();
        handle_text_message(&state, replacement, json!({"type": "auth", "token": token}).to_string()).await;
        if !remove_first { state.lock().await.remove_client(slow); }
        assert!(state.lock().await.viewer_ready("view"));

        let mut transitions = Vec::new();
        while let Ok((packet, _)) = events.try_recv() {
            let event: Value = serde_json::from_str(packet.before[0].to_text().unwrap()).unwrap();
            if event["name"] == "viewer_status" {
                transitions.push(event["data"].clone());
            }
        }
        assert_eq!(transitions, [
            json!({"view_id": "view", "scene_id": "original", "ready": true}),
            json!({"view_id": "view", "scene_id": "new", "ready": false}),
            json!({"view_id": "view", "scene_id": "new", "ready": true}),
        ]);
    }

    #[tokio::test]
    async fn full_viewer_queue_publishes_status_before_old_reader_cleans_up() {
        check_reconnect_on_full_queue(false).await;
    }

    #[tokio::test]
    async fn full_viewer_queue_publishes_status_after_old_reader_cleans_up() {
        check_reconnect_on_full_queue(true).await;
    }

    #[tokio::test]
    async fn slow_lan_viewer_does_not_block_ordered_delivery() {
        let diagnostics = ServerDiagnostics {
            log_writer: None, log_path: None, discovery_path: None, http_port: None, control_port: None, owner_release: None, sharing: ("development".into(), None),
        };
        let mut state = ServerState::new(Host::new(None), diagnostics, 0);
        state.view_to_scene.insert("view".into(), "scene".into());
        state.lan_grants.insert("view".into(), LanGrant { scene: "scene".into(), token: "test".into() });
        let mut receivers = Vec::new();
        for read_only in [true, false] {
            let (queue, receiver) = mpsc::channel(if read_only { 1 } else { 3 });
            let (cancel, cancelled) = tokio::sync::watch::channel(false);
            let id = state.next_id();
            state.clients.insert(id, ClientState {
                client_type: ClientType::Viewer, view_id: Some("view".into()), browser_session: None,
                scene_id: Some("scene".into()), scene_refs: HashSet::new(),
                sender: ClientSender { queue, cancel, budget: Arc::new(Semaphore::new(CLIENT_QUEUE_BYTES)) },
                pending_upload: None,
                authenticated: true, ended: Default::default(), snapshot_end: false, viewer_initialized: true, camera_v2: false, model_status: false, camera_input_since: 0, read_only,
            });
            receivers.push((receiver, cancelled));
        }
        let shared = Arc::new(Mutex::new(state));
        time::timeout(Duration::from_millis(250), async {
            for revision in 1..=3 {
                shared.lock().await.revision = revision;
                let command = CommandEnvelope {
                    id: "test".into(), name: "set_transform".into(), args: json!({}),
                };
                forward_sync_to_viewers(&shared, &command, &json!({}), Some("scene"), None).await;
            }
        }).await.expect("Full remote queue delayed dispatch");
        let (_, slow) = receivers.remove(0);
        assert!(*slow.borrow(), "A saturated client must resynchronize");
        let (mut healthy, cancelled) = receivers.remove(0);
        assert!(!*cancelled.borrow());
        for revision in 1..=3 {
            let (packet, _permit) = healthy.try_recv().unwrap();
            let payload: Value = serde_json::from_str(packet.after.as_ref().unwrap().to_text().unwrap()).unwrap();
            assert_eq!(payload["revision"], revision);
        }
    }
}
