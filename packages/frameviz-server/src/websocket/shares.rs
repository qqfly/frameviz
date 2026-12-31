//! Per-View, expiring bearer grants. All transitions run under ServerState's lock.
use super::*;
use std::net::{Ipv4Addr, SocketAddr};
use tokio::time::Instant;

struct Grant {
    view: String,
    scene: String,
    token: String,
    deadline: Instant,
    timer: tokio::task::JoinHandle<()>,
}

impl Drop for Grant {
    fn drop(&mut self) {
        self.timer.abort();
    }
}

#[derive(Default)]
pub(super) struct Shares {
    grants: HashMap<String, Grant>,
    retired: std::collections::VecDeque<(String, String)>,
    pub(super) clients: HashMap<usize, String>,
    pub(super) dynamic: HashSet<usize>,
    listener: Option<(SocketAddr, tokio::task::JoinHandle<()>)>,
}

impl Drop for Shares {
    fn drop(&mut self) {
        if let Some((_, task)) = self.listener.take() {
            task.abort()
        }
    }
}

fn invalid(message: &str) -> HostError {
    HostError::new("ERR_INVALID_ARGS", message)
}

impl ServerState {
    pub(super) fn prune(&mut self, remove: impl Fn(&str, &str) -> bool) {
        let now = Instant::now();
        let Shares {
            grants,
            retired,
            clients,
            listener,
            ..
        } = &mut self.shares;
        grants.retain(|id, g| {
            if g.deadline > now && !remove(id, &g.view) {
                return true;
            }
            if retired.len() >= 512 {
                retired.pop_front();
            }
            retired.push_back((id.clone(), g.view.clone()));
            false
        });
        for (client, id) in clients.iter() {
            if !grants.contains_key(id) {
                if let Some(peer) = self.clients.get(client) {
                    peer.ended.store(true, std::sync::atomic::Ordering::Release);
                    peer.sender.cancel.send_replace(true);
                }
            }
        }
        if grants.is_empty() {
            if let Some((_, task)) = listener.take() {
                task.abort();
            }
        }
    }

    pub(super) fn guest_allowed(&self, id: usize, view: &str, scene: &str) -> bool {
        if self.shares.dynamic.contains(&id) {
            self.shares
                .clients
                .get(&id)
                .and_then(|key| self.shares.grants.get(key))
                .is_some_and(|g| g.view == view && g.scene == scene && g.deadline > Instant::now())
        } else {
            self.lan_grants.get(view).is_some_and(|g| g.scene == scene)
        }
    }

    pub(super) fn authorize_guest(&mut self, id: usize, token: &str) -> bool {
        let Some(view) = self
            .clients
            .get(&id)
            .filter(|c| c.client_type == ClientType::Viewer)
            .and_then(|c| c.view_id.as_ref())
        else {
            return false;
        };
        let Some(scene) = self.view_to_scene.get(view) else {
            return false;
        };
        if !self.shares.dynamic.contains(&id) {
            return self
                .lan_grants
                .get(view)
                .is_some_and(|g| g.scene == *scene && same_token(token, &g.token));
        }
        let Some((key, _)) = self.shares.grants.iter().find(|(_, g)| {
            g.view == *view
                && g.scene == *scene
                && g.deadline > Instant::now()
                && same_token(token, &g.token)
        }) else {
            return false;
        };
        self.shares.clients.insert(id, key.clone());
        true
    }

