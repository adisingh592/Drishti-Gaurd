#pragma once

#include <cstdint>
#include <string>

#include <opencv2/core.hpp>

namespace ingest {

// A raw captured frame, tagged with the metadata the "frames" stream
// contract needs. Resize + JPEG encoding happen later, in the publisher —
// this is what the capture thread hands off.
struct Frame {
  std::string camera_id;
  std::uint64_t frame_id;
  std::int64_t captured_at_ms;
  cv::Mat image;
};

}  // namespace ingest
