#include <frameviz/viz.hpp>
#include <iostream>
#include <vector>

int main() {
    auto viz = frameviz::Viz::open();
    auto slider = viz->addWidget("number", "X", 0,
        {{"minimum", -1}, {"maximum", 1}, {"step", 0.1}});
    viz->onWidgetChange(slider, [](const frameviz::json &e) {
        std::cout << e.at("value") << std::endl;
    });
    std::cout << viz->listWidgets().size() << " " << viz->getWidget(slider) << std::endl;
    std::cin.get();
    viz->offWidgetChange(slider);
    viz->removeWidget(slider);
    viz->close();
}
