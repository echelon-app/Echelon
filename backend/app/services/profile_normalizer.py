"""Standardize profile fields from resume parsing and manual entry.

Pure logic (no provider calls). Conservative on purpose: it fixes spelling, capitalization,
formatting and duplicates, but never swaps one skill for a different one. Anything it does not
recognize is kept as the student wrote it, just cleaned up.

Skill spelling uses O*NET data (app/data/onet_software_skills.txt, CC BY 4.0, see
app/data/README.md) plus a short list of common variants.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from app.models.student import ResumeProfile

_VOCAB_FILE = Path(__file__).resolve().parents[1] / "data" / "onet_software_skills.txt"

MAX_ITEM_CHARS = 80
MAX_EXPERIENCE_CHARS = 200

# Common ways students write a skill -> the name to show. Each pair is the same skill; targets
# are the short names students and listings commonly use.
SKILL_ALIASES = {
    "js": "JavaScript",
    "ts": "TypeScript",
    "golang": "Go",
    "reactjs": "React",
    "react js": "React",
    "nodejs": "Node.js",
    "node": "Node.js",
    "vuejs": "Vue.js",
    "vue": "Vue.js",
    "postgres": "PostgreSQL",
    "k8s": "Kubernetes",
    "sklearn": "Scikit-learn",
    "scikit learn": "Scikit-learn",
    "cpp": "C++",
    "c plus plus": "C++",
    "c sharp": "C#",
    "ms excel": "Microsoft Excel",
    "excel": "Microsoft Excel",
    "ms powerpoint": "Microsoft PowerPoint",
    "powerpoint": "Microsoft PowerPoint",
    "aws": "AWS",
    "java": "Java",
    "rust": "Rust",
    "angular": "Angular",
    # Capitalization of names O*NET lists only under a longer official name.
    "autocad": "AutoCAD",
    "matlab": "MATLAB",
    "solidworks": "SolidWorks",
    "labview": "LabVIEW",
    "vhdl": "VHDL",
    "spss": "SPSS",
    "jira": "Jira",
    "salesforce": "Salesforce",
    "quickbooks": "QuickBooks",
    "hubspot": "HubSpot",
}

# Product names students say without the vendor ("Photoshop" for "Adobe Photoshop").
_VENDOR_PREFIXES = ("Adobe ", "Microsoft ")

# An acronym is only taken from an O*NET name listed by at least this many occupations.
MIN_ACRONYM_SOURCE_POPULARITY = 5
# Acronym -> popularity of the O*NET entry it came from (filled when the index is built).
_ACRONYM_POPULARITY: dict[str, int] = {}

_BULLETS = "•·▪●◦‣*-–—"
_VERSION_SUFFIX = re.compile(r"^(.*?[a-z+#])[\s\-_]*v?\d+(?:\.\d+)*$")
_COURSE = re.compile(r"^([A-Za-z]{2,5})\s*[-_]?\s*(\d{3,4}[A-Za-z]?)\b\s*[:\-–—]?\s*(.*)$")
_ACRONYM = re.compile(r"^[A-Z]{2,6}$")


def _clean(text: str) -> str:
    text = " ".join(str(text).split())
    text = text.lstrip(_BULLETS + " ").rstrip(" .,;:")
    return text


def _compact(text: str) -> str:
    """Spacing/punctuation-insensitive key: 'Node.js', 'node js' and 'nodejs' all give 'nodejs'."""
    return re.sub(r"[\s.\-_]", "", text.lower())


@lru_cache(maxsize=1)
def onet_skill_popularity() -> dict[str, int]:
    """O*NET software name -> number of occupations that list it."""
    popularity: dict[str, int] = {}
    for line in _VOCAB_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, _, count = line.rstrip("\n").partition("\t")
        popularity[name.strip()] = int(count) if count.strip().isdigit() else 1
    return popularity


def skill_popularity(name: str) -> int | None:
    """How many O*NET occupations use this skill (for an acronym, its source entry), if known."""
    _skill_index()
    return onet_skill_popularity().get(name) or _ACRONYM_POPULARITY.get(name)


def skill_variants() -> dict[str, str]:
    """Every recognized spelling (lowercase) -> the name to show."""
    return _skill_index()[0]


@lru_cache(maxsize=1)
def _skill_index() -> tuple[dict[str, str], dict[str, str | None]]:
    """(exact lowercase key -> display name, compact key -> display name or None if ambiguous)."""
    exact: dict[str, str] = {}
    names = list(onet_skill_popularity())
    for name in names:
        exact.setdefault(name.lower(), name)
    # Acronyms at the end of O*NET's long names ("Structured query language SQL" -> "SQL"), only
    # from widely used entries: rare ones ("... Testing System CATS") would turn words into products.
    popularity = onet_skill_popularity()
    for name in names:
        last = name.split()[-1]
        if _ACRONYM.match(last) and popularity.get(name, 0) >= MIN_ACRONYM_SOURCE_POPULARITY:
            exact.setdefault(last.lower(), last)
            _ACRONYM_POPULARITY[last] = max(_ACRONYM_POPULARITY.get(last, 0), popularity[name])
    # Vendor-less product names, unless that name already means something else.
    for name in names:
        for prefix in _VENDOR_PREFIXES:
            if name.startswith(prefix) and len(name) > len(prefix) + 2:
                exact.setdefault(name[len(prefix):].lower(), name)
    for variant, display in SKILL_ALIASES.items():
        exact[variant] = display

    compact: dict[str, str | None] = {}
    for key, display in exact.items():
        ck = _compact(key)
        if ck in compact and compact[ck] != display:
            compact[ck] = None  # two different names collapse to the same key: don't guess
        else:
            compact.setdefault(ck, display)
    return exact, compact


def _lookup(text: str) -> str | None:
    exact, compact = _skill_index()
    key = text.lower()
    if key in exact:
        return exact[key]
    return compact.get(_compact(key))


def lookup_skill(raw: str) -> str | None:
    """The standard name if ``raw`` is a recognized skill (any known spelling), else None."""
    text = _clean(raw)
    if not text or len(text) > MAX_ITEM_CHARS:
        return None
    found = _lookup(text)
    if found:
        return found
    match = _VERSION_SUFFIX.match(text.lower())
    if match and len(match.group(1)) >= 3:
        return _lookup(match.group(1))
    return None


def normalize_skill(raw: str) -> str | None:
    """Standard spelling of one skill, or None if it's empty or too long to be a skill."""
    text = _clean(raw)
    if not text or len(text) > MAX_ITEM_CHARS:
        return None
    # Known spellings, including "python3" / "Python 3.11" / "HTML5" -> the base name.
    return lookup_skill(text) or text


