"""Smoke-test the synthetic Frontier Sentinel demo. Live mode resets the shared demo map."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


DASHBOARD = "https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run"
ASSISTANT = "https://jason-latz--frontier-sentinel-assistant.us-east.modal.run"
AUDIO = Path(__file__).resolve().parents[1] / "app-ios/FrontierSentinel/Resources/synthetic_field_report.m4a"
SEED_VILLAGE = "Meliandou"
ONLINE_VILLAGE = "Gueckedou"


class CheckFailed(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


def synthetic_record(village, model_id):
    rid = str(uuid4())
    return {
        "record_id": rid,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reporter_id": "demo-synthetic",
        "village": {"name": village},
        "patient": {"ref": f"demo-{rid}", "age_years": 2, "sex": "F", "household_ref": f"demo-hh-{rid}"},
        "symptoms": ["fever", "vomiting", "bleeding gums"],
        "danger_signs": ["unable to drink"],
        "rdt_malaria": "negative",
        "signals": ["out_of_protocol", "fever_rdt_negative_with_danger_sign"],
        "outcome": "referred",
        "model_id": model_id,
    }


def call(base, path, *, timeout=15, method="GET", body=None, headers=None):
    request = Request(base + path, method=method, data=body, headers=headers or {})
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except OSError as exc:
        if isinstance(exc, HTTPError):
            exc.close()
        raise CheckFailed(f"{method} {base}{path}: {exc}") from exc


class Demo:
    def __init__(self, dashboard, assistant, map_timeout, consult_timeout, key=None):
        self.dashboard = dashboard
        self.assistant = assistant
        self.map_timeout = map_timeout
        self.consult_timeout = consult_timeout
        self.write_headers = {"X-API-Key": key} if key else {}

    def state(self, timeout=15):
        return json.loads(call(self.dashboard, "/state", timeout=timeout))

    def reset(self):
        call(self.dashboard, "/reset", method="POST", headers=self.write_headers)
        state = self.state()
        require(not state["records"] and state["alert"]["level"] == "quiet",
                "POST /reset did not leave /state empty and quiet")
        return "map empty; alert quiet"

    def seed(self):
        try:
            call(self.dashboard, "/demo/seed", method="POST", headers=self.write_headers)
            source = "POST /demo/seed"
        except CheckFailed as exc:
            if not isinstance(exc.__cause__, HTTPError) or exc.__cause__.code not in (404, 405):
                raise
            source = f"POST /demo/seed HTTP {exc.__cause__.code}; used POST /records"
            threshold = self.state()["alert"]["settings"]["alert_size"]
            for _ in range(threshold - 1):
                row = synthetic_record(SEED_VILLAGE, "synthetic-demo-seed")
                call(self.dashboard, "/records", method="POST", body=json.dumps(row).encode(),
                     headers={**self.write_headers, "Content-Type": "application/json"})

        state = self.state()
        alert = state["alert"]
        threshold = alert["settings"]["alert_size"]
        clusters = alert["clusters"]
        require(alert["level"] == "watch" and len(clusters) == 1
                and clusters[0]["size"] == len(state["records"]) == threshold - 1,
                "seed did not produce exactly one watch cluster one case short of alert")
        cluster = clusters[0]
        require(bool(cluster["villages"]), "seed cluster has no resolved village")
        self.cluster = cluster
        self.threshold = threshold
        return f"{source}; {cluster['size']}/{threshold} linked cases in {', '.join(cluster['villages'])}; watch"

    def consult(self, *, record=None):
        boundary = uuid4().hex
        body = bytearray()

        def part(name, content, extra=""):
            body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"{extra}\r\n\r\n'.encode())
            body.extend(content)
            body.extend(b"\r\n")

        if record is None:
            # The online smoke case must not tip the seed cluster before the offline replay.
            village = (SEED_VILLAGE if {ONLINE_VILLAGE, "Guéckédou"}.intersection(self.cluster["villages"])
                       else ONLINE_VILLAGE)
            part("village", village.encode())
            part("reporter_id", b"demo-synthetic")
        else:
            part("record", json.dumps(record).encode())
        part("audio", AUDIO.read_bytes(), f'; filename="{AUDIO.name}"\r\nContent-Type: audio/mp4')
        body.extend(f"--{boundary}--\r\n".encode())
        raw = call(self.assistant, "/consult", method="POST", body=bytes(body), timeout=self.consult_timeout,
                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        response = json.loads(raw)
        require(not response.get("error"), f"POST /consult: {response.get('error')}")
        corrected = response.get("record")
        require(isinstance(corrected, dict) and corrected.get("record_id") and response.get("transcript"),
                "POST /consult returned no usable record or transcript")
        if record is not None:
            require(corrected["record_id"] == record["record_id"], "offline sync changed the phone record_id")
        return corrected

    def wait_for_record(self, rid):
        deadline = time.monotonic() + self.map_timeout
        while (remaining := deadline - time.monotonic()) > 0:
            state = self.state(timeout=min(remaining, 15))
            if time.monotonic() >= deadline:
                break
            for record in state["records"]:
                if record["record_id"] == rid:
                    village = record.get("village") or {}
                    require(all(isinstance(village.get(k), (int, float)) for k in ("lat", "lon")),
                            f"record {rid} reached /state but has no map coordinates")
                    return record, state["alert"]
            time.sleep(max(0, min(0.5, deadline - time.monotonic())))
        raise CheckFailed(f"record {rid} not in /state within {self.map_timeout:g}s")

    def prove_online(self, rid):
        _, alert = self.wait_for_record(rid)
        require(alert["level"] == "watch" and set(alert["clusters"][0]["record_ids"])
                == set(self.cluster["record_ids"]), "online case changed the watch cluster before offline sync")
        return f"{rid} in /state; seed cluster still on watch"

    def prove_draft(self, corrected, record):
        draft = corrected.get("transcript_draft")
        require(isinstance(draft, str) and draft.strip() and draft != corrected.get("transcript"),
                "offline /consult response missing a distinct transcript_draft")
        require(record.get("transcript_draft") == draft[:400],
                "offline record in /state missing the /consult transcript_draft")
        return "distinct draft in /consult and /state"

    def prove_alert(self, rid, alert):
        expected = {*self.cluster["record_ids"], rid}
        require(alert["level"] == "alert" and any(
            c["level"] == "alert" and set(c["record_ids"]) == expected
            and (c.get("fired") or {}).get("fired_at_record") == rid for c in alert["clusters"]
        ), "offline case did not fire the seeded cluster alert in /state")
        return f"offline case fired {len(expected)}/{self.threshold} alert"

    def results(self):
        require(bool(call(self.dashboard, "/results_page/")), "results page is empty")
        return "/results_page/ responded"


def step(label, action):
    start = time.monotonic()
    try:
        detail = action()
    except (CheckFailed, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"🔴 {label} ({time.monotonic() - start:.2f}s): {exc}", flush=True)
        return False
    message = f": {detail}" if isinstance(detail, str) else ""
    if isinstance(detail, dict):
        message = f": record {detail['record_id']}"
    elif isinstance(detail, tuple):
        message = f": record {detail[0]['record_id']} in /state"
    print(f"🟢 {label} ({time.monotonic() - start:.2f}s){message}", flush=True)
    return detail


def run(demo, *, seed_only=False):
    keep_seed = False
    cleaned = False
    ok = False
    try:
        if step("Reset map", demo.reset) and step("Seed one case short", demo.seed):
            if seed_only:
                keep_seed = ok = True
            elif online := step("Send bundled report to /consult", demo.consult):
                if step("Confirm live case on map", lambda: demo.prove_online(online["record_id"])):
                    villages = demo.cluster["villages"]
                    village = SEED_VILLAGE if {SEED_VILLAGE, "Méliandou"}.intersection(villages) else villages[0]
                    phone_record = synthetic_record(village, "medgemma-2-e4b-ondevice")
                    if offline := step("Sync offline record + audio to /consult", lambda: demo.consult(record=phone_record)):
                        landed = step("Confirm synced case on map", lambda: demo.wait_for_record(offline["record_id"]))
                        draft_ok = alert_ok = False
                        if landed:
                            record, alert = landed
                            draft_ok = step("Confirm transcript_draft", lambda: demo.prove_draft(offline, record))
                            alert_ok = step("Confirm alert fired", lambda: demo.prove_alert(offline["record_id"], alert))
                        results_ok = step("Check results page", demo.results)
                        ok = bool(draft_ok and alert_ok and results_ok)
    finally:
        if not keep_seed:
            cleaned = bool(step("Final reset", demo.reset))
    return 0 if ok and (cleaned or keep_seed) else 1


def positive_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("timeout must be finite and positive")
    return seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="run against local HTTP mocks; no live writes")
    parser.add_argument("--seed-only", action="store_true", help="reset and seed for the stage; leave the map seeded")
    parser.add_argument("--map-timeout", type=positive_seconds, default=10, metavar="SECONDS",
                        help="max /state wait after each /consult response (default: 10)")
    parser.add_argument("--consult-timeout", type=positive_seconds, default=240, metavar="SECONDS",
                        help="per /consult network timeout (default: 240, for cold GPU starts)")
    args = parser.parse_args()
    if args.dry_run:
        if __package__:
            from .mocks import mock_server
        else:
            from mocks import mock_server
        print("DRY RUN: local HTTP mocks only.", flush=True)
        with mock_server() as base:
            return run(Demo(base, base, args.map_timeout, args.consult_timeout), seed_only=args.seed_only)
    print(f"LIVE: resets {DASHBOARD}; /consult timeout {args.consult_timeout:g}s, /state wait {args.map_timeout:g}s.",
          flush=True)
    return run(Demo(DASHBOARD, ASSISTANT, args.map_timeout, args.consult_timeout, os.getenv("SENTINEL_API_KEY")),
               seed_only=args.seed_only)


if __name__ == "__main__":
    sys.exit(main())
