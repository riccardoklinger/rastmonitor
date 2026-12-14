"""
Prune old data to keep storage bounded:
  - Raw parking_status rows older than 72 hours
  - Daily aggregates older than 6 months
  - Page view counts older than 365 days
  - Roadwork snapshots older than 90 days, keeping the latest snapshot

Runs at 02:30 daily — after aggregate_daily.py has processed yesterday's raw rows.
"""

import sys
import logging
from db import get_connection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [prune_raw] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)


def prune(conn):
    with conn:
        with conn.cursor() as cur:
            # Raw data: keep last 72 hours
            cur.execute("""
                DELETE FROM parking_status
                WHERE fetched_at < now() - INTERVAL '72 hours'
            """)
            log.info("Deleted %d raw rows older than 72h.", cur.rowcount)

            # Daily aggregates: keep last 6 months
            cur.execute("""
                DELETE FROM parking_status_daily
                WHERE day < now() - INTERVAL '6 months'
            """)
            log.info("Deleted %d daily aggregate rows older than 6 months.", cur.rowcount)

            # Page views: keep last 365 days
            cur.execute("""
                DELETE FROM page_views
                WHERE day < CURRENT_DATE - INTERVAL '365 days'
            """)
            log.info("Deleted %d page_view rows older than 365 days.", cur.rowcount)

            cur.execute("SELECT to_regclass('public.roadwork_snapshots')")
            if cur.fetchone()[0] is not None:
                cur.execute("SELECT pg_advisory_xact_lock(hashtext('roadworks-snapshot-storage'))")
                cur.execute("""
                    DELETE FROM roadwork_snapshots
                    WHERE imported_at < now() - INTERVAL '90 days'
                      AND id <> (SELECT id FROM roadwork_snapshots ORDER BY imported_at DESC, id DESC LIMIT 1)
                """)
                log.info("Deleted %d roadwork snapshots older than 90 days.", cur.rowcount)
                cur.execute("SELECT to_regclass('public.roadwork_record_versions')")
                if cur.fetchone()[0] is not None:
                    cur.execute("""
                        DELETE FROM roadwork_record_versions v
                        WHERE NOT EXISTS (
                            SELECT 1 FROM roadwork_snapshot_versions sv
                            WHERE sv.record_version_id = v.id
                        )
                    """)
                    log.info("Deleted %d unreferenced roadwork record versions.", cur.rowcount)


def main():
    conn = get_connection()
    try:
        prune(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Fatal error in prune_raw")
        sys.exit(1)
