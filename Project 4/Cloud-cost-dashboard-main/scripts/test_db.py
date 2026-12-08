#!/usr/bin/env python3
"""
test_db.py

Quick smoke-test for the PostgreSQL connection and cost_snapshots table.
Reads credentials from the .env file in the project root (or env vars).

Usage:
    python scripts/test_db.py
"""

import os
import sys
from pathlib import Path


# ── Load .env from project root ──────────────────────────────────────────────
def load_dotenv(env_path: Path) -> None:
    """Minimal .env loader — no extra dependencies needed."""
    if not env_path.exists():
        return
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


load_dotenv(Path(__file__).parent.parent / ".env")


try:
    import psycopg2
    from psycopg2.extras import execute_values
except ImportError:
    print("ERROR: psycopg2 not installed. Run: pip install psycopg2-binary")
    sys.exit(1)


DB_CONFIG = {
    "host":     os.getenv("PGHOST",     "localhost"),
    "port":     int(os.getenv("PGPORT", "5432")),
    "dbname":   os.getenv("PGDATABASE", "cloud_costs"),
    "user":     os.getenv("PGUSER",     "postgres"),
    "password": os.getenv("PGPASSWORD", ""),
}

CREATE_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS cost_snapshots (
        date        DATE            NOT NULL,
        service     TEXT            NOT NULL,
        account_id  TEXT            NOT NULL,
        amount      NUMERIC(18, 6)  NOT NULL,
        currency    TEXT            NOT NULL,
        PRIMARY KEY (date, service, account_id)
    );
"""

SAMPLE_ROWS = [
    ("2026-07-04", "Amazon S3",                   "123456789012", 1.2345, "USD"),
    ("2026-07-04", "Amazon EC2",                  "123456789012", 6.5000, "USD"),
    ("2026-07-04", "Amazon RDS",                  "123456789012", 0.2581, "USD"),
]

UPSERT_SQL = """
    INSERT INTO cost_snapshots (date, service, account_id, amount, currency)
    VALUES %s
    ON CONFLICT (date, service, account_id)
    DO UPDATE SET amount = EXCLUDED.amount, currency = EXCLUDED.currency;
"""

SEP = "-" * 60


def run_test() -> None:
    print(SEP)
    print("  PostgreSQL Connection Test")
    print(SEP)
    print(f"  Host     : {DB_CONFIG['host']}:{DB_CONFIG['port']}")
    print(f"  Database : {DB_CONFIG['dbname']}")
    print(f"  User     : {DB_CONFIG['user']}")
    print(SEP)

    # 1. Connect
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        print("✓ Connected to PostgreSQL")
    except psycopg2.OperationalError as exc:
        print(f"✗ Connection failed: {exc}")
        sys.exit(1)

    with conn:
        with conn.cursor() as cur:

            # 2. Server version
            cur.execute("SELECT version();")
            version = cur.fetchone()[0]
            print(f"✓ Server : {version.split(',')[0]}")

            # 3. Create table
            cur.execute(CREATE_TABLE_SQL)
            print("✓ cost_snapshots table ready (created if not existed)")

            # 4. Insert sample rows
            execute_values(cur, UPSERT_SQL, SAMPLE_ROWS)
            print(f"✓ Inserted / upserted {len(SAMPLE_ROWS)} sample row(s)")

            # 5. Read back and display
            cur.execute(
                "SELECT date, service, account_id, amount, currency "
                "FROM cost_snapshots ORDER BY amount DESC;"
            )
            rows = cur.fetchall()

    conn.close()

    print(SEP)
    print(f"  {'DATE':<12}  {'SERVICE':<30}  {'AMOUNT':>10}  CURR")
    print(SEP)
    for r in rows:
        print(f"  {str(r[0]):<12}  {r[1]:<30}  {float(r[3]):>10.4f}  {r[4]}")
    print(SEP)
    print(f"✓ Total rows in table: {len(rows)}")
    print(SEP)
    print("All tests passed.")


if __name__ == "__main__":
    run_test()
