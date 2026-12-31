#include <frameviz/viz.hpp>
#include <cstdlib>
#include <future>
#include <atomic>
#include <iostream>
#include <stdexcept>
#if defined(_WIN32) && defined(_M_X64)
#include <windows.h>
#include <shellapi.h>
// Only the x64 MSVC test executable links this failing ShellExecuteA double.
// The installed static SDK must handle the failure and release the remote View.
static bool browserLaunchAttempted = false;
static HINSTANCE WINAPI rejectBrowser(HWND, LPCSTR, LPCSTR, LPCSTR, LPCSTR, INT) {
  browserLaunchAttempted = true;
  return reinterpret_cast<HINSTANCE>(SE_ERR_NOASSOC);
}
extern "C" {
decltype(&ShellExecuteA) __imp_ShellExecuteA = rejectBrowser;
}
#endif
using namespace frameviz;

int main(int argc, char **argv) try {
  const std::string url = std::getenv("FRAMEVIZ_HOST"), mode = argv[1];
  std::string line;
  if (mode == "load-dae") {
    auto source = Viz::connect(url, argv[2]);
    auto normal = source->loadMesh(frameviz::WebUrl{argv[3]});
    auto scaled = source->loadMesh(frameviz::WebUrl{argv[3]}, {0, 0, 0}, {0, 0, 0, 1}, {2, 3, 4});
    std::cout << json::array({normal, scaled}).dump() << std::endl;
    source->close();
    return 0;
  }
  if (mode == "models") {
    auto observer = Viz::connect(url, argv[2]);
    std::vector<Handle> handles(argv + 3, argv + argc);
    std::cout << observer->getModelStatus(handles).dump() << std::endl;
    return 0;
  }
  if (mode == "fail-open") {
    auto source = Viz::connect(url, argv[2]);
    try {
      auto other = std::string(argv[3]) == "shared"
          ? Viz::open(*source, "Side", 640, 480, true, 1)
          : Viz::open(url, "New", 640, 480, true, std::nullopt, 1);
      other->close();
      return 32;
    } catch (const std::runtime_error &error) {
#if defined(_WIN32) && defined(_M_X64)
      if (mode == "fail-open" && argc > 4 && !browserLaunchAttempted) return 33;
#endif
      std::cout << error.what() << std::endl;
    }
    source->close();
    return 0;
  }
  if (mode == "share") {
    auto source = Viz::connect(url, argv[2]);
    auto other = Viz::open(*source, "Independent", 500, 400, true, 0);
    if (source->sceneId() != other->sceneId() || source->viewId() == other->viewId()) return 30;
    source->close();
    try { Viz::open(*source, "Closed", 500, 400, true, 0); return 31; }
    catch (const std::runtime_error &) {}
    std::cout << other->addBox({1,2,3}) << std::endl;
    std::getline(std::cin, line);
    return 0;
  }
  if (mode == "wait" || mode == "filter" || mode == "stale-wait") {
    auto viz = Viz::connect(url, argv[2]);
    std::cout << "ready" << std::endl;
    if (mode == "stale-wait") std::getline(std::cin, line);
    bool leaked = false;
    auto own = [&](const json &data) {
      leaked |= data.contains("_target") || data.at("view_id") != viz->viewId();
      return data.at("key") == "end";
    };
    try {
      auto event = mode == "filter" ? viz->waitForEvent("key_down", own)
                                    : viz->waitForEvent("key_down");
      if (mode == "stale-wait") return event ? 21 : 0;
      if (!event || !own(*event) || leaked) return 22;
    } catch (const std::runtime_error &e) {
      if (mode != "stale-wait" || std::string(e.what()).find("ERR_VIEW_REBOUND") == std::string::npos) throw;
    }
    return 0;
  }
  if (mode == "scene-wait") {
    auto viz = Viz::connect(url, argv[2]);
    std::cout << "ready" << std::endl;
    const auto timeout = std::chrono::seconds(3);
    auto key = viz->waitForEvent("key_down", timeout, EventScope::Scene);
    if (!key || key->contains("_target") || key->at("view_id") != argv[3]) return 23;
    auto widget = viz->waitForEvent("widget_changed", timeout);
    if (!widget || widget->contains("_target") || widget->at("scene_id") != viz->sceneId() ||
        widget->at("value") != 2) return 24;
    return 0;
  }
  if (mode == "pick") {
    auto viz = Viz::connect(url, argv[2]);
    std::promise<json> delivered;
    auto callback = delivered.get_future();
    viz->onEvent("pick_info_response", [&](const json &event) { delivered.set_value(event); });
    auto hit = viz->getPickedInfo();
    if (callback.wait_for(std::chrono::seconds(3)) != std::future_status::ready ||
        callback.get().at("handle") != hit.at("handle")) return 20;
    viz->close();
    std::cout << hit.dump() << std::endl;
    return 0;
  }
  if (mode == "dynamic") {
    auto viz = Viz::connect(url, argv[2]);
    SceneNodeOptions node;
    node.parent = argv[3];
    node.name = "Sample";
    node.tags = {{"kind", "probe"}};
    node.pose = RigidPose{{1,2,3}, {0,0,0,1}};
    auto h = viz->addPoints({0,0,0}, Color{1,0,0}, 3, node);
    std::vector<float> points(3 * 500001, 0.f);
    points.back() = 4;
    if (viz->updatePoints(h, points) != 2) return 10;
    const auto state = viz->getDisplayState(true);
    if (viz->filterObjects(node.tags, node.parent, state).size() != 1 ||
        viz->listObjects().size() != 2) return 11;
    if (viz->updatePoints(h, {}) != 3) return 12;
    auto boxes = viz->addInstances(InstanceType::BOX, {0,0,0});
    if (viz->updateInstances(boxes, {1,0,0}) != 2) return 13;
    auto pose = viz->relativePose(h, *node.parent, state);
    std::cout << json({{"pose",pose.position},{"rotation",pose.quaternion},
        {"summary",viz->describeScene()},{"object",state.at("objects").at(1)}}).dump() << std::endl;
    std::getline(std::cin, line);
    return 0;
  }
  if (mode == "scope") {
    auto viz = Viz::connect(url, argv[2]);
    int rejected = 0;
    auto check = [&](auto op) {
      try { op(); }
      catch (const std::runtime_error &e) {
        if (std::string(e.what()).find("ERR_INVALID_SCOPE") == std::string::npos) throw;
        ++rejected;
      }
    };
    check([&]{ viz->getColor(argv[3]); });
    check([&]{ viz->getAlpha(argv[3]); });
    check([&]{ viz->cloneObject(argv[3]); });
    check([&]{ viz->isObjectAlive(argv[3]); });
    check([&]{ viz->updateInstances(argv[4], {1,2,3}); });
    check([&]{ viz->getVisible(argv[3]); });
    check([&]{ viz->updateText3D(argv[5], "wrong"); });
    check([&]{ viz->isObjectAlive(argv[6]); });
    check([&]{ viz->setVisible(argv[6], false); });
    check([&]{ viz->setColor(argv[6], Color{1,0,0}); });
    check([&]{ viz->resetCamera("fit_object", argv[3]); });
    std::cout << rejected << std::endl;
    std::getline(std::cin, line);
    viz->close();
    return 0;
  }
  if (mode == "events" || mode == "race") {
    auto viz = Viz::open(url, "Inputs", 800, 600, true, argv[2], 0);
    std::atomic<int> local{0}, scene{0};
    std::promise<void> started, resume, finished;
    auto go = resume.get_future();
    viz->onEvent("key_down", [&](const json &data) {
      ++local;
      if (mode == "race") {
        started.set_value();
        go.wait();
        try { viz->clear(); }
        catch (const std::runtime_error &e) {
          if (std::string(e.what()).find("ERR_VIEW_REBOUND") != std::string::npos)
            finished.set_value();
        }
      }
    });
    viz->onEvent("key_down", [&](const json &data) {
      ++scene;
      if (data.at("key") == "end") finished.set_value();
    }, EventScope::Scene);
    std::cout << viz->viewId() << std::endl;
    if (mode == "race") {
      if (started.get_future().wait_for(std::chrono::seconds(5)) != std::future_status::ready) return 5;
      viz->attachScene(argv[3]);
      resume.set_value();
    }
    if (finished.get_future().wait_for(std::chrono::seconds(5)) != std::future_status::ready) return 4;
    if (mode == "events" && (local != 1 || scene != 2)) return 3;
    viz->close();
    return 0;
  }
  auto viz = mode == "observer" ? Viz::connect(url, argv[2])
    : Viz::open(url, "Inspect", 800, 600, true,
                mode == "shared" ? std::optional<std::string>(argv[2]) : std::nullopt, 0);
  if (mode == "producer") viz->allowExternalAttach();
  auto handle = mode == "producer" ? viz->addBox() : "-";
  std::cout << viz->sceneId() << " " << viz->viewId() << " " << handle << std::endl;
  std::getline(std::cin, line);
  if (mode == "observer") {
    try { viz->clear(); return 2; }
    catch (const std::runtime_error &e) {
      if (std::string(e.what()).find("ERR_VIEW_REBOUND") == std::string::npos) throw;
    }
  }
  if (mode == "producer") viz->setTransform(handle, Vec3{5,0,0}, Quat{0,0,0,1});
  viz->close();
  return 0;
} catch (const std::exception &e) {
  std::cerr << e.what() << std::endl;
  return 1;
}
