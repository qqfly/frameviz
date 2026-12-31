#include <frameviz/viz.hpp>
#include <iostream>
int main(int argc, char **argv) {
    if (argc != 2) return 2; // supply a dedicated authorized Host URL
    frameviz::InitialViewOptions options;
    options.view_config = frameviz::json{{"scene_tree","collapsed"},{"show_orientation_axis",true},
                                         {"ui_theme","light"},{"show_widgets",true}};
    auto v = frameviz::Viz::open(argv[1],"Crate",1100,760,true,std::nullopt,0,true,options);
    v->addBox({.6f,.2f,.1f},{.4f,.3f,.1f});
    v->setViewConfig({{"scene_tree","expanded"},{"ui_theme","dark"}});
    std::cout << v->getViewConfig().dump() << std::endl;
    std::cin.get();
}
