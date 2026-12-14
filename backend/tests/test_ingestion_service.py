"""Unit tests for the production opportunity ingestion service."""

from unittest.mock import MagicMock, patch

import pytest

from app.ingestion.base import BaseSourceAdapter
from app.models.opportunity import CareerTrackAffinity, Opportunity
from app.services.postgres_service import PostgresServiceError
from app.services.gemini_service import OpportunityClassification
from app.services.ingestion_service import IngestionServiceError, run_ingestion_pipeline


@pytest.fixture(autouse=True)
def no_stored_opportunities():
    """By default nothing is stored yet, so every listing needs classification."""
    with patch("app.services.postgres_service.get_opportunities_by_ids", return_value={}) as mock_lookup:
        yield mock_lookup


@pytest.fixture(autouse=True)
def embeddings():
    """Embedding calls are mocked: nothing stored, one fake vector per text."""
    with (
        patch("app.services.postgres_service.get_opportunity_embedding_hashes", return_value={}) as hashes,
        patch(
            "app.services.gemini_service.embed_texts",
            side_effect=lambda texts, task: [[1.0, 0.0] for _ in texts],
        ) as embed,
        patch("app.services.postgres_service.save_opportunity_embeddings") as save,
    ):
        yield {"hashes": hashes, "embed": embed, "save": save}


class MockAdapter(BaseSourceAdapter):
    def __init__(self, opportunities: list[Opportunity]):
        self._opps = opportunities

    def fetch_opportunities(self):
        yield from self._opps


def _make_opp(
    id: str,
    title: str,
    org: str,
    apply_url: str = "https://example.com/apply",
    opp_type: str = "internship",
    career_tracks: list[CareerTrackAffinity] = None,
) -> Opportunity:
    return Opportunity(
        id=id,
        title=title,
        organization=org,
        opportunity_type=opp_type,
        description=f"{title} at {org}",
        source_url="https://example.com",
        apply_url=apply_url,
        active=True,
        career_tracks=career_tracks or [],
    )


def _classified(tracks, opportunity_type="internship", level="student") -> OpportunityClassification:
    return OpportunityClassification(tracks=tracks, opportunity_type=opportunity_type, level=level)


class TestIngestionPipelineService:
    def test_run_ingestion_filters_and_persists(self):
        """Valid opportunities from any field pass filters, receive classification, and persist to Postgres."""
        opp_valid_tech = _make_opp("tech-101", "Software Engineering Intern", "Acme Corp", apply_url="https://example.com/tech-101")
        opp_non_tech = _make_opp("mkt-202", "Marketing Intern", "Brand Corp", apply_url="https://example.com/mkt-202")
        opp_low_quality = _make_opp("bad-303", "SE", "X")  # Too short title/org

        adapter = MockAdapter([opp_valid_tech, opp_non_tech, opp_low_quality])
        mock_result = _classified([CareerTrackAffinity(track="software_engineering", weight=1.0)])

        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=mock_result) as mock_classify,
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("simplify", adapter)]),
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert results["processed_sources"] == 1
        assert results["total_fetched"] == 3
        assert results["total_filtered"] == 1  # low-quality only; non-tech roles are kept
        assert results["total_persisted"] == 2

        mock_save.assert_called_once()
        saved_opps = mock_save.call_args[0][0]
        assert [o.id for o in saved_opps] == ["tech-101", "mkt-202"]

    def test_rejects_dummy_simulation_records(self):
        """Simulation dummy records (e.g. id='1', '2', '3') must never be persisted."""
        dummy_1 = _make_opp("1", "Software Engineer", "Stripe")
        dummy_2 = _make_opp("2", "Marketing Intern", "Hubspot")
        dummy_3 = _make_opp("3", "Data Science Co-op", "Netflix")
        valid_opp = _make_opp("real-vt-42", "Robotics Research Assistant", "Virginia Tech")

        adapter = MockAdapter([dummy_1, dummy_2, dummy_3, valid_opp])

        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None),
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("simplify", adapter)]),
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert results["total_fetched"] == 4
        assert results["total_filtered"] == 3
        assert results["total_persisted"] == 1

        mock_save.assert_called_once()
        saved_opps = mock_save.call_args[0][0]
        assert len(saved_opps) == 1
        assert saved_opps[0].id == "real-vt-42"

    def test_adapter_fetch_failure_raises(self):
        """If adapter fetch raises an unhandled error, the loop logs and continues, failing only that source."""
        failing_adapter = MagicMock()
        failing_adapter.fetch_opportunities.side_effect = ConnectionError("Network down")

        # Now it catches and logs, so it won't raise
        with patch(
            "app.services.ingestion_service.get_adapters_for_source",
            return_value=[("simplify", failing_adapter)],
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert results["total_fetched"] == 0
        assert "simplify" in results["failed_sources"]

    def test_postgres_persistence_failure_raises(self):
        """If Postgres persistence fails, IngestionServiceError is raised."""
        valid_opp = _make_opp("tech-555", "Cloud Systems Engineer", "TechCorp")
        adapter = MockAdapter([valid_opp])

        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None),
            patch(
                "app.services.postgres_service.save_opportunities",
                side_effect=PostgresServiceError("Warehouse unreachable"),
            ),
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("simplify", adapter)]),
        ):
            with pytest.raises(IngestionServiceError) as excinfo:
                run_ingestion_pipeline(source="simplify")

            assert "Postgres persistence failed" in str(excinfo.value)



