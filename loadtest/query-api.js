// Load test for events-service's read API: ramps virtual users up against
// GET /api/events, reports p50/p95/p99 latency and the error rate.
//
// Run against the live stack (docker compose up first):
//   docker run --rm -i --network host -e BASE_URL=http://localhost:8081 \
//     -v "$PWD/loadtest:/scripts" grafana/k6 run /scripts/query-api.js
//
// Override MAX_VUS to change the ramp target, e.g. -e MAX_VUS=50.

import http from 'k6/http';
import { check } from 'k6';
import { Rate } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8081';
const MAX_VUS = Number(__ENV.MAX_VUS || 20);

const errorRate = new Rate('errors');

export const options = {
  scenarios: {
    ramping: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '20s', target: MAX_VUS },
        { duration: '40s', target: MAX_VUS },
        { duration: '10s', target: 0 },
      ],
    },
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(50)', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  const res = http.get(`${BASE_URL}/api/events?limit=20`);
  const ok = check(res, { 'status is 200': (r) => r.status === 200 });
  errorRate.add(!ok);
}
