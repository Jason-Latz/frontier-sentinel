# Frontier Sentinel: 3-minute live demo

**Before sharing:** Rehearse offstage using only the synthetic case below. The smoke checker resets the shared demo map; don't run it while anyone is presenting or preparing that map.

1. From the repo root, run `python demo/check.py` early enough for two cloud calls, which may take up to four minutes each. All green means the APIs worked and the map was reset, not that the iPhone or browser UI was tested. `python demo/check.py --dry-run` uses localhost only. If the gate goes red, use the recovery table below.
2. On the iPhone, open Sentinel > **Settings**. Turn **Built-in mock server** and **Simulate no signal** off. Turn **Answer on this phone without signal** on and wait for **Ready** under **On-device model**. Allow microphone and speech recognition during rehearsal, verify **Waiting to send** and **Records waiting** both show zero, and set **Village** to `Meliandou`. Verify the URLs below.
3. Just before the slot, run `python demo/check.py --seed-only`. It resets, then leaves the map exactly one linked case short of an alert. If `POST /demo/seed` isn't deployed, it posts synthetic cases to `/records` instead. Check that the seed output includes Meliandou (shown as Méliandou on the live map). The full checker uses Meliandou (`SEED_VILLAGE`) for offline sync, even if another village appears first in the seed output. Open the Dashboard in **Live**, check for **Watching linked cases** at four cases, and open **Speech results** in a second tab. Keep a recording of a successful rehearsal and screenshots of the alert and results ready locally. Don't redeploy during the demo.

| Surface | URL |
| --- | --- |
| Assistant server | https://jason-latz--frontier-sentinel-assistant.us-east.modal.run |
| Dashboard | https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run |
| Speech results | https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run/results_page/ |

## On stage

| Time | Click path and cue |
| --- | --- |
| **0:00–0:20** | Show **Live** on the map and point to the watch banner. “Four synthetic cases are linked. A fifth will trigger a district alert.” Switch to the mirrored iPhone. Tap **New case** (top left), swipe down from the top right into Control Center, turn **Airplane Mode** on, and confirm Wi-Fi is also off. Close Control Center. |
| **0:20–0:45** | Tap **Tap to talk** once, read the line below, and tap again to stop. Leave Sentinel foregrounded. |
| **0:45–1:05** | Show the on-phone response and scroll to **Review**. Point out “unable to drink” and the negative rapid test. Keep airplane mode on until **Queued** appears. |
| **1:05–2:00** | Open Control Center again and turn **Airplane Mode** off; restore Wi-Fi if there is no usable cellular link. Return to Sentinel and **don't tap Send**. Show **Sending**, then switch to the laptop's **Live** map while the server processes the audio. The phone shows **Sent** once the upload succeeds. Point to the new case and the red **Cluster alert**. Open the new case if its panel is not already open; point out **Whisper heard** and **Sentinel** if both transcripts appear. |
| **2:00–2:40** | Click **Speech results**, or switch to the pre-opened tab. Show the medical-word recall comparison and say these are held-out speech clips. |
| **2:40–3:00** | Recap: “On-device guidance without coverage; on reconnect, linked case reports can surface an unusual cluster for a public health worker to investigate.” Stop screen share. Reset offstage. |

Read exactly: “I'm in Meliandou. A two-year-old girl has had a fever for three days. She's vomiting, she has bleeding gums, and she cannot drink. Her malaria rapid test was negative.”

## Recover without losing the slot

| If… | Do this |
| --- | --- |
| **Preflight** reset, seed, or map is red | Don't present an already-alerting or unseeded map as live. Check that the live Dashboard is reachable and the seed command ends green. If it remains unavailable, use the recorded run or the map's **Replay** mode and label it as synthetic replay. |
| **No local answer / no Queued** | Check microphone permission, model readiness, and that both airplane mode is on and Wi-Fi is off. If it doesn't recover immediately, show the recorded offline beat. Don't claim an on-device answer if only a recording was queued. |
| **Still Queued or Sending after reconnect** | Check signal, **Simulate no signal** off, and the configured URLs. If the upload hasn't started or failed, use **Settings > Sync records now** (or **Send queued now** for a queued recording) only as a manual fallback. At 2:00, stop waiting, show the recorded map/alert beat, and move to results. Don't submit another case while the first may still be syncing. |
| **Sent but no point/alert** | Check the **Live** feed and refresh the map once. Open `/state` to distinguish an absent record or alert from a stale browser. If there's no red alert, show the recorded alert and label it as a rehearsal. Don't seed or reset in front of judges. |
| **Point/alert, but no draft** | Show the alert and record. The phone can fall back to sending the raw record; the assistant can also omit the draft when it exactly matches the correction. Don't claim a comparison for this case; show the recorded comparison if needed. |
| **Results page unavailable** | Use the saved results screenshot and call it a saved view. |

## Reset and re-stage

After the show, let pending synthetic uploads finish before resetting; a timed-out request may still forward a late record. Recheck `/state` for an empty `records` array and `alert.level: "quiet"`.

```sh
DASHBOARD=https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run
# If dashboard writes require an API key, export SENTINEL_API_KEY securely first.
if [ -n "${SENTINEL_API_KEY:-}" ]; then
  curl --fail-with-body -sS -X POST -H "X-API-Key: $SENTINEL_API_KEY" "$DASHBOARD/reset"
else
  curl --fail-with-body -sS -X POST "$DASHBOARD/reset"
fi && curl --fail-with-body -sS "$DASHBOARD/state"
```

To reset and leave the next rehearsal one case short:

```sh
python demo/check.py --seed-only
```

The checker exits nonzero on a red step, including cleanup failure. It waits up to 10 seconds for each record to appear in `/state` after `/consult` responds and allows 240 seconds per consult request by default. Override with `--map-timeout SECONDS` or `--consult-timeout SECONDS` if needed.
