-- ExposureEcho SQLite schema
-- Run automatically on app start, or manually with: flask --app app init-db

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'citizen'
                          CHECK (role IN ('citizen', 'admin')),
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reports (
    report_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id               INTEGER NOT NULL,
    description           TEXT    NOT NULL,
    category              TEXT    NOT NULL,
    latitude              REAL    NOT NULL,
    longitude             REAL    NOT NULL,
    image_filename        TEXT,
    ai_summary            TEXT,
    ai_keywords           TEXT,
    classification_source TEXT    NOT NULL DEFAULT 'Keyword Fallback',
    category_overridden   INTEGER NOT NULL DEFAULT 0,
    status                TEXT    NOT NULL DEFAULT 'Pending'
                                  CHECK (status IN ('Pending', 'Under Review', 'Resolved', 'Rejected')),
    is_demo               INTEGER NOT NULL DEFAULT 0,
    created_at            TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_reports_user      ON reports (user_id);
CREATE INDEX IF NOT EXISTS idx_reports_created   ON reports (created_at);
CREATE INDEX IF NOT EXISTS idx_reports_status    ON reports (status);
CREATE INDEX IF NOT EXISTS idx_reports_category  ON reports (category);
