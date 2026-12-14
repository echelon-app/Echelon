"""Ingestion service for pulling opportunities, filtering, enriching, and persisting to Postgres.

This module provides the production ingestion pipeline separate from user-facing
recommendation workflows. It does NOT run automatically on user requests or UI refreshes.
"""

import logging
from collections.abc import Sequence
from typing import Any, Optional

from app.ingestion.base import BaseSourceAdapter
from app.ingestion.filters import IngestionPipeline
from app.ingestion.job_boards import JobBoardsAdapter
from app.ingestion.simplify_jobs import SimplifyJobsAdapter
from app.ingestion.virginia_tech import VirginiaTechAdapter
from app.models.opportunity import Opportunity
from app.services import gemini_service, matching, postgres_service

logger = logging.getLogger(__name__)

# How many classified opportunities to upsert at a time.
SAVE_BATCH_SIZE = 10

# Known dummy/simulation IDs and placeholders that must never be written to Postgres
_DISALLOWED_DUMMY_IDS = {"1", "2", "3", "dummy", "test-dummy", "mock-opp"}
_DISALLOWED_DUMMY_ORGS = {"mockorg", "dummycorp", "testorganization"}


class IngestionServiceError(Exception):
    """Raised when ingestion pipeline execution fails."""


def get_adapters_for_source(source: str) -> list[tuple[str, BaseSourceAdapter]]:
    """Return the configured adapters for a source selector."""
    adapters = {
        "simplify": SimplifyJobsAdapter,
        "vt": VirginiaTechAdapter,
        "boards": JobBoardsAdapter,
    }
    if source == "all":
        return [(name, adapter()) for name, adapter in adapters.items()]
    if source not in adapters:
        raise ValueError(f"Unknown source: {source}")
    return [(source, adapters[source]())]


def _is_real_opportunity(opp: Opportunity) -> bool:
    """Safeguard: verify an opportunity is not a known test/simulation dummy."""
    if opp.id.lower() in _DISALLOWED_DUMMY_IDS:
        return False
    if opp.organization.lower() in _DISALLOWED_DUMMY_ORGS:
        return False
    # Title must be reasonable length
    if not opp.title or len(opp.title.strip()) < 3:
        return False
    # Must have a valid apply URL or source URL
    url = opp.apply_url or opp.source_url
    if not url or not url.startswith(("http://", "https://")):
        return False
    return True


