use super::{Host, HostError, Pose, ViewInfo};
use serde_json::{json, Value};

#[derive(Clone, Debug)]
pub(super) struct CameraMount {
    pub(super) frame: String,
    pub(super) pose: Pose,
}

fn invalid(message: impl Into<String>) -> HostError {
    HostError::new("ERR_INVALID_ARGS", message)
}

fn unit(vector: [f64; 3]) -> Result<[f64; 3], HostError> {
    let magnitude = vector[0].hypot(vector[1]).hypot(vector[2]);
    if magnitude <= f64::MIN_POSITIVE || !magnitude.is_finite() {
        return Err(invalid(
            "Camera direction and up must define a finite basis",
        ));
    }
    Ok(vector.map(|v| v / magnitude))
}

fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

fn look_at(eye: [f64; 3], target: [f64; 3], up: [f64; 3]) -> Result<Pose, HostError> {
    let back = unit(std::array::from_fn(|i| eye[i] - target[i]))?;
    let candidate = cross(unit(up)?, back);
    if candidate.iter().map(|v| v * v).sum::<f64>() < 1e-24 {
        return Err(invalid(
            "Camera up must not be parallel to the viewing direction",
        ));
    }
    let right = unit(candidate)?;
    let up = cross(back, right);
    let m = [right, up, back];
    let trace = m[0][0] + m[1][1] + m[2][2];
    let quat = if trace > 0.0 {
        let s = (trace + 1.0).sqrt() * 2.0;
        [
            (m[1][2] - m[2][1]) / s,
            (m[2][0] - m[0][2]) / s,
            (m[0][1] - m[1][0]) / s,
            s / 4.0,
        ]
    } else {
        let i = (0..3).max_by(|&a, &b| m[a][a].total_cmp(&m[b][b])).unwrap();
        let j = (i + 1) % 3;
        let k = (i + 2) % 3;
        let s = (1.0 + m[i][i] - m[j][j] - m[k][k]).sqrt() * 2.0;
        let mut q = [0.0; 4];
        q[i] = s / 4.0;
        q[j] = (m[i][j] + m[j][i]) / s;
        q[k] = (m[i][k] + m[k][i]) / s;
        q[3] = (m[j][k] - m[k][j]) / s;
        q
    };
    Ok(Pose {
        pos: eye,
        quat: Pose::normalized(quat)?,
    })
}

fn world_look_at(pose: &Pose) -> Value {
    let direction = pose.rotate([0., 0., -1.]);
    let target: [f64; 3] = std::array::from_fn(|i| pose.pos[i] + direction[i]);
    json!({"eye": pose.pos, "target": target, "up": pose.rotate([0., 1., 0.])})
}

pub(super) fn default_projection() -> Value {
    json!({"type":"perspective", "fov":30.0})
}

