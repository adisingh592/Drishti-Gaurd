#pragma once

#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace ingest {

// Seam around the Redis client, mirroring what VideoSource does for
// cv::VideoCapture: lets FramePublisher's field-building, resize and
// MAXLEN/stream-name plumbing be unit-tested without a real Redis server.
class StreamSink {
 public:
  virtual ~StreamSink() = default;
  virtual void xadd(const std::string& stream, long long maxlen,
                     const std::vector<std::pair<std::string, std::string>>& fields) = 0;
};

// Real implementation, backed by redis-plus-plus. Its header is kept out of
// this one (pimpl) since it's heavy and nothing that only talks to the
// StreamSink interface needs it.
class RedisStreamSink : public StreamSink {
 public:
  explicit RedisStreamSink(const std::string& redis_url);
  ~RedisStreamSink() override;

  void xadd(const std::string& stream, long long maxlen,
            const std::vector<std::pair<std::string, std::string>>& fields) override;

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};

}  // namespace ingest
