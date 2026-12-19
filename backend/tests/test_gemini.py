"""Tests for GET /test/gemini — all Gemini calls are mocked."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from local_gemini import app

LOCAL_HEADERS = {"X-Local-Diagnostic": "1"}
client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000), headers=LOCAL_HEADERS)


@pytest.mark.parametrize(
    "peer,host,headers",
    [
        ("192.0.2.1", "127.0.0.1", LOCAL_HEADERS),
        ("127.0.0.1", "example.org", LOCAL_HEADERS),
        ("127.0.0.1", "127.0.0.1", {}),
    ],
)
def test_local_diagnostic_rejects_untrusted_requests(mocker, peer, host, headers):
    ping = mocker.patch("local_gemini.ping_gemini", return_value="pong")
    untrusted = TestClient(app, base_url=f"http://{host}", client=(peer, 50000))
    assert untrusted.get("/test/gemini", headers=headers).status_code == 403
    ping.assert_not_called()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PROVIDER = "gemini-agent-platform"


def _make_response(text: str) -> MagicMock:
    """Return a mock that mimics google.genai GenerateContentResponse."""
    mock_response = MagicMock()
    mock_response.text = text
    return mock_response


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_gemini_returns_200_on_success(mocker):
    """A valid API key and successful provider call → 200 with status ok."""
    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = _make_response("pong")

    with patch("app.services.gemini_service.genai.Client", return_value=mock_client):
        response = client.get("/test/gemini")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["provider"] == PROVIDER
    assert body["response"] == "pong"


def test_gemini_passes_correct_model_and_prompt(mocker):
    """The service must call generate_content with the expected model id."""
    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = _make_response("pong")

    with patch("app.services.gemini_service.genai.Client", return_value=mock_client):
        client.get("/test/gemini")

    mock_client.models.generate_content.assert_called_once()
    call_kwargs = mock_client.models.generate_content.call_args
    assert call_kwargs.kwargs.get("model") == "gemini-3.8-flash"


# ---------------------------------------------------------------------------
# Missing API key
# ---------------------------------------------------------------------------


def test_gemini_returns_error_when_key_missing(mocker, monkeypatch):
    """Missing GOOGLE_API_KEY must return status=error, not raise a 500."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=None,
    )

    response = client.get("/test/gemini")

    assert response.status_code == 200  # structured error, not HTTP 500
    body = response.json()
    assert body["status"] == "error"
    assert body["provider"] == PROVIDER
    assert "GOOGLE_API_KEY" in body["response"]


# ---------------------------------------------------------------------------
# Provider failure
# ---------------------------------------------------------------------------


def test_gemini_returns_error_on_provider_failure(mocker):
    """A transient Gemini API failure must return status=error, not a 500."""
    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("network error")

    with patch("app.services.gemini_service.genai.Client", return_value=mock_client):
        response = client.get("/test/gemini")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["provider"] == PROVIDER
    # Raw exception detail ("network error") must NOT appear in the response
    assert "network error" not in body["response"]



def test_classification_uses_lite_model(mocker):
    """Classification uses the fast lite model, not the default generative model."""
    from app.models.opportunity import Opportunity
    from app.services import gemini_service

    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value.parsed = None
    opp = Opportunity(id="o1", title="SWE Intern", organization="Acme", opportunity_type="internship",
                      description="Build things.", source_url="https://example.com")

    with patch("app.services.gemini_service.genai.Client", return_value=mock_client):
        gemini_service.classify_opportunity(opp)

    assert mock_client.models.generate_content.call_args.kwargs["model"] == "gemini-3.5-flash-lite"


# ---------------------------------------------------------------------------
# Retry on 429 / 503 and daily-quota handling
# ---------------------------------------------------------------------------

from google.genai import errors as genai_errors

from app.services import gemini_service as _gs


def _rate_limit_error(quota_id: str, retry_delay: str = "39s") -> genai_errors.ClientError:
    return genai_errors.ClientError(429, {"error": {
        "code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota",
        "details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": quota_id}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay},
        ],
    }})


