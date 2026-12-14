"""Firebase Authentication service."""

import base64
import binascii
import json
import logging
import threading

import firebase_admin
from firebase_admin import auth, credentials

from app.core.config import settings

logger = logging.getLogger(__name__)


class FirebaseServiceError(Exception):
    """Raised when a Firebase operation fails."""


# Tolerated clock difference between this server and Google when checking a token's
# issued-at/expiry times. Openship's clock ran ~9s behind (2026-12-06), so fresh tokens were
# rejected as "used too early". Firebase allows up to 60s.
TOKEN_CLOCK_SKEW_SECONDS = 30


def _service_account_from_env(raw: str) -> dict:
    """Parse FIREBASE_CREDENTIALS_JSON: the key file's JSON, or base64 of it.

    Error messages never include the value, since it contains a private key.
    """
    raw = raw.strip()
    try:
        if not raw.startswith("{"):
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        info = json.loads(raw)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("FIREBASE_CREDENTIALS_JSON is not valid JSON or base64-encoded JSON.") from None
    if not isinstance(info, dict) or info.get("type") != "service_account":
        raise ValueError("FIREBASE_CREDENTIALS_JSON is not a Firebase service-account key.")
    return info


def _credential():
    """Credential source, in order: FIREBASE_CREDENTIALS_JSON, FIREBASE_CREDENTIALS_PATH, else ADC (None)."""
    if settings.firebase_credentials_json is not None:
        return credentials.Certificate(
            _service_account_from_env(settings.firebase_credentials_json.get_secret_value())
        )
    if settings.firebase_credentials_path:
        return credentials.Certificate(settings.firebase_credentials_path)
    return None


class FirebaseService:
    """Wrapper around Firebase Admin SDK for authentication."""

    _initialized = False
    _initialization_lock = threading.Lock()

    @classmethod
    def initialize(cls):
        """Initializes the Firebase Admin SDK if not already initialized."""
        if cls._initialized:
            return

        try:
            # Fast path when another caller or test initialized the default app.
            try:
                firebase_admin.get_app()
                cls._initialized = True
                return
            except ValueError:
                pass

            with cls._initialization_lock:
                if cls._initialized:
                    return

                # Another thread may have initialized Firebase while this one
                # was waiting for the lock.
                try:
                    firebase_admin.get_app()
                except ValueError:
                    cred = _credential()
                    if cred is not None:
                        firebase_admin.initialize_app(cred)
                    else:
                        # Application Default Credentials
                        firebase_admin.initialize_app()

                cls._initialized = True
        except Exception as e:
            logger.error(f"Failed to initialize Firebase Admin SDK: {e}")
            raise FirebaseServiceError(
                "Failed to initialize authentication service."
            ) from e

    @staticmethod
    def verify_token(id_token: str) -> dict:
        """Verifies a Firebase ID token and returns the decoded token."""
        FirebaseService.initialize()

        try:
            decoded_token = auth.verify_id_token(
                id_token, clock_skew_seconds=TOKEN_CLOCK_SKEW_SECONDS
            )
            return decoded_token
        except Exception as e:
            logger.error(f"Firebase token verification failed: {e}")
            raise FirebaseServiceError("Invalid or expired authentication token") from e

    @staticmethod
    def delete_user(uid: str) -> None:
        """Delete a Firebase Auth user. Already-deleted users count as success."""
        FirebaseService.initialize()

        try:
            auth.delete_user(uid)
        except auth.UserNotFoundError:
            logger.info("Firebase user %s was already deleted", uid)
        except Exception as e:
            logger.error("Failed to delete Firebase user %s: %s", uid, e)
            raise FirebaseServiceError("Failed to delete the sign-in account.") from e