    pub(super) fn manage(
        &mut self,
        shared: &SharedState,
        cmd: &CommandEnvelope,
    ) -> Result<Value, HostError> {
        let args = &cmd.args;
        let allowed = match self.policy.as_str() {
            "development" => args["manager_key"].as_str().unwrap_or_default().is_empty(),
            "application" => self.manager.as_ref().is_some_and(|key| {
                key.len() >= 32
                    && args["manager_key"]
                        .as_str()
                        .is_some_and(|s| same_token(s, key))
            }),
            _ => false,
        };
        if !allowed {
            return Err(HostError::new(
                "ERR_FORBIDDEN",
                "Sharing restricted by Host policy",
            ));
        }
        let view = args["view_id"]
            .as_str()
            .ok_or_else(|| invalid("Expected View"))?;
        let scene = self
            .view_to_scene
            .get(view)
            .filter(|_| !self.captures.contains_key(view))
            .ok_or_else(|| invalid("Expected attached View"))?
            .clone();
        self.prune(|_, _| false);
        let scope =
            "Includes geometry, hidden hierarchy and subsequent changes until revoked or expired";
        if cmd.name == "list_shares" {
            let rows: Vec<_> = self.shares.grants.iter().filter(|(_,g)|g.view==view).map(|(id,g)| {
                let count = self.shares.clients.iter().filter(|(c,k)| *k == id &&
                    self.clients.get(c).is_some_and(|p| self.viewer_has_snapshot(p))).count();
                json!({"id":id,"connections":count,"remaining_ms":g.deadline.saturating_duration_since(Instant::now()).as_millis(),"scope":scope})
            }).collect();
            return Ok(json!({"shares":rows}));
        }
        if cmd.name == "revoke_share" {
            let id = args["id"]
                .as_str()
                .filter(|s| !s.is_empty())
                .ok_or_else(|| invalid("Expected invitation id"))?;
            if !self.shares.grants.get(id).is_some_and(|g| g.view == view)
                && !self
                    .shares
                    .retired
                    .iter()
                    .any(|(k, v)| k == id && v == view)
            {
                return Err(invalid(
                    "Unknown invitation. Check list_shares before continuing",
                ));
            }
            self.prune(|key, v| v == view && key == id);
            return Ok(json!({"inactive":true,"view_id":view,"id":id}));
        }
        let ip = args["address"]
            .as_str()
            .and_then(|s| s.parse::<Ipv4Addr>().ok())
            .filter(|ip| !ip.is_unspecified() && !ip.is_multicast() && !ip.is_broadcast())
            .ok_or_else(|| invalid("Choose a specific local IPv4 address"))?;
        let port = args
            .get("port")
            .map_or(Some(0), Value::as_u64)
            .and_then(|n| u16::try_from(n).ok())
            .ok_or_else(|| invalid("Invalid port"))?;
        let ttl = args["ttl_seconds"]
            .as_u64()
            .filter(|n| (1..=86400).contains(n))
            .ok_or_else(|| invalid("Expected lifetime of 1 to 86400 seconds"))?;
        if self.shares.grants.len() >= 128 {
            return Err(invalid("Too many active invitations"));
        }
        let addr = if let Some((addr, _)) = self.shares.listener.as_ref() {
            if addr.ip() != ip || (port != 0 && port != addr.port()) {
                return Err(invalid(
                    "An active invitation already uses another address or port",
                ));
            }
            *addr
        } else {
            let assets = crate::http_server::GUEST_ASSETS
                .get()
                .ok_or_else(|| invalid("No embedded guest Viewer"))?;
            let socket = StdTcpListener::bind((ip, port))
                .and_then(|s| {
                    s.set_nonblocking(true)?;
                    TcpListener::from_std(s)
                })
                .map_err(|_| invalid("Cannot bind this local address or port"))?;
            let addr = socket
                .local_addr()
                .map_err(|_| invalid("No local address"))?;
            let weak = Arc::downgrade(shared);
            let task = tokio::spawn(async move {
                let slots = Arc::new(Semaphore::new(48));
                loop {
                    let Ok((stream, _)) = socket.accept().await else {
                        time::sleep(Duration::from_millis(100)).await;
                        continue;
                    };
                    let Ok(slot) = slots.clone().try_acquire_owned() else {
                        continue;
                    };
                    let Some(shared) = weak.upgrade() else { break };
                    tokio::spawn(async move {
                        let _slot = slot;
                        if let Ok(Ok(true)) =
                            time::timeout(Duration::from_secs(4), is_socket(&stream)).await
                        {
                            let _ = handle_connection(
                                stream,
                                shared,
                                Some(format!("http://{addr}")),
                                true,
                            )
                            .await;
                        } else {
                            let _ = time::timeout(
                                Duration::from_secs(10),
                                crate::http_server::guest(stream, assets),
                            )
                            .await;
                        }
                    });
                }
            });
            self.shares.listener = Some((addr, task));
            addr
        };
        let id = generate_auth_token();
        let token = generate_auth_token();
        let deadline = Instant::now() + Duration::from_secs(ttl);
        let mut url = url::Url::parse(&format!("http://{addr}")).unwrap();
        url.query_pairs_mut()
            .append_pair("remote", "1")
            .append_pair("view_id", view)
            .append_pair("ws_port", &addr.port().to_string());
        url.set_fragment(Some(&format!("token={token}")));
        let weak = Arc::downgrade(shared);
        let timer = tokio::spawn(async move {
            time::sleep_until(deadline).await;
            if let Some(state) = weak.upgrade() {
                state.lock().await.prune(|_, _| false);
            }
        });
        self.shares.grants.insert(
            id.clone(),
            Grant {
                view: view.into(),
                scene,
                token,
                deadline,
                timer,
            },
        );
        Ok(json!({"id":id,"url":url.as_str(),"scope":scope}))
    }
}

