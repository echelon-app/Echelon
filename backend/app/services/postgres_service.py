"""Postgres persistence service.

Replaces ``databricks_service`` behind the same module-level functions
(``save_student_profile``, ``get_active_opportunities``, ``save_swipe``, ...),
so callers only change the module they import.

Uses a psycopg 3 connection pool built lazily from ``DATABASE_URL``. All
functions are synchronous, like the Databricks service they replace.
Schema changes live in ``app/db/migrations/*.sql`` and are applied by
``run_migrations()`` at app startup.
"""

import logging
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.core.config import settings
from app.models.opportunity import CareerTrackAffinity, Opportunity
from app.models.recommendation import CareerPreferences
from app.models.student import StudentProfile
from app.models.swipe import Application

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "db" / "migrations"

# Arbitrary constant: serializes run_migrations() across processes starting at once.
_MIGRATION_LOCK_ID = 727_001

_pool: ConnectionPool | None = None


class PostgresServiceError(Exception):
    """Raised when the Postgres service cannot fulfil a request.

    Messages are generic; the underlying driver error is logged, not exposed.
    """


# ---------------------------------------------------------------------------
# Connection pool
# ---------------------------------------------------------------------------


def _get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            conninfo=_database_url(),
            min_size=1,
            max_size=10,
            kwargs={"row_factory": dict_row},
            timeout=10,
            open=True,
        )
    return _pool


def close_pool() -> None:
    """Close the pool (app shutdown, tests)."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def _connection() -> Iterator[psycopg.Connection]:
    """Yield a pooled connection inside a transaction; map driver errors to PostgresServiceError."""
    try:
        with _get_pool().connection() as conn:
            yield conn
    except PostgresServiceError:
        raise
    except psycopg.Error as exc:
        logger.error("Postgres error: %s", exc)
        raise PostgresServiceError("Postgres query failed. Check logs for details.") from exc


def check_connection() -> str:
    """Return the server version string; used by the /test/postgres smoke route."""
    with _connection() as conn:
        row = conn.execute("SHOW server_version").fetchone()
    return row["server_version"]


# ---------------------------------------------------------------------------
# Migrations
# ---------------------------------------------------------------------------


def _migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


def _database_url() -> str:
    if settings.database_url is None:
        raise PostgresServiceError(
            "DATABASE_URL is not set. Add it to your environment or .env file."
        )
    return settings.database_url.get_secret_value()


def run_migrations(wait_seconds: float = 30.0) -> list[str]:
    """Apply any migration files not yet recorded in ``schema_migrations``.

    Waits up to ``wait_seconds`` for the database to accept connections (the
    ``db`` container may still be starting). Each file runs in its own
    transaction on a dedicated connection. Returns the names of the files applied.
    """
    url = _database_url()
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            conn = psycopg.connect(url, autocommit=True, row_factory=dict_row, connect_timeout=5)
            break
        except psycopg.OperationalError as exc:
            if time.monotonic() >= deadline:
                logger.error("Postgres not reachable for migrations: %s", exc)
                raise PostgresServiceError("Postgres is not reachable. Check logs for details.") from exc
            logger.info("Waiting for Postgres to accept connections...")
            time.sleep(1)

    applied: list[str] = []
    try:
        with conn:
            conn.execute("SELECT pg_advisory_lock(%s)", (_MIGRATION_LOCK_ID,))
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    name       TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
            for path in _migration_files():
                if path.name in done:
                    continue
                logger.info("Applying migration %s", path.name)
                with conn.transaction():
                    conn.execute(path.read_text())
                    conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
                applied.append(path.name)
            # Closing the connection releases the advisory lock.
    except psycopg.Error as exc:
        logger.error("Migration failed: %s", exc)
        raise PostgresServiceError("Postgres migration failed. Check logs for details.") from exc
    return applied


# ---------------------------------------------------------------------------
# Student profiles
# ---------------------------------------------------------------------------


_PROFILE_COLUMNS = (
    "major", "class_year", "bio", "skills", "interests", "coursework", "experience",
    "university", "minor", "school",
)


def save_student_profile(firebase_uid: str, profile: StudentProfile) -> None:
    """Upsert a student profile keyed by Firebase UID; ``created_at`` is kept on update."""
    cols = ", ".join(_PROFILE_COLUMNS)
    placeholders = ", ".join(f"%({c})s" for c in _PROFILE_COLUMNS)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in _PROFILE_COLUMNS)
    values = profile.model_dump()
    with _connection() as conn:
        conn.execute(
            f"""
            INSERT INTO student_profiles (firebase_uid, {cols})
            VALUES (%(firebase_uid)s, {placeholders})
            ON CONFLICT (firebase_uid) DO UPDATE SET {updates}, updated_at = now()
            """,
            {"firebase_uid": firebase_uid, **{c: values[c] for c in _PROFILE_COLUMNS}},
        )


def get_student_profile(firebase_uid: str) -> Optional[StudentProfile]:
    """Return the profile for a Firebase UID, or ``None`` if there isn't one."""
    with _connection() as conn:
        row = conn.execute(
            f"SELECT {', '.join(_PROFILE_COLUMNS)} FROM student_profiles WHERE firebase_uid = %s",
            (firebase_uid,),
        ).fetchone()
    return StudentProfile(**row) if row else None


