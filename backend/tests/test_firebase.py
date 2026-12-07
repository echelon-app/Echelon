import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from unittest.mock import patch, MagicMock
from app.services.firebase import FirebaseService, FirebaseServiceError
from app.api.deps import get_current_user

def test_firebase_verify_token_success():
    """Test successful token verification using a mocked Firebase auth."""
    mock_token = "valid_mock_token"
    mock_decoded = {"uid": "test_user_123", "email": "test@example.com"}
    
    with patch("app.services.firebase.auth.verify_id_token") as mock_verify:
        mock_verify.return_value = mock_decoded
        
        # Ensure service is initialized for testing without actual credentials
        FirebaseService._initialized = True
        
        result = FirebaseService.verify_token(mock_token)
        
        mock_verify.assert_called_once_with(mock_token, clock_skew_seconds=30)
        assert result == mock_decoded

def test_firebase_verify_token_failure():
    """Test token verification failure."""
    mock_token = "invalid_mock_token"
    
    with patch("app.services.firebase.auth.verify_id_token") as mock_verify:
        mock_verify.side_effect = Exception("Expired token")
        FirebaseService._initialized = True
        
        with pytest.raises(FirebaseServiceError) as exc_info:
            FirebaseService.verify_token(mock_token)
            
        assert "Invalid or expired authentication token" in str(exc_info.value)

def test_get_current_user_dependency_success():
    """Test the FastAPI dependency successfully returning a user."""
    mock_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid_token")
    mock_decoded = {"uid": "user_456"}
    
    with patch("app.api.deps.FirebaseService.verify_token") as mock_verify:
        mock_verify.return_value = mock_decoded
        
        result = get_current_user(mock_creds)
        assert result == mock_decoded

def test_get_current_user_dependency_failure():
    """Test the FastAPI dependency raising a 401 on invalid token."""
    mock_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad_token")
    
    with patch("app.api.deps.FirebaseService.verify_token") as mock_verify:
        mock_verify.side_effect = FirebaseServiceError("Token verification failed")
        
        with pytest.raises(HTTPException) as exc_info:
            get_current_user(mock_creds)
            
        assert exc_info.value.status_code == 401
        assert "Token verification failed" in exc_info.value.detail



# ---------------------------------------------------------------------------
# Credential sources: FIREBASE_CREDENTIALS_JSON > FIREBASE_CREDENTIALS_PATH > ADC
# ---------------------------------------------------------------------------

import base64
import json

from pydantic import SecretStr

from app.services import firebase as firebase_module

_FAKE_KEY = {"type": "service_account", "project_id": "demo-project", "client_email": "x@demo.iam"}


@pytest.fixture
def fresh_init(monkeypatch):
    """Run FirebaseService.initialize from scratch with the SDK calls mocked."""
    monkeypatch.setattr(FirebaseService, "_initialized", False)
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_json", None)
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_path", None)
    with (
        patch("app.services.firebase.firebase_admin.get_app", side_effect=ValueError("no app")),
        patch("app.services.firebase.firebase_admin.initialize_app") as init_app,
        patch("app.services.firebase.credentials.Certificate", side_effect=lambda src: ("cert", src)) as cert,
    ):
        yield {"init_app": init_app, "cert": cert}
    FirebaseService._initialized = True


def test_json_env_takes_precedence_over_path(fresh_init, monkeypatch):
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_json", SecretStr(json.dumps(_FAKE_KEY)))
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_path", "/somewhere/key.json")
    FirebaseService.initialize()
    fresh_init["cert"].assert_called_once_with(_FAKE_KEY)
    fresh_init["init_app"].assert_called_once_with(("cert", _FAKE_KEY))


def test_base64_json_env_is_accepted(fresh_init, monkeypatch):
    encoded = base64.b64encode(json.dumps(_FAKE_KEY).encode()).decode()
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_json", SecretStr(f"  {encoded}\n"))
    FirebaseService.initialize()
    fresh_init["cert"].assert_called_once_with(_FAKE_KEY)


def test_path_used_when_no_json(fresh_init, monkeypatch):
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_path", "/somewhere/key.json")
    FirebaseService.initialize()
    fresh_init["cert"].assert_called_once_with("/somewhere/key.json")


def test_falls_back_to_default_credentials(fresh_init):
    FirebaseService.initialize()
    fresh_init["cert"].assert_not_called()
    fresh_init["init_app"].assert_called_once_with()


@pytest.mark.parametrize("bad", ["not json or base64!", base64.b64encode(b"[1, 2]").decode(), '{"type": "authorized_user"}'])
def test_invalid_json_env_fails_without_leaking_value(fresh_init, monkeypatch, caplog, bad):
    monkeypatch.setattr(firebase_module.settings, "firebase_credentials_json", SecretStr(bad))
    with pytest.raises(FirebaseServiceError):
        FirebaseService.initialize()
    fresh_init["init_app"].assert_not_called()
    assert bad not in caplog.text
    assert "FIREBASE_CREDENTIALS_JSON" in caplog.text