fn validate_projection(value: &Value) -> Result<(), HostError> {
    let fields: &[&str] = match value["type"].as_str() {
        Some("perspective") => &["type", "fov"],
        Some("orthographic") => &["type", "ortho_height"],
        Some("pinhole") => &["type", "fx", "fy", "cx", "cy", "image_size", "distortion"],
        _ => return Err(invalid("Unknown Camera View projection")),
    };
    if let Some(key) = value
        .as_object()
        .and_then(|map| map.keys().find(|key| !fields.contains(&key.as_str())))
    {
        return Err(invalid(format!(
            "Unsupported camera projection parameter: {key}"
        )));
    }
    let number = |key: &str| {
        value[key]
            .as_f64()
            .filter(|v| v.is_finite())
            .ok_or_else(|| invalid(format!("Projection {key} must be finite")))
    };
    match value["type"].as_str() {
        Some("perspective") => {
            Host::validate_fov(&value["fov"])?;
        }
        Some("orthographic") if number("ortho_height")? > 0.0 => {}
        Some("pinhole") => {
            let [fx, fy, cx, cy] = [number("fx")?, number("fy")?, number("cx")?, number("cy")?];
            let field = value["image_size"]
                .as_array()
                .filter(|v| v.len() == 2)
                .ok_or_else(|| invalid("Pinhole image_size must be [width, height]"))?;
            let [width, height] = [field[0].as_u64(), field[1].as_u64()]
                .map(|v| v.filter(|v| (1..=32768).contains(v)));
            let (Some(width), Some(height)) = (width, height) else {
                return Err(invalid(
                    "Pinhole image_size must contain positive pixel dimensions",
                ));
            };
            if fx <= 0.0 || fy <= 0.0 {
                return Err(invalid("Pinhole fx and fy must be positive"));
            }
            let radius = ((cx + 0.5).abs().max((width as f64 - 0.5 - cx).abs()) / fx)
                .hypot((cy + 0.5).abs().max((height as f64 - 0.5 - cy).abs()) / fy);
            if !radius.is_finite() || radius > 1e5 || radius < 1e-8 {
                return Err(invalid(
                    "Pinhole field exceeds the renderer's numeric range",
                ));
            }
            if let Some(coefficients) = value.get("distortion").filter(|v| !v.is_null()) {
                let coefficients = coefficients
                    .as_array()
                    .filter(|v| v.len() == 5)
                    .ok_or_else(|| {
                        invalid("Pinhole distortion must contain five OpenCV coefficients")
                    })?;
                let mut d = [0.0; 5];
                for (coefficient, item) in d.iter_mut().zip(coefficients) {
                    *coefficient = item
                        .as_f64()
                        .filter(|v| v.is_finite())
                        .ok_or_else(|| invalid("Pinhole distortion coefficients must be finite"))?
                        .abs();
                }
                let [k1, k2, p1, p2, k3] = d;
                // On this enlarged disk, the distortion offset is a contraction, and
                // inverting any pixel in the declared image stays inside the disk.
                let r = radius * 1.5;
                let r2 = r * r;
                let offset = k1 * r2 + k2 * r2 * r2 + k3 * r2 * r2 * r2 + 3.0 * (p1 + p2) * r;
                let derivative = 3.0 * k1 * r2
                    + 5.0 * k2 * r2 * r2
                    + 7.0 * k3 * r2 * r2 * r2
                    + 8.0 * (p1 + p2) * r;
                if offset > 1.0 / 3.0 || derivative > 0.75 {
                    return Err(invalid(
                        "Pinhole distortion exceeds the supported invertible field",
                    ));
                }
            }
        }
        _ => {
            return Err(invalid(
                "Camera projection must be perspective, pinhole or positive-height orthographic",
            ))
        }
    }
    Ok(())
}

impl Host {
    pub(super) fn world_camera_pose(&self, view: &ViewInfo) -> Result<Value, HostError> {
        if let Some(mount) = &view.camera_mount {
            let frame = self.objects.get(&mount.frame).ok_or_else(|| {
                HostError::new("ERR_NOT_FOUND", "Camera reference frame not found")
            })?;
            return Ok(world_look_at(
                &self.world_pose(frame)?.compose(&mount.pose)?,
            ));
        }
        Ok(view.camera_pose.clone().unwrap_or_else(|| {
            json!({
                "eye":[1.5,1.5,1.5], "target":[0,0,0], "up":[0,0,1]
            })
        }))
    }

    pub(super) fn camera_state(
        &self,
        view: &ViewInfo,
        reference: bool,
    ) -> Result<Value, HostError> {
        let mut state = if !reference {
            self.world_camera_pose(view)?
        } else if let Some(mount) = &view.camera_mount {
            json!({"reference_frame": mount.frame, "position": mount.pose.pos, "quaternion": mount.pose.quat})
        } else {
            let world = self.world_camera_pose(view)?;
            let pose = look_at(
                self.require_vec3(&world["eye"], "eye")?,
                self.require_vec3(&world["target"], "target")?,
                self.require_vec3(&world["up"], "up")?,
            )?;
            json!({"reference_frame":null,"position":pose.pos,"quaternion":pose.quat})
        };
        state["projection"] = view.camera_projection.clone();
        state["clipping"] = view.camera_clipping.clone();
        Ok(state)
    }

