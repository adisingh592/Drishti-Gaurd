cmake_minimum_required(VERSION 3.16)
project(ingest_cpp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Threads REQUIRED)
find_package(nlohmann_json REQUIRED)
find_package(OpenCV REQUIRED COMPONENTS core videoio imgcodecs imgproc)
find_package(PkgConfig REQUIRED)
pkg_check_modules(HIREDIS REQUIRED hiredis)

# redis-plus-plus ships a CMake package config, but its ConfigVersion.cmake
# breaks when found via Ubuntu's capitalized "HiredisConfig.cmake" (its own
# find_dependency(hiredis) call expects lowercase). Simpler to just find the
# library and headers directly than fight that upstream mismatch.
find_library(REDIS_PLUS_PLUS_LIBRARY redis++ REQUIRED)
find_path(REDIS_PLUS_PLUS_INCLUDE_DIR sw/redis++/redis++.h REQUIRED)

# Everything under include/ plus the compiled sources, shared by the real
# binary (added below) and the tests.
add_library(ingest_core STATIC
  src/config.cpp
  src/video_source.cpp
  src/camera_capture.cpp
  src/stream_sink.cpp
  src/publisher.cpp
)
target_include_directories(ingest_core PUBLIC
  ${CMAKE_CURRENT_SOURCE_DIR}/include ${REDIS_PLUS_PLUS_INCLUDE_DIR})
target_link_libraries(ingest_core PUBLIC
  nlohmann_json::nlohmann_json ${OpenCV_LIBS} Threads::Threads
  ${REDIS_PLUS_PLUS_LIBRARY} ${HIREDIS_LIBRARIES})

add_executable(ingest_cpp src/main.cpp)
target_link_libraries(ingest_cpp PRIVATE ingest_core)

enable_testing()

option(INGEST_BUILD_TESTS "Build ingest-cpp unit tests" ON)
if(INGEST_BUILD_TESTS)
  find_package(GTest REQUIRED)
  include(GoogleTest)

  add_executable(ring_buffer_test tests/ring_buffer_test.cpp)
  target_link_libraries(ring_buffer_test
    PRIVATE ingest_core GTest::gtest GTest::gtest_main Threads::Threads)
  gtest_discover_tests(ring_buffer_test)

  add_executable(config_test tests/config_test.cpp)
  target_link_libraries(config_test
    PRIVATE ingest_core GTest::gtest GTest::gtest_main Threads::Threads)
  gtest_discover_tests(config_test)

  add_executable(camera_capture_test tests/camera_capture_test.cpp)
  target_link_libraries(camera_capture_test
    PRIVATE ingest_core GTest::gtest GTest::gtest_main Threads::Threads)
  gtest_discover_tests(camera_capture_test)

  add_executable(video_source_test tests/video_source_test.cpp)
  target_link_libraries(video_source_test
    PRIVATE ingest_core GTest::gtest GTest::gtest_main Threads::Threads)
  target_compile_definitions(video_source_test
    PRIVATE SAMPLE_VIDEO_PATH="${CMAKE_CURRENT_SOURCE_DIR}/../benchmarks/sample_video.mp4")
  gtest_discover_tests(video_source_test)

  add_executable(publisher_test tests/publisher_test.cpp)
  target_link_libraries(publisher_test
    PRIVATE ingest_core GTest::gtest GTest::gtest_main Threads::Threads)
  gtest_discover_tests(publisher_test)
endif()