# Every table holding a student's data, keyed by Firebase UID. Add new per-student tables here
# so account deletion removes them too.
_STUDENT_DATA_TABLES = (
    ("applications", "student_id"),
    ("swipes", "student_id"),
    ("saved_opportunities", "student_id"),
    ("career_preferences", "firebase_uid"),
    ("student_profiles", "firebase_uid"),
)


def delete_student_data(firebase_uid: str) -> None:
    """Delete everything stored for a student, in one transaction. No-op if there is nothing."""
    with _connection() as conn:
        for table, column in _STUDENT_DATA_TABLES:
            conn.execute(f"DELETE FROM {table} WHERE {column} = %s", (firebase_uid,))


# ---------------------------------------------------------------------------
# Career preferences
# ---------------------------------------------------------------------------

_PREFERENCE_COLUMNS = (
    "career_tracks", "preferred_role_types", "preferred_locations", "work_modes", "include_above_level",
    "remote_preference",
    "industries_of_interest", "technologies_to_use", "technologies_to_learn",
    "research_vs_industry", "startup_vs_large_company", "career_goals", "other_preferences",
)


def save_career_preferences(firebase_uid: str, prefs: CareerPreferences) -> None:
    """Upsert career preferences keyed by Firebase UID."""
    values = prefs.model_dump()
    values["career_tracks"] = Jsonb([ct.model_dump() for ct in prefs.career_tracks])
    cols = ", ".join(_PREFERENCE_COLUMNS)
    placeholders = ", ".join(f"%({c})s" for c in _PREFERENCE_COLUMNS)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in _PREFERENCE_COLUMNS)
    with _connection() as conn:
        conn.execute(
            f"""
            INSERT INTO career_preferences (firebase_uid, {cols})
            VALUES (%(firebase_uid)s, {placeholders})
            ON CONFLICT (firebase_uid) DO UPDATE SET {updates}, updated_at = now()
            """,
            {"firebase_uid": firebase_uid, **{c: values[c] for c in _PREFERENCE_COLUMNS}},
        )


def get_career_preferences(firebase_uid: str) -> Optional[CareerPreferences]:
    """Return career preferences for a Firebase UID, or ``None`` if there are none."""
    with _connection() as conn:
        row = conn.execute(
            f"SELECT {', '.join(_PREFERENCE_COLUMNS)} FROM career_preferences WHERE firebase_uid = %s",
            (firebase_uid,),
        ).fetchone()
    if not row:
        return None
    row["career_tracks"] = _parse_career_tracks(row["career_tracks"])
    return CareerPreferences(**row)


# ---------------------------------------------------------------------------
# Opportunities
# ---------------------------------------------------------------------------

