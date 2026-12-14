// Copyright (c) 2026 qqfly. SPDX-License-Identifier: MIT
#include "runtime_probe.hpp"
#include "frameviz/protocol_version.hpp"

#include <nlohmann/json.hpp>
#include <array>
#include <cstring>
#include <vector>
#include <chrono>
#include <filesystem>
#include <regex>
#include <set>
#include <thread>

#ifdef _WIN32
#include <windows.h>
#else
#include <cerrno>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
#endif

namespace frameviz::detail {
namespace {

using Clock = std::chrono::steady_clock;
constexpr auto timeout = std::chrono::seconds(2);
constexpr size_t maxOutput = 4096;
using Buffer = std::array<char, maxOutput + 1>;

#ifdef _WIN32
struct Handle {
  HANDLE value = nullptr;
  ~Handle() { close(); }
  void close() {
    if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value);
    value = nullptr;
  }
};

std::string capture(const std::string &exe, Buffer &output, size_t &used) {
  const auto path = std::filesystem::u8path(exe);
  auto command = L"\"" + path.wstring() + L"\" --build-info --version";
  SECURITY_ATTRIBUTES security{sizeof(SECURITY_ATTRIBUTES), nullptr, TRUE};
  Handle reader, writer, nullDevice, job;
  if (!CreatePipe(&reader.value, &writer.value, &security, 0) ||
      !SetHandleInformation(reader.value, HANDLE_FLAG_INHERIT, 0))
    return "cannot create probe pipe";
  nullDevice.value = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE,
                                 FILE_SHARE_READ | FILE_SHARE_WRITE, &security,
                                 OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (nullDevice.value == INVALID_HANDLE_VALUE) return "cannot redirect probe handles";

  // Contain the entire probe, including helpers started by an older executable.
  job.value = CreateJobObjectW(nullptr, nullptr);
  JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit{};
  limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
  if (!job.value || !SetInformationJobObject(job.value, JobObjectExtendedLimitInformation,
                                            &limit, sizeof(limit)))
    return "cannot isolate probe";

  STARTUPINFOEXW si{};
  si.StartupInfo.cb = sizeof(si);
  si.StartupInfo.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
  si.StartupInfo.wShowWindow = SW_HIDE;
  si.StartupInfo.hStdInput = si.StartupInfo.hStdError = nullDevice.value;
  si.StartupInfo.hStdOutput = writer.value;
  HANDLE inherited[] = {nullDevice.value, writer.value};
  SIZE_T size = 0;
  InitializeProcThreadAttributeList(nullptr, 1, 0, &size);
  std::vector<char> attributes(size);
  si.lpAttributeList = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attributes.data());
  if (!InitializeProcThreadAttributeList(si.lpAttributeList, 1, 0, &size))
    return "cannot isolate probe handles";
  PROCESS_INFORMATION pi{};
  const bool started = UpdateProcThreadAttribute(si.lpAttributeList, 0,
      PROC_THREAD_ATTRIBUTE_HANDLE_LIST, inherited, sizeof(inherited), nullptr, nullptr) &&
      CreateProcessW(path.c_str(), command.data(), nullptr, nullptr, TRUE,
                     CREATE_NO_WINDOW | CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT,
                     nullptr, nullptr, &si.StartupInfo, &pi);
  DeleteProcThreadAttributeList(si.lpAttributeList);
  if (!started) return "cannot start probe";
  Handle process{pi.hProcess}, thread{pi.hThread};
  writer.close();
  if (!AssignProcessToJobObject(job.value, process.value) ||
      ResumeThread(thread.value) == static_cast<DWORD>(-1)) {
    TerminateProcess(process.value, 1);
    WaitForSingleObject(process.value, 1000);
    return "cannot run isolated probe";
  }

  auto abortProbe = [&](const char *reason) {
    job.close();
    WaitForSingleObject(process.value, 1000);
    return std::string(reason);
  };
  const auto deadline = Clock::now() + timeout;
  bool exited = false;
  while (Clock::now() < deadline) {
    DWORD available = 0, bytes = 0;
    if (!PeekNamedPipe(reader.value, nullptr, 0, nullptr, &available, nullptr)) {
      if (GetLastError() != ERROR_BROKEN_PIPE) return abortProbe("probe pipe failed");
    } else if (available) {
      if (available > maxOutput - used) return abortProbe("probe output limit exceeded");
      if (!ReadFile(reader.value, output.data() + used, available, &bytes, nullptr) || !bytes)
        return abortProbe("probe read failed");
      used += bytes;
      continue;
    }
    if (exited) {
      DWORD code = 0;
      if (!GetExitCodeProcess(process.value, &code) || code != 0) return "probe exit failure";
      return {};
    }
    DWORD result = WaitForSingleObject(process.value, 5);
    if (result == WAIT_FAILED) return abortProbe("probe wait failed");
    exited = result == WAIT_OBJECT_0; // Drain the pipe once more after exit.
  }
  return abortProbe("probe timed out");
}
#else

struct Pipe {
  int fd[2] = {-1, -1};
  ~Pipe() {
    for (int value : fd) if (value >= 0) close(value);
  }
};

