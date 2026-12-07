"""Suggestions for onboarding fields from real vocabularies (pure logic over bundled data).

- skills: O*NET software names plus known spellings (via profile_normalizer), ranked by how many
  occupations list each skill.
- majors / minors: Virginia Tech's official program names (app/data/vt_*.txt).

Matches are ranked: the query is itself a known entry (e.g. "js" -> JavaScript), name starts with the query, then a known alternate spelling does, then a
word in the name does, then (for majors/minors) the name contains it, then typo-tolerant matches.
"""

import difflib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.services import profile_normalizer

VocabKind = Literal["skills", "majors", "minors"]
MatchType = Literal["exact", "prefix", "variant", "word", "contains", "fuzzy"]

_DATA_DIR = Path(__file__).resolve().parents[1] / "data"
_FUZZY_MIN_QUERY = 3
_FUZZY_CUTOFF = 0.75
# Names from SKILL_ALIASES aren't in O*NET's counts; treat them as common.
_ALIAS_POPULARITY = 100

_TIER: dict[str, int] = {"exact": -1, "prefix": 0, "variant": 1, "word": 2, "contains": 3, "fuzzy": 4}


@lru_cache(maxsize=None)
def _programs(kind: str) -> tuple[str, ...]:
    path = _DATA_DIR / f"vt_{kind}.txt"
    return tuple(
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )


def _popularity(name: str) -> int:
    return profile_normalizer.skill_popularity(name) or _ALIAS_POPULARITY


def _words(name: str) -> list[str]:
    return [w.strip("()[],:;-/").lower() for w in name.split()]


def exact_match(kind: VocabKind, query: str) -> str | None:
    """The standard name when ``query`` is itself a recognized entry, else None."""
    if kind == "skills":
        return profile_normalizer.lookup_skill(query)
    wanted = " ".join(query.split()).lower()
    return next((name for name in _programs(kind) if name.lower() == wanted), None)


def suggest(kind: VocabKind, query: str, limit: int = 8) -> list[tuple[str, MatchType]]:
    """Up to ``limit`` ``(name, match type)`` suggestions for what the student has typed."""
    q = " ".join(query.split()).lower()
    if not q:
        return []
    best: dict[str, MatchType] = {}

    def offer(name: str, match: MatchType) -> None:
        if name not in best or _TIER[match] < _TIER[best[name]]:
            best[name] = match

    if kind == "skills":
        variants = profile_normalizer.skill_variants()
        for variant, name in variants.items():
            if name.lower().startswith(q):
                offer(name, "prefix")
            elif variant.startswith(q):
                offer(name, "variant")
            elif any(w.startswith(q) for w in _words(name)):
                offer(name, "word")
        fuzzy_pool = variants
    else:
        programs = _programs(kind)
        for name in programs:
            lowered = name.lower()
            if lowered.startswith(q):
                offer(name, "prefix")
            elif any(w.startswith(q) for w in _words(name)):
                offer(name, "word")
            elif q in lowered:
                offer(name, "contains")
        fuzzy_pool = {name.lower(): name for name in programs}

    exact = exact_match(kind, query)
    if exact:
        offer(exact, "exact")

    if len(best) < limit and len(q) >= _FUZZY_MIN_QUERY:
        for key in difflib.get_close_matches(q, list(fuzzy_pool), n=limit, cutoff=_FUZZY_CUTOFF):
            offer(fuzzy_pool[key], "fuzzy")

    if kind == "skills":
        order = lambda item: (_TIER[item[1]], -_popularity(item[0]), len(item[0]), item[0].lower())
    else:
        order = lambda item: (_TIER[item[1]], item[0].lower())
    return sorted(best.items(), key=order)[:limit]
