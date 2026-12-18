"""Idempotent SQL migration runner for Supabase PostgreSQL migrations."""

from pathlib import Path
import psycopg

from backend.core.config import settings


def _psycopg_dsn(url: str) -> str:
    if url.startswith("postgresql+psycopg://"):
        return "postgresql://" + url.removeprefix("postgresql+psycopg://")
    if url.startswith("postgres://"):
        return "postgresql://" + url.removeprefix("postgres://")
    return url


def run_migrations(migrations_dir: Path = Path("supabase/migrations")) -> list[str]:
    dsn = _psycopg_dsn(settings.database_url)
    if not dsn.startswith("postgresql://"):
        raise RuntimeError(
            "DATABASE_URL must be a PostgreSQL/Supabase connection string to run SQL migrations."
        )

    files = sorted(migrations_dir.glob("*.sql"))
    applied: list[str] = []

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename VARCHAR(255) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            conn.commit()

            cur.execute("SELECT filename FROM schema_migrations;")
            already_applied = {row[0] for row in cur.fetchall()}

            for f in files:
                if f.name in already_applied:
                    continue
                sql = f.read_text(encoding="utf-8")
                cur.execute(sql)
                cur.execute(
                    "INSERT INTO schema_migrations (filename) VALUES (%s);",
                    (f.name,),
                )
                conn.commit()
                applied.append(f.name)

    return applied


if __name__ == "__main__":
    migrated = run_migrations()
    print(f"Applied migrations: {migrated or 'none (already up to date)'}")
