"""Send the synthetic field report (or any clip / text) to a /consult endpoint and print the response.

  python scripts/call_consult.py https://<workspace>--frontier-sentinel-assistant-assistant-web.modal.run
  python scripts/call_consult.py URL --followup "Is anyone else sick at home?"   # also answers one follow-up
  python scripts/call_consult.py URL --text "Two year old girl, fever three days, RDT negative, cannot drink."

Standard library only so it runs anywhere.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "app-ios/FrontierSentinel/Resources/synthetic_field_report.m4a"
FOLLOWUP = ROOT / "app-ios/FrontierSentinel/Resources/synthetic_followup_answer.m4a"


def post(url: str, fields: dict[str, str | None], audio: Path | None, timeout: float) -> dict:
    boundary = "fs-" + uuid.uuid4().hex
    body = bytearray()
    for k, v in fields.items():
        if v is not None:
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    if audio is not None:
        ctype = "audio/wav" if audio.suffix.lower() == ".wav" else "audio/mp4"
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="audio"; filename="{audio.name}"\r\n'
                 f"Content-Type: {ctype}\r\n\r\n").encode() + audio.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=bytes(body), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="base URL of the assistant, with or without /consult")
    ap.add_argument("--audio", type=Path, default=REPORT)
    ap.add_argument("--text")
    ap.add_argument("--reporter-id", default="chw-014")
    ap.add_argument("--village", default="Meliandou")
    ap.add_argument("--followup", help="also send the synthetic follow-up answer clip for this question")
    ap.add_argument("--timeout", type=float, default=600)
    a = ap.parse_args()

    url = a.url.rstrip("/")
    if not url.endswith("/consult"):
        url += "/consult"
    t0 = time.time()
    resp = post(url, {"text": a.text, "reporter_id": a.reporter_id, "village": a.village},
                None if a.text else a.audio, a.timeout)
    print(json.dumps(resp, indent=2, ensure_ascii=False))
    print(f"# first call: {time.time() - t0:.1f} s", file=sys.stderr)
    if a.followup and resp.get("record"):
        t1 = time.time()
        resp2 = post(url, {"record_id": resp["record"]["record_id"], "question": a.followup,
                           "reporter_id": a.reporter_id, "village": a.village}, FOLLOWUP, a.timeout)
        print(json.dumps(resp2, indent=2, ensure_ascii=False))
        print(f"# follow-up call: {time.time() - t1:.1f} s", file=sys.stderr)
    return 0 if isinstance(resp.get("answer_text"), str) and resp["answer_text"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
