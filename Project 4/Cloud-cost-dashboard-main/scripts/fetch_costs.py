#!/usr/bin/env python3
"""
fetch_costs.py

Fetches the last 30 days of AWS costs grouped by service using the
Cost Explorer API, prints the results as a formatted table, and inserts
them into a PostgreSQL table called `cost_snapshots`.

Prerequisites:
    - AWS credentials configured via `aws configure` (or env vars / IAM role)
    - boto3 installed:     pip install boto3
    - psycopg2 installed:  pip install psycopg2-binary
    - Cost Explorer must be enabled in your AWS account

PostgreSQL connection is configured via environment variables (or edit
the DB_CONFIG dict below):
    PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD

Table DDL (created automatically if it doesn't exist):
    CREATE TABLE cost_snapshots (
        date        DATE        NOT NULL,
        service     TEXT        NOT NULL,
        account_id  TEXT        NOT NULL,
        amount      NUMERIC(18,6) NOT NULL,
        currency    TEXT        NOT NULL,
        PRIMARY KEY (date, service, account_id)
    );
"""

import os
import sys
from datetime import date, timedelta
from pathlib import Path


def _load_dotenv(env_path: Path) -> None:
    """Minimal .env loader — no extra dependencies required."""
    if not env_path.exists():
        return
    with open(env_path) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


# Load .env from the project root (two levels up from scripts/)
_load_dotenv(Path(__file__).resolve().parent.parent / ".env")


try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    print("ERROR: boto3 is not installed. Run: pip install boto3")
    sys.exit(1)

try:
    import psycopg2
    from psycopg2.extras import execute_values
except ImportError:
    print("ERROR: psycopg2 is not installed. Run: pip install psycopg2-binary")
    sys.exit(1)


# ── PostgreSQL connection config ─────────────────────────────────────────────
# Values fall back to environment variables; override here or export them.
DB_CONFIG: dict = {
    "host":     os.getenv("PGHOST",     "localhost"),
    "port":     int(os.getenv("PGPORT", "5432")),
    "dbname":   os.getenv("PGDATABASE", "cloud_costs"),
    "user":     os.getenv("PGUSER",     "postgres"),
    "password": os.getenv("PGPASSWORD", ""),
}


# ── Date range ──────────────────────────────────────────────────────────────
TODAY = date.today()
START_DATE = (TODAY - timedelta(days=30)).isoformat()
END_DATE = TODAY.isoformat()


def get_account_id() -> str:
    """
    Return the AWS account ID of the currently authenticated principal
    using STS GetCallerIdentity (no special permissions required).
    """
    try:
        sts = boto3.client("sts")
        return sts.get_caller_identity()["Account"]
    except (ClientError, BotoCoreError) as exc:
        print(f"WARNING: Could not retrieve account ID via STS: {exc}")
        return "unknown"


def fetch_costs_by_service() -> list[dict]:
    """
    Call Cost Explorer get_cost_and_usage and return a list of
    {'service': str, 'amount': float, 'unit': str} records,
    sorted by amount descending.
    """
    client = boto3.client("ce", region_name="us-east-1")

    paginator_kwargs = dict(
        TimePeriod={"Start": START_DATE, "End": END_DATE},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )

    results = []

    # Cost Explorer's get_cost_and_usage supports pagination via NextPageToken
    next_token = None
    while True:
        if next_token:
            paginator_kwargs["NextPageToken"] = next_token

        try:
            response = client.get_cost_and_usage(**paginator_kwargs)
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            msg = exc.response["Error"]["Message"]
            print(f"AWS ClientError [{code}]: {msg}")
            sys.exit(1)
        except BotoCoreError as exc:
            print(f"BotoCoreError: {exc}")
            sys.exit(1)

        # Aggregate across all result-by-time periods (covers multi-month edge)
        for period in response.get("ResultsByTime", []):
            for group in period.get("Groups", []):
                service_name = group["Keys"][0]
                metrics = group["Metrics"]["UnblendedCost"]
                amount = float(metrics["Amount"])
                unit = metrics["Unit"]

                # Merge if service already seen (can span multiple MONTHLY buckets)
                existing = next(
                    (r for r in results if r["service"] == service_name), None
                )
                if existing:
                    existing["amount"] += amount
                else:
                    results.append(
                        {"service": service_name, "amount": amount, "unit": unit}
                    )

        next_token = response.get("NextPageToken")
        if not next_token:
            break

    # Sort by cost descending
    results.sort(key=lambda x: x["amount"], reverse=True)
    return results


