"""Tests for the memory rules: what is new, what is remembered, what is forgotten."""

from datetime import date

from radar.models import Job

from radar.memory import (
    FORGET_AFTER_MISSING_RUNS,
    empty_boards_with_memory,
    newly_failing,
    remember,
    select_new,
    update_sightings,
)
from radar.models import Company
from radar.models import AnnouncedJob
from tests.conftest import make_job

TODAY = date(2026, 12, 30)


def remembered_from(*jobs) -> dict[str, AnnouncedJob]:
    return remember({}, jobs, announced_on=TODAY)


def test_remembered_jobs_are_not_new() -> None:
    old, fresh = make_job("Junior A"), make_job("Junior B")

    assert select_new([old, fresh], remembered_from(old)) == [fresh]


def test_remember_records_what_a_person_needs_to_read_the_file() -> None:
    job = make_job("Junior A", company_name="Wiz")

    entry = remembered_from(job)[job.job_id]

    assert (entry.company_name, entry.title, entry.url, entry.announced_on) == (
        "Wiz",
        "Junior A",
        "https://example.com/job",
        TODAY,
    )


def test_remembering_again_keeps_the_first_announcement_day() -> None:
    job = make_job("Junior A")
    first = remember({}, [job], announced_on=date(2026, 12, 1))

    assert remember(first, [], announced_on=TODAY)[job.job_id].announced_on == date(2026, 12, 1)


EXAMPLE = Company(name="Example", ats="lever", token="example")
PREFIX = EXAMPLE.job_id_prefix


def board_job(title: str, number: int) -> "Job":
    return make_job(title, job_id=f"{PREFIX}{number}", company_name=EXAMPLE.name)


def run_missing(remembered: dict, runs: int) -> dict:
    for _ in range(runs):
        remembered = update_sightings(remembered, [], unread_prefixes=set())
    return remembered


def test_a_job_is_forgotten_only_after_several_runs_without_it() -> None:
    job = board_job("Junior A", 1)
    remembered = remembered_from(job)

    almost = run_missing(remembered, FORGET_AFTER_MISSING_RUNS - 1)
    assert almost[job.job_id].missing_runs == FORGET_AFTER_MISSING_RUNS - 1

    assert run_missing(almost, 1) == {}


def test_a_job_that_comes_back_starts_counting_again() -> None:
    job = board_job("Junior A", 1)
    missing_once = run_missing(remembered_from(job), 1)

    seen_again = update_sightings(missing_once, [job], unread_prefixes=set())

    assert seen_again[job.job_id].missing_runs == 0


def test_a_job_seen_every_run_does_not_change() -> None:
    job = board_job("Junior A", 1)
    remembered = remembered_from(job)

    assert update_sightings(remembered, [job], unread_prefixes=set()) == remembered


def test_jobs_of_an_unread_board_are_kept_as_they_are() -> None:
    job = board_job("Junior A", 1)
    remembered = remembered_from(job)

    assert update_sightings(remembered, [], unread_prefixes={PREFIX}) == remembered


def test_a_job_that_stops_matching_but_stays_open_is_kept() -> None:
    job = board_job("Junior A", 1)
    retitled = board_job("Senior A", 1)

    kept = update_sightings(remembered_from(job), [retitled], unread_prefixes=set())

    assert kept[job.job_id].missing_runs == 0


def test_an_empty_board_with_remembered_jobs_is_suspicious() -> None:
    other = Company(name="Other", ats="lever", token="other")
    remembered = remembered_from(board_job("Junior A", 1))

    assert empty_boards_with_memory([EXAMPLE, other], [], remembered) == [EXAMPLE]
    assert empty_boards_with_memory([EXAMPLE], [board_job("Senior B", 2)], remembered) == []


def test_only_boards_not_failing_before_are_reported() -> None:
    unread = {"Wiz": "HTTP 404", "Guardz": "HTTP 404"}

    assert newly_failing(unread, failing_before={"Guardz"}) == {"Wiz": "HTTP 404"}
