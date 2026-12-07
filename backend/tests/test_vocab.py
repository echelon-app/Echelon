"""Tests for onboarding suggestions (vocab_service and GET /api/vocab/{kind})."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app
from app.services import vocab_service as v


class TestSkills:
    def test_prefix_ranked_by_popularity(self):
        names = [name for name, _ in v.suggest("skills", "py", 5)]
        assert names[0] == "Python"
        assert "PyTorch" in names

    def test_typo_gets_fuzzy_suggestion(self):
        assert v.suggest("skills", "pyton", 3)[0] == ("Python", "fuzzy")

    def test_known_spelling_is_exact_and_listed_first(self):
        assert v.exact_match("skills", "js") == "JavaScript"
        assert v.suggest("skills", "js", 3)[0] == ("JavaScript", "exact")

    @pytest.mark.parametrize("q, expected", [("sql", "SQL"), ("aws", "AWS"), ("numpy", "NumPy"), ("python3", "Python")])
    def test_exact_matches(self, q, expected):
        assert v.exact_match("skills", q) == expected

    @pytest.mark.parametrize("q", ["cats", "ex", "asdfgh"])
    def test_words_and_junk_are_not_known_skills(self, q):
        assert v.exact_match("skills", q) is None


class TestPrograms:
    def test_major_prefix_and_word_matches(self):
        names = [name for name, _ in v.suggest("majors", "comp", 8)]
        assert "Computer Science" in names and "Computer Engineering" in names
        assert ("Biological Sciences (Biology)", "word") in v.suggest("majors", "biology", 5)

    def test_major_typo_and_exact(self):
        assert v.suggest("majors", "computr science", 3)[0] == ("Computer Science", "fuzzy")
        assert v.exact_match("majors", "computer  science") == "Computer Science"
        assert v.exact_match("majors", "cats") is None
        assert v.suggest("majors", "cats", 5) == []

    def test_minors(self):
        assert ("Mathematics", "prefix") in v.suggest("minors", "math", 5)

    def test_bundled_lists_are_loaded(self):
        assert len(v._programs("majors")) > 100 and len(v._programs("minors")) > 100


class TestRoute:
    @pytest.fixture
    def client(self):
        app.dependency_overrides[get_current_user] = lambda: {"uid": "u1"}
        yield TestClient(app)
        app.dependency_overrides.clear()

    def test_returns_exact_and_suggestions(self, client):
        body = client.get("/api/vocab/skills", params={"q": "pyton", "limit": 3}).json()
        assert body["kind"] == "skills" and body["query"] == "pyton"
        assert body["exact"] is None
        assert body["suggestions"][0] == {"value": "Python", "match": "fuzzy"}

    def test_rejects_unknown_kind_and_bad_query(self, client):
        assert client.get("/api/vocab/hobbies", params={"q": "x"}).status_code == 422
        assert client.get("/api/vocab/skills", params={"q": ""}).status_code == 422
        assert client.get("/api/vocab/skills", params={"q": "x", "limit": 50}).status_code == 422

    def test_requires_auth(self):
        assert TestClient(app).get("/api/vocab/skills", params={"q": "py"}).status_code in (401, 403)