class TestIncrementalPersistence:
    @staticmethod
    def _tech_opps(n: int) -> list[Opportunity]:
        return [
            _make_opp(f"tech-{i}", "Software Engineering Intern", f"Company {i}",
                      apply_url=f"https://example.com/apply/{i}")
            for i in range(n)
        ]

    def test_saves_in_batches(self):
        """Opportunities are upserted every SAVE_BATCH_SIZE items, not once at the end."""
        adapter = MockAdapter(self._tech_opps(25))
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None),
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("simplify", adapter)]),
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert [len(c.args[0]) for c in mock_save.call_args_list] == [10, 10, 5]
        assert results["total_persisted"] == 25

    def test_failure_keeps_earlier_batches(self):
        """A failed save raises, but batches saved before it stay saved and later ones aren't classified."""
        adapter = MockAdapter(self._tech_opps(25))
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None) as mock_classify,
            patch(
                "app.services.postgres_service.save_opportunities",
                side_effect=[None, PostgresServiceError("connection lost")],
            ) as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("simplify", adapter)]),
        ):
            with pytest.raises(IngestionServiceError):
                run_ingestion_pipeline(source="simplify")

        assert mock_save.call_count == 2
        assert mock_classify.call_count == 20


class TestQuotaAwareClassification:
    def test_reuses_stored_tags(self, no_stored_opportunities):
        """Listings already stored with tracks and a level keep their tags and aren't sent to Gemini again."""
        stored_tracks = [CareerTrackAffinity(track="ai_ml", weight=1.0)]
        known = _make_opp("known-1", "Machine Learning Intern", "Known Co", apply_url="https://example.com/a/1")
        new = _make_opp("new-1", "Marketing Coordinator", "New Co", apply_url="https://example.com/a/2")
        no_stored_opportunities.return_value = {
            "known-1": known.model_copy(
                update={"career_tracks": stored_tracks, "opportunity_type": "co-op", "level": "student"}
            )
        }
        adapter = MockAdapter([known, new])
        new_tracks = [CareerTrackAffinity(track="marketing_communications", weight=1.0)]
        with (
            patch(
                "app.services.gemini_service.classify_opportunity",
                return_value=_classified(new_tracks, opportunity_type="job", level="entry_level"),
            ) as mock_classify,
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("simplify", adapter)]),
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert [c.args[0].id for c in mock_classify.call_args_list] == ["new-1"]
        assert results["total_reused"] == 1
        assert results["total_classified"] == 1
        saved = {o.id: (o.career_tracks, o.opportunity_type, o.level) for o in mock_save.call_args[0][0]}
        assert saved == {
            "known-1": (stored_tracks, "co-op", "student"),
            "new-1": (new_tracks, "job", "entry_level"),
        }

    def test_reclassifies_stored_listings_without_a_level(self, no_stored_opportunities):
        """Listings classified before levels existed are classified again."""
        old = _make_opp("old-1", "Accounting Intern", "Old Co", apply_url="https://example.com/a/3")
        no_stored_opportunities.return_value = {
            "old-1": old.model_copy(update={"career_tracks": [CareerTrackAffinity(track="research", weight=1.0)]})
        }
        new_tracks = [CareerTrackAffinity(track="accounting_audit", weight=1.0)]
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=_classified(new_tracks)) as mock_classify,
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source",
                  return_value=[("simplify", MockAdapter([old]))]),
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert mock_classify.call_count == 1
        assert results["total_reused"] == 0
        saved = mock_save.call_args[0][0][0]
        assert (saved.career_tracks, saved.level) == (new_tracks, "student")

    def test_keeps_source_type_when_classifier_gives_none(self):
        opp = _make_opp("grant-1", "Undergraduate Research Grant", "Virginia Tech", opp_type="grant",
                        apply_url="https://example.com/a/4")
        result = OpportunityClassification(
            tracks=[CareerTrackAffinity(track="research", weight=1.0)], opportunity_type=None, level=None
        )
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=result),
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source",
                  return_value=[("vt", MockAdapter([opp]))]),
        ):
            run_ingestion_pipeline(source="vt")

        saved = mock_save.call_args[0][0][0]
        assert (saved.opportunity_type, saved.level) == ("grant", None)

    def test_daily_quota_stops_classification_but_saves_everything(self):
        """After a daily-quota error, remaining listings are saved unclassified without more Gemini calls."""
        from app.services.gemini_service import GeminiQuotaExhaustedError

        opps = [
            _make_opp(f"tech-{i}", "Software Engineering Intern", f"Company {i}",
                      apply_url=f"https://example.com/apply/{i}")
            for i in range(5)
        ]
        tracks = [CareerTrackAffinity(track="software_engineering", weight=1.0)]
        with (
            patch(
                "app.services.gemini_service.classify_opportunity",
                side_effect=[_classified(tracks), GeminiQuotaExhaustedError("daily quota")],
            ) as mock_classify,
            patch("app.services.postgres_service.save_opportunities") as mock_save,
            patch("app.services.ingestion_service.get_adapters_for_source",
                  return_value=[("simplify", MockAdapter(opps))]),
        ):
            results = run_ingestion_pipeline(source="simplify")

        assert mock_classify.call_count == 2
        assert results["quota_exhausted"] is True
        assert results["total_classified"] == 1
        assert results["total_persisted"] == 5
        assert len(mock_save.call_args[0][0]) == 5


