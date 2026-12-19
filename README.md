# Daywell calorie tracker

A Flask app with account signup/login, a personal food library, meal diary, daily calorie and nutrient totals, a seven-day trend, water logging, recipes, personal targets, and JSON export. Data is scoped to the signed-in account and stored in SQLite locally or PostgreSQL when hosted.

## Run locally

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
SECRET_KEY="replace-with-a-long-random-value" python app.py
```

Then open http://127.0.0.1:5000. The SQLite database is created as `calories.sqlite3` beside `app.py`. Set `CALORIE_DB` to choose another path. Local development defaults to SQLite; setting `DATABASE_URL` switches the app to PostgreSQL. Use `SECRET_KEY` in any shared or hosted deployment; the fallback key is for local development only.

## Deploy to Vercel

Vercel detects the Flask application in `app.py`. Import the Daywell GitHub repository into Vercel and set the project root to the directory containing `app.py` and `requirements.txt`. Do not set the root to an `outputs` directory. Static files are in `public/`, which Vercel serves as assets.

Before deploying for real users, connect a hosted PostgreSQL database and add its connection string as `DATABASE_URL` in Vercel's project environment variables. Add a long, random `SECRET_KEY` there too, then deploy. Vercel's function filesystem is not persistent, so the local SQLite database must not be used for hosted user data. The hosted database starts empty; the local `calories.sqlite3` file is not copied or uploaded. Deployments without `DATABASE_URL` show a setup error instead of storing data in a temporary SQLite file.

Food photo analysis works when Daywell runs locally beside Ollama. It is not available from the Vercel deployment because the hosted function cannot connect to Ollama on your Mac. A public photo estimator needs a model endpoint reachable by Vercel or a browser-based model.

## Food photo estimates

The dashboard can take or upload a JPEG, PNG, or WebP photo, estimate visible foods and portions with a local vision model, let the user edit the estimates, and then add each item to the diary. The photo is analyzed by Ollama running on the same computer; Daywell does not save it or send it to a cloud AI service. The user must consent before analysis. Estimates are approximate and should be reviewed before saving.

To enable photo analysis, install Ollama and download the free `gemma3:4b` vision model (about 3.4 GB):

```sh
ollama pull gemma3:4b
```

Open the Ollama app so its local service is running, then start Daywell. The app uses `gemma3:4b` by default; set `OLLAMA_VISION_MODEL` if you have a different local vision model installed. This avoids API usage charges, but requires local disk space and model-capable memory. Photo analysis works when Flask and Ollama run on the same computer; it will not work from a Vercel deployment that cannot reach your Ollama service. `OLLAMA_BASE_URL` can point to a model API reachable by the server.

## Storage and integrations

SQLite makes this version persistent and easy to run locally. A hosted instance can use a managed PostgreSQL database; hosting Flask on a web service is the simplest path. Firebase is also possible, but it would need a deliberate migration to Firebase Auth and Firestore rather than mixing both data models. `/api/summary` and `/api/foods` provide authenticated JSON reads. Samsung Health and other health platforms are not connected yet; their data access requires an authorized platform connector and credentials. Food photos are analyzed locally through Ollama after consent; no external health-platform data is collected.

## Included workflows

- Signup/signin with Werkzeug password hashing and per-account records.
- Add and remove saved foods; logged diary entries retain their nutrition snapshot if a saved food is removed.
- Add and remove meal entries, with totals reflected on the dashboard and weekly trend.
- Log water, save recipes, update goals and preferences, and export account data as JSON.
- CSRF checks on every form submission and ownership checks on record mutations.

The app intentionally uses Python/Flask, HTML, CSS, JSON, and SQL. C/C++ and Java are not needed for the current browser-based app; they may be useful later for a native client or hardware-specific integration.