_OPPORTUNITY_COLUMNS = (
    "id", "title", "organization", "opportunity_type", "description", "source_url",
    "source_name", "source_age", "active", "first_seen_at", "last_seen_at",
    "skills", "interests", "eligibility", "majors", "class_years",
    "school_restrictions", "eligibility_notes", "degree_levels",
    "work_authorization_requirements", "career_tracks", "level", "location", "remote_status",
    "time_commitment", "compensation", "deadline", "apply_url", "contact_name",
    "contact_email",
)
_OPP_SELECT_COLS = ", ".join(f"o.{c}" for c in _OPPORTUNITY_COLUMNS)

# On re-ingestion, keep when we first saw a listing and when the row was created.
_OPP_UPDATE_COLUMNS = tuple(c for c in _OPPORTUNITY_COLUMNS if c not in ("id", "first_seen_at"))

_UPSERT_OPPORTUNITY_SQL = f"""
INSERT INTO opportunities ({", ".join(_OPPORTUNITY_COLUMNS)})
VALUES ({", ".join(f"%({c})s" for c in _OPPORTUNITY_COLUMNS)})
ON CONFLICT (id) DO UPDATE SET
    {", ".join(f"{c} = EXCLUDED.{c}" for c in _OPP_UPDATE_COLUMNS)},
    updated_at = now()
"""


def _parse_career_tracks(val: Any) -> list[CareerTrackAffinity]:
    """Parse stored career tracks (list of dicts, or bare track names) leniently."""
    if not isinstance(val, list):
        return []
    tracks: list[CareerTrackAffinity] = []
    for item in val:
        try:
            if isinstance(item, dict):
                tracks.append(CareerTrackAffinity(**item))
            elif isinstance(item, str):
                tracks.append(CareerTrackAffinity(track=item, weight=0.5))
        except Exception as exc:
            logger.warning("Skipping invalid career track %r: %s", item, exc)
    return tracks


def _opportunity_params(opportunity: Opportunity) -> dict[str, Any]:
    params = opportunity.model_dump()
    params["career_tracks"] = Jsonb([ct.model_dump() for ct in opportunity.career_tracks])
    return {c: params[c] for c in _OPPORTUNITY_COLUMNS}


def _row_to_opportunity(row: dict[str, Any]) -> Opportunity:
    data = dict(row)
    data["career_tracks"] = _parse_career_tracks(data.get("career_tracks"))
    # Model defaults apply where the column is NULL (e.g. rows written before a field existed).
    return Opportunity(**{k: v for k, v in data.items() if v is not None})


def _rows_to_opportunities(rows: list[dict[str, Any]]) -> list[Opportunity]:
    opportunities: list[Opportunity] = []
    for row in rows:
        try:
            opportunities.append(_row_to_opportunity(row))
        except Exception as exc:
            logger.warning("Skipping unparseable opportunity row %r: %s", row.get("id"), exc)
    return opportunities


def save_opportunity(opportunity: Opportunity) -> None:
    """Upsert one opportunity keyed by ``opportunity.id``."""
    save_opportunities([opportunity])


def save_opportunities(opportunities: list[Opportunity]) -> None:
    """Upsert opportunities in a single transaction."""
    if not opportunities:
        return
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                _UPSERT_OPPORTUNITY_SQL, [_opportunity_params(o) for o in opportunities]
            )


def upsert_opportunities(opportunities: list[Opportunity]) -> None:
    """Alias for ``save_opportunities``."""
    save_opportunities(opportunities)


def get_opportunity(opportunity_id: str) -> Optional[Opportunity]:
    """Return one opportunity by ID, or ``None``."""
    with _connection() as conn:
        row = conn.execute(
            f"SELECT {_OPP_SELECT_COLS} FROM opportunities o WHERE o.id = %s",
            (opportunity_id,),
        ).fetchone()
    return _row_to_opportunity(row) if row else None


def get_opportunities_by_ids(opportunity_ids: list[str]) -> dict[str, Opportunity]:
    """Return the stored opportunities among ``opportunity_ids``, keyed by ID (missing IDs are absent)."""
    if not opportunity_ids:
        return {}
    with _connection() as conn:
        rows = conn.execute(
            f"SELECT {_OPP_SELECT_COLS} FROM opportunities o WHERE o.id = ANY(%s)",
            (list(opportunity_ids),),
        ).fetchall()
    return {o.id: o for o in _rows_to_opportunities(rows)}


