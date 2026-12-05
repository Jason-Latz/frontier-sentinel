#!/usr/bin/env python3
"""Verification gate for Frontier Sentinel pitch package.

Checks:
1. No em dash (U+2014) appears anywhere in pitch/.
2. Builds pitch/deck/index.html (or verifies it exists) and opens it headless
   in Playwright at 1920x1080 with zero external network requests.
3. Steps through all slides via ArrowRight, asserts no slide overflows 1920x1080,
   verifies click-to-advance works, and saves PNG screenshots to
   pitch/deck/screenshots/slide-01.png .. slide-NN.png.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


PITCH_DIR = Path(__file__).resolve().parents[1]
DECK_DIR = Path(__file__).resolve().parent
DECK_HTML = DECK_DIR / "index.html"
SCREENSHOTS_DIR = DECK_DIR / "screenshots"
VIEWPORT = {"width": 1920, "height": 1080}


def check_no_em_dashes(root: Path) -> list[str]:
    """Return list of failure strings for any U+2014 found in text files under root."""
    failures: list[str] = []
    skip_suffixes = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".ico", ".woff2"}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() in skip_suffixes:
            continue
        if "__pycache__" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "\u2014" in line:
                rel = path.relative_to(root)
                failures.append(f"{rel}:{lineno}: em dash (U+2014) found")
    return failures


def run_deck_gate() -> None:
    # 0. Rebuild deck first so index.html is always fresh
    subprocess.run([sys.executable, str(DECK_DIR / "build.py")], check=True)

    # 1. Em-dash check across all of pitch/
    em_failures = check_no_em_dashes(PITCH_DIR)
    if em_failures:
        for msg in em_failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        raise SystemExit(f"Em-dash gate failed ({len(em_failures)} occurrence(s)).")
    print("PASS: zero em dashes in pitch/")

    # 2. Playwright headless render + overflow + screenshot capture
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    for old in SCREENSHOTS_DIR.glob("slide-*.png"):
        old.unlink()

    external_requests: list[str] = []
    overflow_failures: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
        page = context.new_page()

        def on_request(req):
            url = req.url
            if not url.startswith("file://") and not url.startswith("data:"):
                external_requests.append(url)

        page.on("request", on_request)
        page.goto(DECK_HTML.as_uri(), wait_until="load")

        total_slides = page.locator(".slide").count()
        if total_slides < 1:
            raise SystemExit("FAIL: no .slide elements found")

        for idx in range(total_slides):
            slide_num = idx + 1
            if idx > 0:
                page.keyboard.press("ArrowRight")

            # Verify active slide index matches expected slide
            active_attr = page.locator(".slide.active").get_attribute("data-slide")
            if active_attr != str(slide_num):
                raise SystemExit(
                    f"FAIL: ArrowRight navigation expected slide {slide_num}, got {active_attr}"
                )

            # Check overflow on active slide and its children
            metrics = page.evaluate(
                """() => {
                  const slide = document.querySelector('.slide.active');
                  const sRect = slide.getBoundingClientRect();
                  const issues = [];
                  if (slide.scrollWidth > slide.clientWidth + 1) {
                    issues.push(`slide scrollWidth ${slide.scrollWidth} > clientWidth ${slide.clientWidth}`);
                  }
                  if (slide.scrollHeight > slide.clientHeight + 1) {
                    issues.push(`slide scrollHeight ${slide.scrollHeight} > clientHeight ${slide.clientHeight}`);
                  }
                  if (sRect.width > 1921 || sRect.height > 1081) {
                    issues.push(`slide rect ${sRect.width}x${sRect.height} exceeds 1920x1080`);
                  }
                  for (const el of slide.querySelectorAll('*')) {
                    const style = window.getComputedStyle(el);
                    if (style.display === 'none' || style.visibility === 'hidden') continue;
                    const r = el.getBoundingClientRect();
                    if (r.width === 0 && r.height === 0) continue;
                    if (r.right > 1921 || r.bottom > 1081 || r.left < -1 || r.top < -1) {
                      issues.push(
                        `element <${el.tagName.toLowerCase()} class="${el.className}"> rect ` +
                        `[${r.left.toFixed(1)}, ${r.top.toFixed(1)}, ${r.right.toFixed(1)}, ${r.bottom.toFixed(1)}] ` +
                        `outside 1920x1080`
                      );
                    }
                  }
                  return { issues };
                }"""
            )
            if metrics["issues"]:
                for issue in metrics["issues"]:
                    overflow_failures.append(f"Slide {slide_num}: {issue}")

            out_png = SCREENSHOTS_DIR / f"slide-{slide_num:02d}.png"
            page.screenshot(path=str(out_png), full_page=False)

        # Verify click-to-advance works from slide 1 -> slide 2
        page.keyboard.press("Home")
        assert page.locator(".slide.active").get_attribute("data-slide") == "1"
        page.mouse.click(960, 540)
        if page.locator(".slide.active").get_attribute("data-slide") != "2":
            raise SystemExit("FAIL: click-to-advance did not move from slide 1 to slide 2")

        browser.close()

    if external_requests:
        raise SystemExit(
            f"FAIL: deck made external network request(s) at runtime: {external_requests}"
        )
    print("PASS: zero external network requests at runtime")

    if overflow_failures:
        for msg in overflow_failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        raise SystemExit(f"Overflow gate failed ({len(overflow_failures)} issue(s)).")
    print(f"PASS: all {total_slides} slides fit 1920x1080 with zero overflow")
    print(f"PASS: saved {total_slides} screenshots to {SCREENSHOTS_DIR.relative_to(PITCH_DIR.parent)}/")


if __name__ == "__main__":
    run_deck_gate()
