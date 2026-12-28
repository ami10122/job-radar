# job-radar

A personal tool that checks the careers pages of selected companies a few times a day, finds new student and junior developer roles in Israel, and sends a Telegram alert within hours of posting.

It reads only the public job-board APIs that applicant tracking systems publish for third-party use (Greenhouse and Lever). It does not scrape LinkedIn or job sites.

## Status

Work in progress. The list of watched companies is in [`companies.yaml`](companies.yaml).

## Configuration

Copy `.env.example` to `.env` and fill in the Telegram bot token and chat ID. `.env` is ignored by git. In GitHub Actions the same values are stored as repository secrets.