def list_opportunities(limit: int = 100) -> list[Opportunity]:
    """Return up to ``limit`` opportunities, newest first."""
    with _connection() as conn:
        rows = conn.execute(
            f"SELECT {_OPP_SELECT_COLS} FROM opportunities o ORDER BY o.created_at DESC LIMIT %s",
            (limit,),
        ).fetchall()
    return _rows_to_opportunities(rows)


def deactivate_missing_opportunities(source_name: str, seen_ids: list[str]) -> int:
    """Mark active listings from ``source_name`` whose IDs aren't in ``seen_ids`` inactive; returns how many.

    For a source that was fetched completely: anything it no longer lists has closed. Saving a listing again
    (``active=True``) reactivates it.
    """
    with _connection() as conn:
        cur = conn.execute(
            """
            UPDATE opportunities SET active = FALSE, updated_at = now()
            WHERE source_name = %s AND active AND NOT (id = ANY(%s))
            """,
            (source_name, list(seen_ids)),
        )
        return cur.rowcount


def get_active_opportunities(
    limit: int | None = None, exclude_ids: set[str] | list[str] | None = None
) -> list[Opportunity]:
    """Return active opportunities, newest first, leaving out ``exclude_ids``; all of them unless ``limit`` is set.

    The feed ranks every listing it gets, so it reads them all rather than an arbitrary subset.
    """
    with _connection() as conn:
        rows = conn.execute(
            f"""
            SELECT {_OPP_SELECT_COLS} FROM opportunities o
            WHERE o.active AND NOT (o.id = ANY(%s))
            ORDER BY o.first_seen_at DESC NULLS LAST, o.id
            LIMIT %s
            """,
            (list(exclude_ids or []), limit),
        ).fetchall()
    return _rows_to_opportunities(rows)


# ---------------------------------------------------------------------------
# Swipes and saved opportunities
# ---------------------------------------------------------------------------


def save_swipe(student_id: str, opportunity_id: str, direction: str) -> None:
    """Record a swipe; swiping the same opportunity again overwrites the direction."""
    with _connection() as conn:
        conn.execute(
            """
            INSERT INTO swipes (student_id, opportunity_id, direction)
            VALUES (%s, %s, %s)
            ON CONFLICT (student_id, opportunity_id)
            DO UPDATE SET direction = EXCLUDED.direction, created_at = now()
            """,
            (student_id, opportunity_id, direction),
        )


def get_swiped_opportunity_ids(student_id: str) -> set[str]:
    """IDs of every opportunity the student has swiped (either direction)."""
    with _connection() as conn:
        rows = conn.execute(
            "SELECT opportunity_id FROM swipes WHERE student_id = %s", (student_id,)
        ).fetchall()
    return {r["opportunity_id"] for r in rows}


