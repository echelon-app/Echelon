"""Account deletion: removes everything Echelon stores for a student, then their sign-in.

Orchestrates postgres_service and FirebaseService so the route stays thin.
"""

import logging

from app.services import postgres_service
from app.services.firebase import FirebaseService

logger = logging.getLogger(__name__)


def delete_account(uid: str) -> None:
    """Delete the student's data, then their Firebase Auth user.

    Data goes first, so a failure never leaves data behind for a sign-in that no longer exists.
    Safe to retry: both steps succeed when there is nothing left to delete.
    """
    postgres_service.delete_student_data(uid)
    FirebaseService.delete_user(uid)
    logger.info("Deleted account for Firebase UID: %s", uid)
