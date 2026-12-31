#include <frameviz/viz.hpp>
#include <iostream>
using namespace frameviz;
int main(int argc,char **argv) try {
  if(argc!=3)return 2;
  if(std::string(argv[2])=="create"){
    InitialViewOptions options;
    options.view_config=json{{"scene_tree","expanded"},{"ui_theme","dark"},
      {"show_widgets",false},{"show_orientation_axis",false}};
    auto v=Viz::open(argv[1],"View controls",800,600,true,std::nullopt,0,true,options);
    std::cout<<json::array({v->viewId(),v->getViewConfig()}).dump()<<std::endl;
    std::string line;
    std::getline(std::cin,line);
    v->setViewConfig({{"show_orientation_axis",true},{"scene_tree","collapsed"},{"ui_theme","light"},{"show_widgets",true}});
    std::cout<<v->getViewConfig().dump()<<std::endl;
    std::getline(std::cin,line);
  } else {
    auto v=Viz::connect(argv[1],argv[2]);
    std::cout<<v->getDisplayState(true).dump()<<std::endl;
  }
  return 0;
} catch(const std::exception &e){std::cerr<<e.what()<<std::endl;return 1;}
