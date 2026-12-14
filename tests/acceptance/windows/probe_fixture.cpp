// Windows probe fixture. Never copied into the SDK or uploaded test kit.
#include <chrono>
#include <filesystem>
#include <iostream>
#include <string>
#include <thread>

int main(int argc, char **argv) {
    if (argc != 3 || std::string(argv[1]) != "--build-info" ||
        std::string(argv[2]) != "--version") return 2;
    auto mode = std::filesystem::path(argv[0]).parent_path().filename();
    if (mode == "timeout") std::this_thread::sleep_for(std::chrono::seconds(20));
    if (mode == "limit") std::cout << std::string(20000, ' ');
    if (mode == "release") {
        std::cout << R"({"role":"desktop","release":"0.6.0","protocol":"0.4.8"})";
    } else if (mode == "legacy") {
        std::cout << "FrameViz Host v0.6.0";
    } else if (mode == "role") {
        std::cout << R"({"role":"standalone","release":"0.6.0","protocol":"0.6.1"})";
    } else {
        std::cout << R"({"role":"desktop","release":"0.5.2","protocol":"0.6.1"})";
    }
}
