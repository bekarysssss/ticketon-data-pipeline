# Ticketon Data Pipeline

Automated event data collection and processing pipeline using **Ticketon.kz, Python (Playwright), SQLite and Apache Airflow**.
Kazakh-British Technical University (KBTU) - *Data Collection and Preparation* - Final Project (2026).

**Team:** Bekarys Sayin, Maksat Sailau, Margulan Tlek

## 1. Project overview and objectives
Ticketon.kz (Freedom Afisha) is a Kazakhstan ticketing site built as a JavaScript single-page application behind Cloudflare.
The pipeline collects real event data, cleans and validates it, stores it in SQLite and runs automatically once a day under Airflow.

```
ticketon.kz -> Playwright (Chromium) -> data/raw/events_raw.csv
            -> cleaner + validator   -> data/processed/events_cleaned.csv + reports/data_quality_report.json
            -> loader (UPSERT)       -> data/output.db  (table: events)
Airflow DAG ticketon_etl_pipeline:  scrape_events -> clean_events -> load_to_sqlite   (daily 06:00 Asia/Almaty)
```

## 2. Selected website
https://ticketon.kz - sections used: `/concerts`, `/theatres`, `/children`, `/sports` (paginated listings `?page=N`).
One **event page = one record**. `event_id` is the slug of the event URL; uniqueness was verified (400 distinct ids and 400 distinct URLs).
robots.txt allows these paths; the scraper avoids all disallowed ones (filters, `sort=`, `utm_`, `/session/`, checkout, account),
waits 1.5 s between requests, and never tries to bypass Cloudflare/CAPTCHA (it stops with `BlockedError` if a challenge appears).

## 3. Technologies
Python 3.12, Playwright 1.49 (Chromium), pandas, SQLite3, Apache Airflow 2.10.5 (Docker), pytest.

## 4. Project structure
```
dags/ticketon_etl_dag.py        Airflow DAG
src/{config,scraper,cleaner,validator,loader,js_evidence}.py
sql/schema.sql, sql/analytical_queries.sql
tests/                          17 unit tests (synthetic fixtures only)
scripts/                        run_all.ps1, verify_db.py, smoke_scrape.py, capture_airflow_screenshots.py
data/raw, data/processed, data/output.db
reports/                        data_quality_report.json, db_verification.txt, idempotency_check.txt, js_evidence.json
logs/evidence/                  Airflow task logs and run output (proof of execution)
docs/screenshots/               Airflow / browser screenshots
run_pipeline.py                 run the whole pipeline without Airflow
Dockerfile, docker-compose.yml, requirements.txt
```

## 5. Dataset
Columns: event_id (PK), title, category, event_type, city, venue, street_address, start_date, start_time, end_date, end_time,
price, currency, availability, performer, organizer, description, event_url, image_url, scraped_at (+ first_loaded_at, last_updated_at in SQLite).
Source: the schema.org JSON-LD block that every event page publishes (name, dates, venue, city, offers, image...). `max_price` is not
published by the site, so it is not collected. **Price** is the lowest offer price; an unknown price is stored as `NULL`, never 0.
(One event shows price 0 and the page itself says "Бесплатно", so it is a genuinely free event.)

## 6. Data cleaning and preprocessing
Unicode/whitespace normalisation, city and category normalisation, ISO datetime -> date + time, price -> REAL,
duplicates removed (event_id, event_url), records missing required fields removed, then validation
(required fields, price >= 0, date/time/URL formats, uniqueness, **>= 200 records** - otherwise the pipeline fails).

## 7. SQLite schema
See `sql/schema.sql`: table `events`, PRIMARY KEY `event_id`, UNIQUE `event_url`, CHECK constraints on dates, times and price,
indexes on city/category/date. Storage strategy: **cumulative with UPSERT** (re-runs update existing events and add new ones, never duplicate).
The load runs in one transaction and rolls back on any error. The application DB (`data/output.db`) is separate from Airflow's own metadata DB.

## 8. Airflow workflow
DAG `ticketon_etl_pipeline`: `scrape_events >> clean_events >> load_to_sqlite`; `schedule="0 6 * * *"` (Asia/Almaty), `catchup=False`,
`max_active_runs=1`, `retries=2`, exponential retry delay (2 min), 45 min task timeout. Datasets travel between tasks as files; XCom carries only paths and statistics.

## 9. Installation and running
Requirements: Docker Desktop (WSL2 on Windows).

