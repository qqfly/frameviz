#pragma once
#include "frameviz/viz.hpp"
#include <algorithm>
#include <cctype>
#include <fstream>
#include <regex>

namespace frameviz::managed {
namespace fs = std::filesystem;

inline bool scheme(const std::string &s) {
  return std::regex_search(s, std::regex("^[A-Za-z][A-Za-z0-9+.-]+:"));
}
inline void validateWeb(const std::string &s, const fs::path &root) {
  if (s.size() > 8192 || !root.empty() || s.empty() || s.find_first_of(" \n\r\t\\") != std::string::npos ||
      s.rfind("//",0)==0 || s.find('\0')!=std::string::npos ||
      (s.find(':') < s.find_first_of("/?#") &&
       !std::regex_search(s, std::regex("^https?://[^/:@?#]+(:[0-9]+)?([/?#]|$)", std::regex::icase))))
    throw std::invalid_argument("Expected HTTP(S) or explicit relative WebUrl without assetRoot");
}

inline std::string encode(const std::string &s) {
  constexpr char alphabet[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  std::string out;
  unsigned bits=0, count=0;
  for (unsigned char c : s) {
    bits = (bits<<8) | c;
    count += 8;
    while (count>=6) {
      count -= 6;
      out += alphabet[(bits>>count)&63];
    }
  }
  if (count) out += alphabet[(bits<<(6-count))&63];
  while (out.size()%4) out += '=';
  return out;
}

inline std::string extension(const fs::path &p) {
  auto ext = p.extension().string();
  for (char &c: ext) c = char(std::tolower(static_cast<unsigned char>(c)));
  return ext;
}

class Bundle {
  fs::path model, root;
  size_t total = 0;
  json files = json::object();
  std::unordered_map<std::string,std::string> names;

  std::string read(const fs::path &p) {
    auto file = fs::weakly_canonical(p);
    auto rel = file.lexically_relative(root);
    if (rel.empty() || *rel.begin()==".." || rel.is_absolute())
      throw std::invalid_argument("Outside approved directory. Specify assetRoot (asset_root)");
    if (!fs::is_regular_file(file)) throw std::runtime_error("Missing resource: "+p.filename().u8string());
    auto n = fs::file_size(file);
    if (!n || n>4194304 || (total+=n)>6291456)
      throw std::runtime_error("Empty file or mesh limit exceeded (4 MiB/file, 6 MiB total)");
    std::ifstream input(file, std::ios::binary);
    std::string data(n, '\0');
    if (!input.read(data.data(),n)) throw std::runtime_error("Could not read mesh resource");
    return data;
  }

  std::string image(std::string value, bool literal) {
    constexpr auto ws = " \n\r\t";
    value.erase(0, value.find_first_not_of(ws));
    value.erase(value.find_last_not_of(ws)+1);
    std::string ref;
    for (size_t i=0; i<value.size(); ++i) {
      if (value[i]=='%') {
        if (i+2>=value.size() || !std::isxdigit((unsigned char)value[i+1]) ||
            !std::isxdigit((unsigned char)value[i+2])) throw std::invalid_argument("Invalid URI escape");
        ref += char(std::stoi(value.substr(i+1,2),nullptr,16));
        i+=2;
      } else if (!literal && value[i]=='&') {
        if (value.compare(i,5,"&amp;")) throw std::invalid_argument("Unsupported image entity");
        ref += '&';
        i+=4;
      } else ref += value[i];
    }
    std::replace(ref.begin(), ref.end(), '\\', '/');
    auto path = fs::u8path(ref);
    auto ext = extension(path);
    if (ref.empty() || ref[0]=='/' || ref.find('\0')!=std::string::npos ||
        ref.find_first_of(":?#<>")!=std::string::npos ||
        (ext!=".png" && ext!=".jpeg" && ext!=".jpg" && ext!=".webp"))
      throw std::invalid_argument("Expected relative PNG, JPEG or WebP inside assetRoot");
    if (names.count(ref)) return names.at(ref);
    if (names.size()>=32) throw std::runtime_error("Mesh limit exceeded (32 textures)");
    auto name = "t"+std::to_string(names.size())+ext;
    files[name] = encode(read(model.parent_path()/path));
    return names[ref] = name;
  }

  // Restricted UTF-8 COLLADA scanner. Only direct image/init_from text is a
  // path. Skip quoted attributes and comments, never expand DTDs or entities.
  std::string rewrite(const std::string &xml) {
    const auto bad = std::invalid_argument("Invalid or unsupported DAE XML");
    if (xml.find('\0')!=std::string::npos) throw bad;
    std::vector<std::string> stack;
    auto local = [](const std::string &s){ return s.substr(s.rfind(':')+1); };
    std::string out;
    size_t pos=0, saved=0, start=0;
    bool target=false, literal=false;
    std::string pathText;
    while ((pos=xml.find('<',pos))!=std::string::npos) {
      bool end=xml.compare(pos,2,"</")==0;
      // One literal path, optionally surrounded by XML whitespace. Keep URI
      // decoding and the same file/root checks, but never decode XML entities here.
      if (xml.compare(pos,9,"<![CDATA[")==0) {
        const auto close=xml.find("]]>",pos+9);
        if (stack.empty() || close==std::string::npos) throw bad;
        if (target) {
          if (literal || xml.find_first_not_of(" \t\r\n",start)<pos) throw bad;
          literal=true;
          pathText=xml.substr(pos+9,close-pos-9);
          if (xml.find_first_not_of(" \t\r\n",close+3)!=xml.find('<',close+3)) throw bad;
        }
        pos=close+3;
        continue;
      }
      if (target && !end) throw bad;
      if (xml.compare(pos,4,"<!--")==0 || xml.compare(pos,2,"<?")==0) {
        bool comment=xml[pos+1]=='!';
        out.append(xml,saved,pos-saved);
        pos=xml.find(comment?"-->":"?>",pos+2);
        if (pos==std::string::npos) throw bad;
        pos+=comment?3:2;
        saved=pos;
        continue;
      }
      if (xml.compare(pos,2,"<!")==0) throw bad;
      size_t first=pos+(end?2:1);
      size_t i=xml.find_first_of(" \n\r\t/>",first);
      if (i==std::string::npos || i==first) throw bad;
      auto tag=xml.substr(first,i-first);
      for (; i<xml.size() && xml[i]!='>'; ++i) {
        if (xml[i]=='\'' || xml[i]=='"') {
          i=xml.find(xml[i],i+1);
          if (i==std::string::npos) throw bad;
        }
      }
      if (i==xml.size()) throw bad;
      if (end) {
        if (stack.empty() || tag!=stack.back()) throw bad;
        if (target) {
          out.append(xml,saved,start-saved);
          if (local(tag)=="init_from") out+=image(literal ? pathText : xml.substr(start,pos-start), literal);
          literal=false;
          saved=pos;
          target=false;
        }
        stack.pop_back();
      } else if (xml[i-1]!='/') {
        target=local(tag)=="source_data" || (local(tag)=="init_from" &&
              !stack.empty() && local(stack.back())=="image");
        if (target) start=i+1;
        stack.push_back(tag);
      }
      pos=i+1;
    }
    if (!stack.empty()) throw bad;
    return out.append(xml,saved);
  }

public:
  Bundle(const fs::path &path, const fs::path &limit)
      : model(fs::absolute(path)), root(fs::canonical(limit.empty()?model.parent_path():limit)) {}
  json build() {
    auto ext=extension(model);
    if (ext!=".dae" && ext!=".stl") throw std::invalid_argument("Expected STL or DAE");
    auto data=read(model);
    if (ext==".dae") data=rewrite(data);
    if (ext==".stl" && data.size()>=84) {
      uint64_t triangles=0;
      for (int i=83;i>=80;--i) triangles=(triangles<<8) | static_cast<unsigned char>(data[i]);
      if (84+50*triangles==data.size()) std::fill_n(data.begin(),80,0);
    }
    auto url="model"+ext;
    files[url]=encode(data);
    return {{"url",url},{"managed",std::move(files)}};
  }
};
} // namespace frameviz::managed
