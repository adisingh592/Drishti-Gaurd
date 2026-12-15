#pragma once

#include <cstdint>
#include <mutex>
#include <string>

#include "ingest/frame.hpp"
#include "ingest/ring_buffer.hpp"
#include "ingest/stream_sink.hpp"

namespace ingest {

struct PublisherStats {
  std::uint64_t frames_published = 0;
  std::uint64_t encode_failures = 0;
};

// Pulls frames off one camera's ring buffer, resizes + JPEG-encodes them,
// and XADDs them to the "frames" stream using the exact field set
// docs/stream_contract.md defines — so inference-worker needs no changes
// regardless of whether this or the temporary Python reader produced them.
//
// Meant to run on its own thread, one per camera, paired with that camera's
// CameraCapture. The reason capture and publish are separate threads rather
// than one loop: a slow JPEG encode or a stalled Redis write must never
// block grabbing the next frame — RingBuffer::push already handles that by
// dropping the oldest buffered frame instead of blocking the capture thread.
class FramePublisher {
 public:
  FramePublisher(RingBuffer<Frame>& buffer, StreamSink& sink, std::string stream_name, long long maxlen,
                 int jpeg_quality, int resize_width);

  // Pops frames until the buffer is stopped and fully drained, then returns.
  // Call RingBuffer::stop() on the paired buffer to make this return.
  void run();

  PublisherStats stats() const;

 private:
  void publish_one(Frame frame);
  void record_published();
  void record_encode_failure();

  RingBuffer<Frame>& buffer_;
  StreamSink& sink_;
  std::string stream_name_;
  long long maxlen_;
  int jpeg_quality_;
  int resize_width_;

  mutable std::mutex stats_mutex_;
  PublisherStats stats_;
};

}  // namespace ingest
