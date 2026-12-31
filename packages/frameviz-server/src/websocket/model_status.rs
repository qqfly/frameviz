//! Query a particular presentation without broadcasting the result or advancing the scene.
use super::*;

pub(super) struct Query {
    pub(super) requester: usize,
    command: String,
    viewer: usize,
    view: String,
    target: Value,
    presentation: String,
    handles: Vec<String>,
    timer: tokio::task::JoinHandle<()>,
}

impl Drop for Query {
    fn drop(&mut self) {
        self.timer.abort();
    }
}

fn unavailable() -> HostError {
    HostError::new(
        "ERR_VIEWER_UNAVAILABLE",
        "No initialized interactive Viewer for this View",
    )
}

fn invalid_response() -> HostError {
    HostError::new("ERR_INVALID_RESPONSE", "Invalid model status from Viewer")
}

impl ServerState {
    fn model_viewer(&self, view: &str) -> Result<usize, HostError> {
        if self.captures.contains_key(view) {
            return Err(unavailable());
        }
        let mut candidates = self.clients.iter().filter(|(_, c)| {
            !c.read_only && c.view_id.as_deref() == Some(view) && self.viewer_has_snapshot(c)
        });
        let (&id, client) = candidates.next().ok_or_else(unavailable)?;
        if candidates.next().is_some() {
            return Err(HostError::new(
                "ERR_VIEWER_AMBIGUOUS",
                "Several pages show this View. Keep only the page to inspect open.",
            ));
        }
        if !client.model_status {
            return Err(HostError::new(
                "ERR_UNSUPPORTED",
                "Viewer lacks model status support",
            ));
        }
        Ok(id)
    }

    pub(super) fn request_model_status(
        &mut self,
        state: &SharedState,
        requester: usize,
        command: &CommandEnvelope,
    ) -> Result<(), HostError> {
        let args = &command.args;
        let view = args["view_id"]
            .as_str()
            .ok_or_else(|| HostError::new("ERR_INVALID_ARGS", "Missing view_id"))?;
        let target = self
            .target(view)
            .ok_or_else(|| HostError::new("ERR_NOT_FOUND", "Unknown View"))?;
        let scene = target["scene_id"].as_str().ok_or_else(unavailable)?;
        if args.get("scene_id").is_some_and(|s| s != scene) {
            return Err(HostError::new(
                "ERR_INVALID_SCOPE",
                "Scene does not match View",
            ));
        }
        let invalid = || {
            HostError::new(
                "ERR_INVALID_ARGS",
                "Expected 1 to 128 distinct model handles",
            )
        };
        let values = args["handles"]
            .as_array()
            .filter(|a| (1..=128).contains(&a.len()))
            .ok_or_else(invalid)?;
        let mut seen = HashSet::new();
        let mut handles = Vec::with_capacity(values.len());
        for value in values {
            let h = value
                .as_str()
                .filter(|s| !s.is_empty() && seen.insert(*s))
                .ok_or_else(invalid)?;
            self.host.check_loaded_mesh(scene, h)?;
            handles.push(h.to_owned());
        }
        let viewer = self.model_viewer(view)?;
        let presentation = self
            .bindings
            .presentations
            .get(&viewer)
            .cloned()
            .ok_or_else(unavailable)?;
        if self.model_queries.len() >= 256
            || self
                .model_queries
                .values()
                .filter(|q| q.requester == requester)
                .count()
                >= 16
        {
            return Err(HostError::new(
                "ERR_RESOURCE_LIMIT",
                "Too many outstanding model status requests",
            ));
        }
        let key = bindings::identity();
        let msg = json!({"type":"sync","command":"get_model_status","revision":self.revision,
                         "args":{"view_id":view,"handles":handles,"request_id":key}});
        self.enqueue_to_client(
            viewer,
            Outbound::new(vec![Message::Text(msg.to_string())], Vec::new(), None),
        )
        .map_err(|_| unavailable())?;

        #[cfg(target_os = "macos")]
        self.bindings.notify_native(view, viewer);

        // The dispatcher must be free to deliver the response, including on the
        // same socket as the next scene update. Only the deadline task waits.
        let weak = Arc::downgrade(state);
        let timeout_id = key.clone();
        let timer = tokio::spawn(async move {
            time::sleep(Duration::from_secs(3)).await;
            if let Some(state) = weak.upgrade() {
                state.lock().await.finish_model_query(
                    &timeout_id,
                    Err(HostError::new(
                        "ERR_VIEWER_TIMEOUT",
                        "Viewer did not answer model status in time. Show the window and request a fresh reading.",
                    )),
                );
            }
        });
        self.model_queries.insert(
            key,
            Query {
                requester,
                command: command.id.clone(),
                viewer,
                view: view.into(),
                target,
                presentation,
                handles,
                timer,
            },
        );
        Ok(())
    }

