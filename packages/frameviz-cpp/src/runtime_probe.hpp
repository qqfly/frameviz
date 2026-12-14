// Copyright (c) 2026 qqfly. SPDX-License-Identifier: MIT
#pragma once

#include <string>

namespace frameviz::detail {

enum class HostRole { Desktop, Standalone, Either };

// Empty on success. Never derive a protocol from a packaging version.
std::string probeHost(const std::string &executable, HostRole expected);

} // namespace frameviz::detail
