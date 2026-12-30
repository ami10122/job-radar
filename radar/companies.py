"""Loads the list of watched companies from companies.yaml."""

from pathlib import Path
from typing import Any

import yaml

from radar.models import Company

COMPANIES_KEY = "companies"
"""Top-level key in companies.yaml that holds the list of companies."""


class ConfigError(Exception):
    """companies.yaml is missing its list, or lists a company or a board twice."""


def load_companies(path: Path) -> list[Company]:
    """Read the YAML file at `path` and return its companies, in file order.

    Raises:
        FileNotFoundError: the file does not exist.
        ConfigError: the file has no company list, or repeats a company.
        pydantic.ValidationError: an entry has a missing, unknown or invalid field.
    """
    entries = _read_entries(path)
    companies = [Company.model_validate(entry) for entry in entries]
    _check_no_duplicates(companies)
    return companies


def _read_entries(path: Path) -> list[dict[str, Any]]:
    """Return the raw list under COMPANIES_KEY, or raise ConfigError."""
    with path.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    entries = config.get(COMPANIES_KEY) if isinstance(config, dict) else None
    if not isinstance(entries, list):
        raise ConfigError(f"{path} has no '{COMPANIES_KEY}' list")
    return entries


def _check_no_duplicates(companies: list[Company]) -> None:
    """Raise ConfigError if two entries share a name or a board.

    Names must be unique because the report keys failures by company name.
    A board is its ATS and token, whatever the region: job ids do not hold
    the region (Company.job_id_prefix), so the same token in two regions
    would mix up two boards' jobs.
    """
    seen_names: set[str] = set()
    seen_boards: set[str] = set()
    for company in companies:
        board = company.job_id_prefix
        if company.name in seen_names:
            raise ConfigError(f"the name {company.name} is listed twice")
        if board in seen_boards:
            raise ConfigError(f"{company.name} ({company.ats}:{company.token}) is listed twice")
        seen_names.add(company.name)
        seen_boards.add(board)
