#include <regex>
#include <unordered_set>
#include <mutex>
#if defined(_WIN32) || defined(_WIN64)
#include <windows.h>
#include <shellapi.h>
#else
#include <cerrno>
#include <spawn.h>
#include <sys/wait.h>
extern char **environ;
#endif
/**
 * @file viz.cpp
 * @brief High-level FrameViz visualization API implementation
 *
 * Maintainer: qqfly
 * @date 2026-01-25
 * @bug No known bugs
 *
 * @copyright Copyright © 2026 qqfly. SPDX-License-Identifier: MIT
 */

#include "frameviz/viz.hpp"
#include "managed.hpp"
#include "frameviz/host.hpp"
#include "frameviz/protocol_version.hpp"
#include "frameviz/internal/color_utils.hpp"
#include "frameviz/internal/ws_url.hpp"
#include "frameviz/tauri.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <thread>

namespace frameviz {
namespace detail {
bool requestNativeWindow(int port, const std::string &token, json payload);
}
using detail::packColorsToU8;
using detail::validateColorComponents;

// ─────────────────────────────────────────────────────────────────────────────
// Helper functions
// ─────────────────────────────────────────────────────────────────────────────

namespace {

constexpr size_t kPointsChunkSize = 500000;

int getWsPortFromUrl(const std::string &url) {
  // Basic parsing for ws://host:port or wss://host:port forms.
  constexpr int kDefaultWsPort = 9527;
  const std::string scheme_sep = "://";
  size_t start = 0;
  size_t scheme_pos = url.find(scheme_sep);
  if (scheme_pos != std::string::npos) {
    start = scheme_pos + scheme_sep.size();
  }

  size_t path_pos = url.find('/', start);
  std::string hostport =
      (path_pos == std::string::npos) ? url.substr(start)
                                      : url.substr(start, path_pos - start);
  if (hostport.empty()) {
    return kDefaultWsPort;
  }

  // Handle IPv6 like [::1]:9527
  if (!hostport.empty() && hostport.front() == '[') {
    size_t end = hostport.find(']');
    if (end != std::string::npos && end + 1 < hostport.size() &&
        hostport[end + 1] == ':') {
      try {
        return std::stoi(hostport.substr(end + 2));
      } catch (...) {
        return kDefaultWsPort;
      }
    }
    return kDefaultWsPort;
  }

  size_t colon_pos = hostport.rfind(':');
  if (colon_pos == std::string::npos || colon_pos + 1 >= hostport.size()) {
    return kDefaultWsPort;
  }
  try {
    return std::stoi(hostport.substr(colon_pos + 1));
  } catch (...) {
    return kDefaultWsPort;
  }
}

void appendQueryParam(std::string &url, const std::string &key,
                      const std::string &value) {
  if (url.find('?') == std::string::npos) {
    url.push_back('?');
  } else if (!url.empty() && url.back() != '?' && url.back() != '&') {
    url.push_back('&');
  }
  url += key;
  url.push_back('=');
  url += value;
}

std::string buildViewerUrl(const std::string &viewer_url,
                           const std::string &view_id, int ws_port,
                           const std::string &performance_mode) {
  std::string full_url = viewer_url;
  appendQueryParam(full_url, "view_id", view_id);
  appendQueryParam(full_url, "ws_port", std::to_string(ws_port));
  appendQueryParam(full_url, "performance_mode", performance_mode);
  return full_url;
}

} // namespace

namespace {

// The legacy default URL is also used by callers to request local discovery.
constexpr const char *defaultWsUrl = "ws://127.0.0.1:9527";

std::unique_ptr<FrameVizClient> connectRuntime(std::string &url, bool autoEvents,
                                               std::chrono::seconds timeout) {
  const char *configured = std::getenv("FRAMEVIZ_HOST");
  const bool automatic = (url.empty() || url == defaultWsUrl) && (!configured || !*configured);
  const auto live = automatic ? detail::runningLocalHost() : std::nullopt;
  if (live) {
    if (auto error = hostVersionError(live->version); !error.empty()) throw std::runtime_error(error);
    url = live->ws_url;
  }
  else if (automatic) url = defaultWsUrl;
  else if ((url.empty() || url == defaultWsUrl) && configured && *configured) url = configured;

  auto connect = [&]() {
    auto client = std::make_unique<FrameVizClient>(url, autoEvents);
    client->connect(timeout);
    return client;
  };
  // Reuse a live peer and surface authentication/version failures to the caller.
  // An unclaimed default port can be occupied by an unrelated local process.
  if (live || !detail::isLocalWsUrl(url) ||
      (!automatic && isHostRunning(url)) ||
      (automatic && std::getenv("FRAMEVIZ_AUTH_TOKEN") && isHostRunning(url))) {
    return connect();
  }
  if (const char *value = std::getenv("FRAMEVIZ_AUTO_START_WS"); value &&
      std::regex_match(value, std::regex(R"(\s*(0|false|no|off)\s*)", std::regex::icase))) {
    return connect();
  }
  url = detail::startLocalHost(url, timeout.count(), true, automatic);
  return connect();
}

json toList(const Vec3 &v) { return json::array({v[0], v[1], v[2]}); }

json normalizeQuat(const Quat &q) {
  float norm =
      std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
  if (norm < 1e-7f) {
    return json::array({0.0f, 0.0f, 0.0f, 1.0f});
  }
  return json::array({q[0] / norm, q[1] / norm, q[2] / norm, q[3] / norm});
}

json rigidPoseArgs(const RigidPose &pose) {
  return {{"position", pose.position}, {"quaternion", pose.quaternion}};
}

const char *transformSpace(TransformSpace space) {
  return space == TransformSpace::World ? "world" : "local";
}

void applyNodeOptions(json &args, const SceneNodeOptions &node) {
  if (node.parent) args["parent"] = *node.parent;
  if (node.name) args["name"] = *node.name;
  if (node.tags != json::object()) args["tags"] = node.tags;
  if (node.pose) args["pose"] = rigidPoseArgs(*node.pose);
  if (node.geometryScale) args["geometry_scale"] = *node.geometryScale;
}

// A failed create leaves its uploaded buffers unreferenced on the Host.
struct PendingUploads {
  FrameVizClient &client;
  std::vector<std::string> ids;

  ~PendingUploads() {
    for (const auto &id : ids) {
      try {
        client.sendCommand("free_buffer", {{"buffer_id", id}});
      } catch (const std::exception &) {
      }
    }
  }

