"""Print and save verification facts about data/output.db (used as evidence)."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config  # noqa: E402

QUERIES = {
    "total events": "SELECT COUNT(*) FROM events",
    "distinct event_id": "SELECT COUNT(DISTINCT event_id) FROM events",
    "distinct event_url": "SELECT COUNT(DISTINCT event_url) FROM events",
    "duplicate event_id groups": "SELECT COUNT(*) FROM (SELECT event_id FROM events GROUP BY event_id HAVING COUNT(*)>1)",
    "events with unknown price": "SELECT COUNT(*) FROM events WHERE price IS NULL",
    "avg known price": "SELECT ROUND(AVG(price),2) FROM events",
    "min / max price": "SELECT MIN(price) || ' / ' || MAX(price) FROM events",
    "by category": "SELECT group_concat(category||'='||n, ', ') FROM (SELECT category, COUNT(*) n FROM events GROUP BY category ORDER BY n DESC)",
    "by city (top 8)": "SELECT group_concat(city||'='||n, ', ') FROM (SELECT city, COUNT(*) n FROM events GROUP BY city ORDER BY n DESC LIMIT 8)",
}


def main() -> int:
    conn = sqlite3.connect(config.DB_PATH)
    lines = [f"database: {config.DB_PATH.name}"]
    for name, sql in QUERIES.items():
        lines.append(f"{name}: {conn.execute(sql).fetchone()[0]}")
    total = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    ok = total >= config.MIN_VALID_RECORDS
    lines.append(f"REQUIREMENT >= {config.MIN_VALID_RECORDS} unique valid records: {'PASSED' if ok else 'FAILED'}")
    text = "\n".join(lines)
    print(text)
    out = config.REPORTS_DIR / "db_verification.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
