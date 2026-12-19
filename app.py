import json
import os
import secrets
import sqlite3
import base64
import math
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for
from io import BytesIO
from werkzeug.security import check_password_hash, generate_password_hash

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # PostgreSQL support is installed in deployment requirements.
    psycopg = None
    dict_row = None

BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
VERCEL_WITHOUT_DATABASE = bool(os.environ.get("VERCEL")) and not DATABASE_URL
VERCEL_SETUP_ERRORS = []
if os.environ.get("VERCEL"):
    if not DATABASE_URL:
        VERCEL_SETUP_ERRORS.append("DATABASE_URL")
    if not os.environ.get("SECRET_KEY"):
        VERCEL_SETUP_ERRORS.append("SECRET_KEY")
DB_PATH = os.environ.get("CALORIE_DB", str(BASE_DIR / "calories.sqlite3"))
app = Flask(__name__, static_folder=str(BASE_DIR / "public" / "static"), static_url_path="/static")
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-this-before-deploying")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=8 * 1024 * 1024)


class PostgresCursor:
    """Small compatibility layer for the sqlite-style queries used in this app."""

    def __init__(self, cursor):
        self.cursor = cursor
        self._lastrowid = None

    def execute(self, query, params=()):
        sql = query.replace("?", "%s")
        if sql.lstrip().upper().startswith("INSERT") and " RETURNING " not in sql.upper():
            sql = sql.rstrip().rstrip(";") + " RETURNING id"
            self._lastrowid = "pending"
        self.cursor.execute(sql, params)
        return self

    @property
    def lastrowid(self):
        if self._lastrowid == "pending":
            row = self.cursor.fetchone()
            self._lastrowid = row["id"] if row else None
        return self._lastrowid

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()


class PostgresConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        return PostgresCursor(self.connection.cursor()).execute(query, params)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


