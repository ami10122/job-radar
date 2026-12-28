"""Tests for the profile filters: entry-level titles and locations in Israel."""

import pytest

from radar.filters import (
    ENTRY_LEVEL_TERMS,
    HEBREW_ENTRY_LEVEL_TERMS,
    HEBREW_ISRAEL_LOCATION_TERMS,
    ISRAEL_LOCATION_TERMS,
    SENIOR_TERMS,
    is_entry_level,
    is_in_israel,
    matches_profile,
)
from tests.conftest import make_job


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineering Student",
        "Software Engineering Students",
        "Junior Software Engineer",
        "Jr. Backend Developer",
        "Software Engineering Intern",
        "Interns - R&D",
        "Data Science Internship",
        "Graduate Software Engineer (Temp)",
        "Entry-Level QA Engineer",
        "Technical Product Associate",
        "NOC Engineer (Student)",
        "Junior Product Manager",
        "סטודנט/ית לפיתוח",
        "מפתח/ת ג׳וניור",
        "משרה לסטודנטים בפיתוח",
        "סטודנטיות להנדסת תוכנה",
        "מתמחים במחלקת דאטה",
        "Junior Lead Generation Specialist",
        "Staff Accountant Student",
    ],
)
def test_entry_level_titles_match(title: str) -> None:
    assert is_entry_level(make_job(title))


@pytest.mark.parametrize(
    "title",
    [
        "Senior Backend Engineer",
        "Internal Communications Specialist",
        "International Sales Manager",
        "Staff Engineer",
        "Associate Director, Product",
        "Senior Associate General Counsel",
        "Post-graduate Researcher",
        "Team Lead, Junior Program",
    ],
)
def test_other_titles_do_not_match(title: str) -> None:
    assert not is_entry_level(make_job(title))


@pytest.mark.parametrize(
    "location",
    [
        "Tel Aviv, Israel",
        "Herzliya",
        "Petah-Tikva",
        "Ra'anana",
        "Ra\u2019anana",
        "Netanya/Tel Aviv, Israel",
        "Remote - Israel",
        "תל אביב",
        "תל-אביב",
        "Lod",
        "Kiryat Gat",
        "Beersheva",
    ],
)
def test_israeli_locations_match(location: str) -> None:
    assert is_in_israel(make_job("Junior Engineer", location=location))


@pytest.mark.parametrize("location", ["London, United Kingdom", "New York, NY", "Krakow", "Remote"])
def test_other_locations_do_not_match(location: str) -> None:
    assert not is_in_israel(make_job("Junior Engineer", location=location))


def test_country_code_alone_marks_israel() -> None:
    assert is_in_israel(make_job("Junior Engineer", location="Hybrid", country_code="IL"))


def test_profile_needs_both_level_and_location() -> None:
    assert matches_profile(make_job("Junior Engineer", location="Tel Aviv"))
    assert not matches_profile(make_job("Junior Engineer", location="London"))
    assert not matches_profile(make_job("Senior Engineer", location="Tel Aviv"))


@pytest.mark.parametrize("term", ENTRY_LEVEL_TERMS)
def test_every_entry_level_term_matches_itself(term: str) -> None:
    assert is_entry_level(make_job(f"Software {term} role"))


@pytest.mark.parametrize("term", HEBREW_ENTRY_LEVEL_TERMS)
def test_every_hebrew_entry_level_term_matches_itself(term: str) -> None:
    assert is_entry_level(make_job(f"משרת {term} בפיתוח"))


@pytest.mark.parametrize("term", HEBREW_ISRAEL_LOCATION_TERMS)
def test_every_hebrew_israel_term_matches_itself(term: str) -> None:
    assert is_in_israel(make_job("Junior Engineer", location=term))


@pytest.mark.parametrize("term", SENIOR_TERMS)
def test_every_senior_term_cancels_a_match(term: str) -> None:
    assert not is_entry_level(make_job(f"{term} junior engineer"))


@pytest.mark.parametrize("term", ISRAEL_LOCATION_TERMS)
def test_every_israel_term_matches_itself(term: str) -> None:
    assert is_in_israel(make_job("Junior Engineer", location=term))