class TestEmbeddingDuringIngestion:
    @staticmethod
    def _opps(n):
        return [
            _make_opp(f"tech-{i}", "Software Engineering Intern", f"Company {i}",
                      apply_url=f"https://example.com/apply/{i}")
            for i in range(n)
        ]

    def _run(self, opps):
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None),
            patch("app.services.postgres_service.save_opportunities"),
            patch("app.services.ingestion_service.get_adapters_for_source",
                  return_value=[("simplify", MockAdapter(opps))]),
        ):
            return run_ingestion_pipeline(source="simplify")

    def test_embeds_only_new_or_changed_listings(self, embeddings):
        from app.services import matching

        opps = self._opps(3)
        unchanged = matching.text_hash(matching.opportunity_text(opps[0]))
        embeddings["hashes"].return_value = {"tech-0": unchanged, "tech-1": "stale-hash"}

        results = self._run(opps)

        embedded_texts = embeddings["embed"].call_args.args[0]
        assert len(embedded_texts) == 2  # tech-1 (changed) and tech-2 (new)
        saved_ids = [row[0] for row in embeddings["save"].call_args.args[0]]
        assert saved_ids == ["tech-1", "tech-2"]
        assert results["total_embedded"] == 2

    def test_embedding_failure_does_not_fail_ingestion(self, embeddings):
        from app.services.gemini_service import GeminiServiceError

        embeddings["embed"].side_effect = GeminiServiceError("boom")
        results = self._run(self._opps(3))
        assert results["total_persisted"] == 3
        assert results["total_embedded"] == 0

    def test_daily_embedding_quota_stops_embedding_for_the_run(self, embeddings):
        from app.services.gemini_service import GeminiQuotaExhaustedError

        embeddings["embed"].side_effect = GeminiQuotaExhaustedError("daily")
        results = self._run(self._opps(25))  # three batches of 10/10/5
        assert embeddings["embed"].call_count == 1
        assert results["embed_quota_exhausted"] is True
        assert results["total_persisted"] == 25