def db():
    if "db" not in g:
        if DATABASE_URL:
            if psycopg is None:
                raise RuntimeError("PostgreSQL support is missing. Install the requirements from requirements.txt.")
            g.db = PostgresConnection(psycopg.connect(DATABASE_URL, row_factory=dict_row))
        else:
            g.db = sqlite3.connect(DB_PATH)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def init_db():
    if VERCEL_WITHOUT_DATABASE:
        return
    if DATABASE_URL:
        conn = PostgresConnection(psycopg.connect(DATABASE_URL, row_factory=dict_row))
        schema = """
        CREATE TABLE IF NOT EXISTS users (
          id BIGSERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
          display_name TEXT NOT NULL, calorie_goal INTEGER NOT NULL DEFAULT 2000,
          protein_goal INTEGER NOT NULL DEFAULT 100, water_goal INTEGER NOT NULL DEFAULT 8,
          preferences TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS foods (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name TEXT NOT NULL, serving TEXT NOT NULL DEFAULT '1 serving', calories INTEGER NOT NULL,
          protein DOUBLE PRECISION NOT NULL DEFAULT 0, carbs DOUBLE PRECISION NOT NULL DEFAULT 0,
          fat DOUBLE PRECISION NOT NULL DEFAULT 0, UNIQUE(user_id, name)
        );
        CREATE TABLE IF NOT EXISTS entries (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          food_id BIGINT REFERENCES foods(id) ON DELETE SET NULL, food_name TEXT NOT NULL,
          meal TEXT NOT NULL, servings DOUBLE PRECISION NOT NULL, calories INTEGER NOT NULL,
          protein DOUBLE PRECISION NOT NULL, carbs DOUBLE PRECISION NOT NULL, fat DOUBLE PRECISION NOT NULL,
          eaten_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS water (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          amount_ml INTEGER NOT NULL DEFAULT 250, drank_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS recipes (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name TEXT NOT NULL, ingredients TEXT NOT NULL DEFAULT '', instructions TEXT NOT NULL DEFAULT '',
          servings INTEGER NOT NULL DEFAULT 1, calories INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS entries_user_date ON entries(user_id, eaten_at);
        CREATE INDEX IF NOT EXISTS water_user_date ON water(user_id, drank_at);
        """
        for statement in schema.split(";"):
            if statement.strip():
                conn.connection.execute(statement)
        conn.commit()
        conn.close()
        return
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
    PRAGMA foreign_keys = ON;
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
      display_name TEXT NOT NULL, calorie_goal INTEGER NOT NULL DEFAULT 2000,
      protein_goal INTEGER NOT NULL DEFAULT 100, water_goal INTEGER NOT NULL DEFAULT 8,
      preferences TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS foods (
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name TEXT NOT NULL, serving TEXT NOT NULL DEFAULT '1 serving', calories INTEGER NOT NULL,
      protein REAL NOT NULL DEFAULT 0, carbs REAL NOT NULL DEFAULT 0, fat REAL NOT NULL DEFAULT 0,
      UNIQUE(user_id, name)
    );
    CREATE TABLE IF NOT EXISTS entries (
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL,
      food_name TEXT NOT NULL, meal TEXT NOT NULL, servings REAL NOT NULL,
      calories INTEGER NOT NULL, protein REAL NOT NULL, carbs REAL NOT NULL, fat REAL NOT NULL,
      eaten_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS water (
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      amount_ml INTEGER NOT NULL DEFAULT 250, drank_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS recipes (
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name TEXT NOT NULL, ingredients TEXT NOT NULL DEFAULT '', instructions TEXT NOT NULL DEFAULT '',
      servings INTEGER NOT NULL DEFAULT 1, calories INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS entries_user_date ON entries(user_id, eaten_at);
    CREATE INDEX IF NOT EXISTS water_user_date ON water(user_id, drank_at);
    """)
    conn.commit()
    conn.close()


init_db()


@app.before_request
def csrf_token():
    if VERCEL_SETUP_ERRORS and request.endpoint != "static":
        abort(503, "Set these Vercel environment variables to enable Daywell: " + ", ".join(VERCEL_SETUP_ERRORS) + ".")
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    if request.method == "POST":
        token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not token or not secrets.compare_digest(token, session.get("csrf", "")):
            abort(400, "Invalid or missing CSRF token")


@app.context_processor
def inject_globals():
    return {"csrf_token": session.get("csrf", ""), "today": date.today().isoformat()}


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped


def uid():
    return session["user_id"]


def totals(day=None):
    day = day or date.today().isoformat()
    row = db().execute("SELECT COALESCE(SUM(calories),0) calories, COALESCE(SUM(protein),0) protein, COALESCE(SUM(carbs),0) carbs, COALESCE(SUM(fat),0) fat FROM entries WHERE user_id=? AND substr(eaten_at,1,10)=?", (uid(), day)).fetchone()
    water = db().execute("SELECT COALESCE(SUM(amount_ml),0) amount FROM water WHERE user_id=? AND substr(drank_at,1,10)=?", (uid(), day)).fetchone()["amount"]
    return {**dict(row), "water_ml": water}


@app.route("/")
def index():
    return redirect(url_for("dashboard" if session.get("user_id") else "login"))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        name = request.form.get("name", "").strip()[:80]
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 8:
            flash("Add your name, a valid email, and a password of at least 8 characters.", "error")
        else:
            try:
                # PBKDF2 works with the system Python/OpenSSL builds that may lack scrypt.
                cur = db().execute("INSERT INTO users(email,password_hash,display_name) VALUES(?,?,?)", (email, generate_password_hash(password, method="pbkdf2:sha256"), name))
                db().commit()
                session.clear(); session["user_id"] = cur.lastrowid; session["csrf"] = secrets.token_urlsafe(24)
                return redirect(url_for("dashboard"))
            except (sqlite3.IntegrityError, psycopg.IntegrityError if psycopg else sqlite3.IntegrityError):
                flash("That email already has an account. Try signing in.", "error")
    return render_template("auth.html", mode="signup")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = db().execute("SELECT * FROM users WHERE email=?", (request.form.get("email", "").strip().lower(),)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear(); session["user_id"] = user["id"]; session["csrf"] = secrets.token_urlsafe(24)
            return redirect(url_for("dashboard"))
        flash("Email or password was not recognized.", "error")
    return render_template("auth.html", mode="login")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    user = db().execute("SELECT * FROM users WHERE id=?", (uid(),)).fetchone()
    day = request.args.get("date", date.today().isoformat())
    try: datetime.strptime(day, "%Y-%m-%d")
    except ValueError: day = date.today().isoformat()
    summary = totals(day)
    entries = db().execute("SELECT * FROM entries WHERE user_id=? AND substr(eaten_at,1,10)=? ORDER BY eaten_at DESC", (uid(), day)).fetchall()
    water_entries = db().execute("SELECT * FROM water WHERE user_id=? AND substr(drank_at,1,10)=? ORDER BY drank_at DESC", (uid(), day)).fetchall()
    foods = db().execute("SELECT * FROM foods WHERE user_id=? ORDER BY lower(name)", (uid(),)).fetchall()
    days = [(date.fromisoformat(day) - timedelta(days=i)).isoformat() for i in range(6,-1,-1)]
    weekly = []
    for d in days:
        row = db().execute("SELECT COALESCE(SUM(calories),0) n FROM entries WHERE user_id=? AND substr(eaten_at,1,10)=?", (uid(), d)).fetchone()
        weekly.append({"date": d, "label": date.fromisoformat(d).strftime("%a"), "calories": row["n"]})
    return render_template("dashboard.html", user=user, selected_day=day, summary=summary, entries=entries, water_entries=water_entries, foods=foods, weekly=weekly)


@app.route("/foods", methods=["GET", "POST"])
@login_required
def foods_page():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name: flash("Food name is required.", "error")
        else:
            try:
                db().execute("INSERT INTO foods(user_id,name,serving,calories,protein,carbs,fat) VALUES(?,?,?,?,?,?,?)", (uid(), name, request.form.get("serving", "1 serving")[:80], max(0,int(request.form.get("calories",0))), max(0,float(request.form.get("protein",0))), max(0,float(request.form.get("carbs",0))), max(0,float(request.form.get("fat",0)))))
                db().commit(); flash("Food saved to your library.", "success")
            except (sqlite3.IntegrityError, psycopg.IntegrityError if psycopg else sqlite3.IntegrityError): flash("A food with that name is already saved.", "error")
        return redirect(url_for("foods_page"))
    foods = db().execute("SELECT * FROM foods WHERE user_id=? ORDER BY lower(name)", (uid(),)).fetchall()
    return render_template("foods.html", foods=foods)


@app.post("/foods/<int:food_id>/delete")
@login_required
def delete_food(food_id):
    db().execute("DELETE FROM foods WHERE id=? AND user_id=?", (food_id, uid())); db().commit()
    flash("Food removed. Existing diary entries are kept.", "success")
    return redirect(url_for("foods_page"))


@app.post("/entries")
@login_required
def add_entry():
    food = db().execute("SELECT * FROM foods WHERE id=? AND user_id=?", (request.form.get("food_id"), uid())).fetchone()
    try: servings = float(request.form.get("servings", 1))
    except ValueError: servings = 0
    if not food or not (0 < servings <= 100):
        flash("Choose a saved food and a serving amount above zero.", "error")
    else:
        stamp = request.form.get("eaten_at") or datetime.now().strftime("%Y-%m-%dT%H:%M")
        db().execute("INSERT INTO entries(user_id,food_id,food_name,meal,servings,calories,protein,carbs,fat,eaten_at) VALUES(?,?,?,?,?,?,?,?,?,?)", (uid(),food["id"],food["name"],request.form.get("meal","Snack"),servings,round(food["calories"]*servings),food["protein"]*servings,food["carbs"]*servings,food["fat"]*servings,stamp)); db().commit()
        flash("Diary entry added.", "success")
    return redirect(url_for("dashboard", date=(request.form.get("eaten_at", "")[:10] or date.today().isoformat())))


@app.post("/entries/<int:entry_id>/delete")
@login_required
def delete_entry(entry_id):
    db().execute("DELETE FROM entries WHERE id=? AND user_id=?", (entry_id,uid())); db().commit()
    flash("Diary entry deleted.", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        db().execute("UPDATE users SET calorie_goal=?,protein_goal=?,water_goal=?,preferences=? WHERE id=?", (max(500,min(10000,int(request.form.get("calorie_goal",2000)))),max(0,min(500,int(request.form.get("protein_goal",100)))),max(1,min(30,int(request.form.get("water_goal",8)))),json.dumps({"units":request.form.get("units","metric"),"diet":request.form.get("diet",""),"allergies":request.form.get("allergies","")}),uid())); db().commit()
        flash("Settings saved.", "success"); return redirect(url_for("settings"))
    user = db().execute("SELECT * FROM users WHERE id=?",(uid(),)).fetchone()
    return render_template("settings.html", user=user, prefs=json.loads(user["preferences"] or "{}"))


@app.post("/water")
@login_required
def add_water():
    try: amount = int(request.form.get("amount_ml",250))
    except ValueError: amount = 0
    if not 1 <= amount <= 5000: flash("Enter water between 1 and 5000 ml.", "error")
    else:
        day = request.form.get("day", date.today().isoformat())
        try: datetime.strptime(day, "%Y-%m-%d")
        except ValueError: day = date.today().isoformat()
        db().execute("INSERT INTO water(user_id,amount_ml,drank_at) VALUES(?,?,?)", (uid(),amount,f"{day}T12:00")); db().commit(); flash("Water logged.", "success")
    return redirect(url_for("dashboard", date=request.form.get("day", date.today().isoformat())))


@app.post("/water/<int:water_id>/delete")
@login_required
def delete_water(water_id):
    db().execute("DELETE FROM water WHERE id=? AND user_id=?",(water_id,uid())); db().commit(); return redirect(url_for("dashboard"))


@app.route("/recipes", methods=["GET", "POST"])
@login_required
def recipes_page():
    if request.method == "POST":
        db().execute("INSERT INTO recipes(user_id,name,ingredients,instructions,servings,calories) VALUES(?,?,?,?,?,?)",(uid(),request.form.get("name","").strip(),request.form.get("ingredients",""),request.form.get("instructions",""),max(1,int(request.form.get("servings",1))),max(0,int(request.form.get("calories",0))))); db().commit(); flash("Recipe saved.","success"); return redirect(url_for("recipes_page"))
    recipes=db().execute("SELECT * FROM recipes WHERE user_id=? ORDER BY lower(name)",(uid(),)).fetchall()
    return render_template("recipes.html", recipes=recipes)


@app.post("/recipes/<int:recipe_id>/delete")
@login_required
def delete_recipe(recipe_id):
    db().execute("DELETE FROM recipes WHERE id=? AND user_id=?",(recipe_id,uid())); db().commit(); return redirect(url_for("recipes_page"))


@app.route("/export")
@login_required
def export_data():
    payload = {}
    for table in ("foods", "entries", "water", "recipes"):
        payload[table] = [dict(r) for r in db().execute(f"SELECT * FROM {table} WHERE user_id=?",(uid(),)).fetchall()]
    return send_file(BytesIO(json.dumps(payload,indent=2).encode("utf-8")),as_attachment=True,download_name="calorie-data.json",mimetype="application/json")


@app.get("/api/summary")
@login_required
def api_summary():
    day=request.args.get("date",date.today().isoformat())
    try: datetime.strptime(day,"%Y-%m-%d")
    except ValueError: return jsonify(error="date must be YYYY-MM-DD"),400
    return jsonify(date=day,**totals(day))


@app.get("/api/foods")
@login_required
def api_foods():
    rows=db().execute("SELECT * FROM foods WHERE user_id=? ORDER BY lower(name)",(uid(),)).fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/food-photo-estimate")
@login_required
def food_photo_estimate():
    if request.form.get("consent") != "yes":
        return jsonify(error="Please consent before analyzing the photo on this computer."), 400
    photo = request.files.get("photo")
    if not photo or not photo.filename:
        return jsonify(error="Choose or take a food photo first."), 400
    raw = photo.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        return jsonify(error="The image is too large. Choose one under 8 MB."), 413
    signatures = (("image/jpeg", b"\xff\xd8\xff"), ("image/png", b"\x89PNG\r\n\x1a\n"))
    mime = next((kind for kind, signature in signatures if raw.startswith(signature)), None)
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        mime = "image/webp"
    if not mime:
        return jsonify(error="Use a JPEG, PNG, or WebP image."), 400
    schema = {
        "type": "object",
        "properties": {
            "items": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "food_name": {"type": "string"},
                    "portion": {"type": "string"},
                    "estimated_grams": {"type": "integer"},
                    "calories": {"type": "integer"},
                    "calories_low": {"type": "integer"},
                    "calories_high": {"type": "integer"},
                    "protein_g": {"type": "number"},
                    "carbs_g": {"type": "number"},
                    "fat_g": {"type": "number"}
                },
                "required": ["food_name", "portion", "estimated_grams", "calories", "calories_low", "calories_high", "protein_g", "carbs_g", "fat_g"],
                "additionalProperties": False
            }, "maxItems": 6},
            "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
            "notes": {"type": "string"}
        },
        "required": ["items", "confidence", "notes"],
        "additionalProperties": False
    }
    prompt = (
        "Estimate the visible foods in this meal photo for a personal food diary. "
        "Return up to six distinct visible items. For each, estimate one visible portion, grams, calories, and macros. "
        "Use a plausible calorie range (low/high); calories is the midpoint. Do not claim laboratory accuracy or infer hidden ingredients. "
        "Mention uncertainty such as oil, dressing, recipe, or scale in notes. If no food is clearly visible, return an empty items array and explain."
    )
    payload = {
        "model": os.environ.get("OLLAMA_VISION_MODEL", "gemma3:4b"),
        "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(raw).decode("ascii")]}],
        "format": schema,
        "stream": False,
        "options": {"temperature": 0.2}
    }
    ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    req = urllib.request.Request(f"{ollama_url}/api/chat", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            model_data = json.loads(response.read().decode("utf-8"))
        estimate = json.loads(model_data.get("message", {}).get("content", "{}"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return jsonify(error="The local photo model is not installed yet. In Terminal, run: ollama pull gemma3:4b"), 503
        return jsonify(error="The photo could not be analyzed right now. Try again shortly."), 502
    except urllib.error.URLError:
        return jsonify(error="Ollama is not running. Open the Ollama app, then try again."), 503
    except (TimeoutError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return jsonify(error="The local model did not return a usable estimate. Try a clearer photo."), 502

    if not isinstance(estimate, dict):
        return jsonify(error="The photo analysis did not return a usable estimate. Try a clearer photo."), 502
    cleaned = []
    for item in estimate.get("items", [])[:6]:
        name = str(item.get("food_name", "")).strip()[:100]
        if not name:
            continue
        try:
            calories = max(0, min(5000, int(item.get("calories", 0))))
            low = max(0, min(calories, int(item.get("calories_low", calories))))
            high = max(calories, min(10000, int(item.get("calories_high", calories))))
            grams = max(0, min(5000, int(item.get("estimated_grams", 0))))
            protein = max(0.0, min(500.0, float(item.get("protein_g", 0))))
            carbs = max(0.0, min(1000.0, float(item.get("carbs_g", 0))))
            fat = max(0.0, min(500.0, float(item.get("fat_g", 0))))
            if not all(math.isfinite(x) for x in (protein, carbs, fat)):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        cleaned.append({"food_name": name, "portion": str(item.get("portion", "one visible portion"))[:100], "estimated_grams": grams, "calories": calories, "calories_low": low, "calories_high": high, "protein_g": round(protein, 1), "carbs_g": round(carbs, 1), "fat_g": round(fat, 1)})
    return jsonify(items=cleaned, confidence=estimate.get("confidence", "low"), notes=str(estimate.get("notes", ""))[:500])


@app.post("/entries/photo")
@login_required
def add_photo_entries():
    try:
        items = json.loads(request.form.get("foods_json", "[]"))
    except (TypeError, json.JSONDecodeError):
        items = []
    if not isinstance(items, list) or not 1 <= len(items) <= 6:
        flash("Analyze a photo with visible food before adding it to your diary.", "error")
        return redirect(url_for("dashboard"))
    day = request.form.get("day", date.today().isoformat())
    try: datetime.strptime(day, "%Y-%m-%d")
    except ValueError: day = date.today().isoformat()
    meal = request.form.get("meal", "Snack")
    if meal not in ("Breakfast", "Lunch", "Dinner", "Snack"):
        meal = "Snack"
    conn = db()
    added = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("food_name", "")).strip()[:100]
        if not name:
            continue
        try:
            calories = max(0, min(5000, int(item.get("calories", 0))))
            protein = max(0.0, min(500.0, float(item.get("protein_g", 0))))
            carbs = max(0.0, min(1000.0, float(item.get("carbs_g", 0))))
            fat = max(0.0, min(500.0, float(item.get("fat_g", 0))))
            if not all(math.isfinite(x) for x in (protein, carbs, fat)):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        portion = str(item.get("portion", "estimated portion")).strip()[:100]
        label = f"{name} · {portion} (photo estimate)"
        conn.execute("INSERT INTO entries(user_id,food_name,meal,servings,calories,protein,carbs,fat,eaten_at) VALUES(?,?,?,?,?,?,?,?,?)", (uid(), label, meal, 1, calories, protein, carbs, fat, f"{day}T12:00"))
        added += 1
    conn.commit()
    if not added:
        flash("No valid food estimates were found to add.", "error")
        return redirect(url_for("dashboard", date=day))
    flash("Photo estimate added to your diary. Nutrition values are approximate.", "success")
    return redirect(url_for("dashboard", date=day))


if __name__ == "__main__":
    app.run(host="127.0.0.1",port=int(os.environ.get("PORT",5000)),debug=os.environ.get("FLASK_DEBUG")=="1")
