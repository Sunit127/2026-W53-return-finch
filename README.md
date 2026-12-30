# Return Finch

A private return desk for shoppers with deadlines across different stores. Enter the last eligible date from the merchant, see what is due first, save drop-off instructions, record a handoff and compare the actual credit with the amount expected. A shorter refund stays visible as a shortfall. Edit a record to correct any step.

## Start locally

Install Python 3.12–3.14. Extract the ZIP, open a terminal in the folder containing app.py and run these commands on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

On Windows PowerShell use `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1` for the first two lines. Open the full private link printed by the server. Ctrl+C stops it. Data survives restarts. To try the examples separately, run `DB_PATH=data/demo.sqlite python app.py` on macOS/Linux and choose **Try 5 sample returns** on the empty list. Delete examples individually or restart with your normal database.

## Build and verify

There is no bundler. Flask serves the files in static directly. In the activated environment run

```sh
python -m compileall -q app.py test_app.py
ruff check .
python -m unittest -v
node --check static/app.js
```

Node is optional for the syntax check. Smoke test against a fresh database by creating a $31.90 item, marking it returned, logging $29 received and refreshing. Expect a $2.90 shortfall. Delete the entry and confirm the empty state.

## Configuration and internals

Set environment variables in the shell before launch. See .env.example for defaults. No dotenv loader. PORT selects the local port, DB_PATH selects a writable file and APP_TOKEN optionally supplies a persistent high-entropy URL-safe secret (32–128 characters). The default rotates at startup.

Waitress runs Flask, which applies 001.sql on first use using SQLite user_version. GET /health probes storage. GET and POST /api/returns list and add. PUT and DELETE /api/returns/{id} replace or remove. POST /api/sample requires an empty list. POST and PUT take JSON. Each mutation returns a fresh snapshot with integer-cent totals. A null sent date means still due. A returned item with null received is pending. A numeric credit closes the record. The browser calculates urgency in local calendar days. The API allows 180 requests per minute per process and 8 KiB per body.

## Limits

One USD workspace. Enter the expected net amount after known fees. The credit is a single cumulative value capped at that amount. Update it if another installment arrives. Deadline accuracy depends on your entries and device clock. Check for deadlines when you open the app. There is no background notification, retailer access or payment processing. Avoid account numbers and sensitive receipt details.

## Privacy and threat model

One trusted operator, one local workspace. The process listens only on 127.0.0.1. The private link carries a random bearer token in its fragment. The page moves it to tab session storage, clears the fragment and authenticates API calls by header. Reopen the latest terminal link after a restart. Protect terminal output, browser history and clipboard. Anyone with the link and access to the machine can read or change every record. Close the tab and stop the server to end access.

Host checks, same-origin requests, no cross-origin grants, a restrictive content security policy, text escaping, bounded inputs, throttling and parameterized SQL reduce exposure to hostile websites, injection and accidental overload. Logs record request metadata. SQLite is plaintext. Use a private OS account and encrypted disk, keep the database out of the source tree or in the ignored data folder, and back up with the process stopped. A compromised device, malicious extensions and users with filesystem access are outside this model. Work in one tab to avoid stale edits.

## Operating beyond a laptop

For managed use, first replace the startup link with expiring authenticated sessions, enforce workspace ownership on every query, add version checks, terminate TLS at a trusted proxy with strict origin and CSRF controls, and move secrets into a secret manager. Run under a restricted service account. Test restores and migration rollback, set retention limits and monitor error rates without request bodies. Review dependencies before each release.
