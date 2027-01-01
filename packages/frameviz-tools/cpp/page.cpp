#include "page.h"
#include "page.hpp"
#include <httplib.h>
#include <random>
#include <deque>
#ifndef _WIN32
#include <spawn.h>
#include <unistd.h>
#include <iostream>
#include <sys/wait.h>
extern char **environ;
#else
#include <shellapi.h>
#endif

namespace frameviz::tools {
using Json = nlohmann::json;
using Clock = std::chrono::steady_clock;

struct Page::Server {
    httplib::Server http;
    std::thread thread;
    std::mutex mutex;
    std::deque<Json> pending;
    uint64_t generation = 0;
    Json state = Json::object();
    std::string url, host, origin, key, initial, private_link;
    Clock::time_point start = Clock::now(), last{};

    explicit Server(const Json& data) : initial(data.dump()) {
        std::random_device random;
        for (int i = 0; i < 48; ++i) key += "0123456789abcdef"[random() % 16];
        http.set_keep_alive_timeout(1);
        http.new_task_queue = [] { return new httplib::ThreadPool(4); };
        http.set_default_headers({{"Cache-Control","no-store"}, {"X-Frame-Options","DENY"},
                                  {"Referrer-Policy","no-referrer"}});
        http.set_payload_max_length(1024);
        http.Get("/", [this](const httplib::Request& req, httplib::Response& res) {
            if (req.get_header_value("Host") != host) { res.status = 403; return; }
            res.set_content(html, "text/html; charset=utf-8");
        });
        http.Post("/api", [this, count=data.at("t").size()](const httplib::Request& req, httplib::Response& res) {
            if (req.get_header_value("Host") != host || req.get_header_value("Origin") != origin ||
                req.get_header_value("X-Session") != key) { res.status = 403; return; }
            auto cmd = Json::parse(req.body, nullptr, false);
            if (!cmd.contains("op") || !cmd["op"].is_string()) { res.status = 400; return; }
            std::lock_guard lock(mutex);
            const auto& op = cmd.at("op");
            auto& v = cmd["i"];
            if ((op == "seek" && (!v.is_number_unsigned() || v >= count)) ||
                (op == "step" && (!v.is_number_integer() || (v != -1 && v != 1))) ||
                ((op == "play" || op == "rate") && (!v.is_number() || v <= 0)) ||
                (op != "init" && op != "state" && op != "seek" && op != "step" &&
                 op != "toggle" && op != "rate" && op != "pause" && op != "play" && op != "close")) {
                res.status = 400;
                return;
            }
            if (!cmd["generation"].is_number_unsigned()) { res.status = 400; return; }
            const auto incoming = cmd["generation"].get<uint64_t>();
            if (op == "init" ? incoming <= generation : !incoming || incoming != generation) {
                res.set_content(R"({"expired":true})", "application/json");
                return;
            }
            if (op == "init") {
                pending.clear();
                if (generation) {
                    pending.push_back({{"op","pause"}});
                    state = Json::object();
                }
                generation = incoming;
            }
            last = Clock::now();
            if (cmd["op"] == "init") { res.set_content(initial, "application/json"); return; }
            if (cmd["op"] != "state") {
                if (pending.size() >= 128) { res.status = 429; return; }
                pending.push_back(std::move(cmd));
            }
            res.set_content(state.dump(), "application/json");
        });
        int port = http.bind_to_any_port("127.0.0.1");
        if (port <= 0) throw std::runtime_error("Cannot bind Timeline");
        host = "127.0.0.1:" + std::to_string(port);
        origin = "http://" + host;
        url = origin + "/#" + key;
        thread = std::thread([this]{ http.listen_after_bind(); });
        http.wait_until_ready();
    }
    ~Server() {
#ifdef __linux__
        if (!private_link.empty()) unlink(private_link.c_str());
#endif
        http.stop();
        thread.join();
    }
};

Page::Page(const Json& data) : server(std::make_unique<Server>(data)) {}
Page::~Page() = default;

void Page::launch() {
    const char* launcher = std::getenv("FRAMEVIZ_TOOLS_BROWSER");
#ifdef _WIN32
    auto result = ShellExecuteA(nullptr, "open", launcher ? launcher : server->url.c_str(),
                                launcher ? server->url.c_str() : nullptr, nullptr, SW_SHOWNORMAL);
    if (reinterpret_cast<INT_PTR>(result) > 32) return;
#else
#ifdef __APPLE__
    if (!launcher) launcher = "/usr/bin/open";
#else
    if (!launcher || !*launcher) {
        const auto display = std::getenv("DISPLAY");
        const auto wayland = std::getenv("WAYLAND_DISPLAY");
        if (!(display && *display) && !(wayland && *wayland)) {
            // Never put the bearer URL in a noninteractive log.
            std::string path = "/tmp/frameviz-timeline-XXXXXX";
            const int fd = mkstemp(path.data());
            if (fd < 0) throw std::runtime_error("Cannot create private Timeline link file");
            server->private_link = path;
            const auto data = server->url + "\n";
            const auto written = write(fd, data.data(), data.size());
            if (close(fd) || written != static_cast<ssize_t>(data.size()))
                throw std::runtime_error("Cannot write private Timeline link file");
            std::cerr << "Timeline private link file: " << path
                      << " (forward Timeline, HTTP and WebSocket ports within 120 s)" << std::endl;
            return;
        }
        launcher = "xdg-open";
    }
#endif
    char* args[] = {const_cast<char*>(launcher), server->url.data(), nullptr};
    pid_t pid;
    if (!posix_spawnp(&pid, launcher, nullptr, nullptr, args, environ)) {
        int status;
        while (waitpid(pid, &status, 0) < 0)
            if (errno != EINTR) throw std::runtime_error("Browser launcher failed");
        if (WIFEXITED(status) && WEXITSTATUS(status) == 0) return;
    }
#endif
    throw std::runtime_error("Cannot open Timeline browser");
}

bool Page::active() {
    using namespace std::chrono_literals;
    std::lock_guard lock(server->mutex);
    auto now = Clock::now();
    if (server->last != Clock::time_point{}) return now - server->last < 12s;
    if (now - server->start > (server->private_link.empty() ? 30s : 120s)) throw std::runtime_error("Browser did not connect");
    return true;
}

bool Page::connected() {
    std::lock_guard lock(server->mutex);
    return Clock::now() - server->last < std::chrono::seconds(2);
}

Json Page::exchange(Json state) {
    std::lock_guard lock(server->mutex);
    server->state = std::move(state);
    if (server->pending.empty()) return nullptr;
    auto cmd = std::move(server->pending.front());
    server->pending.pop_front();
    return cmd;
}
}
