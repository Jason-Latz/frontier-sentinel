# e2e STATUS

Gate: `cd e2e && npm ci && npx playwright install chromium && npx playwright test`

Playwright suite against the live dashboard (default) or any server via `E2E_BASE_URL`. Writes measured numbers to
`e2e/results/metrics.json` and screenshots to `e2e/screenshots/`. Calls `POST /reset` when the run ends (set
`E2E_SKIP_RESET=1` to keep records). Synthetic records only, `reporter_id` is `e2e-test`.

Note: specs are TypeScript (CommonJS) on purpose. With Node 24, Playwright 1.49 hangs silently while loading `.mjs`
specs in an ESM package.
