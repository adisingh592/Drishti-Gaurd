# Builder: full toolchain, builds redis-plus-plus from source (Ubuntu has no
# apt package for it) and then ingest-cpp itself.
FROM ubuntu:24.04 AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake pkg-config git ca-certificates \
    libopencv-dev libhiredis-dev nlohmann-json3-dev \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 --branch 1.3.13 https://github.com/sewenew/redis-plus-plus.git /tmp/redis-plus-plus \
    # redis-plus-plus 1.3.13's own CMakeLists.txt declares a minimum CMake
    # version too old for modern CMake, which has dropped that compatibility.
    && cmake -S /tmp/redis-plus-plus -B /tmp/redis-plus-plus/build -DCMAKE_BUILD_TYPE=Release -DREDIS_PLUS_PLUS_BUILD_TEST=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    && cmake --build /tmp/redis-plus-plus/build -j"$(nproc)" \
    && cmake --install /tmp/redis-plus-plus/build \
    && ldconfig \
    && rm -rf /tmp/redis-plus-plus

WORKDIR /src
COPY . .
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DINGEST_BUILD_TESTS=OFF \
    && cmake --build build -j"$(nproc)"

# Runtime: pulling in the -dev packages (rather than guessing exact
# versioned runtime-lib package names, which drift across Ubuntu point
# releases) is a bigger image but reliably resolves the .so files we need.
FROM ubuntu:24.04

# procps provides pgrep, used by the compose healthcheck below to confirm
# the process is still alive (this service has no HTTP port to probe).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libopencv-dev libhiredis-dev procps \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/libredis++.so* /usr/local/lib/
RUN ldconfig

COPY --from=builder /src/build/ingest_cpp /usr/local/bin/ingest_cpp
COPY config/cameras.example.json /etc/drishti/cameras.json

ENTRYPOINT ["/usr/local/bin/ingest_cpp"]
CMD ["/etc/drishti/cameras.json"]
