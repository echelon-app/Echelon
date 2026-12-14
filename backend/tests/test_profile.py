import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_parse_profile_requires_auth():
    """Ensure the profile parse route requires authentication."""
    response = client.post(
        "/api/profile/parse",
        files={"resume": ("test.pdf", b"dummy content", "application/pdf")}
    )
    assert response.status_code in (401, 403)  # HTTPBearer typically returns 401 or 403

def test_parse_profile_success():
    """Test successful resume parsing with mocked auth and Gemini."""
    # Mock the get_current_user dependency directly, or mock the verify_token
    # We will mock verify_token to simulate a logged-in user
    mock_user = {"uid": "user123"}
    
    from app.models.student import ParsedResume
    mock_parsed = ParsedResume(
        major="Computer Science",
        class_year="Junior",
        skills=["python3", "Swift", "Python"],
        interests=["Mobile Dev"],
        coursework=["cs3114: Algorithms"],
        experience=["Intern at Tech Corp"],
        university="Virginia Tech",
        graduation_year=2027,
    )

    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        with patch("app.services.gemini_service.parse_resume", return_value=mock_parsed):
            with patch("app.services.postgres_service.save_student_profile") as mock_save:
                response = client.post(
                    "/api/profile/parse",
                    headers={"Authorization": "Bearer fake_token"},
                    files={"resume": ("test.pdf", b"dummy content", "application/pdf")},
                    data={"bio": "I am a student", "interests": "Coding"}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert data["major"] == "Computer Science"
                assert data["class_year"] == "Junior"
                # Standardized for review: duplicates merged, course code formatted.
                assert data["skills"] == ["Python", "Swift"]
                assert data["coursework"] == ["CS 3114 - Algorithms"]
                assert data["university"] == "Virginia Tech"
                assert data["graduation_year"] == 2027

                # Parsing never saves; the reviewed profile is saved with POST /api/profile.
                mock_save.assert_not_called()

def test_get_my_profile_success():
    """GET /me returns the stored profile with the student's work modes and locations."""
    from app.models.recommendation import CareerPreferences
    from app.models.student import StudentProfile

    profile = StudentProfile(
        major="Computer Science", class_year="2027", skills=["Python"], minor="Mathematics"
    )
    prefs = CareerPreferences(work_modes=["Remote"], preferred_locations=["Arlington, VA"])

    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.postgres_service.get_student_profile", return_value=profile), \
                patch("app.services.postgres_service.get_career_preferences", return_value=prefs):
            response = client.get("/api/profile/me", headers={"Authorization": "Bearer fake_token"})
    assert response.status_code == 200
    data = response.json()
    assert data["major"] == "Computer Science"
    assert data["minor"] == "Mathematics"
    assert data["school"] == "vt"
    assert data["work_mode_preferences"] == ["Remote"]
    assert data["location_preferences"] == ["Arlington, VA"]


def test_get_my_profile_without_preferences_returns_empty_lists():
    from app.models.student import StudentProfile

    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.postgres_service.get_student_profile",
                   return_value=StudentProfile(major="Biology")), \
                patch("app.services.postgres_service.get_career_preferences", return_value=None):
            response = client.get("/api/profile/me", headers={"Authorization": "Bearer fake_token"})
    assert response.status_code == 200
    assert response.json()["work_mode_preferences"] == []
    assert response.json()["location_preferences"] == []


def test_get_my_profile_not_found():
    """Test retrieving profile when it does not exist."""
    mock_user = {"uid": "user123"}
    

    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        with patch("app.services.postgres_service.get_student_profile", return_value=None):
            response = client.get(
                "/api/profile/me",
                headers={"Authorization": "Bearer fake_token"}
            )
            assert response.status_code == 404


def test_get_my_profile_postgres_error():
    """Test retrieving profile handles PostgresServiceError with 500."""
    from app.services.postgres_service import PostgresServiceError

    mock_user = {"uid": "user123"}
    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        with patch("app.services.postgres_service.get_student_profile", side_effect=PostgresServiceError("DB down")):
            response = client.get(
                "/api/profile/me",
                headers={"Authorization": "Bearer fake_token"}
            )
            assert response.status_code == 500
            assert "Failed to retrieve profile" in response.json()["detail"]


