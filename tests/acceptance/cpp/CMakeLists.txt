cmake_minimum_required(VERSION 3.16)
project(frameviz_installed_consumer LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/../../../version.json" project_version)
string(REGEX MATCH "\"release_version\"[ \t]*:[ \t]*\"([0-9]+\\.[0-9]+\\.[0-9]+)" release "${project_version}")
find_package(frameviz "${CMAKE_MATCH_1}" EXACT CONFIG REQUIRED)
get_target_property(features frameviz::frameviz-cpp INTERFACE_COMPILE_FEATURES)
if(NOT "cxx_std_17" IN_LIST features)
    message(FATAL_ERROR "The installed FrameViz target must propagate its C++17 requirement")
endif()
add_executable(consumer main.cpp)
target_link_libraries(consumer PRIVATE frameviz::frameviz-cpp)

add_executable(asset_harness asset_harness.cpp ../../../examples/apps/urdf_robot/cpp/src/asset_server.cpp)
target_include_directories(asset_harness PRIVATE ../../../examples/apps/urdf_robot/cpp/include)

add_executable(find_host find_host.cpp)
target_link_libraries(find_host PRIVATE frameviz::frameviz-cpp)

add_executable(version_connect version_connect.cpp)
target_link_libraries(version_connect PRIVATE frameviz::frameviz-cpp)

add_executable(present_view present_view.cpp)
target_link_libraries(present_view PRIVATE frameviz::frameviz-cpp)

add_executable(scene_tree scene_tree.cpp)
target_link_libraries(scene_tree PRIVATE frameviz::frameviz-cpp)

add_executable(widgets_and_queries widgets_and_queries.cpp)
target_link_libraries(widgets_and_queries PRIVATE frameviz::frameviz-cpp)

add_executable(capture capture.cpp)
target_link_libraries(capture PRIVATE frameviz::cpp)

add_executable(camera_mount camera_mount.cpp)
target_link_libraries(camera_mount PRIVATE frameviz::cpp)

add_executable(tauri_control tauri_control.cpp)
target_link_libraries(tauri_control PRIVATE frameviz::cpp)

add_executable(inspect inspect.cpp)
target_link_libraries(inspect PRIVATE frameviz::cpp)
