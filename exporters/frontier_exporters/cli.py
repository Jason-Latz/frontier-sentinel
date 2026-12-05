"""Command line: export one record, or regenerate exporters/samples/.

    uv run fs-export path/to/record.json --format fhir
    uv run fs-export --samples
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dhis2 import dhis2_metadata, to_dhis2
from .fhir import to_fhir
from .godata import to_godata
from .record import load_record
from .synth import synthetic_records

EXPORTERS = {"godata": to_godata, "dhis2": to_dhis2, "fhir": to_fhir}
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def _dump(obj: object) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def export_all(raw: dict) -> dict[str, dict]:
    rec = load_record(raw)
    return {name: fn(rec) for name, fn in EXPORTERS.items()}


def write_samples(out_dir: Path = SAMPLES_DIR) -> int:
    records = synthetic_records()
    for sub in ("records", *EXPORTERS):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    for i, raw in enumerate(records, start=1):
        stem = f"case-{i:02d}"
        (out_dir / "records" / f"{stem}.json").write_text(_dump(raw))
        for name, payload in export_all(raw).items():
            (out_dir / name / f"{stem}.json").write_text(_dump(payload))
    (out_dir / "records.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    (out_dir / "dhis2" / "metadata.json").write_text(_dump(dhis2_metadata()))
    return len(records)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fs-export", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("record", nargs="?", help="case record JSON file (contract 1); '-' for stdin")
    ap.add_argument("--format", choices=[*EXPORTERS, "all"], default="all")
    ap.add_argument("--samples", action="store_true", help="regenerate exporters/samples/")
    args = ap.parse_args(argv)

    if args.samples:
        n = write_samples()
        print(f"wrote {n} synthetic records and their Go.Data, DHIS2 and FHIR payloads to {SAMPLES_DIR}")
        return 0
    if not args.record:
        ap.error("give a record file or --samples")
    text = sys.stdin.read() if args.record == "-" else Path(args.record).read_text()
    raw = json.loads(text)
    out = export_all(raw) if args.format == "all" else EXPORTERS[args.format](load_record(raw))
    sys.stdout.write(_dump(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
