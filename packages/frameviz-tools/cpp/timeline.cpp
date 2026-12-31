#include <frameviz/tools/timeline.hpp>
#include "page.h"
#include "playback.h"
#include <thread>
#include <csignal>
#include <atomic>
#include <cmath>
namespace frameviz::tools {
namespace {
using Clock = std::chrono::steady_clock;
volatile std::sig_atomic_t interrupted = 0;
void interrupt(int) { interrupted = 1; }
struct InterruptGuard {
    using Handler = void (*)(int);
    Handler old;
    InterruptGuard() {
        interrupted = 0;
        old = std::signal(SIGINT, interrupt);
    }
    ~InterruptGuard() { if (old != SIG_ERR) std::signal(SIGINT, old); }
};
}
struct Timeline::Impl {
    Layout layout;
    std::unique_ptr<Viz> view;
    std::vector<double> t;
    json curves = json::array();
    std::vector<std::pair<Handle, std::vector<Vec3>>> tracks;
    std::optional<size_t> index;
    json legend = json::array();
    json events = json::array();
    std::vector<std::function<void(size_t)>> callbacks;
    std::atomic<bool> closed{false}, showing{false};
    bool frozen = false;
    bool released = false, playing = false, applying = false;
    detail::Playback playback;
    std::string error;
    size_t failureRevision = 0;

};

Timeline::Timeline(std::vector<double> seconds, Layout layout) : p(std::make_unique<Impl>()) {
    if (seconds.empty()) throw std::invalid_argument("Empty timeline");
    for (size_t i = 0; i < seconds.size(); ++i)
        if (!std::isfinite(seconds[i]) || (i && seconds[i] <= seconds[i-1]))
            throw std::invalid_argument("Expected finite, strictly increasing seconds");
    p->layout = layout;
    p->t = std::move(seconds);
    p->view = Viz::open("", "Timeline", 960, 640, true, std::nullopt, WindowMode::Manual, false);
}
void Timeline::configurable() const {
    if (p->frozen || p->closed)
        throw std::logic_error("Register tracks, curves, events and callbacks before seeking or showing");
}
Timeline::~Timeline() { try { close(); } catch (...) {} }
Viz& Timeline::viz() { return *p->view; }
void Timeline::close() {
    p->closed = true;
    if (!p->showing && !p->released) {
        p->released = true;
        viz().close();
    }
}

void Timeline::points(std::string name, std::vector<Vec3> xyz, Trail trail) {
    configurable();
    if (xyz.size() != p->t.size()) throw std::invalid_argument(name + ": wrong sample count");
    std::vector<float> packed;
    std::vector<uint32_t> edges;
    for (auto& point : xyz) for (float v : point) {
        if (!std::isfinite(v)) throw std::invalid_argument(name + ": nonfinite position");
        packed.push_back(v);
    }
    static const std::vector<std::string> palette{
        "#087cab", "#d55b1a", "#168465", "#8254bc", "#b13977", "#937004", "#42567b"};
    const auto& hex = palette[p->tracks.size()%palette.size()];
    Color color;
    for (int i : {1,3,5}) color.push_back(std::stoi(hex.substr(i,2), nullptr,16)/255.f);
    double extent=0;
    for (size_t k=0; k<3; ++k) {
        auto bounds = std::minmax_element(xyz.begin(),xyz.end(),
            [k](const Vec3& a,const Vec3& b){return a[k]<b[k];});
        extent = std::max(extent,double((*bounds.second)[k])-(*bounds.first)[k]);
    }
    float radius = extent ? float(std::clamp(.02*extent,.002,.022)) : .01f;
    if (trail == Trail::On) {
        for (uint32_t i=1; i<xyz.size(); ++i) edges.insert(edges.end(), {i-1,i});
        SceneNodeOptions node;
        node.name = name + " · samples";
        viz().addPoints(packed, color, 4, node);
        node.name = name + " · path";
        if (!edges.empty()) viz().addLines(packed, edges, 1, color, node);
    }
    SceneNodeOptions node;
    node.name = name;
    auto h = viz().addSphere(radius, xyz.front(), {0,0,0,1}, color, node);
    p->legend.push_back({{"name",name},{"color",hex}});
    p->tracks.emplace_back(h, std::move(xyz));
}

void Timeline::points(std::string name, const std::vector<std::vector<Vec3>>& groups) {
    configurable();
    if (groups.size() != p->t.size() || groups.front().empty())
        throw std::invalid_argument(name + ": expected N x K positions");
    std::vector<std::vector<Vec3>> columns(groups.front().size());
    for (auto& row : groups) {
        if (row.size() != columns.size()) throw std::invalid_argument(name + ": ragged positions");
        for (size_t k=0; k<row.size(); ++k) {
            for (float x : row[k])
                if (!std::isfinite(x)) throw std::invalid_argument(name + ": nonfinite position");
            columns[k].push_back(row[k]);
        }
    }
    for (size_t k=0; k<columns.size(); ++k)
        points(name + " " + std::to_string(k+1), std::move(columns[k]), Trail::Off);
}

void Timeline::curve(std::string name, const std::vector<double>& y, std::string unit) {
    configurable();
    Rows rows;
    for (double x : y) rows.push_back({x});
    curve(name, rows, unit, {name});
}
void Timeline::curve(std::string name, const Rows& y, std::string unit, std::vector<std::string> labels) {
    configurable();
    if (y.size() != p->t.size() || y.front().empty()) throw std::invalid_argument(name + ": expected N x K");
    size_t n = y.front().size();
    if (labels.empty())
        for (size_t k=0; k<n; ++k) labels.push_back(n==1 ? name : std::to_string(k+1));
    if (labels.size() != n) throw std::invalid_argument(name + ": wrong number of labels");
    std::vector<std::vector<double>> columns(n);
    for (auto& row : y) {
        if (row.size() != n) throw std::invalid_argument(name + ": ragged rows");
        for (size_t k=0; k<n; ++k) {
            if (std::isinf(row[k])) throw std::invalid_argument(name + ": infinity");
            columns[k].push_back(row[k]); // JSON serializes NaN as null.
        }
    }
    p->curves.push_back({{"name",name},{"unit",unit},{"labels",labels},{"y",columns}});
}
void Timeline::event(std::string label, size_t i) {
    configurable();
    if (i >= p->t.size()) throw std::out_of_range("Event out of range");
    p->events.push_back({{"label",label},{"i",i}});
}
void Timeline::onFrame(std::function<void(size_t)> fn) {
    configurable();
    if (!fn) throw std::invalid_argument("Expected callback");
    p->callbacks.push_back(std::move(fn));
}
std::optional<size_t> Timeline::index() const { return p->index; }
std::string Timeline::error() const { return p->error; }
void Timeline::pause() { p->playing = false; }
void Timeline::play(double rate) {
    if (!std::isfinite(rate) || rate <= 0) throw std::invalid_argument("Invalid rate");
    const auto now = Clock::now();
    if (p->playing) p->playback.setRate(rate, now);
    else p->playback = {now, p->t[p->index.value_or(0)], rate};
    p->playing = p->index.value_or(0) < p->t.size()-1 && p->error.empty();
}
void Timeline::step(int direction) {
    if (direction != 1 && direction != -1) throw std::invalid_argument("Expected -1 or +1");
    size_t i = p->index.value_or(0);
    seek(direction > 0 ? std::min(i+1,p->t.size()-1) : (i ? i-1 : 0));
}
void Timeline::seekTime(double t) {
    if (!(p->t.front() <= t && t <= p->t.back())) throw std::out_of_range("Time out of range");
    size_t i = std::lower_bound(p->t.begin(),p->t.end(),t) - p->t.begin();
    if (i && t < p->t[i] && t <= p->t[i-1]/2 + p->t[i]/2) --i;
    seek(i);
}
void Timeline::seek(size_t i) {
    if (i >= p->t.size()) throw std::out_of_range("Sample out of range");
    pause();
    apply(i);
}
void Timeline::apply(size_t i) {
    p->frozen = true;
    if (p->applying) throw std::logic_error("Recursive frame update");
    if (p->index == i && p->error.empty()) return;
    p->applying = true;
    try {
        std::vector<TransformItem> items;
        for (auto& [h, xyz] : p->tracks) items.push_back({h, Pose{xyz[i]}});
        if (!items.empty()) viz().setObjectTransforms(items);
        for (auto& fn : p->callbacks) fn(i);
        p->index = i;
        p->error.clear();
    } catch (...) {
        pause();
        p->applying = false;
        ++p->failureRevision;
        p->error = "#" + std::to_string(i) + " ";
        try { throw; }
        catch (const std::exception& e) { p->error += e.what(); }
        catch (...) { p->error += "Unknown callback failure"; }
        if (!p->showing) throw;
    }
    p->applying = false;
}
void Timeline::drive(Skeleton& tree, std::vector<Batch> frames) {
    if (frames.size() != p->t.size()) throw std::invalid_argument(
        "Frame #"+std::to_string(std::min(frames.size(),p->t.size()))+": expected one row per sample");
    tree.claim(viz());
    onFrame([this,frames=std::move(frames)](size_t i){ viz().setObjectTransforms(frames[i]); });
}
void Timeline::poses(Skeleton& tree, const std::vector<Poses>& poses, TransformSpace space) {
    configurable();
    std::vector<Batch> frames;
    for (auto& row : poses) {
        try { frames.push_back(tree.poseItems(row,space)); }
        catch (const std::invalid_argument& e) {
            throw std::invalid_argument("Frame #"+std::to_string(frames.size())+": "+e.what());
        }
    }
    drive(tree,std::move(frames));
}
void Timeline::show() {
    using namespace std::chrono;
    if (p->closed || p->showing) throw std::logic_error("Timeline closed or already showing");
    InterruptGuard guard;
    p->showing = true;
    try {
        apply(p->index.value_or(0));
        if (!p->closed) {
            Page page({{"layout",p->layout==Layout::Side?"side":"stacked"},{"t",p->t},{"curves",p->curves},{"events",p->events},{"tracks",p->legend},{"viewer",viz().getViewerUrl()}});
            page.launch();
            auto check = Clock::now();
            bool ready = false, connected = false;
            json ack = "";
            bool ackFailed = false, cancelled = false;
            while (!p->closed && !interrupted && page.active()) {
                viz().pollEvents();
                if (Clock::now() >= check) {
                    ready = viz().isViewerReady();
                    check = Clock::now() + 200ms;
                }
                bool online = ready && page.connected();
                if (connected && !online) pause();
                json z = json::array();
                if (p->index) for (const auto& track : p->tracks)
                    z.push_back(track.second[*p->index][2]);
                auto cmd = page.exchange({{"i",p->index ? json(*p->index) : json(nullptr)},{"ready",ready},{"z",z},
                    {"playing",p->playing},{"rate",p->playback.rate},{"ack",ack},
                    {"failureRevision",p->failureRevision},{"ackCancelled",cancelled},
                    {"ackFailed",ackFailed},{"error",p->error}});
                if (cmd.is_null()) {
                    if (online) {
                        if (!connected && p->playing)
                            p->playback = {Clock::now(), p->t[*p->index], p->playback.rate};
                        connected = true;
                        if (p->playing) {
                            double t = p->playback.at(Clock::now());
                            apply(std::upper_bound(p->t.begin(),p->t.end(),t)-p->t.begin()-1);
                            if (p->index == p->t.size()-1) pause();
                        }
                    }
                    std::this_thread::sleep_for(12ms);
                    continue;
                }
                ack = cmd["id"];
                if (cmd["op"] == "close") break;
                if (cmd["op"] == "seek") seek(cmd["i"].get<size_t>());
                // Catch steps already in transit when a playback tick failed.
                cancelled = cmd["op"] == "step" &&
                    (!p->index || cmd["failureRevision"] != p->failureRevision);
                if (cmd["op"] == "step" && !cancelled) step(cmd["i"].get<int>());
                if (cmd["op"] == "play") play(cmd["i"].get<double>());
                if (cmd["op"] == "toggle") {
                    if (p->playing) pause(); else play(p->playback.rate);
                }
                if (cmd["op"] == "rate") {
                    const double rate = cmd["i"].get<double>();
                    if (p->playing) play(rate);
                    else p->playback.rate = rate;
                }
                if (cmd["op"] == "pause") pause();
                ackFailed = cancelled || ((cmd["op"] == "seek" || cmd["op"] == "step") && !p->error.empty());
            }
        }
    } catch (...) { p->showing = false; close(); throw; }
    p->showing = false;
    close();
}
}