    fn check_model_source(&self, q: &Query) -> Result<(), HostError> {
        if self.target(&q.view).as_ref() != Some(&q.target) {
            return Err(HostError::new(
                "ERR_VIEW_REBOUND",
                "The View binding changed",
            ));
        }
        if self.model_viewer(&q.view)? != q.viewer
            || self.bindings.presentations.get(&q.viewer) != Some(&q.presentation)
        {
            return Err(unavailable());
        }
        Ok(())
    }

    pub(super) fn invalidate_model_queries(&mut self, view: &str) {
        let expired: Vec<_> = self
            .model_queries
            .iter()
            .filter(|(_, q)| q.view == view)
            .filter_map(|(id, q)| self.check_model_source(q).err().map(|e| (id.clone(), e)))
            .collect();
        for (id, error) in expired {
            self.finish_model_query(&id, Err(error));
        }
    }

    pub(super) fn answer_model_query(&mut self, viewer: usize, data: &Value) {
        let Some(key) = data["request_id"].as_str() else {
            return;
        };
        let Some(q) = self.model_queries.get(key) else {
            return;
        };
        if viewer != q.viewer || data["view_id"] != q.view {
            return;
        }
        let result = self.check_model_source(q).and_then(|_| {
            let mut result = serde_json::Map::new();
            for handle in &q.handles {
                self.host.check_loaded_mesh(
                    q.target["scene_id"].as_str().ok_or_else(unavailable)?,
                    handle,
                )?;
                result.insert(handle.clone(), model_row(&data["models"][handle])?);
            }
            Ok(Value::Object(result))
        });
        self.finish_model_query(key, result);
    }

    fn finish_model_query(&mut self, key: &str, result: Result<Value, HostError>) {
        let Some(q) = self.model_queries.remove(key) else {
            return;
        };
        let reply = match result {
            Ok(value) => ok_response(&q.command, value),
            Err(e) => error_response(&q.command, &e.code, &e.message),
        };
        let _ = self.enqueue_to_client(q.requester, Outbound::new(vec![reply], Vec::new(), None));
    }
}

// Only these fields may leave the Viewer. Never forward arbitrary error text or URLs.
fn model_row(row: &Value) -> Result<Value, HostError> {
    let mut bounds = Value::Null;
    let mut error = Value::Null;
    match row["load_status"].as_str() {
        Some("ready") if !row["world_bounds"].is_null() => {
            let b = &row["world_bounds"];
            let vector = |v: &Value| {
                serde_json::from_value::<[f64; 3]>(v.clone()).map_err(|_| invalid_response())
            };
            let min = vector(&b["min"])?;
            let max = vector(&b["max"])?;
            if (0..3).any(|i| min[i] > max[i]) {
                return Err(invalid_response());
            }
            bounds = json!({"min":min, "max":max});
        }
        Some("ready" | "loading" | "unknown") => {}
        Some("failed") => {
            error = json!(match row["error"].as_str() {
                Some("Unsupported mesh format") => "Unsupported mesh format",
                Some("Model resource unavailable") => "Model resource unavailable",
                _ => "Model loading failed",
            });
        }
        _ => return Err(invalid_response()),
    }
    Ok(json!({"load_status":row["load_status"],"error":error,"world_bounds":bounds}))
}
