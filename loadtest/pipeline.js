// Load test for the full pipeline's end-to-end alert latency: connects to
// events-service's STOMP/WebSocket endpoint, subscribes to /topic/alerts,
// and for every alert that arrives, measures (now - capturedAt) — the time
// from when ingest-cpp captured the frame to when this client received the
// resulting alert over the WebSocket.
//
// This script only measures latency; it does not generate camera traffic.
// Run it while run_pipeline_sweep.sh (or your own N-camera ingest-cpp config)
// is publishing frames, e.g.:
//   docker run --rm -i --network host -e DURATION_S=30 \
//     -v "$PWD/loadtest:/scripts" grafana/k6 run /scripts/pipeline.js

import ws from 'k6/ws';
import { check } from 'k6';
import { Trend, Counter } from 'k6/metrics';

const WS_URL = __ENV.WS_URL || 'ws://localhost:8081/ws';
const DURATION_S = Number(__ENV.DURATION_S || 30);

const alertLatency = new Trend('alert_latency_ms', true);
const alertsReceived = new Counter('alerts_received');

export const options = {
  vus: 1,
  iterations: 1,
  summaryTrendStats: ['avg', 'min', 'med', 'p(50)', 'p(95)', 'p(99)', 'max'],
};

// STOMP frames are "COMMAND\nheader:value\n\nBODY\0" — built by hand here
// since k6's ws module only speaks raw WebSocket frames, not STOMP.
function stompFrame(command, headers, body = '') {
  const headerLines = Object.entries(headers)
    .map(([k, v]) => `${k}:${v}`)
    .join('\n');
  return `${command}\n${headerLines}\n\n${body}\0`;
}

export default function () {
  const res = ws.connect(WS_URL, {}, (socket) => {
    socket.on('open', () => {
      socket.send(stompFrame('CONNECT', { 'accept-version': '1.2', host: 'drishti' }));
    });

    socket.on('message', (data) => {
      if (data.startsWith('CONNECTED')) {
        socket.send(stompFrame('SUBSCRIBE', { id: 'sub-0', destination: '/topic/alerts' }));
        return;
      }
      if (data.startsWith('MESSAGE')) {
        const body = data.slice(data.indexOf('\n\n') + 2).replace(/\0$/, '');
        try {
          const event = JSON.parse(body);
          const latencyMs = Date.now() - new Date(event.capturedAt).getTime();
          alertLatency.add(latencyMs);
          alertsReceived.add(1);
        } catch {
          // Not a detection payload (or malformed) — ignore.
        }
      }
    });

    socket.setTimeout(() => socket.close(), DURATION_S * 1000);
  });

  check(res, { 'websocket connected': (r) => r && r.status === 101 });
}
