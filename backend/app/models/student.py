"""StudentProfile domain model.

Provider-independent.  No imports from Gemini, Databricks, or Firebase.
"""

from pydantic import BaseModel, Field


DEFAULT_SCHOOL = "vt"


class ResumeProfile(BaseModel):
    """The profile fields a resume can supply (and the student can review and edit).

    All list fields use ``Field(default_factory=list)`` so each instance
    receives its own independent list object.
    """

    major: str | None = Field(default=None, description="The student's major")
    class_year: str | None = Field(
        default=None,
        description="The student's current academic year, e.g., Freshman, Sophomore",
    )
    bio: str | None = Field(default=None, description="Optional free-text bio.")
    skills: list[str] = Field(
        default_factory=list, description="List of technical and soft skills"
    )
    interests: list[str] = Field(
        default_factory=list, description="List of academic and career interests"
    )
    coursework: list[str] = Field(
        default_factory=list, description="List of relevant coursework"
    )
    experience: list[str] = Field(
        default_factory=list, description="List of past jobs, internships, or research"
    )
    university: str | None = Field(default=None, description="School name as written on the resume")
    minor: str | None = Field(default=None, description="Minor, if the resume lists one")


class StudentProfile(ResumeProfile):
    """A stored student profile."""

    school: str = Field(
        default=DEFAULT_SCHOOL,
        description="Echelon's code for the student's school ('vt' for the beta)",
    )


class ParsedResume(ResumeProfile):
    """What resume parsing returns for the student to review before anything is saved.

    Adds the graduation year the review screen shows; it is saved as ``class_year``.
    """

    graduation_year: int | None = Field(
        default=None, description="Expected or actual graduation year, if the resume states it"
    )


class ProfileResponse(StudentProfile):
    """The stored profile plus the feed preferences the student set (GET /api/profile/me, POST /api/profile)."""

    work_mode_preferences: list[str] = Field(
        default_factory=list, description='Any of "In-Person", "Hybrid", "Remote"'
    )
    location_preferences: list[str] = Field(
        default_factory=list, description='Places the student wants to work, e.g. "Arlington, VA" or "Remote"'
    )
    role_type_preferences: list[str] = Field(
        default_factory=list,
        description='Any of "internship", "job", "research", "funding", "program"; empty means every type',
    )
    include_above_level: bool = Field(
        default=False, description="Also show roles above the student's level (experienced, or entry-level early on)"
    )
