#pragma once
#include <nlohmann/json.hpp>
#include <memory>
namespace frameviz::tools {
class Page {
    struct Server;
    std::unique_ptr<Server> server;
public:
    explicit Page(const nlohmann::json& data);
    ~Page();
    void launch();
    bool active();
    bool connected();
    nlohmann::json exchange(nlohmann::json state);
};
}
