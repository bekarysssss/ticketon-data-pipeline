# Requirements audit (technical part) - state on 2026-11-30

Statuses: Completed / Partially Completed / Not Completed / Not Verified. Only what was actually executed is marked Completed.

| # | Requirement | Implementation / file | Evidence | Status |
|---|---|---|---|---|
| 1 | Ticketon selected | `src/config.py` | - | Completed |
| 2 | Dynamic JS site handled, Playwright used | `src/scraper.py`, `src/js_evidence.py` | scraper ran in Docker; JS facts in README s.11 (data is server-rendered; JS not strictly required for data) | Completed - measured evidence in `reports/js_evidence.json`; data is server-rendered, browser needed for Queue-it/Cloudflare entry and client-side controls |
| 3 | Real data collected, raw saved | `data/raw/events_raw.csv` | 400 rows, scrape log | Completed |
| 4 | >= 200 unique valid records after cleaning | `data/processed/events_cleaned.csv`, `data/output.db` | 400 / 400 distinct ids and URLs (`reports/db_verification.txt`) | Completed |
| 5 | Duplicates / missing / normalisation / types | `src/cleaner.py` | `reports/data_quality_report.json`, 6 cleaner tests | Completed (0 duplicates found in real data; duplicate removal covered by unit test) |
| 6 | Validation, <200 => failure | `src/validator.py` | 4 tests; validation line in clean_events log | Completed |
| 7 | SQLite DB + schema + insert | `sql/schema.sql`, `src/loader.py`, `data/output.db` | load_to_sqlite log: inserted 400 | Completed |
| 8 | Repeat run without duplicates | UPSERT on event_id | `reports/idempotency_check.txt` (copy of DB: 0 inserted / 400 updated, still 400 rows) | Completed (loader re-run); a second full DAG run was not done |
| 9 | Airflow DAG scrape -> clean -> load, <= 1 run/day | `dags/ticketon_etl_dag.py` | schedule `0 6 * * *`, catchup False | Completed |
| 10 | Logging, retries | DAG `retries=2`; Python logging | three task logs in `logs/evidence/airflow_task_logs/` | Completed (retry path never triggered in practice) |
| 11 | At least one successful DAG run with logs | run `scheduled__2026-11-29T01:00:00+00:00` | all 3 tasks success, attempt 1 | Completed |
| 12 | Airflow screenshots | `scripts/capture_airflow_screenshots.py` | airflow_01/02/03/07 screenshots verified visually (DAG list, grid, graph, code); automated log screenshots failed and are excluded - real text logs are provided instead | Completed |
| 13 | Tests | `tests/` | 17 passed in container and locally | Completed (DAG import test = DAG parsed by the live scheduler; no separate pytest) |
| 14 | README | `README.md` | - | Completed (GitHub link to add) |
| 15 | Fresh-install reproducibility | Dockerfile, compose, requirements | image built and pipeline run from clean build | Completed on one machine only |
| 16 | Report (title page), 5-8 slide presentation, defence materials | - | not started by agreement | Not Completed (separate stage) |
| 17 | Public GitHub repo, access verified | - | needs the team | Not Completed |
| 18 | Website uniqueness confirmed with instructor / not used in practicals | - | needs the team | Not Verified |

Known notes: `run_all.ps1` readiness check failed once (fixed: now uses `airflow dags list`, non-destructive by default); the Airflow run was triggered by the scheduler, not manually;
events dated before today (from 2026-11-28) are kept because the site still lists them.

Security review: no tokens/passwords/keys in published files. Queue-it `enqueuetoken` (contained a public IP) was redacted in `reports/js_evidence.json` and `logs/evidence/run_all_output.txt`; `admin/admin` is a documented local-demo Airflow account only.
