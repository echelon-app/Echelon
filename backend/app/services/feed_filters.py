"""Feed filters from the student's own preferences: work modes, locations, role types and level. Pure logic.

Listings rarely say "hybrid", so work mode is read from the location text: a listing is
remote-only when every place it names is remote, on-site-only when none is. Locations match
by US state (a student who picked "Arlington, VA" sees Reston, VA); an exact city match is
reported so ranking can prefer it. Anything we can't read (no location, "Multiple locations")
is kept, so missing data never hides a listing; the same goes for listings with no type or level
we recognize.
"""

from dataclasses import dataclass
from datetime import date

from app.models.opportunity import Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.services import career_taxonomy

US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV", "new hampshire": "NH",
    "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
    "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN",
    "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC",
}
_STATE_CODES = set(US_STATES.values())
_REGION_ALIASES = {"d.c.": "DC", "washington d.c.": "DC", "washington dc": "DC"}
# Place names written without a state.
_CITY_ALIASES = {
    "nyc": ("new york", "NY"),
    "new york city": ("new york", "NY"),
    "washington dc": ("washington", "DC"),
    "washington d.c.": ("washington", "DC"),
}

REMOTE = "Remote"
ON_SITE_MODES = {"In-Person", "Hybrid"}


@dataclass(frozen=True)
class Place:
    """One place a listing or student names: remote, or a city and/or US state code.

    ``abroad`` marks "City, Region" outside the US (e.g. "Toronto, ON, Canada").
    """

    remote: bool = False
    city: str | None = None
    state: str | None = None
    abroad: bool = False

    @property
    def known(self) -> bool:
        return self.remote or self.state is not None or self.abroad


def _state_code(text: str) -> str | None:
    t = text.strip().lower()
    if t.upper() in _STATE_CODES:
        return t.upper()
    return US_STATES.get(t) or _REGION_ALIASES.get(t)


def parse_place(text: str) -> Place:
    """"Reston, VA" -> city reston, VA; "Virginia, United States" -> VA; "Remote in USA" -> remote."""
    t = " ".join(text.split()).strip()
    low = t.lower()
    if not low:
        return Place()
    if low.startswith("remote"):
        return Place(remote=True)
    if low in _CITY_ALIASES:
        city, state = _CITY_ALIASES[low]
        return Place(city=city, state=state)
    parts = [p.strip() for p in t.split(",") if p.strip()]
    if len(parts) == 1 or (len(parts) == 2 and parts[1].lower() in ("united states", "usa", "us")):
        state = _state_code(parts[0])
        return Place(state=state) if state else Place(city=parts[0].lower())
    state = _state_code(parts[1])
    if state is None and parts[0].lower() in _CITY_ALIASES:
        return parse_place(parts[0])
    return Place(city=parts[0].lower(), state=state, abroad=state is None)


def listing_places(opp: Opportunity) -> list[Place]:
    """Places in a listing's location text; SimplifyJobs joins several with " | "."""
    if not opp.location:
        return []
    return [parse_place(seg) for seg in opp.location.split("|") if seg.strip()]


def _graduation_year(profile: StudentProfile) -> int | None:
    """The profile stores the graduation year as ``class_year`` (e.g. "2027")."""
    try:
        return int(str(profile.class_year).strip())
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class FeedFilter:
    """What a student's preferences allow. Built once per feed load."""

    allow_remote: bool
    allow_on_site: bool
    places: tuple[Place, ...]
    # Opportunity types the student's role-type choices allow; None means every type.
    types: frozenset[str] | None = None
    # Listing levels the student sees; None means every level.
    levels: frozenset[str] | None = None

    @classmethod
    def from_preferences(
        cls, prefs: CareerPreferences, profile: StudentProfile | None = None, today: date | None = None
    ) -> "FeedFilter":
        today = today or date.today()
        levels = None
        if profile is not None:
            levels = career_taxonomy.allowed_levels(
                _graduation_year(profile), prefs.include_above_level, today.year
            )
        modes = set(prefs.work_modes)
        student_places = [parse_place(loc) for loc in prefs.preferred_locations]
        wants_remote_place = any(p.remote for p in student_places)
        if modes:
            allow_remote = REMOTE in modes or wants_remote_place
            allow_on_site = bool(modes & ON_SITE_MODES)
        else:
            allow_remote, allow_on_site = True, True
        return cls(
            allow_remote=allow_remote,
            allow_on_site=allow_on_site,
            places=tuple(p for p in student_places if not p.remote and (p.state or p.city)),
            types=career_taxonomy.allowed_types(prefs.preferred_role_types),
            levels=levels,
        )

    def _place_ok(self, place: Place) -> bool:
        if not self.places:
            return True
        for wanted in self.places:
            if wanted.state and place.state:
                if wanted.state == place.state:
                    return True
            elif wanted.city and wanted.city == place.city:
                return True
        return False

    def allows(self, opp: Opportunity) -> bool:
        """False when the listing's type or level is ruled out, or its known places all are."""
        if self.types is not None and opp.opportunity_type in career_taxonomy.OPPORTUNITY_TYPES:
            if opp.opportunity_type not in self.types:
                return False
        if self.levels is not None and opp.level in career_taxonomy.LEVELS and opp.level not in self.levels:
            return False
        known = [p for p in listing_places(opp) if p.known]
        if not known:
            return True
        for place in known:
            if place.remote:
                if self.allow_remote:
                    return True
            elif self.allow_on_site and self._place_ok(place):
                return True
        return False

    def city_match(self, opp: Opportunity) -> bool:
        """True when the listing names one of the student's cities (same city and state)."""
        wanted = {(p.city, p.state) for p in self.places if p.city}
        return any((p.city, p.state) in wanted for p in listing_places(opp) if p.city)
