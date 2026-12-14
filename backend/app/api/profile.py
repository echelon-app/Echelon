import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.deps import get_current_user
from app.models.student import ParsedResume, ProfileResponse, StudentProfile
from app.schemas.requests import ProfileCreateRequest
from app.services import account_service, profile_service
from app.services.firebase import FirebaseServiceError
from app.services.gemini_service import (
    GeminiQuotaExhaustedError,
    GeminiServiceError,
    GeminiUnavailableError,
)
from app.services.postgres_service import PostgresServiceError
from app.services.profile_service import ResumeTooLargeError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("/me", response_model=ProfileResponse)
async def get_my_profile(current_user: dict = Depends(get_current_user)):
    """
    Retrieve the authenticated user's profile and feed preferences from Postgres.
    """
    uid = current_user.get("uid")
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user token."
        )
    try:
        profile = profile_service.get_profile(uid)
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found."
            )
        return profile
    except HTTPException:
        raise
    except PostgresServiceError as e:
        logger.error("Postgres error in get_my_profile for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve profile.",
        )
    except Exception as e:
        logger.error("Unexpected error in get_my_profile for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )


RESUME_UNAVAILABLE_DETAIL = (
    "Resume reading is temporarily unavailable. Please enter your details manually."
)


@router.post("/parse", response_model=ParsedResume)
async def parse_profile_route(
    resume: UploadFile = File(...),
    bio: str | None = Form(None),
    interests: str | None = Form(None),
    current_user: dict = Depends(get_current_user),
):
    """
    Parse a student's resume PDF (and optional bio/interests) into a profile for review.
    Nothing is saved; the app saves the reviewed profile with POST /api/profile.
    Requires Firebase Authentication.
    """
    if not (resume.filename or "").lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Resume must be a PDF file."
        )

    uid = current_user.get("uid")
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user token."
        )

    try:
        pdf_bytes = await resume.read()
        return profile_service.parse_resume_for_review(
            pdf_bytes=pdf_bytes, bio=bio, interests=interests
        )
    except ResumeTooLargeError as e:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(e))
    except (GeminiQuotaExhaustedError, GeminiUnavailableError) as e:
        logger.warning("Resume parsing unavailable for uid %s: %s", uid, e)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=RESUME_UNAVAILABLE_DETAIL
        )
    except GeminiServiceError as e:
        logger.error("Gemini error parsing resume for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to parse resume with AI service.",
        )
    except Exception as e:
        logger.error("Unexpected error in parse_profile for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing profile.",
        )


@router.post("", response_model=ProfileResponse)
async def create_profile(
    request: ProfileCreateRequest, current_user: dict = Depends(get_current_user)
):
    """
    Manually create or update a student profile without uploading a resume.
    """
    uid = current_user.get("uid")
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user token."
        )

    profile = StudentProfile(
        major=request.major,
        class_year=str(
            request.graduation_year
        ),  # map int graduation_year to class_year string temporarily or explicitly
        skills=request.skills,
        interests=request.interests,
        coursework=request.coursework,
        experience=request.experience,
        bio=request.bio,
        university=request.university,
        minor=request.minor,
        school=request.school,
    )

    try:
        saved = profile_service.save_profile(
            uid,
            profile,
            work_modes=request.work_mode_preferences,
            locations=request.location_preferences,
            role_types=request.role_type_preferences,
            include_above_level=request.include_above_level,
        )
        logger.info("Saved profile for Firebase UID: %s", uid)
        return saved
    except PostgresServiceError as e:
        logger.error("Postgres error saving profile for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save profile.",
        )
    except Exception as e:
        logger.error("Unexpected error creating profile for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(current_user: dict = Depends(get_current_user)):
    """
    Delete the authenticated student's account: profile, preferences, swipes, saved
    opportunities, and the Firebase sign-in. Safe to retry.
    """
    uid = current_user.get("uid")
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user token."
        )
    try:
        account_service.delete_account(uid)
    except (PostgresServiceError, FirebaseServiceError) as e:
        logger.error("Failed to delete account for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete account. Please try again.",
        )
    except Exception as e:
        logger.error("Unexpected error deleting account for uid %s: %s", uid, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )
