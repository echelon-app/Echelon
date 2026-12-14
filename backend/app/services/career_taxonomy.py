"""Career-track taxonomy and listing tags shared by classification and the feed (pure logic).

Tracks cover every Virginia Tech college, not just tech. Track IDs are stored on listings and on
students' preferences, so never rename one; add new IDs instead.
"""

from app.models.opportunity import CareerTrackAffinity

# Each ID with a short description given to the classifier.
CAREER_TRACKS: dict[str, str] = {
    # Computing and engineering
    "software_engineering": "building software products and services",
    "ai_ml": "artificial intelligence and machine learning",
    "data_science": "data analysis, statistics and analytics",
    "data_engineering": "data pipelines, databases and data platforms",
    "cybersecurity": "information security and security operations",
    "systems_infrastructure": "IT, networking and systems administration",
    "cloud_devops": "cloud platforms, DevOps and site reliability",
    "embedded_firmware": "embedded systems and firmware",
    "computer_hardware": "computer, chip and electronics hardware",
    "robotics_autonomy": "robotics, controls and autonomous systems",
    "mobile_frontend": "mobile apps and web front ends",
    "backend_platform": "back-end services and platforms",
    "quant_fintech": "quantitative finance, trading and financial technology",
    "mechanical_aerospace": "mechanical, aerospace and manufacturing engineering",
    "electrical_power": "electrical engineering, power and energy systems",
    "civil_construction": "civil and environmental engineering, building construction",
    "chemical_materials": "chemical, materials and process engineering",
    "industrial_operations": "industrial and systems engineering, operations research",
    "biomedical_engineering": "biomedical engineering and medical devices",
    # Business
    "accounting_audit": "accounting, audit and tax",
    "finance_banking": "corporate finance, banking, investments and insurance",
    "consulting_strategy": "management and strategy consulting",
    "marketing_communications": "marketing, advertising, public relations and brand",
    "sales_business_development": "sales, account management and business development",
    "supply_chain_logistics": "supply chain, logistics and procurement",
    "human_resources": "human resources, recruiting and people operations",
    "product_management": "product and project management",
    "entrepreneurship": "startups and new ventures",
    "real_estate_hospitality": "real estate, property management, hospitality and tourism",
    # Sciences, agriculture, environment, health
    "life_sciences": "biology, biochemistry, genetics and lab science",
    "physical_sciences": "chemistry, physics, geoscience and mathematics",
    "environment_sustainability": "environmental science, conservation, forestry and sustainability",
    "agriculture_food": "agriculture, animal science, food science and nutrition",
    "healthcare_clinical": "healthcare, clinical and pre-health roles",
    "public_health": "public health and health policy",
    "veterinary_animal": "veterinary medicine and animal care",
    # Society, policy, education, arts
    "government_policy": "government, public policy and international affairs",
    "law_legal": "law, legal services and compliance",
    "education_teaching": "teaching, tutoring and education programs",
    "psychology_social_services": "psychology, counseling and social services",
    "nonprofit_community": "nonprofits, community service and advocacy",
    "media_journalism": "journalism, writing, publishing and media production",
    "design_arts": "graphic, UX and visual design, and the arts",
    "architecture_planning": "architecture, landscape architecture and urban planning",
    "sports_recreation": "sports, recreation and fitness",
    # Cross-cutting
    "research": "academic or lab research in any field",
}

# opportunity_type values. "job" is paid work that isn't an internship or co-op.
OPPORTUNITY_TYPES: dict[str, str] = {
    "internship": "a time-limited internship",
    "co-op": "a cooperative education placement alternating with school terms",
    "job": "a full-time or part-time job, including campus jobs",
    "research": "a research position or undergraduate research program",
    "fellowship": "a fellowship",
    "scholarship": "a scholarship or award paid to the student",
    "grant": "funding for a student's own project",
    "program": "a program, workshop, competition or leadership opportunity",
}

# Who the listing is for.
LEVELS: dict[str, str] = {
    "student": "open to current students (internships, co-ops, research, campus roles, scholarships)",
    "entry_level": "for new graduates or people with up to about two years of experience",
    "experienced": "requires several years of professional experience",
}


def clean_tracks(tracks: list[CareerTrackAffinity]) -> list[CareerTrackAffinity]:
    """Keep known track IDs with positive weights (merging repeats) and rescale weights to sum to 1."""
    weights: dict[str, float] = {}
    for t in tracks:
        track_id = t.track.strip().lower()
        if track_id in CAREER_TRACKS and t.weight > 0:
            weights[track_id] = weights.get(track_id, 0.0) + t.weight
    total = sum(weights.values())
    if not total:
        return []
    ranked = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)
    return [CareerTrackAffinity(track=k, weight=round(w / total, 3)) for k, w in ranked]


def clean_tag(value: str | None, allowed: dict[str, str]) -> str | None:
    """Return ``value`` normalized if it is one of ``allowed``'s keys, else ``None``."""
    if not value:
        return None
    normalized = value.strip().lower().replace(" ", "_")
    if normalized == "co_op":
        normalized = "co-op"
    return normalized if normalized in allowed else None


# The role-type choices a student picks from, and the opportunity types each covers.
ROLE_TYPE_CHOICES: dict[str, frozenset[str]] = {
    "internship": frozenset({"internship", "co-op"}),
    "job": frozenset({"job"}),
    "research": frozenset({"research"}),
    "funding": frozenset({"scholarship", "fellowship", "grant"}),
    "program": frozenset({"program"}),
}


def allowed_types(role_choices: list[str]) -> frozenset[str] | None:
    """Opportunity types a student's role-type choices allow, or ``None`` for all.

    Unknown choices are ignored, so no picks (or only unknown ones) means every type.
    """
    types = [ROLE_TYPE_CHOICES[c] for c in role_choices if c in ROLE_TYPE_CHOICES]
    return frozenset().union(*types) if types else None


def allowed_levels(graduation_year: int | None, include_above_level: bool, current_year: int) -> frozenset[str]:
    """Listing levels a student sees.

    Student-level listings always; entry-level ones once the student graduates within about a year
    (or when their graduation year is unknown); experienced ones only when they ask to see roles
    above their level.
    """
    if include_above_level:
        return frozenset(LEVELS)
    if graduation_year is None or graduation_year <= current_year + 1:
        return frozenset({"student", "entry_level"})
    return frozenset({"student"})
