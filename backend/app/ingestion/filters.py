"""Ingestion quality filters.

Drops scraped opportunities that a student couldn't act on (duplicates, missing or non-HTTP
apply links, missing title or organization) before they are classified or saved. Listings
from every field pass: Echelon serves students of all majors.
"""

import logging
import re

from app.models.opportunity import Opportunity

logger = logging.getLogger(__name__)


class IngestionPipeline:
    """Filters scraped opportunities on data quality."""

    def _has_valid_links(self, opp: Opportunity) -> bool:
        if not opp.apply_url:
            return False
        return bool(re.match(r"^https?://", opp.apply_url))

    def _is_high_quality(self, opp: Opportunity) -> bool:
        """Tests if the parsing successfully captured necessary metadata."""
        if not opp.title or len(opp.title) < 4:
            return False
        if not opp.organization or len(opp.organization) < 2:
            return False
        return True

    def process_batch(self, raw_opportunities: list[Opportunity]) -> list[Opportunity]:
        """Returns the opportunities that pass, in order, with duplicate apply links removed."""
        filtered = []
        rejected_counts = {"duplicate": 0, "invalid_link": 0, "low_quality": 0}

        seen_urls = set()
        for opp in raw_opportunities:
            if opp.apply_url in seen_urls:
                rejected_counts["duplicate"] += 1
                continue
            seen_urls.add(opp.apply_url)

            if not self._has_valid_links(opp):
                rejected_counts["invalid_link"] += 1
                continue

            if not self._is_high_quality(opp):
                rejected_counts["low_quality"] += 1
                continue

            filtered.append(opp)

        logger.info("Ingestion filters: passed %d, rejected %s", len(filtered), rejected_counts)
        return filtered
