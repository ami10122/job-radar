"""Data models shared by every part of the pipeline.

Each source (Greenhouse, Lever, ...) returns jobs in its own JSON shape.
The sources translate that shape into the single `Job` model defined here,
so filtering and reporting never need to know where a job came from.
Models are frozen (immutable and hashable), so jobs can later go in sets.
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, HttpUrl


class Ats(StrEnum):
    """Applicant tracking systems that job-radar can read."""

    GREENHOUSE = "greenhouse"
    LEVER = "lever"


class Region(StrEnum):
    """Data region of a company's job board. Each region has its own API host."""

    US = "us"
    EU = "eu"


class Company(BaseModel):
    """One watched company, as listed in companies.yaml.

    Unknown keys are rejected, so a typo such as "regoin: eu" fails loudly
    instead of silently falling back to the default region.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    ats: Ats
    token: str
    """The company's ID in its ATS, as it appears in the board URL."""

    region: Region = Region.US

    @property
    def job_id_prefix(self) -> str:
        """The start of the job_id of every job on this board: "<ats>:<token>:"."""
        return f"{self.ats}:{self.token}:"

    il_roles: int | None = None
    """Note for readers: open roles in Israel when the entry was checked. Not used by code."""

    evidence: str | None = None
    """Note for readers: a fitting role that justified adding the company. Not used by code."""


class Job(BaseModel):
    """One open role, in the same shape whatever source it came from."""

    model_config = ConfigDict(frozen=True)

    job_id: str
    """Unique across all sources: Company.job_id_prefix + the job's id in its ATS.

    If a company's token in companies.yaml changes, the ids of all its jobs
    change too, so every open matching job of that company is announced again.
    """

    company_name: str
    title: str
    location: str
    """Location text exactly as the company wrote it, for example "Tel Aviv, Israel"."""

    country_code: str | None = None
    """ISO 3166 two-letter country code, when the source provides one (Lever does)."""

    department: str | None = None
    """Department or team name. Lever provides it; the Greenhouse list call does not."""

    url: HttpUrl
    """The public page of the job, where a candidate reads it and applies."""

    published_at: datetime | None = None
    """When the job went up, in UTC. Greenhouse: `first_published`. Lever: `createdAt`,
    which is when the posting was created and can be earlier than its publication.
    Use it for ordering and display only, never to decide what is new."""


class AnnouncedJob(BaseModel):
    """A job already sent to Telegram that was still open on its board at the last run.

    This is what job-radar remembers between runs (see radar/store.py): just
    enough to never announce the same job twice, plus a title and link so a
    person reading the file knows what each line is.
    """

    model_config = ConfigDict(frozen=True)

    job_id: str
    company_name: str
    """For a person reading the file. Which board a job belongs to is read from job_id."""

    announced_on: date
    """The day (UTC) Telegram accepted the message carrying this job."""

    title: str
    url: str

    missing_runs: int = 0
    """Runs in a row whose read of this job's board did not show it. The job is
    forgotten only after a few such runs (see radar/memory.py), because boards
    sometimes hide a posting for a day while it is edited."""
