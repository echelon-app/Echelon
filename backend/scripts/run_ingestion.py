"""Manual CLI runner for the opportunity ingestion pipeline.

Pulls live opportunities from the configured source adapter, filters them for quality, enriches them with Gemini career track classification,
and upserts them into Postgres.

Usage:
    uv run python scripts/run_ingestion.py [--source vt|simplify|boards|all] [--max-items 25]
"""

import argparse
import logging
import sys
from pathlib import Path

# Add backend directory to sys.path so app modules import cleanly
_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

# Ensure root .env is loaded
_REPO_ROOT = _BACKEND_DIR.parent
from dotenv import load_dotenv

load_dotenv(_REPO_ROOT / ".env")

from app.services import postgres_service
from app.services.ingestion_service import IngestionServiceError, run_ingestion_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_ingestion")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run opportunity ingestion from source to Postgres."
    )
    parser.add_argument(
        "--source",
        choices=["vt", "simplify", "boards", "all"],
        default="vt",
        help="Source adapter to run (default: vt). boards = employer job boards (app/data/job_boards.json); all = every source.",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=20,
        help="Maximum number of passed opportunities to classify and persist (default: 20).",
    )
    args = parser.parse_args()

    logger.info("Initializing opportunity ingestion run...")
    try:
        results = run_ingestion_pipeline(
            source=args.source,
            max_items=args.max_items,
        )
        logger.info("Ingestion completed successfully!")
        logger.info("  Fetched:     %d", results["fetched"])
        logger.info("  Passed:      %d", results["filtered"])
        logger.info("  Classified:  %d", results["classified"])
        logger.info("  Reused:      %d (already classified)", results.get("reused", 0))
        logger.info("  Embedded:    %d", results.get("embedded", 0))
        logger.info("  Persisted:   %d", results["persisted"])
        logger.info("  Deactivated: %d (no longer listed by their source)", results.get("deactivated", 0))
        if results.get("quota_exhausted"):
            logger.warning("Daily Gemini quota ran out; re-run after midnight Pacific to classify the rest.")
        if results.get("embed_quota_exhausted"):
            logger.warning("Daily embedding quota ran out; re-run after midnight Pacific to embed the rest.")
    except IngestionServiceError as err:
        logger.error("Ingestion pipeline failed: %s", err)
        sys.exit(1)
    except Exception as exc:
        logger.exception("Unexpected error during ingestion: %s", exc)
        sys.exit(1)
    finally:
        # Without this, interpreter shutdown waits ~5s per pool thread and logs warnings.
        postgres_service.close_pool()


if __name__ == "__main__":
    main()

