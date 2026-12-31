//! Resolve once, before fan-out. Viewers never merge independent deltas.
use crate::host::HostError;
use serde_json::{json, Value};

fn invalid(key: &str) -> HostError {
    HostError::new(
        "ERR_INVALID_ARGS",
        format!("Invalid environment field: {key}"),
    )
}
fn standard() -> Value {
    json!({"z":0.0,"size":10.0,"surface":true,"color":[0.85,0.91,0.90],
        "grid":true,"grid_spacing":0.2,"grid_color":[0.46,0.60,0.61],"fade":true})
}
fn color(rgb: &Value) -> bool {
    rgb.as_array().is_some_and(|v| {
        v.len() == 3
            && v.iter()
                .all(|x| x.as_f64().is_some_and(|n| (0.0..=1.0).contains(&n)))
    })
}
fn preset(v: &Value) -> bool {
    matches!(v.as_str(), Some("technical" | "minimal" | "studio"))
}
fn resolve(name: &Value, overrides: Value) -> Value {
    let mut floor = standard();
    let background = match name.as_str() {
        Some("minimal") => {
            floor = Value::Null;
            json!([1, 1, 1])
        }
        Some("studio") => json!([0.855, 0.905, 0.897]),
        _ => {
            floor["surface"] = json!(false);
            json!([0.89, 0.92, 0.95])
        }
    };
    let mut state = json!({"preset":name,"background":background,"lighting":name,
        "ground":floor,"smooth":name=="studio","finish":name=="studio","projections":[]});
    for (k, v) in overrides.as_object().unwrap() {
        state[k] = v.clone();
    }
    state["overrides"] = overrides;
    state
}
pub fn default_state() -> Value {
    resolve(&json!("technical"), json!({}))
}

pub fn update(prev: &Value, delta: &Value) -> Result<Value, HostError> {
    let patch = delta.as_object().ok_or_else(|| invalid("patch"))?;
    let mut opts = if delta["reset"] == true {
        json!({})
    } else {
        prev["overrides"].clone()
    };
    let mut name = &prev["preset"];
    for (key, v) in patch {
        match key.as_str() {
            "preset" if preset(v) => {
                name = v;
                continue;
            }
            "reset" if v.is_boolean() => continue,
            "background" if color(v) => (),
            "lighting" if preset(v) => (),
            "smooth" | "finish" if v.is_boolean() => (),
            "projections"
                if v.as_array()
                    .is_some_and(|a| a.len() <= 4 && a.iter().all(Value::is_string)) =>
            {
                let mut unique = Vec::new();
                for handle in v.as_array().unwrap() {
                    if !unique.contains(handle) {
                        unique.push(handle.clone());
                    }
                }
                opts[key] = Value::Array(unique);
                continue;
            }
            "ground" if v.is_null() => (),
            "ground" if v.is_object() => {
                let mut ground = if opts[key].is_object() && v != &json!({}) {
                    opts[key].clone()
                } else {
                    standard()
                };
                for (k, x) in v.as_object().unwrap() {
                    let valid = match k.as_str() {
                        "color" | "grid_color" => color(x),
                        "grid" | "fade" | "surface" => x.is_boolean(),
                        "size" | "grid_spacing" => {
                            x.as_f64().is_some_and(|n| (1e-6..=1e6).contains(&n))
                        }
                        "z" => x.as_f64().is_some_and(|n| n.abs() <= 1e7),
                        _ => false,
                    };
                    if !valid {
                        return Err(invalid(k));
                    }
                    ground[k] = x.clone();
                }
                let ratio =
                    ground["size"].as_f64().unwrap() / ground["grid_spacing"].as_f64().unwrap();
                if !(1e-5..=1e5).contains(&ratio) {
                    return Err(invalid("size/grid_spacing"));
                }
                opts[key] = ground;
                continue;
            }
            _ => return Err(invalid(key)),
        }
        opts[key] = v.clone();
    }
    Ok(resolve(name, opts))
}
pub fn forget_removed(state: &mut Value, removed: &std::collections::HashSet<String>) {
    if let Some(handles) = state["overrides"].get_mut("projections").and_then(Value::as_array_mut) {
        handles.retain(|h| !removed.contains(h.as_str().unwrap()));
        state["projections"] = state["overrides"]["projections"].clone();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn inheritance_and_atomic_validation() {
        let mut state = default_state();
        for patch in [
            json!({"ground":{"z":-0.8}}),
            json!({"ground":{"grid":false}}),
            json!({"preset":"minimal"}),
        ] {
            state = update(&state, &patch).unwrap();
        }
        assert_eq!(state["ground"]["z"], -0.8);
        for v in [
            json!({"ground":{"size":0}}),
            json!({"preset":"x"}),
            json!({"ground":{"color":[1,2,3]}}),
        ] {
            assert!(update(&state, &v).is_err());
        }
        state = update(&state, &json!({"ground":null})).unwrap();
        assert!(update(&state, &json!({"preset":"studio"})).unwrap()["ground"].is_null());
        assert_eq!(
            update(&state, &json!({"preset":"technical","reset":true})).unwrap(),
            default_state()
        );
    }
}
