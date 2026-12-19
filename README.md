# Daywell calorie tracker

A Flask app with account signup/login, a personal food library, meal diary, daily calorie and nutrient totals, a seven-day trend, water logging, recipes, personal targets, and JSON export. Data is scoped to the signed-in account and stored in SQLite locally or PostgreSQL when hosted.

## Run locally on macOS

You need Python 3 and, for food photo estimates, Ollama. Install Ollama from [ollama.com/download](https://ollama.com/download) if it is not already installed.

Open Terminal and go to the Daywell project folder. Create and activate a virtual environment, then install the dependencies:

```sh
cd "/Users/birendrasahu/Documents/Codex/2026-12-18/alri"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

`python -m pip` works even when the standalone `pip` command is not on your PATH. Run the setup commands again when needed; if `.venv` already exists, activating it and installing requirements is enough.

To enable local photo estimates, open the Ollama app and download the vision model once:

```sh
ollama pull gemma3:4b
```

Start Daywell from the project folder, with the virtual environment active:

```sh
SECRET_KEY="local-dev-key-change-before-sharing" python app.py
```

Keep this Terminal window and the Ollama app open while using Daywell. The Terminal should say it is running at `http://127.0.0.1:5000`. Open that address in Safari or Chrome **on the same Mac**. An embedded browser in Codex or another app may not be able to access your Mac's `127.0.0.1`; if the site cannot be reached, first check that the Flask server is still running in Terminal. Press Control+C in Terminal to stop Daywell.

Local runs use SQLite and create `calories.sqlite3` beside `app.py`. Set `CALORIE_DB` to choose another path. Do not set `DATABASE_URL` locally if you want to use the local SQLite database. The local fallback secret key is only suitable for local development; set a private, random `SECRET_KEY` for any shared deployment.

## Deploy to Vercel

Vercel runs the Flask app from `app.py`; `vercel.json` selects the Flask framework. Import the `rohan007445/Daywell` GitHub repository and leave **Root Directory** set to `.` (the repository root containing `app.py` and `requirements.txt`). Do not deploy the `outputs` folder. Static assets are under `public/static/` and served at `/static/`.

For persistent hosted accounts and diaries, use a hosted PostgreSQL database. To keep this college project within a no-cost budget, choose only a database provider's clearly marked free plan (for example, Neon Free if it is available to you); do not select a paid plan, trial, or paid add-on. Free plan terms and limits can change, so check the provider's current pricing before creating the database. PostgreSQL alone is sufficient; Daywell already has its own signup and login system.

1. Create a free PostgreSQL database and copy its connection string from the provider's **Connect** page. Keep it private.
2. In the Vercel project connected to `rohan007445/Daywell`, open **Settings → Environment Variables → Add Environment Variable**.
3. Add `DATABASE_URL` with the database connection string as its value. Select **Production**.
4. Generate a random session secret in Terminal with `python3 -c 'import secrets; print(secrets.token_hex(32))'`. Add the output as the `SECRET_KEY` environment variable, also for **Production**. Never put either secret in source code or commit it to GitHub.
5. Create a **new Git deployment** after saving the variables, so the deployment receives the latest settings. A new push to the connected `main` branch triggers one automatically.
6. When the deployment is **Ready**, open it and test signup and food logging. Daywell creates the PostgreSQL tables automatically. The hosted database starts empty; the local `calories.sqlite3` file is not uploaded or copied.

Vercel's function filesystem is not durable for user data, so do not use SQLite for hosted accounts. Without `DATABASE_URL` and `SECRET_KEY`, Daywell displays a setup error instead of silently using temporary hosted storage.

## Food photo estimates

The dashboard accepts JPEG, PNG, or WebP photos, estimates visible foods and portions with a local vision model, lets you edit the estimates, then adds them to the diary. The photo is analyzed by Ollama running on the same computer; Daywell does not save it or send it to a cloud AI service. The user must consent before analysis, and estimates are approximate.

Ollama uses `gemma3:4b` by default. Set `OLLAMA_VISION_MODEL` to use another local vision model. Photo estimation works when the Flask app and Ollama run on the same computer. It does not work on the Vercel site by default: Vercel cannot reach Ollama on your Mac. Making it public requires a model endpoint reachable by Vercel; never expose Ollama's unauthenticated local API directly to the internet. A secure proxy or authenticated tunnel and additional configuration would be needed. No paid AI API is used by the local setup.

## Food photo estimates

The dashboard can take or upload a JPEG, PNG, or WebP photo, estimate visible foods and portions with a local vision model, let the user edit the estimates, and then add each item to the diary. The photo is analyzed by Ollama running on the same computer; Daywell does not save it or send it to a cloud AI service. The user must consent before analysis. Estimates are approximate and should be reviewed before saving.

To enable photo analysis, install Ollama and download the free `gemma3:4b` vision model (about 3.4 GB):

```sh
ollama pull gemma3:4b
```

Open the Ollama app so its local service is running, then start Daywell. The app uses `gemma3:4b` by default; set `OLLAMA_VISION_MODEL` if you have a different local vision model installed. This avoids API usage charges, but requires local disk space and model-capable memory. Photo analysis works when Flask and Ollama run on the same computer; it will not work from a Vercel deployment that cannot reach your Ollama service. `OLLAMA_BASE_URL` can point to a model API reachable by the server.

## Storage and integrations

SQLite makes local setup simple; PostgreSQL is used for durable hosted data. Firebase is also possible, but it would need a deliberate migration to Firebase Auth and Firestore rather than mixing both data models. `/api/summary` and `/api/foods` provide authenticated JSON reads. Samsung Health and other health platforms are not connected yet; their data access requires an authorized platform connector and credentials. Food photos are analyzed locally through Ollama after consent; no external health-platform data is collected.

## Included workflows

- Signup/signin with Werkzeug password hashing and per-account records.
- Add and remove saved foods; logged diary entries retain their nutrition snapshot if a saved food is removed.
- Add and remove meal entries, with totals reflected on the dashboard and weekly trend.
- Log water, save recipes, update goals and preferences, and export account data as JSON.
- CSRF checks on every form submission and ownership checks on record mutations.

The app intentionally uses Python/Flask, HTML, CSS, JSON, and SQL. C/C++ and Java are not needed for the current browser-based app; they may be useful later for a native client or hardware-specific integration.
