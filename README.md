# job-radar

**מדריך מלא בעברית:** [docs/guide-he.md](docs/guide-he.md)

A personal tool that checks the careers pages of selected companies, finds open student and junior roles in Israel, and (from stage 2) sends a Telegram alert when a new one appears.

It reads only the public job-board APIs that applicant tracking systems publish for third-party use (Greenhouse and Lever). It does not scrape LinkedIn or job sites.

## Status

Stages 1 to 3 are done: once a day, GitHub Actions fetches every watched company's open jobs, keeps the entry-level roles located in Israel, and sends each new match to Telegram once. If a company's board cannot be read, a short notice says so.

## What it remembers

Two small text files in `data/`, committed by the daily run only when they change:

- `announced_jobs.csv`: the jobs already sent to Telegram that are still open, one line each (id, day announced, runs missing, company, title, link). A job is added once its message arrives. It is removed after its board was read 3 days in a row without it, since boards sometimes hide a posting for a day. A board that could not be read, or that suddenly lists no jobs at all, counts as unread: its jobs are kept, so nothing is sent twice.
- `failed_boards.txt`: the companies whose board could not be read in the last run, so the Telegram notice about a broken board goes out once, when it starts failing, and not every day.

A company reported as "the board answered with no jobs at all" usually means its token in `companies.yaml` changed: find the new one, or remove the company.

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
python -m radar.main             # sends the new matches and updates data/announced_jobs.csv
```

The first full run announces every matching job open right now; later runs announce only jobs not announced before.

Once the daily run is on, use only `--dry-run` on your own computer: a full local run changes the memory file, and your copy would then clash with the one the daily run commits.

Exit status: 0 success (even if some companies failed; they get a notice); 1 no company could be read; 2 a Telegram message was not sent (the rest goes out on the next run); 3 Telegram is not configured.

## Turn on the daily run

1. In the repository on GitHub: Settings → Secrets and variables → Actions → New repository secret. Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, with the same values as in your `.env`.
2. In the Actions tab, open "Daily job radar" and press "Run workflow" once, to check it works.

From then on it runs every day at 08:47 UTC (10:47 in Israel in winter, 11:47 in summer). GitHub can start a scheduled run some minutes late. If a run fails, GitHub emails you. A separate "Tests" workflow runs the tests on every push.

In a public repository, GitHub turns scheduled workflows off after 60 days without any commit. Quiet weeks with no new jobs and no code changes can reach that: if the alerts stop, check the Actions tab and turn the workflow back on.

```bash
python -m pytest
```

runs the tests. They use real API responses saved in `tests/fixtures`, so they need no network.

## How it works

| Module | Its one job |
| --- | --- |
| `companies.yaml` | The watched companies: name, ATS, board token, region |
| `radar/companies.py` | Load and validate that list |
| `radar/http_client.py` | The only network code: JSON over HTTP, with timeouts, and retries for job boards |
| `radar/sources/greenhouse.py`, `lever.py` | Turn one ATS's response into `Job` models |
| `radar/sources/parsing.py` | Shared parsing rules: skip a malformed job, reject a malformed response |
| `radar/models.py` | `Company` and `Job`, the shapes everything else uses |
| `radar/filters.py` | Is a job entry-level? Is it in Israel? |
| `radar/ranking.py` | Pick the matching jobs and sort them, newest first |
| `radar/memory.py` | The rules: what is new, what to remember, what to forget |
| `radar/store.py` | Read and write the memory file |
| `.github/workflows/run.yml` | The daily run on GitHub Actions |
| `.github/workflows/tests.yml` | The tests, on every push |
| `radar/report.py` | Format the console report and the alert text |
| `radar/notify.py` | Telegram: URLs, packing text into messages, sending one |
| `radar/announce.py` | Send the new matches, then a notice about failed boards |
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
