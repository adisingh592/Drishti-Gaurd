#include "ingest/ring_buffer.hpp"

#include <atomic>
#include <chrono>
#include <thread>
#include <vector>

#include <gtest/gtest.h>

using ingest::RingBuffer;

TEST(RingBufferTest, PushAndPopPreservesOrderWhenNotFull) {
  RingBuffer<int> buffer(4);
  buffer.push(1);
  buffer.push(2);
  buffer.push(3);

  EXPECT_EQ(buffer.pop(), 1);
  EXPECT_EQ(buffer.pop(), 2);
  EXPECT_EQ(buffer.pop(), 3);
  EXPECT_EQ(buffer.dropped(), 0u);
}

TEST(RingBufferTest, DropsOldestWhenFull) {
  RingBuffer<int> buffer(2);
  buffer.push(1);
  buffer.push(2);
  buffer.push(3);  // buffer was {1, 2}; this drops 1, leaving {2, 3}

  EXPECT_EQ(buffer.dropped(), 1u);
  EXPECT_EQ(buffer.pop(), 2);
  EXPECT_EQ(buffer.pop(), 3);
}

TEST(RingBufferTest, PopBlocksUntilPush) {
  RingBuffer<int> buffer(4);
  std::optional<int> result;

  std::thread consumer([&] { result = buffer.pop(); });
  std::this_thread::sleep_for(std::chrono::milliseconds(50));
  buffer.push(42);
  consumer.join();

  ASSERT_TRUE(result.has_value());
  EXPECT_EQ(*result, 42);
}

TEST(RingBufferTest, StopUnblocksWaitingConsumerWithNullopt) {
  RingBuffer<int> buffer(4);
  std::optional<int> result = 123;  // sentinel so we can tell it was overwritten

  std::thread consumer([&] { result = buffer.pop(); });
  std::this_thread::sleep_for(std::chrono::milliseconds(50));
  buffer.stop();
  consumer.join();

  EXPECT_FALSE(result.has_value());
}

// Many producers push concurrently while one consumer drains, then we check
// that every pushed item was accounted for exactly once: either consumed or
// counted as a drop, with no item lost or double-counted by a data race.
TEST(RingBufferTest, ConcurrentProducersAndConsumerAccountForEveryItem) {
  constexpr int kProducers = 8;
  constexpr int kItemsPerProducer = 2000;
  constexpr std::size_t kCapacity = 16;

  RingBuffer<int> buffer(kCapacity);
  std::atomic<long> consumed_count{0};

  std::thread consumer([&] {
    while (true) {
      auto item = buffer.pop();
      if (!item.has_value()) {
        break;
      }
      ++consumed_count;
    }
  });

  std::vector<std::thread> producers;
  producers.reserve(kProducers);
  for (int p = 0; p < kProducers; ++p) {
    producers.emplace_back([&, p] {
      for (int i = 0; i < kItemsPerProducer; ++i) {
        buffer.push(p * kItemsPerProducer + i);
      }
    });
  }
  for (auto& t : producers) {
    t.join();
  }
  buffer.stop();
  consumer.join();

  constexpr long kTotalPushed = static_cast<long>(kProducers) * kItemsPerProducer;
  EXPECT_EQ(consumed_count + static_cast<long>(buffer.dropped()), kTotalPushed);
}