def test_parse_profile_rejects_non_pdf():
    """Ensure non-PDF upload returns 400 Bad Request."""
    mock_user = {"uid": "user123"}
    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        response = client.post(
            "/api/profile/parse",
            headers={"Authorization": "Bearer fake_token"},
            files={"resume": ("test.docx", b"dummy content", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        assert response.status_code == 400
        assert "PDF file" in response.json()["detail"]


def test_parse_profile_gemini_error():
    """Ensure resume parsing error in Gemini returns sanitized 500 without leaking raw details."""
    from app.services.gemini_service import GeminiServiceError

    mock_user = {"uid": "user123"}
    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        with patch("app.services.gemini_service.parse_resume", side_effect=GeminiServiceError("Gemini rate limit")):
            response = client.post(
                "/api/profile/parse",
                headers={"Authorization": "Bearer fake_token"},
                files={"resume": ("test.pdf", b"dummy content", "application/pdf")},
            )
            assert response.status_code == 500
            assert "Failed to parse resume" in response.json()["detail"]
            assert "Gemini rate limit" not in response.json()["detail"]



@pytest.mark.parametrize("error_name", ["GeminiQuotaExhaustedError", "GeminiUnavailableError"])
def test_parse_profile_returns_503_when_gemini_unavailable(error_name):
    """Quota or overload: 503 with a message telling the app to offer manual entry."""
    from app.services import gemini_service

    error = getattr(gemini_service, error_name)("daily quota")
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.gemini_service.parse_resume", side_effect=error):
            response = client.post(
                "/api/profile/parse",
                headers={"Authorization": "Bearer fake_token"},
                files={"resume": ("test.pdf", b"dummy content", "application/pdf")},
            )
    assert response.status_code == 503
    assert "enter your details manually" in response.json()["detail"]
    assert "daily quota" not in response.json()["detail"]


def test_parse_profile_rejects_files_over_10mb():
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.gemini_service.parse_resume") as mock_parse:
            response = client.post(
                "/api/profile/parse",
                headers={"Authorization": "Bearer fake_token"},
                files={"resume": ("big.pdf", b"x" * (10 * 1024 * 1024 + 1), "application/pdf")},
            )
    assert response.status_code == 413
    mock_parse.assert_not_called()


def test_parse_profile_accepts_uppercase_pdf_extension():
    from app.models.student import ParsedResume

    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.gemini_service.parse_resume", return_value=ParsedResume(major="Biology")):
            response = client.post(
                "/api/profile/parse",
                headers={"Authorization": "Bearer fake_token"},
                files={"resume": ("RESUME.PDF", b"dummy content", "application/pdf")},
            )
    assert response.status_code == 200
    assert response.json()["major"] == "Biology"


def test_create_profile_requires_auth():
    """Ensure manual profile creation requires authentication."""
    response = client.post(
        "/api/profile",
        json={"major": "Computer Science", "graduation_year": 2027}
    )
    assert response.status_code in (401, 403)


def test_create_profile_success():
    """Ensure manual profile creation succeeds and maps graduation_year to class_year."""
    mock_user = {"uid": "user123"}
    payload = {
        "major": "Computer Science",
        "graduation_year": 2027,
        "skills": ["python3", "Docker", "docker"],
        "interests": ["Cloud", "AI"],
        "coursework": ["Systems"],
        "experience": ["TA"],
        "bio": "CS junior",
    }

    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        with patch("app.services.postgres_service.save_student_profile") as mock_save, \
                patch("app.services.postgres_service.get_career_preferences", return_value=None), \
                patch("app.services.postgres_service.save_career_preferences") as mock_save_prefs:
            response = client.post(
                "/api/profile",
                headers={"Authorization": "Bearer fake_token"},
                json=payload,
            )
            assert response.status_code == 200
            mock_save_prefs.assert_not_called()  # no preferences sent: stored ones are kept
            data = response.json()
            assert data["major"] == "Computer Science"
            assert data["class_year"] == "2027"
            assert data["skills"] == ["Python", "Docker"]  # standardized before saving
            assert data["bio"] == "CS junior"

            mock_save.assert_called_once()
            saved_uid, saved_profile = mock_save.call_args[0]
            assert saved_uid == "user123"
            assert saved_profile.major == "Computer Science"
            assert saved_profile.class_year == "2027"
            assert saved_profile.skills == ["Python", "Docker"]


def test_create_profile_stores_education_and_preferences():
    """The app's full payload: education fields go on the profile, work modes and locations on
    career preferences (keeping what the agent learned), and both come back in the response."""
    from app.models.opportunity import CareerTrackAffinity
    from app.models.recommendation import CareerPreferences

    existing = CareerPreferences(
        career_tracks=[CareerTrackAffinity(track="research", weight=0.8)],
        work_modes=["In-Person"],
        preferred_locations=["Blacksburg, VA"],
    )
    payload = {
        "name": "Ignored", "degree": "BS", "gpa": 3.5, "compensation_preference": "$20/hr+",
        "major": "Biology",
        "graduation_year": 2028,
        "university": "  Virginia Tech ",
        "minor": "",
        "work_mode_preferences": ["Remote", "Hybrid", "Remote"],
        "location_preferences": [" Arlington, VA", "arlington, va", "", "Remote"],
        "role_type_preferences": ["internship", "research", "internship"],
        "include_above_level": True,
    }

    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.postgres_service.save_student_profile") as mock_save, \
                patch("app.services.postgres_service.get_career_preferences", return_value=existing), \
                patch("app.services.postgres_service.save_career_preferences") as mock_save_prefs:
            response = client.post(
                "/api/profile", headers={"Authorization": "Bearer fake_token"}, json=payload
            )

    assert response.status_code == 200
    saved_profile = mock_save.call_args[0][1]
    assert saved_profile.university == "Virginia Tech"
    assert saved_profile.minor is None
    assert saved_profile.school == "vt"

    saved_uid, saved_prefs = mock_save_prefs.call_args[0]
    assert saved_uid == "user123"
    assert saved_prefs.work_modes == ["Remote", "Hybrid"]
    assert saved_prefs.preferred_locations == ["Arlington, VA", "Remote"]
    assert saved_prefs.career_tracks == existing.career_tracks
    assert saved_prefs.preferred_role_types == ["internship", "research"]
    assert saved_prefs.include_above_level is True

    data = response.json()
    assert data["university"] == "Virginia Tech"
    assert data["school"] == "vt"
    assert data["work_mode_preferences"] == ["Remote", "Hybrid"]
    assert data["location_preferences"] == ["Arlington, VA", "Remote"]
    assert data["role_type_preferences"] == ["internship", "research"]
    assert data["include_above_level"] is True
    assert "gpa" not in data


def test_create_profile_empty_lists_clear_preferences():
    from app.models.recommendation import CareerPreferences

    existing = CareerPreferences(work_modes=["Remote"], preferred_locations=["Remote"])
    payload = {
        "major": "Biology", "graduation_year": 2028,
        "work_mode_preferences": [], "location_preferences": [],
    }
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.postgres_service.save_student_profile"), \
                patch("app.services.postgres_service.get_career_preferences", return_value=existing), \
                patch("app.services.postgres_service.save_career_preferences") as mock_save_prefs:
            response = client.post(
                "/api/profile", headers={"Authorization": "Bearer fake_token"}, json=payload
            )
    assert response.status_code == 200
    saved_prefs = mock_save_prefs.call_args[0][1]
    assert saved_prefs.work_modes == []
    assert saved_prefs.preferred_locations == []


def test_create_profile_leaves_out_role_types_and_level_keeps_them():
    from app.models.recommendation import CareerPreferences

    existing = CareerPreferences(preferred_role_types=["funding"], include_above_level=True)
    payload = {"major": "Biology", "graduation_year": 2028, "work_mode_preferences": ["Remote"]}
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.postgres_service.save_student_profile"), \
                patch("app.services.postgres_service.get_career_preferences", return_value=existing), \
                patch("app.services.postgres_service.save_career_preferences") as mock_save_prefs:
            response = client.post(
                "/api/profile", headers={"Authorization": "Bearer fake_token"}, json=payload
            )
    assert response.status_code == 200
    saved_prefs = mock_save_prefs.call_args[0][1]
    assert (saved_prefs.preferred_role_types, saved_prefs.include_above_level) == (["funding"], True)


def test_role_type_literal_matches_taxonomy():
    from typing import get_args

    from app.schemas.requests import RoleType
    from app.services.career_taxonomy import ROLE_TYPE_CHOICES

    assert set(get_args(RoleType)) == set(ROLE_TYPE_CHOICES)


@pytest.mark.parametrize("field,value", [
    ("work_mode_preferences", ["Onsite"]),
    ("role_type_preferences", ["gig"]),
    ("school", "mit"),
])
def test_create_profile_rejects_unknown_values(field, value):
    payload = {"major": "Biology", "graduation_year": 2028, field: value}
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "user123"}):
        with patch("app.services.postgres_service.save_student_profile") as mock_save:
            response = client.post(
                "/api/profile", headers={"Authorization": "Bearer fake_token"}, json=payload
            )
    assert response.status_code == 422
    mock_save.assert_not_called()


def test_create_profile_postgres_error():
    """Ensure manual profile creation handles Postgres error with 500."""
    from app.services.postgres_service import PostgresServiceError

    mock_user = {"uid": "user123"}
    payload = {"major": "Mechanical Engineering", "graduation_year": 2026}

    with patch("app.api.deps.FirebaseService.verify_token", return_value=mock_user):
        with patch("app.services.postgres_service.save_student_profile", side_effect=PostgresServiceError("Connection lost")):
            response = client.post(
                "/api/profile",
                headers={"Authorization": "Bearer fake_token"},
                json=payload,
            )
            assert response.status_code == 500
            assert "Failed to save profile" in response.json()["detail"]


def test_get_my_profile_missing_uid_returns_401():
    """Ensure GET /api/profile/me rejects decoded token without uid."""
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"email": "no-uid@vt.edu"}):
        response = client.get(
            "/api/profile/me",
            headers={"Authorization": "Bearer fake_token"},
        )
        assert response.status_code == 401


def test_parse_profile_missing_uid_returns_401():
    """Ensure POST /api/profile/parse rejects decoded token without uid."""
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"email": "no-uid@vt.edu"}):
        response = client.post(
            "/api/profile/parse",
            headers={"Authorization": "Bearer fake_token"},
            files={"resume": ("test.pdf", b"%PDF-dummy", "application/pdf")},
        )
        assert response.status_code == 401


def test_create_profile_missing_uid_returns_401():
    """Ensure POST /api/profile rejects decoded token without uid."""
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"email": "no-uid@vt.edu"}):
        response = client.post(
            "/api/profile",
            headers={"Authorization": "Bearer fake_token"},
            json={"major": "CS", "graduation_year": 2027},
        )
        assert response.status_code == 401
