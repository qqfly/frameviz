// Standalone consumer of the installed SDK. No source-tree includes.
#include <frameviz/viz.hpp>
#include "example_interrupt.hpp"
#include <cstdlib>
#include <iostream>

using namespace frameviz;

int main(int argc, char **argv) try {
  if (argc < 2 || !std::getenv("FRAMEVIZ_HOST")) return 2;
  const std::string mode = argv[1], url = std::getenv("FRAMEVIZ_HOST");
  const example::Interrupt interrupt;
  auto viz = mode == "observe" ? Viz::connect(url, argv[2])
                              : Viz::open(url, "Exchange", 800, 600, true, std::nullopt, 0);
  auto h = mode == "observe" ? Handle(argv[3]) : viz->addBox();
  if (mode == "observe") viz->setTransform(h, Vec3{9, 8, 7}, Quat{0, 0, 0, 1});
  std::cout << json{{"scene", viz->sceneId()}, {"view", viz->viewId()}, {"handle", h}}.dump()
            << std::endl;
  if (mode == "interrupt") {
    if (interrupt.waitForEnter(*viz)) return 3;
    std::cout << "CTRL_C handled" << std::endl;
    return 130;
  }
  std::string line;
  if (!std::getline(std::cin, line) || line != "finish") return 4;
  if (viz->getTransform(h).pos != Vec3{4, 5, 6}) return 5;
  if (mode != "exit") viz->close();
  std::cout << "readback OK" << std::endl;
  return 0;
} catch (const std::exception &e) {
  std::cerr << e.what() << std::endl;
  return 1;
}
