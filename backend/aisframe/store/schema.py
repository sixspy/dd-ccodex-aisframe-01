"""SQLite 表结构。"""
from __future__ import annotations

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_key TEXT NOT NULL UNIQUE,
    operator_id INTEGER NOT NULL,
    source_name TEXT NOT NULL,
    line_count INTEGER NOT NULL,
    ok_count INTEGER NOT NULL,
    fail_count INTEGER NOT NULL,
    quarantined_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (operator_id) REFERENCES operators(id)
);

CREATE TABLE IF NOT EXISTS vdm_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER,
    seq_key TEXT NOT NULL,
    channel TEXT NOT NULL,
    message_type INTEGER,
    mmsi INTEGER,
    payload_hex TEXT NOT NULL,
    decode_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES ingest_jobs(id)
);

CREATE TABLE IF NOT EXISTS slot_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_key TEXT NOT NULL UNIQUE,
    mmsi INTEGER NOT NULL,
    message_type INTEGER NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS track_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mmsi INTEGER NOT NULL,
    layer TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    sog_knots REAL,
    cog_deg REAL,
    utc_label TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assembly_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    seq_key TEXT NOT NULL,
    part_count INTEGER NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS armor_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    job_key TEXT,
    seq_key TEXT NOT NULL,
    channel TEXT NOT NULL,
    armored_text TEXT NOT NULL,
    declared_fill_bits INTEGER NOT NULL,
    implicit_fill_bits INTEGER NOT NULL,
    reject_reason TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""