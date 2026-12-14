"""Tests for profile_normalizer: standard spelling without changing meaning."""

import pytest

from app.models.student import ParsedResume, StudentProfile
from app.services import profile_normalizer as n


class TestSkills:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("pytorch", "PyTorch"),        # O*NET capitalization
            ("numpy", "NumPy"),
            ("sql", "SQL"),                # acronym from an O*NET long name
            ("aws", "AWS"),
            ("js", "JavaScript"),          # common variant
            ("ReactJS", "React"),
            ("Node JS", "Node.js"),        # spacing/punctuation-insensitive
            ("excel", "Microsoft Excel"),
            ("photoshop", "Adobe Photoshop"),  # vendor-less product name
            ("python3", "Python"),         # version suffix on a known skill
            ("Python 3.11", "Python"),
            ("html5", "HTML"),
            ("C++17", "C++"),
            ("Windows 11", "Microsoft Windows"),
            ("• Git,", "Git"),             # bullets and trailing punctuation
        ],
    )
    def test_standardizes_known_skills(self, raw, expected):
        assert n.normalize_skill(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        ["PCR", "cell culture", "Team leadership", "S3", "ES6"],
    )
    def test_keeps_unknown_or_ambiguous_skills_as_written(self, raw):
        assert n.normalize_skill(raw) == raw

    def test_drops_empty_and_overlong_items(self):
        assert n.normalize_skill("  ") is None
        assert n.normalize_skill("x" * 81) is None

    def test_dedupes_case_insensitively_keeping_order(self):
        assert n.normalize_skills(["python", "Docker", "Python3", "docker", "PYTHON"]) == ["Python", "Docker"]


class TestCoursework:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("cs3114: data structures and algorithms", "CS 3114 - data structures and algorithms"),
            ("math-2214", "MATH 2214"),
            ("ece 2564 Embedded Systems", "ECE 2564 - Embedded Systems"),
            ("Organic Chemistry", "Organic Chemistry"),
            ("Calculus 2", "Calculus 2"),
        ],
    )
    def test_formats_course_codes(self, raw, expected):
        assert n.normalize_course(raw) == expected

    def test_same_code_keeps_titled_entry(self):
        assert n.normalize_coursework(["CS 3114", "cs3114 - Data Structures", "CS 2505"]) == [
            "CS 3114 - Data Structures",
            "CS 2505",
        ]


class TestProfile:
    def test_normalizes_every_field_and_keeps_type(self):
        parsed = ParsedResume(
            major="  Computer   Science ",
            class_year="",
            skills=["python3", "Python"],
            coursework=["cs3114"],
            interests=["AI", "ai", " "],
            experience=["• Intern @ Acme.", "Intern @ Acme"],
            university=" Virginia Tech ",
            minor="",
            graduation_year=2027,
        )
        out = n.normalize_profile(parsed)
        assert isinstance(out, ParsedResume)
        assert out.major == "Computer Science"
        assert out.class_year is None
        assert out.skills == ["Python"]
        assert out.coursework == ["CS 3114"]
        assert out.interests == ["AI"]
        assert out.experience == ["Intern @ Acme"]
        assert out.university == "Virginia Tech"
        assert out.minor is None
        assert out.graduation_year == 2027

    def test_plain_student_profile_has_no_extra_fields(self):
        out = n.normalize_profile(StudentProfile(skills=["js"]))
        assert type(out) is StudentProfile
        assert out.skills == ["JavaScript"]


class TestNormalizeLocations:
    def test_trims_dedupes_and_drops_empty(self):
        assert n.normalize_locations([" Arlington, VA ", "arlington, va", "", "Remote"]) == [
            "Arlington, VA",
            "Remote",
        ]

    def test_caps_the_number_of_locations(self):
        many = [f"City {i}" for i in range(n.MAX_LOCATIONS + 5)]
        assert n.normalize_locations(many) == many[: n.MAX_LOCATIONS]
