"""Employer job boards on Greenhouse, Lever and Ashby (public posting APIs, no key needed).

The employers come from ``app/data/job_boards.json``. Only early-career postings in the US are kept
(internships, co-ops, new-grad and entry-level roles, apprenticeships), since a full board is mostly
experienced roles that no student can apply to. Locations are rewritten as "City, ST" or "Remote"
and joined with " | ", the form ``feed_filters`` reads.
"""

import html
import json
import logging
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.ingestion.base import BaseSourceAdapter
from app.models.opportunity import Opportunity
from app.services import feed_filters

logger = logging.getLogger(__name__)

BOARDS_FILE = Path(__file__).resolve().parents[1] / "data" / "job_boards.json"

GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
LEVER_URL = "https://api.lever.co/v0/postings/{board}?mode=json"
ASHBY_URL = "https://api.ashbyhq.com/posting-api/job-board/{board}"

_DESCRIPTION_CHARS = 6000

_EARLY_CAREER = re.compile(
    r"\b(interns?|internships?|co-?ops?|new grads?|new graduates?|entry[- ]level|early career|"
    r"apprentices?|apprenticeships?|students?|rotational program|summer analysts?|summer associates?)\b",
    re.IGNORECASE,
)
_INTERNSHIP = re.compile(r"\b(interns?|internships?|apprentices?|apprenticeships?)\b", re.IGNORECASE)
_CO_OP = re.compile(r"\bco-?ops?\b", re.IGNORECASE)
_NOT_FOR_COLLEGE = re.compile(r"\bhigh school\b", re.IGNORECASE)

_US_NAMES = {"us", "u.s.", "usa", "u.s.a.", "united states", "united states of america"}
# Words allowed next to "remote" in a US-only remote location ("Remote US", "US-Remote", "Remote (United States)").
_US_REMOTE_WORDS = {"us", "u.s.", "usa", "united", "states", "of", "america", "in", "the", "only"}
# Large US cities that boards often write without a state.
_US_CITIES = {
    "atlanta": "GA", "austin": "TX", "boston": "MA", "chicago": "IL", "dallas": "TX", "denver": "CO",
    "houston": "TX", "los angeles": "CA", "menlo park": "CA", "miami": "FL", "mountain view": "CA",
    "nashville": "TN", "new york": "NY", "palo alto": "CA", "philadelphia": "PA", "phoenix": "AZ",
    "san francisco": "CA", "san jose": "CA", "seattle": "WA", "south san francisco": "CA",
}
_SEGMENT_SPLIT = re.compile(r"\s*[;|/•]\s*|\s+or\s+", re.IGNORECASE)
# "Hybrid - New York, NY", "On-site: Austin, TX"
_WORKPLACE_PREFIX = re.compile(r"^(hybrid|on-?site|in[- ]office|in[- ]person)\s*[-–:]\s*", re.IGNORECASE)


def load_boards(path: Path = BOARDS_FILE) -> list[dict[str, str]]:
    """The configured boards: dicts with ``ats`` (greenhouse, lever or ashby), ``board`` and ``name``."""
    boards = json.loads(path.read_text())
    return [b for b in boards if b.get("ats") in ("greenhouse", "lever", "ashby") and b.get("board") and b.get("name")]


def source_name(board: dict[str, str]) -> str:
    return f"{board['name']} careers ({board['ats'].capitalize()})"


def is_early_career(title: str) -> bool:
    return bool(_EARLY_CAREER.search(title)) and not _NOT_FOR_COLLEGE.search(title)


