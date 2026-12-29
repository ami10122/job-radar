"""Where job-radar's files live, all relative to the repository root."""

from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
"""The folder that holds companies.yaml, .env and data/."""

COMPANIES_FILE = REPOSITORY_ROOT / "companies.yaml"
"""The watched-companies list."""

STORE_FILE = REPOSITORY_ROOT / "data" / "jobs.sqlite"
"""Every job seen so far. Ignored by git for local runs (see .gitignore)."""

ENV_FILE = REPOSITORY_ROOT / ".env"
"""The local secrets file. Missing is fine: then only real environment variables count."""
