"""Tests for the pipeline: loading companies, surviving failures, ordering, reporting."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from radar import main
from radar.companies import ConfigError, load_companies
from radar.http_client import HttpError
from radar.models import Company, Job
from radar.ranking import select_matches
from radar.report import format_date
from radar.sources.parsing import ParseError
from tests.conftest import make_job

NO_DELAY = 0


def write_config(tmp_path: Path, text: str) -> Path:
    """Write `text` to a companies.yaml in `tmp_path` and return its path."""
    config = tmp_path / "companies.yaml"
    config.write_text(text, encoding="utf-8")
    return config


def test_loads_real_companies_file() -> None:
    assert load_companies(main.COMPANIES_FILE), "companies.yaml should list at least one company"


def test_loader_accepts_note_fields(tmp_path: Path) -> None:
    config = write_config(
        tmp_path,
        "companies:\n  - name: Example\n    ats: lever\n    token: example\n"
        '    il_roles: 3\n    evidence: "Junior role"\n',
    )

    assert load_companies(config)[0].token == "example"


def test_loader_rejects_a_misspelled_key(tmp_path: Path) -> None:
    config = write_config(
        tmp_path, "companies:\n  - name: Example\n    ats: lever\n    token: example\n    regoin: eu\n"
    )

    with pytest.raises(ValidationError):
        load_companies(config)


def test_loader_rejects_the_same_board_twice(tmp_path: Path) -> None:
    entry = "  - name: Example\n    ats: lever\n    token: example\n"
    config = write_config(tmp_path, "companies:\n" + entry + entry)

    with pytest.raises(ConfigError, match="listed twice"):
        load_companies(config)


def test_loader_rejects_the_same_name_twice(tmp_path: Path) -> None:
    config = write_config(
        tmp_path,
        "companies:\n  - name: Example\n    ats: lever\n    token: one\n"
        "  - name: Example\n    ats: lever\n    token: two\n",
    )

    with pytest.raises(ConfigError, match="name Example"):
        load_companies(config)


def test_loader_rejects_the_same_token_in_two_regions(tmp_path: Path) -> None:
    config = write_config(
        tmp_path,
        "companies:\n  - name: One\n    ats: lever\n    token: same\n"
        "  - name: Two\n    ats: lever\n    token: same\n    region: eu\n",
    )

    with pytest.raises(ConfigError, match="listed twice"):
        load_companies(config)


def test_loader_rejects_a_file_without_a_list(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_companies(write_config(tmp_path, ""))


def test_failing_companies_do_not_stop_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    working = Company(name="Works", ats="lever", token="works")
    unreachable = Company(name="Unreachable", ats="lever", token="unreachable")
    changed = Company(name="Changed", ats="lever", token="changed")
    working_job = make_job("Junior Engineer")
    errors = {"unreachable": HttpError("HTTP 404"), "changed": ParseError("expected a list")}

    def fake_fetch(company: Company) -> list[Job]:
        if company.token in errors:
            raise errors[company.token]
        return [working_job]

    monkeypatch.setattr(main, "fetch_jobs", fake_fetch)

    result = main.fetch_all([unreachable, working, changed], NO_DELAY)

    assert result.jobs == [working_job]
    assert result.failures == {"Unreachable": "HTTP 404", "Changed": "expected a list"}
    assert not main.all_failed([unreachable, working, changed], result)


def test_all_failed_when_no_company_could_be_read() -> None:
    company = Company(name="Only", ats="lever", token="only")
    result = main.FetchResult(failures={"Only": "HTTP 500"})

    assert main.all_failed([company], result)


def test_matches_are_newest_first_with_undated_last() -> None:
    older = make_job("Junior A", published_at=datetime(2026, 1, 1, tzinfo=UTC))
    newer = make_job("Junior B", published_at=datetime(2026, 6, 1, tzinfo=UTC))
    undated = make_job("Junior C")
    not_matching = make_job("Senior D", published_at=datetime(2026, 12, 1, tzinfo=UTC))

    assert select_matches([undated, older, not_matching, newer]) == [newer, older, undated]


def test_dates_are_shown_in_israel_time() -> None:
    # Israel is UTC+2 on 2026-10-28 (summer time ended on Oct 25), so 23:30 UTC is 01:30 on Oct 29.
    late_evening_utc = make_job("Junior A", published_at=datetime(2026, 10, 28, 23, 30, tzinfo=UTC))

    assert format_date(late_evening_utc) == "2026-10-29"
