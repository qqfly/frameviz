//! All changes run under the server lock. Names are reusable, identities are not.
use super::*;

#[derive(Default)]
pub(super) struct Bindings {
    scenes: HashMap<String, String>,
    views: HashMap<String, ViewLease>,
    // Retain the immutable window key until transport close, even after destroy_view.
    pub(super) native: HashMap<usize, String>,
    observers: HashMap<usize, Value>,
    pub(super) presentations: HashMap<usize, String>,
    uploads: HashMap<String, (usize, Option<String>)>,
}

impl Bindings {
    pub(super) fn track_native(&mut self, id: usize, view: &str) {
        if let Some(lease) = self.views.get(view) {
            self.native.insert(id, lease.key.clone());
        }
    }
}

struct ViewLease {
    key: String,
    epoch: String,
    creator: Option<usize>,
    allow_attach: bool,
    native_closed: bool,
    #[cfg(target_os = "macos")]
    activity: Option<mpsc::Sender<()>>,
}

pub(super) fn identity() -> String {
    format!("{:032x}", rand::random::<u128>())
}

fn stale() -> HostError {
    HostError::new(
        "ERR_VIEW_REBOUND",
        "The View binding changed. Reconnect to the current View.",
    )
}

impl ServerState {
    pub(super) fn register_binding(&mut self, view: &str, scene: &str, creator: Option<usize>) {
        self.bindings
            .scenes
            .entry(scene.into())
            .or_insert_with(identity);
        self.bindings
            .views
            .entry(view.into())
            .or_insert_with(|| ViewLease {
                key: identity(),
                epoch: identity(),
                creator,
                allow_attach: false,
                native_closed: false,
                #[cfg(target_os = "macos")]
                activity: None,
            });
    }

    pub(super) fn target(&self, view: &str) -> Option<Value> {
        let lease = self.bindings.views.get(view)?;
        let scene = self.view_to_scene.get(view)?;
        Some(
            json!({"view_id":view, "scene_id":scene, "view_key":lease.key,
                    "scene_key":self.bindings.scenes.get(scene)?, "epoch":lease.epoch}),
        )
    }

    pub(super) fn subscriber(&self, client: usize) -> Option<&Value> {
        self.bindings.observers.get(&client)
    }

    pub(super) fn forget_scene(&mut self, scene: &str) {
        self.bindings.scenes.remove(scene);
        for c in self.clients.values_mut() {
            c.scene_refs.remove(scene);
        }
        for (view, lease) in &mut self.bindings.views {
            if self.view_to_scene.get(view).is_some_and(|s| s == scene) {
                lease.epoch = identity();
            }
        }
    }

    pub(super) fn forget_view(&mut self, view: &str) {
        self.bindings.views.remove(view);
        self.invalidate_model_queries(view);
        self.bindings.observers.retain(|_, t| t["view_id"] != view);
    }

    pub(super) fn collect_unused(&mut self) {
        let closed: Vec<_> = self
            .bindings
            .views
            .iter()
            .filter(|(id, lease)| {
                lease.native_closed
                    && lease.creator.is_none()
                    && !self.clients.values().any(|c| {
                        c.authenticated && !c.read_only && c.viewer_initialized && c.view_id.as_ref() == Some(id)
                    })
                    && !self
                        .bindings
                        .observers
                        .values()
                        .any(|t| t["epoch"] == lease.epoch)
            })
            .map(|(id, _)| id.clone())
            .collect();
        for view in closed {
            self.forget_view(&view);
            revoke_lan_view(self, &view);
            self.viewer_registry.retain(|_, v| v.view_id != view);
            self.view_to_scene.remove(&view);
            self.view_camera_commands.remove(&view);
            let _ = self
                .host
                .handle_command("destroy_view", &mut json!({"view_id":view}));
        }
        let unused: Vec<_> = self
            .bindings
            .scenes
            .keys()
            .filter(|id| {
                !self.clients.values().any(|c| c.scene_refs.contains(*id))
                    && !self
                        .view_to_scene
                        .iter()
                        .any(|(v, s)| s == *id && !self.captures.contains_key(v))
            })
            .cloned()
            .collect();
        for scene in unused {
            self.forget_scene(&scene);
            let _ = self
                .host
                .handle_command("destroy_scene", &mut json!({"scene_id":scene}));
        }
    }

    pub(super) fn abandon_upload(
        &mut self,
        client: usize,
        buffer: Option<&str>,
        upload: Option<&str>,
    ) {
        let mut abandoned = Vec::new();
        self.bindings.uploads.retain(|key, (owner, token)| {
            let matched = *owner == client
                && (buffer == Some(key.as_str())
                    || (upload.is_some() && upload == token.as_deref()));
            if matched {
                abandoned.push(key.clone());
            }
            !matched
        });
        self.host.release_unreferenced(abandoned);
    }

