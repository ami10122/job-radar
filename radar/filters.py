"""Decides which jobs fit the profile: entry-level roles located in Israel.

Stage 1 looks at the title and location only. A role such as "Partner
Delivery Engineer" that asks for one year of experience in its description
will not match; reading descriptions comes in a later stage.

The goal is to miss as few real roles as possible, so when a rule could go
either way it leans toward showing an extra job rather than hiding one.

English terms are matched as whole words, so "intern" matches "Interns" but
not "internal". Hebrew terms are matched anywhere in a word, because Hebrew
attaches prefixes ("לסטודנטים") and plural endings ("סטודנטיות") to the word.
All text is normalized first (see _normalize), and every term below is
written in normalized form.
"""

import re

from radar.models import Job

ENTRY_LEVEL_TERMS = (
    "student",
    "junior",
    "jr",
    "intern",
    "internship",
    "entry level",
    "new grad",
    "graduate software",
    "graduate engineer",
    "graduate developer",
    "graduate program",
    "associate engineer",
    "associate developer",
    "associate software",
    "product associate",
)
"""English title words that mark a student, junior, intern or new-graduate role.

"associate" and "graduate" appear only in phrases: alone they also match
senior titles such as "Associate Director" or "Post-graduate Researcher".
"""

HEBREW_ENTRY_LEVEL_TERMS = (
    "סטודנט",
    "ג'וניור",
    "מתמח",
)
"""Hebrew word stems for the same roles. "סטודנט" also covers סטודנטית and
סטודנטים; "מתמח" covers מתמחה and מתמחים."""

SENIOR_TERMS = (
    "senior",
    "sr",
    "principal",
    "director",
    "vp",
    "head of",
    "team lead",
    "tech lead",
    "lead engineer",
    "lead developer",
)
"""Title words that cancel an entry-level match, as in "Team Lead, Junior Program".

Kept narrow on purpose: "manager" is left out, so "Junior Product Manager"
still matches; "lead" and "head" appear only in phrases, so "Junior Lead
Generation Specialist" still matches; "staff" is left out, so "Staff
Accountant Student" still matches.
"""

ISRAEL_COUNTRY_CODE = "IL"
"""Country code that sources with structured locations (Lever) use for Israel."""

ISRAEL_LOCATION_TERMS = (
    "israel",
    "tel aviv",
    "herzliya",
    "herzlia",
    "hertzliya",
    "petah tikva",
    "petach tikva",
    "petah tiqva",
    "petach tiqva",
    "ramat gan",
    "givatayim",
    "ra'anana",
    "raanana",
    "netanya",
    "haifa",
    "jerusalem",
    "beer sheva",
    "be'er sheva",
    "beersheva",
    "beersheba",
    "rehovot",
    "ness ziona",
    "yavne",
    "yokneam",
    "hod hasharon",
    "kfar saba",
    "kefar sava",
    "rosh haayin",
    "rosh ha'ayin",
    "or yehuda",
    "kiryat ono",
    "airport city",
    "caesarea",
    "modiin",
    "modi'in",
    "rishon lezion",
    "holon",
    "lod",
    "ashdod",
    "bnei brak",
    "kiryat gat",
    "migdal haemek",
    "nazareth",
)
"""English names that mark a location in Israel, for sources that give free text only."""

HEBREW_ISRAEL_LOCATION_TERMS = (
    "ישראל",
    "תל אביב",
    "הרצליה",
    "פתח תקווה",
    "רמת גן",
    "רעננה",
    "ירושלים",
    "חיפה",
)
"""Hebrew names that mark a location in Israel."""

APOSTROPHE_VARIANTS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u05f3": "'"})
"""Curly quotes and the Hebrew geresh, all turned into a plain apostrophe."""

WORD_JOINERS = re.compile(r"[-_]+")
"""Hyphens and underscores between words, as in "Petah-Tikva" or "entry-level"."""


def _normalize(text: str) -> str:
    """Lowercase `text`, unify apostrophes, and turn hyphens into spaces."""
    return WORD_JOINERS.sub(" ", text.translate(APOSTROPHE_VARIANTS).lower())


def _alternatives(terms: tuple[str, ...]) -> str:
    """Join `terms` into a regex alternation, each term escaped."""
    return "|".join(re.escape(term) for term in terms)


def _build_pattern(
    english_terms: tuple[str, ...],
    hebrew_terms: tuple[str, ...] = (),
    allow_plural: bool = False,
) -> re.Pattern[str]:
    """Build one regex: English terms as whole words, Hebrew terms anywhere.

    Args:
        allow_plural: also match an English term followed by "s", as in "Interns".
    """
    plural_suffix = "s?" if allow_plural else ""
    branches = [rf"\b(?:{_alternatives(english_terms)}){plural_suffix}\b"]
    if hebrew_terms:
        branches.append(f"(?:{_alternatives(hebrew_terms)})")
    return re.compile("|".join(branches))


_ENTRY_LEVEL_PATTERN = _build_pattern(
    ENTRY_LEVEL_TERMS, HEBREW_ENTRY_LEVEL_TERMS, allow_plural=True
)
_SENIOR_PATTERN = _build_pattern(SENIOR_TERMS)
_ISRAEL_LOCATION_PATTERN = _build_pattern(ISRAEL_LOCATION_TERMS, HEBREW_ISRAEL_LOCATION_TERMS)


def is_entry_level(job: Job) -> bool:
    """True if the title names a student, junior, intern or graduate role, and no senior one."""
    title = _normalize(job.title)
    return bool(_ENTRY_LEVEL_PATTERN.search(title)) and not _SENIOR_PATTERN.search(title)


def is_in_israel(job: Job) -> bool:
    """True if the job is located in Israel, by country code or by location text."""
    if job.country_code == ISRAEL_COUNTRY_CODE:
        return True
    return bool(_ISRAEL_LOCATION_PATTERN.search(_normalize(job.location)))


def matches_profile(job: Job) -> bool:
    """True if the job is an entry-level role in Israel."""
    return is_entry_level(job) and is_in_israel(job)
