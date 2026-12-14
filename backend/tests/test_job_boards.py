"""Tests for the Greenhouse / Lever / Ashby job-board adapter (no network: httpx.MockTransport)."""

import html

import httpx
import pytest

from app.ingestion import job_boards
from app.ingestion.job_boards import JobBoardsAdapter, is_early_career, load_boards, us_locations
from app.services.ingestion_service import get_adapters_for_source

GREENHOUSE = {
    "jobs": [
        {
            "id": 101,
            "title": "Corporate Finance Intern (Summer 2027)",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
            "location": {"name": "Hybrid - New York, NY"},
            "offices": [],
            "content": html.escape("<p>Build <b>models</b> for the FP&amp;A team.</p>"),
            "first_published": "2026-12-01T10:00:00-05:00",
            "application_deadline": "2027-01-16T15:14:34-05:00",
        },
        {  # experienced role: dropped
            "id": 102, "title": "Senior Accountant", "absolute_url": "https://boards.greenhouse.io/acme/jobs/102",
            "location": {"name": "New York, NY"}, "offices": [], "content": "",
        },
        {  # outside the US: dropped
            "id": 103, "title": "Marketing Intern", "absolute_url": "https://boards.greenhouse.io/acme/jobs/103",
            "location": {"name": "Toronto, Canada"}, "offices": [], "content": "",
        },
        {  # "Internal" is not "intern": dropped
            "id": 104, "title": "Internal Auditor", "absolute_url": "https://boards.greenhouse.io/acme/jobs/104",
            "location": {"name": "New York, NY"}, "offices": [], "content": "",
        },
        {  # high-school program: dropped
            "id": 105, "title": "High School Internship, Software Engineering",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/105",
            "location": {"name": "Seattle, WA"}, "offices": [], "content": "",
        },
        {  # location only on the office
            "id": 106, "title": "Electrical Engineering Co-Op", "absolute_url": "https://boards.greenhouse.io/acme/jobs/106",
            "location": {"name": "Multiple"}, "offices": [{"location": "Atlanta, Georgia, United States"}], "content": "",
        },
    ]
}

LEVER = [
    {
        "id": "abc-1",
        "text": "Communications Associate, New Grad",
        "hostedUrl": "https://jobs.lever.co/beta/abc-1",
        "applyUrl": "https://jobs.lever.co/beta/abc-1/apply",
        "categories": {"commitment": "Full-time", "location": "Washington, D.C.", "allLocations": ["Washington, D.C."]},
        "country": "US",
        "workplaceType": "onsite",
        "createdAt": 1786469891368,
        "descriptionPlain": "Write press releases.",
        "lists": [{"text": "Requirements", "content": "<li>Strong writing</li>"}],
    },
    {  # Internship commitment without "intern" in the title
        "id": "abc-2",
        "text": "Summer Legal Fellow",
        "hostedUrl": "https://jobs.lever.co/beta/abc-2",
        "categories": {"commitment": "Internship", "location": "Remote - US"},
        "country": "US",
        "workplaceType": "remote",
        "descriptionPlain": "Contract review.",
    },
    {  # country says US though the text isn't readable
        "id": "abc-3",
        "text": "Sales Intern",
        "hostedUrl": "https://jobs.lever.co/beta/abc-3",
        "categories": {"commitment": "Internship", "location": "Field Office"},
        "country": "US",
    },
    {  # abroad
        "id": "abc-4",
        "text": "Finance Intern",
        "hostedUrl": "https://jobs.lever.co/beta/abc-4",
        "categories": {"commitment": "Internship", "location": "Singapore, Singapore"},
        "country": "SG",
    },
]

ASHBY = {
    "jobs": [
        {
            "id": "z-1",
            "title": "Strategy & Operations",
            "employmentType": "Intern",
            "isListed": True,
            "location": "San Francisco, CA",
            "address": {"postalAddress": {"addressCountry": "USA"}},
            "secondaryLocations": [{"location": "Remote (Canada)", "address": {"postalAddress": {"addressCountry": "Canada"}}}],
            "workplaceType": "Hybrid",
            "jobUrl": "https://jobs.ashbyhq.com/gamma/z-1",
            "applyUrl": "https://jobs.ashbyhq.com/gamma/z-1/application",
            "publishedAt": "2026-11-20T14:29:08.532+00:00",
            "descriptionPlain": "Help run planning.",
        },
        {  # unlisted: dropped
            "id": "z-2", "title": "Design Intern", "employmentType": "Intern", "isListed": False,
            "location": "New York, NY", "jobUrl": "https://jobs.ashbyhq.com/gamma/z-2",
        },
    ]
}

BOARDS = [
    {"ats": "greenhouse", "board": "acme", "name": "Acme"},
    {"ats": "lever", "board": "beta", "name": "Beta Co"},
    {"ats": "ashby", "board": "gamma", "name": "Gamma"},
]


