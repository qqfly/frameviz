#pragma once
#include <frameviz/tools/timeline.hpp>
#include <frameviz/tools/urdf.hpp>
#include <algorithm>
#include <fstream>
#include <cmath>
#include <iostream>
#include <sstream>
#include <locale>
#ifdef _WIN32
#include <process.h>
#else
#include <spawn.h>
#include <sys/wait.h>
extern char **environ;
#endif

namespace fs = std::filesystem;
namespace ft = frameviz::tools;

inline fs::path model(int argc, char** argv, const fs::path& data, std::string id) {
    auto spec = frameviz::json::parse(std::ifstream(data/"models.json")).at(id);
    auto home = std::getenv(
#ifdef _WIN32
        "USERPROFILE"
#else
        "HOME"
#endif
    );
    auto cache = fs::u8path(home ? home : ".")/".cache/frameviz-models";
    fs::path dir;
    bool download=false, offline=false;
    for (int i=1; i<argc; ++i) {
        std::string arg=argv[i];
        if (arg=="--download") download=true;
        else if (arg=="--offline") offline=true;
        else if (arg=="--model-dir" && i+1<argc) dir=fs::u8path(argv[++i]);
        else if (arg=="--cache" && i+1<argc) cache=fs::u8path(argv[++i]);
        else throw std::runtime_error("Use --download, --offline or --model-dir DIR and optional --cache DIR");
    }
    if (int(download)+offline+!dir.empty()>1) throw std::runtime_error("Choose one model mode");
    if (dir.empty()) dir=cache/(id+"-"+spec.at("sha").get<std::string>());
    if (!fs::exists(dir)) {
        std::string why = download ? "No download source configured." : "No local model at " + dir.u8string() + ".";
        throw std::runtime_error(why + " Run python3 data/import_model.py " + id +
            " REPO_ROOT or pass --model-dir DIR for a prepared model. See examples/tools/README.md.");
    }
#ifdef _WIN32
    // The MSVC spawn family joins argv with spaces. Quote each path for CMake.
    auto dest = L"\"-Ddest=" + fs::absolute(dir).generic_wstring() + L"\"";
    auto script = L"\"" + (data/"prepare.cmake").generic_wstring() + L"\"";
    auto model_id = L"-Dmodel=" + std::wstring(id.begin(), id.end());
    const wchar_t* cmd[] = {L"cmake", model_id.c_str(), dest.c_str(), L"-P", script.c_str(), nullptr};
    auto status = _wspawnvp(_P_WAIT, L"cmake", cmd);
#else
    std::vector<std::string> args={"cmake","-Dmodel="+id,"-Ddest="+fs::absolute(dir).u8string(),
        "-P",(data/"prepare.cmake").u8string()};
    std::vector<char*> cmd;
    for (auto& s:args) cmd.push_back(s.data());
    cmd.push_back(nullptr);
    pid_t pid;
    int status=-1;
    if (!posix_spawnp(&pid,"cmake",nullptr,nullptr,cmd.data(),environ))
        while (waitpid(pid,&status,0)<0 && errno==EINTR) {}
#endif
    if (status) throw std::runtime_error("Model verification failed. Check CMake >= 3.21 on PATH and cache contents");
    return dir/spec.at("entry").get<std::string>();
}

struct Samples {
    std::vector<std::string> names;
    std::vector<double> seconds;
    ft::Timeline::Rows q;
    explicit Samples(fs::path path) {
        std::ifstream in(path, std::ios::binary);
        std::string row, key;
        if (!std::getline(in,row)) throw std::runtime_error("Missing CSV "+path.string());
        // This sample format has no comments, quoted fields or empty columns.
        size_t line = 0;
        auto validate = [&] {
            ++line;
            if (!in.eof() && !row.empty() && row.back()=='\r') row.pop_back();
            size_t col = 1;
            bool empty = true;
            for (char c : row + ",") {
                if (c == '\r') throw std::runtime_error(path.string() + ": Bare CR at row " +
                    std::to_string(line) + ", column " + std::to_string(col));
                if (c == '#' || (c == ',' && empty))
                    throw std::runtime_error(path.string() + ": Empty field or comment at row " +
                        std::to_string(line) + ", column " + std::to_string(col));
                if (c == ',') { ++col; empty = true; }
                else if (c != ' ' && c != '\t' && c != '\r') empty = false;
            }
        };
        validate();
        std::istringstream header(row);
        std::getline(header,key,',');
        if (key!="time_s") throw std::runtime_error("First column must be time_s");
        while (std::getline(header,key,',')) {
            if (std::find(names.begin(),names.end(),key)!=names.end() || key=="time_s")
                throw std::runtime_error(path.string()+": duplicate column "+key);
            names.push_back(key);
        }
        while (std::getline(in,row)) {
            validate();
            std::istringstream fields(row);
            std::vector<double> values;
            while (std::getline(fields,key,',')) {
                std::istringstream field(key);
                field.imbue(std::locale::classic());
                double value;
                std::string extra;
                const auto firstDigit = key.find_first_of("123456789");
                if (key.find_first_not_of("0123456789+-.eE \t") != std::string::npos ||
                    !(field >> value) || !std::isfinite(value) || field >> extra ||
                    (value != 0 && !std::isnormal(value)) ||
                    (value == 0 && firstDigit < key.find_first_of("eE")))
                    throw std::runtime_error(path.string() + ": Invalid CSV number at row " + std::to_string(line) +
                                             ", column " + std::to_string(values.size()+1) + " (expected normal double or zero)");
                values.push_back(value);
            }
            if (values.size()!=names.size()+1) throw std::runtime_error(path.string()+": Wrong CSV width at row "+std::to_string(line)+", column "+std::to_string(1+std::min(names.size()+1,values.size())));
            seconds.push_back(values.front());
            q.emplace_back(values.begin()+1,values.end());
        }
        if (names.empty() || q.empty()) throw std::runtime_error("Empty recording");
    }
    size_t column(std::string key) const {
        auto pos=std::find(names.begin(),names.end(),key);
        if (pos==names.end()) throw std::runtime_error("Missing "+key);
        return pos-names.begin();
    }
};