    pub(super) fn apply_camera(
        &self,
        view: &mut ViewInfo,
        camera: &Value,
    ) -> Result<(), HostError> {
        let args = camera
            .as_object()
            .ok_or_else(|| invalid("camera_view must be an object"))?;
        let rigid = args.contains_key("position") || args.contains_key("quaternion");
        let look = ["eye", "target", "up"]
            .iter()
            .any(|k| args.contains_key(*k));
        let reference = args.get("reference_frame");
        if args.is_empty()
            || args.keys().any(|key| {
                !matches!(
                    key.as_str(),
                    "position"
                        | "quaternion"
                        | "eye"
                        | "target"
                        | "up"
                        | "reference_frame"
                        | "projection"
                        | "clipping"
                )
            })
        {
            return Err(invalid(
                "Camera View requires a known pose, projection or clipping field",
            ));
        }
        if rigid && look || reference.is_some() && !(rigid || look) {
            return Err(invalid(
                "A reference_frame requires one complete camera pose",
            ));
        }
        if (rigid || look) && view.camera_mount.is_some() && reference.is_none() {
            return Err(invalid(
                "Changing a mounted camera pose requires explicit reference_frame",
            ));
        }
        if look {
            if reference.is_some_and(|value| !value.is_null()) {
                return Err(invalid("A mounted camera requires position and quaternion"));
            }
            let eye = self.require_vec3(&camera["eye"], "eye")?;
            let target = self.require_vec3(&camera["target"], "target")?;
            let up = camera
                .get("up")
                .map(|v| self.require_vec3(v, "up"))
                .transpose()?
                .unwrap_or([0., 0., 1.]);
            look_at(eye, target, up)?;
            view.camera_pose = Some(json!({"eye":eye,"target":target,"up":up}));
            view.camera_mount = None;
        } else if rigid {
            let pose = Pose {
                pos: self.require_vec3(&camera["position"], "position")?,
                quat: Pose::normalized(self.require_vec4(&camera["quaternion"], "quaternion")?)?,
            };
            if let Some(reference) = reference.filter(|v| !v.is_null()) {
                let frame = reference
                    .as_str()
                    .ok_or_else(|| invalid("reference_frame must be a scene object handle"))?;
                let object = self.objects.get(frame).ok_or_else(|| {
                    HostError::new("ERR_NOT_FOUND", "Camera reference frame not found")
                })?;
                if view.scene_id.as_deref() != Some(object.scene_id.as_str()) {
                    return Err(HostError::new(
                        "ERR_INVALID_SCOPE",
                        "Camera reference frame belongs to another scene",
                    ));
                }
                let world = self.world_pose(object)?.compose(&pose)?;
                view.camera_pose = Some(world_look_at(&world));
                view.camera_mount = Some(CameraMount {
                    frame: frame.to_owned(),
                    pose,
                });
            } else {
                view.camera_pose = Some(world_look_at(&pose));
                view.camera_mount = None;
            }
        }
        if let Some(projection) = camera.get("projection") {
            validate_projection(projection)?;
            view.camera_projection = projection.clone();
        }
        if let Some(clipping) = camera.get("clipping") {
            if clipping.as_str() != Some("auto") {
                let pair = clipping
                    .as_array()
                    .filter(|v| v.len() == 2)
                    .ok_or_else(|| invalid("clipping must be 'auto' or [near, far]"))?;
                match (pair[0].as_f64(), pair[1].as_f64()) {
                    (Some(near), Some(far)) if 0.0 < near && near < far && far.is_finite() => {}
                    _ => return Err(invalid("clipping requires 0 < near < far")),
                }
            }
            view.camera_clipping = clipping.clone();
        }
        Ok(())
    }
}