// Only classify here. Tungstenite still checks the handshake and exact Origin.
async fn is_socket(stream: &TcpStream) -> std::io::Result<bool> {
    let mut bytes = [0u8; 8192];
    loop {
        let n = stream.peek(&mut bytes).await?;
        if n == 0 {
            return Ok(false);
        }
        let headers = String::from_utf8_lossy(&bytes[..n]);
        if headers.contains("\r\n\r\n") || n == bytes.len() {
            return Ok(headers
                .lines()
                .take_while(|line| !line.is_empty())
                .any(|line| {
                    line.split_once(':').is_some_and(|(key, value)| {
                        key.eq_ignore_ascii_case("upgrade")
                            && value.trim().eq_ignore_ascii_case("websocket")
                    })
                }));
        }
        time::sleep(Duration::from_millis(5)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redact_private_fields_without_losing_names() {
        let mut row = json!({"name":"part","tags":{"batch":"private"},"_target":"private",
            "data":{"url":"/model.dae?token=private"}});
        redact_guest(&mut row);
        assert_eq!(row["name"], "part");
        assert!(!row.to_string().contains("token="));
        assert!(row.get("tags").is_none() && row.get("_target").is_none());
    }

    #[test]
    fn reject_incomplete_bundle_before_registration() {
        let mut host = Host::new(None);
        let mut args = json!({"scene_id":"s","url":"model.stl","managed":{"model.stl":"AA==","../x.png":"aQ=="}});
        assert!(host.handle_command("load_mesh", &mut args).is_err());
        assert!(host.build_scene_snapshot("s").unwrap().objects.is_empty());
        args["managed"] = json!({"model.stl":"AA=="});
        host.handle_command("load_mesh", &mut args).unwrap();
        assert_eq!(host.build_scene_snapshot("s").unwrap().objects.len(), 1);
        host.handle_command("clear_scene", &mut json!({"scene_id":"s"}))
            .unwrap();
        assert!(host.build_scene_snapshot("s").unwrap().objects.is_empty());
    }

    #[tokio::test]
    async fn independent_grants_clear_and_rebind() {
        let diag = ServerDiagnostics {
            log_writer: None,
            log_path: None,
            discovery_path: None,
            http_port: None,
            control_port: None,
            owner_release: None,
            sharing: ("development".into(), None),
        };
        let mut state = ServerState::new(Host::new(None), diag, 0);
        state.view_to_scene.insert("v".into(), "s".into());
        for id in ["a", "b"] {
            state.shares.grants.insert(
                id.into(),
                Grant {
                    view: "v".into(),
                    scene: "s".into(),
                    token: generate_auth_token(),
                    deadline: Instant::now() + Duration::from_secs(30),
                    timer: tokio::spawn(std::future::pending()),
                },
            );
        }
        state
            .host
            .handle_command("add_node", &mut json!({"scene_id":"s"}))
            .unwrap();
        state
            .host
            .handle_command("clear_scene", &mut json!({"scene_id":"s"}))
            .unwrap();
        assert_eq!(state.shares.grants.len(), 2);
        state.prune(|id, _| id == "a");
        assert_eq!(state.shares.grants.len(), 1);
        assert!(state.shares.grants.contains_key("b"));
        revoke_lan_view(&mut state, "v");
        assert!(state.shares.grants.is_empty());
    }
}
