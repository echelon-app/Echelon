"""Base interface for opportunity ingestion adapters."""

from abc import ABC, abstractmethod
from collections.abc import Iterator

from app.models.opportunity import Opportunity


class BaseSourceAdapter(ABC):
    """Abstract base class for all opportunity ingestion sources."""

    def __init__(self):
        # ``source_name`` values this adapter fetched completely in its last run (and that listed at least one
        # posting). Ingestion marks stored listings from these sources that weren't seen inactive. Adapters that
        # can't tell when a source was read completely leave it empty, and nothing of theirs is deactivated.
        self.completed_sources: set[str] = set()

    @abstractmethod
    def fetch_opportunities(self) -> Iterator[Opportunity]:
        """Fetch and yield standardized Opportunity objects from the source.

        Yields:
            Opportunity: A normalized opportunity.
        """