def run_ingestion_pipeline(
    source: str = "all",
    max_items: Optional[int] = None,
) -> dict[str, Any]:
    """Execute the full ingestion pipeline from source adapters to Postgres."""
    adapters_to_run = get_adapters_for_source(source)

    logger.info("Starting ingestion with sources %s...", source)

    raw_items = []
    processed_sources = 0
    failed_sources = []
    completed_sources: set[str] = set()
    for source_name, adapter in adapters_to_run:
        logger.info("Running adapter: %s", adapter.__class__.__name__)
        try:
            items = list(adapter.fetch_opportunities())
            logger.info("Adapter %s returned %d items", adapter.__class__.__name__, len(items))
            raw_items.extend(items)
            processed_sources += 1
            completed_sources |= getattr(adapter, "completed_sources", set())
        except Exception as e:
            logger.error("Adapter %s failed: %s", adapter.__class__.__name__, e)
            failed_sources.append(source_name)

    logger.info("Fetched %d total raw opportunities.", len(raw_items))

    # Reject any dummy/mock records
    legit_items = [opp for opp in raw_items if _is_real_opportunity(opp)]
    if len(legit_items) < len(raw_items):
        logger.info(
            "Rejected %d simulation/dummy records.", len(raw_items) - len(legit_items)
        )

    # 2. Filter via IngestionPipeline
    pipeline = IngestionPipeline()
    passed_items = pipeline.process_batch(legit_items)
    filtered_count = len(raw_items) - len(passed_items)
    logger.info("Passed ingestion filters: %d opportunities.", len(passed_items))

    # Everything that passed counts as still listed, including items --max-items leaves for a later run.
    seen_ids_by_source: dict[str, list[str]] = {name: [] for name in completed_sources}
    for opp in passed_items:
        if opp.source_name in seen_ids_by_source:
            seen_ids_by_source[opp.source_name].append(opp.id)

    if max_items is not None and max_items > 0:
        passed_items = passed_items[:max_items]
        logger.info("Truncated to max_items=%d for processing.", max_items)

    # 3. Classify with Gemini (career tracks, type, level) where tags are missing, and 4. upsert into Postgres.
    # Saving every SAVE_BATCH_SIZE items means an interrupted run keeps what it already classified.
    # Listings already stored with career tracks and a level reuse their tags, so re-runs only spend
    # Gemini quota on new listings and on ones classified before levels existed. If the daily quota
    # runs out, the rest are saved unclassified and picked up by a later run.
    classified_count = 0
    reused_count = 0
    persisted_count = 0
    quota_exhausted = False
    embedded_count = 0
    embed_quota_exhausted = False
    for start in range(0, len(passed_items), SAVE_BATCH_SIZE):
        batch = passed_items[start : start + SAVE_BATCH_SIZE]
        try:
            stored = postgres_service.get_opportunities_by_ids([o.id for o in batch])
        except Exception as exc:
            logger.error("Failed to read existing opportunities from Postgres: %s", exc)
            raise IngestionServiceError(f"Postgres lookup failed: {exc}") from exc
        for opp in batch:
            if opp.career_tracks and opp.level:
                continue
            existing = stored.get(opp.id)
            if existing is not None and existing.career_tracks and existing.level:
                _copy_tags(existing, opp)
                reused_count += 1
                continue
            if quota_exhausted:
                continue
            try:
                result = gemini_service.classify_opportunity(opp)
                if result is not None and result.tracks:
                    opp.career_tracks = result.tracks
                    opp.opportunity_type = result.opportunity_type or opp.opportunity_type
                    opp.level = result.level
                    classified_count += 1
            except gemini_service.GeminiQuotaExhaustedError as exc:
                quota_exhausted = True
                logger.warning(
                    "%s Saving the remaining listings unclassified; re-run after the quota resets.", exc
                )
            except Exception as exc:
                logger.warning(
                    "Gemini classification skipped for %s (%s): %s",
                    opp.id,
                    opp.title,
                    exc,
                )
        try:
            postgres_service.save_opportunities(batch)
        except Exception as exc:
            logger.error("Failed to persist opportunities into Postgres: %s", exc)
            raise IngestionServiceError(f"Postgres persistence failed: {exc}") from exc
        persisted_count += len(batch)
        logger.info("Persisted %d/%d opportunities.", persisted_count, len(passed_items))

        # 5. Embed listings whose text is new or changed (after saving, so the rows exist).
        if not embed_quota_exhausted:
            try:
                embedded_count += _embed_batch(batch)
            except gemini_service.GeminiQuotaExhaustedError as exc:
                embed_quota_exhausted = True
                logger.warning("%s Skipping embeddings for the rest of this run.", exc)
            except Exception as exc:
                # Embeddings improve ranking but aren't required; a later run fills them in.
                logger.warning("Embedding skipped for a batch of %d listings: %s", len(batch), exc)

    # 6. Listings a completely fetched source no longer lists have closed: take them out of the feed.
    deactivated_count = 0
    for name, seen_ids in sorted(seen_ids_by_source.items()):
        try:
            closed = postgres_service.deactivate_missing_opportunities(name, seen_ids)
        except Exception as exc:
            # Closed listings stay in the feed until the next run; everything new is already saved.
            logger.error("Failed to deactivate closed listings from %s: %s", name, exc)
            continue
        if closed:
            logger.info("Deactivated %d listings no longer listed by %s.", closed, name)
        deactivated_count += closed

    return {
        "processed_sources": processed_sources,
        "failed_sources": failed_sources,
        "total_fetched": len(raw_items),
        "total_filtered": filtered_count,
        "total_classified": classified_count,
        "total_reused": reused_count,
        "quota_exhausted": quota_exhausted,
        "total_embedded": embedded_count,
        "embed_quota_exhausted": embed_quota_exhausted,
        "total_persisted": persisted_count,
        "total_deactivated": deactivated_count,
        "fetched": len(raw_items),
        "filtered": len(passed_items),
        "classified": classified_count,
        "reused": reused_count,
        "embedded": embedded_count,
        "persisted": persisted_count,
        "deactivated": deactivated_count,
    }



def _copy_tags(stored: Opportunity, opp: Opportunity) -> None:
    """Give a freshly scraped listing the classification already stored for it."""
    opp.career_tracks = stored.career_tracks
    opp.opportunity_type = stored.opportunity_type
    opp.level = stored.level


def _embed_batch(batch: list[Opportunity]) -> int:
    """Embed listings in ``batch`` that lack a current embedding; returns how many were embedded."""
    model = gemini_service.EMBEDDING_MODEL
    texts = {o.id: matching.opportunity_text(o) for o in batch}
    hashes = {opp_id: matching.text_hash(t) for opp_id, t in texts.items()}
    stored = postgres_service.get_opportunity_embedding_hashes(list(texts), model)
    todo = [opp_id for opp_id in texts if stored.get(opp_id) != hashes[opp_id]]
    if not todo:
        return 0
    vectors = gemini_service.embed_texts(
        [texts[opp_id] for opp_id in todo], gemini_service.EMBED_TASK_DOCUMENT
    )
    postgres_service.save_opportunity_embeddings(
        [(opp_id, vector, hashes[opp_id]) for opp_id, vector in zip(todo, vectors)], model
    )
    return len(todo)
