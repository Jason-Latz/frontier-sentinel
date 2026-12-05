"""Recompute every file-backed number in results/ledger.json; exit 1 on any mismatch.

Run from the repo root: python3 results/check_ledger.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ledger = json.loads((ROOT / "results/ledger.json").read_text())
checked, chat_only, bad = 0, 0, []


def resolve(ref):
    path, _, keys = ref.partition("#")
    node = json.loads((ROOT / path).read_text())
    for k in keys.split("."):
        node = node[int(k)] if isinstance(node, list) else node[k]
    return node


def walk(node, where):
    global checked, chat_only
    if isinstance(node, dict):
        if "src" in node and "value" in node:
            if node["src"] == "chat":
                chat_only += 1
            else:
                try:
                    got = resolve(node["src"]) * node.get("scale", 1)
                    # ledger values are rounded to 2 decimals (3 for losses)
                    if abs(got - node["value"]) > 0.006:
                        bad.append(f"{where}: ledger {node['value']} != file {got:.4f}")
                except (KeyError, IndexError, FileNotFoundError, TypeError) as e:
                    bad.append(f"{where}: cannot read {node['src']} ({e!r})")
                checked += 1
        for k, v in node.items():
            walk(v, f"{where}.{k}" if where else k)


walk(ledger, "")
print(f"{checked} file-backed numbers checked, {chat_only} chat-only, {len(bad)} mismatches")
for b in bad:
    print("  MISMATCH", b)
sys.exit(1 if bad else 0)
