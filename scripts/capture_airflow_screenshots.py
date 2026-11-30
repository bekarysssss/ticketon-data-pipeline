"""Log in to the local Airflow UI with Playwright and save evidence screenshots.
Run inside the container:  docker compose exec -T airflow python scripts/capture_airflow_screenshots.py
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://localhost:8080"
DAG = "ticketon_etl_pipeline"
RUN_ID = sys.argv[1] if len(sys.argv) > 1 else "scheduled__2026-11-29T01:00:00+00:00"

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    page = browser.new_context(viewport={"width": 1600, "height": 900}).new_page()
    page.goto(f"{BASE}/login/")
    page.fill("#username", "admin")
    page.fill("#password", "admin")
    page.click("input[type=submit], button[type=submit]")
    page.wait_for_url("**/home**", timeout=30000)

    def shot(url: str, name: str, wait_ms: int = 3500, full: bool = False) -> None:
        page.goto(url)
        page.wait_for_timeout(wait_ms)
        page.screenshot(path=str(OUT / name), full_page=full)
        print("saved", name)

    shot(f"{BASE}/home", "airflow_01_dags_list.png")
    from urllib.parse import quote
    shot(f"{BASE}/dags/{DAG}/grid?dag_run_id={quote(RUN_ID)}", "airflow_02_grid_success.png")
    shot(f"{BASE}/dags/{DAG}/grid?tab=graph&dag_run_id={quote(RUN_ID)}", "airflow_03_graph.png")
    exec_date = quote(RUN_ID.split("__", 1)[1])  # logical date of the scheduled run
    for task, n in (("scrape_events", 4), ("clean_events", 5), ("load_to_sqlite", 6)):
        page.goto(f"{BASE}/log?dag_id={DAG}&task_id={task}&execution_date={exec_date}&map_index=-1")
        try:
            page.wait_for_function("document.body.innerText.includes('Marking task as SUCCESS')", timeout=25000)
            status = "OK (log shows 'Marking task as SUCCESS')"
        except Exception:  # noqa: BLE001
            status = "WARNING: expected log text not found"
        page.screenshot(path=str(OUT / f"airflow_0{n}_log_{task}.png"), full_page=True)
        print("saved", f"airflow_0{n}_log_{task}.png", status)
    shot(f"{BASE}/dags/{DAG}/grid?tab=code&dag_run_id={quote(RUN_ID)}", "airflow_07_dag_code.png")
    browser.close()
