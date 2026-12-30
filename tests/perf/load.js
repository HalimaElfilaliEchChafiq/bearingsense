// k6 run tests/perf/load.js : twenty operators read the console for half a minute.
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.BASE_URL || 'http://localhost:8380';

export const options = {
  scenarios: {
    operators: { executor: 'constant-vus', vus: 20, duration: '30s' },
  },
  thresholds: {
    http_req_failed: ['rate==0'],
    'http_req_duration{name:fleet}': ['p(95)<100'],
    'http_req_duration{name:bearing}': ['p(95)<200'],
    'http_req_duration{name:explain}': ['p(95)<200'],
  },
  summaryTrendStats: ['med', 'p(95)', 'p(99)'],
};

export default function () {
  const fleet = http.get(`${BASE}/api/fleet`, { tags: { name: 'fleet' } });
  check(fleet, { 'fleet answers': (r) => r.status === 200 });
  const rows = fleet.json('bearings');
  const id = rows[Math.floor(Math.random() * rows.length)].bearing_id;
  const bearing = http.get(`${BASE}/api/bearings/${id}`, { tags: { name: 'bearing' } });
  check(bearing, { 'bearing answers': (r) => r.status === 200 });
  const answer = http.post(
    `${BASE}/api/bearings/${id}/explain`,
    JSON.stringify({ window: 50, question: 'What should I do next?' }),
    { headers: { 'content-type': 'application/json' }, tags: { name: 'explain' } },
  );
  check(answer, { 'assistant answers': (r) => r.status === 200 });
  sleep(0.5);
}