std::string capture(const std::string &exe, Buffer &output, size_t &used) {
  Pipe channel;
#ifdef __linux__
  if (pipe2(channel.fd, O_CLOEXEC) != 0) return "cannot create probe pipe";
#else
  if (pipe(channel.fd) != 0) return "cannot create probe pipe";
#endif
  for (int &fd : channel.fd) {
    // The caller might itself have closed stdin, stdout or stderr.
    if (fd <= STDERR_FILENO) {
      const int copy = fcntl(fd, F_DUPFD_CLOEXEC, STDERR_FILENO + 1);
      if (copy < 0) return "cannot duplicate probe pipe";
      close(fd);
      fd = copy;
    }
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0) return "cannot isolate probe pipe";
  }
  if (fcntl(channel.fd[0], F_SETFL, O_NONBLOCK) < 0) return "cannot configure probe pipe";

  posix_spawn_file_actions_t actions;
  posix_spawnattr_t attr;
  if (posix_spawn_file_actions_init(&actions)) return "cannot create probe actions";
  if (posix_spawnattr_init(&attr)) {
    posix_spawn_file_actions_destroy(&actions);
    return "cannot create probe attributes";
  }
  const char *args[] = {exe.c_str(), "--build-info", "--version", nullptr};
  pid_t pid = 0;
  const bool spawned =
      posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETPGROUP) == 0 &&
      posix_spawnattr_setpgroup(&attr, 0) == 0 &&
      posix_spawn_file_actions_addopen(&actions, STDIN_FILENO, "/dev/null", O_RDONLY, 0) == 0 &&
      posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0) == 0 &&
      posix_spawn_file_actions_adddup2(&actions, channel.fd[1], STDOUT_FILENO) == 0 &&
      posix_spawn(&pid, exe.c_str(), &actions, &attr, const_cast<char **>(args), environ) == 0;
  posix_spawnattr_destroy(&attr);
  posix_spawn_file_actions_destroy(&actions);
  if (!spawned) return "cannot start probe";
  close(channel.fd[1]);
  channel.fd[1] = -1;

  const auto deadline = Clock::now() + timeout;
  int status = 0;
  const char *failure = "probe timed out";
  while (Clock::now() < deadline) {
    auto count = read(channel.fd[0], output.data() + used, output.size() - used);
    if (count > 0) {
      used += static_cast<size_t>(count);
      if (used > maxOutput) {
        failure = "probe output limit exceeded";
        break;
      }
      continue;
    }
    if (count < 0 && errno != EAGAIN && errno != EINTR) {
      failure = "probe read failed";
      break;
    }
    if (count == 0) {
      siginfo_t child{};
      const auto result = waitid(P_PID, pid, &child, WEXITED | WNOHANG | WNOWAIT);
      if (result == 0 && child.si_pid == pid) {
        // Reap only after stopping any helpers that detached their stdio.
        kill(-pid, SIGKILL);
        while (waitpid(pid, &status, 0) < 0) {
          if (errno != EINTR) return "probe wait failed";
        }
        if (WIFEXITED(status) && WEXITSTATUS(status) == 0) return {};
        return "probe exit failure";
      }
      if (result < 0 && errno != EINTR) return "probe wait failed";
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(5));
  }
  // This private process group also covers child processes retaining stdout.
  kill(-pid, SIGKILL);
  while (waitpid(pid, nullptr, 0) < 0 && errno == EINTR) {}
  return failure;
}
#endif

} // namespace

std::string probeHost(const std::string &executable, HostRole expected) {
  const std::string unknown = "Cannot determine FrameViz Host protocol: ";
  Buffer output{};
  size_t used = 0;
  auto error = capture(executable, output, used);
  if (!error.empty()) return unknown + error;

  // --version keeps legacy desktops from opening a window on unknown flags.
  // A release banner, even one matching the SDK, provides no wire identity.
  using Json = nlohmann::json;
  std::set<std::string> keys;
  auto validate = [&](int depth, Json::parse_event_t event, Json &item) {
    if (depth > 8 || (depth == 1 && event == Json::parse_event_t::key &&
                      !keys.insert(item.get<std::string>()).second)) {
      throw std::invalid_argument("ambiguous build info");
    }
    return true;
  };
  if (std::memchr(output.data(), 0, used)) return unknown + "invalid --build-info";
  Json info;
  try {
    info = Json::parse(output.begin(), output.begin() + used, validate);
  } catch (const std::exception &) {
    return unknown + "invalid --build-info";
  }
  if (!info.is_object() || !info.contains("role") ||
      !((info["role"] == "desktop" && expected != HostRole::Standalone) ||
        (info["role"] == "standalone" && expected != HostRole::Desktop)))
    return unknown + "missing or unexpected Host role";
  if (!info.contains("release") || !info["release"].is_string())
    return unknown + "missing or malformed release";
  const auto &release = info["release"].get_ref<const std::string &>();
  static const std::regex releaseFormat(
      R"([0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?)");
  if (release.size() > 128 || !std::regex_match(release, releaseFormat))
    return unknown + "malformed release";
  if (!info.contains("protocol") || !info["protocol"].is_string())
    return unknown + "missing or malformed protocol field";
  const auto &protocol = info["protocol"].get_ref<const std::string &>();
  if (!parseProtocolVersion(protocol)) return unknown + "malformed protocol field";
  return hostVersionError(protocol);
}
} // namespace frameviz::detail
