"""Echelon Conversational Agent orchestrator."""

import logging

from pydantic import BaseModel

from app.models.recommendation import CareerPreferences
from app.services import gemini_service, postgres_service, profile_normalizer

logger = logging.getLogger(__name__)


class AgentChatRequest(BaseModel):
    message: str


class AgentChatResponse(BaseModel):
    reply: str
    preferences_updated: bool


class AgentServiceError(Exception):
    pass


def handle_chat(uid: str, user_message: str) -> AgentChatResponse:
    """Handles a chat message from the user, updates preferences, and replies."""

    # 1. Load context
    profile = postgres_service.get_student_profile(uid)
    if not profile:
        raise AgentServiceError(
            "Student profile not found. Please complete onboarding first."
        )

    preferences = postgres_service.get_career_preferences(uid)
    if not preferences:
        preferences = CareerPreferences()

    # 2. Call Gemini Agent with tools
    # We pass the message and context. The agent will respond with a reply
    # and potentially an updated CareerPreferences object.
    update_response = gemini_service.chat_agent(profile, preferences, user_message)

    updated = False
    if update_response.updated_preferences:
        # Work modes, locations, role types and the level toggle are the student's own settings
        # (POST /api/profile): the agent can add locations it learned but can't change the rest.
        learned = update_response.updated_preferences
        new_prefs = learned.model_copy(
            update={
                "work_modes": preferences.work_modes,
                "preferred_role_types": preferences.preferred_role_types,
                "include_above_level": preferences.include_above_level,
                "preferred_locations": profile_normalizer.normalize_locations(
                    preferences.preferred_locations + learned.preferred_locations
                ),
            }
        )
        postgres_service.save_career_preferences(uid, new_prefs)
        updated = True

    return AgentChatResponse(
        reply=update_response.assistant_reply, preferences_updated=updated
    )
