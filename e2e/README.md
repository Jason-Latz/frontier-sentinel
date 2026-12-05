# e2e: live dashboard checks

Playwright tests for the live map (`/`) and the results page (`/results_page/`).

| Test | Pass condition | Number saved to `results/metrics.json` |
|---|---|---|
| Console errors | no console error, page error, failed request or HTTP 4xx/5xx | the error list |
| First paint | median first contentful paint under 3 s (3 loads each page) | first paint, FCP, DOMContentLoaded, load |
| Record to map | every POST /records shows on the map within 1 s (5 samples) | POST response, SSE event, DOM update, painted frame |
| Frame rate | mean above 30 fps during the new-case pulse and replay playback | fps, p95 and max frame time, long frames |
| Case panel | clicking the new case opens the inspector with struck draft words and highlighted corrections | struck and highlighted words |
| Layout 1440 and 1280 | no horizontal overflow, map fills the width, no HUD card off screen or overlapping | overflow and HUD boxes |

```bash
cd e2e
npm ci && npx playwright install chromium
npx playwright test                                    # live URL
E2E_BASE_URL=http://localhost:8000 npx playwright test # local server
```

Env: `E2E_BASE_URL`, `SENTINEL_API_KEY` (sent as `X-API-Key` if the server needs it), `E2E_METRICS`, `E2E_SHOTS`,
`E2E_SKIP_RESET`. Timings are measured inside the page with `performance.now()`: the test POSTs from the page,
timestamps the SSE `record` event, waits for the case count to change, then waits one more animation frame.
Headless Chromium renders in software with no GPU, so frame rates are a lower bound for a laptop.
