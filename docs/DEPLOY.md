# Putting it online

The current plan is a site only you can log in to, plus the public demo. A public launch also needs everything in
CLAUDE.md phase 6.

## What the host must provide

- **One** always-on server process for the backend. Tests run inside it, so never start a second one.
- A Postgres database with automatic backups.
- A disk that survives restarts, for price data (`DATA_DIR`).
- Static file hosting for the frontend, over HTTPS.
- One domain for both, for example `app.example.com` and `api.example.com`. The login cookie is `SameSite=Lax`,
  so it is not sent between unrelated domains.

## Backend settings

Set these in the host's settings screen. Never put them in git.

| Setting | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | From the host |
| `SESSION_SECRET` | A new one: `openssl rand -hex 32`. Changing it logs everyone out |
| `CORS_ORIGINS` | The website address, starting `https://` |
| `SIGNUPS` | Leave empty. Sign-ups are then closed |
| `PROXY_HOPS` | How many proxies the host puts in front of you, often 1. Check its documentation |
| `ANTHROPIC_API_KEY`, `E2B_API_KEY` | Use keys made for this server, so you can cancel them on their own |
| `DATA_DIR` | A folder on the persistent disk |
| `MARKET_DATA_SOURCE` | `synthetic` for the first deploy. See "Private use of real data" |
| `ERROR_WEBHOOK_URL` | Optional. A Slack or Discord webhook |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | The sending account and its app password. See "Emails" |
| `APP_URL` | The website address, starting `https://`. Used in email links |

The server refuses to start if the production settings are unsafe, and says which one.

Check `PROXY_HOPS` after deploying. Too low, and everyone shares one sign-up limit. Too high, and visitors can fake
their address.

## First deploy

```bash
pip install -r requirements.txt
alembic upgrade head
python -m backend.market_data synthetic ES MES NQ MNQ --start 2024-01-02 --end 2025-12-31
python -m backend.pipeline build-sandbox          # once per E2B account
uvicorn backend.api:app --host 0.0.0.0 --port 8000 --no-proxy-headers   # PROXY_HOPS alone reads addresses
```

Frontend, built with the backend's address:

```bash
cd frontend
npm ci
VITE_API_URL=https://api.example.com npm run build
```

Publish `frontend/dist`. Tell the host to serve `index.html` for any path it has no file for, or links such as
`/app/runs/3` won't open. In `frontend/index.html`, make `og:image` a full `https://` address.

## Make your account

In a shell on the server, after the first deploy:

```bash
python -m backend.users create you@example.com
```

It asks for the password twice without showing it, and the account is ready to use. Don't put the password in the
command: the command refuses it, because your shell keeps a history.

## Private use of real data

Your data licence covers your own use. The server only allows real data online with sign-ups closed and exactly
one account. It checks when it starts, before every test and before showing results, and refuses otherwise.

1. Deploy with `MARKET_DATA_SOURCE=synthetic` and make your account (above).
2. Copy the imported price files from your computer to the server's disk, over SSH. Copy only this folder, and never
   through git, a public link or a shared drive. Replace the address, and use the server's `DATA_DIR`:

   ```bash
   ssh you@server 'mkdir -p /var/data/bars'
   rsync -av data/bars/databento/ you@server:/var/data/bars/databento/
   ```

   If your host has no `rsync`, `scp -r data/bars/databento you@server:/var/data/bars/` does the same.
3. In the host's settings, set:

   | Setting | Value |
   |---|---|
   | `MARKET_DATA_SOURCE` | `databento` |
   | `PRIVATE_USE_DATA` | `true` |
   | `SIGNUPS` | `closed`, or leave empty |

   Leave `ALLOW_PUBLIC_MARKET_DATA` empty. It is only for a licence that lets you show data to other people.
4. Restart. If the server won't start, the message says which condition failed.

The server doesn't need your Databento key: download and import on your own computer.

Results from real data are stored in the database, so treat database backups as private too. Don't share
screenshots of real results, and don't add them to this repository. Keep the public demo on synthetic prices.

## Inviting other people (synthetic prices only)

With `MARKET_DATA_SOURCE=synthetic`, `SIGNUPS=waitlist` lets people sign up and wait for you:

```bash
python -m backend.users waiting
python -m backend.users approve name@example.com
python -m backend.users delete name@example.com    # for a removal request
```

`approve` and `delete` show the account and ask you to type `y`. Email addresses aren't confirmed, so approve only
addresses you're expecting, and check a removal request came from the address on the account.

## Emails

Only used with `SIGNUPS=waitlist`. People get one email when they join and one when you approve them. Deleting an account sends nothing.

1. In the Google account that will send, turn on 2-Step Verification.
2. Create an app password at https://myaccount.google.com/apppasswords.
3. Put the address and the password in `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`. Never put them in git or chat.
4. Check it works: `python -m backend.users test-email you@example.com`

Some hosts block outgoing mail ports. Run the test on the server too. This uses port 465.

## Limit what it can cost

1. Set a monthly spend limit in the Anthropic Console, and check E2B's limits. These work even if our code has a bug.
2. The app allows 5 tests per person and 30 in total per day (`RUNS_PER_DAY`, `RUNS_PER_DAY_TOTAL`).
3. To stop all new tests, set `NEW_TESTS_ENABLED=false` and restart. Saved tests stay readable.

## Know when it breaks

- Point an uptime monitor at `https://api.example.com/health`. It fails when the server or database is down.
- `ERROR_WEBHOOK_URL` receives the first line of a server error, at most once every five minutes. The full details
  are in the host's logs.

Restarting the server ends any test that is running. It is marked as failed and can be run again.

## Back up and restore

Turn on the host's daily database backups. Also keep your own copy before every update:

```bash
pg_dump --format=custom --file=backup-$(date +%F).dump "$DATABASE_URL"
```

The file holds email addresses, password hashes and strategies. Store it privately, never in git, and delete old
copies.

To prove a backup works, restore it into an **empty, new** database, never over the live one:

```bash
createdb restore_check
pg_restore --no-owner --dbname=restore_check backup-YYYY-MM-DD.dump
psql restore_check -c "select count(*) from users"
dropdb restore_check
```
