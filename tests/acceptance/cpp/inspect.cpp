#include <frameviz/viz.hpp>
#include <cstdlib>
#include <future>
#include <atomic>
#include <iostream>
#include <stdexcept>
using namespace frameviz;

int main(int argc, char **argv) try {
  const std::string url = std::getenv("FRAMEVIZ_HOST"), mode = argv[1];
  std::string line;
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
      started.get_future().wait();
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