class TestDeactivatingClosedListings:
    @staticmethod
    def _adapter(opps, completed):
        adapter = MockAdapter(opps)
        adapter.completed_sources = set(completed)
        return adapter

    @staticmethod
    def _opps(n, source="Acme careers (Greenhouse)"):
        return [
            _make_opp(f"gh-{i}", f"Finance Intern {i}", "Acme", apply_url=f"https://example.com/gh/{i}").model_copy(
                update={"source_name": source}
            )
            for i in range(n)
        ]

    def _run(self, adapter, max_items=None, deactivate=None):
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None),
            patch("app.services.postgres_service.save_opportunities"),
            patch(
                "app.services.postgres_service.deactivate_missing_opportunities",
                **(deactivate or {"return_value": 2}),
            ) as mock_deactivate,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("boards", adapter)]),
        ):
            return run_ingestion_pipeline(source="boards", max_items=max_items), mock_deactivate

    def test_deactivates_unseen_listings_of_completed_sources(self):
        results, mock_deactivate = self._run(self._adapter(self._opps(3), {"Acme careers (Greenhouse)"}))
        mock_deactivate.assert_called_once_with("Acme careers (Greenhouse)", ["gh-0", "gh-1", "gh-2"])
        assert results["deactivated"] == 2

    def test_listings_left_out_by_max_items_still_count_as_seen(self):
        _, mock_deactivate = self._run(self._adapter(self._opps(3), {"Acme careers (Greenhouse)"}), max_items=1)
        assert mock_deactivate.call_args.args[1] == ["gh-0", "gh-1", "gh-2"]

    def test_completed_source_with_nothing_passing_deactivates_everything_of_it(self):
        _, mock_deactivate = self._run(self._adapter([], {"Acme careers (Greenhouse)"}))
        mock_deactivate.assert_called_once_with("Acme careers (Greenhouse)", [])

    def test_sources_not_fetched_completely_are_left_alone(self):
        results, mock_deactivate = self._run(self._adapter(self._opps(3), set()))
        mock_deactivate.assert_not_called()
        assert results["deactivated"] == 0

    def test_deactivation_failure_does_not_fail_the_run(self):
        results, _ = self._run(
            self._adapter(self._opps(2), {"Acme careers (Greenhouse)"}),
            deactivate={"side_effect": PostgresServiceError("lost")},
        )
        assert results["persisted"] == 2
        assert results["deactivated"] == 0

    def test_no_deactivation_when_saving_fails(self):
        adapter = self._adapter(self._opps(2), {"Acme careers (Greenhouse)"})
        with (
            patch("app.services.gemini_service.classify_opportunity", return_value=None),
            patch("app.services.postgres_service.save_opportunities", side_effect=PostgresServiceError("down")),
            patch("app.services.postgres_service.deactivate_missing_opportunities") as mock_deactivate,
            patch("app.services.ingestion_service.get_adapters_for_source", return_value=[("boards", adapter)]),
        ):
            with pytest.raises(IngestionServiceError):
                run_ingestion_pipeline(source="boards")
        mock_deactivate.assert_not_called()
