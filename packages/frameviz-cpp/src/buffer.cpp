/**
 * @file buffer.cpp
 * @brief Buffer upload utilities for FrameViz C++ SDK
 *
 * Maintainer: qqfly
 * @date 2026-01-25
 * @bug No known bugs
 *
 * @copyright Copyright © 2026 qqfly. SPDX-License-Identifier: MIT
 */

#include "frameviz/viz.hpp"

#include <cstring>
#include <atomic>
#include <stdexcept>
#include <vector>

namespace frameviz {

BufferRef Viz::uploadBuffer(const void *data, size_t size_bytes,
                            const std::string &dtype,
                            const std::vector<int> &shape,
                            std::vector<std::string> *pending) {
  // Create buffer
  json create_args = {
      {"size_bytes", size_bytes}, {"dtype", dtype}, {"shape", shape}};

  static std::atomic<uint64_t> sequence{0};
  create_args["upload_id"] = std::to_string(++sequence);
  std::string buffer_id;
  try {
    buffer_id = m_client->sendCommand("create_buffer", create_args).at("buffer_id").get<std::string>();
  } catch (...) {
    try {
      m_client->sendCommand("abandon_upload", {{"upload_id", create_args.at("upload_id")}});
    } catch (const std::exception &) {}
    throw;
  }

  // Upload in chunks (16MB per chunk)
  const size_t CHUNK_SIZE = 16 * 1024 * 1024;
  const uint8_t *data_ptr = static_cast<const uint8_t *>(data);

  try {
    if (pending) pending->push_back(buffer_id);
    for (size_t offset = 0; offset < size_bytes; offset += CHUNK_SIZE) {
      size_t chunk_bytes = std::min(CHUNK_SIZE, size_bytes - offset);

      std::vector<uint8_t> chunk_data(data_ptr + offset,
                                      data_ptr + offset + chunk_bytes);

      json upload_args = {{"buffer_id", buffer_id},
                          {"offset_bytes", offset},
                          {"chunk_bytes", chunk_bytes}};

      m_client->sendCommandWithBinary("upload_buffer_chunk", upload_args,
                                      chunk_data);
    }
  } catch (...) {
    try {
      m_client->sendCommand("free_buffer", {{"buffer_id", buffer_id}});
    } catch (const std::exception &) {
    }
    throw;
  }

  return BufferRef{buffer_id, dtype, shape};
}

} // namespace frameviz