  void commit() { ids.clear(); }
};

json bufferArgs(const BufferRef &buffer) {
  return {{"buffer_id", buffer.buffer_id}, {"dtype", buffer.dtype},
          {"shape", buffer.shape}};
}

Vec3 requireVec3(const json &value, const std::string &label) {
  if (!value.is_array() || value.size() != 3) {
    throw std::runtime_error("Invalid " + label + ": expected array of length 3");
  }
  Vec3 out{};
  for (size_t i = 0; i < 3; ++i) {
    if (!value[i].is_number()) {
      throw std::runtime_error("Invalid " + label + ": expected numeric values");
    }
    out[i] = value[i].get<float>();
  }
  return out;
}

Quat requireQuat(const json &value, const std::string &label) {
  if (!value.is_array() || value.size() != 4) {
    throw std::runtime_error("Invalid " + label + ": expected array of length 4");
  }
  Quat out{};
  for (size_t i = 0; i < 4; ++i) {
    if (!value[i].is_number()) {
      throw std::runtime_error("Invalid " + label + ": expected numeric values");
    }
    out[i] = value[i].get<float>();
  }
  return out;
}

std::string instanceTypeToString(InstanceType type) {
  switch (type) {
  case InstanceType::BOX:
    return "box";
  case InstanceType::SPHERE:
    return "sphere";
  case InstanceType::AXES:
    return "axes";
  }
  return "box";
}

std::string facesFormatToString(FacesFormat fmt) {
  switch (fmt) {
  case FacesFormat::TRI:
    return "tri";
  case FacesFormat::POLY:
    return "poly";
  }
  return "tri";
}

json colorToJson(const Color &c) {
  detail::validateColorComponents(c, "color");
  json arr = json::array();
  for (float val : c) {
    arr.push_back(val);
  }
  return arr;
}

} // namespace

// ─────────────────────────────────────────────────────────────────────────────
// Viz: Static factory & lifecycle
// ─────────────────────────────────────────────────────────────────────────────

static json cameraArguments(const CameraViewOptions &options) {
  json value = json::object();
  if (options.look_at) {
    const auto &look = *options.look_at;
    value = {{"eye", look.eye}, {"target", look.target}, {"up", look.up}};
  }
  if (options.pose) {
    if (options.look_at) throw std::invalid_argument("Specify one camera pose");
    value["position"] = options.pose->position;
    value["quaternion"] = options.pose->quaternion;
  }
  if (const auto *frame = std::get_if<Handle>(&options.reference_frame)) {
    value["reference_frame"] = *frame;
  } else if (std::holds_alternative<WorldCameraFrame>(options.reference_frame)) {
    value["reference_frame"] = nullptr;
  }
  if (options.fov) {
    if (options.projection) throw std::invalid_argument("fov and projection are mutually exclusive");
    value["projection"] = {{"type", "perspective"}, {"fov", *options.fov}};
  }
  if (options.projection) {
    if (const auto *pinhole = std::get_if<Pinhole>(&*options.projection)) {
      value["projection"] = {{"type", "pinhole"}, {"fx", pinhole->fx}, {"fy", pinhole->fy},
          {"cx", pinhole->cx}, {"cy", pinhole->cy}, {"image_size", pinhole->image_size}};
      if (pinhole->distortion) value["projection"]["distortion"] = *pinhole->distortion;
    } else {
      value["projection"] = {{"type", "orthographic"},
          {"ortho_height", std::get<Orthographic>(*options.projection).ortho_height}};
    }
  }
  if (options.clipping) {
    if (const auto *planes = std::get_if<ClipPlanes>(&*options.clipping)) {
      value["clipping"] = json::array({planes->near_distance, planes->far_distance});
    } else {
      value["clipping"] = "auto";
    }
  }
  if (value.empty()) throw std::invalid_argument("Specify a camera pose, projection or clipping");
  return value;
}

static void requireCameraV2(FrameVizClient &client) {
  try {
    if (client.sendCommand("get_capabilities", json::object()).value("camera_view_v2", false)) return;
  } catch (const std::runtime_error &error) {
    const std::string message(error.what());
    if (message.find("ERR_INVALID_ARGS") == std::string::npos &&
        message.find("ERR_UNKNOWN_COMMAND") == std::string::npos) throw;
  }
  throw std::runtime_error("Update the FrameViz Host to use these Camera View settings");
}

CameraViewOptions CameraViewOptions::fromSnapshot(const json &snapshot) {
  CameraViewOptions options;
  if (snapshot.contains("eye")) {
    options.look_at = CameraPose{snapshot.at("eye").get<Vec3>(), snapshot.at("target").get<Vec3>(),
                                 snapshot.at("up").get<Vec3>()};
    options.reference_frame = WorldCameraFrame{};
  } else {
    options.pose = RigidPose{snapshot.at("position").get<Vec3>(), snapshot.at("quaternion").get<Quat>()};
    if (snapshot.at("reference_frame").is_null()) options.reference_frame = WorldCameraFrame{};
    else options.reference_frame = snapshot.at("reference_frame").get<Handle>();
  }
  const auto &projection = snapshot.at("projection");
  const auto type = projection.at("type").get<std::string>();
  if (type == "perspective") options.fov = projection.at("fov").get<float>();
  else if (type == "orthographic") options.projection = Orthographic{projection.at("ortho_height").get<double>()};
  else if (type == "pinhole") {
    Pinhole value{projection.at("fx").get<double>(), projection.at("fy").get<double>(),
                  projection.at("cx").get<double>(), projection.at("cy").get<double>(),
                  projection.at("image_size").get<std::array<int, 2>>()};
    if (projection.contains("distortion") && !projection.at("distortion").is_null()) {
      value.distortion = projection.at("distortion").get<std::array<double, 5>>();
    }
    options.projection = value;
  } else throw std::invalid_argument("Unknown camera projection in snapshot");

  if (snapshot.contains("clipping")) {
    const auto &clipping = snapshot.at("clipping");
    if (clipping == "auto") options.clipping = AutomaticClipping{};
    else options.clipping = ClipPlanes{clipping.at(0).get<double>(), clipping.at(1).get<double>()};
  }
  return options;
}

std::unique_ptr<Viz> Viz::open(const std::string &url, const std::string &title,
                               int width, int height, bool windowDecorations,
                               const std::optional<std::string>& shareScene,
                               int windowMode, bool autoEvents, const InitialViewOptions &initial) {
  return openImpl(nullptr, url, title, width, height, windowDecorations, shareScene,
                  windowMode, autoEvents, initial);
}

std::unique_ptr<Viz> Viz::open(const Viz &source, const std::string &title, int width, int height,
                               bool windowDecorations, int windowMode, bool autoEvents,
                               const InitialViewOptions &initial) {
  return openImpl(&source, "", title, width, height, windowDecorations, std::nullopt,
                  windowMode, autoEvents, initial);
}

std::unique_ptr<Viz> Viz::openImpl(const Viz *source, const std::string &url, const std::string &title,
                                   int width, int height, bool windowDecorations,
                                   std::optional<std::string> shareScene, int windowMode, bool autoEvents,
                                   const InitialViewOptions &initial) {
  const auto camera = initial.camera_view ? std::optional<json>(cameraArguments(*initial.camera_view)) : std::nullopt;
  std::string resolved_url = url;
  std::unique_ptr<FrameVizClient> client;
  json binding;
  if (source) {
    if (!source->m_client) throw std::runtime_error("Source Viz is closed");
    binding = source->target();
    shareScene = binding.at("scene_id").get<std::string>();
    const auto session = source->m_client->captureSession();
    resolved_url = session.first;
    client.reset(new FrameVizClient(resolved_url, autoEvents, session.second));
    client->connect(std::chrono::seconds(10));
  } else {
    client = connectRuntime(resolved_url, autoEvents, std::chrono::seconds(10));
  }

  if (initial.camera_view || initial.camera_controls || initial.view_config) requireCameraV2(*client);

  // Use existing scene or create new one
  std::string scene_id;
  bool owns_scene;

  if (shareScene.has_value()) {
    // Use existing scene
    scene_id = *shareScene;
    owns_scene = false;
  } else {
    // Create new scene
    json scene_result = client->sendCommand("create_scene", json::object());
    scene_id = scene_result.value("scene_id", "");
    if (scene_id.empty()) {
      throw std::runtime_error("Failed to create scene");
    }
    owns_scene = true;
  }

  // Create view
  json view_args = {{"scene_id", scene_id},
                    {"title", title},
                    {"width", width},
                    {"height", height},
                    {"window_decorations", windowDecorations}};
  if (camera) view_args["camera_view"] = *camera;
  if (initial.camera_controls) view_args["camera_controls"] = *initial.camera_controls;
  if (initial.view_config) view_args["view_config"] = *initial.view_config;
  view_args["sdk"] = true;
  if (source) view_args["_target"] = binding;
  json view_result = client->sendCommand("create_view", view_args);
  std::string view_id = view_result.value("view_id", "");
  if (view_id.empty()) {
    throw std::runtime_error("Failed to create view");
  }

  auto viz = std::unique_ptr<Viz>(new Viz(std::move(client), scene_id, view_id, false, true,
                                          owns_scene, view_result.at("binding")));
  auto open_browser = [&]() {
    std::string viewer_url = viz->getViewerUrl();
    if (!detail::hasDesktop()) {
      std::cout << "[FrameViz] Headless. Use getViewerUrl() in a private UI." << std::endl;
      return false;
    }
#if defined(_WIN32) || defined(_WIN64)
    const auto result = ShellExecuteA(nullptr, "open", viewer_url.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    if (reinterpret_cast<INT_PTR>(result) <= 32) throw std::runtime_error("Unable to open Viewer");
#else
#if defined(__APPLE__)
    const char* program = "open";
#else
    const char* program = "xdg-open";
#endif
    char* argv[] = {const_cast<char*>(program), const_cast<char*>(viewer_url.c_str()), nullptr};
    pid_t pid;
    if (posix_spawnp(&pid, program, nullptr, nullptr, argv, environ) != 0) throw std::runtime_error("Unable to open Viewer");
    int status = 0;
    pid_t waited;
    do {
      waited = waitpid(pid, &status, 0);
    } while (waited == -1 && errno == EINTR);
    if (waited != pid || !WIFEXITED(status) || WEXITSTATUS(status) != 0) {
      throw std::runtime_error("Unable to open Viewer");
    }
#endif
    return true;
  };

  // Match Python SDK behavior:
  //   0: no auto-open
  //   1: browser only
  //   2: try tauri then browser
  bool opened_viewer = false;
  int normalized_window_mode = windowMode;
  if (normalized_window_mode < 0 || normalized_window_mode > 2) {
    normalized_window_mode = 2;
  }

  try {
    if (normalized_window_mode == 1) {
      opened_viewer = open_browser();
    } else if (normalized_window_mode == 2) {
      int port = 0;
      if (detail::hasDesktop() && detail::isLocalWsUrl(resolved_url)) {
        port = viz->send("get_viewer_status", {{"view_id", view_id}}).value("control_port", 0);
      }
      json request = {{"action","open_view"}, {"view_id",view_id}, {"view_key",viz->target().at("view_key")},
           {"scene_id",scene_id}, {"title",title}, {"width",width}, {"height",height},
           {"decorations",windowDecorations}, {"performance_mode","balanced"}};
      if (initial.x) request["x"] = *initial.x;
      if (initial.y) request["y"] = *initial.y;
      if (port && detail::requestNativeWindow(port, viz->m_client->captureSession().second,
                                                std::move(request))) {
        viz->m_openedViaTauri = true;
        opened_viewer = true;
      } else {
        opened_viewer = open_browser();
      }
    }

    if (opened_viewer && !viz->waitForViewer(std::chrono::seconds(10))) {
      std::cerr << "[FrameViz] Viewer not ready within timeout. "
                << "Continuing without viewer readiness." << std::endl;
    }
    return viz;
  } catch (...) {
    // A disconnected SDK may intentionally leave its View open. A failed
    // open has no owner to close it later, so release this exact binding now.
    try {
      viz->close();
    } catch (...) {
      // Preserve the original launch error if the Host also went away.
    }
    throw;
  }
}

std::unique_ptr<Viz> Viz::connect(const std::string &url,
                                  const std::string &view_id,
                                  std::chrono::seconds timeout, bool autoEvents) {
  std::string resolved_url = url;
  auto client = connectRuntime(resolved_url, autoEvents, timeout);

  auto start = std::chrono::steady_clock::now();
  constexpr auto poll_interval = std::chrono::milliseconds(500);
  std::vector<std::string> last_view_ids;

  while (std::chrono::steady_clock::now() - start < timeout) {
    json result = client->sendCommand("list_views", json::object());
    std::vector<std::pair<std::string, std::string>> views;
    last_view_ids.clear();
    if (result.contains("views") && result["views"].is_array()) {
      for (const auto &item : result["views"]) {
        if (!item.is_object()) {
          continue;
        }
        std::string view_id = item.value("view_id", "");
        std::string scene_id = item.value("scene_id", "");
        if (!view_id.empty() && !scene_id.empty()) {
          views.emplace_back(view_id, scene_id);
          last_view_ids.push_back(view_id);
        }
      }
    }

    std::string selected_view_id;
    std::string selected_scene_id;

    if (!view_id.empty()) {
      for (const auto &entry : views) {
        if (entry.first == view_id) {
          selected_view_id = entry.first;
          selected_scene_id = entry.second;
          break;
        }
      }
    } else {
      if (views.size() == 1) {
        selected_view_id = views[0].first;
        selected_scene_id = views[0].second;
      } else if (views.size() > 1) {
        std::ostringstream oss;
        for (size_t i = 0; i < last_view_ids.size(); ++i) {
          if (i > 0) {
            oss << ", ";
          }
          oss << last_view_ids[i];
        }
        throw std::runtime_error(
            "Multiple views are available: " + oss.str() +
            ". Specify Viz::connect(url, view_id, timeout) explicitly.");
      }
    }

    if (!selected_view_id.empty() && !selected_scene_id.empty()) {
      auto viz = std::unique_ptr<Viz>(
          new Viz(std::move(client), selected_scene_id, selected_view_id, false,
                  false, false));
      return viz;
    }
    std::this_thread::sleep_for(poll_interval);
  }

  if (!view_id.empty()) {
    std::ostringstream oss;
    if (!last_view_ids.empty()) {
      oss << " Available view_ids: ";
      for (size_t i = 0; i < last_view_ids.size(); ++i) {
        if (i > 0) {
          oss << ", ";
        }
        oss << last_view_ids[i];
      }
      oss << ".";
    }
    throw std::runtime_error("View '" + view_id + "' not found within " +
                             std::to_string(timeout.count()) + "s." +
                             oss.str());
  }

  throw std::runtime_error(
      "No available view found within " + std::to_string(timeout.count()) +
      "s. Open a view first or specify Viz::connect(url, view_id, timeout).");
}

// The shared identity survives a move. No network call or user code runs
// with the binding mutex held. Nested handlers restore the outer target.
struct Viz::Binding {
  std::mutex mutex;
  json current;
  struct Frame {
    Binding &owner;
    json value;
    Frame *outer;
    inline static thread_local Frame *top = nullptr;
    Frame(Binding &owner, json value) : owner(owner), value(std::move(value)), outer(top) { top = this; }
    ~Frame() { top = outer; }
  };
  Frame *active() {
    for (auto *frame = Frame::top; frame; frame = frame->outer)
      if (&frame->owner == this) return frame;
    return nullptr;
  }
};

Viz::Viz(std::unique_ptr<FrameVizClient> client, const std::string &scene_id,
         const std::string &view_id, bool opened_via_tauri, bool owns_view,
         bool owns_scene, json initial)
    : m_client(std::move(client)), m_binding(std::make_shared<Binding>()), m_viewId(view_id),
      m_bufferCounter(0), m_openedViaTauri(opened_via_tauri),
      m_ownsView(owns_view), m_ownsScene(owns_scene) {
  m_binding->current = owns_view ? std::move(initial) :
      m_client->sendCommand("observe_view", {{"view_id", view_id}, {"scene_id", scene_id}});
}

Viz::~Viz() = default;
Viz::Viz(Viz &&) noexcept = default;
Viz &Viz::operator=(Viz &&) noexcept = default;

json Viz::target() const {
  if (auto *frame = m_binding->active()) return frame->value;
  std::lock_guard<std::mutex> lock(m_binding->mutex);
  return m_binding->current;
}

static std::string missingHostFeature(const std::string &feature) {
  return "The connected FrameViz Host lacks " + feature +
      ". Save your work, then upgrade the Host or reopen it with a matching version.";
}

json Viz::send(const std::string &name, json args) {
  args["_target"] = target();
  if (m_binding->active()) args["_callback"] = true;
  try {
    return m_client->sendCommand(name, args);
  } catch (const std::runtime_error &error) {
    const std::string message(error.what());
    if ((name == "get_sharing_policy" || name == "share_readonly" ||
         name == "list_shares" || name == "revoke_share") &&
        (message == "[ERR_INVALID_ARGS] Command not implemented: " + name ||
         message.rfind("[ERR_UNKNOWN_COMMAND]", 0) == 0)) {
      throw std::runtime_error(missingHostFeature("read-only sharing") + " " + message);
    }
    throw;
  }
}

std::string Viz::sceneId() const { return target().at("scene_id").get<std::string>(); }

void Viz::attachScene(const std::string &scene) {
  auto previous = target();
  auto current = m_client->sendCommand("attach_scene",
      {{"scene_id", scene}, {"view_id", m_viewId}, {"_target", previous}}).at("binding");
  std::lock_guard<std::mutex> lock(m_binding->mutex);
  if (m_binding->current == previous) m_binding->current = current;
  if (auto *frame = m_binding->active()) frame->value = current;
}

void Viz::allowExternalAttach(bool allow) {
  send("allow_external_attach", {{"view_id", m_viewId}, {"allow", allow}});
}

bool Viz::isViewerReady() {
  return send("get_viewer_status", {{"view_id", m_viewId}}).at("ready").get<bool>();
}

bool Viz::getVisible(Handle handle) {
  return send("get_visible", {{"scene_id", sceneId()}, {"handle", handle}}).at("visible").get<bool>();
}

void Viz::updateText3D(Handle handle, const std::string &text) {
  send("update_text_3d", {{"scene_id", sceneId()}, {"handle", handle}, {"text", text}});
}

std::string Viz::viewId() const { return m_viewId; }
bool Viz::waitForViewer(std::chrono::seconds timeout) {
  const auto deadline = std::chrono::steady_clock::now() + timeout;
  do {
    if (!m_client->isConnected()) return false;
    try {
      if (send("get_viewer_status", {{"view_id", m_viewId}}).value("ready", false)) {
        return true;
      }
    } catch (const std::exception &) {
      if (!m_client->isConnected()) return false;
      throw;
    }
    const auto now = std::chrono::steady_clock::now();
    if (now >= deadline) return false;
    std::this_thread::sleep_until(std::min(deadline, now + std::chrono::milliseconds(50)));
  } while (true);
}
void Viz::close() {
  if (!m_client) {
    return;
  }
  if (m_ownsView) {
    int controlPort = 0;
    bool destroySent = false;
    try {
      auto result = send("destroy_view", {{"view_id", m_viewId}});
      destroySent = result.at("viewer_online").get<bool>();
      controlPort = result.value("control_port", 0);
    } catch (...) {
      // Best-effort teardown; ignore errors.
    }
    // Wait for viewer-side cleanup to complete before proceeding (#44).
    // Only wait if the destroy command was actually sent; otherwise the
    // event will never arrive and we'd stall for the full timeout.
    if (destroySent) {
      try {
        m_client->waitForEvent(
            "view_destroyed",
            [this](const json &data) {
              return data.value("view_id", "") == m_viewId;
            },
            std::chrono::seconds(2));
      } catch (...) {
      }
    }
    if (m_openedViaTauri && controlPort) {
      try {
        detail::requestNativeWindow(controlPort, m_client->captureSession().second,
            {{"action","close_view"}, {"view_id",m_viewId}, {"view_key",target().at("view_key")}});
      } catch (...) {
        // A disconnected client must never retry against a different Host.
      }
    }

  }
  m_client->close();
}

// ─────────────────────────────────────────────────────────────────────────────
// Primitives: Private helper
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addPrimitive(const std::string &ptype, const json &params, Vec3 pos,
                         Quat quat, Color color, const SceneNodeOptions &node) {
  json args = {{"scene_id", sceneId()},
               {"type", ptype},
               {"pose", {{"pos", toList(pos)}, {"quat", normalizeQuat(quat)}}},
               {"color", colorToJson(color)},
               {"params", params}};
  applyNodeOptions(args, node);
  json result = send("add_primitive", args);
  return result.value("handle", "");
}

// ─────────────────────────────────────────────────────────────────────────────
// Primitives: Public API
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addBox(Vec3 size, Vec3 pos, Quat quat, Color color, const SceneNodeOptions &node) {
  json params = {{"size", toList(size)}};
  return addPrimitive("box", params, pos, quat, color, node);
}

Handle Viz::addSphere(float radius, Vec3 pos, Quat quat, Color color, const SceneNodeOptions &node) {
  json params = {{"radius", radius}};
  return addPrimitive("sphere", params, pos, quat, color, node);
}

Handle Viz::addCylinder(float radius, float height, Vec3 pos, Quat quat,
                        Color color, const SceneNodeOptions &node) {
  json params = {{"radius", radius}, {"height", height}};
  return addPrimitive("cylinder", params, pos, quat, color, node);
}

Handle Viz::addCone(float radius, float height, Vec3 pos, Quat quat,
                    Color color, const SceneNodeOptions &node) {
  json params = {{"radius", radius}, {"height", height}};
  return addPrimitive("cone", params, pos, quat, color, node);
}

Handle Viz::addAxes(float length, float radius, Vec3 pos, Quat quat, const SceneNodeOptions &node) {
  json params = {{"length", length}, {"radius", radius}};
  return addPrimitive("axes", params, pos, quat, {1.0f, 1.0f, 1.0f}, node);
}

Handle Viz::addArrow(Vec3 start, Vec3 end, float radius, Color color, const SceneNodeOptions &node) {
  json params = {
      {"radius", radius}, {"start", toList(start)}, {"end", toList(end)}};
  return addPrimitive("arrow", params, {0.0f, 0.0f, 0.0f},
                      {0.0f, 0.0f, 0.0f, 1.0f}, color, node);
}

Handle Viz::addPlane(float width, float height, Vec3 pos, Quat quat,
                     Color color, const SceneNodeOptions &node) {
  json params = {{"width", width}, {"height", height}};
  return addPrimitive("plane", params, pos, quat, color, node);
}

// ─────────────────────────────────────────────────────────────────────────────
// Points / Lines / Mesh
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addPoints(const std::vector<float> &positions, Color color,
                      float size, const SceneNodeOptions &node) {
  return pointCloud(positions, {}, size, color, node, std::nullopt).at("handle").get<Handle>();
}

Handle Viz::addPoints(const std::vector<float> &positions,
                      const std::vector<Color> &colors, float size,
                      const SceneNodeOptions &node) {
  return pointCloud(positions, colors, size, std::nullopt, node, std::nullopt).at("handle").get<Handle>();
}

std::uint64_t Viz::updatePoints(const Handle &handle, const std::vector<float> &positions,
    const std::vector<Color> &colors, std::optional<float> size, std::optional<Color> uniformColor) {
  return pointCloud(positions, colors, size, uniformColor, {}, handle).at("data_seq").get<std::uint64_t>();
}

json Viz::pointCloud(const std::vector<float> &positions, const std::vector<Color> &colors,
    std::optional<float> size, std::optional<Color> uniformColor, const SceneNodeOptions &node,
    const std::optional<Handle> &handle) {
  if (size && (!std::isfinite(*size) || *size <= 0)) throw std::invalid_argument("Invalid point size");
  for (float value : positions)
    if (!std::isfinite(value)) throw std::invalid_argument("Nonfinite position");
  if (!colors.empty() && uniformColor) throw std::invalid_argument("Conflicting point colors");
  if (uniformColor) validateColorComponents(*uniformColor, "points.color");
  if (positions.size() % 3 != 0) {
    throw std::invalid_argument("addPoints.positions must contain three values per point");
  }
  const size_t count = positions.size() / 3;
  const auto packed = colors.empty() ? std::vector<uint8_t>{}
                                     : packColorsToU8(colors, "addPoints.colors", count);
  json args = {{"scene_id", sceneId()}};
  if (size) args["size"] = *size;
  if (handle) args["handle"] = *handle;
  applyNodeOptions(args, node);
  if (uniformColor) args["color"] = colorToJson(*uniformColor);

  PendingUploads uploads{*m_client, {}};
  auto upload = [&](const void *data, size_t bytes, const char *dtype, int length) {
    return bufferArgs(uploadBuffer(data, bytes, dtype, {length, 3}, &uploads.ids));
  };
  json chunks = json::array();
  for (size_t start = 0; start < count || start == 0; start += kPointsChunkSize) {
    const auto length = std::min(kPointsChunkSize, count - start);
    const auto *position = start == 0 ? positions.data() : positions.data() + start * 3;
    json chunk = {{"positions", upload(position, length * 3 * sizeof(float),
                                       "f32", static_cast<int>(length))}};
    if (!packed.empty()) {
      chunk["colors"] = upload(packed.data() + start * 3, length * 3,
                               "u8", static_cast<int>(length));
    }
    chunks.push_back(std::move(chunk));
  }
  if (chunks.size() == 1) args.update(chunks.front());
  else args["chunks"] = std::move(chunks);
  auto result = send(handle ? "update_points" : "add_points", args);
  uploads.commit();
  return result;
}

Handle Viz::addLines(const std::vector<float> &positions,
                     const std::vector<uint32_t> &indices, float width,
                     Color color, const SceneNodeOptions &node) {
  PendingUploads uploads{*m_client, {}};
  int n_verts = static_cast<int>(positions.size() / 3);
  BufferRef pos_buf = uploadBuffer(
      positions.data(), positions.size() * sizeof(float), "f32", {n_verts, 3}, &uploads.ids);

  json args = {{"scene_id", sceneId()},
               {"positions",
                {{"buffer_id", pos_buf.buffer_id},
                 {"dtype", pos_buf.dtype},
                 {"shape", pos_buf.shape}}},
               {"width", width},
               {"color", colorToJson(color)}};

  if (!indices.empty()) {
    int n_edges = static_cast<int>(indices.size() / 2);
    BufferRef idx_buf = uploadBuffer(
        indices.data(), indices.size() * sizeof(uint32_t), "u32", {n_edges, 2}, &uploads.ids);
    args["indices"] = {{"buffer_id", idx_buf.buffer_id},
                       {"dtype", idx_buf.dtype},
                       {"shape", idx_buf.shape}};
  }

  applyNodeOptions(args, node);
  json result = send("add_lines", args);
  uploads.commit();
  return result.value("handle", "");
}

Handle Viz::addMesh(const std::vector<float> &vertices,
                    const std::vector<uint32_t> &faces, FacesFormat format,
                    Color color, const std::vector<Color> &face_colors,
                    std::optional<float> alpha, bool wireframe,
                    bool smooth_shading, const SceneNodeOptions &node) {
  PendingUploads uploads{*m_client, {}};
  validateColorComponents(color, "addMesh.color");
  const bool has_face_colors = !face_colors.empty();
  const bool is_default_color =
      color.size() == 3 && color[0] == 1.0f && color[1] == 1.0f && color[2] == 1.0f;
  if (has_face_colors && !is_default_color) {
    throw std::runtime_error("color and face_colors are mutually exclusive");
  }

  int v_count = static_cast<int>(vertices.size() / 3);
  BufferRef vert_buf = uploadBuffer(
      vertices.data(), vertices.size() * sizeof(float), "f32", {v_count, 3}, &uploads.ids);

  json args = {{"scene_id", sceneId()},
               {"vertices",
                {{"buffer_id", vert_buf.buffer_id},
                 {"dtype", vert_buf.dtype},
                 {"shape", vert_buf.shape}}}};

  size_t face_count = 0;
  std::vector<uint32_t> poly_counts;
  std::vector<uint32_t> poly_indices;

  // Faces (handle TRI and POLY formats)
  if (format == FacesFormat::POLY) {
    // POLY format: faces = {m,k1..km,n,p1..pn,...}
    if (faces.empty()) {
      throw std::runtime_error("POLY format requires faces data");
    }
    args["faces_format"] = "poly";

    poly_counts.reserve(faces.size() / 4);
    poly_indices.reserve(faces.size());
    size_t i = 0;
    while (i < faces.size()) {
      uint32_t count = faces[i++];
      if (count == 0) {
        throw std::runtime_error("POLY face count must be > 0");
      }
      if (i + count > faces.size()) {
        throw std::runtime_error("POLY faces data is incomplete");
      }
      poly_counts.push_back(count);
      for (uint32_t j = 0; j < count; ++j) {
        poly_indices.push_back(faces[i++]);
      }
    }
    face_count = poly_counts.size();

    int count_size = static_cast<int>(poly_counts.size());
    BufferRef count_buf =
        uploadBuffer(poly_counts.data(), poly_counts.size() * sizeof(uint32_t),
                     "u32", {count_size}, &uploads.ids);

    int indices_size = static_cast<int>(poly_indices.size());
    BufferRef indices_buf =
        uploadBuffer(poly_indices.data(), poly_indices.size() * sizeof(uint32_t),
                     "u32", {indices_size}, &uploads.ids);

    args["faces"] = {
        {"counts", {{"buffer_id", count_buf.buffer_id},
                     {"dtype", count_buf.dtype},
                     {"shape", count_buf.shape}}},
        {"indices", {{"buffer_id", indices_buf.buffer_id},
                      {"dtype", indices_buf.dtype},
                      {"shape", indices_buf.shape}}}
    };
  } else {
    // TRI format: [F, 3] triangular indices (default)
    args["faces_format"] = "tri";
    if (faces.size() % 3 != 0) {
      throw std::runtime_error("TRI format requires faces.size() % 3 == 0");
    }
    int f_count = static_cast<int>(faces.size() / 3);
    face_count = static_cast<size_t>(f_count);
    BufferRef face_buf = uploadBuffer(
        faces.data(), faces.size() * sizeof(uint32_t), "u32", {f_count, 3}, &uploads.ids);
    args["faces"] = {{"buffer_id", face_buf.buffer_id},
                     {"dtype", face_buf.dtype},
                     {"shape", face_buf.shape}};
  }

  if (has_face_colors) {
    if (face_count == 0) {
      throw std::runtime_error("face_colors requires non-empty faces");
    }
    if (face_colors.size() != face_count) {
      throw std::runtime_error("face_colors size must match face count");
    }
    auto packed = packColorsToU8(face_colors, "face_colors", face_count);
    BufferRef col_buf = uploadBuffer(
        packed.data(), packed.size() * sizeof(uint8_t), "u8",
        {static_cast<int>(face_count), 3}, &uploads.ids);
    args["colors"] = {{"buffer_id", col_buf.buffer_id},
                      {"dtype", col_buf.dtype},
                      {"shape", col_buf.shape}};
  }

  if (!has_face_colors) {
    args["color"] = colorToJson(color);
  }

  // Add alpha parameter if provided
  if (alpha.has_value()) {
    float alpha_value = alpha.value();
    if (alpha_value < 0.0f || alpha_value > 1.0f) {
      throw std::runtime_error("alpha must be in [0.0, 1.0]");
    }
    args["alpha"] = alpha_value;
  }

  // Add wireframe parameter (only send if true to reduce bandwidth)
  if (wireframe) {
    args["wireframe"] = wireframe;
  }

  // Optimization: only send when disabling, relying on core default=true.
  // Keep behavior aligned with Python SDK (frameviz/viz.py).
  if (!smooth_shading) {
    args["smooth_shading"] = smooth_shading;
  }

  applyNodeOptions(args, node);
  json result = send("add_mesh", args);
  uploads.commit();
  return result.value("handle", "");
}

std::string Viz::getViewerUrl() {
    const auto resolved_url = m_client->captureSession().first;
    if (!detail::isLocalWsUrl(resolved_url)) throw std::runtime_error("Viewer requires a local Host");
    const auto endpoint = m_client->sendCommand("get_render_endpoint", json::object());
    int ws_port = getWsPortFromUrl(resolved_url);
    std::string viewer_url =
        buildViewerUrl(endpoint.at("viewer_url").get<std::string>(), viewId(), ws_port, "balanced");

    if (!std::regex_search(viewer_url, std::regex(R"(^https?://(127\.0\.0\.1|localhost|\[::1\])(:[0-9]+)?(/|$))"))) {
      throw std::runtime_error("Automatic authenticated Viewer opening requires a loopback URL");
    }
    const auto token = m_client->captureSession().second;
    {
      static const char hex[] = "0123456789ABCDEF";
      std::string encoded;
      for (unsigned char c : token) { encoded += '%'; encoded += hex[c >> 4]; encoded += hex[c & 15]; }
      viewer_url = viewer_url.substr(0, viewer_url.find('#')) + "#token=" + encoded;
    }
    return viewer_url;
}

std::string Viz::getSharingPolicy() {
  return send("get_sharing_policy", json::object()).at("policy").get<std::string>();
}

Invitation Viz::shareReadonly(const std::string &address, int ttlSeconds,
                              int port, const std::string &managerKey) {
  auto value = send("share_readonly", {{"view_id", viewId()}, {"address", address},
                    {"ttl_seconds", ttlSeconds}, {"port", port}, {"manager_key", managerKey}});
  return {value.at("id").get<std::string>(), value.at("url").get<std::string>()};
}

json Viz::listShares(const std::string &managerKey) {
  return send("list_shares", {{"view_id",viewId()}, {"manager_key",managerKey}}).at("shares");
}

bool Viz::revokeShare(const std::string &id, const std::string &managerKey) {
  return send("revoke_share", {{"view_id",viewId()}, {"id",id},
                               {"manager_key",managerKey}}).at("inactive").get<bool>();
}

Handle Viz::loadMesh(const char *source, Vec3 p, Quat q, Vec3 scale,
                     std::optional<Color> c, const SceneNodeOptions &node,
                     const std::filesystem::path &root) {
  if (!source) throw std::invalid_argument("Null mesh source");
  return loadMesh(std::string(source), p, q, scale, c, node, root);
}

Handle Viz::loadMesh(const std::string &source, Vec3 p, Quat q, Vec3 scale,
                     std::optional<Color> c, const SceneNodeOptions &node,
                     const std::filesystem::path &root) {
  if (managed::scheme(source)) return loadMesh(WebUrl{source}, p, q, scale, c, node, root);
  return loadMesh(std::filesystem::u8path(source), p, q, scale, c, node, root);
}

Handle Viz::loadMesh(const WebUrl &source, Vec3 p, Quat q, Vec3 scale,
                     std::optional<Color> c, const SceneNodeOptions &node,
                     const std::filesystem::path &root) {
  managed::validateWeb(source.value, root);
  return loadSource({{"url",source.value}}, p, q, scale, c, node);
}

Handle Viz::loadMesh(const std::filesystem::path &source, Vec3 p, Quat q, Vec3 scale,
                     std::optional<Color> c, const SceneNodeOptions &node,
                     const std::filesystem::path &root) {
  auto bundle = managed::Bundle(source, root).build();
  if (!send("get_capabilities", json::object()).value("managed_mesh_v1", false))
    throw std::runtime_error(missingHostFeature("managed mesh support for local files"));
  return loadSource(std::move(bundle), p, q, scale, c, node);
}

Handle Viz::loadSource(json args, Vec3 pos, Quat quat, Vec3 scale,
                       std::optional<Color> color, const SceneNodeOptions &node) {
  args["scene_id"] = sceneId();
  args["pose"] = {{"pos", toList(pos)}, {"quat", normalizeQuat(quat)}};
  args["scale"] = toList(scale);
  if (color.has_value()) {
    args["color"] = colorToJson(color.value());
  }
  if (node.geometryScale) args.erase("scale");
  applyNodeOptions(args, node);
  json result = send("load_mesh", args);
  return result.value("handle", "");
}

// ─────────────────────────────────────────────────────────────────────────────
// Instancing
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addInstances(InstanceType type, const std::vector<float> &positions,
                         const std::vector<float> &quats,
                         const std::vector<float> &scales,
                         const std::vector<Color> &colors,
                         std::optional<Color> uniform_color,
                         std::optional<float> alpha,
                         const std::optional<Vec3> &size, const SceneNodeOptions &node) {
  PendingUploads uploads{*m_client, {}};
  int n = static_cast<int>(positions.size() / 3);
  BufferRef pos_buf = uploadBuffer(
      positions.data(), positions.size() * sizeof(float), "f32", {n, 3}, &uploads.ids);

  json args = {{"scene_id", sceneId()},
               {"type", instanceTypeToString(type)},
               {"positions",
                {{"buffer_id", pos_buf.buffer_id},
                 {"dtype", pos_buf.dtype},
                 {"shape", pos_buf.shape}}}};

  // Build primitive params based on type and size
  json params = json::object();
  if (size.has_value()) {
    Vec3 s = size.value();
    switch (type) {
    case InstanceType::BOX:
      // Box: size = [width, height, depth]
      params["size"] = {s[0], s[1], s[2]};
      break;
    case InstanceType::SPHERE:
      // Sphere: size.x = radius
      params["radius"] = s[0];
      break;
    case InstanceType::AXES:
      // Axes: size.x = length, size.y = radius
      params["length"] = s[0];
      params["radius"] = s[1];
      break;
    }
  }
  args["params"] = params;

  if (!quats.empty()) {
    BufferRef q_buf =
        uploadBuffer(quats.data(), quats.size() * sizeof(float), "f32", {n, 4}, &uploads.ids);
    args["quats"] = {{"buffer_id", q_buf.buffer_id},
                     {"dtype", q_buf.dtype},
                     {"shape", q_buf.shape}};
  }

  if (!scales.empty()) {
    BufferRef s_buf = uploadBuffer(scales.data(), scales.size() * sizeof(float),
                                   "f32", {n, 3}, &uploads.ids);
    args["scales"] = {{"buffer_id", s_buf.buffer_id},
                      {"dtype", s_buf.dtype},
                      {"shape", s_buf.shape}};
  }

  if (!colors.empty()) {
    if (static_cast<int>(colors.size()) != n) {
      throw std::runtime_error("addInstances.colors size must match instance count");
    }
    auto packed = packColorsToU8(colors, "addInstances.colors", static_cast<size_t>(n));
    BufferRef c_buf = uploadBuffer(
        packed.data(), packed.size() * sizeof(uint8_t), "u8", {n, 3}, &uploads.ids);
    args["colors"] = {{"buffer_id", c_buf.buffer_id},
                      {"dtype", c_buf.dtype},
                      {"shape", c_buf.shape}};
  }

  if (uniform_color.has_value()) {
    const auto &c = uniform_color.value();
    validateColorComponents(c, "addInstances.color");
    args["color"] = json::array({c[0], c[1], c[2]});
  }
  if (alpha.has_value()) {
    args["alpha"] = alpha.value();
  }

  applyNodeOptions(args, node);
  json result = send("add_instances", args);
  uploads.commit();
  return result.value("handle", "");
}

std::uint64_t Viz::updateInstances(Handle handle, const std::vector<float> &positions,
                          const std::vector<float> &quats,
                          const std::vector<float> &scales,
                          const std::vector<Color> &colors,
                          std::optional<Color> uniform_color,
                          std::optional<float> alpha) {
  json args = {{"handle", handle}, {"scene_id", sceneId()}};

  // Calculate instance count from any non-empty array
  int n = 0;
  if (!positions.empty()) {
    n = static_cast<int>(positions.size() / 3);
  } else if (!quats.empty()) {
    n = static_cast<int>(quats.size() / 4);
  } else if (!scales.empty()) {
    n = static_cast<int>(scales.size() / 3);
  } else if (!colors.empty()) {
    n = static_cast<int>(colors.size());
  }

  if ((!positions.empty() && positions.size() != size_t(n) * 3) ||
      (!quats.empty() && quats.size() != size_t(n) * 4) ||
      (!scales.empty() && scales.size() != size_t(n) * 3) ||
      (!colors.empty() && (colors.size() != size_t(n) || uniform_color)))
    throw std::invalid_argument("Inconsistent instance arrays or conflicting colors");
  for (auto data : {&positions, &quats, &scales})
    for (float item : *data)
      if (!std::isfinite(item)) throw std::invalid_argument("Nonfinite instance data");
  if (uniform_color) validateColorComponents(*uniform_color, "updateInstances.color");
  if (alpha && !(*alpha >= 0 && *alpha <= 1)) throw std::invalid_argument("Invalid alpha");
  std::vector<uint8_t> packed;
  if (!colors.empty()) packed = packColorsToU8(colors, "updateInstances.colors", size_t(n));
  PendingUploads uploads{*m_client, {}};
  // Upload buffers independently (support partial updates)
  if (!positions.empty()) {
    BufferRef pos_buf = uploadBuffer(
        positions.data(), positions.size() * sizeof(float), "f32", {n, 3}, &uploads.ids);
    args["positions"] = {{"buffer_id", pos_buf.buffer_id},
                         {"dtype", pos_buf.dtype},
                         {"shape", pos_buf.shape}};
  }

  if (!quats.empty()) {
    BufferRef q_buf = uploadBuffer(quats.data(), quats.size() * sizeof(float),
                                   "f32", {n, 4}, &uploads.ids);
    args["quats"] = {{"buffer_id", q_buf.buffer_id},
                     {"dtype", q_buf.dtype},
                     {"shape", q_buf.shape}};
  }

  if (!scales.empty()) {
    BufferRef s_buf = uploadBuffer(
        scales.data(), scales.size() * sizeof(float), "f32", {n, 3}, &uploads.ids);
    args["scales"] = {{"buffer_id", s_buf.buffer_id},
                      {"dtype", s_buf.dtype},
                      {"shape", s_buf.shape}};
  }

  if (!colors.empty()) {
    BufferRef c_buf = uploadBuffer(
        packed.data(), packed.size() * sizeof(uint8_t), "u8", {n, 3}, &uploads.ids);
    args["colors"] = {{"buffer_id", c_buf.buffer_id},
                      {"dtype", c_buf.dtype},
                      {"shape", c_buf.shape}};
  }

  if (uniform_color.has_value()) {
    const auto &c = uniform_color.value();
    validateColorComponents(c, "updateInstances.color");
    args["color"] = json::array({c[0], c[1], c[2]});
  }
  if (alpha.has_value()) {
    args["alpha"] = alpha.value();
  }

  auto result = send("update_instances", args);
  uploads.commit();
  return result.at("data_seq").get<std::uint64_t>();
}

// ─────────────────────────────────────────────────────────────────────────────
// Transforms
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addNode(const SceneNodeOptions &node) {
  json args = {{"scene_id", sceneId()}};
  applyNodeOptions(args, node);
  return send("add_node", args).at("handle").get<Handle>();
}

void Viz::setParent(Handle handle, const std::optional<Handle> &parent,
                    const std::optional<RigidPose> &localTransform) {
  json args = {{"scene_id", sceneId()}, {"handle", handle},
               {"parent", parent ? json(*parent) : json(nullptr)}};
  if (localTransform) args["local_transform"] = rigidPoseArgs(*localTransform);
  send("set_parent", args);
}

void Viz::setObjectMetadata(Handle handle, const std::optional<std::string> &name,
                            const json &tags) {
  json args = {{"scene_id", sceneId()}, {"handle", handle}, {"tags", tags}};
  if (name) args["name"] = *name;
  send("set_object_metadata", args);
}

void Viz::setGeometryScale(Handle handle, Vec3 scale) {
  send("set_geometry_scale", {{"scene_id", sceneId()},
                        {"handle", handle}, {"geometry_scale", scale}});
}

void Viz::setTransform(Handle handle, const RigidPose &pose) {
  send("set_transform", {{"scene_id", sceneId()},
                        {"handle", handle}, {"pose", rigidPoseArgs(pose)}});
}

void Viz::setTransform(Handle handle, Vec3 pos, Quat quat) {
  json pose = {{"pos", toList(pos)}, {"quat", normalizeQuat(quat)}};
  send(
      "set_transform",
      {{"handle", handle}, {"pose", pose}, {"scene_id", sceneId()}});
}

void Viz::setObjectTransforms(const std::vector<TransformItem> &items) {
  json payload = json::array();
  for (const auto &item : items) {
    json pose = {{"pos", toList(item.pose.pos)},
                 {"quat", normalizeQuat(item.pose.quat)}};
    // Add scale if not default
    if (item.pose.scale[0] != 1.0f || item.pose.scale[1] != 1.0f ||
        item.pose.scale[2] != 1.0f) {
      pose["scale"] = toList(item.pose.scale);
    }
    payload.push_back({{"handle", item.handle}, {"pose", pose}});
  }
  if (payload.empty())
    return;
  send("set_object_transforms", {{"scene_id", sceneId()}, {"items", payload}});
}

Pose Viz::getTransform(Handle handle, TransformSpace space) {
  json result = send("get_transform", {{"handle", handle},
                        {"scene_id", sceneId()}, {"space", transformSpace(space)}});
  Pose pose;
  if (result.contains("pose")) {
    auto p = result["pose"];
    if (!p.is_object()) {
      throw std::runtime_error("Invalid get_transform response: pose must be an object");
    }
    if (p.contains("pos")) {
      pose.pos = requireVec3(p["pos"], "pose.pos");
    }
    if (p.contains("quat")) {
      pose.quat = requireQuat(p["quat"], "pose.quat");
    }
    if (p.contains("scale")) {
      pose.scale = requireVec3(p["scale"], "pose.scale");
    }
  }
  return pose;
}

std::array<double, 16> Viz::getTransformMatrix(Handle handle, TransformSpace space) {
  auto result = send("get_transform", {{"handle", handle},
      {"scene_id", sceneId()}, {"space", transformSpace(space)}, {"matrix", true}});
  return result.at("matrix").get<std::array<double, 16>>();
}

std::optional<Color> Viz::getColor(Handle handle) {
  json result = send("get_color", {{"handle", handle}, {"scene_id", sceneId()}});
  if (result.contains("has_vertex_colors") && result["has_vertex_colors"].get<bool>()) {
    return std::nullopt;
  }
  if (!result.contains("rgba") || !result["rgba"].is_array() || result["rgba"].size() != 4) {
    throw std::runtime_error("Invalid get_color response: expected RGBA list of length 4");
  }
  Color rgba;
  rgba.reserve(4);
  for (const auto &value : result["rgba"]) {
    rgba.push_back(value.get<float>());
  }
  return rgba;
}

float Viz::getAlpha(Handle handle) {
  json result = send("get_alpha", {{"handle", handle}, {"scene_id", sceneId()}});
  if (result.contains("alpha")) {
    return result["alpha"].get<float>();
  }
  return 1.0f;
}

// ─────────────────────────────────────────────────────────────────────────────
// Object Management
// ─────────────────────────────────────────────────────────────────────────────

void Viz::removeObject(Handle handle) {
  m_overlayHandles.erase(handle);
  // Try scene-scoped removal first (for 3D objects)
  try {
    send("remove_object",
                          {{"handle", handle}, {"scene_id", sceneId()}});
  } catch (const std::runtime_error &e) {
    // If ERR_NOT_FOUND, try view-scoped removal (for 2D overlays)
    std::string error_msg = e.what();
    if (error_msg.find("ERR_NOT_FOUND") != std::string::npos) {
      try {
        send("remove_object",
                              {{"handle", handle}, {"view_id", m_viewId}});
      } catch (const std::runtime_error &e2) {
        std::string overlay_err = e2.what();
        if (overlay_err.find("ERR_NOT_FOUND") != std::string::npos) {
          std::cerr << "[FrameViz] Warning: removeObject handle not found: "
                    << handle << std::endl;
          return;
        }
        throw;
      }
    } else {
      throw;  // Re-throw other errors
    }
  }
}

void Viz::removeObjects(const std::vector<Handle> &handles) {
  if (handles.empty())
    return;
  std::vector<Handle> expanded_scene;
  expanded_scene.reserve(handles.size());
  std::vector<Handle> overlay_handles;
  overlay_handles.reserve(handles.size());
  for (const auto &handle : handles) {
    if (m_overlayHandles.find(handle) != m_overlayHandles.end()) {
      overlay_handles.push_back(handle);
      m_overlayHandles.erase(handle);
    } else {
      expanded_scene.push_back(handle);
    }
  }
  if (!expanded_scene.empty()) {
    send("remove_objects",
                          {{"handles", expanded_scene}, {"scene_id", sceneId()}});
  }
  if (!overlay_handles.empty()) {
    for (const auto &handle : overlay_handles) {
      try {
        send("remove_object",
                              {{"handle", handle}, {"view_id", m_viewId}});
      } catch (const std::runtime_error &) {
      }
    }
  }
}

void Viz::clear() {
  send("clear_scene",
                        {{"scene_id", sceneId()}, {"view_id", m_viewId}});
  m_overlayHandles.clear();
}

Handle Viz::cloneObject(Handle handle) {
  json result = send("clone_object", {{"handle", handle}, {"scene_id", sceneId()}});
  return result.value("handle", "");
}

bool Viz::isObjectAlive(Handle handle) {
  json result = send("is_object_alive", {{"handle", handle}, {"scene_id", sceneId()}});
  return result.value("alive", false);
}

void Viz::setColor(Handle handle, Color rgba) {
  json color_arr = colorToJson(rgba);
  // Ensure RGBA format
  if (color_arr.size() == 3) {
    color_arr.push_back(1.0f);
  }
  send(
      "set_color",
      {{"handle", handle}, {"rgba", color_arr}, {"scene_id", sceneId()}});
}

void Viz::setAlpha(Handle handle, float alpha) {
  if (alpha < 0.0f || alpha > 1.0f) {
    throw std::runtime_error("alpha must be in [0.0, 1.0]");
  }

  send(
      "set_alpha",
      {{"handle", handle}, {"alpha", alpha}, {"scene_id", sceneId()}});
}

void Viz::setVisible(Handle handle, bool visible) {
  send(
      "set_visible",
      {{"handle", handle}, {"visible", visible}, {"scene_id", sceneId()}});
}

// ─────────────────────────────────────────────────────────────────────────────
// Camera
// ─────────────────────────────────────────────────────────────────────────────

void Viz::setCameraView(const CameraViewOptions &options) {
  const auto camera = cameraArguments(options);
  if (options.pose || options.projection || options.clipping || options.reference_frame.index() != 0) {
    requireCameraV2(*m_client);
  }
  send("set_camera_view", {{"view_id", m_viewId}, {"camera_view", camera}});
}

CameraPose Viz::getCameraPose() {
  json host_result =
      send("get_camera_pose", {{"view_id", m_viewId}});
  // Use Viz::waitForEvent so mapped event semantics stay centralized.
  auto event = waitForEvent(
      "camera_pose_response",
      [this, request_id = host_result.value("request_id", "")](const json &data) {
        return data.value("view_id", "") == m_viewId && data.value("request_id", "") == request_id;
      },
      std::chrono::seconds(2));

  if (!event.has_value()) throw std::runtime_error("Viewer did not answer the correlated query (camera). Show the window and request a fresh reading.");
  json data = host_result;
  const bool has_event = event.has_value() && event->is_object();
  if (has_event) {
    data = event.value();
  } else if (!m_warnedCameraPoseFallback) {
    std::cerr << "[FrameViz] Warning: getCameraPose viewer event missing; using fallback."
              << std::endl;
    m_warnedCameraPoseFallback = true;
  }

  CameraPose pose;
  if (data.contains("eye")) {
    pose.eye = requireVec3(data["eye"], "eye");
  }
  if (data.contains("target")) {
    pose.target = requireVec3(data["target"], "target");
  }
  if (data.contains("up")) {
    pose.up = requireVec3(data["up"], "up");
  }
  return pose;
}

void Viz::resetCamera(const std::string &mode, const std::string &fit_handle) {
  json args = {{"view_id", m_viewId}, {"mode", mode}};
  if (!fit_handle.empty()) {
    args["fit_handle"] = fit_handle;
  }
  send("reset_camera", args);
}

// ─────────────────────────────────────────────────────────────────────────────
// View Configuration
// ─────────────────────────────────────────────────────────────────────────────

void Viz::setEnvironment(const std::string &preset, const json &options) {
  if (!options.is_object() || options.contains("preset") || options.contains("ground"))
    throw std::invalid_argument("Use setEnvironment(preset, options) and setGround");
  json patch = options;
  patch["preset"] = preset;
  send("set_environment", {{"scene_id", sceneId()}, {"patch", patch}});
}

json Viz::getEnvironment() { return send("get_environment", {{"scene_id", sceneId()}}); }

void Viz::setGround(const GroundOptions &g) {
  json value = json::object();
  if (g.z) value["z"] = *g.z;
  if (g.size) value["size"] = *g.size;
  if (g.grid_spacing) value["grid_spacing"] = *g.grid_spacing;
  if (g.surface) value["surface"] = *g.surface;
  if (g.grid) value["grid"] = *g.grid;
  if (g.fade) value["fade"] = *g.fade;
  if (g.color) value["color"] = *g.color;
  if (g.grid_color) value["grid_color"] = *g.grid_color;
  send("set_environment", {{"scene_id", sceneId()}, {"patch", {{"ground", value}}}});
}

void Viz::clearGround() {
  send("set_environment", {{"scene_id", sceneId()}, {"patch", {{"ground", nullptr}}}});
}

void Viz::setPerformanceMode(const std::string &mode) {
  send("set_performance_mode", {{"view_id", m_viewId}, {"mode", mode}});
}

void Viz::setViewConfig(const json &config) {
  json args = {{"view_id", m_viewId}, {"config", config}};
  send("set_view_config", args);
}

json Viz::getViewConfig() {
  json result = send("get_view_config", {{"view_id", m_viewId}});
  if (result.contains("config") && result["config"].is_object()) {
    return result["config"];
  }
  return result;
}

void Viz::setView(const std::string &view_preset, bool fit_all) {
  json args = {{"view_id", m_viewId}, {"view", view_preset}, {"fit_all", fit_all}};
  send("set_view", args);
}

void Viz::setRenderMode(const std::string &mode) {
  json args = {{"view_id", m_viewId}, {"mode", mode}};
  send("set_render_mode", args);
}

// ─────────────────────────────────────────────────────────────────────────────
// Camera Controls
// ─────────────────────────────────────────────────────────────────────────────

void Viz::setCameraControls(const json &config) {
  if (config.contains("fov")) throw std::invalid_argument("Set FOV through setCameraView");
  json args = {{"view_id", m_viewId}};
  // Merge config parameters directly into args (flat structure)
  for (auto& [key, value] : config.items()) {
    args[key] = value;
  }
  send("set_camera_controls", args);
}

json Viz::getCameraControls() {
  json result = send("get_camera_controls", {{"view_id", m_viewId}});
  if (result.contains("config") && result["config"].is_object()) {
    result = json(result["config"]);
  }
  result.erase("fov");
  return result;
}

// ─────────────────────────────────────────────────────────────────────────────
// Picking
// ─────────────────────────────────────────────────────────────────────────────

void Viz::setPickConfig(const json &config) {
  json args = {{"view_id", m_viewId}};
  // Merge config parameters directly into args (flat structure)
  for (auto& [key, value] : config.items()) {
    args[key] = value;
  }
  send("set_pick_config", args);
}

json Viz::getModelStatus(const std::vector<Handle> &handles) {
  if (handles.empty() || handles.size() > 128 ||
      std::any_of(handles.begin(), handles.end(), [](const auto &h) { return h.empty(); }) ||
      std::unordered_set<Handle>(handles.begin(), handles.end()).size() != handles.size()) {
    throw std::invalid_argument("Expected 1 to 128 distinct model handles");
  }
  return send("get_model_status", {{"view_id", m_viewId}, {"handles", handles}});
}

json Viz::getPickedInfo() {
  const auto reply = send("get_picked_info", {{"view_id", m_viewId}});
  auto event = waitForEvent("pick_info_response",
      [this, request = reply.at("request_id")](const json &data) {
        return data.value("view_id", "") == m_viewId && data.value("request_id", "") == request;
      }, std::chrono::seconds(2));
  if (!event) throw std::runtime_error("Viewer did not answer the correlated query");
  event->erase("request_id");
  return *event;
}

json Viz::getPickConfig() {
  static const json kPickConfigDefaults = {
      {"enabled", false},
      {"mode", "object"},
      {"button", 2},
      {"ctrl_modifier", false},
      {"highlight_color", json::array({1, 1, 0})},
      {"marker_size", 0.1},
      {"point_threshold", 0.01},
      {"line_threshold", 0.01},
  };

  json host_result =
      send("get_pick_config", {{"view_id", m_viewId}});
  // Use Viz::waitForEvent so mapped event semantics stay centralized.
  auto event = waitForEvent(
      "pick_config_response",
      [this, request_id = host_result.value("request_id", "")](const json &data) {
        return data.value("view_id", "") == m_viewId && data.value("request_id", "") == request_id;
      },
      std::chrono::seconds(2));

  if (!event.has_value()) throw std::runtime_error("Viewer did not answer the correlated query");
  json data = host_result;
  const bool has_event = event.has_value() && event->is_object();
  if (has_event) {
    data = event.value();
  } else if (!m_warnedPickConfigFallback) {
    std::cerr << "[FrameViz] Warning: getPickConfig viewer event missing; using fallback."
              << std::endl;
    m_warnedPickConfigFallback = true;
  }

  json patch = data.is_object() ? data : json::object();
  if (patch.contains("view_id")) {
    patch.erase("view_id");
  }
  json config = kPickConfigDefaults;
  config.merge_patch(patch);
  return config;
}

// ─────────────────────────────────────────────────────────────────────────────
// Gizmo
// ─────────────────────────────────────────────────────────────────────────────

void Viz::attachGizmo(Handle handle, std::optional<int> mask, float size,
                      std::optional<std::string> scale_mode) {
  json args = {
      {"view_id", m_viewId},
      {"handle", handle},
      {"size", size},
  };
  if (mask.has_value()) {
    args["mask"] = mask.value();
  }
  if (scale_mode.has_value()) {
    args["scale_mode"] = scale_mode.value();
  }
  send("attach_gizmo", args);
}

void Viz::setGizmoMode(std::optional<int> mask, std::optional<float> size,
                       std::optional<std::string> scale_mode) {
  json args = {{"view_id", m_viewId}};
  if (mask.has_value()) {
    args["mask"] = mask.value();
  }
  if (size.has_value()) {
    args["size"] = size.value();
  }
  if (scale_mode.has_value()) {
    args["scale_mode"] = scale_mode.value();
  }
  send("set_gizmo_mode", args);
}

void Viz::detachGizmo() {
  send("detach_gizmo", {{"view_id", m_viewId}});
}

// ─────────────────────────────────────────────────────────────────────────────
// Events
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addWidget(const std::string &kind, const std::string &label,
                       const json &value, const json &options) {
  if (!options.is_object()) throw std::invalid_argument("Widget options must be an object");
  auto args = options;
  args.update({{"scene_id", sceneId()}, {"kind", kind}, {"label", label}, {"value", value}});
  return send("add_widget", args).at("widget").at("id").get<Handle>();
}

json Viz::listWidgets() {
  return send("list_widgets", {{"scene_id", sceneId()}}).at("widgets");
}

json Viz::getWidget(const Handle &widget) {
  return send("get_widget",
      {{"scene_id", sceneId()}, {"widget_id", widget}}).at("widget");
}

json Viz::getWidgetValue(const Handle &widget) {
  return getWidget(widget).at("value");
}

void Viz::setWidgetValue(const Handle &widget, const json &value, bool emit) {
  send("set_widget_value",
      {{"scene_id", sceneId()}, {"widget_id", widget}, {"value", value}, {"emit", emit}});
}

void Viz::removeWidget(const Handle &widget) {
  auto result = send("remove_widget",
      {{"scene_id", sceneId()}, {"widget_id", widget}});
  for (const auto &id : result.at("removed")) offWidgetChange(id.get<Handle>());
}

void Viz::onWidgetChange(const Handle &widget, EventHandler handler, bool append) {
  m_client->onWidgetChange(sceneId(), widget, scoped(std::move(handler), EventScope::Scene), append);
}

void Viz::offWidgetChange(const Handle &widget) {
  m_client->offWidgetChange(sceneId(), widget);
}

json Viz::getCameraView(CameraFrame frame) {
  json options = {{"view_id", m_viewId}};
  if (frame == CameraFrame::Reference) {
    requireCameraV2(*m_client);
    options["frame"] = "reference";
  }
  return send("get_camera_view", options);
}

json Viz::getDisplayState(bool includeBounds) {
  auto state = send("get_display_state",
      {{"view_id", m_viewId}, {"include_bounds", includeBounds}});
  if (!state.contains("binding_epoch") || !state.at("binding_epoch").is_string() ||
      state.at("binding_epoch").get_ref<const std::string &>().empty()) {
    static std::once_flag warned;
    std::call_once(warned, [] {
      std::clog << missingHostFeature("binding_epoch")
                << " Do not use this state to validate a copied reference.\n";
    });
  }
  return state;
}

json Viz::listObjects(bool includeInternal) {
  return send("list_objects", {{"scene_id", sceneId()}, {"include_internal", includeInternal}}).at("objects");
}

std::string Viz::describeScene(bool includeBounds) {
  const auto state = getDisplayState(includeBounds);
  std::ostringstream out;
  out << "Scene " << state.at("scene_id").get<std::string>()
      << " \xc2\xb7 View " << state.at("view_id").get<std::string>()
      << "\nCamera View " << state.at("camera_view");
  std::unordered_map<Handle, size_t> depths;
  for (const auto &row : state.at("objects")) {
    const auto handle = row.at("handle").get<Handle>();
    const auto &parent = row.at("parent");
    auto depth = parent.is_null() ? 0 : depths.at(parent.get<Handle>()) + 1;
    depths[handle] = depth;
    out << "\n" << std::string(depth * 2, ' ') << handle << " " << row.at("type").get<std::string>()
        << " " << row.at("name");
    for (auto key : {"visible", "effective_visible", "tags", "local_transform",
                     "world_transform", "color", "geometry_scale", "data_seq"})
      out << " " << key << "=" << row.at(key);
    if (includeBounds) out << " bounds=" << (row.at("world_bounds").is_null()
        ? row.at("bounds_status").get<std::string>() : row.at("world_bounds").dump());
  }
  out << "\nwidgets " << state.at("widgets") << "\noverlays " << state.at("overlays");
  return out.str();
}

json Viz::filterObjects(const json &tags, const std::optional<Handle> &root, const json &state) {
  if (state.is_null()) return filterObjects(tags, root, getDisplayState());
  if (!tags.is_object()) throw std::invalid_argument("Expected a tag object");
  std::unordered_set<Handle> subtree;
  json matches = json::array();
  for (const auto &row : state.at("objects")) {
    auto id = row.at("handle").get<Handle>();
    const auto &parent = row.at("parent");
    if (root && id != *root && (parent.is_null() || !subtree.count(parent.get<Handle>()))) continue;
    subtree.insert(id);
    bool match = true;
    const auto &actual = row.at("tags");
    for (const auto &tag : tags.items())
      if (!actual.contains(tag.key()) || actual.at(tag.key()) != tag.value()) match = false;
    if (match) matches.push_back(row);
  }
  if (root && !subtree.count(*root)) throw std::invalid_argument("Root missing from display state");
  return matches;
}

RigidPose Viz::relativePose(const Handle &handle, const Handle &reference, const json &state) {
  if (state.is_null()) return relativePose(handle, reference, getDisplayState());
  const json *obj = nullptr, *ref = nullptr;
  for (const auto &row : state.at("objects")) {
    if (row.at("handle") == handle) obj = &row.at("world_transform");
    if (row.at("handle") == reference) ref = &row.at("world_transform");
  }
  if (!obj || !ref) throw std::invalid_argument("Both handles must belong to the same display state");
  using Rotation = std::array<double, 4>;
  auto multiply = [](const Rotation &a, const Rotation &b) -> Rotation {
    return {a[3]*b[0] + a[0]*b[3] + a[1]*b[2] - a[2]*b[1],
            a[3]*b[1] - a[0]*b[2] + a[1]*b[3] + a[2]*b[0],
            a[3]*b[2] + a[0]*b[1] - a[1]*b[0] + a[2]*b[3],
            a[3]*b[3] - a[0]*b[0] - a[1]*b[1] - a[2]*b[2]};
  };
  const auto q = ref->at("quaternion").get<Rotation>();
  Rotation inverse{-q[0], -q[1], -q[2], q[3]}, delta{};
  for (int i = 0; i < 3; ++i)
    delta[i] = obj->at("position").at(i).get<double>() - ref->at("position").at(i).get<double>();
  const auto p = multiply(multiply(inverse, delta), q);
  const auto r = multiply(inverse, obj->at("quaternion").get<Rotation>());
  return {{float(p[0]), float(p[1]), float(p[2])}, {float(r[0]), float(r[1]), float(r[2]), float(r[3])}};
}

namespace {
bool isBoundEvent(const std::string &name) {
  return name == "key_down" || name == "picked" || name == "transformed" ||
         name == "object_ready" || name == "object_failed" || name == "widget_changed" ||
         name == "camera_pose_response" || name == "pick_info_response" || name == "pick_config_response";
}

bool matchesSource(const json &event, const json &receiver, EventScope scope) {
  return event.value("scene_id", "") == receiver.at("scene_id") &&
         (scope == EventScope::Scene ||
          (event.value("view_id", "") == receiver.at("view_id") &&
           event.value("binding_epoch", "") == receiver.at("epoch")));
}
} // namespace

EventHandler Viz::scoped(EventHandler handler, EventScope scope) {
  std::weak_ptr<FrameVizClient> weak = m_client;
  return [weak, binding=m_binding, scope, handler=std::move(handler)](const json &event) {
    auto client = weak.lock();
    if (!client || !event.contains("_target")) return;
    const auto &target = event.at("_target");
    if (!matchesSource(event, target, scope)) return;
    try {
      client->sendCommand("check_binding", {{"view_id", target.at("view_id")}, {"_target", target}});
    } catch (const std::runtime_error &e) {
      if (std::string(e.what()).find("ERR_VIEW_REBOUND") != std::string::npos) return;
      throw;
    }
    Binding::Frame frame(*binding, target);
    json data = event;
    data.erase("_target");
    handler(data);
  };
}

void Viz::onEvent(const std::string &name, EventHandler handler, EventScope scope) {
  if (isBoundEvent(name))
    handler = scoped(std::move(handler), name == "widget_changed" ? EventScope::Scene : scope);
  m_client->onEvent(name, std::move(handler));
}

void Viz::onPick(EventHandler handler, EventScope scope) {
  onEvent("picked", std::move(handler), scope);
}

void Viz::onTransform(EventHandler handler, EventScope scope) {
  onEvent("transformed", std::move(handler), scope);
}

void Viz::pollEvents() { m_client->pollEvents(); }

std::optional<json> Viz::waitForEvent(const std::string &name,
                                      std::chrono::seconds timeout, EventScope scope) {
  return waitForEvent(name, {}, timeout, scope);
}

std::optional<json> Viz::waitForEvent(const std::string &name,
                                      std::function<bool(const json &)> filter,
                                      std::chrono::seconds timeout, EventScope scope) {
  const auto receiver = target();
  const bool bound = isBoundEvent(name);
  if (name == "widget_changed") scope = EventScope::Scene;
  // The client runs predicates under its event mutex. Validate queued events
  // and in-flight waits outside the mutex, including after an external rebind.
  auto check = [&] {
    m_client->sendCommand("check_binding", {{"view_id", m_viewId}, {"_target", receiver}});
  };
  if (bound) check();
  auto result = m_client->waitForEvent(name,
      [receiver, bound, scope, filter=std::move(filter)](const json &event) {
        if (bound) {
          if (!event.contains("_target") || event.at("_target") != receiver ||
              !matchesSource(event, receiver, scope)) return false;
        } else if (event.contains("view_id") && event.at("view_id") != receiver.at("view_id")) {
          return false;
        }
        if (!filter) return true;
        json data = event;
        data.erase("_target");
        return filter(data);
      }, timeout);
  if (result) {
    if (bound) check();
    result->erase("_target");
  }
  return result;
}

// ─────────────────────────────────────────────────────────────────────────────
// Text
// ─────────────────────────────────────────────────────────────────────────────

Handle Viz::addText3D(const std::string &text, Vec3 pos, int font_size,
                       Color color,
                       const std::optional<std::string> &background_color, const SceneNodeOptions &node) {
  json args = {{"scene_id", sceneId()},
               {"text", text},
               {"pos", toList(pos)},
               {"font_size", font_size},
               {"color", colorToJson(color)}};

  if (background_color.has_value()) {
    args["background_color"] = *background_color;
  }

  if (node.pose) args.erase("pos");
  applyNodeOptions(args, node);
  json result = send("add_text_3d", args);
  return result.value("handle", "");
}

Handle Viz::addText2D(const std::string &text, int x, int y, int font_size,
                       Color color) {
  json args = {{"view_id", m_viewId},
               {"text", text},
               {"x", x},
               {"y", y},
               {"font_size", font_size},
               {"color", colorToJson(color)}};

  json result = send("add_text_2d", args);
  Handle handle = result.value("handle", "");
  if (!handle.empty()) {
    m_overlayHandles.insert(handle);
  }
  return handle;
}

} // namespace frameviz