def _classify_with(mocker, side_effect, sleeps: list | None = None):
    from app.models.opportunity import Opportunity

    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    sleep = mocker.patch(
        "app.services.gemini_service.time.sleep",
        side_effect=sleeps.append if sleeps is not None else None,
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = side_effect
    opp = Opportunity(id="o1", title="SWE Intern", organization="Acme", opportunity_type="internship",
                      description="Build things.", source_url="https://example.com")
    with patch("app.services.gemini_service.genai.Client", return_value=mock_client):
        return _gs.classify_opportunity(opp), mock_client, sleep


def _ok_response():
    from app.models.opportunity import CareerTrackAffinity

    ok = MagicMock()
    ok.parsed = _gs.OpportunityClassification(
        tracks=[CareerTrackAffinity(track="software_engineering", weight=1.0)],
        opportunity_type="internship",
        level="student",
    )
    return ok


def test_per_minute_429_waits_suggested_delay_then_succeeds(mocker):
    ok = _ok_response()
    result, client_, sleep = _classify_with(
        mocker, [_rate_limit_error("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), ok]
    )
    assert result.tracks[0].track == "software_engineering"
    assert client_.models.generate_content.call_count == 2
    sleep.assert_called_once_with(40.0)


def test_daily_quota_429_raises_without_waiting(mocker):
    sleeps: list[float] = []
    with pytest.raises(_gs.GeminiQuotaExhaustedError):
        _classify_with(
            mocker, [_rate_limit_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier")], sleeps
        )
    assert sleeps == []


def test_503_without_retry_info_backs_off_exponentially(mocker):
    unavailable = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "busy"}})
    ok = _ok_response()
    result, _, sleep = _classify_with(mocker, [unavailable, unavailable, ok])
    assert result.tracks[0].track == "software_engineering"
    assert [c.args[0] for c in sleep.call_args_list] == [5.0, 10.0]


def test_gives_up_after_max_retries(mocker):
    err = _rate_limit_error("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", retry_delay="500s")
    result, client_, sleep = _classify_with(mocker, [err] * 4)
    assert result is None
    assert client_.models.generate_content.call_count == 4
    assert [c.args[0] for c in sleep.call_args_list] == [90.0, 90.0, 90.0]  # capped


def test_non_retryable_error_is_not_retried(mocker):
    bad = genai_errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad"}})
    result, client_, sleep = _classify_with(mocker, [bad])
    assert result is None
    assert client_.models.generate_content.call_count == 1
    sleep.assert_not_called()


# ---------------------------------------------------------------------------
# Resume parsing: explicit-only prompt, fail fast when Gemini is busy
# ---------------------------------------------------------------------------


def _parse_with(mocker, side_effect):
    mocker.patch(
        "app.services.gemini_service.settings.google_api_key",
        new=MagicMock(get_secret_value=lambda: "fake-key"),
    )
    sleep = mocker.patch("app.services.gemini_service.time.sleep")
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = side_effect
    with patch("app.services.gemini_service.genai.Client", return_value=mock_client):
        return _gs.parse_resume(b"%PDF-1.4 fake"), mock_client, sleep


def test_parse_resume_returns_parsed_resume_and_asks_for_explicit_items(mocker):
    from app.models.student import ParsedResume

    ok = MagicMock()
    ok.parsed = ParsedResume(major="Biology", skills=["PCR"])
    result, client_, _ = _parse_with(mocker, [ok])
    assert result.major == "Biology"
    call = client_.models.generate_content.call_args.kwargs
    assert call["model"] == "gemini-3.8-flash"
    assert call["config"].response_schema is ParsedResume
    assert "ONLY information explicitly written" in call["contents"][0]


def test_parse_resume_daily_quota_raises_quota_error(mocker):
    with pytest.raises(_gs.GeminiQuotaExhaustedError):
        _parse_with(mocker, [_rate_limit_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier")])


def test_parse_resume_does_not_sit_through_long_waits(mocker):
    """A 39s suggested wait is too long for a waiting student: fail fast as unavailable."""
    with pytest.raises(_gs.GeminiUnavailableError):
        _, client_, sleep = _parse_with(
            mocker, [_rate_limit_error("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "39s")]
        )


def test_parse_resume_retries_a_brief_overload_once(mocker):
    from app.models.student import ParsedResume

    busy = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "busy"}})
    ok = MagicMock()
    ok.parsed = ParsedResume(major="Biology")
    result, client_, sleep = _parse_with(mocker, [busy, ok])
    assert result.major == "Biology"
    sleep.assert_called_once_with(5.0)


def test_parse_resume_persistent_overload_is_unavailable(mocker):
    busy = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "busy"}})
    with pytest.raises(_gs.GeminiUnavailableError):
        _parse_with(mocker, [busy, busy])


def test_parse_resume_empty_result_is_an_error(mocker):
    empty = MagicMock()
    empty.parsed = None
    with pytest.raises(_gs.GeminiServiceError):
        _parse_with(mocker, [empty])


def test_classification_drops_unknown_tags_and_rescales_weights(mocker):
    from app.models.opportunity import CareerTrackAffinity

    raw = MagicMock()
    raw.parsed = _gs.OpportunityClassification(
        tracks=[
            CareerTrackAffinity(track="Marketing_Communications", weight=0.6),
            CareerTrackAffinity(track="made_up_track", weight=0.3),
            CareerTrackAffinity(track="sales_business_development", weight=0.2),
        ],
        opportunity_type="Co-op",
        level="senior",
    )
    result, _, _ = _classify_with(mocker, [raw])
    assert [(t.track, t.weight) for t in result.tracks] == [
        ("marketing_communications", 0.75),
        ("sales_business_development", 0.25),
    ]
    assert result.opportunity_type == "co-op"
    assert result.level is None


def test_classification_prompt_offers_every_track_type_and_level(mocker):
    from app.services import career_taxonomy

    result, client_, _ = _classify_with(mocker, [_ok_response()])
    prompt = client_.models.generate_content.call_args.kwargs["contents"]
    for key in [*career_taxonomy.CAREER_TRACKS, *career_taxonomy.OPPORTUNITY_TYPES, *career_taxonomy.LEVELS]:
        assert f"- {key}:" in prompt