def us_location(segment: str) -> str | None:
    """One location written by a board -> "City, ST", "Remote" or "United States" if it is in the US, else None."""
    text = _WORKPLACE_PREFIX.sub("", " ".join(segment.split()).strip(" ,;-"))
    low = text.lower()
    if not text or low in ("n/a", "tbd"):
        return None
    if "remote" in low:
        words = re.sub(r"[^a-z. ]", " ", low.replace("remote", " ")).split()
        return "Remote" if all(w in _US_REMOTE_WORDS for w in words) else None
    text = re.sub(r"\s*\([^)]*\)", "", text)  # "(HQ)", "(2nd Shift)"
    text = re.sub(r"\bHQ\b", "", text).strip(" ,")
    text = re.sub(r",?\s*(united states of america|united states|u\.s\.a\.|usa|u\.s\.|us)$", "", text, flags=re.IGNORECASE)
    text = text.strip(" ,")
    if not text:
        return "United States" if low.strip(" .") in _US_NAMES or low in _US_NAMES else None
    city_state = _US_CITIES.get(text.lower())
    if city_state:
        return f"{text}, {city_state}"
    place = feed_filters.parse_place(text)
    return text if place.state and not place.abroad else None


def us_locations(segments: list[str]) -> list[str]:
    """The US locations among ``segments`` (each may hold several places), de-duplicated, in order."""
    found: list[str] = []
    for segment in segments:
        for part in _SEGMENT_SPLIT.split(segment or ""):
            loc = us_location(part)
            if loc and loc not in found:
                found.append(loc)
    return found


