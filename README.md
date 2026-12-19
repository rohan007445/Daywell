# Daywell calorie tracker

A self-hosted Flask app with account signup/login, a personal food library, meal diary, daily calorie and nutrient totals, a seven-day trend, water logging, recipes, personal targets, and JSON export. Data is persisted in SQLite and scoped to the signed-in account.

## Run locally

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
SECRET_KEY="replace-with-a-long-random-value" python app.py
```

Then open http://127.0.0.1:5000. The SQLite database is created as `calories.sqlite3` beside `app.py`. Set `CALORIE_DB` to choose another path. Use `SECRET_KEY` in any shared or hosted deployment; the fallback key is for local development only.

## Food photo estimates

The dashboard can take or upload a JPEG, PNG, or WebP photo, ask a vision model for visible foods and approximate portions, let the user edit the estimates, and then add each item to the diary. Before the image is sent, the user must consent to sending it to OpenAI. Daywell does not save the uploaded photo. Set `OPENAI_API_KEY` in the server environment to enable analysis; optionally set `OPENAI_VISION_MODEL` (defaults to `gpt-6.3-astra`). OpenAI API access and usage may require a separately configured API account. Estimates are approximate and should be reviewed before saving.

## Storage and integrations

SQLite makes this version persistent and easy to run locally. A hosted instance can use a managed PostgreSQL database; hosting Flask on a web service is the simplest path. Firebase is also possible, but it would need a deliberate migration to Firebase Auth and Firestore rather than mixing both data models. `/api/summary` and `/api/foods` provide authenticated JSON reads. Samsung Health and other health platforms are not connected yet; their data access requires an authorized platform connector and credentials. Food photos are only sent to OpenAI after the user checks the consent box; photo analysis requires `OPENAI_API_KEY` and no external health-platform data is collected.

## Included workflows

- Signup/signin with Werkzeug password hashing and per-account records.
- Add and remove saved foods; logged diary entries retain their nutrition snapshot if a saved food is removed.
- Add and remove meal entries, with totals reflected on the dashboard and weekly trend.
- Log water, save recipes, update goals and preferences, and export account data as JSON.
- CSRF checks on every form submission and ownership checks on record mutations.

The app intentionally uses Python/Flask, HTML, CSS, JSON, and SQL. C/C++ and Java are not needed for the current browser-based app; they may be useful later for a native client or hardware-specific integration.
