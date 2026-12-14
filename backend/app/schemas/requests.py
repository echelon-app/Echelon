from typing import Literal

from pydantic import BaseModel


class ProfileParseRequest(BaseModel):
    bio: str | None = None
    interests: list[str] = []


WorkMode = Literal["In-Person", "Hybrid", "Remote"]
# Keys of career_taxonomy.ROLE_TYPE_CHOICES (checked by test_role_type_literal_matches_taxonomy).
RoleType = Literal["internship", "job", "research", "funding", "program"]


class ProfileCreateRequest(BaseModel):
    major: str
    graduation_year: int
    skills: list[str] = []
    interests: list[str] = []
    coursework: list[str] = []
    experience: list[str] = []
    bio: str | None = None
    university: str | None = None
    minor: str | None = None
    school: Literal["vt"] = "vt"
    # None (left out) keeps the stored value; a list (even empty) replaces it.
    work_mode_preferences: list[WorkMode] | None = None
    location_preferences: list[str] | None = None
    # Keys of career_taxonomy.ROLE_TYPE_CHOICES; an empty list means every type.
    role_type_preferences: list[RoleType] | None = None
    include_above_level: bool | None = None


class SwipeRequest(BaseModel):
    opportunity_id: str
    direction: Literal["left", "right"]
