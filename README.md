# job-radar

A personal tool that checks the careers pages of selected companies, finds open student and junior roles in Israel, and (from stage 2) sends a Telegram alert when a new one appears.

It reads only the public job-board APIs that applicant tracking systems publish for third-party use (Greenhouse and Lever). It does not scrape LinkedIn or job sites.

## Status

Stage 1 is done: the tool fetches every watched company's open jobs, keeps the entry-level roles located in Israel, and prints them. Remembering what was already seen, Telegram alerts and scheduled runs come in stages 2 and 3.

## Run it

```bash
pip install -r requirements.txt
python -m radar.main
```

It prints the matching jobs, newest first, then any company that could not be read. It exits with status 1 if no company could be read at all.

```bash
python -m pytest
```

runs the tests. They use real API responses saved in `tests/fixtures`, so they need no network.

## How it works

| Module | Its one job |
| --- | --- |
| `companies.yaml` | The watched companies: name, ATS, board token, region |
| `radar/companies.py` | Load and validate that list |
| `radar/http_client.py` | The only network code: GET JSON with timeouts and retries |
| `radar/sources/greenhouse.py`, `lever.py` | Turn one ATS's response into `Job` models |
| `radar/sources/parsing.py` | Shared parsing rules: skip a malformed job, reject a malformed response |
| `radar/models.py` | `Company` and `Job`, the shapes everything else uses |
| `radar/filters.py` | Is a job entry-level? Is it in Israel? |
| `radar/ranking.py` | Pick the matching jobs and sort them, newest first |
| `radar/report.py` | Format the results as text |
| `radar/main.py` | Wire the steps together |

Filtering looks at the job title and location only. A role that asks for one year of experience in its description, but has no "junior" or "student" in its title, is not found yet; reading descriptions is planned for a later stage.

## Data sources

- Greenhouse Job Board API: `https://boards-api.greenhouse.io/v1/boards/{token}/jobs` (EU boards: `boards-api.eu.greenhouse.io`)
- Lever Postings API: `https://api.lever.co/v0/postings/{token}?mode=json` (EU boards: `api.eu.lever.co`)

## Configuration

Copy `.env.example` to `.env` and fill in the Telegram bot token and chat ID (needed from stage 2). `.env` is ignored by git. In GitHub Actions the same values are stored as repository secrets.
