"""Seed synthetic demo votes on a local server and take the gate screenshots into poll/screenshots/.

  cd poll && uv run --group dev python -m playwright install chromium   # once
  cd poll && uv run --group dev python tools/screenshots.py
"""

import random
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "screenshots"


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def seed(base: str, n: int = 37) -> None:
    rng = random.Random(7)
    weights = {"q1": [3, 12, 9, 6, 2, 1], "q2": [16, 5, 9, 1, 3, 2], "q3": [4, 14, 10, 6, 2], "q4": [3, 13, 11, 3, 2]}
    for _ in range(n):
        with httpx.Client(base_url=base) as c:
            c.get("/vote")
            a = {q: rng.choices(range(len(w)), weights=w)[0] for q, w in weights.items()}
            c.post("/api/vote", json={"answers": a}).raise_for_status()


def main() -> None:
    OUT.mkdir(exist_ok=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "pollapp.app:create_app", "--factory", "--port", str(port), "--log-level", "warning"],
        cwd=HERE,
    )
    try:
        for _ in range(50):
            try:
                httpx.get(base + "/healthz")
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            phone = browser.new_context(**p.devices["iPhone 15 Pro"])
            page = phone.new_page()
            page.goto(base + "/vote")
            page.wait_for_selector("button.opt")
            page.screenshot(path=OUT / "vote_iphone.png")
            page.locator("button.opt").nth(1).click()
            page.wait_for_selector("text=Question 2 of 4")
            page.screenshot(path=OUT / "vote_iphone_q2.png")
            for _ in range(3):
                page.locator("button.opt").nth(2).click()
                page.wait_for_timeout(350)
            page.wait_for_selector("text=Thanks!")
            page.screenshot(path=OUT / "vote_iphone_done.png")

            seed(base)
            desk = browser.new_context(viewport={"width": 1920, "height": 1080})
            page = desk.new_page()
            page.goto(base + "/results")
            page.wait_for_function("document.getElementById('count').textContent === '38'")
            page.wait_for_timeout(900)
            page.screenshot(path=OUT / "results_1920x1080.png")
            httpx.post(base + "/api/reveal", json={"all": True}).raise_for_status()
            page.wait_for_selector(".row.ans")
            page.wait_for_timeout(900)
            page.screenshot(path=OUT / "results_revealed_1920x1080.png")
            page.keyboard.press("f")
            page.wait_for_timeout(700)
            page.screenshot(path=OUT / "results_focus_q1_1920x1080.png")
            page.goto(base + "/qr")
            page.wait_for_function("document.getElementById('url').textContent.length > 0")
            page.screenshot(path=OUT / "qr_1920x1080.png")
            browser.close()
    finally:
        srv.terminate()
        srv.wait()
    print("wrote", sorted(x.name for x in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
