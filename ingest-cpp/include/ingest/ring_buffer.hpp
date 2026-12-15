#pragma once

#include <condition_variable>
#include <cstddef>
#include <deque>
#include <mutex>
#include <optional>
#include <utility>

namespace ingest {

// A bounded, thread-safe queue shared between one capture thread (producer)
// and one or more publisher threads (consumer) for a single camera.
//
// Backpressure policy: when push() finds the buffer already at capacity, it
// drops the OLDEST item rather than rejecting the new one or blocking the
// capture thread. A surveillance frame that is a few seconds stale is worth
// less than a fresh one, and a blocked capture thread would stall
// cv::VideoCapture's internal buffering and desync playback — so the capture
// side must never wait on the publisher being slow.
template <typename T>
class RingBuffer {
 public:
  explicit RingBuffer(std::size_t capacity) : capacity_(capacity) {}

  void push(T item) {
    {
      std::lock_guard<std::mutex> lock(mutex_);
      if (items_.size() >= capacity_) {
        items_.pop_front();
        ++dropped_;
      }
      items_.push_back(std::move(item));
    }
    not_empty_.notify_one();
  }

  // Blocks until an item is available or stop() is called with nothing left
  // to drain, in which case it returns std::nullopt.
  std::optional<T> pop() {
    std::unique_lock<std::mutex> lock(mutex_);
    not_empty_.wait(lock, [this] { return !items_.empty() || stopped_; });
    if (items_.empty()) {
      return std::nullopt;
    }
    T item = std::move(items_.front());
    items_.pop_front();
    return item;
  }

  // Unblocks any waiting pop() once the buffer drains, for clean shutdown.
  void stop() {
    {
      std::lock_guard<std::mutex> lock(mutex_);
      stopped_ = true;
    }
    not_empty_.notify_all();
  }

  std::size_t size() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return items_.size();
  }

  std::size_t dropped() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return dropped_;
  }

 private:
  mutable std::mutex mutex_;
  std::condition_variable not_empty_;
  std::deque<T> items_;
  std::size_t capacity_;
  std::size_t dropped_ = 0;
  bool stopped_ = false;
};

}  // namespace ingest