def print_table(records: list[dict]) -> None:
    """Render cost records as an aligned ASCII table."""
    if not records:
        print("No cost data found for the specified period.")
        return

    # Column widths
    svc_col_width = max(len(r["service"]) for r in records)
    svc_col_width = max(svc_col_width, len("SERVICE"))

    header = (
        f"{'#':>4}  "
        f"{'SERVICE':<{svc_col_width}}  "
        f"{'COST (USD)':>14}  "
        f"{'UNIT':<6}"
    )
    separator = "-" * len(header)

    print(f"\nAWS Cost Report  |  {START_DATE} → {END_DATE}")
    print(separator)
    print(header)
    print(separator)

    total = 0.0
    for idx, row in enumerate(records, start=1):
        amount = row["amount"]
        total += amount
        print(
            f"{idx:>4}  "
            f"{row['service']:<{svc_col_width}}  "
            f"{amount:>14.4f}  "
            f"{row['unit']:<6}"
        )

    print(separator)
    print(
        f"{'TOTAL':<{svc_col_width + 6}}  "
        f"{total:>14.4f}  USD"
    )
    print(separator)
    print(f"\nServices listed: {len(records)}")


def insert_to_postgres(records: list[dict], account_id: str) -> None:
    """
    Insert (or upsert) cost records into the `cost_snapshots` PostgreSQL table.

    Uses ON CONFLICT DO UPDATE so re-running the script is idempotent —
    existing rows for the same (date, service, account_id) are refreshed.
    """
    if not records:
        print("Nothing to insert.")
        return

    create_table_sql = """
        CREATE TABLE IF NOT EXISTS cost_snapshots (
            date        DATE            NOT NULL,
            service     TEXT            NOT NULL,
            account_id  TEXT            NOT NULL,
            amount      NUMERIC(18, 6)  NOT NULL,
            currency    TEXT            NOT NULL,
            PRIMARY KEY (date, service, account_id)
        );
    """

    upsert_sql = """
        INSERT INTO cost_snapshots (date, service, account_id, amount, currency)
        VALUES %s
        ON CONFLICT (date, service, account_id)
        DO UPDATE SET
            amount   = EXCLUDED.amount,
            currency = EXCLUDED.currency;
    """

    # Use END_DATE as the snapshot date (represents "cost up to today")
    snapshot_date = END_DATE

    rows = [
        (
            snapshot_date,
            r["service"],
            account_id,
            r["amount"],
            r["unit"],          # unit from CE is the currency code, e.g. "USD"
        )
        for r in records
    ]

    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                cur.execute(create_table_sql)
                execute_values(cur, upsert_sql, rows)
        conn.close()
        print(f"\n✓ Inserted / updated {len(rows)} row(s) in cost_snapshots.")
        print(
            f"  DB: {DB_CONFIG['user']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}"
            f"/{DB_CONFIG['dbname']}"
        )
    except psycopg2.OperationalError as exc:
        print(f"\nERROR: Could not connect to PostgreSQL: {exc}")
        print("  Check DB_CONFIG values or set PGHOST / PGPORT / PGDATABASE / PGUSER / PGPASSWORD.")
        sys.exit(1)
    except psycopg2.Error as exc:
        print(f"\nPostgreSQL error: {exc}")
        sys.exit(1)


def main() -> None:
    print(f"Fetching AWS costs from {START_DATE} to {END_DATE} …")

    account_id = get_account_id()
    print(f"AWS Account ID : {account_id}")

    records = fetch_costs_by_service()
    print_table(records)

    insert_to_postgres(records, account_id)


if __name__ == "__main__":
    main()
