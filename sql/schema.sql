-- Application database schema (SQLite3). Safe to run repeatedly.
-- Storage strategy: cumulative table with UPSERT on event_id
-- (re-runs update existing events and add new ones; no duplicates).

CREATE TABLE IF NOT EXISTS events (
    event_id        TEXT PRIMARY KEY,              -- slug from the event URL
    title           TEXT NOT NULL CHECK (length(title) > 0),
    category        TEXT NOT NULL,                 -- Concerts / Theatre / Children / Sports ...
    event_type      TEXT,                          -- schema.org type, e.g. MusicEvent
    city            TEXT NOT NULL,
    venue           TEXT,
    street_address  TEXT,
    start_date      TEXT NOT NULL CHECK (start_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    start_time      TEXT CHECK (start_time IS NULL OR start_time GLOB '[0-2][0-9]:[0-5][0-9]'),
    end_date        TEXT,
    end_time        TEXT,
    price           REAL CHECK (price IS NULL OR price >= 0),   -- NULL = unknown (not free!)
    currency        TEXT,
    availability    TEXT,
    performer       TEXT,
    organizer       TEXT,
    description     TEXT,
    event_url       TEXT NOT NULL UNIQUE CHECK (event_url LIKE 'https://ticketon.kz/%'),
    image_url       TEXT,
    scraped_at      TEXT NOT NULL,                 -- UTC ISO-8601
    first_loaded_at TEXT NOT NULL,
    last_updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_city     ON events(city);
CREATE INDEX IF NOT EXISTS idx_events_category ON events(category);
CREATE INDEX IF NOT EXISTS idx_events_date     ON events(start_date);