def normalize_course(raw: str) -> str | None:
    """'cs3114: data structures' -> 'CS 3114 - data structures'; titles without a code are kept."""
    text = _clean(raw)
    if not text or len(text) > MAX_ITEM_CHARS:
        return None
    match = _COURSE.match(text)
    if not match:
        return text
    subject, number, title = match.groups()
    code = f"{subject.upper()} {number.upper()}"
    title = _clean(title)
    return f"{code} - {title}" if title else code


def _course_code(course: str) -> str | None:
    match = _COURSE.match(course)
    return f"{match.group(1).upper()} {match.group(2).upper()}" if match else None


def _dedupe(items: list[str | None]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item.lower() not in seen:
            seen.add(item.lower())
            result.append(item)
    return result


def normalize_skills(skills: list[str]) -> list[str]:
    return _dedupe([normalize_skill(s) for s in skills])


def normalize_coursework(courses: list[str]) -> list[str]:
    """Standardize course codes; when a code appears twice, keep the entry with a title."""
    normalized = _dedupe([normalize_course(c) for c in courses])
    by_code: dict[str, int] = {}
    result: list[str] = []
    for course in normalized:
        code = _course_code(course)
        if code is None:
            result.append(course)
        elif code not in by_code:
            by_code[code] = len(result)
            result.append(course)
        elif result[by_code[code]] == code:
            result[by_code[code]] = course  # replace a bare code with the titled entry
    return result


def _clean_list(items: list[str], max_chars: int) -> list[str]:
    return _dedupe([t for t in (_clean(i) for i in items) if t and len(t) <= max_chars])


def _clean_text(value: str | None) -> str | None:
    cleaned = _clean(value) if value else ""
    return cleaned or None


MAX_LOCATIONS = 20


def normalize_locations(items: list[str]) -> list[str]:
    """Trim, drop empty or overlong entries and duplicates (any case), keep at most ``MAX_LOCATIONS``."""
    return _clean_list(items, MAX_ITEM_CHARS)[:MAX_LOCATIONS]


P = TypeVar("P", bound=ResumeProfile)


def normalize_profile(profile: P) -> P:
    """Return a copy with standardized skills/coursework and cleaned text fields."""
    updates = {
        "major": _clean_text(profile.major),
        "class_year": _clean_text(profile.class_year),
        "skills": normalize_skills(profile.skills),
        "coursework": normalize_coursework(profile.coursework),
        "interests": _clean_list(profile.interests, MAX_ITEM_CHARS),
        "experience": _clean_list(profile.experience, MAX_EXPERIENCE_CHARS),
    }
    for field in ("minor", "university"):
        updates[field] = _clean_text(getattr(profile, field))
    return profile.model_copy(update=updates)
