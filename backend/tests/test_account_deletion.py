"""Tests for DELETE /api/profile and the account deletion workflow."""

from unittest.mock import MagicMock, call, patch

import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth

from app.main import app
from app.services import account_service
from app.services.firebase import FirebaseService, FirebaseServiceError
from app.services.postgres_service import PostgresServiceError

client = TestClient(app)
AUTH = {"Authorization": "Bearer fake_token"}


def test_delete_account_deletes_data_then_firebase_user():
    order = MagicMock()
    with patch("app.services.postgres_service.delete_student_data", order.data), \
            patch("app.services.firebase.FirebaseService.delete_user", order.user):
        account_service.delete_account("uid-1")
    assert order.mock_calls == [call.data("uid-1"), call.user("uid-1")]


def test_firebase_user_not_deleted_when_data_deletion_fails():
    with patch("app.services.postgres_service.delete_student_data",
               side_effect=PostgresServiceError("down")), \
            patch("app.services.firebase.FirebaseService.delete_user") as delete_user:
        with pytest.raises(PostgresServiceError):
            account_service.delete_account("uid-1")
    delete_user.assert_not_called()


class TestFirebaseDeleteUser:
    def setup_method(self):
        FirebaseService._initialized = True

    def test_deletes_user(self):
        with patch("app.services.firebase.auth.delete_user") as delete_user:
            FirebaseService.delete_user("uid-1")
        delete_user.assert_called_once_with("uid-1")

    def test_missing_user_counts_as_deleted(self):
        with patch("app.services.firebase.auth.delete_user",
                   side_effect=auth.UserNotFoundError("gone")):
            FirebaseService.delete_user("uid-1")

    def test_other_errors_raise_service_error(self):
        with patch("app.services.firebase.auth.delete_user", side_effect=RuntimeError("boom")):
            with pytest.raises(FirebaseServiceError):
                FirebaseService.delete_user("uid-1")


def test_route_requires_auth():
    assert client.delete("/api/profile").status_code in (401, 403)


def test_route_rejects_token_without_uid():
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"email": "x@vt.edu"}):
        assert client.delete("/api/profile", headers=AUTH).status_code == 401


def test_route_deletes_the_callers_account():
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "uid-1"}), \
            patch("app.services.account_service.delete_account") as delete_account:
        response = client.delete("/api/profile", headers=AUTH)
    assert response.status_code == 204
    assert response.content == b""
    delete_account.assert_called_once_with("uid-1")


@pytest.mark.parametrize("error", [PostgresServiceError("down"), FirebaseServiceError("nope")])
def test_route_returns_500_on_failure(error):
    with patch("app.api.deps.FirebaseService.verify_token", return_value={"uid": "uid-1"}), \
            patch("app.services.account_service.delete_account", side_effect=error):
        response = client.delete("/api/profile", headers=AUTH)
    assert response.status_code == 500
    assert response.json()["detail"] == "Failed to delete account. Please try again."
