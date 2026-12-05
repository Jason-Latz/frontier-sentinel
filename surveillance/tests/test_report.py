"""Every quoted number traces to results/: headline.json is derived from detection.json and sensitivity.json,
the chart and ledger fragment from headline.json, and README.md and STATUS.md quote headline.json."""

import json
import re
from pathlib import Path

import pytest

from detection.report import chart_svg, headline, ledger_fragment

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
RES = HERE / "results"


def load(name):
    return json.loads((RES / name).read_text())


@pytest.fixture(scope="module")
def h():
    return load("headline.json")


def test_headline_is_derived_from_result_files(h):
    assert headline(load("detection.json"), load("sensitivity.json")) == h


def test_svg_and_ledger_fragment_are_derived_from_headline(h):
    assert (RES / "detection.svg").read_text() == chart_svg(h)
    assert load("ledger_fragment.json") == ledger_fragment(h, "surveillance/results/headline.json")


def _resolve(ref):
    path, _, keys = ref.partition("#")
    node = json.loads((ROOT / path).read_text())
    for k in keys.split("."):
        node = node[int(k)] if isinstance(node, list) else node[k]
    return node


def test_ledger_fragment_resolves_like_check_ledger():
    n = 0
    for k, e in load("ledger_fragment.json").items():
        if isinstance(e, dict):
            assert abs(_resolve(e["src"]) - e["value"]) <= 0.006, k
            n += 1
    assert n >= 10


def test_svg_shows_headline_numbers(h):
    svg = (RES / "detection.svg").read_text()
    s = h["status_quo_vs_linked_rule"]
    for text in (f'{s["median_days_status_quo"]:g} days', f'{s["median_days_linked_rule"]:g} days',
                 f'{s["paired_median_days_earlier"]:g}<tspan', f'Earlier in {s["earlier_in_pct"]}%',
                 f'{s["before_30_cases_pct_linked_rule"]}% vs {s["before_30_cases_pct_status_quo"]}%'):
        assert text in svg, text
    assert svg.startswith("<svg") and "<script" not in svg and "http" not in svg.replace(
        'xmlns="http://www.w3.org/2000/svg"', "")


def test_readme_and_status_quote_headline(h):
    s = h["status_quo_vs_linked_rule"]
    d = h["detectors"]
    sens = h["sensitivity"]["scenarios"]
    readme = (HERE / "README.md").read_text()
    status = (HERE / "STATUS.md").read_text()
    for doc in (readme, status):
        assert f'{s["paired_median_days_earlier"]:g} days earlier' in doc
        assert f'IQR {s["paired_p25_days"]:g} to {s["paired_p75_days"]:g}' in doc
        assert f'earlier in {s["earlier_in_pct"]}%' in doc
        assert f'{sens["chw_coverage_40pct"]["paired_median_days_earlier"]:g} days' in doc
    row = re.search(r"\| A\. Status quo.*?\| (\d+) \|", readme)
    assert row and float(row.group(1)) == s["median_days_status_quo"]
    row = re.search(r"\| C\. Daily CHW records.*?\| \*\*(\d+)\*\* \|", readme)
    assert row and float(row.group(1)) == s["median_days_linked_rule"]
    assert f'| {d["C_records_server_rule"]["false_alarms_per_district_month"]:g} |' in readme
    assert f'recovers {s["gap_from_delay_and_missing_reports_days"]:g} days' in readme
    assert f'other {s["gap_from_daily_linked_records_days"]:g} come from' in readme


def test_no_em_dashes_in_copy():
    for p in [*HERE.glob("*.md"), RES / "detection.svg", RES / "headline.json", RES / "ledger_fragment.json"]:
        assert "\u2014" not in p.read_text(), p
