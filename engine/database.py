"""
Tushar Dodia Academy - Multi-Backend Persistent Database Engine
Supports Cloud PostgreSQL (Render / Supabase / Neon via DATABASE_URL)
and Local SQLite with WAL mode, with automatic JSON mirror synchronization.
"""

import os
import re
import csv
import secrets
import base64
import uuid
import sqlite3
import json
import copy
import logging
import time
import threading
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger("dodia.database")

BASE_DIR = Path(__file__).resolve().parent.parent
DOSSIER_DIR = BASE_DIR / "dossier"
DOSSIER_DIR.mkdir(exist_ok=True)
UPLOADS_DIR = DOSSIER_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

SQLITE_DB_PATH = DOSSIER_DIR / "academy.db"
SUBMISSIONS_JSON = DOSSIER_DIR / "submissions.json"
INQUIRIES_JSON = DOSSIER_DIR / "inquiries.json"
CMS_CONTENT_JSON = DOSSIER_DIR / "cms_content.json"
VIDEOS_JSON = DOSSIER_DIR / "youtube_videos.json"
PHOTOS_CSV = DOSSIER_DIR / "PHOTO_INDEX.csv"

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# Try importing psycopg2 for Postgres support
HAS_PSYCOPG2 = False
ThreadedConnectionPool = None
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    from psycopg2.pool import ThreadedConnectionPool
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False

_PG_POOL_LOCK = threading.Lock()
_PG_POOL = None


class _PooledPGConnection:
    """Thin proxy returning psycopg2 connections back to ThreadedConnectionPool on .close()."""
    __slots__ = ("_pool", "_conn", "_returned", "_broken")

    def __init__(self, pool, raw_conn):
        self._pool = pool
        self._conn = raw_conn
        self._returned = False
        self._broken = False

    def cursor(self, *args, **kwargs):
        return self._conn.cursor(*args, **kwargs)

    def commit(self):
        return self._conn.commit()

    def rollback(self):
        return self._conn.rollback()

    def mark_broken(self):
        self._broken = True

    @property
    def closed(self):
        return self._returned or getattr(self._conn, "closed", 1)

    def close(self):
        if self._returned:
            return
        self._returned = True
        try:
            is_dead = self._broken or bool(getattr(self._conn, "closed", 0))
            if not is_dead:
                try:
                    self._conn.rollback()
                except Exception:
                    is_dead = True
            self._pool.putconn(self._conn, close=is_dead)
        except Exception:
            try:
                self._conn.close()
            except Exception:
                pass

    def __del__(self):
        if not self._returned:
            self.close()


def is_postgres_configured() -> bool:
    """Returns True if a valid PostgreSQL DATABASE_URL is provided and psycopg2 is available."""
    return bool(DATABASE_URL and HAS_PSYCOPG2 and (
        DATABASE_URL.startswith("postgres://") or DATABASE_URL.startswith("postgresql://")
    ))


def _pg_dsn() -> str:
    conn_url = DATABASE_URL
    if conn_url.startswith("postgres://"):
        conn_url = conn_url.replace("postgres://", "postgresql://", 1)
    if "sslmode=" not in conn_url and "localhost" not in conn_url and "127.0.0.1" not in conn_url:
        sep = "&" if "?" in conn_url else "?"
        conn_url = f"{conn_url}{sep}sslmode=require"
    return conn_url


def _get_pg_pool():
    global _PG_POOL
    if _PG_POOL is not None:
        return _PG_POOL
    with _PG_POOL_LOCK:
        if _PG_POOL is None:
            _PG_POOL = ThreadedConnectionPool(
                minconn=1,
                maxconn=6,
                dsn=_pg_dsn(),
                cursor_factory=RealDictCursor,
                connect_timeout=8,
                keepalives=1,
                keepalives_idle=30,
                keepalives_interval=10,
                keepalives_count=3,
            )
    return _PG_POOL


def close_pg_pool():
    global _PG_POOL
    with _PG_POOL_LOCK:
        if _PG_POOL is not None:
            try:
                _PG_POOL.closeall()
            except Exception:
                pass
            _PG_POOL = None


def get_pg_connection():
    """Acquires a pooled persistent PostgreSQL connection (Render / Neon / Supabase)."""
    pool = _get_pg_pool()
    for _attempt in range(2):
        raw_conn = pool.getconn()
        if getattr(raw_conn, "closed", 0):
            try:
                pool.putconn(raw_conn, close=True)
            except Exception:
                pass
            continue
        return _PooledPGConnection(pool, raw_conn)
    return _PooledPGConnection(pool, pool.getconn())

def get_sqlite_connection() -> sqlite3.Connection:
    """Creates a thread-safe connection to SQLite with WAL mode."""
    conn = sqlite3.connect(str(SQLITE_DB_PATH), timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

# Compatibility alias for legacy callers
get_db_connection = get_sqlite_connection

def get_database_status() -> Dict[str, Any]:
    """Returns the active database engine type, connectivity status, and persistence safety."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT 1;")
            conn.close()
            provider = "Cloud PostgreSQL"
            if "neon.tech" in DATABASE_URL:
                provider = "Neon PostgreSQL (Persistent Free/Cloud)"
            elif "supabase" in DATABASE_URL:
                provider = "Supabase PostgreSQL (Persistent)"
            elif "render.com" in DATABASE_URL or "dpg-" in DATABASE_URL:
                provider = "Render PostgreSQL"
            return {"engine": f"{provider}", "connected": True, "persistent": True, "ssl": True}
        except Exception as e:
            err_msg = str(e).splitlines()[0][:180]
            logger.warning("PostgreSQL ping failed, falling back to SQLite: %s", err_msg)
            return {
                "engine": "SQLite (Temporary Container Fallback)",
                "connected": True,
                "persistent": False,
                "path": str(SQLITE_DB_PATH.name),
                "pg_error": err_msg,
            }
    
    return {
        "engine": "SQLite (Local Container)",
        "connected": True,
        "persistent": False,
        "path": str(SQLITE_DB_PATH.name),
    }

def init_db():
    """Initializes schema on whichever database is active, and syncs initial data."""
    _init_sqlite_schema()
    if is_postgres_configured():
        try:
            _init_pg_schema()
            seed_cms_defaults_if_empty()
            seed_videos_if_empty()
            seed_photos_if_empty()
            return
        except Exception as e:
            logger.error("Failed to initialize PostgreSQL schema, falling back to SQLite: %s", e)

    seed_cms_defaults_if_empty()
    seed_videos_if_empty()
    seed_photos_if_empty()

def _init_pg_schema():
    """Initializes tables on PostgreSQL."""
    conn = get_pg_connection()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS submissions (
        id VARCHAR(64) PRIMARY KEY,
        tier VARCHAR(32) NOT NULL,
        student_name VARCHAR(255) NOT NULL,
        student_class VARCHAR(128),
        school_name VARCHAR(255),
        parent_name VARCHAR(255),
        parent_phone VARCHAR(64) NOT NULL,
        parent_email VARCHAR(255),
        created_at VARCHAR(64) NOT NULL,
        academic_score INT DEFAULT 85,
        consistency_score INT DEFAULT 50,
        idea_score INT DEFAULT 85,
        completion_score INT DEFAULT 40,
        execution_gap INT DEFAULT 45,
        consistency_risk VARCHAR(64) DEFAULT 'MODERATE',
        status VARCHAR(128) DEFAULT 'New Submission',
        notes TEXT DEFAULT '',
        pdf_filename VARCHAR(255),
        pdf_generated INT DEFAULT 0,
        performance_json TEXT,
        behaviour_json TEXT,
        strengths_json TEXT,
        risks_json TEXT,
        user_answers_json TEXT,
        updated_at VARCHAR(64)
    );
    CREATE TABLE IF NOT EXISTS inquiries (
        id VARCHAR(64) PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        email VARCHAR(255),
        phone VARCHAR(64) NOT NULL,
        org VARCHAR(255),
        program_name VARCHAR(255),
        message TEXT,
        created_at VARCHAR(64) NOT NULL,
        status VARCHAR(128) DEFAULT 'New Inquiry',
        updated_at VARCHAR(64)
    );
    CREATE TABLE IF NOT EXISTS admin_sessions (
        token VARCHAR(255) PRIMARY KEY,
        username VARCHAR(128) NOT NULL,
        created_at VARCHAR(64) NOT NULL,
        expires_at VARCHAR(64) NOT NULL,
        last_activity VARCHAR(64) NOT NULL,
        ip_address VARCHAR(64)
    );
    CREATE TABLE IF NOT EXISTS login_attempts (
        id SERIAL PRIMARY KEY,
        ip_address VARCHAR(64) NOT NULL,
        attempted_at VARCHAR(64) NOT NULL,
        success INT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS cms_content (
        section_key VARCHAR(64) PRIMARY KEY,
        content_json TEXT NOT NULL,
        updated_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS videos (
        id VARCHAR(64) PRIMARY KEY,
        title TEXT NOT NULL,
        url TEXT NOT NULL,
        category VARCHAR(64) DEFAULT '2mins',
        duration INT DEFAULT 120,
        view_count INT DEFAULT 0,
        thumbnails_json TEXT,
        order_index INT DEFAULT 0,
        is_active INT DEFAULT 1,
        created_at VARCHAR(64),
        updated_at VARCHAR(64)
    );
    CREATE TABLE IF NOT EXISTS photos (
        id VARCHAR(64) PRIMARY KEY,
        page INT DEFAULT 1,
        category_id VARCHAR(128) NOT NULL,
        category_name VARCHAR(255) NOT NULL,
        title TEXT NOT NULL,
        file_name VARCHAR(255),
        relative_path TEXT,
        image_url TEXT NOT NULL,
        full_caption TEXT,
        order_index INT DEFAULT 0,
        is_active INT DEFAULT 1,
        created_at VARCHAR(64),
        updated_at VARCHAR(64)
    );
    CREATE TABLE IF NOT EXISTS uploaded_assets (
        id VARCHAR(64) PRIMARY KEY,
        filename VARCHAR(255) NOT NULL,
        mime_type VARCHAR(128) NOT NULL,
        data_base64 TEXT NOT NULL,
        created_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS students (
        id VARCHAR(64) PRIMARY KEY,
        email VARCHAR(255) UNIQUE NOT NULL,
        name VARCHAR(255) NOT NULL,
        google_sub VARCHAR(255) DEFAULT '',
        avatar_url TEXT DEFAULT '',
        password_hash TEXT DEFAULT '',
        plan_tier VARCHAR(32) DEFAULT 'free',
        student_class VARCHAR(128) DEFAULT '',
        school_name VARCHAR(255) DEFAULT '',
        phone VARCHAR(64) DEFAULT '',
        created_at VARCHAR(64) NOT NULL,
        last_login_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS student_sessions (
        token VARCHAR(255) PRIMARY KEY,
        student_id VARCHAR(64) NOT NULL,
        created_at VARCHAR(64) NOT NULL,
        expires_at VARCHAR(64) NOT NULL,
        ip_address VARCHAR(64)
    );
    CREATE TABLE IF NOT EXISTS cohort_codes (
        code VARCHAR(64) PRIMARY KEY,
        institution_name TEXT NOT NULL,
        max_uses INT DEFAULT 100,
        used_count INT DEFAULT 0,
        is_active INT DEFAULT 1,
        created_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS student_habits (
        id VARCHAR(128) PRIMARY KEY,
        student_id VARCHAR(64) NOT NULL,
        habit_date VARCHAR(32) NOT NULL,
        study_block_done INT DEFAULT 0,
        finish_ritual_done INT DEFAULT 0,
        reflection_note TEXT DEFAULT '',
        created_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS admin_settings (
        setting_key VARCHAR(100) PRIMARY KEY,
        setting_value TEXT NOT NULL,
        updated_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS portal_items (
        id VARCHAR(64) PRIMARY KEY,
        target_type VARCHAR(32) NOT NULL DEFAULT 'student',
        target_user_id VARCHAR(64) DEFAULT '',
        item_kind VARCHAR(32) NOT NULL DEFAULT 'offer',
        title TEXT NOT NULL,
        subtitle TEXT DEFAULT '',
        description TEXT DEFAULT '',
        badge_text VARCHAR(64) DEFAULT '',
        cta_label VARCHAR(128) DEFAULT '',
        cta_url TEXT DEFAULT '',
        original_price VARCHAR(64) DEFAULT '',
        discounted_price VARCHAR(64) DEFAULT '',
        is_active INT DEFAULT 1,
        created_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS business_finder_submissions (
        id VARCHAR(64) PRIMARY KEY,
        student_id VARCHAR(64),
        participant_name TEXT NOT NULL,
        phone VARCHAR(64) DEFAULT '',
        email VARCHAR(255) DEFAULT '',
        company_name VARCHAR(255) DEFAULT '',
        designation VARCHAR(128) DEFAULT '',
        city VARCHAR(128) DEFAULT '',
        address TEXT DEFAULT '',
        readiness_score INT DEFAULT 0,
        attitude_score INT DEFAULT 0,
        education_level VARCHAR(64) DEFAULT '',
        current_status VARCHAR(64) DEFAULT '',
        region VARCHAR(64) DEFAULT '',
        top_education_ideas_json TEXT DEFAULT '[]',
        top_other_ideas_json TEXT DEFAULT '[]',
        dimensions_json TEXT DEFAULT '{}',
        answers_json TEXT DEFAULT '{}',
        result_summary_json TEXT DEFAULT '{}',
        created_at VARCHAR(64) NOT NULL
    );
    ALTER TABLE submissions ADD COLUMN IF NOT EXISTS student_user_id VARCHAR(64) DEFAULT '';
    ALTER TABLE submissions ADD COLUMN IF NOT EXISTS is_unlocked INT DEFAULT 0;
    ALTER TABLE students ADD COLUMN IF NOT EXISTS account_type VARCHAR(32) DEFAULT 'student';
    ALTER TABLE students ADD COLUMN IF NOT EXISTS company_name VARCHAR(255) DEFAULT '';
    ALTER TABLE students ADD COLUMN IF NOT EXISTS designation VARCHAR(128) DEFAULT '';
    ALTER TABLE students ADD COLUMN IF NOT EXISTS city VARCHAR(128) DEFAULT '';
    ALTER TABLE students ADD COLUMN IF NOT EXISTS address TEXT DEFAULT '';
    ALTER TABLE students ADD COLUMN IF NOT EXISTS bio_notes TEXT DEFAULT '';
    CREATE INDEX IF NOT EXISTS idx_pg_attempts_ip ON login_attempts(ip_address, attempted_at);
    CREATE INDEX IF NOT EXISTS idx_pg_submissions_created ON submissions(created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_pg_submissions_student ON submissions(student_user_id);
    CREATE INDEX IF NOT EXISTS idx_pg_inquiries_created ON inquiries(created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_pg_videos_order ON videos(order_index ASC, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_pg_photos_order ON photos(order_index ASC, page ASC);
    CREATE INDEX IF NOT EXISTS idx_pg_students_email ON students(email);
    CREATE INDEX IF NOT EXISTS idx_pg_students_type ON students(account_type);
    CREATE INDEX IF NOT EXISTS idx_pg_habits_student_date ON student_habits(student_id, habit_date DESC);
    CREATE INDEX IF NOT EXISTS idx_pg_portal_items_target ON portal_items(target_type, target_user_id);
    CREATE INDEX IF NOT EXISTS idx_pg_biz_finder_student ON business_finder_submissions(student_id, created_at DESC);
    """)
    if "supabase" in DATABASE_URL.lower():
        for tbl in (
            "submissions", "inquiries", "admin_sessions", "login_attempts",
            "cms_content", "videos", "photos", "uploaded_assets",
            "students", "student_sessions", "cohort_codes",
            "student_habits", "admin_settings", "portal_items",
            "business_finder_submissions",
        ):
            cur.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
    conn.commit()
    conn.close()
    logger.info("Initialized Cloud PostgreSQL database tables successfully.")

