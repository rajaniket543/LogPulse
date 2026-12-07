"""`make screenshots`: run the dashboard and capture its pages with an installed Chrome."""
from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
PORT = 8613
SHOTS = [  # (file, dataset, page, viewport height, color scheme)
    ("overview_bgl", "BGL", "Overview", 1150, "light"),
    ("overview_openstack", "OpenStack", "Overview", 1000, "light"),
    ("replay_bgl", "BGL", "Replay", 1000, "light"),
    ("predictions_openstack", "OpenStack", "Predictions", 1250, "light"),
    ("predictions_bgl", "BGL", "Predictions", 1300, "light"),
    ("rootcause_openstack", "OpenStack", "Root Cause", 1250, "light"),
    ("ask_bgl", "BGL", "Ask", 900, "light"),
    ("trace_openstack", "OpenStack", "Agent Trace", 1000, "light"),
    ("overview_dark", "OpenStack", "Overview", 1000, "dark"),
]


def wait_ready(url: str) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except OSError:
            time.sleep(0.5)
    raise SystemExit("dashboard did not start")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "app.py"),
         "--server.headless", "true", "--server.port", str(PORT)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = f"http://localhost:{PORT}"
        wait_ready(base)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            for name, dataset, page_name, height, scheme in SHOTS:
                page = browser.new_page(viewport={"width": 1440, "height": height},
                                        color_scheme=scheme)
                page.goto(f"{base}/?dataset={dataset}&page={page_name.replace(' ', '+')}")
                page.get_by_text(f"LogPulse · {dataset} · {page_name}").wait_for(timeout=30000)
                if page_name == "Ask":
                    page.get_by_role("button", name="What happens next?").click()
                    page.get_by_text("Suggested next steps").wait_for(timeout=30000)
                page.wait_for_timeout(3500)  # charts and graphs finish drawing
                page.screenshot(path=str(OUT / f"{name}.png"))
                print(f"saved docs/screenshots/{name}.png")
                page.close()
            browser.close()
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
