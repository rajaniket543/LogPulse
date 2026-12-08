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
    ("command_openstack", "OpenStack", "Command Center", 1900, "light"),
    ("command_bgl", "BGL", "Command Center", 1900, "light"),
    ("incident_openstack", "OpenStack", "Incident View", 2900, "light"),
    ("advisor_openstack", "OpenStack", "Advisor", 1300, "light"),
    ("slide_command", "OpenStack", "Command Center", 900, "light"),
    ("slide_incident", "OpenStack", "Incident View", 900, "light"),
    ("summary_bgl", "BGL", "Summary", 1500, "light"),
    ("data_bgl", "BGL", "Data and Exploration", 3300, "light"),
    ("events_openstack", "OpenStack", "Key Events and Metrics", 3300, "light"),
    ("anomalies_bgl", "BGL", "Anomaly Detection", 2900, "light"),
    ("early_openstack", "OpenStack", "Early Warning", 2000, "light"),
    ("early_bgl", "BGL", "Early Warning", 1500, "light"),
    ("vm_openstack", "OpenStack", "OpenStack VM Timing", 2900, "light"),
    ("evaluation_bgl", "BGL", "Evaluation", 4700, "light"),
    ("rootcause_bgl", "BGL", "Root Cause", 2600, "light"),
    ("rootcause_openstack", "OpenStack", "Root Cause", 2000, "light"),
    ("predictions_openstack", "OpenStack", "Predictions and Explanations", 1800, "light"),
    ("trace_openstack", "OpenStack", "Agent Trace and Limits", 1800, "light"),
    ("overview_openstack", "OpenStack", "Overview", 1000, "light"),
    ("replay_bgl", "BGL", "Replay", 1000, "light"),
    ("anomalies_dark", "BGL", "Anomaly Detection", 1300, "dark"),
    ("slide_summary", "OpenStack", "Summary", 900, "light"),
    ("slide_vm", "OpenStack", "OpenStack VM Timing", 900, "light"),
    ("slide_prediction", "OpenStack", "Predictions and Explanations", 900, "light"),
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
                start = time.time()
                page.goto(f"{base}/?dataset={dataset}&page={page_name.replace(' ', '+')}")
                page.get_by_text(f"LogPulse · {dataset} · {page_name}").wait_for(timeout=30000)
                if page_name == "Advisor":
                    for question in ("What is wrong with my logs?", "What should I do?"):
                        page.get_by_role("button", name=question).click()
                        page.wait_for_timeout(2500)
                page.wait_for_function("!document.querySelector('[data-testid=stStatusWidget]')",
                                       timeout=30000)
                ready = time.time() - start
                page.wait_for_timeout(3000)  # charts and graphs finish drawing
                page.screenshot(path=str(OUT / f"{name}.png"))
                print(f"saved docs/screenshots/{name}.png (ready in {ready:.1f} s)")
                page.close()
            browser.close()
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
