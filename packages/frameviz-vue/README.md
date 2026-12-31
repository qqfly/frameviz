# FrameViz Vue

Build `@frameviz/protocol`, `@frameviz/core`, and `@frameviz/vue` from the same 0.6.0 source. Use locally packed SDK tarballs until public package publication is approved.

```vue
<FrameVizViewer name="main" :auth-token="sessionToken" />
```

Provide a Host session credential from your application's trusted local bootstrap. Each component owns a scoped connection and core; unmount clears timers, pending requests, listeners, renderer resources, and the socket. Reconnection restores process-local Host state. This is not remote multi-user authorization or persistence across Host restart.


## Scene controls

`FrameVizViewer` keeps the Host's scene controls hidden by default so an
application can use its own UI. Pass `:show-widget-panel="true"` to render the
shared controls. Scene control reads, writes and events work with either setting.
The Host can hide the panel for a specific View through its view configuration.

## Remote development

[Personal access and application-owned invitations](../../docs/REMOTE.md) · [个人取址与应用独占分享](../../docs/REMOTE.zh-CN.md)

Keep the management key on the backend. A guest link grants geometry, hidden nodes and subsequent updates. The generic viewer has no sharing controls.

管理密钥仅留在后端。访客获得几何、隐藏节点和后续更新，通用 Viewer 不提供分享管理入口。
