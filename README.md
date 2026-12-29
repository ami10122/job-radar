# job-radar

A personal tool that checks the careers pages of selected companies, finds open student and junior roles in Israel, and (from stage 2) sends a Telegram alert when a new one appears.

It reads only the public job-board APIs that applicant tracking systems publish for third-party use (Greenhouse and Lever). It does not scrape LinkedIn or job sites.

## Status

Stages 1 and 2 are done: the tool fetches every watched company's open jobs, keeps the entry-level roles located in Israel, remembers every job it has seen, and sends each new match to Telegram once. Scheduled runs on GitHub Actions come in stage 3.

## Set up the Telegram bot (once)

1. In Telegram, talk to [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the token it gives you.
2. Copy `.env.example` to `.env` and put the token after `TELEGRAM_BOT_TOKEN=`. `.env` is ignored by git; never paste the token anywhere else.
3. Open your new bot in Telegram and send it any message.
4. Run `python -m radar.telegram_chat_id`. It prints a `TELEGRAM_CHAT_ID=...` line: copy it into `.env`.
5. Run `python -m radar.telegram_chat_id --send-test`. A test message should arrive.

## Run it

```bash
pip install -r requirements.txt
python -m radar.main --dry-run   # look first: prints what would be sent, writes nothing
python -m radar.main             # saves every job to data/jobs.sqlite and sends the new matches
```

The first full run announces every matching job open right now; later runs announce only jobs not announced before.

Exit status: 0 success; 1 no company could be read; 2 the Telegram alert was not fully sent (the rest goes out on the next run); 3 Telegram is not configured.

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
| `radar/store.py` | Remember every job seen, and which were announced (SQLite) |
| `radar/report.py` | Format the console report and the alert text |
| `radar/notify.py` | Telegram: URLs, packing text into messages, sending one |
| `radar/announce.py` | Send the new matches and mark each one once delivered |
| `radar/settings.py` | Read the Telegram secrets from the environment |
| `radar/telegram_chat_id.py` | One-off helper to find the chat id and test the bot |
| `radar/main.py` | Wire the steps together |

Filtering looks at the job title and location only. A role that asks for one year of experience in its description, but has no "junior" or "student" in its title, is not found yet; reading descriptions is planned for a later stage.

## Data sources

- Greenhouse Job Board API: `https://boards-api.greenhouse.io/v1/boards/{token}/jobs` (EU boards: `boards-api.eu.greenhouse.io`)
- Lever Postings API: `https://api.lever.co/v0/postings/{token}?mode=json` (EU boards: `api.eu.lever.co`)
- Telegram Bot API: `sendMessage` and `getUpdates`, for alerts only

## Secrets

The bot token and chat ID live only in `.env` locally, and as repository secrets in GitHub Actions. The code never logs the token: errors are raised without the request URL, and a log filter removes it from the HTTP library's retry warnings.