def _is_us_country(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in _US_NAMES


def _text_from_html(markup: str | None) -> str:
    if not markup:
        return ""
    text = BeautifulSoup(markup, "html.parser").get_text(" ")
    return " ".join(text.split())


def _iso_date(value: Any) -> str | None:
    """A date from an ISO timestamp string or epoch milliseconds, as YYYY-MM-DD."""
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
        if isinstance(value, str) and value:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except (ValueError, OverflowError, OSError):
        return None
    return None


def _opportunity_type(title: str) -> str:
    if _CO_OP.search(title):
        return "co-op"
    if _INTERNSHIP.search(title):
        return "internship"
    return "job"


def _greenhouse_workplace(location: str) -> str | None:
    match = _WORKPLACE_PREFIX.match(location.strip())
    return _remote_status(match.group(1)) if match else None


def _remote_status(workplace: Any) -> str | None:
    value = str(workplace or "").strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    return {"remote": "remote", "hybrid": "hybrid", "onsite": "in_person", "inoffice": "in_person",
            "inperson": "in_person"}.get(value)


class JobBoardsAdapter(BaseSourceAdapter):
    """Early-career US postings from the employer boards in ``app/data/job_boards.json``."""

    def __init__(self, boards: list[dict[str, str]] | None = None, client: httpx.Client | None = None):
        super().__init__()
        self.boards = boards if boards is not None else load_boards()
        self.client = client

    def fetch_opportunities(self) -> Iterator[Opportunity]:
        self.completed_sources = set()
        own_client = self.client is None
        client = self.client or httpx.Client(timeout=30.0, follow_redirects=True)
        try:
            for board in self.boards:
                try:
                    yield from self._fetch_board(client, board)
                except Exception as exc:
                    # One unreachable or renamed board shouldn't stop the others.
                    logger.error("Job board %s/%s failed: %s", board["ats"], board["board"], exc)
        finally:
            if own_client:
                client.close()

    def _fetch_board(self, client: httpx.Client, board: dict[str, str]) -> Iterator[Opportunity]:
        ats, token = board["ats"], board["board"]
        url = {"greenhouse": GREENHOUSE_URL, "lever": LEVER_URL, "ashby": ASHBY_URL}[ats].format(board=token)
        response = client.get(url)
        response.raise_for_status()
        data = response.json()
        parse = {"greenhouse": self._greenhouse, "lever": self._lever, "ashby": self._ashby}[ats]
        postings = data if ats == "lever" else (data or {}).get("jobs", [])
        kept = 0
        for posting in postings or []:
            if not isinstance(posting, dict):
                continue
            opp = parse(posting, board)
            if opp is not None:
                kept += 1
                yield opp
        logger.info("Job board %s/%s: kept %d of %d postings", ats, token, kept, len(postings or []))
        if postings:
            self.completed_sources.add(source_name(board))

    @staticmethod
    def _build(
        board: dict[str, str],
        job_id: Any,
        title: str,
        description: str,
        locations: list[str],
        apply_url: str,
        source_url: str,
        intern: bool = False,
        **extra: Any,
    ) -> Opportunity:
        now = datetime.now(timezone.utc)
        title = " ".join(title.split())
        opportunity_type = _opportunity_type(title)
        if intern and opportunity_type == "job":
            opportunity_type = "internship"
        return Opportunity(
            id=f"{board['ats']}_{board['board']}_{job_id}",
            title=title,
            organization=board["name"],
            opportunity_type=opportunity_type,
            description=(description or title)[:_DESCRIPTION_CHARS],
            source_url=source_url,
            source_name=source_name(board),
            active=True,
            first_seen_at=now,
            last_seen_at=now,
            location=" | ".join(locations) if locations else None,
            apply_url=apply_url,
            **extra,
        )

    def _greenhouse(self, job: dict[str, Any], board: dict[str, str]) -> Opportunity | None:
        title, url = job.get("title"), job.get("absolute_url")
        if not isinstance(title, str) or not isinstance(url, str) or not is_early_career(title):
            return None
        raw = [(job.get("location") or {}).get("name") or ""]
        locations = us_locations(raw) or us_locations([o.get("location") or "" for o in job.get("offices") or []])
        if not locations:
            return None
        return self._build(
            board, job.get("id"), title,
            _text_from_html(html.unescape(job.get("content") or "")),
            locations, url, url,
            source_age=_iso_date(job.get("first_published") or job.get("updated_at")),
            deadline=_iso_date(job.get("application_deadline")),
            remote_status="remote" if locations == ["Remote"] else _greenhouse_workplace(raw[0]),
        )

    def _lever(self, posting: dict[str, Any], board: dict[str, str]) -> Opportunity | None:
        title = posting.get("text")
        hosted = posting.get("hostedUrl")
        categories = posting.get("categories") or {}
        commitment = categories.get("commitment") or ""
        if not isinstance(title, str) or not isinstance(hosted, str):
            return None
        is_intern = "intern" in commitment.lower() and not _NOT_FOR_COLLEGE.search(title)
        if not (is_early_career(title) or is_intern):
            return None
        raw = categories.get("allLocations") or [categories.get("location") or ""]
        locations = us_locations(raw)
        if not locations and not _is_us_country(posting.get("country")):
            return None
        description = " ".join(
            part for part in [
                posting.get("descriptionPlain") or "",
                *(f"{item.get('text', '')}: {_text_from_html(item.get('content'))}" for item in posting.get("lists") or []),
                posting.get("additionalPlain") or "",
            ] if part
        )
        return self._build(
            board, posting.get("id"), title, description,
            locations or [loc for loc in raw if loc], posting.get("applyUrl") or hosted, hosted,
            source_age=_iso_date(posting.get("createdAt")),
            remote_status=_remote_status(posting.get("workplaceType")),
            time_commitment=commitment or None,
            intern=is_intern,
        )

    def _ashby(self, job: dict[str, Any], board: dict[str, str]) -> Opportunity | None:
        title, job_url = job.get("title"), job.get("jobUrl")
        if job.get("isListed") is False or not isinstance(title, str) or not isinstance(job_url, str):
            return None
        is_intern = job.get("employmentType") == "Intern" and not _NOT_FOR_COLLEGE.search(title)
        if not (is_early_career(title) or is_intern):
            return None
        places = [{"location": job.get("location"), "address": job.get("address")}, *(job.get("secondaryLocations") or [])]
        raw = [p.get("location") or "" for p in places]
        countries = [((p.get("address") or {}).get("postalAddress") or {}).get("addressCountry") for p in places]
        locations = us_locations(raw)
        if not locations and not any(_is_us_country(c) for c in countries):
            return None
        employment = {"FullTime": "Full-time", "PartTime": "Part-time", "Intern": "Internship"}.get(job.get("employmentType"))
        return self._build(
            board, job.get("id"), title, job.get("descriptionPlain") or "",
            locations or [r for r in raw if r], job.get("applyUrl") or job_url, job_url,
            source_age=_iso_date(job.get("publishedAt")),
            remote_status=_remote_status(job.get("workplaceType")),
            time_commitment=employment,
            intern=is_intern,
        )