**Full automated run (safe, nothing is deleted):**
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
```
**Airflow manually:** `docker compose up -d --build`, open http://localhost:8080 (login `admin` / `admin`, local demo only), unpause and trigger `ticketon_etl_pipeline`.
**Scraper only:** `docker compose run --rm -T --no-deps --entrypoint python airflow -c "from src.scraper import run_scraper; run_scraper()"`
**Whole pipeline without Airflow:** `python run_pipeline.py` (needs `pip install -r requirements.txt && playwright install chromium`); `--skip-scrape` reuses the raw CSV.
**Tests:** `docker compose run --rm -T --no-deps --entrypoint python airflow -m pytest -q` (or `python -m pytest -q`).
**SQL demo:** `sqlite3 data/output.db < sql/analytical_queries.sql`.

## 10. Actual results (from the real run)
| Item | Result |
|---|---|
| URLs collected / pages scraped / failed | 400 / 400 / 0 (all 400 had JSON-LD), 911.8 s |
| Raw -> cleaned -> in SQLite | 400 -> 400 -> 400 (0 duplicates, 0 removed) |
| Unknown price (NULL) / free (0) | 4 / 1; average known price 6 583.63 KZT, range 0 - 209 000 |
| Missing values (raw) | price/currency/availability 4 each, performer 79; completeness 98.80 % -> 98.86 % |
| Categories | Theatre 210, Concerts 131, Children 15, Museums 13, Sports 13, Entertainment 11, Stand-up 4, Knowledge & Skills 2, Shows 1 |
| Cities (top) | Алматы 162, Астана 76, Караганда 23, Шымкент 20, Кокшетау 14, Костанай 14 |
| Event dates | 2026-11-28 ... 2027-06-12 |
| Airflow run | `scheduled__2026-11-29T01:00:00+00:00`: scrape_events, clean_events, load_to_sqlite all **success** (attempt 1) |
| Unit tests | 17 passed |
| Idempotency | re-loading the same data twice: inserted 0, updated 400, rows stay 400 (`reports/idempotency_check.txt`) |

Evidence: `logs/evidence/airflow_task_logs/*.log`, `logs/evidence/run_all_output.txt`, `logs/evidence/dag_runs.txt`, `reports/db_verification.txt`, `reports/data_quality_report.json`, `docs/screenshots/`.
(The four requested sections also expose other categories - museums, stand-up, etc. - on their listing pages; those events are kept under their own category.)

## 11. JavaScript rendering - what was actually measured (`reports/js_evidence.json`)
| Experiment | Result |
|---|---|
| Plain HTTP client (urllib, redirects not followed), default and browser User-Agent | **HTTP 302** to `queue.ticketon.kz` (Queue-it waiting room, `Server: cloudflare`) - no page content |
| Chromium, JavaScript **disabled** | HTTP 200; 54 event links and JSON-LD present (the HTML is server-rendered); 0 Cloudflare challenge-script requests |
| Chromium, JavaScript **enabled** | HTTP 200; same 54 links; 3 Cloudflare challenge-script requests; extra cookies set by JS (`cf_clearance`, `csrf_token`, analytics) |
| Event page, button "Показать ещё" | **Absent with JS disabled, present with JS enabled**; clicking changes it to "Скрыть" (client-side UI component) |

Honest conclusion: Ticketon is a JavaScript application (Vite bundles, hydration, Cloudflare + Queue-it handshake, client-rendered UI controls),
but its listing and event HTML also contains the data we extract, so the data is not *hidden* from a JS-less browser.
A real browser engine is required to get past the Queue-it/Cloudflare entry handshake like a normal visitor, to wait for the rendered page and to operate client-side controls;
a bare HTTP client does not get the page. We do not bypass or defeat these mechanisms - Playwright simply behaves as an ordinary browser.

## 11b. Screenshots (`docs/screenshots/`)
`airflow_01_dags_list.png` (DAG list, last run success), `airflow_02_grid_success.png` (grid, 3 tasks green),
`airflow_03_graph.png` (scrape_events -> clean_events -> load_to_sqlite), `airflow_07_dag_code.png`,
`listing_rendered.png`, `event_rendered.png` (Playwright rendering of Ticketon pages).
Task logs are provided as text in `logs/evidence/airflow_task_logs/` (scrape_events, clean_events, load_to_sqlite) instead of screenshots.

## 12. Limitations
Only the four sections' listings are crawled (up to 400 events per run); cumulative storage keeps events that later disappear from the site;
prices are the lowest offer shown in JSON-LD; the Airflow demo uses SequentialExecutor and a local `admin/admin` account; no personal data is collected.
robots.txt of Ticketon reserves rights for AI-training crawlers (`ai-train=no`); this project is a student ETL exercise, not AI training.

## 13. Team contributions (proposed - confirm before submission)
Bekarys: analysis, scraping; Maksat: cleaning, validation, SQLite, SQL; Margulan: Airflow, testing, results.

## 14. Repository
GitHub: https://github.com/bekarysssss/ticketon-data-pipeline. References: Playwright docs, Apache Airflow 2.10 docs, SQLite docs, schema.org/Event, ticketon.kz/robots.txt.