    pub(super) fn release_client(&mut self, id: usize) {
        self.bindings.observers.remove(&id);
        self.bindings.presentations.remove(&id);
        for lease in self.bindings.views.values_mut() {
            if lease.creator == Some(id) {
                lease.creator = None;
            }
        }
        let mut abandoned = Vec::new();
        self.bindings.uploads.retain(|key, (owner, _)| {
            if *owner == id {
                abandoned.push(key.clone());
            }
            *owner != id
        });
        self.host.release_unreferenced(abandoned);
        self.collect_unused();
    }

    // Strip transport metadata before object validation and before forwarding.
    pub(super) fn check_target(
        &self,
        id: usize,
        cmd: &mut CommandEnvelope,
    ) -> Result<(), HostError> {
        let args = &mut cmd.args;
        let name = cmd.name.as_str();
        let target = args.as_object_mut().unwrap().remove("_target");
        let callback = args.as_object_mut().unwrap().remove("_callback") == Some(json!(true));
        if let Some(t) = &target {
            let view = t["view_id"].as_str().ok_or_else(stale)?;
            let scene = t["scene_id"].as_str().ok_or_else(stale)?;
            if name == "get_viewer_status" && !self.host.has_view(view) {
                return Ok(());
            }
            let lease = self.bindings.views.get(view).ok_or_else(stale)?;
            if t["view_key"] != lease.key {
                return Err(stale());
            }
            if name == "destroy_view" {
                if lease.creator != Some(id) || args["view_id"] != view {
                    return Err(stale());
                }
                return Ok(());
            }
            if self.bindings.scenes.get(scene).map(String::as_str) != t["scene_key"].as_str()
                || t["scene_key"].is_null()
            {
                return Err(stale());
            }
            // A generic handle can refer to either a Scene object or a View
            // overlay. Resolve it before considering the producer exception.
            // remove_object explicitly chooses one namespace and can retry
            // a missing Scene object as a View overlay.
            let handle = args["handle"].as_str();
            let scoped_handle = name != "remove_object" && handle.is_some();
            if scoped_handle && handle.is_some_and(|h| self.host.is_overlay(h)) {
                args.as_object_mut()
                    .unwrap()
                    .entry("view_id")
                    .or_insert_with(|| json!(view));
            }
            let producer = !callback
                && lease.creator == Some(id)
                && self.clients[&id].scene_refs.contains(scene)
                && args.get("view_id").is_none()
                && args.get("capture_from").is_none();
            if !producer && self.target(view).as_ref() != Some(t) {
                return Err(stale());
            }
            if args.get("view_id").is_some_and(|v| v != view)
                || args.get("capture_from").is_some_and(|v| v != view)
                || (name != "attach_scene" && args.get("scene_id").is_some_and(|s| s != scene))
            {
                return Err(stale());
            }
            if name == "attach_scene"
                && args["scene_id"]
                    .as_str()
                    .is_some_and(|s| !self.host.has_scene(s))
            {
                return Err(HostError::new(
                    "ERR_NOT_FOUND",
                    "Destination Scene does not exist",
                ));
            }
            // Bound commands inherit the Scene even when a custom client
            // omits it. The Host validates every batch item before any write.
            if scoped_handle || args["items"].is_array() {
                args["scene_id"] = json!(scene);
            }
        }
        if name == "attach_scene" {
            if let Some(lease) = args["view_id"]
                .as_str()
                .and_then(|v| self.bindings.views.get(v))
            {
                if lease.creator.is_some_and(|owner| owner != id) && !lease.allow_attach {
                    return Err(HostError::new("ERR_VIEW_PROTECTED",
                        "Creator is connected. Open another View with open(share_scene=...) instead."));
                }
            }
        }
        if name == "create_view"
            && args["sdk"].as_bool() == Some(true)
            && !args["scene_id"]
                .as_str()
                .is_some_and(|s| self.host.has_scene(s))
        {
            return Err(HostError::new(
                "ERR_NOT_FOUND",
                "Create the Scene before opening a View",
            ));
        }
        Ok(())
    }