def save_saved_opportunity(student_id: str, opportunity_id: str) -> None:
    """Save an opportunity for a student (idempotent)."""
    with _connection() as conn:
        conn.execute(
            """
            INSERT INTO saved_opportunities (student_id, opportunity_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (student_id, opportunity_id),
        )


def remove_saved_opportunity(student_id: str, opportunity_id: str) -> None:
    """Remove a saved opportunity and any application to it (no-op if neither exists).

    Removing a match means the student isn't pursuing it, so its application goes too.
    """
    with _connection() as conn:
        for table in ("applications", "saved_opportunities"):
            conn.execute(
                f"DELETE FROM {table} WHERE student_id = %s AND opportunity_id = %s",
                (student_id, opportunity_id),
            )


def get_saved_opportunities(student_id: str) -> list[Opportunity]:
    """Return a student's saved opportunities, most recently saved first."""
    with _connection() as conn:
        rows = conn.execute(
            f"""
            SELECT {_OPP_SELECT_COLS}
            FROM opportunities o
            JOIN saved_opportunities s ON o.id = s.opportunity_id
            WHERE s.student_id = %s
            ORDER BY s.created_at DESC
            """,
            (student_id,),
        ).fetchall()
    return _rows_to_opportunities(rows)


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------


def record_application(student_id: str, opportunity_id: str) -> Application:
    """Record that the student applied, and keep the opportunity saved (it's one of their matches).

    Idempotent: applying again keeps the first ``applied_at`` and any later status.
    """
    with _connection() as conn:
        conn.execute(
            """
            INSERT INTO saved_opportunities (student_id, opportunity_id)
            VALUES (%s, %s) ON CONFLICT DO NOTHING
            """,
            (student_id, opportunity_id),
        )
        conn.execute(
            """
            INSERT INTO applications (student_id, opportunity_id)
            VALUES (%s, %s) ON CONFLICT DO NOTHING
            """,
            (student_id, opportunity_id),
        )
        row = conn.execute(
            """
            SELECT opportunity_id, status, applied_at FROM applications
            WHERE student_id = %s AND opportunity_id = %s
            """,
            (student_id, opportunity_id),
        ).fetchone()
    return Application(**row)


def get_applications(student_id: str) -> list[Application]:
    """The student's applications, most recent first."""
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT opportunity_id, status, applied_at FROM applications
            WHERE student_id = %s ORDER BY applied_at DESC
            """,
            (student_id,),
        ).fetchall()
    return [Application(**r) for r in rows]


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------


def get_opportunity_embedding_hashes(opportunity_ids: list[str], model: str) -> dict[str, str]:
    """Return ``{id: embedding_hash}`` for listings that already have an embedding from ``model``."""
    if not opportunity_ids:
        return {}
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT id, embedding_hash FROM opportunities
            WHERE id = ANY(%s) AND embedding IS NOT NULL AND embedding_model = %s
            """,
            (list(opportunity_ids), model),
        ).fetchall()
    return {r["id"]: r["embedding_hash"] for r in rows}


def save_opportunity_embeddings(
    embeddings: list[tuple[str, list[float], str]], model: str
) -> None:
    """Store ``(id, vector, text_hash)`` embeddings for existing listings."""
    if not embeddings:
        return
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                UPDATE opportunities
                SET embedding = %s, embedding_model = %s, embedding_hash = %s, embedded_at = now()
                WHERE id = %s
                """,
                [(vector, model, text_hash, opp_id) for opp_id, vector, text_hash in embeddings],
            )


def get_opportunity_embeddings_version(model: str) -> tuple[int, Any]:
    """Return ``(count, latest embedded_at)`` of active listings embedded with ``model``.

    Changes whenever a listing is embedded, re-embedded or deactivated; used to refresh caches.
    """
    with _connection() as conn:
        row = conn.execute(
            """
            SELECT count(*) AS n, max(embedded_at) AS latest FROM opportunities
            WHERE active AND embedding IS NOT NULL AND embedding_model = %s
            """,
            (model,),
        ).fetchone()
    return row["n"], row["latest"]


def get_active_opportunity_embeddings(model: str) -> list[tuple[str, list[float]]]:
    """Return ``(id, vector)`` for every active listing embedded with ``model``."""
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT id, embedding FROM opportunities
            WHERE active AND embedding IS NOT NULL AND embedding_model = %s
            """,
            (model,),
        ).fetchall()
    return [(r["id"], r["embedding"]) for r in rows]


def get_student_embedding(firebase_uid: str, model: str) -> Optional[tuple[list[float], str]]:
    """Return ``(vector, text_hash)`` for the student's profile embedding from ``model``, or ``None``."""
    with _connection() as conn:
        row = conn.execute(
            """
            SELECT embedding, embedding_hash FROM student_profiles
            WHERE firebase_uid = %s AND embedding IS NOT NULL AND embedding_model = %s
            """,
            (firebase_uid, model),
        ).fetchone()
    return (row["embedding"], row["embedding_hash"]) if row else None


def save_student_embedding(
    firebase_uid: str, vector: list[float], model: str, text_hash: str
) -> None:
    """Store the student's profile embedding (no-op if the profile doesn't exist)."""
    with _connection() as conn:
        conn.execute(
            """
            UPDATE student_profiles
            SET embedding = %s, embedding_model = %s, embedding_hash = %s, embedded_at = now()
            WHERE firebase_uid = %s
            """,
            (vector, model, text_hash, firebase_uid),
        )
