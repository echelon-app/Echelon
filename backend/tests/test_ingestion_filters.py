"""Tests for the ingestion quality filters (app/ingestion/filters.py)."""

from app.ingestion.filters import IngestionPipeline
from app.models.opportunity import Opportunity


def _opp(id: str, title: str, org: str = "Acme Corp", apply_url: str | None = None, source: str = "SimplifyJobs"):
    return Opportunity(
        id=id,
        title=title,
        organization=org,
        opportunity_type="internship",
        description=f"{title} at {org}",
        source_url="https://example.com",
        source_name=source,
        apply_url=apply_url if apply_url is not None else f"https://example.com/{id}",
    )


def test_keeps_roles_from_every_field():
    opps = [
        _opp("a", "Marketing Intern"),
        _opp("b", "Accounting Intern"),
        _opp("c", "Human Resources Assistant"),
        _opp("d", "Biology Lab Assistant", org="Virginia Tech", source="Virginia Tech"),
        _opp("e", "Software Engineering Intern"),
    ]
    assert [o.id for o in IngestionPipeline().process_batch(opps)] == ["a", "b", "c", "d", "e"]


def test_rejects_missing_or_non_http_apply_links():
    opps = [
        _opp("a", "Marketing Intern", apply_url=""),
        _opp("b", "Marketing Intern", apply_url="mailto:jobs@example.com"),
        _opp("c", "Marketing Intern", apply_url="https://example.com/ok"),
    ]
    assert [o.id for o in IngestionPipeline().process_batch(opps)] == ["c"]


def test_rejects_short_title_or_organization():
    opps = [_opp("a", "SE"), _opp("b", "Finance Intern", org="X"), _opp("c", "Finance Intern")]
    assert [o.id for o in IngestionPipeline().process_batch(opps)] == ["c"]


def test_drops_duplicate_apply_links_keeping_the_first():
    opps = [
        _opp("a", "Finance Intern", apply_url="https://example.com/same"),
        _opp("b", "Finance Intern (copy)", apply_url="https://example.com/same"),
    ]
    assert [o.id for o in IngestionPipeline().process_batch(opps)] == ["a"]
