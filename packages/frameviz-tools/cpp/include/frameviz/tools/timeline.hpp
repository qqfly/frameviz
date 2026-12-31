#pragma once
#include <frameviz/viz.hpp>
#include <memory>
#include "skeleton.hpp"

namespace frameviz::tools {
enum class Layout { Stacked, Side };
enum class Trail { Off, On };

class Timeline {
public:
    explicit Timeline(std::vector<double> seconds, Layout layout = Layout::Stacked);
    ~Timeline();
    Viz& viz();
    void points(std::string name, std::vector<Vec3> xyz, Trail trail = Trail::On);
    void curve(std::string name, const std::vector<double>& y, std::string unit = "");
    using Rows = std::vector<std::vector<double>>;
    void points(std::string name, const std::vector<std::vector<Vec3>>& groups);
    void curve(std::string name, const Rows& y, std::string unit = "",
               std::vector<std::string> labels = {});
    void event(std::string label, std::size_t index);
    void onFrame(std::function<void(std::size_t)> fn);
    void seek(std::size_t index);
    void seekTime(double seconds);
    void step(int direction);
    void play(double rate = 1);
    void pause();
    std::optional<std::size_t> index() const;
    std::string error() const;
    template<class Arm>
    void joints(Arm& arm, const Rows& q, const std::vector<std::string>& names) {
        configurable();
        std::vector<Batch> frames;
        for (auto& row : q) {
            try { frames.push_back(arm.jointItems(row,names)); }
            catch (const std::invalid_argument& e) {
                throw std::invalid_argument("Frame #"+std::to_string(frames.size())+": "+e.what());
            }
        }
        drive(arm,std::move(frames));
    }
    void poses(Skeleton&, const std::vector<Poses>&, TransformSpace);
    void show();
    void close();
private:
    void configurable() const;
    void drive(Skeleton&, std::vector<Batch>);
    void apply(std::size_t index);
    struct Impl;
    std::unique_ptr<Impl> p;
};
}
