"""Where job-radar's files live, all relative to the repository root."""

from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
"""The folder that holds companies.yaml, .env and data/."""

COMPANIES_FILE = REPOSITORY_ROOT / "companies.yaml"
"""The watched-companies list."""

MEMORY_FILE = REPOSITORY_ROOT / "data" / "announced_jobs.csv"
"""The announced jobs that are still open (see radar/store.py). Kept in git:
the daily GitHub Actions run commits it whenever it changes."""

FAILED_BOARDS_FILE = REPOSITORY_ROOT / "data" / "failed_boards.txt"
"""Companies whose board failed in the last run (see radar/store.py). Kept in git too."""

ENV_FILE = REPOSITORY_ROOT / ".env"
"""The local secrets file. Missing is fine: then only real environment variables count."""