    pub(super) fn binding_command(
        &mut self,
        id: usize,
        cmd: &CommandEnvelope,
    ) -> Result<Value, HostError> {
        let view = cmd.args["view_id"].as_str().ok_or_else(stale)?;
        let target = self.target(view).ok_or_else(stale)?;
        match cmd.name.as_str() {
            "observe_view" => {
                if target["scene_id"] != cmd.args["scene_id"] {
                    return Err(stale());
                }
                self.bindings.observers.insert(id, target.clone());
            }
            "allow_external_attach" => {
                let lease = self.bindings.views.get_mut(view).ok_or_else(stale)?;
                if lease.creator != Some(id) {
                    return Err(stale());
                }
                lease.allow_attach = cmd.args["allow"]
                    .as_bool()
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "allow must be boolean"))?;
            }
            _ => {}
        }
        Ok(target)
    }

    pub(super) fn record_command(&mut self, id: usize, cmd: &CommandEnvelope, result: &mut Value) {
        match cmd.name.as_str() {
            "destroy_view" => {
                // Return the retired identity from the same dispatch as deletion.
                if let Some(lease) = cmd.args["view_id"]
                    .as_str()
                    .and_then(|v| self.bindings.views.get(v))
                {
                    result["view_key"] = json!(lease.key);
                }
            }
            "create_scene" => {
                let s = result["scene_id"].as_str().unwrap();
                self.bindings
                    .scenes
                    .entry(s.into())
                    .or_insert_with(identity);
                self.clients
                    .get_mut(&id)
                    .unwrap()
                    .scene_refs
                    .insert(s.into());
            }
            "create_view" | "attach_scene" => {
                let v = result["view_id"].as_str().unwrap().to_owned();
                let s = result["scene_id"].as_str().unwrap().to_owned();
                let create = cmd.name == "create_view";
                if self.captures.contains_key(&v) {
                    self.register_binding(&v, &s, Some(id));
                    result["binding"] = json!({"view_id":v,"scene_id":s,
                        "view_key":self.bindings.views[&v].key});
                } else {
                    self.register_binding(&v, &s, create.then_some(id));
                    if !create {
                        revoke_lan_view(self, &v);
                        self.bindings.views.get_mut(&v).unwrap().epoch = identity();
                    }
                    map_view_to_scene(self, &v, &s);
                    let target = self.target(&v).unwrap();
                    if cmd.args["sdk"] == true
                        || self.subscriber(id).is_some_and(|t| t["view_id"] == v)
                    {
                        self.bindings.observers.insert(id, target.clone());
                    }
                    result["binding"] = target;
                }
            }
            "create_buffer" => {
                self.bindings.uploads.insert(
                    result["buffer_id"].as_str().unwrap().into(),
                    (id, cmd.args["upload_id"].as_str().map(String::from)),
                );
            }
            "free_buffer" => {
                self.bindings
                    .uploads
                    .remove(cmd.args["buffer_id"].as_str().unwrap());
            }
            "add_points" | "add_instances" | "add_lines" | "add_mesh" | "update_instances"
            | "update_points" => {
                for (key, _, _) in self.host.command_buffers(&cmd.args) {
                    self.bindings.uploads.remove(&key);
                }
            }
            _ => {}
        }
    }
}

// Only the embedded runtime calls this bridge. Weak handles cannot prolong
// a Host or allow a delayed native close to target a restarted runtime.
type NativeHosts = HashMap<u16, std::sync::Weak<Mutex<ServerState>>>;
static HOSTS: Lazy<std::sync::Mutex<NativeHosts>> = Lazy::new(Default::default);

pub(super) fn register_host(port: u16, host: &SharedState) {
    let mut hosts = HOSTS.lock().unwrap();
    hosts.retain(|_, host| host.strong_count() > 0);
    hosts.insert(port, Arc::downgrade(host));
}

fn local_host(port: u16) -> Option<SharedState> {
    HOSTS.lock().ok()?.get(&port)?.upgrade()
}

// Tauri-only bridge. A queued notification contains neither data nor a
// response. Retiring the lease also retires the exact window's subscription.
#[cfg(target_os = "macos")]
#[doc(hidden)]
pub fn native_activity(port: u16, key: &str) -> Option<mpsc::Receiver<()>> {
    let host = local_host(port)?;
    let mut state = host.blocking_lock();
    let lease = state.bindings.views.values_mut().find(|v| v.key == key && !v.native_closed)?;
    let (tx, rx) = mpsc::channel(1);
    lease.activity = Some(tx);
    Some(rx)
}

#[cfg(target_os = "macos")]
impl Bindings {
    pub(super) fn notify_native(&self, view: &str, viewer: usize) {
        let Some(lease) = self.views.get(view) else { return };
        if self.native.get(&viewer) == Some(&lease.key) {
            if let Some(tx) = &lease.activity {
                let _ = tx.try_send(());
            }
        }
    }
}

/// Called by the native control thread when choosing the child window label.
pub fn native_view_key(port: u16, view: &str) -> Option<String> {
    let host = local_host(port)?;
    let state = host.blocking_lock();
    Some(state.bindings.views.get(view)?.key.clone())
}

/// A real child window was destroyed. A browser disconnect never calls this.
pub async fn native_child_closed(port: u16, key: &str) {
    let Some(host) = local_host(port) else {
        return;
    };
    let _dispatch = DISPATCH.lock().await;
    let mut state = host.lock().await;
    // A suspended WKWebView may never send a close frame. Only a native
    // Destroyed notification retires transports of this exact window.
    let closed: Vec<_> = state.bindings.native.iter()
        .filter_map(|(&id, k)| (k == key).then_some(id)).collect();
    for id in closed { state.cancel_client(id); }
    if let Some(lease) = state.bindings.views.values_mut().find(|v| v.key == key) {
        lease.native_closed = true;
        #[cfg(target_os = "macos")]
        { lease.activity = None; }
        state.collect_unused();
    }
}
