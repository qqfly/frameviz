use crate::widgets::{Widget, Widgets};
#[path = "bounds.rs"]
mod bounds;
#[path = "camera.rs"]
mod camera;
use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::sync::Arc;
use std::collections::{HashMap, HashSet};
use std::time::{SystemTime, UNIX_EPOCH};
use tokio::sync::mpsc::UnboundedSender;

pub const MAX_BUFFER_BYTES: usize = 256 * 1024 * 1024;
const MAX_TOTAL_BUFFER_BYTES: usize = 512 * 1024 * 1024;

const LOG_BUFFER_LIMIT: usize = 1000;
const SNAPSHOT_BASE64_LIMIT: usize = 256 * 1024;

// P1-1: Warning threshold for large point clouds (soft limit, logs warning only)
const POINT_COUNT_WARNING_THRESHOLD: usize = 5_000_000;

#[derive(Debug)]
pub struct HostError {
    pub code: String,
    pub message: String,
}

impl HostError {
    pub(crate) fn new(code: &str, message: impl Into<String>) -> Self {
        Self {
            code: code.to_string(),
            message: message.into(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Pose {
    pub pos: [f64; 3],
    pub quat: [f64; 4],
}

impl Pose {
    fn identity() -> Self {
        Self {
            pos: [0.0, 0.0, 0.0],
            quat: [0.0, 0.0, 0.0, 1.0],
        }
    }

    fn normalized(quat: [f64; 4]) -> Result<[f64; 4], HostError> {
        let max = quat.iter().fold(0.0_f64, |max, x| max.max(x.abs()));
        if max == 0.0 || !quat.iter().all(|x| x.is_finite()) {
            return Err(HostError::new("ERR_INVALID_ARGS", "quaternion must be finite and nonzero"));
        }
        let scaled = quat.map(|x| x / max);
        let length = scaled.iter().map(|x| x * x).sum::<f64>().sqrt();
        Ok(scaled.map(|x| x / length))
    }

    fn rotate(&self, point: [f64; 3]) -> [f64; 3] {
        let [x, y, z, w] = self.quat;
        let [px, py, pz] = point;
        let [tx, ty, tz] = [
            2.0 * (y * pz - z * py),
            2.0 * (z * px - x * pz),
            2.0 * (x * py - y * px),
        ];
        [
            px + w * tx + y * tz - z * ty,
            py + w * ty + z * tx - x * tz,
            pz + w * tz + x * ty - y * tx,
        ]
    }

    fn compose(&self, local: &Self) -> Result<Self, HostError> {
        let [x, y, z, w] = self.quat;
        let [a, b, c, d] = local.quat;
        let pos = self.rotate(local.pos);
        let pos = std::array::from_fn(|i| self.pos[i] + pos[i]);
        if !pos.iter().all(|p| p.is_finite()) {
            return Err(HostError::new("ERR_INVALID_ARGS", "composed position is not finite"));
        }
        Ok(Self {
            pos,
            quat: Self::normalized([
                w * a + x * d + y * c - z * b,
                w * b - x * c + y * d + z * a,
                w * c + x * b - y * a + z * d,
                w * d - x * a - y * b - z * c,
            ])?,
        })
    }

    fn inverse(&self) -> Self {
        let [x, y, z, w] = self.quat;
        let mut inverse = Self { pos: [0.0; 3], quat: [-x, -y, -z, w] };
        inverse.pos = inverse.rotate(self.pos.map(|p| -p));
        inverse
    }

    fn matrix(&self) -> [f64; 16] {
        let [x, y, z] = [self.rotate([1.,0.,0.]), self.rotate([0.,1.,0.]), self.rotate([0.,0.,1.])];
        [
            x[0], x[1], x[2], 0.0,
            y[0], y[1], y[2], 0.0,
            z[0], z[1], z[2], 0.0,
            self.pos[0], self.pos[1], self.pos[2], 1.0,
        ]
    }

    fn legacy_wire(&self, scale: Option<[f64; 3]>) -> Value {
        let mut pose = json!(self);
        if let Some(scale) = scale {
            pose["scale"] = json!(scale);
        }
        pose
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct SceneObject {
    pub data_seq: u64,
    pub handle: String,
    pub object_type: String,
    pub scene_id: String,
    pub pose: Pose,
    pub parent: Option<String>,
    pub name: String,
    pub tags: Value,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub geometry_scale: Option<[f64; 3]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub color: Option<Vec<f64>>,
    pub visible: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub group_id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub data: Option<Value>,
}

#[derive(Clone, Debug, Serialize)]
pub struct ViewOverlay {
    pub handle: String,
    pub object_type: String,
    pub view_id: String,
    pub data: Value,
}

#[derive(Clone, Debug)]
pub struct ViewInfo {
    pub scene_id: Option<String>,
    pub title: String,
    pub width: u32,
    pub height: u32,
    pub view_config: serde_json::Map<String, Value>,
    pub camera_controls: serde_json::Map<String, Value>,
    pub camera_pose: Option<Value>,
    camera_mount: Option<camera::CameraMount>,
    camera_projection: Value,
    camera_clipping: Value,
    pub render_mode: String,
    pub keyboard_shortcuts: bool,
    pick_config: serde_json::Map<String, Value>,
    #[allow(dead_code)]
    pub decorations: bool,
}

#[derive(Clone, Debug)]
pub struct BufferEntry {
    bounds: std::sync::OnceLock<Option<bounds::Bounds>>,
    pub data: Arc<Vec<u8>>,
    received: Vec<(usize, usize)>,
    pub size_bytes: usize,
    pub dtype: String,
    pub shape: Option<Vec<usize>>,
}

#[derive(Clone, Debug, Serialize)]
pub struct BufferSnapshot {
    pub dtype: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub shape: Option<Vec<usize>>,
    pub size_bytes: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub data_base64: Option<String>,
}

#[derive(Clone, Debug, Serialize)]
pub struct SceneSnapshot {
    pub scene_id: String,
    pub environment: Value,
    pub objects: Vec<SceneObject>,
    pub buffers: HashMap<String, BufferSnapshot>,
    pub(crate) widgets: Vec<Widget>,
}

#[derive(Clone, Debug, Serialize)]
pub struct LogEntry {
    pub seq: u64,
    pub ts_ms: u64,
    pub level: String,
    pub logger: String,
    pub msg: String,
    pub fields: HashMap<String, Value>,
}

#[derive(Clone, Debug)]
struct LogConfig {
    min_level: String,
    event_sink: bool,
}

#[derive(Clone, Debug)]
struct GizmoState {
    #[allow(dead_code)]
    handle: String,
    #[allow(dead_code)]
    mode: Option<String>,
}

pub struct Host {
    scene_counter: u64,
    view_counter: u64,
    buffer_counter: u64,
    handle_counter: u64,
    buffers: HashMap<String, BufferEntry>,
    objects: HashMap<String, SceneObject>,
    overlays: HashMap<String, ViewOverlay>,
    views: HashMap<String, ViewInfo>,
    scenes: HashMap<String, u64>,
    environments: HashMap<String, Value>,
    widgets: Widgets,
    logs: Vec<LogEntry>,
    log_seq: u64,
    log_config: LogConfig,
    log_sender: Option<UnboundedSender<LogEntry>>,
    gizmos: HashMap<String, GizmoState>,
}

impl Host {
    fn environment(&self, id: &str) -> Value {
        self.environments.get(id).cloned().unwrap_or_else(crate::environment::default_state)
    }

    // Normalize only the incoming delta. Inherited defaults have no precedence.
    fn view_delta(value: &Value) -> Result<serde_json::Map<String, Value>, HostError> {
        let mut delta = value.as_object().cloned().ok_or_else(||
            HostError::new("ERR_INVALID_ARGS", "view config must be an object"))?;
        for (old, key) in [("axes_size", "axes_length")] {
            if let Some(value) = delta.remove(old) { delta.entry(key).or_insert(value); }
        }
        for (key, value) in &delta {
            let valid = match key.as_str() {
                "performance_mode" => matches!(value.as_str(), Some("quality" | "balanced" | "performance")),
                "scene_tree" => matches!(value.as_str(), Some("hidden" | "collapsed" | "expanded")),
                "ui_theme" => matches!(value.as_str(), Some("light" | "dark")),
                "show_orientation_axis" | "show_widgets" | "show_axes" => value.is_boolean(),
                "show_grid" | "show_ground" | "grid_color" | "grid_sub_color" | "background" =>
                    return Err(HostError::new("ERR_INVALID_ARGS", format!("Move {key} to set_environment / set_ground"))),
                _ => true,
            };
            if !valid { return Err(HostError::new("ERR_INVALID_ARGS", &format!("Invalid view config: {key}"))); }
        }
        Ok(delta)
    }

    fn default_view_config() -> serde_json::Map<String, Value> {
        let mut config = serde_json::Map::new();
        config.insert("show_axes".to_string(), Value::Bool(true));
        config.insert("scene_tree".into(), json!("collapsed"));
        config.insert("ui_theme".into(), json!("light"));
        config.insert("show_orientation_axis".into(), json!(true));
        config.insert("show_widgets".to_string(), Value::Bool(true));
        config.insert("axes_length".to_string(), json!(0.2));
        config.insert("axes_radius".to_string(), json!(0.002));
        config.insert("performance_mode".into(), json!("balanced"));
        config
    }

    fn default_camera_controls() -> serde_json::Map<String, Value> {
        let mut config = serde_json::Map::new();
        let is_macos = std::env::consts::OS == "macos";
        let preset = if is_macos { "trackpad" } else { "cad" };
        let mouse_buttons = if preset == "trackpad" {
            json!({ "left": "rotate", "middle": "zoom", "right": "pan" })
        } else {
            json!({ "left": "rotate", "middle": "pan", "right": "none" })
        };
        config.insert("rotate_sensitivity".to_string(), json!(0.5));
        config.insert("pan_sensitivity".to_string(), json!(1.0));
        config.insert("zoom_sensitivity".to_string(), json!(1.0));
        config.insert("zoom_to_cursor".to_string(), Value::Bool(false));
        config.insert("orbit_enabled".to_string(), Value::Bool(true));
        config.insert("pan_enabled".to_string(), Value::Bool(true));
        config.insert("zoom_enabled".to_string(), Value::Bool(true));
        config.insert("damping".to_string(), Value::Bool(false));
        config.insert("mouse_preset".to_string(), Value::String(preset.to_string()));
        config.insert("mouse_buttons".to_string(), mouse_buttons);
        config
    }
    pub fn new(log_sender: Option<UnboundedSender<LogEntry>>) -> Self {
        Self {
            scene_counter: 0,
            view_counter: 0,
            buffer_counter: 0,
            handle_counter: 0,
            buffers: HashMap::new(),
            objects: HashMap::new(),
            overlays: HashMap::new(),
            views: HashMap::new(),
            scenes: HashMap::new(),
            environments: HashMap::new(),
            widgets: Widgets::default(),
            logs: Vec::with_capacity(LOG_BUFFER_LIMIT),  // P3-3: Pre-allocate log buffer
            log_seq: 0,
            log_config: LogConfig {
                min_level: "info".to_string(),
                event_sink: false,
            },
            log_sender,
            gizmos: HashMap::new(),
        }
    }

    pub fn store_buffer_data(
        &mut self,
        buffer_id: &str,
        offset_bytes: usize,
        data: &[u8],
    ) -> Result<(), HostError> {
        if self.build_buffer_ref_counts().get(buffer_id).copied().unwrap_or(0) > 0 {
            return Err(HostError::new("ERR_BUFFER_IN_USE", "Referenced buffers are immutable; upload a replacement"));
        }
        let entry = self
            .buffers
            .get_mut(buffer_id)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Buffer not found: {}", buffer_id)))?;
        if offset_bytes.checked_add(data.len()).map_or(true, |end| end > entry.size_bytes) {
            return Err(HostError::new(
                "ERR_BUFFER_RANGE",
                format!(
                    "Buffer range exceeded: {} + {} > {}",
                    offset_bytes,
                    data.len(),
                    entry.size_bytes
                ),
            ));
        }
        let mut ranges = entry.received.clone();
        if !data.is_empty() { ranges.push((offset_bytes, offset_bytes + data.len())); }
        ranges.sort_unstable();
        let mut merged: Vec<(usize, usize)> = Vec::new();
        for (start, end) in ranges {
            if let Some(last) = merged.last_mut() {
                if start <= last.1 { last.1 = last.1.max(end); continue; }
            }
            merged.push((start, end));
        }
        if merged.len() > 4096 { return Err(HostError::new("ERR_RESOURCE_LIMIT", "Too many disjoint upload ranges")); }
        entry.received = merged;
        entry.bounds.take();
        Arc::make_mut(&mut entry.data)[offset_bytes..offset_bytes + data.len()].copy_from_slice(data);
        Ok(())
    }

    pub(crate) fn check_loaded_mesh(&self, scene: &str, handle: &str) -> Result<(), HostError> {
        let object = self.objects.get(handle)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Unknown model handle"))?;
        if object.scene_id != scene {
            return Err(HostError::new("ERR_INVALID_SCOPE", "Model belongs to another scene"));
        }
        if object.object_type != "loaded_mesh" {
            return Err(HostError::new("ERR_INVALID_TYPE", "Expected a load_mesh handle"));
        }
        Ok(())
    }

    pub fn get_buffer_data(&self, buffer_id: &str) -> Option<Vec<u8>> {
        self.shared_buffer_data(buffer_id).map(|data| data.as_ref().clone())
    }

    pub(crate) fn shared_buffer_data(&self, buffer_id: &str) -> Option<Arc<Vec<u8>>> {
        self.buffers.get(buffer_id).map(|entry| entry.data.clone())
    }

    pub fn build_scene_snapshot(&self, scene_id: &str) -> Result<SceneSnapshot, HostError> {
        let objects = self.ordered_scene_objects(scene_id);
        let mut buffer_ids: Vec<String> = Vec::new();

        for obj in &objects {
            if let Some(data) = &obj.data {
                buffer_ids.extend(self.collect_buffer_ids(data));
            }
        }

        let mut buffers = HashMap::new();
        for buffer_id in buffer_ids.into_iter() {
            if let Some(entry) = self.buffers.get(&buffer_id) {
                let data_base64 = if entry.data.len() <= SNAPSHOT_BASE64_LIMIT {
                    Some(BASE64.encode(entry.data.as_slice()))
                } else {
                    None
                };
                buffers.insert(
                    buffer_id,
                    BufferSnapshot {
                        dtype: entry.dtype.clone(),
                        shape: entry.shape.clone(),
                        size_bytes: entry.size_bytes,
                        data_base64,
                    },
                );
            }
        }

        Ok(SceneSnapshot {
            scene_id: scene_id.to_string(),
            environment: self.environment(scene_id),
            objects: objects.into_iter().cloned().collect(),
            buffers,
            widgets: self.widgets.list(scene_id).into_iter().cloned().collect(),
        })
    }

    pub(crate) fn command_buffers(&self, args: &Value) -> Vec<(String, BufferSnapshot, Arc<Vec<u8>>)> {
        let mut ids: Vec<_> = args.as_object().into_iter().flatten()
            .filter(|(key, _)| key.as_str() != "tags")
            .flat_map(|(_, value)| self.collect_buffer_ids(value)).collect();
        ids.sort(); ids.dedup();
        ids.into_iter().filter_map(|id| self.buffers.get(&id).map(|entry| (id, BufferSnapshot {
            dtype: entry.dtype.clone(), shape: entry.shape.clone(), size_bytes: entry.size_bytes, data_base64: None
        }, entry.data.clone()))).collect()
    }

    pub fn resource_counts(&self) -> Value {
        json!({"objects":self.objects.len(),"buffers":self.buffers.len(),"buffer_bytes":self.buffers.values().map(|b| b.size_bytes).sum::<usize>(),"views":self.views.len(),"scenes":self.scenes.len()})
    }

    pub(crate) fn has_scene(&self, id: &str) -> bool { self.scenes.contains_key(id) }

    pub(crate) fn release_unreferenced(&mut self, ids: Vec<String>) {
        if ids.is_empty() { return; }
        let refs = self.build_buffer_ref_counts();
        for id in ids {
            if !refs.contains_key(&id) { self.buffers.remove(&id); }
        }
    }

    pub(crate) fn is_overlay(&self, handle: &str) -> bool {
        self.overlays.contains_key(handle)
    }

    pub(crate) fn has_view(&self, view_id: &str) -> bool {
        self.views.contains_key(view_id)
    }

    // The object owns the immutable bundle. Capture packets hold their own
    // frozen copy. No shared file namespace or independently usable asset IDs.
    fn check_assets(&self, url: &str, files: &Value) -> Result<(), HostError> {
        let bad = || HostError::new("ERR_INVALID_ARGS", "Invalid managed mesh or resource quota exceeded");
        let map = files.as_object().ok_or_else(bad)?;
        if !matches!(url, "model.stl" | "model.dae") || !map.contains_key(url) || map.len()>33 {
            return Err(bad());
        }
        let mut total = 0;
        for (name, value) in map {
            if name != url && !name.split_once('.').is_some_and(|(stem, ext)|
                stem.strip_prefix('t').is_some_and(|n| n.parse::<u8>().is_ok_and(|i|i<32)) &&
                matches!(ext,"png"|"jpg"|"jpeg"|"webp")) { return Err(bad()); }
            let bytes = value.as_str().filter(|v| !v.is_empty() && v.len()<=5592408).ok_or_else(bad)?;
            let size = BASE64.decode(bytes).map_err(|_| bad())?.len();
            total += size;
            if size>4194304 || total>6291456 { return Err(bad()); }
        }
        let resident = self.objects.values().filter_map(|o| o.data.as_ref()?.get("managed")?.as_object())
            .flat_map(|m|m.values()).filter_map(Value::as_str).map(str::len).sum::<usize>();
        if resident + map.values().filter_map(Value::as_str).map(str::len).sum::<usize>() > 64*1024*1024 {
            return Err(bad());
        }
        Ok(())
    }

    pub fn view_snapshot(&self, view_id: &str) -> Value {
        let view = self.views.get(view_id);
        json!({
            "view_config": view.map(|v| &v.view_config),
            "camera_controls": view.map(|v| &v.camera_controls),
            "camera_pose": view.and_then(|v| self.world_camera_pose(v).ok()),
            "camera_view": view.and_then(|v| self.camera_state(v, v.camera_mount.is_some()).ok()),
            "render_mode": view.map(|v| v.render_mode.as_str()),
            "keyboard_shortcuts": view.map(|v| v.keyboard_shortcuts),
            "pick_config": view.map(|v| &v.pick_config),
            "overlays": self.overlays.values().filter(|o| o.view_id == view_id).collect::<Vec<_>>()
        })
    }

    pub(crate) fn camera_view(&self, view_id: &str) -> Result<Value, HostError> {
        let view = self.views.get(view_id)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
        self.camera_state(view, false)
    }

    fn validate_fov(value: &Value) -> Result<f64, HostError> {
        value.as_f64().filter(|fov| (10.0..=120.0).contains(fov))
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "Camera fov must be between 10 and 120 degrees"))
    }

    fn set_camera_view(&mut self, view_id: &str, camera: &Value) -> Result<Value, HostError> {
        let mut view = self.views.get(view_id).cloned()
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
        self.apply_camera(&mut view, camera)?;
        let state = self.camera_state(&view, view.camera_mount.is_some())?;
        self.views.insert(view_id.to_owned(), view);
        Ok(state)
    }

    pub(crate) fn update_view_camera_from_renderer(&mut self, view_id: &str, data: &Value) -> bool {
        if self.views.get(view_id).is_none_or(|view| view.camera_mount.is_some()) {
            return false;
        }
        let mut pose = json!({"eye": data["eye"], "target": data["target"], "up": data["up"]});
        if self.views[view_id].camera_projection["type"] == "orthographic"
            && data["projection"]["type"] == "orthographic" {
            pose["projection"] = data["projection"].clone();
        }
        self.set_camera_view(view_id, &pose).is_ok()
    }

    pub(crate) fn needs_camera_v2(&self, view_id: &str) -> bool {
        self.views.get(view_id).is_some_and(|view| view.camera_mount.is_some()
            || view.camera_projection["type"] != "perspective" || view.camera_clipping != "auto")
    }

    fn detach_camera(&mut self, view_id: &str) {
        let Some(view) = self.views.get(view_id).filter(|v| v.camera_mount.is_some()) else { return; };
        let pose = self.world_camera_pose(view).ok();
        if let Some(view) = self.views.get_mut(view_id) {
            if pose.is_some() { view.camera_pose = pose; }
            view.camera_mount = None;
        }
    }

    fn display_state(&self, view_id: &str, include_bounds: bool) -> Result<Value, HostError> {
        let view = self.views.get(view_id)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
        let scene_id = view.scene_id.as_deref()
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View is not attached to a scene"))?;
        let mut objects = Vec::new();
        let mut effective = HashMap::new();
        for obj in self.ordered_scene_objects(scene_id) {
            let visible = obj.visible && obj.parent.as_deref()
                .and_then(|parent| effective.get(parent).copied()).unwrap_or(true);
            effective.insert(obj.handle.as_str(), visible);
            let world = self.world_pose(obj)?;
            let mut record = json!({
                "handle": obj.handle, "data_seq": obj.data_seq, "type": obj.object_type, "name": obj.name, "tags": obj.tags,
                "parent": obj.parent, "visible": obj.visible, "effective_visible": visible,
                "local_transform": {"position": obj.pose.pos, "quaternion": obj.pose.quat},
                "world_transform": {"position": world.pos, "quaternion": world.quat},
                "geometry_scale": obj.geometry_scale, "color": obj.color, "data": obj.data,
            });
            if include_bounds {
                let world_bounds = self.geometry_bounds(obj, &world);
                record["bounds_status"] = json!(if world_bounds.is_some() { "computed" }
                    else if obj.object_type == "node" { "no_geometry" } else { "unavailable" });
                record["world_bounds"] = json!(world_bounds);
            }
            objects.push(record);
        }
        Ok(json!({
            "scene_id": scene_id, "view_id": view_id, "width": view.width, "height": view.height,
            "camera_view": self.camera_view(view_id)?, "view_config": view.view_config,
            "render_mode": view.render_mode,
            "environment": self.environment(scene_id), "objects": objects, "widgets": self.widgets.list(scene_id),
            "overlays": self.overlays.values().filter(|overlay| overlay.view_id == view_id).collect::<Vec<_>>(),
        }))
    }

    pub fn handle_command(&mut self, name: &str, args: &mut Value) -> Result<Value, HostError> {
        if !args.is_object() { return Err(HostError::new("ERR_INVALID_ARGS", "args must be an object")); }
        for key in ["scene_id", "view_id"] {
            if let Some(value) = args.get(key) {
                if value.as_str().map_or(true, str::is_empty) { return Err(HostError::new("ERR_INVALID_ARGS", format!("{} must be a nonempty string", key))); }
            }
        }
        let counters = (self.scene_counter, self.view_counter, self.buffer_counter, self.handle_counter);
        let result = self.execute_command(name, args);
        if result.is_ok() {
            // Legacy add_* may create a scene, but only after the complete command succeeds.
            if let Some(scene) = args.get("scene_id").and_then(Value::as_str) {
                if matches!(name, "attach_scene" | "add_node" | "add_primitive" | "add_points" | "add_lines" | "add_mesh" | "add_instances" | "load_mesh" | "add_text_3d") { self.ensure_scene(scene); }
            }
        } else {
            (self.scene_counter, self.view_counter, self.buffer_counter, self.handle_counter) = counters;
        }
        result
    }

    fn execute_command(&mut self, name: &str, args: &mut Value) -> Result<Value, HostError> {
        if matches!(name, "add_points" | "add_lines" | "add_mesh" | "add_instances" | "update_instances" | "update_points") {
            for (key, value) in args.as_object().unwrap() {
                if key != "tags" {
                    self.validate_buffer_refs(value)?;
                }
            }
        }
        if name == "clear_scene" {
            if let Some(view) = args["view_id"].as_str() {
                if self.views.get(view).and_then(|v| v.scene_id.as_deref()) != args["scene_id"].as_str() {
                    return Err(HostError::new("ERR_VIEW_REBOUND", "View does not display this Scene"));
                }
            }
        }
        // Validate scope before any mutation, including updates and clones.
        if let Some(handle) = args.get("handle").and_then(Value::as_str) {
            if let Some(obj) = self.objects.get(handle) {
                if let Some(scope) = args.get("scene_id").and_then(Value::as_str) {
                    if scope != obj.scene_id { return Err(HostError::new("ERR_INVALID_SCOPE", "Object belongs to another scene")); }
                }
                if matches!(name, "update_text_3d" | "remove_text_3d") {
                    if args.get("scene_id").is_none() {
                        return Err(HostError::new("ERR_INVALID_SCOPE", "3D text requires its Scene"));
                    }
                    if obj.object_type != "text3d" {
                        return Err(HostError::new("ERR_INVALID_TYPE", "Expected 3D text"));
                    }
                }
            }
            if let Some(obj) = self.overlays.get(handle) {
                // remove_object with only a Scene is a 3D lookup. SDKs retry
                // ERR_NOT_FOUND with a View when removing an overlay.
                if !(name == "remove_object" && args.get("view_id").is_none())
                    && args["view_id"].as_str() != Some(obj.view_id.as_str()) {
                    return Err(HostError::new("ERR_INVALID_SCOPE", "Overlay requires its owning View"));
                }
            }
        }
        if matches!(name, "set_object_colors" | "set_object_alphas" | "set_object_visibilities" | "set_object_transforms") {
            let items = args.get("items").and_then(Value::as_array)
                .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "items must be an array"))?;
            for item in items {
                let handle = self.require_string(item, "handle")?;
                if item.get("view_id").map_or(false, |v| v.as_str().map_or(true, str::is_empty)) {
                    return Err(HostError::new("ERR_INVALID_ARGS", "view_id must be a nonempty string"));
                }
                let obj = self.objects.get(&handle).ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                for scope in [args.get("scene_id"), item.get("scene_id")].into_iter().flatten() {
                    if scope.as_str() != Some(obj.scene_id.as_str()) { return Err(HostError::new("ERR_INVALID_SCOPE", "Object belongs to another scene")); }
                }
                if item.get("target").map_or(false, |t| t.as_str() != Some("scene")) {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Object batches only accept scene targets"));
                }
                match name {
                    "set_object_colors" => {
                        let color = self.get_optional_color(item, "rgba")?;
                        if color.is_none() { return Err(HostError::new("ERR_INVALID_ARGS", "rgba is required")); }
                        self.assert_color_range(color.as_ref(), "rgba")?;
                    }
                    "set_object_alphas" => {
                        let alpha = item.get("alpha").and_then(Value::as_f64).ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "alpha must be a number"))?;
                        if !(0.0..=1.0).contains(&alpha) { return Err(HostError::new("ERR_INVALID_ARGS", "alpha must be in [0, 1]")); }
                    }
                    "set_object_visibilities" => { self.require_bool(item, "visible")?; }
                    "set_object_transforms" => {
                        let pose = item.get("pose").ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "pose is required"))?;
                        self.parse_object_pose(item, Some(pose))?;
                    }
                    _ => unreachable!(),
                }
            }
        }
        self.add_log("debug", "host", format!("Received command: {}", name), HashMap::new());
        match name {
            // Scene & View
            "create_scene" => {
                let scene_id = self
                    .get_optional_string(args, "scene_id")
                    .unwrap_or_else(|| self.next_scene_id());
                self.ensure_scene(&scene_id);
                Ok(json!({ "scene_id": scene_id }))
            }
            "create_view" => {
                let source = args.get("capture_from").map(|value| {
                    self.views.get(value.as_str().unwrap_or_default()).cloned()
                        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Capture source View not found"))
                }).transpose()?;
                let scene_id = self
                    .get_optional_string(args, "scene_id")
                    .or_else(|| source.as_ref().and_then(|view| view.scene_id.clone()))
                    .unwrap_or_else(|| self.next_scene_id());
                let view_id = self
                    .get_optional_string(args, "view_id")
                    .unwrap_or_else(|| self.next_view_id());
                if self.views.contains_key(&view_id) {
                    return Err(HostError::new("ERR_ALREADY_EXISTS", "View ID already exists"));
                }
                let title = self
                    .get_optional_string(args, "title")
                    .unwrap_or_else(|| "FrameViz".to_string());
                let width = self.get_optional_u64(args, "width").unwrap_or_else(|| source.as_ref().map_or(800, |view| u64::from(view.width)));
                let height = self.get_optional_u64(args, "height").unwrap_or_else(|| source.as_ref().map_or(600, |view| u64::from(view.height)));
                if source.is_some() && (!(1..=8192).contains(&width) || !(1..=8192).contains(&height)) {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Capture dimensions must be between 1 and 8192"));
                }
                let (width, height) = (width as u32, height as u32);
                let decorations = args.get("window_decorations")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(true); // Default: true (decorations enabled)
                let mut view = ViewInfo {
                        scene_id: Some(scene_id.clone()),
                        title,
                        width,
                        height,
                        view_config: Host::default_view_config(),
                        camera_controls: Host::default_camera_controls(),
                        camera_pose: None,
                        camera_mount: None,
                        camera_projection: camera::default_projection(),
                        camera_clipping: json!("auto"),
                        render_mode: "solid".into(),
                        keyboard_shortcuts: true,
                        pick_config: serde_json::Map::new(),
                        decorations,
                };
                if let Some(source) = &source {
                    if source.scene_id.as_deref() != Some(&scene_id) {
                        return Err(HostError::new("ERR_INVALID_SCOPE", "Capture source belongs to another scene"));
                    }
                    view.camera_mount = source.camera_mount.clone();
                    view.camera_pose = source.camera_pose.clone();
                    view.camera_projection = source.camera_projection.clone();
                    view.camera_clipping = source.camera_clipping.clone();
                    view.render_mode = source.render_mode.clone();
                    view.view_config = source.view_config.clone();
                }
                if let Some(initial) = args.get("camera_view") {
                    let mut initial = initial.clone();
                    if source.is_some() && (initial.get("eye").is_some() || initial.get("position").is_some())
                        && initial.get("reference_frame").is_none() {
                        initial["reference_frame"] = Value::Null;
                    }
                    self.apply_camera(&mut view, &initial)?;
                }
                if source.is_some() {
                    view.camera_pose = Some(self.world_camera_pose(&view)?);
                    view.camera_mount = None;
                }
                if let Some(controls) = args.get("camera_controls") {
                    let controls = controls.as_object().ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "camera_controls must be an object"))?;
                    if controls.contains_key("fov") {
                        return Err(HostError::new("ERR_INVALID_ARGS", "Set FOV through camera_view"));
                    }
                    view.camera_controls.extend(controls.clone());
                }
                if let Some(config) = args.get("view_config") {
                    view.view_config.extend(Self::view_delta(config)?);
                }
                self.ensure_scene(&scene_id);
                if let Some(source_id) = args["capture_from"].as_str() {
                    let overlays: Vec<_> = self.overlays.iter().filter(|(_,o)| o.view_id == source_id)
                        .map(|(id, o)| {
                            let mut o = o.clone();
                            o.view_id = view_id.clone();
                            (format!("{view_id}/{id}"), o)
                        }).collect();
                    self.overlays.extend(overlays);
                }
                self.views.insert(view_id.clone(), view);
                Ok(json!({ "view_id": view_id, "scene_id": scene_id, "width": width, "height": height }))
            }
            "clear_scene" => {
                let scene_id = self.require_scene_id(args, name)?;
                let roots: Vec<_> = self.objects.values()
                    .filter(|obj| obj.scene_id == scene_id && obj.parent.is_none())
                    .map(|obj| obj.handle.clone()).collect();
                self.remove_subtrees(roots);
                if let Some(view_id) = self.get_optional_string(args, "view_id") {
                    let overlay_handles: Vec<String> = self
                        .overlays
                        .iter()
                        .filter(|(_, overlay)| overlay.view_id == view_id)
                        .map(|(handle, _)| handle.clone())
                        .collect();
                    for handle in overlay_handles {
                        self.overlays.remove(&handle);
                    }
                }
                Ok(json!({}))
            }
            "set_object_colors" => {
                let items = args.get("items").and_then(|v| v.as_array()).ok_or_else(|| {
                    HostError::new("ERR_INVALID_ARGS", "items must be an array")
                })?;
                let scene_id = self.get_optional_string(args, "scene_id");
                for item in items {
                    let mut item_mut = item.clone();
                    if let (Some(sid), Some(obj)) = (&scene_id, item_mut.as_object_mut()) {
                        obj.entry("scene_id").or_insert_with(|| json!(sid));
                    }
                    self.handle_command("set_color", &mut item_mut)?;
                }
                Ok(json!({}))
            }
            "set_object_alphas" => {
                let items = args.get("items").and_then(|v| v.as_array()).ok_or_else(|| {
                    HostError::new("ERR_INVALID_ARGS", "items must be an array")
                })?;
                let scene_id = self.get_optional_string(args, "scene_id");
                for item in items {
                    let mut item_mut = item.clone();
                    if let (Some(sid), Some(obj)) = (&scene_id, item_mut.as_object_mut()) {
                        obj.entry("scene_id").or_insert_with(|| json!(sid));
                    }
                    self.handle_command("set_alpha", &mut item_mut)?;
                }
                Ok(json!({}))
            }
            "set_object_visibilities" => {
                let items = args.get("items").and_then(|v| v.as_array()).ok_or_else(|| {
                    HostError::new("ERR_INVALID_ARGS", "items must be an array")
                })?;
                let scene_id = self.get_optional_string(args, "scene_id");
                for item in items {
                    let mut item_mut = item.clone();
                    if let (Some(sid), Some(obj)) = (&scene_id, item_mut.as_object_mut()) {
                        obj.entry("scene_id").or_insert_with(|| json!(sid));
                    }
                    self.handle_command("set_visible", &mut item_mut)?;
                }
                Ok(json!({}))
            }
            "destroy_scene" => {
                let scene_id = self.require_scene_id(args, name)?;
                let roots: Vec<_> = self.objects.values()
                    .filter(|obj| obj.scene_id == scene_id && obj.parent.is_none())
                    .map(|obj| obj.handle.clone()).collect();
                self.remove_subtrees(roots);
                for view in self.views.values_mut() {
                    if view.scene_id.as_deref() == Some(scene_id.as_str()) {
                        view.scene_id = None;
                    }
                }
                self.scenes.remove(&scene_id);
                self.widgets.destroy_scene(&scene_id);
                self.environments.remove(&scene_id);
                Ok(json!({}))
            }
            "destroy_view" => {
                let view_id = self.require_string(args, "view_id")?;
                let handles: Vec<String> = self
                    .overlays
                    .iter()
                    .filter(|(_, overlay)| overlay.view_id == view_id)
                    .map(|(handle, _)| handle.clone())
                    .collect();
                for handle in handles {
                    self.overlays.remove(&handle);
                }
                self.gizmos.remove(&view_id);
                self.views.remove(&view_id);
                Ok(json!({}))
            }
            "attach_scene" => {
                let view_id = self.require_string(args, "view_id")?;
                let scene_id = self.require_scene_id(args, name)?;
                if self.views.get(&view_id).is_some_and(|view| view.scene_id.as_deref() != Some(&scene_id)) {
                    self.detach_camera(&view_id);
                }
                let view = self.views.entry(view_id.clone()).or_insert(ViewInfo {
                    scene_id: Some(scene_id.clone()),
                    title: "FrameViz".to_string(),
                    width: 1280,
                    height: 720,
                    view_config: Host::default_view_config(),
                    camera_controls: Host::default_camera_controls(),
                    camera_pose: None,
                    camera_mount: None,
                    camera_projection: camera::default_projection(),
                    camera_clipping: json!("auto"),
                    render_mode: "solid".into(),
                    keyboard_shortcuts: true,
                    pick_config: serde_json::Map::new(),
                    decorations: true,  // Default: true
                });
                if view.scene_id.as_ref() != Some(&scene_id) {
                    self.gizmos.remove(&view_id);
                    view.scene_id = Some(scene_id.clone());
                }
                Ok(json!({ "view_id": view_id, "scene_id": scene_id }))
            }
            "list_scenes" => {
                let mut scene_counts: HashMap<String, usize> = HashMap::new();
                for scene_id in self.scenes.keys() {
                    scene_counts.insert(scene_id.clone(), 0);
                }
                for obj in self.objects.values() {
                    *scene_counts.entry(obj.scene_id.clone()).or_insert(0) += 1;
                }
                let mut scenes: Vec<Value> = scene_counts
                    .into_iter()
                    .map(|(scene_id, object_count)| json!({ "scene_id": scene_id, "object_count": object_count }))
                    .collect();
                scenes.sort_by(|a, b| {
                    a.get("scene_id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .cmp(b.get("scene_id").and_then(|v| v.as_str()).unwrap_or(""))
                });
                Ok(json!({ "scenes": scenes }))
            }
            "list_views" => {
                let mut views: Vec<Value> = self
                    .views
                    .iter()
                    .map(|(view_id, view)| {
                        json!({
                            "view_id": view_id,
                            "scene_id": view.scene_id,
                            "title": view.title,
                            "width": view.width,
                            "height": view.height
                        })
                    })
                    .collect();
                views.sort_by(|a, b| {
                    a.get("view_id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .cmp(b.get("view_id").and_then(|v| v.as_str()).unwrap_or(""))
                });
                Ok(json!({ "views": views }))
            }
            "get_environment" | "set_environment" => {
                let id = self.require_string(args, "scene_id")?;
                if !self.has_scene(&id) { return Err(HostError::new("ERR_NOT_FOUND","Scene not found")); }
                let state = self.environment(&id);
                if name == "get_environment" { return Ok(state); }
                let next = crate::environment::update(&state, &args["patch"])?;
                if let Some(handles) = args["patch"]["projections"].as_array() {
                    for h in handles { self.check_loaded_mesh(&id,h.as_str().unwrap())?; }
                }
                self.environments.insert(id,next.clone());
                Ok(next)
            }
            "get_view_config" => {
                let view_id = self.require_string(args, "view_id")?;
                if let Some(view) = self.views.get(&view_id) {
                    Ok(Value::Object(view.view_config.clone()))
                } else {
                    Err(HostError::new("ERR_NOT_FOUND", format!("View not found: {}", view_id)))
                }
            }
            "get_capabilities" => Ok(json!({"camera_view_v2":true,"managed_mesh_v1":true})),
            "get_camera_view" => {
                let view_id = self.require_string(args, "view_id")?;
                let view = self.views.get(&view_id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                match args.get("frame").map(Value::as_str) {
                    None | Some(Some("world")) => self.camera_state(view, false),
                    Some(Some("reference")) => self.camera_state(view, true),
                    _ => Err(HostError::new("ERR_INVALID_ARGS", "frame must be world or reference")),
                }
            },
            "set_camera_view" => {
                let view_id = self.require_string(args, "view_id")?;
                let camera = args["camera_view"].clone();
                let state = self.set_camera_view(&view_id, &camera)?;
                if camera.get("position").is_some() || camera.get("eye").is_some() {
                    args["camera_view"] = state;
                    if args["camera_view"]["reference_frame"].is_null() {
                        args["camera_view"]["reference_frame"] = Value::Null;
                    }
                }
                self.camera_view(&view_id)
            }
            "get_display_state" => {
                let include_bounds = args.get("include_bounds").map_or(Some(false), Value::as_bool)
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "include_bounds must be a boolean"))?;
                self.display_state(&self.require_string(args, "view_id")?, include_bounds)
            }
            "get_camera_controls" => {
                let view_id = self.require_string(args, "view_id")?;
                if let Some(view) = self.views.get(&view_id) {
                    Ok(Value::Object(view.camera_controls.clone()))
                } else {
                    Err(HostError::new("ERR_NOT_FOUND", format!("View not found: {}", view_id)))
                }
            }
            "get_scene_snapshot" => {
                let scene_id = self.require_scene_id(args, name)?;
                let snapshot = self.build_scene_snapshot(&scene_id)?;
                Ok(serde_json::to_value(snapshot).unwrap_or_else(|_| json!({})))
            }

            "add_widget" => {
                let scene = self.require_scene_id(args, name)?;
                if !self.scenes.contains_key(&scene) {
                    return Err(HostError::new("ERR_NOT_FOUND", "Scene not found"));
                }
                self.widgets.add(&scene, args)
            }
            "list_widgets" => {
                let scene = self.require_scene_id(args, name)?;
                Ok(json!({"widgets": self.widgets.list(&scene)}))
            }
            "get_widget" => {
                let scene = self.require_scene_id(args, name)?;
                self.widgets.get(&scene, args)
            }
            "set_widget_value" => {
                let scene = self.require_scene_id(args, name)?;
                self.widgets.set(&scene, args)
            }
            "remove_widget" => {
                let scene = self.require_scene_id(args, name)?;
                self.widgets.remove(&scene, args)
            }

            // Buffer management
            "create_buffer" => {
                let size_bytes = self.require_usize(args, "size_bytes")?;
                let dtype = self.require_string(args, "dtype")?;
                let dtype_size = self.get_dtype_size(&dtype)?;
                if size_bytes > MAX_BUFFER_BYTES || self.buffers.values().map(|b| b.size_bytes).sum::<usize>().checked_add(size_bytes).map_or(true, |n| n > MAX_TOTAL_BUFFER_BYTES) {
                    return Err(HostError::new("ERR_RESOURCE_LIMIT", "Buffer allocation limit exceeded"));
                }
                let shape = self.get_optional_usize_array(args, "shape");
                if args.get("shape").is_some() && shape.is_none() {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Invalid buffer shape"));
                }
                if let Some(ref shape_val) = shape {
                    let expected = shape_val.iter().try_fold(dtype_size, |n, d| n.checked_mul(*d))
                        .ok_or_else(|| HostError::new("ERR_RESOURCE_LIMIT", "Buffer shape overflows"))?;
                    if expected != size_bytes {
                        return Err(HostError::new(
                            "ERR_BUFFER_SIZE_MISMATCH",
                            format!("Shape mismatch: expected {} bytes, got {}", expected, size_bytes),
                        ));
                    }
                }
                let mut data = Vec::new();
                data.try_reserve_exact(size_bytes).map_err(|_| HostError::new("ERR_RESOURCE_LIMIT", "Buffer allocation failed"))?;
                data.resize(size_bytes, 0);
                let buffer_id = format!("b_{}", self.next_buffer_id());
                self.buffers.insert(
                    buffer_id.clone(),
                    BufferEntry {
                        bounds: Default::default(),
                        data: Arc::new(data),
                        received: Vec::new(),
                        size_bytes,
                        dtype,
                        shape,
                    },
                );
                Ok(json!({ "buffer_id": buffer_id }))
            }
            "free_buffer" => {
                let buffer_id = self.require_string(args, "buffer_id")?;
                if !self.buffers.contains_key(&buffer_id) {
                    return Err(HostError::new(
                        "ERR_NOT_FOUND",
                        format!("Buffer not found: {}", buffer_id),
                    ));
                }
                if self.build_buffer_ref_counts().get(&buffer_id).copied().unwrap_or(0) > 0 {
                    return Ok(json!({"retained": true}));
                }
                self.buffers.remove(&buffer_id);
                Ok(json!({"retained": false}))
            }

            // Primitives & geometry
            "add_node" => {
                let scene_id = self.require_scene_id(args, name)?;
                self.add_scene_object(scene_id, "node", args, None, Value::Null)
            }
            "add_primitive" => {
                let scene_id = self.require_scene_id(args, name)?;
                let ptype = self.require_string(args, "type")?;
                let color = self.get_optional_color(args, "color")?;
                self.assert_color_range(color.as_ref(), "add_primitive.color")?;
                let params = args.get("params").cloned().unwrap_or_else(|| json!({}));

                let data = json!({ "type": ptype, "params": params });
                self.add_scene_object(scene_id, "primitive", args, color, data)
            }
            "update_points" => {
                if args.as_object().unwrap().keys().any(|key| !matches!(key.as_str(),
                    "scene_id" | "handle" | "positions" | "colors" | "color" | "chunks" | "size")) {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Expected only point replacement fields"));
                }
                let handle = self.require_string(args, "handle")?;
                let obj = self.objects.get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Point cloud not found"))?;
                if obj.object_type != "points" {
                    return Err(HostError::new("ERR_INVALID_TYPE", "Expected a point cloud"));
                }
                let old = self.collect_buffer_ids_from_object(obj);
                args["scene_id"] = json!(obj.scene_id);
                if args.get("size").is_none() {
                    args["size"] = obj.data.as_ref().unwrap()["size"].clone();
                }
                let data = self.point_geometry(args)?;
                let parts = data["chunks"].as_array().map(Vec::as_slice)
                    .unwrap_or_else(|| std::slice::from_ref(&data));
                for part in parts {
                    self.validate_arrays(part, false)?;
                    if !part["colors"].is_null() && args.get("color").is_some() {
                        return Err(HostError::new("ERR_INVALID_ARGS", "Choose uniform or per-point color"));
                    }
                }
                let color = self.get_optional_color(args, "color")?.or_else(|| obj.color.clone());
                self.assert_color_range(color.as_ref(), "update_points.color")?;
                if let Some(c) = &color { args["color"] = json!(c); }
                let obj = self.objects.get_mut(&handle).unwrap();
                obj.data = Some(data);
                obj.color = color;
                obj.data_seq += 1;
                let seq = obj.data_seq;
                self.release_unreferenced(old);
                Ok(json!({"handle": handle, "data_seq": seq}))
            }
            "add_points" => {
                let scene_id = self.require_scene_id(args, name)?;
                let geometry = self.point_geometry(args)?;
                let color = self.get_optional_color(args, "color")?;
                self.assert_color_range(color.as_ref(), "add_points.color")?;
                let point_count = geometry["point_count"].as_u64()
                    .or_else(|| geometry["positions"]["shape"][0].as_u64()).unwrap_or(0);
                let result = self.add_scene_object(scene_id, "points", args, color, geometry)?;
                if point_count > POINT_COUNT_WARNING_THRESHOLD as u64 {
                    self.add_log("warn", "host", format!("Large point cloud: {point_count} points"), HashMap::new());
                }
                Ok(result)
            }
            "add_lines" => {
                let scene_id = self.require_scene_id(args, name)?;
                let positions = self.require_value(args, "positions")?;
                let indices = args.get("indices").cloned();
                let width = self.get_optional_f64(args, "width").unwrap_or(1.0);
                let color = self.get_optional_color(args, "color")?;
                self.assert_color_range(color.as_ref(), "add_lines.color")?;
                let data = json!({ "positions": positions, "indices": indices, "width": width });
                self.add_scene_object(scene_id, "lines", args, color, data)
            }
            "add_mesh" => {
                let scene_id = self.require_scene_id(args, name)?;
                let vertices = self.require_value(args, "vertices")?;
                let faces = self.require_value(args, "faces")?;
                let normals = args.get("normals").cloned();
                let colors = args.get("colors").cloned();
                let faces_format = args.get("faces_format").cloned();
                let mut color = self.get_optional_color(args, "color")?;
                if let Some(alpha) = args.get("alpha").and_then(|v| v.as_f64()) {
                    let base = color.unwrap_or_else(|| vec![1.0, 1.0, 1.0, 1.0]);
                    let mut rgba = if base.len() >= 3 { base } else { vec![1.0, 1.0, 1.0, 1.0] };
                    if rgba.len() < 4 {
                        rgba.push(alpha);
                    } else {
                        rgba[3] = alpha;
                    }
                    color = Some(rgba);
                }
                let data = json!({
                    "vertices": vertices, "faces": faces, "faces_format": faces_format,
                    "wireframe": args.get("wireframe"), "smooth_shading": args.get("smooth_shading"),
                    "normals": normals, "colors": colors,
                });
                self.add_scene_object(scene_id, "mesh", args, color, data)
            }
            "add_instances" => {
                let scene_id = self.require_scene_id(args, name)?;
                let inst_type = self.require_string(args, "type")?;
                let positions = self.require_value(args, "positions")?;
                let quats = args.get("quats").cloned();
                let scales = args.get("scales").cloned();
                let colors = args.get("colors").cloned();
                let params = args.get("params").cloned().unwrap_or_else(|| json!({}));
                let mut color = self.get_optional_color(args, "color")?;
                if let Some(alpha) = args.get("alpha").and_then(|v| v.as_f64()) {
                    let base = color.unwrap_or_else(|| vec![1.0, 1.0, 1.0, 1.0]);
                    let mut rgba = if base.len() >= 3 { base } else { vec![1.0, 1.0, 1.0, 1.0] };
                    if rgba.len() < 4 {
                        rgba.push(alpha);
                    } else {
                        rgba[3] = alpha;
                    }
                    color = Some(rgba);
                }
                self.assert_color_range(color.as_ref(), "add_instances.color")?;
                let data = json!({
                    "type": inst_type, "positions": positions, "quats": quats,
                    "scales": scales, "colors": colors, "params": params,
                });
                self.add_scene_object(scene_id, "instances", args, color, data)
            }
            "update_instances" => {
                let handle = self.require_string(args, "handle")?;
                
                // Get color first (before mutable borrow of objects)
                let mut color = self.get_optional_color(args, "color")?;
                if let Some(alpha) = args.get("alpha").and_then(|v| v.as_f64()) {
                    // Get existing color from object first
                    let existing_color = self.objects.get(&handle).and_then(|o| o.color.clone());
                    let base = color.or(existing_color).unwrap_or_else(|| vec![1.0, 1.0, 1.0, 1.0]);
                    let mut rgba = if base.len() >= 3 { base } else { vec![1.0, 1.0, 1.0, 1.0] };
                    if rgba.len() < 4 {
                        rgba.push(alpha);
                    } else {
                        rgba[3] = alpha;
                    }
                    color = Some(rgba);
                }
                if let Some(ref c) = color {
                    self.assert_color_range(Some(c), "update_instances.color")?;
                }

                let obj = self.objects.get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                if obj.object_type != "instances" {
                    return Err(HostError::new("ERR_INVALID_TYPE", "Expected instances"));
                }
                let mut data = obj.data.clone().unwrap();
                let old = self.collect_buffer_ids_from_object(obj);
                let mut spatial = false;
                for key in ["positions", "quats", "scales", "colors"] {
                    if let Some(value) = args.get(key) {
                        data[key] = value.clone();
                        spatial |= key != "colors";
                    }
                }
                if args.get("color").is_some() {
                    if args.get("colors").is_some() {
                        return Err(HostError::new("ERR_INVALID_ARGS", "Conflicting instance colors"));
                    }
                    data["colors"] = Value::Null;
                    args["colors"] = Value::Null;
                    args["alpha"] = json!(color.as_ref().and_then(|c| c.get(3)).copied().unwrap_or(1.0));
                }
                self.validate_arrays(&data, true)?;
                args["scene_id"] = json!(obj.scene_id);
                let obj = self.objects.get_mut(&handle).unwrap();
                obj.data = Some(data);
                if let Some(c) = color { obj.color = Some(c); }
                if spatial { obj.data_seq += 1; }
                let seq = obj.data_seq;
                self.release_unreferenced(old);
                Ok(json!({"data_seq": seq}))
            }
            "load_mesh" => {
                let scene_id = self.require_scene_id(args, name)?;
                let url = self.require_string(args, "url")?;
                let color = self.get_optional_color(args, "color")?;
                self.assert_color_range(color.as_ref(), "load_mesh.color")?;
                let mut data = json!({"url":url});
                if let Some(files) = args.get("managed") {
                    self.check_assets(&url, files)?;
                    data["managed"] = files.clone();
                }
                self.add_scene_object(scene_id, "loaded_mesh", args, color, data)
            }
            "add_text_3d" => {
                let scene_id = self.require_scene_id(args, name)?;
                let data = json!({
                    "text": args.get("text").cloned().unwrap_or_else(|| Value::String(String::new())),
                    "font_size": args.get("font_size").cloned(),
                    "color": args.get("color").cloned(),
                    "background_color": args.get("background_color").cloned(),
                });
                self.add_scene_object(scene_id, "text3d", args, None, data)
            }
            "update_text_3d" => {
                let handle = self.require_string(args, "handle")?;
                let new_pose = if let Some(pos) = args.get("pos") {
                    Some(self.parse_pose_from_pos(Some(pos))?)
                } else {
                    None
                };
                let new_text = args.get("text").cloned();
                let new_font_size = args.get("font_size").cloned();
                let new_color = args.get("color").cloned();

                let obj = self
                    .objects
                    .get_mut(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Object not found: {}", handle)))?;

                args["scene_id"] = json!(obj.scene_id);
                if let Some(text) = new_text {
                    if let Some(data) = obj.data.as_mut() {
                        if let Some(map) = data.as_object_mut() {
                            map.insert("text".to_string(), text);
                        }
                    }
                }
                if let Some(pose) = new_pose {
                    obj.pose.pos = pose.pos;
                }
                if let Some(font_size) = new_font_size {
                    if let Some(data) = obj.data.as_mut() {
                        if let Some(map) = data.as_object_mut() {
                            map.insert("font_size".to_string(), font_size);
                        }
                    }
                }
                if let Some(color) = new_color {
                    if let Some(data) = obj.data.as_mut() {
                        if let Some(map) = data.as_object_mut() {
                            map.insert("color".to_string(), color);
                        }
                    }
                }
                Ok(json!({}))
            }
            "remove_text_3d" => {
                let handle = self.require_string(args, "handle")?;
                let obj = self.objects.get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                args["scene_id"] = json!(obj.scene_id);
                let removed = self.remove_subtrees([handle]);
                Ok(json!({"removed": removed}))
            }
            "add_text_2d" => {
                let handle = format!("h_{}", self.next_handle_id());
                let view_id = self.require_string(args, "view_id")?;
                self.assert_color_range(self.get_optional_color(args, "color")?.as_ref(), "add_text_2d.color")?;
                let data = json!({
                    "text": args.get("text").cloned().unwrap_or_else(|| Value::String(String::new())),
                    "x": args.get("x").cloned(),
                    "y": args.get("y").cloned(),
                    "font_size": args.get("font_size").cloned(),
                    "color": args.get("color").cloned(),
                });
                self.overlays.insert(
                    handle.clone(),
                    ViewOverlay {
                        handle: handle.clone(),
                        object_type: "text2d".to_string(),
                        view_id,
                        data,
                    },
                );
                Ok(json!({ "handle": handle, "object_type": "text2d" }))
            }
            "update_text_2d" => {
                let handle = self.require_string(args, "handle")?;
                let new_color = self.get_optional_color(args, "color")?;
                self.assert_color_range(new_color.as_ref(), "update_text_2d.color")?;
                let new_text = args.get("text").cloned();
                let new_x = args.get("x").cloned();
                let new_y = args.get("y").cloned();
                let new_font_size = args.get("font_size").cloned();

                let overlay = self
                    .overlays
                    .get_mut(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Overlay not found: {}", handle)))?;

                if let Some(color) = new_color {
                    overlay.data["color"] = json!(color);
                }
                if let Some(text) = new_text {
                    overlay.data["text"] = text;
                }
                if let Some(x) = new_x {
                    overlay.data["x"] = x;
                }
                if let Some(y) = new_y {
                    overlay.data["y"] = y;
                }
                if let Some(font_size) = new_font_size {
                    overlay.data["font_size"] = font_size;
                }
                Ok(json!({}))
            }
            "remove_text_2d" => {
                let handle = self.require_string(args, "handle")?;
                let overlay = self.overlays.remove(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Overlay not found"))?;
                args["view_id"] = json!(overlay.view_id);
                Ok(json!({}))
            }
            "remove_object" => {
                let scene_id = self.get_optional_string(args, "scene_id");
                let view_id = self.get_optional_string(args, "view_id");
                if scene_id.is_some() && view_id.is_some() {
                    return Err(HostError::new(
                        "ERR_INVALID_SCOPE",
                        "Cannot specify both scene_id and view_id",
                    ));
                }
                if scene_id.is_none() && view_id.is_none() {
                    return Err(HostError::new(
                        "ERR_INVALID_SCOPE",
                        "Must specify either scene_id or view_id",
                    ));
                }
                let handle = self.require_string(args, "handle")?;
                if scene_id.is_some() {
                    if !self.objects.contains_key(&handle) {
                        return Err(HostError::new(
                            "ERR_NOT_FOUND",
                            format!("Object not found: {}", handle),
                        ));
                    }
                    let removed = self.remove_subtrees([handle]);
                    return Ok(json!({"removed": removed}));
                } else if let Some(_view_id) = view_id {
                    if !self.overlays.contains_key(&handle) {
                        return Err(HostError::new(
                            "ERR_NOT_FOUND",
                            format!("Overlay not found: {}", handle),
                        ));
                    }
                    self.overlays.remove(&handle);
                }
                Ok(json!({}))
            }
            "remove_objects" => {
                let scene_id = self.require_scene_id(args, name)?;
                let handles = args.get("handles").and_then(Value::as_array)
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "handles must be an array"))?;
                // Validate the whole batch before deleting anything.
                for value in handles {
                    let handle = value.as_str().ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "Invalid handle"))?;
                    let obj = self.objects.get(handle).ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                    if obj.scene_id != scene_id { return Err(HostError::new("ERR_INVALID_SCOPE", "Object belongs to another scene")); }
                }
                let removed = self.remove_subtrees(handles.iter().map(|h| h.as_str().unwrap().to_owned()));
                Ok(json!({"removed": removed}))
            }
            "clone_object" => {
                let handle = self.require_string(args, "handle")?;
                let group_id = args
                    .get("group_id")
                    .and_then(|v| v.as_str())
                    .map(|v| v.to_string());
                let source = self
                    .objects
                    .get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Object not found: {}", handle)))?
                    .clone();
                if let Some(files) = source.data.as_ref().and_then(|d| d.get("managed")) {
                    self.check_assets(source.data.as_ref().unwrap()["url"].as_str().unwrap_or_default(), files)?;
                }
                args["scene_id"] = json!(source.scene_id);
                let new_handle = format!("h_{}", self.next_handle_id());
                let mut cloned = source.clone();
                cloned.handle = new_handle.clone();
                cloned.data_seq = 1;
                if let Some(group_id) = group_id {
                    cloned.group_id = Some(group_id);
                }
                let snapshot = serde_json::to_value(&cloned).unwrap();
                self.objects.insert(new_handle.clone(), cloned);
                Ok(json!({ "handle": new_handle, "object": snapshot }))
            }
            "is_object_alive" => {
                let handle = self.require_string(args, "handle")?;
                let alive = self.objects.contains_key(&handle) || self.overlays.contains_key(&handle);
                Ok(json!({ "alive": alive }))
            }

            // Transform & display
            "set_transform" => self.set_object_pose(args),
            "set_object_transforms" => {
                let items = args.get_mut("items").and_then(Value::as_array_mut)
                    .expect("batch was validated");
                for item in items {
                    self.set_object_pose(item)?;
                }
                Ok(json!({}))
            }
            "set_parent" => self.set_parent(args),
            "set_object_metadata" => {
                let handle = self.require_string(args, "handle")?;
                let (name, tags) = self.metadata(args)?;
                let obj = self.objects.get_mut(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                if let Some(name) = name { obj.name = name; }
                if let Some(tags) = tags { obj.tags = tags; }
                args["scene_id"] = json!(obj.scene_id);
                Ok(json!({}))
            }
            "set_geometry_scale" => {
                let handle = self.require_string(args, "handle")?;
                let scale = self.require_vec3(&self.require_value(args, "geometry_scale")?, "geometry_scale")?;
                let obj = self.objects.get_mut(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                obj.geometry_scale = Some(scale);
                args["scene_id"] = json!(obj.scene_id);
                Ok(json!({}))
            }
            "set_color" => {
                let handle = self.require_string(args, "handle")?;
                let color = self.get_optional_color(args, "rgba")?;
                self.assert_color_range(color.as_ref(), "set_color.rgba")?;
                let explicit_target = self.get_optional_string(args, "target");
                let has_overlay = self.overlays.contains_key(&handle);
                let has_object = self.objects.contains_key(&handle);
                let target = explicit_target.unwrap_or_else(|| {
                    if has_overlay && !has_object {
                        "overlay".to_string()
                    } else {
                        "scene".to_string()
                    }
                });

                let old_refs = self.objects.get(&handle).and_then(|o| o.data.as_ref())
                    .map(|data| {
                        let chunk_colors = data["chunks"].as_array().into_iter().flatten()
                            .filter_map(|chunk| chunk.get("colors"));
                        data.get("colors").into_iter().chain(chunk_colors)
                            .flat_map(|colors| self.collect_buffer_ids(colors)).collect::<Vec<_>>()
                    }).unwrap_or_default();
                let mut counts = if old_refs.is_empty() { HashMap::new() } else { self.build_buffer_ref_counts() };
                if target == "overlay" {
                    let overlay = self.overlays.get_mut(&handle)
                        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Overlay not found"))?;
                    if let Some(color) = &color {
                        overlay.data["color"] = json!(color);
                    }
                    if let Some(map) = args.as_object_mut() {
                        map.insert("target".to_string(), Value::String("overlay".to_string()));
                    }
                } else {
                    let obj = self.objects.get_mut(&handle)
                        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                    obj.color = color;
                    // Clear vertex colors flag when converting to uniform color
                    if let Some(data) = &mut obj.data {
                        if let Some(data_obj) = data.as_object_mut() {
                            data_obj.remove("alpha_override");
                            data_obj.remove("colors");
                            if let Some(chunks) = data_obj.get_mut("chunks").and_then(Value::as_array_mut) {
                                for chunk in chunks {
                                    if let Some(chunk) = chunk.as_object_mut() {
                                        chunk.remove("colors");
                                    }
                                }
                            }
                        }
                    }
                }
                let new_refs = self.objects.get(&handle).map(|o| self.collect_buffer_ids_from_object(o)).unwrap_or_default();
                self.release_buffers(old_refs.into_iter().filter(|id| !new_refs.contains(id)).collect(), &mut counts);
                Ok(json!({}))
            }
            "set_alpha" => {
                let handle = self.require_string(args, "handle")?;
                let alpha = args.get("alpha")
                    .and_then(|v| v.as_f64())
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "alpha must be a number".to_string()))?;
                if !(0.0..=1.0).contains(&alpha) {
                    return Err(HostError::new("ERR_INVALID_ARGS", "alpha must be in [0.0, 1.0]".to_string()));
                }

                let obj = self.objects.get_mut(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                // File material slots have no single RGB. Preserve absence of tint
                // on clones, snapshot restoration and independent alpha writes.
                if obj.object_type == "loaded_mesh" && obj.color.is_none() {
                    obj.data.get_or_insert_with(|| json!({}))["alpha_override"] = json!(alpha);
                    return Ok(json!({}));
                }
                let mut rgba = obj.color.take().unwrap_or_else(|| vec![1.0; 4]);
                rgba.resize(4, 1.0);
                rgba[3] = alpha;
                obj.color = Some(rgba);
                Ok(json!({}))
            }
            "set_visible" => {
                let handle = self.require_string(args, "handle")?;
                let visible = self.require_bool(args, "visible")?;
                let explicit_target = self.get_optional_string(args, "target");
                let has_overlay = self.overlays.contains_key(&handle);
                let has_object = self.objects.contains_key(&handle);
                let target = explicit_target.unwrap_or_else(|| {
                    if has_overlay && !has_object {
                        "overlay".to_string()
                    } else {
                        "scene".to_string()
                    }
                });

                if target == "overlay" {
                    let overlay = self.overlays.get_mut(&handle)
                        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Overlay not found"))?;
                    overlay.data["visible"] = json!(visible);
                    if let Some(map) = args.as_object_mut() {
                        map.insert("target".to_string(), Value::String("overlay".to_string()));
                    }
                } else {
                    let obj = self.objects.get_mut(&handle)
                        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                    obj.visible = visible;
                }
                Ok(json!({}))
            }

            // Getters
            "get_transform" => {
                let handle = self.require_string(args, "handle")?;
                let obj = self.objects.get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                let space = match args.get("space") {
                    None => "local",
                    Some(value) => value.as_str().unwrap_or(""),
                };
                let (pose, legacy_scale) = match space {
                    "local" => (obj.pose.clone(), obj.geometry_scale),
                    "world" => (self.world_pose(obj)?, None),
                    _ => return Err(HostError::new("ERR_INVALID_ARGS", "space must be local or world")),
                };
                let mut result = json!({
                    "pose": pose.legacy_wire(legacy_scale),
                    "transform": {"position": pose.pos, "quaternion": pose.quat},
                    "geometry_scale": obj.geometry_scale,
                });
                if args.get("matrix").and_then(Value::as_bool) == Some(true) {
                    result["matrix"] = json!(pose.matrix());
                }
                Ok(result)
            }
            "get_color" => {
                let handle = self.require_string(args, "handle")?;
                let obj = self
                    .objects
                    .get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Object not found: {}", handle)))?;
                // Check if mesh has vertex colors (colors in data)
                if let Some(data) = &obj.data {
                    if data["colors"].is_object() || data["chunks"].as_array().is_some_and(|chunks|
                        chunks.iter().any(|chunk| chunk["colors"].is_object())) {
                        return Ok(json!({ "has_vertex_colors": true }));
                    }
                }
                let mut rgba = obj.color.clone().unwrap_or_else(|| {
                    let a = obj.data.as_ref().and_then(|v| v["alpha_override"].as_f64()).unwrap_or(1.0);
                    vec![1.0, 1.0, 1.0, a]
                });
                if rgba.len() == 3 {
                    rgba.push(1.0);
                }
                Ok(json!({ "rgba": rgba }))
            }
            "get_alpha" => {
                let handle = self.require_string(args, "handle")?;
                let obj = self
                    .objects
                    .get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Object not found: {}", handle)))?;
                let alpha = obj.color.as_ref().and_then(|c| c.get(3).copied())
                    .or_else(|| obj.data.as_ref()?.get("alpha_override")?.as_f64())
                    .unwrap_or(1.0);
                Ok(json!({ "alpha": alpha }))
            }
            "get_visible" => {
                let handle = self.require_string(args, "handle")?;
                let obj = self
                    .objects
                    .get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Object not found: {}", handle)))?;
                Ok(json!({ "visible": obj.visible }))
            }
            "list_objects" => {
                let scene_id = self.require_scene_id(args, name)?;
                let include_internal = args.get("include_internal").and_then(Value::as_bool).unwrap_or(true);
                let mut objects = Vec::new();
                let mut effective = HashMap::new();
                let mut groups: HashMap<&str, (&SceneObject, usize, bool)> = HashMap::new();
                for obj in self.ordered_scene_objects(&scene_id) {
                    let visible = obj.visible && obj.parent.as_deref()
                        .and_then(|parent| effective.get(parent).copied()).unwrap_or(true);
                    effective.insert(obj.handle.as_str(), visible);
                    if let Some(group) = obj.group_id.as_deref().filter(|_| !include_internal) {
                        let entry = groups.entry(group).or_insert((obj, 0, visible));
                        entry.1 += 1;
                    } else {
                        objects.push(json!({
                            "handle": obj.handle, "data_seq": obj.data_seq, "type": obj.object_type, "parent": obj.parent,
                            "name": obj.name, "tags": obj.tags, "visible": obj.visible,
                            "effective_visible": visible,
                        }));
                    }
                }
                for (group, (obj, count, visible)) in groups {
                    objects.push(json!({
                        "handle": group, "type": obj.object_type, "visible": obj.visible,
                        "effective_visible": visible, "group": true, "group_size": count,
                    }));
                }
                Ok(json!({"objects": objects}))
            }

            // Camera
            "set_camera_pose" => {
                let view_id = self.require_string(args, "view_id")?;
                let eye_val = args
                    .get("eye")
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "eye is required"))?;
                let target_val = args
                    .get("target")
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "target is required"))?;
                let up_val = args
                    .get("up")
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "up is required"))?;
                let _eye = self.require_vec3(eye_val, "eye")?;
                let _target = self.require_vec3(target_val, "target")?;
                let _up = self.require_vec3(up_val, "up")?;
                self.set_camera_view(&view_id, &json!({"eye": _eye, "target": _target, "up": _up}))?;
                self.add_log(
                    "debug",
                    "core",
                    "Camera pose set".to_string(),
                    self.fields_from_args(args, &["view_id", "eye", "target"]),
                );
                Ok(json!({}))
            }
            "get_camera_pose" => {
                // Host-side cache is only updated by set_camera_pose (programmatic),
                // not by user interaction in the viewer. Always return empty here
                // and let the viewer's camera_pose_response event carry real-time data.
                let _view_id = self.require_string(args, "view_id")?;
                Ok(json!({}))
            }
            "reset_camera" => {
                let view_id = self.require_string(args, "view_id")?;
                let view = self.views.get(&view_id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                if view.camera_mount.is_some() {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Set mounted camera pose with explicit reference_frame"));
                }
                let mode = self.get_optional_string(args, "mode").unwrap_or_else(|| "fit_scene".to_string());
                if mode == "fit_object" {
                    let fit_handle = self
                        .get_optional_string(args, "fit_handle")
                        .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "fit_handle is required when mode=fit_object"))?;
                    let object = self.objects.get(&fit_handle)
                        .ok_or_else(|| HostError::new("ERR_NOT_FOUND", format!("Object not found: {}", fit_handle)))?;
                    if view.scene_id.as_deref() != Some(object.scene_id.as_str()) {
                        return Err(HostError::new("ERR_INVALID_SCOPE", "Camera target belongs to another scene"));
                    }
                }
                self.add_log(
                    "debug",
                    "core",
                    "Camera reset".to_string(),
                    self.fields_from_args(args, &["view_id", "mode"]),
                );
                Ok(json!({}))
            }
            "set_camera_controls" => {
                let view_id = self.require_string(args, "view_id")?;
                if let Some(fov) = args.get("fov") { Self::validate_fov(fov)?; }
                let view = self.views.get_mut(&view_id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                if let Some(fov) = args.get("fov") {
                    view.camera_projection = json!({"type":"perspective","fov":fov});
                }
                for (key, value) in args.as_object().unwrap() {
                    if key != "view_id" && key != "scene_id" && key != "fov" {
                        view.camera_controls.insert(key.clone(), value.clone());
                    }
                }
                self.add_log(
                    "debug",
                    "core",
                    "Camera controls configured".to_string(),
                    self.fields_from_args(args, &["view_id"]),
                );
                Ok(json!({}))
            }

            // Gizmo
            "attach_gizmo" => {
                let view_id = self.require_string(args, "view_id")?;
                let handle = self.require_string(args, "handle")?;
                let view = self.views.get(&view_id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                let object = self.objects.get(&handle)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
                if view.scene_id.as_deref() != Some(object.scene_id.as_str()) {
                    return Err(HostError::new("ERR_INVALID_SCOPE", "Gizmo object belongs to another scene"));
                }
                let mode = self.get_optional_string(args, "mode");
                self.gizmos.insert(
                    view_id.clone(),
                    GizmoState {
                        handle: handle.clone(),
                        mode,
                    },
                );
                self.add_log(
                    "info",
                    "core",
                    "Gizmo attached".to_string(),
                    self.fields_from_args(args, &["view_id", "handle", "mode", "mask"]),
                );
                Ok(json!({}))
            }
            "set_gizmo_mode" => {
                let view_id = self.require_string(args, "view_id")?;
                let mode = self.get_optional_string(args, "mode");
                if let Some(state) = self.gizmos.get_mut(&view_id) {
                    if mode.is_some() {
                        state.mode = mode;
                    }
                }
                self.add_log(
                    "info",
                    "core",
                    "Gizmo config updated".to_string(),
                    self.fields_from_args(args, &["view_id", "mode", "mask", "size"]),
                );
                Ok(json!({}))
            }
            "detach_gizmo" => {
                let view_id = self.require_string(args, "view_id")?;
                self.gizmos.remove(&view_id);
                self.add_log(
                    "info",
                    "core",
                    "Gizmo detached".to_string(),
                    self.fields_from_args(args, &["view_id"]),
                );
                Ok(json!({}))
            }

            // Picking
            "set_pick_config" => {
                let id = self.require_string(args, "view_id")?;
                // Keep only validated pick settings. Never store transport fields in a View.
                let mut patch = serde_json::Map::new();
                for (key, value) in args.as_object().unwrap() {
                    let valid = match key.as_str() {
                        "enabled" | "ctrl_modifier" => value.is_boolean(),
                        "mode" => matches!(value.as_str(), Some("object" | "point")),
                        "button" => value.as_u64().is_some_and(|n| n <= 2),
                        "marker_size" | "point_threshold" | "line_threshold" =>
                            value.as_f64().is_some_and(|n| n.is_finite() && n >= 0.0),
                        "highlight_color" => value.as_array().is_some_and(|values| {
                            matches!(values.len(), 3 | 4) && values.iter().all(|v|
                                v.as_f64().is_some_and(|n| (0.0..=1.0).contains(&n)))
                        }),
                        _ => continue,
                    };
                    if !valid {
                        return Err(HostError::new("ERR_INVALID_ARGS", format!("Invalid pick setting: {key}")));
                    }
                    patch.insert(key.clone(), value.clone());
                }
                let view = self.views.get_mut(&id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                view.pick_config.extend(patch);
                self.add_log(
                    "debug",
                    "core",
                    "Pick config set".to_string(),
                    self.fields_from_args(args, &["view_id", "enabled", "button"]),
                );
                Ok(json!({}))
            }
            "clear_pick_highlight" => {
                self.add_log(
                    "debug",
                    "core",
                    "Pick highlight cleared".to_string(),
                    self.fields_from_args(args, &["view_id"]),
                );
                Ok(json!({}))
            }
            "get_picked_info" => Ok(json!({
                "hit_type": "none",
                "handle": null,
                "point_world": null,
                "normal_world": null,
                "point_index": null
            })),
            "get_pick_config" => Ok(json!({})),

            // View control
            "set_view" => {
                let view_id = self.require_string(args, "view_id")?;
                if self.views.get(&view_id).is_some_and(|view| view.camera_mount.is_some()) {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Set mounted camera pose with explicit reference_frame"));
                }
                self.add_log(
                    "debug",
                    "core",
                    "View preset changed".to_string(),
                    self.fields_from_args(args, &["view_id", "view", "fit_all"]),
                );
                Ok(json!({}))
            }
            "set_keyboard_shortcuts" => {
                let view_id = self.require_string(args, "view_id")?;
                let enabled = args["enabled"].as_bool()
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "enabled must be a boolean"))?;
                let view = self.views.get_mut(&view_id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                view.keyboard_shortcuts = enabled;
                Ok(json!({}))
            }
            "set_render_mode" => {
                let view_id = self.require_string(args, "view_id")?;
                let mode = self.require_string(args, "mode")?;
                if !matches!(mode.as_str(), "solid" | "wireframe" | "points") {
                    return Err(HostError::new("ERR_INVALID_ARGS", "Render mode must be solid, wireframe or points"));
                }
                let view = self.views.get_mut(&view_id)
                    .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "View not found"))?;
                view.render_mode = mode;
                self.add_log(
                    "debug",
                    "core",
                    "Render mode changed".to_string(),
                    self.fields_from_args(args, &["view_id", "mode"]),
                );
                Ok(json!({}))
            }
            "set_view_config" => {
                let updates = Self::view_delta(&args["config"])?;
                if let Some(view_id) = self.get_optional_string(args, "view_id") {
                    if let Some(view) = self.views.get_mut(&view_id) {
                        view.view_config.extend(updates);
                    }
                }
                self.add_log(
                    "debug",
                    "core",
                    "View config updated".to_string(),
                    self.fields_from_args(args, &["view_id"]),
                );
                Ok(json!({}))
            }
            "set_performance_mode" => {
                let id = self.require_string(args,"view_id")?;
                let delta = Self::view_delta(&json!({"performance_mode":args["mode"]}))?;
                self.views.get_mut(&id).ok_or_else(||HostError::new("ERR_NOT_FOUND","View not found"))?.view_config.extend(delta);
                self.add_log(
                    "debug",
                    "core",
                    "Performance mode changed".to_string(),
                    self.fields_from_args(args, &["view_id", "mode"]),
                );
                Ok(json!({}))
            }
            "set_interaction_mode" => Ok(json!({})),

            // Logging
            "set_log_config" => {
                if let Some(min_level) = self.get_optional_string(args, "min_level") {
                    self.log_config.min_level = min_level.to_lowercase();
                }
                if let Some(sinks) = args.get("sinks").and_then(|v| v.as_array()) {
                    for sink in sinks {
                        if sink.get("type").and_then(|v| v.as_str()) == Some("event") {
                            let enabled = sink.get("enabled").and_then(|v| v.as_bool()).unwrap_or(false);
                            self.log_config.event_sink = enabled;
                        }
                    }
                }
                Ok(json!({}))
            }
            "read_logs" => {
                let after_seq = self.get_optional_u64(args, "after_seq").unwrap_or(0);
                let limit = self.get_optional_u64(args, "limit").unwrap_or(50) as usize;
                let entries: Vec<LogEntry> = self
                    .logs
                    .iter()
                    .filter(|entry| entry.seq > after_seq)
                    .take(limit)
                    .cloned()
                    .collect();
                let next_after_seq = entries.last().map(|e| e.seq).unwrap_or(after_seq);
                Ok(json!({ "next_after_seq": next_after_seq, "entries": entries }))
            }

            _ => Err(HostError::new(
                "ERR_INVALID_ARGS",
                format!("Command not implemented: {}", name),
            )),
        }
    }

    fn add_log(&mut self, level: &str, logger: &str, msg: String, fields: HashMap<String, Value>) {
        let entry = LogEntry {
            seq: self.next_log_seq(),
            ts_ms: now_ms(),
            level: level.to_string(),
            logger: logger.to_string(),
            msg,
            fields,
        };
        self.logs.push(entry.clone());
        if self.logs.len() > LOG_BUFFER_LIMIT {
            self.logs.remove(0);
        }
        if self.should_emit_log_event(&entry) {
            if let Some(sender) = &self.log_sender {
                let _ = sender.send(entry);
            }
        }
    }

    fn should_emit_log_event(&self, entry: &LogEntry) -> bool {
        if !self.log_config.event_sink {
            return false;
        }
        log_level_value(&entry.level) >= log_level_value(&self.log_config.min_level)
    }

    fn next_scene_id(&mut self) -> String {
        loop {
            self.scene_counter += 1;
            let id = format!("s_{}", self.scene_counter);
            if !self.scenes.contains_key(&id) { return id; }
        }
    }

    fn next_view_id(&mut self) -> String {
        loop {
            self.view_counter += 1;
            let id = format!("v_{}", self.view_counter);
            if !self.views.contains_key(&id) { return id; }
        }
    }

    fn next_buffer_id(&mut self) -> u64 {
        self.buffer_counter += 1;
        self.buffer_counter
    }

    fn next_handle_id(&mut self) -> u64 {
        self.handle_counter += 1;
        self.handle_counter
    }

    fn next_log_seq(&mut self) -> u64 {
        self.log_seq += 1;
        self.log_seq
    }

    fn ensure_scene(&mut self, scene_id: &str) {
        self.scenes.entry(scene_id.to_string()).or_insert_with(now_ms);
    }

    fn require_scene_id(&self, args: &Value, name: &str) -> Result<String, HostError> {
        let scene_id = self
            .get_optional_string(args, "scene_id")
            .ok_or_else(|| HostError::new("ERR_MISSING_SCENE_ID", format!("Missing scene_id for {}", name)))?;
        Ok(scene_id)
    }

    fn require_string(&self, args: &Value, key: &str) -> Result<String, HostError> {
        self.get_optional_string(args, key)
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", format!("Missing {}", key)))
    }

    fn require_bool(&self, args: &Value, key: &str) -> Result<bool, HostError> {
        args.get(key)
            .and_then(|v| v.as_bool())
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", format!("Missing {}", key)))
    }

    fn require_usize(&self, args: &Value, key: &str) -> Result<usize, HostError> {
        self.get_optional_u64(args, key)
            .map(|v| v as usize)
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", format!("Missing {}", key)))
    }

    fn require_value(&self, args: &Value, key: &str) -> Result<Value, HostError> {
        args.get(key)
            .cloned()
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", format!("Missing {}", key)))
    }

    fn get_optional_string(&self, args: &Value, key: &str) -> Option<String> {
        args.get(key).and_then(|v| v.as_str()).map(|s| s.to_string())
    }

    fn get_optional_u64(&self, args: &Value, key: &str) -> Option<u64> {
        args.get(key).and_then(|v| v.as_u64())
    }

    fn get_optional_f64(&self, args: &Value, key: &str) -> Option<f64> {
        args.get(key).and_then(|v| v.as_f64())
    }

    fn get_optional_usize_array(&self, args: &Value, key: &str) -> Option<Vec<usize>> {
        args.get(key)
            .and_then(|v| v.as_array())
            .and_then(|items| items.iter().map(|item| item.as_u64().and_then(|n| usize::try_from(n).ok())).collect())
    }

    fn get_optional_color(&self, args: &Value, key: &str) -> Result<Option<Vec<f64>>, HostError> {
        let value = match args.get(key) {
            Some(v) => v,
            None => return Ok(None),
        };
        let arr = value
            .as_array()
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", format!("{} must be an array", key)))?;
        let mut result = Vec::new();
        for val in arr {
            let num = val.as_f64().ok_or_else(|| {
                HostError::new("ERR_INVALID_ARGS", format!("{} must be numeric", key))
            })?;
            result.push(num);
        }
        Ok(Some(result))
    }

    fn ordered_scene_objects(&self, scene_id: &str) -> Vec<&SceneObject> {
        let mut by_parent: HashMap<Option<&str>, Vec<&SceneObject>> = HashMap::new();
        for obj in self.objects.values().filter(|obj| obj.scene_id == scene_id) {
            by_parent.entry(obj.parent.as_deref()).or_default().push(obj);
        }
        for siblings in by_parent.values_mut() {
            siblings.sort_unstable_by(|a, b| b.handle.cmp(&a.handle));
        }
        let mut ordered = Vec::new();
        let mut stack = by_parent.remove(&None).unwrap_or_default();
        while let Some(obj) = stack.pop() {
            ordered.push(obj);
            if let Some(children) = by_parent.remove(&Some(obj.handle.as_str())) {
                stack.extend(children);
            }
        }
        ordered
    }

    fn remove_subtrees(&mut self, roots: impl IntoIterator<Item = String>) -> Vec<String> {
        let mut children: HashMap<String, Vec<String>> = HashMap::new();
        for obj in self.objects.values() {
            if let Some(parent) = &obj.parent {
                children.entry(parent.clone()).or_default().push(obj.handle.clone());
            }
        }
        let mut stack: Vec<_> = roots.into_iter().collect();
        let mut removed = HashSet::new();
        while let Some(handle) = stack.pop() {
            if self.objects.contains_key(&handle) && removed.insert(handle.clone()) {
                if let Some(children) = children.remove(&handle) {
                    stack.extend(children);
                }
            }
        }
        for state in self.environments.values_mut() {
            crate::environment::forget_removed(state, &removed);
        }
        let detached: Vec<_> = self.views.iter()
            .filter(|(_,view)| view.camera_mount.as_ref().is_some_and(|mount| removed.contains(&mount.frame)))
            .map(|(id,_)| id.clone()).collect();
        for view in detached { self.detach_camera(&view); }
        let mut counts = self.build_buffer_ref_counts();
        for handle in &removed {
            if let Some(obj) = self.objects.remove(handle) {
                self.release_buffers(self.collect_buffer_ids_from_object(&obj), &mut counts);
            }
        }
        self.gizmos.retain(|_, gizmo| !removed.contains(&gizmo.handle));
        let mut removed: Vec<_> = removed.into_iter().collect();
        removed.sort_unstable();
        removed
    }

    fn validate_parent(&self, scene: &str, parent: Option<&Value>) -> Result<Option<String>, HostError> {
        let Some(value) = parent.filter(|value| !value.is_null()) else {
            return Ok(None);
        };
        let id = value.as_str()
            .filter(|id| !id.is_empty())
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "parent must be a handle or null"))?;
        let obj = self.objects.get(id)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Parent object not found"))?;
        if obj.scene_id != scene {
            return Err(HostError::new("ERR_INVALID_SCOPE", "Parent belongs to another scene"));
        }
        Ok(Some(id.to_owned()))
    }

    fn metadata(&self, args: &Value) -> Result<(Option<String>, Option<Value>), HostError> {
        let name = args.get("name").map(|value| {
            value.as_str().filter(|name| name.len() <= 1024).map(str::to_owned)
                .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "name must be at most 1024 UTF-8 bytes"))
        }).transpose()?;
        let tags = args.get("tags").map(|value| {
            if !value.is_object() || value.to_string().len() > 16 * 1024 {
                return Err(HostError::new("ERR_INVALID_ARGS", "tags must be a JSON object of at most 16 KiB"));
            }
            Ok(value.clone())
        }).transpose()?;
        Ok((name, tags))
    }

    fn add_scene_object(
        &mut self,
        scene_id: String,
        object_type: &str,
        args: &mut Value,
        color: Option<Vec<f64>>,
        data: Value,
    ) -> Result<Value, HostError> {
        let parent = self.validate_parent(&scene_id, args.get("parent"))?;
        let (name, tags) = self.metadata(args)?;
        let (mut pose, geometry_scale) = self.parse_object_pose(args, args.get("pose"))?;
        if object_type == "text3d" && args.get("pose").is_none() {
            pose = self.parse_pose_from_pos(args.get("pos"))?;
        }
        let handle = format!("h_{}", self.next_handle_id());
        // Existing renderer and SDK pose fields remain readable during migration.
        args["pose"] = pose.legacy_wire(geometry_scale);
        if let Some(scale) = geometry_scale {
            args["geometry_scale"] = json!(scale);
        }
        if object_type == "text3d" {
            args["pos"] = json!(pose.pos);
        }
        let group_id = if object_type == "points" {
            self.get_optional_string(args, "group_id")
        } else {
            None
        };
        self.objects.insert(handle.clone(), SceneObject {
            data_seq: 1,
            handle: handle.clone(),
            object_type: object_type.to_owned(),
            scene_id,
            pose,
            parent,
            name: name.unwrap_or_default(),
            tags: tags.unwrap_or_else(|| json!({})),
            geometry_scale,
            color,
            visible: true,
            group_id,
            data: (!data.is_null()).then_some(data),
        });
        Ok(json!({"handle": handle, "object_type": object_type}))
    }

    // Validate the complete candidate before replacing any live references.
    fn validate_arrays(&self, data: &Value, instances: bool) -> Result<(), HostError> {
        let rows = data["positions"]["shape"][0].as_u64()
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "Expected Nx3 positions"))?;
        for (field, dtype, width) in [
            ("positions", "f32", 3), ("colors", "u8", 3), ("quats", "f32", 4), ("scales", "f32", 3)
        ] {
            if !instances && matches!(field, "quats" | "scales") { continue; }
            let value = &data[field];
            if value.is_null() && field != "positions" { continue; }
            let invalid = || HostError::new("ERR_INVALID_ARGS", format!("Invalid {field} for {rows} rows"));
            let entry = value["buffer_id"].as_str().and_then(|id| self.buffers.get(id)).ok_or_else(invalid)?;
            if value["dtype"] != dtype || value["shape"] != json!([rows, width]) {
                return Err(invalid());
            }
            if dtype == "f32" && entry.data.chunks_exact(4)
                .any(|b| !f32::from_le_bytes(b.try_into().unwrap()).is_finite()) {
                return Err(invalid());
            }
        }
        Ok(())
    }

    fn point_geometry(&self, args: &Value) -> Result<Value, HostError> {
        let size = match args.get("size") {
            None => 3.0,
            Some(v) => v.as_f64().filter(|n| *n > 0.0)
                .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "Expected positive size"))?,
        };
        let Some(chunks) = args.get("chunks") else {
            return Ok(json!({
                "positions": self.require_value(args, "positions")?,
                "colors": args.get("colors"), "size": size,
            }));
        };
        if ["positions", "colors", "group_id"].iter().any(|key| args.get(*key).is_some()) {
            return Err(HostError::new("ERR_INVALID_ARGS", "chunks cannot be combined with positions, colors or group_id"));
        }
        let chunks = chunks.as_array().filter(|chunks| !chunks.is_empty())
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "chunks must be a nonempty array"))?;
        let mut count = 0_u64;
        for chunk in chunks {
            let positions = self.require_value(chunk, "positions")?;
            let shape = positions["shape"].as_array().filter(|shape| shape.len() == 2 && shape[1] == 3);
            let rows = shape.and_then(|shape| shape[0].as_u64())
                .filter(|rows| *rows > 0 && positions["dtype"] == "f32" && positions["buffer_id"].is_string())
                .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "chunk positions must reference an f32 Nx3 buffer"))?;
            if let Some(colors) = chunk.get("colors").filter(|colors| !colors.is_null()) {
                let valid_shape = colors["shape"].as_array().is_some_and(|shape|
                    shape.len() == 2 && shape[0] == rows && shape[1] == 3);
                if !valid_shape || colors["dtype"] != "u8" || !colors["buffer_id"].is_string() {
                    return Err(HostError::new("ERR_INVALID_ARGS", "chunk colors must reference a matching u8 RGB buffer"));
                }
            }
            count = count.checked_add(rows)
                .ok_or_else(|| HostError::new("ERR_RESOURCE_LIMIT", "point count overflow"))?;
        }
        Ok(json!({"chunks": chunks, "size": size, "point_count": count}))
    }

    pub(crate) fn annotate_interaction(&self, scene_id: &str, event: &str, data: &mut Value) -> bool {
        let Some(handle) = data.get("handle").and_then(Value::as_str) else {
            let data = data.as_object_mut().expect("event data was validated");
            for key in ["name", "tags", "ancestors"] { data.remove(key); }
            return event != "transformed";
        };
        let obj = self.objects.get(handle).filter(|obj| obj.scene_id == scene_id)
            .or_else(|| self.objects.values().find(|obj|
                obj.scene_id == scene_id && obj.group_id.as_deref() == Some(handle)));
        let Some(obj) = obj else {
            if event == "pick_info_response" {
                for key in ["handle", "point_index", "instance_index", "data_seq", "geometry_stale", "point_world", "normal_world", "name", "tags"] {
                    data[key] = Value::Null;
                }
                data["hit_type"] = json!("none");
                data["ancestors"] = json!([]);
                return true;
            }
            return false;
        };
        if matches!(event, "picked" | "pick_info_response") {
            data["geometry_stale"] = json!(data["data_seq"].as_u64() != Some(obj.data_seq));
        }
        data["name"] = json!(obj.name);
        data["tags"] = obj.tags.clone();
        let mut ancestors = Vec::new();
        let mut parent = obj.parent.as_deref();
        while let Some(id) = parent {
            let ancestor = &self.objects[id];
            ancestors.push(json!({"handle": id, "name": ancestor.name, "tags": ancestor.tags}));
            parent = ancestor.parent.as_deref();
        }
        ancestors.reverse();
        data["ancestors"] = json!(ancestors);
        if event == "transformed" {
            let Ok(world) = self.world_pose(obj) else { return false; };
            data["pose"] = json!(obj.pose);
            data["local_transform"] = json!({"position": obj.pose.pos, "quaternion": obj.pose.quat});
            data["world_transform"] = json!({"position": world.pos, "quaternion": world.quat});
            if let Some(scale) = obj.geometry_scale {
                data["scale"] = json!(scale);
            }
        }
        true
    }

    fn world_pose(&self, obj: &SceneObject) -> Result<Pose, HostError> {
        let mut chain = vec![obj];
        let mut parent = obj.parent.as_deref();
        while let Some(id) = parent {
            let ancestor = &self.objects[id];
            chain.push(ancestor);
            parent = ancestor.parent.as_deref();
        }
        chain.into_iter().rev().try_fold(Pose::identity(), |pose, obj| pose.compose(&obj.pose))
    }

    fn set_parent(&mut self, args: &mut Value) -> Result<Value, HostError> {
        let handle = self.require_string(args, "handle")?;
        let obj = self.objects.get(&handle)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
        let parent_value = args.get("parent")
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "parent is required"))?;
        let parent = self.validate_parent(&obj.scene_id, Some(parent_value))?;
        let mut ancestor = parent.as_deref();
        while let Some(id) = ancestor {
            if id == handle {
                return Err(HostError::new("ERR_INVALID_ARGS", "Parent relationship would create a cycle"));
            }
            ancestor = self.objects[id].parent.as_deref();
        }
        let pose = if let Some(local) = args.get("local_transform") {
            self.parse_pose(Some(local), false)?
        } else if obj.parent == parent {
            obj.pose.clone()
        } else {
            let world = self.world_pose(obj)?;
            if let Some(id) = &parent {
                self.world_pose(&self.objects[id])?.inverse().compose(&world)?
            } else {
                world
            }
        };
        let obj = self.objects.get_mut(&handle).expect("object was validated");
        obj.parent = parent;
        obj.pose = pose;
        args["scene_id"] = json!(obj.scene_id);
        Ok(json!({"parent": obj.parent, "pose": obj.pose}))
    }

    fn set_object_pose(&mut self, args: &mut Value) -> Result<Value, HostError> {
        let handle = self.require_string(args, "handle")?;
        let input = args.get("pose")
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "pose is required"))?;
        let (pose, scale) = self.parse_object_pose(args, Some(input))?;
        let obj = self.objects.get_mut(&handle)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Object not found"))?;
        obj.pose = pose;
        if let Some(scale) = scale {
            obj.geometry_scale = Some(scale);
        }
        args["scene_id"] = json!(obj.scene_id);
        args["pose"] = obj.pose.legacy_wire(scale);
        Ok(json!({}))
    }

    fn parse_object_pose(&self, args: &Value, pose: Option<&Value>) -> Result<(Pose, Option<[f64; 3]>), HostError> {
        let legacy_scale = pose.and_then(|p| p.get("scale")).or_else(|| args.get("scale"));
        let mut scale = None;
        for value in [args.get("geometry_scale"), legacy_scale].into_iter().flatten()
        {
            let parsed = self.require_vec3(value, "geometry_scale")?;
            if scale.is_some_and(|previous| previous != parsed) {
                return Err(HostError::new("ERR_INVALID_ARGS", "conflicting geometry scale fields"));
            }
            scale = Some(parsed);
        }
        Ok((self.parse_pose(pose, true)?, scale))
    }

    fn parse_pose(&self, value: Option<&Value>, legacy_scale: bool) -> Result<Pose, HostError> {
        let Some(value) = value else { return Ok(Pose::identity()); };
        if let Some(items) = value.as_array() {
            if items.len() != 7 {
                return Err(HostError::new("ERR_INVALID_ARGS", "pose array must contain 7 numbers"));
            }
            let mut numbers = [0.0; 7];
            for (number, item) in numbers.iter_mut().zip(items) {
                *number = item.as_f64()
                    .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "pose array must contain numbers"))?;
            }
            let [x, y, z, qx, qy, qz, qw] = numbers;
            return Ok(Pose { pos: [x, y, z], quat: Pose::normalized([qx, qy, qz, qw])? });
        }
        let map = value.as_object()
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "pose must be an object or a 7-element array"))?;
        if !legacy_scale && map.contains_key("scale") || map.contains_key("geometry_scale") || map.contains_key("matrix") {
            return Err(HostError::new("ERR_INVALID_ARGS", "pose accepts translation and rotation"));
        }
        let mut pose = Pose::identity();
        for (canonical, alias) in [("position", "pos"), ("quaternion", "quat")] {
            let primary = map.get(canonical);
            let old = map.get(alias);
            if primary.is_some() && old.is_some() && primary != old {
                return Err(HostError::new("ERR_INVALID_ARGS", format!("conflicting {canonical} and {alias}")));
            }
            if let Some(value) = primary.or(old) {
                if canonical == "position" {
                    pose.pos = self.require_vec3(value, "position")?;
                } else {
                    pose.quat = Pose::normalized(self.require_vec4(value, "quaternion")?)?;
                }
            }
        }
        Ok(pose)
    }

    fn parse_pose_from_pos(&self, pos_val: Option<&Value>) -> Result<Pose, HostError> {
        let mut pose = Pose::identity();
        if let Some(pos) = pos_val {
            pose.pos = self.require_vec3(pos, "pos")?;
        }
        Ok(pose)
    }

    fn require_vec3(&self, value: &Value, key: &str) -> Result<[f64; 3], HostError> {
        let arr = value.as_array().ok_or_else(|| {
            HostError::new(
                "ERR_INVALID_ARGS",
                format!("{} must be an array of length 3", key),
            )
        })?;
        if arr.len() != 3 {
            return Err(HostError::new(
                "ERR_INVALID_ARGS",
                format!("{} must be an array of length 3", key),
            ));
        }
        let mut out = [0.0; 3];
        for (idx, item) in arr.iter().enumerate() {
            out[idx] = item.as_f64().ok_or_else(|| {
                HostError::new(
                    "ERR_INVALID_ARGS",
                    format!("{} must contain only numbers", key),
                )
            })?;
        }
        Ok(out)
    }

    fn require_vec4(&self, value: &Value, key: &str) -> Result<[f64; 4], HostError> {
        let arr = value.as_array().ok_or_else(|| {
            HostError::new(
                "ERR_INVALID_ARGS",
                format!("{} must be an array of length 4", key),
            )
        })?;
        if arr.len() != 4 {
            return Err(HostError::new(
                "ERR_INVALID_ARGS",
                format!("{} must be an array of length 4", key),
            ));
        }
        let mut out = [0.0; 4];
        for (idx, item) in arr.iter().enumerate() {
            out[idx] = item.as_f64().ok_or_else(|| {
                HostError::new(
                    "ERR_INVALID_ARGS",
                    format!("{} must contain only numbers", key),
                )
            })?;
        }
        Ok(out)
    }

    fn assert_color_range(&self, color: Option<&Vec<f64>>, context: &str) -> Result<(), HostError> {
        let Some(color) = color else {
            return Ok(());
        };
        if color.len() < 3 {
            return Err(HostError::new(
                "ERR_INVALID_ARGS",
                format!("{}: color must be an array [r,g,b] with values in [0,1].", context),
            ));
        }
        let limit = color.len().min(4);
        for i in 0..limit {
            let val = color[i];
            if !(0.0..=1.0).contains(&val) || val.is_nan() {
                return Err(HostError::new(
                    "ERR_INVALID_ARGS",
                    format!("{}: color component {}={} out of range [0,1].", context, i, val),
                ));
            }
        }
        Ok(())
    }

    fn get_dtype_size(&self, dtype: &str) -> Result<usize, HostError> {
        match dtype {
            "f32" | "u32" => Ok(4),
            "u16" => Ok(2),
            "u8" => Ok(1),
            _ => Err(HostError::new(
                "ERR_INVALID_ARGS",
                format!("Unsupported dtype: {}", dtype),
            )),
        }
    }

    fn validate_buffer_refs(&self, value: &Value) -> Result<(), HostError> {
        if let Some(map) = value.as_object() {
            if map.contains_key("buffer_id") {
                let id = self.require_string(value, "buffer_id")?;
                let entry = self.buffers.get(&id).ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Buffer not found"))?;
                if entry.size_bytes != 0 && entry.received.as_slice() != [(0, entry.size_bytes)] {
                    return Err(HostError::new("ERR_BUFFER_INCOMPLETE", "Buffer upload is incomplete"));
                }
                let dtype = self.require_string(value, "dtype")?;
                let shape = self.get_optional_usize_array(value, "shape").ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "Buffer reference requires a valid shape"))?;
                let bytes = shape.iter().try_fold(self.get_dtype_size(&dtype)?, |n, d| n.checked_mul(*d));
                if dtype != entry.dtype || bytes != Some(entry.size_bytes) {
                    return Err(HostError::new("ERR_BUFFER_SIZE_MISMATCH", "Buffer reference does not match uploaded data"));
                }
            }
            for child in map.values() { self.validate_buffer_refs(child)?; }
        } else if let Some(items) = value.as_array() {
            for child in items { self.validate_buffer_refs(child)?; }
        }
        Ok(())
    }

    fn collect_buffer_ids(&self, data: &Value) -> Vec<String> {
        let mut ids = Vec::new();
        self.collect_buffer_ids_recursive(data, &mut ids);
        ids
    }

    fn collect_buffer_ids_recursive(&self, data: &Value, ids: &mut Vec<String>) {
        if let Some(map) = data.as_object() {
            if let Some(buffer_id) = map.get("buffer_id").and_then(|v| v.as_str()) {
                ids.push(buffer_id.to_string());
            }
            for value in map.values() {
                self.collect_buffer_ids_recursive(value, ids);
            }
        } else if let Some(arr) = data.as_array() {
            for value in arr {
                self.collect_buffer_ids_recursive(value, ids);
            }
        }
    }

    fn collect_buffer_ids_from_object(&self, obj: &SceneObject) -> Vec<String> {
        obj.data
            .as_ref()
            .map(|data| self.collect_buffer_ids(data))
            .unwrap_or_default()
    }

    fn build_buffer_ref_counts(&self) -> HashMap<String, usize> {
        let mut counts = HashMap::new();
        for obj in self.objects.values() {
            for buffer_id in self.collect_buffer_ids_from_object(obj) {
                *counts.entry(buffer_id).or_insert(0) += 1;
            }
        }
        counts
    }

    fn release_buffers(&mut self, buffer_ids: Vec<String>, counts: &mut HashMap<String, usize>) {
        for buffer_id in buffer_ids {
            if let Some(count) = counts.get_mut(&buffer_id) {
                if *count > 0 {
                    *count -= 1;
                }
                if *count == 0 {
                    self.buffers.remove(&buffer_id);
                    counts.remove(&buffer_id);
                }
            }
        }
    }

    fn fields_from_args(&self, args: &Value, keys: &[&str]) -> HashMap<String, Value> {
        let mut fields = HashMap::new();
        if let Some(map) = args.as_object() {
            for key in keys {
                if let Some(value) = map.get(*key) {
                    fields.insert((*key).to_string(), value.clone());
                }
            }
        }
        fields
    }
}

fn log_level_value(level: &str) -> i32 {
    match level {
        "trace" => 10,
        "debug" => 20,
        "info" => 30,
        "warn" => 40,
        "error" => 50,
        _ => 30,
    }
}

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}