def _init_sqlite_schema():
    """Initializes tables on SQLite."""
    conn = get_sqlite_connection()
    cursor = conn.cursor()
    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS submissions (
        id TEXT PRIMARY KEY,
        tier TEXT NOT NULL,
        student_name TEXT NOT NULL,
        student_class TEXT,
        school_name TEXT,
        parent_name TEXT,
        parent_phone TEXT NOT NULL,
        parent_email TEXT,
        created_at TEXT NOT NULL,
        academic_score INTEGER DEFAULT 85,
        consistency_score INTEGER DEFAULT 50,
        idea_score INTEGER DEFAULT 85,
        completion_score INTEGER DEFAULT 40,
        execution_gap INTEGER DEFAULT 45,
        consistency_risk TEXT DEFAULT 'MODERATE',
        status TEXT DEFAULT 'New Submission',
        notes TEXT DEFAULT '',
        pdf_filename TEXT,
        pdf_generated INTEGER DEFAULT 0,
        performance_json TEXT,
        behaviour_json TEXT,
        strengths_json TEXT,
        risks_json TEXT,
        user_answers_json TEXT,
        updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS inquiries (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT,
        phone TEXT NOT NULL,
        org TEXT,
        program_name TEXT,
        message TEXT,
        created_at TEXT NOT NULL,
        status TEXT DEFAULT 'New Inquiry',
        updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS admin_sessions (
        token TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        last_activity TEXT NOT NULL,
        ip_address TEXT
    );
    CREATE TABLE IF NOT EXISTS login_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ip_address TEXT NOT NULL,
        attempted_at TEXT NOT NULL,
        success INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS cms_content (
        section_key VARCHAR(64) PRIMARY KEY,
        content_json TEXT NOT NULL,
        updated_at VARCHAR(64) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS videos (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        url TEXT NOT NULL,
        category TEXT DEFAULT '2mins',
        duration INTEGER DEFAULT 120,
        view_count INTEGER DEFAULT 0,
        thumbnails_json TEXT,
        order_index INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1,
        created_at TEXT,
        updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS photos (
        id TEXT PRIMARY KEY,
        page INTEGER DEFAULT 1,
        category_id TEXT NOT NULL,
        category_name TEXT NOT NULL,
        title TEXT NOT NULL,
        file_name TEXT,
        relative_path TEXT,
        image_url TEXT NOT NULL,
        full_caption TEXT,
        order_index INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1,
        created_at TEXT,
        updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS uploaded_assets (
        id TEXT PRIMARY KEY,
        filename TEXT NOT NULL,
        mime_type TEXT NOT NULL,
        data_base64 TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS students (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        google_sub TEXT DEFAULT '',
        avatar_url TEXT DEFAULT '',
        password_hash TEXT DEFAULT '',
        plan_tier TEXT DEFAULT 'free',
        student_class TEXT DEFAULT '',
        school_name TEXT DEFAULT '',
        phone TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        last_login_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS student_sessions (
        token TEXT PRIMARY KEY,
        student_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        ip_address TEXT
    );
    CREATE TABLE IF NOT EXISTS cohort_codes (
        code TEXT PRIMARY KEY,
        institution_name TEXT NOT NULL,
        max_uses INTEGER DEFAULT 100,
        used_count INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS student_habits (
        id TEXT PRIMARY KEY,
        student_id TEXT NOT NULL,
        habit_date TEXT NOT NULL,
        study_block_done INTEGER DEFAULT 0,
        finish_ritual_done INTEGER DEFAULT 0,
        reflection_note TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS admin_settings (
        setting_key TEXT PRIMARY KEY,
        setting_value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS portal_items (
        id TEXT PRIMARY KEY,
        target_type TEXT NOT NULL DEFAULT 'student',
        target_user_id TEXT DEFAULT '',
        item_kind TEXT NOT NULL DEFAULT 'offer',
        title TEXT NOT NULL,
        subtitle TEXT DEFAULT '',
        description TEXT DEFAULT '',
        badge_text TEXT DEFAULT '',
        cta_label TEXT DEFAULT '',
        cta_url TEXT DEFAULT '',
        original_price TEXT DEFAULT '',
        discounted_price TEXT DEFAULT '',
        is_active INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS business_finder_submissions (
        id TEXT PRIMARY KEY,
        student_id TEXT,
        participant_name TEXT NOT NULL,
        phone TEXT DEFAULT '',
        email TEXT DEFAULT '',
        company_name TEXT DEFAULT '',
        designation TEXT DEFAULT '',
        city TEXT DEFAULT '',
        address TEXT DEFAULT '',
        readiness_score INTEGER DEFAULT 0,
        attitude_score INTEGER DEFAULT 0,
        education_level TEXT DEFAULT '',
        current_status TEXT DEFAULT '',
        region TEXT DEFAULT '',
        top_education_ideas_json TEXT DEFAULT '[]',
        top_other_ideas_json TEXT DEFAULT '[]',
        dimensions_json TEXT DEFAULT '{}',
        answers_json TEXT DEFAULT '{}',
        result_summary_json TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_attempts_ip ON login_attempts(ip_address, attempted_at);
    CREATE INDEX IF NOT EXISTS idx_submissions_created ON submissions(created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_inquiries_created ON inquiries(created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_videos_order ON videos(order_index ASC, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_photos_order ON photos(order_index ASC, page ASC);
    CREATE INDEX IF NOT EXISTS idx_students_email ON students(email);
    CREATE INDEX IF NOT EXISTS idx_habits_student_date ON student_habits(student_id, habit_date DESC);
    CREATE INDEX IF NOT EXISTS idx_portal_items_target ON portal_items(target_type, target_user_id);
    CREATE INDEX IF NOT EXISTS idx_biz_finder_student ON business_finder_submissions(student_id, created_at DESC);
    """)
    existing_cols = {row[1] for row in cursor.execute("PRAGMA table_info(submissions);").fetchall()}
    if "student_user_id" not in existing_cols:
        cursor.execute("ALTER TABLE submissions ADD COLUMN student_user_id TEXT DEFAULT '';")
    if "is_unlocked" not in existing_cols:
        cursor.execute("ALTER TABLE submissions ADD COLUMN is_unlocked INTEGER DEFAULT 0;")
    student_cols = {row[1] for row in cursor.execute("PRAGMA table_info(students);").fetchall()}
    for col_name, col_def in [
        ("account_type", "TEXT DEFAULT 'student'"),
        ("company_name", "TEXT DEFAULT ''"),
        ("designation", "TEXT DEFAULT ''"),
        ("city", "TEXT DEFAULT ''"),
        ("address", "TEXT DEFAULT ''"),
        ("bio_notes", "TEXT DEFAULT ''"),
    ]:
        if col_name not in student_cols:
            cursor.execute(f"ALTER TABLE students ADD COLUMN {col_name} {col_def};")
    conn.commit()
    conn.close()
    logger.info("Initialized SQLite database tables successfully.")

def _row_to_submission(row: Any) -> Dict[str, Any]:
    """Converts a database row into a full Submission dictionary."""
    def safe_json(val, default):
        if not val:
            return default
        try:
            return json.loads(val)
        except Exception:
            return default

    # Handles both sqlite3.Row and psycopg2 dict
    return {
        "id": row["id"],
        "tier": row["tier"],
        "student_name": row["student_name"],
        "student_class": row["student_class"] or "",
        "school_name": row["school_name"] or "",
        "parent_name": row["parent_name"] or "",
        "parent_phone": row["parent_phone"] or "",
        "parent_email": row["parent_email"] or "",
        "created_at": row["created_at"],
        "academic_score": row["academic_score"],
        "consistency_score": row["consistency_score"],
        "idea_score": row["idea_score"],
        "completion_score": row["completion_score"],
        "execution_gap": row["execution_gap"],
        "consistency_risk": row["consistency_risk"],
        "status": row["status"] or "New Submission",
        "notes": row["notes"] or "",
        "pdf_filename": row["pdf_filename"] or "",
        "pdf_generated": bool(row["pdf_generated"]),
        "performance": safe_json(row["performance_json"], {}),
        "behaviour": safe_json(row["behaviour_json"], {}),
        "strengths": safe_json(row["strengths_json"], []),
        "risks": safe_json(row["risks_json"], []),
        "user_answers": safe_json(row["user_answers_json"], {}),
        "student_user_id": (row["student_user_id"] if "student_user_id" in row.keys() else "") or "",
        "is_unlocked": bool(row["is_unlocked"]) if "is_unlocked" in row.keys() else False,
    }

def _row_to_inquiry(row: Any) -> Dict[str, Any]:
    """Converts a database row into an Inquiry dictionary."""
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"] or "",
        "phone": row["phone"] or "",
        "org": row["org"] or "",
        "program_name": row["program_name"] or "Institutional Consulting",
        "message": row["message"] or "",
        "created_at": row["created_at"],
        "status": row["status"] or "New Inquiry"
    }

def sync_json_backups():
    """Flushes active database state to JSON backup files for portability."""
    try:
        subs = get_all_submissions()
        with open(SUBMISSIONS_JSON, "w", encoding="utf-8") as f:
            json.dump(subs, f, indent=2, ensure_ascii=False)

        inqs = get_all_inquiries()
        with open(INQUIRIES_JSON, "w", encoding="utf-8") as f:
            json.dump(inqs, f, indent=2, ensure_ascii=False)

        cms = get_all_cms_content()
        with open(CMS_CONTENT_JSON, "w", encoding="utf-8") as f:
            json.dump(cms, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning("Could not sync JSON backups: %s", e)

# ------------------------------------------------------------------------------
# CRUD: Submissions
# ------------------------------------------------------------------------------

def get_all_submissions() -> List[Dict[str, Any]]:
    """Loads all submissions ordered by creation timestamp."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT * FROM submissions ORDER BY created_at DESC;")
            rows = cur.fetchall()
            conn.close()
            return [_row_to_submission(r) for r in rows]
        except Exception as e:
            logger.error("Postgres get_all_submissions failed, falling back: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM submissions ORDER BY created_at DESC;")
        rows = cur.fetchall()
        return [_row_to_submission(r) for r in rows]
    finally:
        conn.close()

def get_submission_by_id(report_id: str) -> Optional[Dict[str, Any]]:
    """Fetches a single submission by its report ID."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT * FROM submissions WHERE id = %s;", (report_id,))
            row = cur.fetchone()
            conn.close()
            return _row_to_submission(row) if row else None
        except Exception as e:
            logger.error("Postgres get_submission_by_id failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM submissions WHERE id = ?;", (report_id,))
        row = cur.fetchone()
        return _row_to_submission(row) if row else None
    finally:
        conn.close()

def save_new_submission(data: Dict[str, Any]) -> Dict[str, Any]:
    """Inserts or replaces an assessment record and updates mirror."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    vals = (
        data.get("id"),
        data.get("tier", "senior"),
        data.get("student_name", "Student"),
        data.get("student_class", ""),
        data.get("school_name", ""),
        data.get("parent_name", ""),
        data.get("parent_phone", ""),
        data.get("parent_email", ""),
        data.get("created_at", now_str),
        data.get("academic_score", 85),
        data.get("consistency_score", 50),
        data.get("idea_score", 85),
        data.get("completion_score", 40),
        data.get("execution_gap", max(data.get("idea_score", 85) - data.get("completion_score", 40), 0)),
        data.get("consistency_risk", "MODERATE"),
        data.get("status", "New Submission"),
        data.get("notes", ""),
        data.get("pdf_filename", ""),
        1 if data.get("pdf_generated") else 0,
        json.dumps(data.get("performance", {})),
        json.dumps(data.get("behaviour", {})),
        json.dumps(data.get("strengths", [])),
        json.dumps(data.get("risks", [])),
        json.dumps(data.get("user_answers", {})),
        now_str,
        data.get("student_user_id", "") or "",
        1 if data.get("is_unlocked") else 0,
    )

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM submissions WHERE id = %s;", (data.get("id"),))
            cur.execute("""
            INSERT INTO submissions (
                id, tier, student_name, student_class, school_name,
                parent_name, parent_phone, parent_email, created_at,
                academic_score, consistency_score, idea_score, completion_score,
                execution_gap, consistency_risk, status, notes,
                pdf_filename, pdf_generated,
                performance_json, behaviour_json, strengths_json, risks_json,
                user_answers_json, updated_at, student_user_id, is_unlocked
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s
            );
            """, vals)
            conn.commit()
            conn.close()
            sync_json_backups()
            return data
        except Exception as e:
            logger.error("Postgres save_new_submission failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM submissions WHERE id = ?;", (data.get("id"),))
        cur.execute("""
        INSERT INTO submissions (
            id, tier, student_name, student_class, school_name,
            parent_name, parent_phone, parent_email, created_at,
            academic_score, consistency_score, idea_score, completion_score,
            execution_gap, consistency_risk, status, notes,
            pdf_filename, pdf_generated,
            performance_json, behaviour_json, strengths_json, risks_json,
            user_answers_json, updated_at, student_user_id, is_unlocked
        ) VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?
        );
        """, vals)
        conn.commit()
        sync_json_backups()
        return data
    finally:
        conn.close()

def update_submission(report_id: str, status: Optional[str] = None, notes: Optional[str] = None) -> bool:
    """Updates status or mentorship notes for a submission."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            if status is not None and notes is not None:
                cur.execute("UPDATE submissions SET status = %s, notes = %s, updated_at = %s WHERE id = %s;", (status, notes, now_str, report_id))
            elif status is not None:
                cur.execute("UPDATE submissions SET status = %s, updated_at = %s WHERE id = %s;", (status, now_str, report_id))
            elif notes is not None:
                cur.execute("UPDATE submissions SET notes = %s, updated_at = %s WHERE id = %s;", (notes, now_str, report_id))
            affected = cur.rowcount > 0
            conn.commit()
            conn.close()
            if affected:
                sync_json_backups()
            return affected
        except Exception as e:
            logger.error("Postgres update_submission failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        if status is not None and notes is not None:
            cur.execute("UPDATE submissions SET status = ?, notes = ?, updated_at = ? WHERE id = ?;", (status, notes, now_str, report_id))
        elif status is not None:
            cur.execute("UPDATE submissions SET status = ?, updated_at = ? WHERE id = ?;", (status, now_str, report_id))
        elif notes is not None:
            cur.execute("UPDATE submissions SET notes = ?, updated_at = ? WHERE id = ?;", (notes, now_str, report_id))
        affected = cur.rowcount > 0
        conn.commit()
        if affected:
            sync_json_backups()
        return affected
    finally:
        conn.close()

def update_submission_pdf(report_id: str, pdf_filename: str) -> bool:
    """Updates the generated PDF filename and flag for a submission."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("UPDATE submissions SET pdf_filename = %s, pdf_generated = 1, updated_at = %s WHERE id = %s;", (pdf_filename, now_str, report_id))
            affected = cur.rowcount > 0
            conn.commit()
            conn.close()
            if affected:
                sync_json_backups()
            return affected
        except Exception as e:
            logger.error("Postgres update_submission_pdf failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE submissions SET pdf_filename = ?, pdf_generated = 1, updated_at = ? WHERE id = ?;", (pdf_filename, now_str, report_id))
        affected = cur.rowcount > 0
        conn.commit()
        if affected:
            sync_json_backups()
        return affected
    finally:
        conn.close()

def db_insert_or_replace_submission_raw(cursor: Any, r: Dict[str, Any]):
    """Compatibility helper to insert or replace submission using an existing cursor."""
    save_new_submission(r)

def db_insert_or_replace_inquiry_raw(cursor: Any, r: Dict[str, Any]):
    """Compatibility helper to insert or replace inquiry using an existing cursor."""
    save_new_inquiry(r)

def delete_submission(report_id: str) -> bool:
    """Permanently deletes a submission."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM submissions WHERE id = %s;", (report_id,))
            affected = cur.rowcount > 0
            conn.commit()
            conn.close()
            if affected:
                sync_json_backups()
            return affected
        except Exception as e:
            logger.error("Postgres delete_submission failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM submissions WHERE id = ?;", (report_id,))
        affected = cur.rowcount > 0
        conn.commit()
        if affected:
            sync_json_backups()
        return affected
    finally:
        conn.close()


def delete_all_submissions() -> int:
    """Permanently deletes all assessment submissions and refreshes JSON backups."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM submissions;")
            affected = max(0, int(cur.rowcount or 0))
            conn.commit()
            conn.close()
            sync_json_backups()
            return affected
        except Exception as e:
            logger.error("Postgres delete_all_submissions failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM submissions WHERE 1=1;")
        affected = max(0, int(cur.rowcount or 0))
        conn.commit()
        sync_json_backups()
        return affected
    finally:
        conn.close()

# ------------------------------------------------------------------------------
# CRUD: Inquiries
# ------------------------------------------------------------------------------

def get_all_inquiries() -> List[Dict[str, Any]]:
    """Loads all client and institutional inquiries."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT * FROM inquiries ORDER BY created_at DESC;")
            rows = cur.fetchall()
            conn.close()
            return [_row_to_inquiry(r) for r in rows]
        except Exception as e:
            logger.error("Postgres get_all_inquiries failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM inquiries ORDER BY created_at DESC;")
        rows = cur.fetchall()
        return [_row_to_inquiry(r) for r in rows]
    finally:
        conn.close()

def get_inquiry_by_id(inquiry_id: str) -> Optional[Dict[str, Any]]:
    """Fetches a single inquiry by its ID."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT * FROM inquiries WHERE id = %s;", (inquiry_id,))
            row = cur.fetchone()
            conn.close()
            return _row_to_inquiry(row) if row else None
        except Exception as e:
            logger.error("Postgres get_inquiry_by_id failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM inquiries WHERE id = ?;", (inquiry_id,))
        row = cur.fetchone()
        return _row_to_inquiry(row) if row else None
    finally:
        conn.close()

def save_new_inquiry(data: Dict[str, Any]) -> Dict[str, Any]:
    """Inserts a new client inquiry and updates mirrors."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    vals = (
        data.get("id"),
        data.get("name", "Client"),
        data.get("email", ""),
        data.get("phone", ""),
        data.get("org", ""),
        data.get("program_name", "Institutional Consulting"),
        data.get("message", ""),
        data.get("created_at", now_str),
        data.get("status", "New Inquiry"),
        now_str
    )

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM inquiries WHERE id = %s;", (data.get("id"),))
            cur.execute("""
            INSERT INTO inquiries (
                id, name, email, phone, org, program_name, message, created_at, status, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """, vals)
            conn.commit()
            conn.close()
            sync_json_backups()
            return data
        except Exception as e:
            logger.error("Postgres save_new_inquiry failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM inquiries WHERE id = ?;", (data.get("id"),))
        cur.execute("""
        INSERT INTO inquiries (
            id, name, email, phone, org, program_name, message, created_at, status, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, vals)
        conn.commit()
        sync_json_backups()
        return data
    finally:
        conn.close()

def update_inquiry(inquiry_id: str, status: str) -> bool:
    """Updates status for an inquiry."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("UPDATE inquiries SET status = %s, updated_at = %s WHERE id = %s;", (status, now_str, inquiry_id))
            affected = cur.rowcount > 0
            conn.commit()
            conn.close()
            if affected:
                sync_json_backups()
            return affected
        except Exception as e:
            logger.error("Postgres update_inquiry failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE inquiries SET status = ?, updated_at = ? WHERE id = ?;", (status, now_str, inquiry_id))
        affected = cur.rowcount > 0
        conn.commit()
        if affected:
            sync_json_backups()
        return affected
    finally:
        conn.close()

def delete_inquiry(inquiry_id: str) -> bool:
    """Permanently deletes an inquiry."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM inquiries WHERE id = %s;", (inquiry_id,))
            affected = cur.rowcount > 0
            conn.commit()
            conn.close()
            if affected:
                sync_json_backups()
            return affected
        except Exception as e:
            logger.error("Postgres delete_inquiry failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM inquiries WHERE id = ?;", (inquiry_id,))
        affected = cur.rowcount > 0
        conn.commit()
        if affected:
            sync_json_backups()
        return affected
    finally:
        conn.close()

# ------------------------------------------------------------------------------
# Security: Session Management & Rate Limiting
# ------------------------------------------------------------------------------

def record_login_attempt(ip_address: str, success: bool):
    """Logs an authentication attempt for IP brute-force protection."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("INSERT INTO login_attempts (ip_address, attempted_at, success) VALUES (%s, %s, %s);", (ip_address, now_str, 1 if success else 0))
            conn.commit()
            conn.close()
            return
        except Exception as e:
            logger.error("Postgres record_login_attempt failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO login_attempts (ip_address, attempted_at, success) VALUES (?, ?, ?);", (ip_address, now_str, 1 if success else 0))
        conn.commit()
    finally:
        conn.close()

def is_ip_locked(ip_address: str, max_failures: int = 5, window_minutes: int = 15) -> bool:
    """Checks whether an IP has exceeded failed login threshold within time window."""
    cutoff = (datetime.now() - timedelta(minutes=window_minutes)).strftime("%Y-%m-%d %H:%M:%S")

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) as failed_count FROM login_attempts WHERE ip_address = %s AND attempted_at >= %s AND success = 0;", (ip_address, cutoff))
            res = cur.fetchone()
            conn.close()
            return res["failed_count"] >= max_failures
        except Exception as e:
            logger.error("Postgres is_ip_locked failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) as failed_count FROM login_attempts WHERE ip_address = ? AND attempted_at >= ? AND success = 0;", (ip_address, cutoff))
        res = cur.fetchone()
        return res["failed_count"] >= max_failures
    finally:
        conn.close()

def create_admin_session(token: str, username: str, expires_in_hours: int = 4, ip_address: str = "") -> str:
    """Persists a new cryptographic session token with an expiration timestamp."""
    now = datetime.now()
    created_at = now.strftime("%Y-%m-%d %H:%M:%S")
    expires_at = (now + timedelta(hours=expires_in_hours)).strftime("%Y-%m-%d %H:%M:%S")

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM admin_sessions WHERE token = %s;", (token,))
            cur.execute("""
            INSERT INTO admin_sessions (token, username, created_at, expires_at, last_activity, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s);
            """, (token, username, created_at, expires_at, created_at, ip_address))
            conn.commit()
            conn.close()
            return token
        except Exception as e:
            logger.error("Postgres create_admin_session failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        INSERT OR REPLACE INTO admin_sessions (token, username, created_at, expires_at, last_activity, ip_address)
        VALUES (?, ?, ?, ?, ?, ?);
        """, (token, username, created_at, expires_at, created_at, ip_address))
        conn.commit()
        return token
    finally:
        conn.close()

_ADMIN_SESSION_LOCK = threading.Lock()
_ADMIN_SESSION_CACHE: Dict[str, Tuple[datetime, float]] = {}


def validate_admin_session(token: str) -> bool:
    """Validates session token existence & expiry, caching valid sessions briefly and throttling activity writes."""
    if not token:
        return False
    now_dt = datetime.now()
    now_mono = time.monotonic()

    with _ADMIN_SESSION_LOCK:
        cached = _ADMIN_SESSION_CACHE.get(token)
        if cached:
            exp_dt, last_check_mono = cached
            if now_dt < exp_dt and (now_mono - last_check_mono) < 15.0:
                return True

    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    if is_postgres_configured():
        for _attempt in range(2):
            conn = None
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute("SELECT expires_at, last_activity FROM admin_sessions WHERE token = %s AND expires_at > %s;", (token, now_str))
                row = cur.fetchone()
                if row:
                    # Throttle last_activity DB write to at most once every 60s
                    should_touch = True
                    try:
                        prev_act = datetime.strptime(str(row.get("last_activity") or ""), "%Y-%m-%d %H:%M:%S")
                        if (now_dt - prev_act).total_seconds() < 60:
                            should_touch = False
                    except Exception:
                        pass
                    if should_touch:
                        cur.execute("UPDATE admin_sessions SET last_activity = %s WHERE token = %s;", (now_str, token))
                        conn.commit()
                    try:
                        exp_dt = datetime.strptime(str(row["expires_at"]), "%Y-%m-%d %H:%M:%S")
                        with _ADMIN_SESSION_LOCK:
                            _ADMIN_SESSION_CACHE[token] = (exp_dt, now_mono)
                    except Exception:
                        pass
                    return True
                with _ADMIN_SESSION_LOCK:
                    _ADMIN_SESSION_CACHE.pop(token, None)
                return False
            except Exception as e:
                if conn and hasattr(conn, "mark_broken"):
                    conn.mark_broken()
                logger.error("Postgres validate_admin_session failed: %s", e)
            finally:
                if conn:
                    conn.close()

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT expires_at, last_activity FROM admin_sessions WHERE token = ? AND expires_at > ?;", (token, now_str))
        row = cur.fetchone()
        if row:
            should_touch = True
            try:
                prev_act = datetime.strptime(str(row["last_activity"] or ""), "%Y-%m-%d %H:%M:%S")
                if (now_dt - prev_act).total_seconds() < 60:
                    should_touch = False
            except Exception:
                pass
            if should_touch:
                cur.execute("UPDATE admin_sessions SET last_activity = ? WHERE token = ?;", (now_str, token))
                conn.commit()
            try:
                exp_dt = datetime.strptime(str(row["expires_at"]), "%Y-%m-%d %H:%M:%S")
                with _ADMIN_SESSION_LOCK:
                    _ADMIN_SESSION_CACHE[token] = (exp_dt, now_mono)
            except Exception:
                pass
            return True
        with _ADMIN_SESSION_LOCK:
            _ADMIN_SESSION_CACHE.pop(token, None)
        return False
    finally:
        conn.close()

def delete_admin_session(token: str):
    """Revokes an admin session token."""
    if not token:
        return
    with _ADMIN_SESSION_LOCK:
        _ADMIN_SESSION_CACHE.pop(token, None)

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM admin_sessions WHERE token = %s;", (token,))
            conn.commit()
            conn.close()
            return
        except Exception as e:
            logger.error("Postgres delete_admin_session failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM admin_sessions WHERE token = ?;", (token,))
        conn.commit()
    finally:
        conn.close()

# ------------------------------------------------------------------------------
# CMS & Visual Section Engine
# ------------------------------------------------------------------------------

DEFAULT_CMS_DATA: Dict[str, Any] = {
    "brand": {
        "institution_name": "Dodia Academy",
        "display_name": "Mr. Tushar Dodia",
        "navbar_brand_title": "TUSHAR DODIA",
        "navbar_tagline": "STRATEGIST · MENTOR · EDUCATIONIST",
        "logo_url": "/static/img/logo.png",
        "single_qualification": "CFA (USA)",
        "show_qualification": True,
        "tagline": "Modern Strategy. Ancient Wisdom."
    },
    "announcement": {
        "enabled": True,
        "badge": "ADMISSIONS 2026-27",
        "message": "Executive Leadership & Student Diagnostic Assessments Open for 2026-2027 Cohort",
        "link_text": "Book Assessment",
        "link_url": "/assessment",
        "theme": "saffron"  # 'saffron' | 'royal' | 'gold'
    },
    "hero": {
        "title": "Modern Strategy.<br><span class=\"gold-gradient\">Ancient Wisdom.</span>",
        "subtitle": "Empowering executive boardrooms, cooperative banking leaders, educators, and ambitious students through quantitative discipline and timeless Indian philosophical principles. Led personally by <strong>Mr. Tushar Dodia</strong> (Director, Dhanpragati Urban Nidhi Ltd).",
        "primary_cta_label": "Explore Programs",
        "primary_cta_link": "/services",
        "secondary_cta_label": "Consult with Tushar Sir",
        "secondary_cta_link": "",
        "tagline_credentials": "CFA (USA) · Quantitative Strategy & Human Development",
        "cred_1": "Ex-Citicorp, FIS & Persistent",
        "cred_2": "CFA (USA) · Quantitative Finance",
        "cred_3": "Director, Dhanpragati Nidhi Ltd",
        "stat_learners": "85000",
        "stat_learners_label": "Learners & Video Viewers",
        "stat_director_badge": "MCA Registered",
        "stat_director_din": "10265315",
        "photo_url": "/static/img/tushar_dodia/hero_portrait.jpg"
    },
    "bio": {
        "heading": "Leadership Transcends Spreadsheets",
        "quote": "True leadership is not measured in spreadsheets alone — it is forged in character.",
        "summary_p1": "I spent 8 years in the corporate financial nerve centers of Mumbai and Pune — engineering enterprise software at Persistent Systems, optimizing payment networks at FIS Global, and commanding financial workflows at Citicorp.",
        "summary_p2": "That realization brought me back to Maharashtra to establish Dodia Academy of Education & Human Development, blending analytical rigor with emotional stability and ethical grounding.",
        "photo_url": "/static/img/tushar_dodia/profile_slide2.jpg",
        "badge": "LEADERSHIP ESSENCE",
        "overlay_title": "Bridging Wall Street Analytics & Ancient Values",
        "overlay_sub": "Directorship · Financial Risk Management · Youth Transformation",
        "card1_title": "Financial & Analytical Specialization",
        "card1_desc": "Chartered Financial Analyst (CFA, USA)",
        "card2_title": "Corporate Governance",
        "card2_desc": "Director DIN: 10265315 · Dhanpragati Nidhi Ltd",
        "cta_primary_label": "Read My Complete Journey",
        "cta_primary_link": "/about",
        "cta_secondary_label": "Chat with Tushar Sir"
    },
    "home_page": {
        "quote_strip_text": "सुंदरता सिर्फ नजरों को आकर्षित करती है, पर व्यक्तित्व दिल को छू लेती है।",
        "quote_strip_author": "— Mr. Tushar Dodia",
        "quote_strip_avatar": "/static/img/tushar_dodia/hero_avatar.jpg",
        "wisdom_heading": "Ancient Wisdom Foundations in Modern Practice",
        "diagnosis_badge": "Student Diagnostic Center",
        "diagnosis_heading": "Student Psychometric & Career Diagnosis",
        "diagnosis_desc": "Dedicated diagnostic evaluations for School Students (Junior & Senior) and Junior/Senior College youth — sign in to unlock your assessment & Top 5+ matched career pathways.",
        "diagnosis_cta_label": "Open Student Diagnosis Center",
        "programs_heading": "Institutional Programs Led by Tushar Sir",
        "video_cta_label": "Explore Video Wisdom Vault",
        "final_cta_heading": "Connect Directly with Mr. Tushar Dodia",
        "final_cta_desc": "Whether you represent a financial institution seeking executive leadership development, a school/college organizing student bootcamps, or a parent seeking 1-on-1 psychometric guidance for your child — reach out directly.",
        "final_cta_primary_label": "WhatsApp Direct Consultation",
        "final_cta_primary_link": "",
        "final_cta_secondary_label": "Explore Programs",
        "final_cta_secondary_link": "/services",
        "mosaic_cards": [
            {
                "tag": "Corporate Banking",
                "caption": "69 Branch Managers & 400+ Staff Trained @ Rajarshi Shahu Multistate Bank",
                "image_url": "/static/img/tushar_dodia/bank_training_69mgrs.jpg"
            },
            {
                "tag": "Higher Education",
                "caption": "Teaching Mergers & Acquisitions and Valuation to MBA Scholars @ LPU Punjab",
                "image_url": "/static/img/tushar_dodia/lpu_university.jpg"
            },
            {
                "tag": "Experiential Training",
                "caption": "\"Training Through Trekking\" in Nature with Future Doctors (SRC BAMS)",
                "image_url": "/static/img/tushar_dodia/outdoor_trekking.jpg"
            },
            {
                "tag": "Inclusive Education",
                "caption": "Empowering Speech & Hearing Impaired Students — \"Learning Joy Without Words\"",
                "image_url": "/static/img/tushar_dodia/special_children.jpg"
            },
            {
                "tag": "State Honors",
                "caption": "Mahesh Idol State Felicitation at Balgandharva Rangmandir, Pune",
                "image_url": "/static/img/tushar_dodia/felicitation_pune.jpg"
            },
            {
                "tag": "Parent Mentorship",
                "caption": "\"Wise Parents Build Strong Futures\" — 2-Hour Intensive @ Adarsh Convent",
                "image_url": "/static/img/tushar_dodia/parenting_seminar.jpg"
            }
        ]
    },
    "philosophy": {
        "signature_quote": "सुंदरता सिर्फ नजरों को आकर्षित करती है, पर व्यक्तित्व दिल को छू लेती है।",
        "signature_author": "MR. TUSHAR DODIA",
        "ram_title": "Lord Ram: The Maryada",
        "ram_desc": "Maryada, servant leadership, and unyielding duty in institutional governance.",
        "krishna_title": "Lord Krishna: Dynamic Realpolitik",
        "krishna_desc": "Gita 2.47 Nishkama Karma, dynamic strategy, and overcoming execution gaps.",
        "shivaji_title": "Chhatrapati Shivaji Maharaj: Grounded Grit",
        "shivaji_desc": "Mawala empowerment, moral fortitude, and 'Training Through Trekking' in Sahyadri.",
        "tripillar_heading": "The Tri-Pillar Human Architecture",
        "tripillar_sub": "Synthesizing corporate quantitative discipline, emotional mastery, and timeless Indian philosophical principles.",
        "iq_title": "Intellectual Rigor (IQ)",
        "iq_desc": "Rooted in CFA/FRM quantitative frameworks, computer science systems thinking, and structured financial analysis.",
        "eq_title": "Emotional Balance (EQ)",
        "eq_desc": "Grounding high achievers with stress resilience, anger management, and authentic communication.",
        "sq_title": "Spiritual / Ethical Core (SQ)",
        "sq_desc": "Connecting daily execution with moral integrity, family harmony, and servant leadership."
    },
    "about_page": {
        "hero_title": "Mr. Tushar Jagdish Dodia",
        "hero_badge": "Leadership & Mentorship Profile",
        "hero_subtitle": "Educationist, Motivational Speaker, Quantitative Risk Specialist & Founding Director of Dhanpragati Urban Nidhi Limited.",
        "story_heading": "From Citicorp High Finance to Grassroots Transformation",
        "story_p1": "Mr. Tushar Dodia represents a rare convergence in Indian education and corporate leadership: an elite quantitative finance technocrat who deeply reveres classical Indian philosophy and civilizational ethos.",
        "story_p2": "After earning a Gold Medal in Computer Engineering and completing his MBA in Finance with a prestigious CFA Scholarship from Mumbai University, he achieved dual global professional benchmarks: the CFA (Chartered Financial Analyst, USA) and FRM (Financial Risk Manager, USA). He spent 8 years commanding software development and financial analytics at Persistent Systems Pune, Fidelity Information Services (FIS) Mumbai, and as a Finance Manager at Citicorp.",
        "director_title": "Dhanpragati Urban Nidhi Limited",
        "director_cin": "CIN: U64990MH2023PLN407987",
        "director_din": "10265315",
        "director_mandate": "Cooperative & Micro-Savings — Promoting grassroot financial thrift",
        "timeline_heading": "Career & Leadership Milestones",
        "timeline_subtitle": "A decade of engineering, Wall Street financial risk modeling, and youth transformation.",
        "awards_heading": "Awards & Felicitations",
        "awards_subtitle": "Honoured across prestigious stages in Maharashtra for contributions to education and society.",
        "cta_heading": "Schedule an Institutional Keynote or Board Advisory",
        "cta_desc": "Mr. Tushar Dodia accepts select keynote, board advisory, faculty development, and bank manager training engagements across India."
    },
    "services_page": {
        "hero_title": "Programs Engineered for Real Institutional Impact",
        "hero_badge": "Executive Consulting & Institutional Capacity Building",
        "hero_subtitle": "Quantitative discipline, corporate operational standards, and emotional grounding delivered personally by Mr. Tushar Dodia for cooperative banks, academic institutions, and student cohorts.",
        "trekking_title": "Training Through Trekking",
        "trekking_desc": "Experiential leadership workshops conducted in nature's rugged classrooms. Designed for medical students, management batches, and youth leaders to build physical grit, team reliance, and intuitive clarity.",
        "trekking_quote": "We forgot the trail during the trek, yet came back richer — with clarity, confidence, and calm. Life's best lessons are rarely found on marked routes. Lost the path. Found perspective.",
        "counselling_title": "1-on-1 Career & Parent Counselling",
        "counselling_desc": "Personalized in-depth debriefing session based on the student's 8-page psychometric diagnostic report. Tushar Sir sits directly with the student and parents to align expectations, eliminate toxic pressure, and design a customized daily execution calendar.",
        "curriculum_heading": "Complete Institutional Curriculum Topics",
        "curriculum_sub": "Curriculum modularity allows colleges, schools, and corporate bodies to select specific modules for customized half-day or multi-day interventions."
    },
    "assessment_section": {
        "badge": "Personally Evaluated by Mr. Tushar Dodia",
        "heading": "The 8-Page Comprehensive Psychometric Report",
        "quote": "Unlike generic computer tests that hand you a 1-paragraph automated score, I personally analyze the 75 behavioral parameters of your child to reveal the invisible execution bottlenecks holding them back.",
        "feature1_title": "Starter vs. Finisher Execution Funnel",
        "feature1_desc": "Tracks Idea Spark (92%) → Initial Planning (74%) → Execution (48%) → Final Completion (28%).",
        "feature2_title": "Consistency & Distraction Risk Index",
        "feature2_desc": "Measures high academic capacity against phone addiction, procrastination, and dopamine loops.",
        "feature3_title": "Personal Mentorship Letter to Parents (Page 8)",
        "feature3_desc": "Direct handwritten-style verdict giving parents concrete tactical steps to protect their child's future."
    },
    "videos_page": {
        "hero_title": "Video Wisdom Vault & \"2 Mins Thought\"",
        "hero_badge": "85,000+ Viewers · \"2 Mins Thought\" with Tushar Sir",
        "hero_subtitle": "Explore curated video episodes addressing psychological resilience, Ramayana & Mahabharata leadership lessons, study strategies, and cooperative banking excellence.",
        "section_title": "Explore Video Archives",
        "section_subtitle": "Search or filter curated video episodes by topic and category."
    },
    "tests_config": {
        "hero_title": "Student Diagnostic Center & Psychometric Assessment",
        "hero_subtitle": "A diagnostic framework designed by Mr. Tushar Dodia to uncover cognitive strengths, behavioural patterns, execution gaps, and minimum 5 tailored career pathways.",
        "circular_heading": "Official Academy Circular to Students & Parents",
        "circular_body": "Please sign in and complete the assessment appropriate for your academic or executive track. Every diagnostic captures learning or work style, execution bottlenecks, and personalized recommendations reviewed under Dodia Academy standards. Student and Business portals remain strictly separated.",
        "circular_quote": "शुरुआत strong करो — और इस बार Finish भी करो।",
        "cards": [
            {
                "id": "swot5",
                "title": "Quick 5-Question SWOT Snapshot",
                "badge": "INSTANT 10% SWOT PREVIEW",
                "duration": "5 Questions · Online Only",
                "description": "Complimentary 5-question check giving free users an immediate 10% online SWOT glimpse of their focus & execution pattern (online summary only, no PDF).",
                "is_active": True
            },
            {
                "id": "junior",
                "title": "Junior Psychometric Assessment",
                "badge": "CLASSES 1–6 (AGE 4–11)",
                "duration": "79 Diagnostic Pillars",
                "description": "Designed for young learners to decode natural learning styles (VARK), curiosity triggers, screen habits, and parent guidance.",
                "is_active": True
            },
            {
                "id": "senior",
                "title": "Senior Psychometric Assessment",
                "badge": "CLASSES 7–10 (AGE 12–16)",
                "duration": "75 Diagnostic Pillars",
                "description": "Comprehensive high-school evaluation measuring academic grit, smartphone distraction, Starter-vs-Finisher execution gap, and Top 5+ career paths.",
                "is_active": True
            },
            {
                "id": "college",
                "title": "Junior & Senior College Diagnostic",
                "badge": "11TH–12TH & COLLEGE (AGE 16–22)",
                "duration": "College Career & Focus Track",
                "description": "Built for Junior College (11th–12th) and Senior College undergraduates to align entrance focus, deep execution habits, and Top 5+ career/industry tracks.",
                "is_active": True
            },
            {
                "id": "business",
                "title": "Business, Job & Executive Psychometric",
                "badge": "BUSINESS & PROFESSIONALS",
                "duration": "75 Universal Questions",
                "description": "Universal diagnostic for Business Owners, Job Switchers & Aspiring Founders covering cashflow health, delegation risk, mindset & Top 6 sector/career paths.",
                "is_active": True
            }
        ]
    },
    "gallery_page": {
        "hero_title": "Visual Evidence of Transformation",
        "hero_badge": "100-Slide Documentary Portfolio · Mr. Tushar Dodia in Action",
        "hero_subtitle": "Explore high-resolution documentary photographs covering corporate bank leadership, university lectures, parenting seminars, and national felicitations across Maharashtra and India.",
        "mosaic_heading": "Mr. Tushar Dodia in Action",
        "mosaic_subtitle": "Real on-ground moments across corporate boardrooms, university auditoriums, youth bootcamps, and wilderness camps."
    },
    "footer": {
        "brand_name": "TUSHAR DODIA",
        "brand_title": "CFA (USA) · FOUNDER & DIRECTOR",
        "quote": "सुंदरता सिर्फ नजरों को आकर्षित करती है, पर व्यक्तित्व दिल को छू लेती है।",
        "tagline": "Bridging modern quantitative strategy with classical Ramayana servant leadership & Mahabharata situational clarity.",
        "copyright": "© 2026 Dodia Academy of Education & Human Development. All rights reserved.",
        "disclaimer": "Confidential Diagnostic Frameworks. Evaluated Personally by Mr. Tushar Dodia."
    },
    "programs": [
        {
            "id": "banking",
            "title": "Cooperative Bank & Branch Manager Leadership",
            "category": "FLAGSHIP CORPORATE MODULE",
            "original_fee": "₹50,000",
            "fee": "₹35,000",
            "discount_badge": "30% OFF",
            "show_price": True,
            "duration": "2-Day Executive Intensive",
            "audience": "Branch Managers, Credit Officers & Senior Banking Staff",
            "description": "Designed specifically for rural, urban, and multistate cooperative credit societies and banks. Bridges modern financial risk management with empathetic customer relations and ethical recovery governance.",
            "image_url": "/static/img/tushar_dodia/bank_training_stage.jpg",
            "features": [
                "Non-Adversarial NPA Recovery & borrower trust preservation",
                "Branch Culture Transformation & inter-branch conflict resolution",
                "Stress & Anger Regulation under audit and target pressures",
                "Proven across 69 Branch Managers @ Rajarshi Shahu Multistate Bank"
            ],
            "cta_label": "Inquire with Tushar Sir",
            "cta_link": "",
            "is_active": True,
            "order_index": 1
        },
        {
            "id": "teachers",
            "title": "Teacher Faculty & Pedagogy Excellence",
            "category": "FACULTY EMPOWERMENT",
            "original_fee": "₹48,000",
            "fee": "₹35,000",
            "discount_badge": "27% OFF",
            "show_price": True,
            "duration": "1-Day Full Immersion Workshop",
            "audience": "School & Junior College Educators, Principals & Trustees",
            "description": "Teachers are the emotional spine of any school. This workshop equips educators with contemporary pedagogical techniques, digital teaching competencies, and empathetic student engagement.",
            "image_url": "/static/img/tushar_dodia/nagpur_girls_seminar.jpg",
            "features": [
                "Dynamic Classroom Engagement & flipped-learning mastery",
                "Social-Emotional Learning (SEL) & distress recognition",
                "Digital tool adoption and interactive classroom presentation",
                "Educator self-care, vocal stamina and burnout prevention"
            ],
            "cta_label": "Inquire for School Workshop",
            "cta_link": "",
            "is_active": True,
            "order_index": 2
        },
        {
            "id": "students",
            "title": "Student Personality & Career Mastery",
            "category": "YOUTH TRANSFORMATION",
            "original_fee": "₹45,000",
            "fee": "₹30,000",
            "discount_badge": "33% OFF",
            "show_price": True,
            "duration": "2-Day High-Impact Bootcamp",
            "audience": "High School, 11th-12th & Undergraduate Students",
            "description": "A full-immersion bootcamp designed for secondary schools, junior colleges, and degree institutes. Blends communication poise with practical career clarity and emotional resilience.",
            "image_url": "/static/img/tushar_dodia/student_workshop.jpg",
            "features": [
                "Public Speaking, Spoken English poise and stage drill mastery",
                "Group Discussion, Personal Interview and resume structure",
                "Digital dopamine detox & time-blocking protocols",
                "Strategic career mapping across Science, Engineering, Medicine & CFA"
            ],
            "cta_label": "Inquire for Student Bootcamp",
            "cta_link": "",
            "is_active": True,
            "order_index": 3
        },
        {
            "id": "counselling",
            "title": "1-on-1 Career & Parent Diagnostic Counselling",
            "category": "INDIVIDUAL MENTORSHIP",
            "original_fee": "₹500 / Hour",
            "fee": "₹150 / Hour",
            "discount_badge": "70% OFF",
            "show_price": True,
            "duration": "60 Minutes Personalized Consultation",
            "audience": "Students & Parents seeking clarity and alignment",
            "description": "Personalized in-depth debriefing session based on the student's psychometric diagnostic report. Tushar Sir sits directly with the student and parents to align expectations and design a daily execution calendar.",
            "image_url": "/static/img/tushar_dodia/hero_square.jpg",
            "features": [
                "Deep dive into candidate's psychometric diagnostic report",
                "Actionable resolution of Idea Spark vs. Execution Completion Gap",
                "Stream alignment (NEET, JEE, CA/CS, Design, Humanities)",
                "Constructive emotional resolution to remove toxic academic anxiety"
            ],
            "cta_label": "Book 1-on-1 Appointment",
            "cta_link": "",
            "is_active": True,
            "order_index": 4
        }
    ],
    "trusted_leaders": {
        "section_heading": "Trusted by Leading Financial Institutions, Universities & Schools",
        "leaders": [
            {
                "id": "rajarshi",
                "name": "Rajarshi Shahu Bank",
                "subtitle": "69 Managers Trained",
                "logo_url": "",
                "icon": "fa-building-columns",
                "is_active": True
            },
            {
                "id": "lpu",
                "name": "LPU Punjab",
                "subtitle": "MBA M&A Faculty",
                "logo_url": "",
                "icon": "fa-graduation-cap",
                "is_active": True
            },
            {
                "id": "buldhana_urban",
                "name": "Buldhana Urban Co-op Society",
                "subtitle": "Institutional Leadership",
                "logo_url": "",
                "icon": "fa-scale-balanced",
                "is_active": True
            },
            {
                "id": "src_bams",
                "name": "SRC BAMS Medical College",
                "subtitle": "Training Through Trekking",
                "logo_url": "",
                "icon": "fa-user-doctor",
                "is_active": True
            }
        ]
    },
    "event_popup": {
        "enabled": False,
        "badge": "UPCOMING LIVE EVENT",
        "title": "Upcoming Workshop & Executive Seminar",
        "subtitle": "Limited seats available for students, parents, and institutional leaders.",
        "event_date": "",
        "poster_url": "/static/img/tushar_dodia/parenting_seminar.jpg",
        "cta_label": "Register / Book Seat on WhatsApp",
        "cta_url": "https://wa.me/917741823212?text=Hello%20Tushar%20Sir%2C%20I%20would%20like%20to%20register%20for%20the%20upcoming%20event",
        "show_frequency": "once_per_session",
        "version": "1"
    },
    "homepage_sections": [
        {
            "id": "announcement",
            "name": "Announcement Ribbon",
            "desc": "Top notification bar for active cohorts and urgent alerts",
            "is_visible": True,
            "order_index": 1
        },
        {
            "id": "hero",
            "name": "Hero Banner",
            "desc": "Primary value proposition, mentor portrait, and core CTAs",
            "is_visible": True,
            "order_index": 2
        },
        {
            "id": "credentials",
            "name": "Credentials & Client Trust Strip",
            "desc": "Institutional trust badges and corporate client highlights",
            "is_visible": True,
            "order_index": 3
        },
        {
            "id": "about_preview",
            "name": "About Mentor Spotlight",
            "desc": "Biographical summary, academic pedigree, and tri-pillar philosophy",
            "is_visible": True,
            "order_index": 4
        },
        {
            "id": "gallery_preview",
            "name": "Photo Gallery Showcase",
            "desc": "On-ground photos of workshops, university lectures, and treks",
            "is_visible": True,
            "order_index": 5
        },
        {
            "id": "pillars",
            "name": "Tri-Pillar & Ancient Wisdom Framework",
            "desc": "IQ + EQ + SQ architecture and Ram, Krishna, Shivaji Maharaj modules",
            "is_visible": True,
            "order_index": 6
        },
        {
            "id": "programs",
            "name": "Programs & Services Grid",
            "desc": "Featured executive and student training program cards",
            "is_visible": True,
            "order_index": 7
        },
        {
            "id": "video_vault_preview",
            "name": "YouTube Video Vault Preview",
            "desc": "Featured video masterclasses from @TusharDodia",
            "is_visible": True,
            "order_index": 8
        },
        {
            "id": "contact_strip",
            "name": "Direct Consultation CTA Banner",
            "desc": "Bottom direct WhatsApp consultation and inquiry callout",
            "is_visible": True,
            "order_index": 9
        }
    ],
    "contact": {
        "phone": "+91 7741823212",
        "whatsapp": "917741823212",
        "email": "tushar.dodia235@gmail.com",
        "address": "Dodia Academy Head Office, Buldhana, Maharashtra 443001, India",
        "head_office_map_url": "https://www.google.com/maps?q=Buldhana,+Maharashtra+443001,+India&output=embed",
        "head_office_map_title": "Head Office — Buldhana, Maharashtra",
        "director_din": "10265315",
        "youtube_channel": "https://www.youtube.com/@TusharDodia",
        "instagram_handle": "https://www.instagram.com/2minsthought",
        "linkedin_profile": "https://www.linkedin.com/in/tushar-dodia-b4535651",
        "facebook_profile": "https://www.facebook.com/share/17kx2XH1wQ/",
        "hero_title": "Initiate an Institutional Dialogue",
        "hero_badge": "Direct Access to Executive Office",
        "hero_subtitle": "Connect directly with Mr. Tushar Dodia for cooperative banking workshops, school/college personality seminars, or individual psychometric debriefs.",
        "form_heading": "Send an Inquiry",
        "form_desc": "Fill the form below and Mr. Tushar Dodia or his executive team will respond within 24 hours.",
        "desk_title": "Dodia Academy of Education & Human Development",
        "desk_desc": "Serving institutions across Maharashtra, Pune, Mumbai, Punjab, and pan-India with research-backed educational frameworks.",
        "google_form_webhook_key": "dodia-gform-sync-2026"
    }
}

def _normalize_homepage_sections(sections: Any) -> List[Dict[str, Any]]:
    """Filters retired Home sections (assessment_cta) and ensures new sections (pillars) appear."""
    defaults = copy.deepcopy(DEFAULT_CMS_DATA["homepage_sections"])
    if not isinstance(sections, list):
        return defaults
    cleaned = [copy.deepcopy(s) for s in sections if isinstance(s, dict) and s.get("id") and s.get("id") != "assessment_cta"]
    seen = {s["id"] for s in cleaned}
    for d in defaults:
        if d["id"] not in seen:
            cleaned.append(d)
    return sorted(cleaned, key=lambda x: x.get("order_index", 999))


_CMS_CACHE_LOCK = threading.Lock()
_CMS_CACHE: Optional[Dict[str, Any]] = None


def invalidate_cms_cache():
    """Clears the in-memory CMS snapshot after Admin updates or resets."""
    global _CMS_CACHE
    with _CMS_CACHE_LOCK:
        _CMS_CACHE = None


def get_cms_section(section_key: str) -> Any:
    """
    Fetches a specific CMS section from the cached CMS snapshot (merged with official defaults).
    """
    all_cms = get_all_cms_content()
    if section_key in all_cms:
        return copy.deepcopy(all_cms[section_key])
    return copy.deepcopy(DEFAULT_CMS_DATA.get(section_key, {}))

def save_cms_section(section_key: str, data: Any) -> bool:
    """
    Persists a CMS section to the active database (Postgres/SQLite)
    and synchronizes to dossier/cms_content.json.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    content_json = json.dumps(data, ensure_ascii=False)

    success = False
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("""
            INSERT INTO cms_content (section_key, content_json, updated_at)
            VALUES (%s, %s, %s)
            ON CONFLICT (section_key) DO UPDATE
            SET content_json = EXCLUDED.content_json, updated_at = EXCLUDED.updated_at;
            """, (section_key, content_json, now_str))
            conn.commit()
            conn.close()
            success = True
        except Exception as e:
            logger.error("Postgres save_cms_section failed for '%s': %s", section_key, e)

    if not success:
        conn = get_sqlite_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
            INSERT INTO cms_content (section_key, content_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(section_key) DO UPDATE
            SET content_json = excluded.content_json, updated_at = excluded.updated_at;
            """, (section_key, content_json, now_str))
            conn.commit()
            success = True
        except Exception as e:
            logger.error("SQLite save_cms_section failed for '%s': %s", section_key, e)
            success = False
        finally:
            conn.close()

    if success:
        invalidate_cms_cache()
        try:
            all_content = get_all_cms_content()
            with open(CMS_CONTENT_JSON, "w", encoding="utf-8") as f:
                json.dump(all_content, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning("Could not sync CMS JSON file: %s", e)

    return success

def get_all_cms_content() -> Dict[str, Any]:
    """
    Returns all CMS sections merged with official defaults from thread-safe in-memory cache.
    Automatically reloads from DB whenever invalidated by a CMS write/reset.
    """
    global _CMS_CACHE
    with _CMS_CACHE_LOCK:
        if _CMS_CACHE is not None:
            return _CMS_CACHE

    result = copy.deepcopy(DEFAULT_CMS_DATA)

    rows = []
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("SELECT section_key, content_json FROM cms_content;")
            rows = cur.fetchall()
            conn.close()
        except Exception as e:
            logger.error("Postgres get_all_cms_content failed: %s", e)

    if not rows:
        conn = get_sqlite_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT section_key, content_json FROM cms_content;")
            rows = cur.fetchall()
        except Exception as e:
            logger.error("SQLite get_all_cms_content failed: %s", e)
        finally:
            conn.close()

    for row in rows:
        key = row["section_key"]
        try:
            parsed = json.loads(row["content_json"])
            if key == "homepage_sections":
                result[key] = _normalize_homepage_sections(parsed)
            elif key in result and isinstance(result[key], dict) and isinstance(parsed, dict):
                result[key].update(parsed)
            else:
                result[key] = parsed
        except Exception as e:
            logger.warning("Failed parsing content_json for section '%s': %s", key, e)

    with _CMS_CACHE_LOCK:
        _CMS_CACHE = result
        return _CMS_CACHE

def reorder_homepage_sections(sections_order: List[Dict[str, Any]]) -> bool:
    """Updates the order and visibility of homepage sections."""
    try:
        current_sections = get_cms_section("homepage_sections")
        if not isinstance(current_sections, list):
            current_sections = copy.deepcopy(DEFAULT_CMS_DATA["homepage_sections"])

        section_map = {s["id"]: copy.deepcopy(s) for s in current_sections if isinstance(s, dict) and "id" in s}

        updated_list = []
        for idx, item in enumerate(sections_order):
            sec_id = item.get("id")
            if sec_id and sec_id in section_map:
                target = section_map[sec_id]
                target["order_index"] = item.get("order_index", idx + 1)
                if "is_visible" in item:
                    target["is_visible"] = bool(item["is_visible"])
                if "name" in item:
                    target["name"] = str(item["name"])
                if "desc" in item:
                    target["desc"] = str(item["desc"])
                updated_list.append(target)
                del section_map[sec_id]
            elif sec_id:
                item_copy = copy.deepcopy(item)
                item_copy["order_index"] = item.get("order_index", idx + 1)
                if "is_visible" not in item_copy:
                    item_copy["is_visible"] = True
                updated_list.append(item_copy)

        # Append any remaining sections that weren't in the input list
        remaining_idx = len(updated_list) + 1
        for sec_id, target in section_map.items():
            target["order_index"] = remaining_idx
            updated_list.append(target)
            remaining_idx += 1

        updated_list.sort(key=lambda x: x.get("order_index", 999))
        return save_cms_section("homepage_sections", updated_list)
    except Exception as e:
        logger.error("Failed to reorder homepage sections: %s", e)
        return False

def reset_cms_section(section_key: str) -> bool:
    """Resets a section to its official default configuration."""
    if section_key in DEFAULT_CMS_DATA:
        return save_cms_section(section_key, copy.deepcopy(DEFAULT_CMS_DATA[section_key]))
    return False

def seed_cms_defaults_if_empty():
    """
    Seeds default CMS content dictionary if cms_content table has missing records.
    Also ensures dossier/cms_content.json is initialized.
    """
    try:
        existing_keys = set()

        if is_postgres_configured():
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute("SELECT section_key FROM cms_content;")
                rows = cur.fetchall()
                conn.close()
                existing_keys = {r["section_key"] for r in rows}
            except Exception as e:
                logger.warning("Postgres fetch cms_content keys check failed: %s", e)

        if not existing_keys:
            conn = get_sqlite_connection()
            try:
                cur = conn.cursor()
                cur.execute("SELECT section_key FROM cms_content;")
                rows = cur.fetchall()
                existing_keys = {r["section_key"] for r in rows}
            except Exception as e:
                logger.warning("SQLite fetch cms_content keys check failed: %s", e)
            finally:
                conn.close()

        missing_keys = set(DEFAULT_CMS_DATA.keys()) - existing_keys
        if missing_keys:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logger.info("Seeding missing CMS sections (%s) into database...", missing_keys)
            for sec_key in missing_keys:
                sec_val = DEFAULT_CMS_DATA[sec_key]
                content_json = json.dumps(sec_val, ensure_ascii=False)
                if is_postgres_configured():
                    try:
                        conn = get_pg_connection()
                        cur = conn.cursor()
                        cur.execute("""
                        INSERT INTO cms_content (section_key, content_json, updated_at)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (section_key) DO NOTHING;
                        """, (sec_key, content_json, now_str))
                        conn.commit()
                        conn.close()
                    except Exception as e:
                        logger.error("Postgres seed error on %s: %s", sec_key, e)

                conn = get_sqlite_connection()
                try:
                    cur = conn.cursor()
                    cur.execute("""
                    INSERT INTO cms_content (section_key, content_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(section_key) DO NOTHING;
                    """, (sec_key, content_json, now_str))
                    conn.commit()
                except Exception as e:
                    logger.error("SQLite seed error on %s: %s", sec_key, e)
                finally:
                    conn.close()

        # Always ensure dossier/cms_content.json exists and is populated
        if missing_keys:
            invalidate_cms_cache()
        if not CMS_CONTENT_JSON.exists():
            with open(CMS_CONTENT_JSON, "w", encoding="utf-8") as f:
                json.dump(get_all_cms_content(), f, indent=2, ensure_ascii=False)

    except Exception as e:
        logger.error("Error in seed_cms_defaults_if_empty: %s", e)

# ------------------------------------------------------------------------------
# Video Vault & YouTube Management Operations
# ------------------------------------------------------------------------------

def extract_youtube_id(url_or_id: str) -> Optional[str]:
    """Extracts the 11-character YouTube video ID from various URL formats or raw ID."""
    if not url_or_id:
        return None
    url_or_id = str(url_or_id).strip()
    if re.match(r'^[a-zA-Z0-9_-]{11}$', url_or_id):
        return url_or_id
    patterns = [
        r'youtu\.be/([a-zA-Z0-9_-]{11})',
        r'[?&]v=([a-zA-Z0-9_-]{11})',
        r'embed/([a-zA-Z0-9_-]{11})',
        r'shorts/([a-zA-Z0-9_-]{11})'
    ]
    for pat in patterns:
        m = re.search(pat, url_or_id)
        if m:
            return m.group(1)
    return None

def _row_to_video(row: Any) -> Dict[str, Any]:
    """Converts a database row into a standardized Video dictionary."""
    def safe_json(val, default):
        if not val:
            return default
        try:
            return json.loads(val)
        except Exception:
            return default

    vid_id = row["id"]
    thumbs = safe_json(row["thumbnails_json"], [])
    if not thumbs:
        thumbs = [
            {"url": f"https://i.ytimg.com/vi/{vid_id}/hq720.jpg", "width": 720, "height": 404},
            {"url": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg", "width": 480, "height": 360}
        ]

    return {
        "id": vid_id,
        "title": row["title"] or "Untitled Video",
        "url": row["url"] or f"https://www.youtube.com/watch?v={vid_id}",
        "category": row["category"] or "2mins",
        "duration": int(row["duration"] or 120),
        "view_count": int(row["view_count"] or 0),
        "thumbnails": thumbs,
        "order_index": int(row["order_index"] or 0),
        "is_active": bool(row["is_active"] if row["is_active"] is not None else 1),
        "created_at": row["created_at"] or "",
        "updated_at": row["updated_at"] or "",
        "tab": "videos"
    }

def _normalize_video_dict(v: Dict[str, Any]) -> Dict[str, Any]:
    """Normalizes raw dictionary from JSON into full video schema."""
    vid_id = v.get("id") or extract_youtube_id(v.get("url", "")) or "video"
    thumbs = v.get("thumbnails")
    if not thumbs:
        thumbs = [
            {"url": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg", "width": 480, "height": 360}
        ]
    return {
        "id": vid_id,
        "title": v.get("title") or "Untitled Video",
        "url": v.get("url") or f"https://www.youtube.com/watch?v={vid_id}",
        "category": v.get("category") or ("2mins" if "2 min" in (v.get("title", "").lower()) else "leadership"),
        "duration": int(v.get("duration") or 120),
        "view_count": int(v.get("view_count") or 0),
        "thumbnails": thumbs,
        "order_index": int(v.get("order_index") or 0),
        "is_active": bool(v.get("is_active", True)),
        "created_at": v.get("created_at") or "",
        "updated_at": v.get("updated_at") or "",
        "tab": "videos"
    }

def get_all_videos(active_only: bool = True) -> List[Dict[str, Any]]:
    """Fetches all video records from PostgreSQL or SQLite. Falls back to dossier/youtube_videos.json."""
    where_clause = "WHERE is_active = 1" if active_only else ""
    query = f"SELECT * FROM videos {where_clause} ORDER BY order_index ASC, created_at DESC;"

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(query)
            rows = cur.fetchall()
            cur.close()
            conn.close()
            if rows:
                return [_row_to_video(r) for r in rows]
        except Exception as e:
            logger.error("Postgres get_all_videos failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute(query)
        rows = cur.fetchall()
        if rows:
            return [_row_to_video(r) for r in rows]
    except Exception as e:
        logger.error("SQLite get_all_videos failed: %s", e)
    finally:
        conn.close()

    # Fallback to JSON file if database is empty or uninitialized
    if VIDEOS_JSON.exists():
        try:
            with open(VIDEOS_JSON, "r", encoding="utf-8") as f:
                raw = json.load(f)
                return [_normalize_video_dict(v) for v in raw]
        except Exception as e:
            logger.error("Failed reading fallback youtube_videos.json: %s", e)

    return []

def get_video_by_id(video_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves a single video by its ID."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("SELECT * FROM videos WHERE id = %s;", (video_id,))
            row = cur.fetchone()
            cur.close()
            conn.close()
            return _row_to_video(row) if row else None
        except Exception as e:
            logger.error("Postgres get_video_by_id failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cur.fetchone()
        return _row_to_video(row) if row else None
    finally:
        conn.close()

def save_new_video(data: Dict[str, Any]) -> Dict[str, Any]:
    """Inserts or updates a video in PostgreSQL / SQLite and syncs JSON mirror."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    raw_url = (data.get("url") or "").strip()
    vid_id = data.get("id") or extract_youtube_id(raw_url) or f"custom_{int(datetime.now().timestamp())}"
    canonical_url = f"https://www.youtube.com/watch?v={vid_id}" if ("http" not in raw_url or "youtube" in raw_url or "youtu.be" in raw_url) else raw_url

    # Duration parsing (support MM:SS or integer seconds)
    raw_dur = data.get("duration", 120)
    duration_secs = 120
    if isinstance(raw_dur, (int, float)):
        duration_secs = int(raw_dur)
    elif isinstance(raw_dur, str) and ":" in raw_dur:
        parts = raw_dur.strip().split(":")
        try:
            if len(parts) == 2:
                duration_secs = int(parts[0]) * 60 + int(parts[1])
            elif len(parts) == 3:
                duration_secs = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except ValueError:
            duration_secs = 120
    elif str(raw_dur).isdigit():
        duration_secs = int(raw_dur)

    # Category determination
    category = data.get("category")
    if not category or category == "all":
        t_low = (data.get("title") or "").lower()
        if "2 min" in t_low or "episode" in t_low:
            category = "2mins"
        elif any(k in t_low for k in ["student", "career", "exam", "study"]):
            category = "student"
        elif any(k in t_low for k in ["bank", "finance", "money", "cfa", "npa"]):
            category = "finance"
        elif any(k in t_low for k in ["parent", "संस्कार", "परिवार"]):
            category = "parenting"
        else:
            category = "leadership"

    # Thumbnails
    thumbs = data.get("thumbnails")
    if not thumbs:
        custom_thumb = (data.get("thumbnail_url") or "").strip()
        if custom_thumb:
            thumbs = [{"url": custom_thumb, "width": 480, "height": 360}]
        else:
            thumbs = [
                {"url": f"https://i.ytimg.com/vi/{vid_id}/hq720.jpg", "width": 720, "height": 404},
                {"url": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg", "width": 480, "height": 360}
            ]

    record = {
        "id": vid_id,
        "title": (data.get("title") or "Untitled Episode").strip(),
        "url": canonical_url,
        "category": category,
        "duration": duration_secs,
        "view_count": int(data.get("view_count") or 0),
        "thumbnails": thumbs,
        "order_index": int(data.get("order_index") or 0),
        "is_active": 1 if data.get("is_active", True) else 0,
        "created_at": data.get("created_at") or now_str,
        "updated_at": now_str,
        "tab": "videos"
    }

    vals = (
        record["id"],
        record["title"],
        record["url"],
        record["category"],
        record["duration"],
        record["view_count"],
        json.dumps(record["thumbnails"]),
        record["order_index"],
        record["is_active"],
        record["created_at"],
        record["updated_at"]
    )

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM videos WHERE id = %s;", (record["id"],))
            cur.execute("""
            INSERT INTO videos (
                id, title, url, category, duration, view_count,
                thumbnails_json, order_index, is_active, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """, vals)
            conn.commit()
            conn.close()
            sync_videos_json()
            return record
        except Exception as e:
            logger.error("Postgres save_new_video failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM videos WHERE id = ?;", (record["id"],))
        cur.execute("""
        INSERT INTO videos (
            id, title, url, category, duration, view_count,
            thumbnails_json, order_index, is_active, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, vals)
        conn.commit()
        sync_videos_json()
        return record
    finally:
        conn.close()

def update_video(video_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Updates an existing video's attributes, handling YouTube ID changes when URL is updated."""
    existing = get_video_by_id(video_id)
    if not existing:
        return None
    new_url = (data.get("url") or "").strip()
    new_yt_id = extract_youtube_id(new_url) if new_url else None
    target_id = new_yt_id or video_id
    merged = {**existing, **data, "id": target_id}
    if target_id != video_id:
        # Refresh thumbnails for the new YouTube video ID and remove old record
        merged.pop("thumbnails", None)
        delete_video(video_id)
    elif new_url and not merged.get("thumbnails"):
        merged.pop("thumbnails", None)
    return save_new_video(merged)

def delete_video(video_id: str) -> bool:
    """Permanently deletes a video record from PostgreSQL / SQLite and syncs JSON mirror."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM videos WHERE id = %s;", (video_id,))
            conn.commit()
            conn.close()
            sync_videos_json()
            return True
        except Exception as e:
            logger.error("Postgres delete_video failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM videos WHERE id = ?;", (video_id,))
        conn.commit()
        sync_videos_json()
        return True
    except Exception as e:
        logger.error("SQLite delete_video failed: %s", e)
        return False
    finally:
        conn.close()

def sync_videos_json():
    """Writes all video records from database to dossier/youtube_videos.json mirror."""
    try:
        query = "SELECT * FROM videos ORDER BY order_index ASC, created_at DESC;"
        rows = []
        if is_postgres_configured():
            try:
                conn = get_pg_connection()
                cur = conn.cursor(cursor_factory=RealDictCursor)
                cur.execute(query)
                rows = cur.fetchall()
                cur.close()
                conn.close()
            except Exception:
                pass

        if not rows:
            conn = get_sqlite_connection()
            try:
                cur = conn.cursor()
                cur.execute(query)
                rows = cur.fetchall()
            finally:
                conn.close()

        if rows:
            vids = [_row_to_video(r) for r in rows]
            with open(VIDEOS_JSON, "w", encoding="utf-8") as f:
                json.dump(vids, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning("sync_videos_json warning: %s", e)

def seed_videos_if_empty():
    """Populates videos table from dossier/youtube_videos.json if currently empty."""
    try:
        count = 0
        if is_postgres_configured():
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) AS cnt FROM videos;")
                row = cur.fetchone()
                count = row["cnt"] if isinstance(row, dict) else row[0]
                cur.close()
                conn.close()
            except Exception as e:
                logger.warning("Postgres videos count check failed: %s", e)
        else:
            conn = get_sqlite_connection()
            try:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM videos;")
                count = cur.fetchone()[0]
            finally:
                conn.close()

        if count == 0 and VIDEOS_JSON.exists():
            with open(VIDEOS_JSON, "r", encoding="utf-8") as f:
                raw_vids = json.load(f)
            logger.info("Seeding %d videos from youtube_videos.json into database...", len(raw_vids))
            for idx, v in enumerate(raw_vids):
                v_copy = dict(v)
                v_copy["order_index"] = idx + 1
                save_new_video(v_copy)
            logger.info("Seeded %d videos successfully into database.", len(raw_vids))
    except Exception as e:
        logger.warning("seed_videos_if_empty warning: %s", e)

# ------------------------------------------------------------------------------
# Uploaded Image Assets Storage (Postgres + SQLite + Local File Cache)
# ------------------------------------------------------------------------------

def save_uploaded_asset(filename: str, mime_type: str, raw_bytes: bytes) -> Dict[str, Any]:
    """Persists an uploaded image binary into database and local disk cache."""
    asset_id = f"img_{uuid.uuid4().hex[:12]}"
    safe_name = re.sub(r'[^a-zA-Z0-9._-]', '_', filename or 'image.jpg')[:80]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data_b64 = base64.b64encode(raw_bytes).decode("ascii")

    # Save local cache file cleanly
    try:
        cache_path = UPLOADS_DIR / f"{asset_id}_{safe_name}"
        with open(cache_path, "wb") as f:
            f.write(raw_bytes)
    except Exception as e:
        logger.warning("Local upload cache write warning: %s", e)

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("""
            INSERT INTO uploaded_assets (id, filename, mime_type, data_base64, created_at)
            VALUES (%s, %s, %s, %s, %s);
            """, (asset_id, safe_name, mime_type, data_b64, now_str))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error("Postgres save_uploaded_asset failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        INSERT OR REPLACE INTO uploaded_assets (id, filename, mime_type, data_base64, created_at)
        VALUES (?, ?, ?, ?, ?);
        """, (asset_id, safe_name, mime_type, data_b64, now_str))
        conn.commit()
    except Exception as e:
        logger.error("SQLite save_uploaded_asset failed: %s", e)
    finally:
        conn.close()

    return {
        "id": asset_id,
        "filename": safe_name,
        "mime_type": mime_type,
        "url": f"/uploads/{asset_id}",
        "created_at": now_str
    }

def get_uploaded_asset(asset_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves an uploaded image asset by ID from Postgres or SQLite."""
    row = None
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("SELECT * FROM uploaded_assets WHERE id = %s;", (asset_id,))
            row = cur.fetchone()
            cur.close()
            conn.close()
        except Exception as e:
            logger.error("Postgres get_uploaded_asset failed: %s", e)

    if not row:
        conn = get_sqlite_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM uploaded_assets WHERE id = ?;", (asset_id,))
            row = cur.fetchone()
        except Exception as e:
            logger.error("SQLite get_uploaded_asset failed: %s", e)
        finally:
            conn.close()

    if not row:
        return None

    try:
        raw_bytes = base64.b64decode(row["data_base64"])
    except Exception:
        return None

    return {
        "id": row["id"],
        "filename": row["filename"],
        "mime_type": row["mime_type"],
        "bytes": raw_bytes
    }

# ------------------------------------------------------------------------------
# Photo Archive Management Operations (Add, Edit, Delete Photos)
# ------------------------------------------------------------------------------

PHOTO_CATEGORY_MAP = {
    "01_Profile_And_Credentials": "Profile & Corporate Credentials",
    "02_Curriculum_And_Training_Topics": "Curriculum & Training Syllabus",
    "03_Awards_And_Felicitations": "Awards & Felicitations",
    "04_Corporate_And_Bank_Trainings": "Bank & Corporate Leadership Trainings",
    "05_University_And_College_Lectures": "University & Higher Education Lectures",
    "06_School_And_Student_Workshops": "School & Youth Personality Workshops",
    "07_Parenting_And_Community_Seminars": "Parenting, Community & Cultural Seminars",
    "08_Newspaper_Clippings_And_Media": "Press & Newspaper Coverage"
}

def _row_to_photo(row: Any) -> Dict[str, Any]:
    """Converts a database row into a standardized Photo dictionary."""
    rel_path = row["relative_path"] or ""
    img_url = row["image_url"] or (f"/dossier/{rel_path}" if rel_path else "")
    return {
        "id": row["id"],
        "page": int(row["page"] or 1),
        "category_id": row["category_id"] or "06_School_And_Student_Workshops",
        "category_name": row["category_name"] or PHOTO_CATEGORY_MAP.get(row["category_id"], "Field Archive"),
        "title": row["title"] or "Documentary Photo",
        "file_name": row["file_name"] or "",
        "relative_path": rel_path,
        "image_url": img_url,
        "full_caption": row["full_caption"] or "",
        "order_index": int(row["order_index"] or 0),
        "is_active": bool(row["is_active"] if row["is_active"] is not None else 1),
        "created_at": row["created_at"] or "",
        "updated_at": row["updated_at"] or ""
    }

def _normalize_photo_csv_row(row: Dict[str, Any], idx: int = 0) -> Dict[str, Any]:
    """Normalizes CSV row into full photo schema."""
    page_num = int(row.get("page") or (idx + 1))
    rel_path = row.get("relative_path") or ""
    img_url = row.get("image_url") or (f"/dossier/{rel_path}" if rel_path else "")
    return {
        "id": row.get("id") or f"photo_{page_num:03d}",
        "page": page_num,
        "category_id": row.get("category_id") or "06_School_And_Student_Workshops",
        "category_name": row.get("category_name") or PHOTO_CATEGORY_MAP.get(row.get("category_id", ""), "Field Archive"),
        "title": row.get("title") or f"Slide {page_num}",
        "file_name": row.get("file_name") or "",
        "relative_path": rel_path,
        "image_url": img_url,
        "full_caption": row.get("full_caption") or "",
        "order_index": int(row.get("order_index") or page_num),
        "is_active": True,
        "created_at": row.get("created_at") or "",
        "updated_at": row.get("updated_at") or ""
    }

def get_all_photos(active_only: bool = True) -> List[Dict[str, Any]]:
    """Fetches all photo records from PostgreSQL or SQLite, falling back to PHOTO_INDEX.csv."""
    where_clause = "WHERE is_active = 1" if active_only else ""
    query = f"SELECT * FROM photos {where_clause} ORDER BY order_index ASC, page ASC, created_at DESC;"

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(query)
            rows = cur.fetchall()
            cur.close()
            conn.close()
            if rows:
                return [_row_to_photo(r) for r in rows]
        except Exception as e:
            logger.error("Postgres get_all_photos failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute(query)
        rows = cur.fetchall()
        if rows:
            return [_row_to_photo(r) for r in rows]
    except Exception as e:
        logger.error("SQLite get_all_photos failed: %s", e)
    finally:
        conn.close()

    if PHOTOS_CSV.exists():
        try:
            with open(PHOTOS_CSV, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                return [_normalize_photo_csv_row(r, idx) for idx, r in enumerate(reader)]
        except Exception as e:
            logger.error("Failed reading fallback PHOTO_INDEX.csv: %s", e)

    return []

def get_photo_by_id(photo_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves a single photo by its ID."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("SELECT * FROM photos WHERE id = %s;", (photo_id,))
            row = cur.fetchone()
            cur.close()
            conn.close()
            return _row_to_photo(row) if row else None
        except Exception as e:
            logger.error("Postgres get_photo_by_id failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM photos WHERE id = ?;", (photo_id,))
        row = cur.fetchone()
        return _row_to_photo(row) if row else None
    finally:
        conn.close()

def save_new_photo(data: Dict[str, Any], sync_csv: bool = True) -> Dict[str, Any]:
    """Inserts or updates a photo record in PostgreSQL / SQLite."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    photo_id = data.get("id") or f"ph_{uuid.uuid4().hex[:10]}"
    cat_id = data.get("category_id") or "06_School_And_Student_Workshops"
    cat_name = data.get("category_name") or PHOTO_CATEGORY_MAP.get(cat_id, "Field Archive")
    rel_path = (data.get("relative_path") or "").strip()
    img_url = (data.get("image_url") or (f"/dossier/{rel_path}" if rel_path else "")).strip()

    # Determine next page/order index if omitted
    page_num = data.get("page")
    order_idx = data.get("order_index")
    if page_num is None or order_idx is None:
        existing_all = get_all_photos(active_only=False)
        max_page = max((p.get("page", 0) for p in existing_all), default=0)
        if page_num is None:
            page_num = max_page + 1
        if order_idx is None:
            # Put newly created admin photos at top (order_index = 0) unless specified
            order_idx = 0

    record = {
        "id": photo_id,
        "page": int(page_num),
        "category_id": cat_id,
        "category_name": cat_name,
        "title": (data.get("title") or "Documentary Moment").strip(),
        "file_name": data.get("file_name") or (img_url.split("/")[-1] if img_url else ""),
        "relative_path": rel_path,
        "image_url": img_url,
        "full_caption": (data.get("full_caption") or "").strip(),
        "order_index": int(order_idx),
        "is_active": 1 if data.get("is_active", True) else 0,
        "created_at": data.get("created_at") or now_str,
        "updated_at": now_str
    }

    vals = (
        record["id"], record["page"], record["category_id"], record["category_name"],
        record["title"], record["file_name"], record["relative_path"], record["image_url"],
        record["full_caption"], record["order_index"], record["is_active"],
        record["created_at"], record["updated_at"]
    )

    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM photos WHERE id = %s;", (record["id"],))
            cur.execute("""
            INSERT INTO photos (
                id, page, category_id, category_name, title, file_name,
                relative_path, image_url, full_caption, order_index, is_active, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """, vals)
            conn.commit()
            conn.close()
            if sync_csv:
                sync_photos_csv()
            record["is_active"] = bool(record["is_active"])
            return record
        except Exception as e:
            logger.error("Postgres save_new_photo failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM photos WHERE id = ?;", (record["id"],))
        cur.execute("""
        INSERT INTO photos (
            id, page, category_id, category_name, title, file_name,
            relative_path, image_url, full_caption, order_index, is_active, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, vals)
        conn.commit()
        if sync_csv:
            sync_photos_csv()
        record["is_active"] = bool(record["is_active"])
        return record
    finally:
        conn.close()

def update_photo(photo_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Updates an existing photo's image, title, category, or caption."""
    existing = get_photo_by_id(photo_id)
    if not existing:
        return None
    merged = {**existing, **data, "id": photo_id}
    if "category_id" in data and "category_name" not in data:
        merged["category_name"] = PHOTO_CATEGORY_MAP.get(data["category_id"], existing.get("category_name", "Field Archive"))
    return save_new_photo(merged)

def delete_photo(photo_id: str) -> bool:
    """Permanently deletes a photo record from PostgreSQL / SQLite."""
    if is_postgres_configured():
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM photos WHERE id = %s;", (photo_id,))
            deleted = cur.rowcount > 0
            conn.commit()
            conn.close()
            if deleted:
                sync_photos_csv()
            return deleted
        except Exception as e:
            logger.error("Postgres delete_photo failed: %s", e)

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM photos WHERE id = ?;", (photo_id,))
        deleted = cur.rowcount > 0
        conn.commit()
        if deleted:
            sync_photos_csv()
        return deleted
    except Exception as e:
        logger.error("SQLite delete_photo failed: %s", e)
        return False
    finally:
        conn.close()

def sync_photos_csv():
    """Syncs active database photo rows back to dossier/PHOTO_INDEX.csv for local SQLite mirrors."""
    if is_postgres_configured():
        return
    try:
        photos = get_all_photos(active_only=False)
        if not photos:
            return
        with open(PHOTOS_CSV, mode="w", encoding="utf-8", newline="") as f:
            fieldnames = ["id", "page", "category_id", "category_name", "title", "file_name", "relative_path", "image_url", "full_caption"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for p in photos:
                writer.writerow({
                    "id": p.get("id", ""),
                    "page": p.get("page", 1),
                    "category_id": p.get("category_id", ""),
                    "category_name": p.get("category_name", ""),
                    "title": p.get("title", ""),
                    "file_name": p.get("file_name", ""),
                    "relative_path": p.get("relative_path", ""),
                    "image_url": p.get("image_url", ""),
                    "full_caption": p.get("full_caption", "")
                })
    except Exception as e:
        logger.warning("sync_photos_csv warning: %s", e)

def seed_photos_if_empty():
    """Populates photos table from dossier/PHOTO_INDEX.csv if currently empty."""
    try:
        count = 0
        if is_postgres_configured():
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) AS cnt FROM photos;")
                row = cur.fetchone()
                count = row["cnt"] if isinstance(row, dict) else row[0]
                cur.close()
                conn.close()
            except Exception as e:
                logger.warning("Postgres photos count check failed: %s", e)
        else:
            conn = get_sqlite_connection()
            try:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM photos;")
                count = cur.fetchone()[0]
            finally:
                conn.close()

        if count == 0 and PHOTOS_CSV.exists():
            with open(PHOTOS_CSV, mode="r", encoding="utf-8") as f:
                raw_rows = list(csv.DictReader(f))
            logger.info("Seeding %d photos from PHOTO_INDEX.csv into database...", len(raw_rows))
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if is_postgres_configured():
                try:
                    conn = get_pg_connection()
                    cur = conn.cursor()
                    for idx, r in enumerate(raw_rows):
                        norm = _normalize_photo_csv_row(r, idx)
                        cur.execute("""
                        INSERT INTO photos (
                            id, page, category_id, category_name, title, file_name,
                            relative_path, image_url, full_caption, order_index, is_active, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO NOTHING;
                        """, (
                            norm["id"], norm["page"], norm["category_id"], norm["category_name"],
                            norm["title"], norm["file_name"], norm["relative_path"], norm["image_url"],
                            norm["full_caption"], norm["order_index"], 1, now_str, now_str
                        ))
                    conn.commit()
                    cur.close()
                    conn.close()
                    logger.info("Seeded %d photos into PostgreSQL in single batch.", len(raw_rows))
                    return
                except Exception as e:
                    logger.error("Postgres bulk seed_photos_if_empty failed: %s", e)

            for idx, r in enumerate(raw_rows):
                norm = _normalize_photo_csv_row(r, idx)
                save_new_photo(norm, sync_csv=False)
            logger.info("Seeded %d photos successfully into SQLite.", len(raw_rows))
    except Exception as e:
        logger.warning("seed_photos_if_empty warning: %s", e)

# ------------------------------------------------------------------------------
# Multi-Student Accounts, Sessions & Freemium Plan Management
# ------------------------------------------------------------------------------

def _db_exec(pg_sql: str, sqlite_sql: str, params: Tuple = ()) -> bool:
    """Executes a write query against pooled Postgres (with retry on stale socket and SQLite fallback)."""
    if is_postgres_configured():
        for _attempt in range(2):
            conn = None
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute(pg_sql, params)
                conn.commit()
                return True
            except Exception as e:
                if conn and hasattr(conn, "mark_broken"):
                    conn.mark_broken()
                logger.error("Postgres write failed (attempt %s): %s", _attempt + 1, e)
            finally:
                if conn:
                    conn.close()
    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute(sqlite_sql, params)
        conn.commit()
        return True
    except Exception as e:
        logger.error("SQLite write failed: %s", e)
        return False
    finally:
        conn.close()


def _db_fetchone(pg_sql: str, sqlite_sql: str, params: Tuple = ()) -> Optional[Dict[str, Any]]:
    """Fetches a single row as dict from pooled Postgres (with retry) or SQLite."""
    if is_postgres_configured():
        for _attempt in range(2):
            conn = None
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute(pg_sql, params)
                row = cur.fetchone()
                return dict(row) if row else None
            except Exception as e:
                if conn and hasattr(conn, "mark_broken"):
                    conn.mark_broken()
                logger.error("Postgres fetchone failed (attempt %s): %s", _attempt + 1, e)
            finally:
                if conn:
                    conn.close()
    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute(sqlite_sql, params)
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _db_fetchall(pg_sql: str, sqlite_sql: str, params: Tuple = ()) -> List[Dict[str, Any]]:
    """Fetches all rows as dicts from pooled Postgres (with retry) or SQLite."""
    if is_postgres_configured():
        for _attempt in range(2):
            conn = None
            try:
                conn = get_pg_connection()
                cur = conn.cursor()
                cur.execute(pg_sql, params)
                rows = cur.fetchall()
                return [dict(r) for r in rows]
            except Exception as e:
                if conn and hasattr(conn, "mark_broken"):
                    conn.mark_broken()
                logger.error("Postgres fetchall failed (attempt %s): %s", _attempt + 1, e)
            finally:
                if conn:
                    conn.close()
    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute(sqlite_sql, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_student_by_email(email: str) -> Optional[Dict[str, Any]]:
    clean = (email or "").strip().lower()
    if not clean:
        return None
    return _db_fetchone(
        "SELECT * FROM students WHERE LOWER(email) = %s;",
        "SELECT * FROM students WHERE LOWER(email) = ?;",
        (clean,),
    )


def get_student_by_id(student_id: str) -> Optional[Dict[str, Any]]:
    if not student_id:
        return None
    return _db_fetchone(
        "SELECT * FROM students WHERE id = %s;",
        "SELECT * FROM students WHERE id = ?;",
        (student_id,),
    )


def upsert_google_student(
    email: str,
    name: str,
    google_sub: str,
    avatar_url: str = "",
    account_type: str = "student",
) -> Optional[Dict[str, Any]]:
    """Creates or refreshes an account authenticated via Google OAuth (student or business)."""
    clean_email = (email or "").strip().lower()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    acct_type = "business" if str(account_type).lower() == "business" else "student"
    existing = get_student_by_email(clean_email)
    if existing:
        avatar = avatar_url or ""
        _db_exec(
            "UPDATE students SET name = %s, google_sub = %s, avatar_url = COALESCE(NULLIF(%s, ''), avatar_url), last_login_at = %s WHERE id = %s;",
            "UPDATE students SET name = ?, google_sub = ?, avatar_url = COALESCE(NULLIF(?, ''), avatar_url), last_login_at = ? WHERE id = ?;",
            (name or existing["name"], google_sub, avatar, now_str, existing["id"]),
        )
        return get_student_by_id(existing["id"])

    sid = f"{'BIZ' if acct_type == 'business' else 'STU'}-{uuid.uuid4().hex[:10].upper()}"
    _db_exec(
        """INSERT INTO students (id, email, name, google_sub, avatar_url, password_hash, plan_tier, account_type, created_at, last_login_at)
           VALUES (%s, %s, %s, %s, %s, '', 'free', %s, %s, %s);""",
        """INSERT INTO students (id, email, name, google_sub, avatar_url, password_hash, plan_tier, account_type, created_at, last_login_at)
           VALUES (?, ?, ?, ?, ?, '', 'free', ?, ?, ?);""",
        (sid, clean_email, name or clean_email.split("@")[0], google_sub, avatar_url or "", acct_type, now_str, now_str),
    )
    return get_student_by_id(sid)


def create_email_student(
    email: str,
    name: str,
    password_hash: str,
    student_class: str = "",
    school_name: str = "",
    phone: str = "",
    account_type: str = "student",
    company_name: str = "",
    designation: str = "",
    city: str = "",
    address: str = "",
) -> Optional[Dict[str, Any]]:
    """Registers a new account using email & salted password hash (student or business)."""
    clean_email = (email or "").strip().lower()
    if not clean_email or get_student_by_email(clean_email):
        return None
    acct_type = "business" if str(account_type).lower() == "business" else "student"
    sid = f"{'BIZ' if acct_type == 'business' else 'STU'}-{uuid.uuid4().hex[:10].upper()}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ok = _db_exec(
        """INSERT INTO students (id, email, name, google_sub, avatar_url, password_hash, plan_tier, student_class, school_name, phone, account_type, company_name, designation, city, address, created_at, last_login_at)
           VALUES (%s, %s, %s, '', '', %s, 'free', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);""",
        """INSERT INTO students (id, email, name, google_sub, avatar_url, password_hash, plan_tier, student_class, school_name, phone, account_type, company_name, designation, city, address, created_at, last_login_at)
           VALUES (?, ?, ?, '', '', ?, 'free', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);""",
        (sid, clean_email, name.strip(), password_hash, student_class.strip(), school_name.strip(), phone.strip(), acct_type, company_name.strip(), designation.strip(), city.strip(), address.strip(), now_str, now_str),
    )
    return get_student_by_id(sid) if ok else None


def update_student_profile(
    student_id: str,
    name: Optional[str] = None,
    student_class: Optional[str] = None,
    school_name: Optional[str] = None,
    phone: Optional[str] = None,
    company_name: Optional[str] = None,
    designation: Optional[str] = None,
    city: Optional[str] = None,
    address: Optional[str] = None,
    bio_notes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    if not student_id:
        return None
    fields = {
        "name": name.strip() if name is not None else None,
        "student_class": student_class.strip() if student_class is not None else None,
        "school_name": school_name.strip() if school_name is not None else None,
        "phone": phone.strip() if phone is not None else None,
        "company_name": company_name.strip() if company_name is not None else None,
        "designation": designation.strip() if designation is not None else None,
        "city": city.strip() if city is not None else None,
        "address": address.strip() if address is not None else None,
        "bio_notes": bio_notes.strip() if bio_notes is not None else None,
    }
    if is_postgres_configured():
        conn = None
        try:
            conn = get_pg_connection()
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE students SET
                  name = COALESCE(%s, name),
                  student_class = COALESCE(%s, student_class),
                  school_name = COALESCE(%s, school_name),
                  phone = COALESCE(%s, phone),
                  company_name = COALESCE(%s, company_name),
                  designation = COALESCE(%s, designation),
                  city = COALESCE(%s, city),
                  address = COALESCE(%s, address),
                  bio_notes = COALESCE(%s, bio_notes)
                WHERE id = %s
                RETURNING *;
                """,
                (
                    fields["name"], fields["student_class"], fields["school_name"], fields["phone"],
                    fields["company_name"], fields["designation"], fields["city"], fields["address"], fields["bio_notes"],
                    student_id,
                ),
            )
            row = cur.fetchone()
            conn.commit()
            return dict(row) if row else None
        except Exception as e:
            if conn and hasattr(conn, "mark_broken"):
                conn.mark_broken()
            logger.error("Postgres update_student_profile failed, falling back: %s", e)
        finally:
            if conn:
                conn.close()

    conn = get_sqlite_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM students WHERE id = ?;", (student_id,))
        row = cur.fetchone()
        if not row:
            return None
        existing = dict(row)
        vals = {k: (v if v is not None else (existing.get(k) or "")) for k, v in fields.items()}
        cur.execute(
            """UPDATE students SET name = ?, student_class = ?, school_name = ?, phone = ?,
               company_name = ?, designation = ?, city = ?, address = ?, bio_notes = ? WHERE id = ?;""",
            (
                vals["name"], vals["student_class"], vals["school_name"], vals["phone"],
                vals["company_name"], vals["designation"], vals["city"], vals["address"], vals["bio_notes"], student_id,
            ),
        )
        conn.commit()
        existing.update(vals)
        return existing
    finally:
        conn.close()


def touch_student_login(student_id: str):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _db_exec(
        "UPDATE students SET last_login_at = %s WHERE id = %s;",
        "UPDATE students SET last_login_at = ? WHERE id = ?;",
        (now_str, student_id),
    )


def update_student_plan(student_id: str, plan_tier: str) -> bool:
    tier = "pro" if str(plan_tier).lower() in ("pro", "premium", "counselled") else "free"
    return _db_exec(
        "UPDATE students SET plan_tier = %s WHERE id = %s;",
        "UPDATE students SET plan_tier = ? WHERE id = ?;",
        (tier, student_id),
    )


def set_submission_unlocked(report_id: str, unlocked: bool = True) -> bool:
    val = 1 if unlocked else 0
    return _db_exec(
        "UPDATE submissions SET is_unlocked = %s WHERE id = %s;",
        "UPDATE submissions SET is_unlocked = ? WHERE id = ?;",
        (val, report_id),
    )


def get_student_submissions(student_id: str, email: str = "") -> List[Dict[str, Any]]:
    clean_id = (student_id or "").strip()
    clean_email = (email or "").strip().lower()
    if not clean_id and not clean_email:
        return []
    rows = _db_fetchall(
        """SELECT * FROM submissions
           WHERE (student_user_id = %s AND %s != '')
              OR (LOWER(parent_email) = %s AND %s != '')
           ORDER BY created_at DESC;""",
        """SELECT * FROM submissions
           WHERE (student_user_id = ? AND ? != '')
              OR (LOWER(parent_email) = ? AND ? != '')
           ORDER BY created_at DESC;""",
        (clean_id, clean_id, clean_email, clean_email),
    )
    return [_row_to_submission(r) for r in rows]


def get_all_students(account_type: Optional[str] = None) -> List[Dict[str, Any]]:
    rows = _db_fetchall(
        "SELECT id, email, name, google_sub, avatar_url, plan_tier, student_class, school_name, phone, account_type, company_name, designation, city, address, bio_notes, created_at, last_login_at FROM students ORDER BY created_at DESC;",
        "SELECT id, email, name, google_sub, avatar_url, plan_tier, student_class, school_name, phone, account_type, company_name, designation, city, address, bio_notes, created_at, last_login_at FROM students ORDER BY created_at DESC;",
    )
    count_rows = _db_fetchall(
        "SELECT student_user_id, COUNT(*) AS cnt FROM submissions WHERE student_user_id IS NOT NULL AND student_user_id != '' GROUP BY student_user_id;",
        "SELECT student_user_id, COUNT(*) AS cnt FROM submissions WHERE student_user_id IS NOT NULL AND student_user_id != '' GROUP BY student_user_id;",
    )
    counts: Dict[str, int] = {str(cr["student_user_id"]): int(cr["cnt"] or 0) for cr in count_rows if cr.get("student_user_id")}
    result = []
    for r in rows:
        acct = (r.get("account_type") or "student").lower()
        if account_type and acct != account_type.lower():
            continue
        r["account_type"] = acct
        r["assessments_count"] = counts.get(r["id"], 0)
        r["auth_provider"] = "Google" if r.get("google_sub") else "Email"
        result.append(r)
    return result


def create_student_session(token: str, student_id: str, expires_in_hours: int = 168, ip_address: str = ""):
    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    exp_str = (now + timedelta(hours=expires_in_hours)).strftime("%Y-%m-%d %H:%M:%S")
    _db_exec(
        "INSERT INTO student_sessions (token, student_id, created_at, expires_at, ip_address) VALUES (%s, %s, %s, %s, %s);",
        "INSERT INTO student_sessions (token, student_id, created_at, expires_at, ip_address) VALUES (?, ?, ?, ?, ?);",
        (token, student_id, now_str, exp_str, ip_address),
    )


def validate_student_session(token: str) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    row = _db_fetchone(
        """SELECT s.*, sess.expires_at AS _sess_expires_at
           FROM student_sessions sess
           JOIN students s ON s.id = sess.student_id
           WHERE sess.token = %s;""",
        """SELECT s.*, sess.expires_at AS _sess_expires_at
           FROM student_sessions sess
           JOIN students s ON s.id = sess.student_id
           WHERE sess.token = ?;""",
        (token,),
    )
    if not row:
        return None
    exp_str = row.pop("_sess_expires_at", "")
    try:
        if datetime.now() > datetime.strptime(str(exp_str), "%Y-%m-%d %H:%M:%S"):
            delete_student_session(token)
            return None
    except Exception:
        return None
    return row


def delete_student_session(token: str):
    if token:
        _db_exec(
            "DELETE FROM student_sessions WHERE token = %s;",
            "DELETE FROM student_sessions WHERE token = ?;",
            (token,),
        )


# ─────────────────────────────────────────────────────────────────────────────
# Institutional Cohort Access Codes & Student Execution Habit Tracker
# ─────────────────────────────────────────────────────────────────────────────

def create_cohort_code(code: str, institution_name: str, max_uses: int = 100) -> Dict[str, Any]:
    clean_code = "".join(ch for ch in (code or "").strip().upper() if ch.isalnum() or ch in ("-", "_"))[:32]
    clean_inst = (institution_name or "").strip()[:140]
    if len(clean_code) < 3 or not clean_inst:
        raise ValueError("Access code must be at least 3 alphanumeric characters with an institution name.")
    limit_uses = max(1, min(int(max_uses or 100), 10000))
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _db_exec(
        """
        INSERT INTO cohort_codes (code, institution_name, max_uses, used_count, is_active, created_at)
        VALUES (%s, %s, %s, 0, 1, %s)
        ON CONFLICT (code) DO UPDATE SET institution_name = EXCLUDED.institution_name, max_uses = EXCLUDED.max_uses, is_active = 1;
        """,
        """
        INSERT INTO cohort_codes (code, institution_name, max_uses, used_count, is_active, created_at)
        VALUES (?, ?, ?, 0, 1, ?)
        ON CONFLICT(code) DO UPDATE SET institution_name = excluded.institution_name, max_uses = excluded.max_uses, is_active = 1;
        """,
        (clean_code, clean_inst, limit_uses, now_str),
    )
    return {
        "code": clean_code,
        "institution_name": clean_inst,
        "max_uses": limit_uses,
        "used_count": 0,
        "is_active": 1,
        "created_at": now_str,
    }


def list_cohort_codes() -> List[Dict[str, Any]]:
    return _db_fetchall(
        "SELECT code, institution_name, max_uses, used_count, is_active, created_at FROM cohort_codes ORDER BY created_at DESC;",
        "SELECT code, institution_name, max_uses, used_count, is_active, created_at FROM cohort_codes ORDER BY created_at DESC;",
    )


def delete_cohort_code(code: str) -> bool:
    clean_code = (code or "").strip().upper()
    if not clean_code:
        return False
    return _db_exec(
        "DELETE FROM cohort_codes WHERE code = %s;",
        "DELETE FROM cohort_codes WHERE code = ?;",
        (clean_code,),
    )


def redeem_cohort_code(code: str, student_id: str) -> Dict[str, Any]:
    clean_code = (code or "").strip().upper()
    if not clean_code or not student_id:
        return {"ok": False, "error": "Please enter a valid institutional access code."}
    row = _db_fetchone(
        "SELECT code, institution_name, max_uses, used_count, is_active FROM cohort_codes WHERE code = %s;",
        "SELECT code, institution_name, max_uses, used_count, is_active FROM cohort_codes WHERE code = ?;",
        (clean_code,),
    )
    if not row or not row.get("is_active"):
        return {"ok": False, "error": "Access code not found or inactive."}
    if int(row.get("used_count") or 0) >= int(row.get("max_uses") or 0):
        return {"ok": False, "error": "This institutional cohort code has reached its redemption limit."}

    student = get_student_by_id(student_id)
    if not student:
        return {"ok": False, "error": "Student account not found."}

    _db_exec(
        "UPDATE cohort_codes SET used_count = used_count + 1 WHERE code = %s;",
        "UPDATE cohort_codes SET used_count = used_count + 1 WHERE code = ?;",
        (clean_code,),
    )
    update_student_plan(student_id, "pro")
    _db_exec(
        "UPDATE students SET school_name = CASE WHEN school_name = '' OR school_name IS NULL THEN %s ELSE school_name END WHERE id = %s;",
        "UPDATE students SET school_name = CASE WHEN school_name = '' OR school_name IS NULL THEN ? ELSE school_name END WHERE id = ?;",
        (row["institution_name"], student_id),
    )
    _db_exec(
        "UPDATE submissions SET is_unlocked = 1 WHERE student_user_id = %s;",
        "UPDATE submissions SET is_unlocked = 1 WHERE student_user_id = ?;",
        (student_id,),
    )
    return {
        "ok": True,
        "code": clean_code,
        "institution_name": row["institution_name"],
        "message": f"Full dossier access activated for {row['institution_name']}!",
    }


def log_student_habit(
    student_id: str,
    study_block_done: bool = True,
    finish_ritual_done: bool = True,
    reflection_note: str = "",
    habit_date: str = "",
) -> Dict[str, Any]:
    day_str = (habit_date or datetime.now().strftime("%Y-%m-%d")).strip()[:10]
    row_id = f"{student_id}__{day_str}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    note = (reflection_note or "").strip()[:240]
    s_done = 1 if study_block_done else 0
    f_done = 1 if finish_ritual_done else 0
    _db_exec(
        """
        INSERT INTO student_habits (id, student_id, habit_date, study_block_done, finish_ritual_done, reflection_note, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            study_block_done = EXCLUDED.study_block_done,
            finish_ritual_done = EXCLUDED.finish_ritual_done,
            reflection_note = EXCLUDED.reflection_note;
        """,
        """
        INSERT INTO student_habits (id, student_id, habit_date, study_block_done, finish_ritual_done, reflection_note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            study_block_done = excluded.study_block_done,
            finish_ritual_done = excluded.finish_ritual_done,
            reflection_note = excluded.reflection_note;
        """,
        (row_id, student_id, day_str, s_done, f_done, note, now_str),
    )
    return get_student_habits(student_id)


def get_student_habits(student_id: str, days: int = 14) -> Dict[str, Any]:
    if not student_id:
        return {"streak_days": 0, "total_completed_days": 0, "checked_in_today": False, "history": []}
    rows = _db_fetchall(
        "SELECT habit_date, study_block_done, finish_ritual_done, reflection_note, created_at FROM student_habits WHERE student_id = %s ORDER BY habit_date DESC LIMIT %s;",
        "SELECT habit_date, study_block_done, finish_ritual_done, reflection_note, created_at FROM student_habits WHERE student_id = ? ORDER BY habit_date DESC LIMIT ?;",
        (student_id, max(1, min(days, 60))),
    )
    completed_dates = {
        r["habit_date"]
        for r in rows
        if (r.get("study_block_done") or r.get("finish_ritual_done"))
    }
    today = datetime.now().date()
    today_str = today.strftime("%Y-%m-%d")
    checked_in_today = today_str in completed_dates

    streak = 0
    cursor_day = today if checked_in_today else (today - timedelta(days=1))
    while cursor_day.strftime("%Y-%m-%d") in completed_dates:
        streak += 1
        cursor_day -= timedelta(days=1)

    return {
        "streak_days": streak,
        "total_completed_days": len(completed_dates),
        "checked_in_today": checked_in_today,
        "history": rows,
    }


_ADMIN_SETTINGS_LOCK = threading.Lock()
_ADMIN_SETTINGS_CACHE: Optional[Dict[str, str]] = None


def invalidate_admin_settings_cache():
    global _ADMIN_SETTINGS_CACHE
    with _ADMIN_SETTINGS_LOCK:
        _ADMIN_SETTINGS_CACHE = None


def get_admin_setting(setting_key: str) -> str:
    global _ADMIN_SETTINGS_CACHE
    if not setting_key:
        return ""
    with _ADMIN_SETTINGS_LOCK:
        if _ADMIN_SETTINGS_CACHE is not None:
            return _ADMIN_SETTINGS_CACHE.get(setting_key, "")
    rows = _db_fetchall(
        "SELECT setting_key, setting_value FROM admin_settings;",
        "SELECT setting_key, setting_value FROM admin_settings;",
    )
    loaded = {str(r["setting_key"]): str(r.get("setting_value") or "") for r in rows if r.get("setting_key")}
    with _ADMIN_SETTINGS_LOCK:
        _ADMIN_SETTINGS_CACHE = loaded
        return _ADMIN_SETTINGS_CACHE.get(setting_key, "")


def set_admin_setting(setting_key: str, setting_value: str) -> bool:
    if not setting_key:
        return False
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ok = _db_exec(
        """
        INSERT INTO admin_settings (setting_key, setting_value, updated_at)
        VALUES (%s, %s, %s)
        ON CONFLICT (setting_key) DO UPDATE SET setting_value = EXCLUDED.setting_value, updated_at = EXCLUDED.updated_at;
        """,
        """
        INSERT INTO admin_settings (setting_key, setting_value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value, updated_at = excluded.updated_at;
        """,
        (setting_key, setting_value, now_str),
    )
    if ok:
        invalidate_admin_settings_cache()
    return ok


def delete_admin_setting(setting_key: str) -> bool:
    if not setting_key:
        return False
    ok = _db_exec(
        "DELETE FROM admin_settings WHERE setting_key = %s;",
        "DELETE FROM admin_settings WHERE setting_key = ?;",
        (setting_key,),
    )
    if ok:
        invalidate_admin_settings_cache()
    return ok


# ─────────────────────────────────────────────────────────────────────────────
# Portal Offers, Custom Tests & Upskill Assignments (Per-Student / Business / All)
# ─────────────────────────────────────────────────────────────────────────────

def create_portal_item(
    title: str,
    target_type: str = "student",
    target_user_id: str = "",
    item_kind: str = "offer",
    subtitle: str = "",
    description: str = "",
    badge_text: str = "",
    cta_label: str = "",
    cta_url: str = "",
    original_price: str = "",
    discounted_price: str = "",
    is_active: bool = True,
) -> Dict[str, Any]:
    item_id = f"PIT-{uuid.uuid4().hex[:10].upper()}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    t_type = target_type if target_type in ("student", "business", "all") else "student"
    kind = item_kind if item_kind in ("offer", "upskill", "test", "resource") else "offer"
    active_i = 1 if is_active else 0
    _db_exec(
        """INSERT INTO portal_items
           (id, target_type, target_user_id, item_kind, title, subtitle, description, badge_text, cta_label, cta_url, original_price, discounted_price, is_active, created_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);""",
        """INSERT INTO portal_items
           (id, target_type, target_user_id, item_kind, title, subtitle, description, badge_text, cta_label, cta_url, original_price, discounted_price, is_active, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);""",
        (
            item_id, t_type, (target_user_id or "").strip(), kind,
            (title or "").strip(), (subtitle or "").strip(), (description or "").strip(),
            (badge_text or "").strip(), (cta_label or "").strip(), (cta_url or "").strip(),
            (original_price or "").strip(), (discounted_price or "").strip(), active_i, now_str,
        ),
    )
    return {
        "id": item_id, "target_type": t_type, "target_user_id": (target_user_id or "").strip(),
        "item_kind": kind, "title": (title or "").strip(), "subtitle": (subtitle or "").strip(),
        "description": (description or "").strip(), "badge_text": (badge_text or "").strip(),
        "cta_label": (cta_label or "").strip(), "cta_url": (cta_url or "").strip(),
        "original_price": (original_price or "").strip(), "discounted_price": (discounted_price or "").strip(),
        "is_active": bool(active_i), "created_at": now_str,
    }


def list_portal_items(
    target_type: Optional[str] = None,
    target_user_id: Optional[str] = None,
    active_only: bool = True,
) -> List[Dict[str, Any]]:
    rows = _db_fetchall(
        "SELECT * FROM portal_items ORDER BY created_at DESC;",
        "SELECT * FROM portal_items ORDER BY created_at DESC;",
    )
    out = []
    for r in rows:
        r["is_active"] = bool(r.get("is_active", 1))
        if active_only and not r["is_active"]:
            continue
        if target_type and r.get("target_type") not in (target_type, "all"):
            continue
        if target_user_id is not None:
            assigned = (r.get("target_user_id") or "").strip()
            if assigned and assigned != target_user_id:
                continue
        out.append(r)
    return out


def delete_portal_item(item_id: str) -> bool:
    if not item_id:
        return False
    return _db_exec(
        "DELETE FROM portal_items WHERE id = %s;",
        "DELETE FROM portal_items WHERE id = ?;",
        (item_id,),
    )


def _row_to_business_finder(row: Dict[str, Any]) -> Dict[str, Any]:
    def _loads(val, default):
        if not val:
            return default
        if isinstance(val, (dict, list)):
            return val
        try:
            return json.loads(val)
        except Exception:
            return default

    return {
        "id": row.get("id") or "",
        "student_id": str(row.get("student_id") or ""),
        "participant_name": row.get("participant_name") or "",
        "phone": row.get("phone") or "",
        "email": row.get("email") or "",
        "company_name": row.get("company_name") or "",
        "designation": row.get("designation") or "",
        "city": row.get("city") or "",
        "address": row.get("address") or "",
        "readiness_score": int(row.get("readiness_score") or 0),
        "attitude_score": int(row.get("attitude_score") or 0),
        "education_level": row.get("education_level") or "",
        "current_status": row.get("current_status") or "",
        "region": row.get("region") or "",
        "top_education_ideas": _loads(row.get("top_education_ideas_json"), []),
        "top_other_ideas": _loads(row.get("top_other_ideas_json"), []),
        "dimensions": _loads(row.get("dimensions_json"), {}),
        "answers": _loads(row.get("answers_json"), {}),
        "result_summary": _loads(row.get("result_summary_json"), {}),
        "created_at": row.get("created_at") or "",
    }


def save_business_finder_submission(student: Dict[str, Any], payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rand_num = secrets.randbelow(9000) + 1000
    entry_id = f"BF-{datetime.now().strftime('%Y')}-{rand_num}"
    student_id = str(student.get("id") or "")
    participant_name = (payload.get("participant_name") or student.get("name") or "").strip()[:160]
    phone = (payload.get("phone") or student.get("phone") or "").strip()[:64]
    email = (student.get("email") or payload.get("email") or "").strip().lower()[:255]
    company_name = (payload.get("company_name") or student.get("company_name") or "").strip()[:255]
    designation = (payload.get("designation") or student.get("designation") or "").strip()[:128]
    city = (payload.get("city") or student.get("city") or "").strip()[:128]
    address = (payload.get("address") or student.get("address") or "").strip()[:400]
    readiness_score = max(0, min(100, int(payload.get("readiness_score") or 0)))
    attitude_score = max(0, min(100, int(payload.get("attitude_score") or 0)))
    education_level = str(payload.get("education_level") or "")[:64]
    current_status = str(payload.get("current_status") or "")[:64]
    region = str(payload.get("region") or "")[:64]
    top_edu_json = json.dumps(payload.get("top_education_ideas") or [], ensure_ascii=False)
    top_oth_json = json.dumps(payload.get("top_other_ideas") or [], ensure_ascii=False)
    dims_json = json.dumps(payload.get("dimensions") or {}, ensure_ascii=False)
    ans_json = json.dumps(payload.get("answers") or {}, ensure_ascii=False)
    summary_json = json.dumps(payload.get("result_summary") or {}, ensure_ascii=False)

    ok = _db_exec(
        """
        INSERT INTO business_finder_submissions (
            id, student_id, participant_name, phone, email, company_name, designation,
            city, address, readiness_score, attitude_score, education_level, current_status,
            region, top_education_ideas_json, top_other_ideas_json, dimensions_json,
            answers_json, result_summary_json, created_at
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s);
        """,
        """
        INSERT INTO business_finder_submissions (
            id, student_id, participant_name, phone, email, company_name, designation,
            city, address, readiness_score, attitude_score, education_level, current_status,
            region, top_education_ideas_json, top_other_ideas_json, dimensions_json,
            answers_json, result_summary_json, created_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?);
        """,
        (
            entry_id, student_id, participant_name, phone, email, company_name, designation,
            city, address, readiness_score, attitude_score, education_level, current_status,
            region, top_edu_json, top_oth_json, dims_json, ans_json, summary_json, now_str,
        ),
    )
    return get_business_finder_by_id(entry_id) if ok else None


def get_business_finder_by_id(entry_id: str) -> Optional[Dict[str, Any]]:
    if not entry_id:
        return None
    row = _db_fetchone(
        "SELECT * FROM business_finder_submissions WHERE id = %s;",
        "SELECT * FROM business_finder_submissions WHERE id = ?;",
        (entry_id,),
    )
    return _row_to_business_finder(row) if row else None


def get_business_finder_for_student(student_id: str, email: str = "") -> List[Dict[str, Any]]:
    rows = _db_fetchall(
        "SELECT * FROM business_finder_submissions WHERE student_id = %s OR (LOWER(email) = LOWER(%s) AND %s != '') ORDER BY created_at DESC;",
        "SELECT * FROM business_finder_submissions WHERE student_id = ? OR (LOWER(email) = LOWER(?) AND ? != '') ORDER BY created_at DESC;",
        (str(student_id or ""), (email or "").strip(), (email or "").strip()),
    )
    return [_row_to_business_finder(r) for r in rows]


def get_all_business_finder_submissions() -> List[Dict[str, Any]]:
    rows = _db_fetchall(
        "SELECT * FROM business_finder_submissions ORDER BY created_at DESC;",
        "SELECT * FROM business_finder_submissions ORDER BY created_at DESC;",
        (),
    )
    return [_row_to_business_finder(r) for r in rows]


def delete_business_finder_submission(entry_id: str) -> bool:
    if not entry_id:
        return False
    return _db_exec(
        "DELETE FROM business_finder_submissions WHERE id = %s;",
        "DELETE FROM business_finder_submissions WHERE id = ?;",
        (entry_id,),
    )


def export_full_backup() -> Dict[str, Any]:
    """Exports full portable backup of CMS, submissions, accounts, portal items, and cohort codes."""
    return {
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cms_content": get_all_cms_content(),
        "submissions": get_all_submissions(),
        "inquiries": get_all_inquiries(),
        "students": get_all_students(),
        "portal_items": list_portal_items(active_only=False),
        "cohort_codes": list_cohort_codes(),
        "business_finder_submissions": get_all_business_finder_submissions(),
    }


def import_full_backup(snapshot: Dict[str, Any]) -> Dict[str, int]:
    """Restores CMS, submissions, and portal assignments from a portable JSON snapshot."""
    counts = {"cms_sections": 0, "submissions": 0, "portal_items": 0}
    cms = snapshot.get("cms_content") or {}
    if isinstance(cms, dict):
        for k, v in cms.items():
            if save_cms_section(k, v):
                counts["cms_sections"] += 1
    for sub in snapshot.get("submissions") or []:
        if isinstance(sub, dict) and sub.get("id"):
            if save_new_submission(sub):
                counts["submissions"] += 1
    for item in snapshot.get("portal_items") or []:
        if isinstance(item, dict) and item.get("title"):
            create_portal_item(
                title=item["title"],
                target_type=item.get("target_type", "student"),
                target_user_id=item.get("target_user_id", ""),
                item_kind=item.get("item_kind", "offer"),
                subtitle=item.get("subtitle", ""),
                description=item.get("description", ""),
                badge_text=item.get("badge_text", ""),
                cta_label=item.get("cta_label", ""),
                cta_url=item.get("cta_url", ""),
                original_price=item.get("original_price", ""),
                discounted_price=item.get("discounted_price", ""),
                is_active=bool(item.get("is_active", True)),
            )
            counts["portal_items"] += 1
    return counts


# Auto-initialize database schema on startup
init_db()
