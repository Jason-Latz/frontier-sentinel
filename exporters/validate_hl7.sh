#!/usr/bin/env bash
# Optional second opinion: validate the sample FHIR bundles with the official HL7 Java validator, offline
# terminology (-tx n/a). Downloads the validator jar once (about 200 MB) into .cache/. Needs Java 11+.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .cache
JAR=.cache/validator_cli.jar
[ -f "$JAR" ] || curl -sSL -o "$JAR" https://github.com/hapifhir/org.hl7.fhir.core/releases/latest/download/validator_cli.jar
java -jar "$JAR" -version 4.0.1 -tx n/a samples/fhir/case-*.json -output .cache/hl7-validation.json > .cache/hl7-validation.log 2>&1
python3 - <<'PY'
import collections, json
d = json.load(open(".cache/hl7-validation.json"))
c = collections.Counter(i["severity"] for e in d["entry"] for i in e["resource"].get("issue", []))
print(f"bundles: {len(d['entry'])}  errors: {c['error'] + c['fatal']}  warnings: {c['warning']}")
PY