def _client(routes: dict[str, object]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        for fragment, payload in routes.items():
            if fragment in str(request.url):
                if isinstance(payload, int):
                    return httpx.Response(payload)
                return httpx.Response(200, json=payload)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def _fetch(routes, boards=BOARDS):
    return {o.id: o for o in JobBoardsAdapter(boards=boards, client=_client(routes)).fetch_opportunities()}


ROUTES = {"boards/acme": GREENHOUSE, "postings/beta": LEVER, "job-board/gamma": ASHBY}


def test_keeps_only_early_career_us_postings():
    assert set(_fetch(ROUTES)) == {
        "greenhouse_acme_101", "greenhouse_acme_106",
        "lever_beta_abc-1", "lever_beta_abc-2", "lever_beta_abc-3",
        "ashby_gamma_z-1",
    }


def test_greenhouse_fields():
    opp = _fetch(ROUTES)["greenhouse_acme_101"]
    assert opp.organization == "Acme"
    assert opp.opportunity_type == "internship"
    assert opp.location == "New York, NY"
    assert opp.remote_status == "hybrid"
    assert opp.description == "Build models for the FP&A team."
    assert opp.deadline == "2027-01-16"
    assert opp.source_age == "2026-12-01"
    assert opp.apply_url == opp.source_url == "https://boards.greenhouse.io/acme/jobs/101"
    assert opp.source_name == "Acme careers (Greenhouse)"


def test_greenhouse_falls_back_to_office_location_and_tags_co_ops():
    opp = _fetch(ROUTES)["greenhouse_acme_106"]
    assert opp.location == "Atlanta, Georgia"
    assert opp.opportunity_type == "co-op"


def test_lever_fields():
    opps = _fetch(ROUTES)
    grad = opps["lever_beta_abc-1"]
    assert grad.opportunity_type == "job"
    assert grad.location == "Washington, D.C."
    assert grad.remote_status == "in_person"
    assert grad.apply_url == "https://jobs.lever.co/beta/abc-1/apply"
    assert grad.source_url == "https://jobs.lever.co/beta/abc-1"
    assert "Requirements: Strong writing" in grad.description
    assert grad.source_age == "2026-08-11"
    fellow = opps["lever_beta_abc-2"]
    assert fellow.opportunity_type == "internship"
    assert (fellow.location, fellow.remote_status) == ("Remote", "remote")
    assert opps["lever_beta_abc-3"].location == "Field Office"


def test_ashby_fields():
    opp = _fetch(ROUTES)["ashby_gamma_z-1"]
    assert opp.opportunity_type == "internship"
    assert opp.location == "San Francisco, CA"
    assert opp.remote_status == "hybrid"
    assert opp.time_commitment == "Internship"
    assert opp.apply_url == "https://jobs.ashbyhq.com/gamma/z-1/application"


def test_failed_board_does_not_stop_the_others():
    opps = _fetch({"boards/acme": 500, "postings/beta": LEVER, "job-board/gamma": 404})
    assert {o.split("_")[0] for o in opps} == {"lever"}


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Software Engineer Intern", True),
        ("Corporate Finance Internship", True),
        ("Electrical Engineering Co-Op", True),
        ("Analyst, Early Career", True),
        ("(New Grad) Account Development Representative", True),
        ("Entry-Level Marketing Coordinator", True),
        ("Internal Auditor", False),
        ("International Payments Manager", False),
        ("Senior Product Manager", False),
        ("High School Internship", False),
    ],
)
def test_is_early_career(title, expected):
    assert is_early_career(title) is expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Hybrid - New York, NY", ["New York, NY"]),
        ("San Francisco, CA • New York, NY", ["San Francisco, CA", "New York, NY"]),
        ("New York, NY (HQ)", ["New York, NY"]),
        ("San Francisco, CA, US; Remote, US", ["San Francisco, CA", "Remote"]),
        ("US-Remote", ["Remote"]),
        ("Remote (Canada)", []),
        ("Remote - European Union", []),
        ("Toronto, Canada", []),
        ("London, England", []),
        ("Dublin", []),
        ("Chicago", ["Chicago, IL"]),
        ("McLean, Virginia", ["McLean, Virginia"]),
        ("US / Canada", ["United States"]),
        ("Boston, MA Or New York, NY", ["Boston, MA", "New York, NY"]),
        ("N/A", []),
    ],
)
def test_us_locations(raw, expected):
    assert us_locations([raw]) == expected


def test_configured_boards_are_valid_and_unique():
    boards = load_boards()
    raw = job_boards.json.loads(job_boards.BOARDS_FILE.read_text())
    assert len(boards) == len(raw) > 0
    assert len({(b["ats"], b["board"]) for b in boards}) == len(boards)


def test_boards_source_is_registered():
    assert [name for name, _ in get_adapters_for_source("boards")] == ["boards"]
    assert "boards" in [name for name, _ in get_adapters_for_source("all")]


def test_completed_sources_lists_only_boards_read_successfully_with_postings():
    adapter = JobBoardsAdapter(
        boards=BOARDS,
        client=_client({"boards/acme": 500, "postings/beta": LEVER, "job-board/gamma": {"jobs": []}}),
    )
    list(adapter.fetch_opportunities())
    assert adapter.completed_sources == {"Beta Co careers (Lever)"}
