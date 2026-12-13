"""
app.py
======

Flask backend for the CryptoTracker dashboard.

This file is separate from old_crypto_tracker.py.
The original Python script remains untouched.

Features:
- CoinGecko API integration through crypto_service.py
- Application-level caching to reduce API requests
- Protection against CoinGecko 429 rate-limit errors
- Multiple currency support
- Top 250 cryptocurrencies
- Top 10 gainers
- Top 10 losers
- CSV export
- JSON API endpoints

Run:
    pip install -r requirements.txt
    python app.py

Open:
    http://127.0.0.1:5000
"""

import time
import os
from contextlib import contextmanager
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row
import hashlib
import hmac
import secrets
import requests
from threading import Lock
from datetime import datetime

from flask import Flask, render_template, jsonify, request, Response, session
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required

from crypto_service import (
    fetch_market_data,
    get_top_movers,
    df_to_csv_bytes
)


load_dotenv()

app = Flask(__name__)
_secret_key = os.environ.get("SECRET_KEY")
if not _secret_key and os.environ.get("RENDER"):
    raise RuntimeError("SECRET_KEY environment variable is required on Render")
app.config["SECRET_KEY"] = _secret_key or "local-development-only-change-this-secret-key"
app.config["DATABASE_URL"] = os.environ.get("DATABASE_URL", "").strip()
if not app.config["DATABASE_URL"]:
    raise RuntimeError("DATABASE_URL is required. Set it in your local .env file or Render Environment.")


class DatabaseConnection:
    """Small compatibility wrapper for the existing qmark-style SQL calls."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        # Existing app queries use SQLite's ? placeholders. Translate them
        # to psycopg's %s placeholders without changing query parameters.
        query = query.replace("?", "%s")
        return self.connection.execute(query, params)


@contextmanager
def db_conn():
    conn = psycopg.connect(
        app.config["DATABASE_URL"],
        row_factory=dict_row,
        connect_timeout=15,
        application_name="CryptoTracker"
    )
    db = DatabaseConnection(conn)
    try:
        yield db
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
          id BIGSERIAL PRIMARY KEY, username TEXT NOT NULL UNIQUE,
          email TEXT NOT NULL UNIQUE, password_hash VARCHAR(256) NOT NULL,
          is_admin SMALLINT NOT NULL DEFAULT 0, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS user_settings (
          user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          currency TEXT NOT NULL DEFAULT 'usd', page_size INTEGER NOT NULL DEFAULT 20,
          auto_refresh SMALLINT NOT NULL DEFAULT 0, refresh_interval INTEGER NOT NULL DEFAULT 60
        )""",
        """CREATE TABLE IF NOT EXISTS watchlist (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          coin_id TEXT NOT NULL, coin_name TEXT NOT NULL, coin_symbol TEXT NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_id, coin_id)
        )""",
        """CREATE TABLE IF NOT EXISTS holdings (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          coin_id TEXT NOT NULL, coin_name TEXT NOT NULL, coin_symbol TEXT NOT NULL,
          quantity DOUBLE PRECISION NOT NULL, buy_price DOUBLE PRECISION NOT NULL,
          currency TEXT NOT NULL DEFAULT 'usd', created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS alerts (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          coin_id TEXT NOT NULL, coin_name TEXT NOT NULL, target_price DOUBLE PRECISION NOT NULL,
          direction TEXT NOT NULL CHECK(direction IN ('above','below')), currency TEXT NOT NULL DEFAULT 'usd',
          is_triggered SMALLINT NOT NULL DEFAULT 0, triggered_at TIMESTAMPTZ,
          created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS activity_log (
          id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          action TEXT NOT NULL, details TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    ]
    with db_conn() as db:
        for statement in statements:
            db.execute(statement)
        admin_username = os.environ.get("ADMIN_USERNAME", "admin").strip()
        admin_email = os.environ.get("ADMIN_EMAIL", "admin@cryptotracker.local").strip().lower()
        admin_password = os.environ.get("ADMIN_PASSWORD", "Admin@12345")
        existing_admin = db.execute("SELECT id FROM users WHERE username=?", (admin_username,)).fetchone()
        if not existing_admin:
            row = db.execute(
                "INSERT INTO users(username,email,password_hash,is_admin) VALUES(?,?,?,1) RETURNING id",
                (admin_username, admin_email, hash_password(admin_password))
            ).fetchone()
            db.execute("INSERT INTO user_settings(user_id) VALUES(?) ON CONFLICT(user_id) DO NOTHING", (row["id"],))
        else:
            # Preserve an imported administrator's existing email and password hash.
            db.execute("UPDATE users SET is_admin=1 WHERE username=?", (admin_username,))


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 260000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password, stored):
    try:
        algorithm, salt, digest = stored.split("$", 2)
        if algorithm != "pbkdf2_sha256": return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 260000).hex()
        return hmac.compare_digest(candidate, digest)
    except (ValueError, AttributeError):
        return False


class User(UserMixin):
    def __init__(self, row):
        self.id = str(row["id"])
        self.username = row["username"]
        self.email = row["email"]
        self.is_admin = bool(row["is_admin"])


login_manager = LoginManager(app)

@login_manager.user_loader
def load_user(user_id):
    try:
        numeric_user_id = int(user_id)
    except (TypeError, ValueError):
        return None
    with db_conn() as db:
        row = db.execute("SELECT id,username,email,is_admin FROM users WHERE id=?", (numeric_user_id,)).fetchone()
    return User(row) if row else None

@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({"success": False, "error": "Please login to continue", "auth_required": True}), 401


def log_activity(action, details=""):
    uid = session.get("user_id")
    if uid:
        with db_conn() as db:
            db.execute("INSERT INTO activity_log(user_id, action, details) VALUES(?,?,?)", (uid, action, details))


init_db()


# ============================================================
# SUPPORTED CURRENCIES
# ============================================================

SUPPORTED_CURRENCIES = [
    "usd",
    "inr",
    "eur",
    "gbp",
    "jpy",
    "aud",
    "cad",
    "sgd",
    "rub",
    "cny",
    "chf",
    "krw",
    "aed",
    "brl",
    "mxn",
    "zar",
    "try",
    "sek",
    "nok",
    "dkk",
    "nzd",
    "hkd",
    "pln",
    "thb"
]
# CoinGecko supported currencies cache
CURRENCY_CACHE = {
    "data": None,
    "updated_at": 0
}

CURRENCY_CACHE_DURATION = 86400  # 24 hours


def get_supported_currencies():
    global SUPPORTED_CURRENCIES

    if (
        CURRENCY_CACHE["data"]
        and time.time() - CURRENCY_CACHE["updated_at"]
        < CURRENCY_CACHE_DURATION
    ):
        return CURRENCY_CACHE["data"]

    try:
        response = requests.get(
            "https://api.coingecko.com/api/v3/simple/supported_vs_currencies",
            timeout=10
        )
        response.raise_for_status()

        currencies = response.json()

        if isinstance(currencies, list) and currencies:
            SUPPORTED_CURRENCIES = [
                c.lower() for c in currencies
                if isinstance(c, str)
            ]

            CURRENCY_CACHE["data"] = SUPPORTED_CURRENCIES
            CURRENCY_CACHE["updated_at"] = time.time()

    except requests.RequestException as e:
        print(f"Currency list fetch failed: {e}")

    return SUPPORTED_CURRENCIES

# ============================================================
# CACHE CONFIGURATION
# ============================================================

# Cache API data for 2 minutes
# This prevents multiple frontend requests from repeatedly
# calling the CoinGecko API.
CACHE_DURATION = 300

# Cache structure:
#
# CACHE = {
#     "usd": {
#         "timestamp": 123456789,
#         "data": dataframe,
#         "error": None
#     }
# }

CACHE = {}

cache_lock = Lock()

# Per-currency locks: when /api/crypto, /api/gainers and /api/losers
# all miss the cache at the same time (first load of a new currency),
# this makes sure only ONE of them actually calls CoinGecko - the
# others wait and then reuse that result from the cache, instead of
# each independently hitting the API.
_currency_locks = {}
_currency_locks_guard = Lock()


def _get_currency_lock(currency):
    with _currency_locks_guard:
        if currency not in _currency_locks:
            _currency_locks[currency] = Lock()
        return _currency_locks[currency]

# --------------------------------------------------------
# GLOBAL API THROTTLE
# --------------------------------------------------------
# The frontend loads /api/crypto, /api/gainers and /api/losers
# together, and the user can also switch currencies quickly.
# This enforces a small minimum gap between actual outgoing
# CoinGecko requests (across ALL currencies) so we don't
# accidentally burst multiple requests at once and trigger
# CoinGecko's rate limit.
MIN_CALL_INTERVAL = 1.5  # seconds
_last_call_time = 0.0
_throttle_lock = Lock()


def _throttle_before_api_call():
    global _last_call_time
    with _throttle_lock:
        elapsed = time.time() - _last_call_time
        if elapsed < MIN_CALL_INTERVAL:
            time.sleep(MIN_CALL_INTERVAL - elapsed)
        _last_call_time = time.time()


# ============================================================
# HELPER: VALIDATE CURRENCY
# ============================================================

def dataframe_records(df):
    """Convert DataFrame rows to JSON-safe records (NaN/NaT/inf -> null)."""
    if df is None or df.empty:
        return []
    safe_df = df.replace([float("inf"), float("-inf")], None)
    safe_df = safe_df.astype(object).where(safe_df.notna(), None)
    return safe_df.to_dict(orient="records")


def validate_currency(currency):

    currency = currency.lower().strip()

    if currency not in SUPPORTED_CURRENCIES:
        return None

    return currency


# ============================================================
# HELPER: FETCH DATA WITH CACHE
# ============================================================

def get_cached_market_data(currency, force_refresh=False):
    """
    Fetch cryptocurrency data.

    First checks application cache.

    If cached data is still fresh:
        Return cached data.

    Otherwise:
        Fetch fresh data using existing crypto_service.py.

    If CoinGecko rate limits the request:
        Return older cached data when available.
    """

    currency = validate_currency(currency)

    if not currency:
        return None, "Unsupported currency"

    current_time = time.time()

    # --------------------------------------------------------
    # CHECK CACHE
    # --------------------------------------------------------

    with cache_lock:

        if currency in CACHE and not force_refresh:

            cached_item = CACHE[currency]

            cached_time = cached_item["timestamp"]

            cache_age = current_time - cached_time

            # Return fresh cached data
            if cache_age < CACHE_DURATION:

                print(
                    f"[CACHE HIT] Using cached "
                    f"{currency.upper()} data "
                    f"({int(cache_age)} seconds old)"
                )

                return cached_item["data"], None


    # --------------------------------------------------------
    # CACHE EXPIRED - FETCH NEW DATA
    # --------------------------------------------------------
    # Acquire a lock specific to this currency. If /api/crypto,
    # /api/gainers and /api/losers all missed the cache at the
    # same time, only the first one to get here actually calls
    # CoinGecko - the rest wait here, then reuse the cache that
    # the first one just filled in (checked again below).
    currency_lock = _get_currency_lock(currency)

    with currency_lock:

        # Re-check the cache - another thread may have already
        # fetched and saved it while we were waiting for the lock.
        with cache_lock:
            if currency in CACHE and not force_refresh:
                cached_item = CACHE[currency]
                cache_age = time.time() - cached_item["timestamp"]
                if cache_age < CACHE_DURATION:
                    print(
                        f"[CACHE HIT] Using cached "
                        f"{currency.upper()} data "
                        f"({int(cache_age)} seconds old, filled while waiting)"
                    )
                    return cached_item["data"], None

        print(
            f"[API REQUEST] Fetching fresh "
            f"{currency.upper()} cryptocurrency data..."
        )

        _throttle_before_api_call()

        try:

            df, error = fetch_market_data(currency)

        except Exception as e:

            print(f"[API ERROR] {str(e)}")

            # Try old cache if available
            with cache_lock:

                if currency in CACHE:

                    print(
                        f"[FALLBACK CACHE] Using older "
                        f"{currency.upper()} cached data"
                    )

                    return CACHE[currency]["data"], None

            return None, str(e)


        # --------------------------------------------------------
        # HANDLE API ERROR
        # --------------------------------------------------------

        if error:

            print(
                f"[API ERROR] {currency.upper()}: {error}"
            )

            # If API fails, use previous cached data
            with cache_lock:

                if currency in CACHE:

                    print(
                        f"[FALLBACK CACHE] CoinGecko unavailable. "
                        f"Using previously cached "
                        f"{currency.upper()} data."
                    )

                    return CACHE[currency]["data"], None


            return None, error


        # --------------------------------------------------------
        # SAVE NEW DATA TO CACHE
        # --------------------------------------------------------

        with cache_lock:

            CACHE[currency] = {
                "timestamp": time.time(),
                "data": df
            }


        print(
            f"[CACHE SAVED] "
            f"{currency.upper()} data cached for "
            f"{CACHE_DURATION} seconds"
        )


        return df, None


# ============================================================
# HOME PAGE
# ============================================================

@app.route("/")
def index():

    return render_template(
        "index.html",
        currencies=SUPPORTED_CURRENCIES
    )
@app.route("/api/supported-currencies")
def supported_currencies():
    currencies = get_supported_currencies()

    return jsonify({
        "success": True,
        "currencies": currencies
    })

# ============================================================
# API: FULL CRYPTO MARKET DATA
# ============================================================

@app.route("/api/crypto")
@login_required
def api_crypto():

    currency = request.args.get(
        "currency",
        "usd"
    ).lower()


    df, error = get_cached_market_data(currency)


    if error:

        return jsonify({
            "success": False,
            "error": error
        }), 400

    check_user_alerts(currency, df)

    return jsonify({

        "success": True,

        "currency": currency,

        "count": len(df),

        "last_updated": datetime.now().strftime(
            "%d %b %Y, %I:%M %p"
        ),

        "data": dataframe_records(df)

    })


# ============================================================
# API: TOP GAINERS
# ============================================================

@app.route("/api/gainers")
@login_required
def api_gainers():

    currency = request.args.get(
        "currency",
        "usd"
    ).lower()


    try:

        n = int(
            request.args.get("n", 10)
        )

        # Prevent unreasonable requests
        n = max(1, min(n, 250))

    except ValueError:

        n = 10


    df, error = get_cached_market_data(currency)


    if error:

        return jsonify({
            "success": False,
            "error": error
        }), 400


    gainers, _ = get_top_movers(
        df,
        n=n
    )


    return jsonify({

        "success": True,

        "currency": currency,

        "count": len(gainers),

        "data": dataframe_records(gainers)

    })


# ============================================================
# API: TOP LOSERS
# ============================================================

@app.route("/api/losers")
@login_required
def api_losers():

    currency = request.args.get(
        "currency",
        "usd"
    ).lower()


    try:

        n = int(
            request.args.get("n", 10)
        )

        # Prevent unreasonable requests
        n = max(1, min(n, 250))

    except ValueError:

        n = 10


    df, error = get_cached_market_data(currency)


    if error:

        return jsonify({
            "success": False,
            "error": error
        }), 400


    _, losers = get_top_movers(
        df,
        n=n
    )


    return jsonify({

        "success": True,

        "currency": currency,

        "count": len(losers),

        "data": dataframe_records(losers)

    })


# ============================================================
# API: EXPORT CSV
# ============================================================

@app.route("/api/export")
@login_required
def api_export():

    currency = request.args.get(
        "currency",
        "usd"
    ).lower()


    export_type = request.args.get(
        "type",
        "all"
    ).lower()


    df, error = get_cached_market_data(currency)


    if error:

        return jsonify({
            "success": False,
            "error": error
        }), 400


    # --------------------------------------------------------
    # EXPORT TOP GAINERS
    # --------------------------------------------------------

    if export_type == "gainers":

        gainers, _ = get_top_movers(
            df,
            n=10
        )

        out_df = gainers

        filename = (
            f"top_gainers_{currency}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )


    # --------------------------------------------------------
    # EXPORT TOP LOSERS
    # --------------------------------------------------------

    elif export_type == "losers":

        _, losers = get_top_movers(
            df,
            n=10
        )

        out_df = losers

        filename = (
            f"top_losers_{currency}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )


    # --------------------------------------------------------
    # EXPORT ALL DATA
    # --------------------------------------------------------

    else:

        out_df = df

        filename = (
            f"crypto_data_{currency}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )


    csv_bytes = df_to_csv_bytes(
        out_df
    )


    return Response(

        csv_bytes,

        mimetype="text/csv",

        headers={
            "Content-Disposition":
                f'attachment; filename="{filename}"'
        }

    )


# ============================================================
# API: REFRESH DATA
# ============================================================

@app.route("/api/refresh")
@login_required
def api_refresh():

    currency = request.args.get(
        "currency",
        "usd"
    ).lower()


    currency = validate_currency(currency)


    if not currency:

        return jsonify({
            "success": False,
            "error": "Unsupported currency"
        }), 400


    # Do not delete the last known-good cache. The next normal data request
    # refreshes expired data and retains the old copy if CoinGecko rate-limits.
    with cache_lock:
        cached = CACHE.get(currency)
        cache_age = int(time.time() - cached["timestamp"]) if cached else None

    return jsonify({
        "success": True,
        "message": f"Refresh checked for {currency.upper()}. Existing cached data is preserved.",
        "cached": bool(cached),
        "cache_age_seconds": cache_age
    })


# ============================================================
# API: CACHE STATUS
# ============================================================

@app.route("/api/status")
def api_status():

    status = {}

    current_time = time.time()


    with cache_lock:

        for currency, item in CACHE.items():

            age = int(
                current_time - item["timestamp"]
            )

            status[currency] = {

                "cached": True,

                "age_seconds": age,

                "expires_in": max(
                    0,
                    CACHE_DURATION - age
                )

            }


    return jsonify({

        "success": True,

        "cache_duration": CACHE_DURATION,

        "currencies": status

    })


# ============================================================
# AUTHENTICATION AND PERSONAL FEATURES
# ============================================================

@app.get("/api/me")
def api_me():
    uid = session.get("user_id")
    if not uid:
        return jsonify({"success": True, "authenticated": False})
    with db_conn() as db:
        user = db.execute("SELECT id, username, email, is_admin FROM users WHERE id=?", (uid,)).fetchone()
    if not user:
        session.clear()
        return jsonify({"success": True, "authenticated": False})
    return jsonify({"success": True, "authenticated": True, "user": dict(user)})


@app.post("/api/register")
def api_register():
    data = request.get_json(silent=True) or {}
    username, email, password = (str(data.get(k, "")).strip() for k in ("username", "email", "password"))
    if len(username) < 3 or len(password) < 8 or "@" not in email:
        return jsonify({"success": False, "error": "Enter a username (3+ chars), valid email and password (8+ chars)."}), 400
    try:
        with db_conn() as db:
            row = db.execute("INSERT INTO users(username,email,password_hash) VALUES(?,?,?) RETURNING id", (username, email.lower(), hash_password(password))).fetchone()
            uid = row["id"]
            db.execute("INSERT INTO user_settings(user_id) VALUES(?)", (uid,))
            db.execute("INSERT INTO activity_log(user_id,action,details) VALUES(?,?,?)", (uid, "Registered", "Account created"))
        session.clear(); session["user_id"] = uid
        login_user(User({"id":uid,"username":username,"email":email.lower(),"is_admin":0}))
        return jsonify({"success": True, "message": "Account created"})
    except psycopg.IntegrityError:
        return jsonify({"success": False, "error": "Username or email already exists."}), 409


@app.post("/api/login")
def api_login():
    data = request.get_json(silent=True) or {}
    identity, password = str(data.get("identity", "")).strip(), str(data.get("password", ""))
    with db_conn() as db:
        user = db.execute("SELECT * FROM users WHERE username=? OR email=?", (identity, identity.lower())).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"success": False, "error": "Invalid username/email or password."}), 401
    session.clear(); session["user_id"] = user["id"]
    login_user(User(user))
    log_activity("Login", "Signed in")
    return jsonify({"success": True, "message": "Welcome back"})


@app.post("/api/logout")
def api_logout():
    # Clear both the app's user_id and Flask-Login's session state.
    # This endpoint is intentionally idempotent so logout also works
    # if one of the two session markers has already expired.
    uid = session.get("user_id")
    if uid:
        try:
            log_activity("Logout", "Signed out")
        except Exception:
            app.logger.exception("Could not record logout activity")

    try:
        logout_user()
    finally:
        session.clear()

    response = jsonify({"success": True, "message": "Logged out successfully"})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/public-summary")
def api_public_summary():
    currency = validate_currency(request.args.get("currency", "usd")) or "usd"
    df, error = get_cached_market_data(currency)
    if error:
        return jsonify({"success": False, "error": error}), 503
    check_user_alerts(currency, df)
    cols = [c for c in ("id", "symbol", "name", "current_price", "price_change_percentage_24h", "market_cap") if c in df.columns]
    return jsonify({"success": True, "currency": currency, "count": len(df), "data": dataframe_records(df[cols].head(10))})


@app.route("/api/settings", methods=["GET", "POST"])
@login_required
def api_settings():
    uid = session["user_id"]
    with db_conn() as db:
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            currency = validate_currency(str(data.get("currency", "usd")))
            if not currency: return jsonify({"success": False, "error": "Unsupported currency"}), 400
            try: page_size = max(5, min(100, int(data.get("pageSize", 20))))
            except (TypeError, ValueError): page_size = 20
            try: interval = max(30, min(3600, int(data.get("refreshInterval", 60))))
            except (TypeError, ValueError): interval = 60
            auto = 1 if data.get("autoRefresh") else 0
            db.execute("UPDATE user_settings SET currency=?,page_size=?,auto_refresh=?,refresh_interval=? WHERE user_id=?", (currency,page_size,auto,interval,uid))
        row = db.execute("SELECT currency,page_size,auto_refresh,refresh_interval FROM user_settings WHERE user_id=?", (uid,)).fetchone()
    if not row: return jsonify({"success": False, "error": "Settings not found"}), 404
    return jsonify({"success": True, "settings": {"currency":row["currency"], "pageSize":row["page_size"], "autoRefresh":bool(row["auto_refresh"]), "refreshInterval":row["refresh_interval"]}})


@app.route("/api/watchlist", methods=["GET", "POST", "DELETE"])
@login_required
def api_watchlist():
    uid = session["user_id"]
    with db_conn() as db:
        if request.method == "POST":
            d = request.get_json(silent=True) or {}
            if not d.get("coin_id"): return jsonify({"success":False,"error":"coin_id is required"}),400
            db.execute("INSERT INTO watchlist(user_id,coin_id,coin_name,coin_symbol) VALUES(?,?,?,?) ON CONFLICT(user_id,coin_id) DO NOTHING", (uid,str(d["coin_id"]),str(d.get("name",d["coin_id"])),str(d.get("symbol",""))))
            db.execute("INSERT INTO activity_log(user_id,action,details) VALUES(?,?,?)", (uid, "Watchlist add", str(d.get("name",d["coin_id"]))))
        elif request.method == "DELETE":
            coin_id = request.args.get("coin_id", "")
            db.execute("DELETE FROM watchlist WHERE user_id=? AND coin_id=?", (uid,coin_id))
            db.execute("INSERT INTO activity_log(user_id,action,details) VALUES(?,?,?)", (uid, "Watchlist remove", coin_id))
        rows = db.execute("SELECT id,coin_id,coin_name,coin_symbol,created_at FROM watchlist WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
    return jsonify({"success":True,"data":[dict(r) for r in rows]})


@app.route("/api/portfolio", methods=["GET", "POST", "DELETE"])
@login_required
def api_portfolio():
    uid = session["user_id"]
    with db_conn() as db:
        if request.method == "POST":
            d=request.get_json(silent=True) or {}
            try:
                qty=float(d.get("quantity")); price=float(d.get("buy_price"))
                if qty<=0 or price<0: raise ValueError()
            except (TypeError,ValueError): return jsonify({"success":False,"error":"Quantity must be positive and buy price cannot be negative."}),400
            currency=validate_currency(str(d.get("currency","usd")))
            if not currency: return jsonify({"success":False,"error":"Unsupported currency"}),400
            db.execute("INSERT INTO holdings(user_id,coin_id,coin_name,coin_symbol,quantity,buy_price,currency) VALUES(?,?,?,?,?,?,?)",(uid,str(d.get("coin_id","")),str(d.get("name","")),str(d.get("symbol","")),qty,price,currency))
            db.execute("INSERT INTO activity_log(user_id,action,details) VALUES(?,?,?)", (uid, "Portfolio add", str(d.get("name",""))))
        elif request.method == "DELETE":
            db.execute("DELETE FROM holdings WHERE user_id=? AND id=?",(uid,request.args.get("id",-1)))
        rows=db.execute("SELECT * FROM holdings WHERE user_id=? ORDER BY created_at DESC",(uid,)).fetchall()
    items=[]
    price_cache={}
    for r in rows:
        item=dict(r)
        item["cost_basis"]=item["quantity"]*item["buy_price"]
        cur=item["currency"]
        if cur not in price_cache:
            market_df, market_error = get_cached_market_data(cur)
            price_cache[cur] = {} if market_error or market_df is None else {str(x["id"]):float(x["current_price"]) for _,x in market_df.iterrows() if x.get("current_price") is not None}
        current=price_cache[cur].get(item["coin_id"])
        item["current_price"]=current
        item["current_value"]=(current*item["quantity"]) if current is not None else None
        item["pnl"]=(item["current_value"]-item["cost_basis"]) if item["current_value"] is not None else None
        item["pnl_pct"]=(item["pnl"]/item["cost_basis"]*100) if item["pnl"] is not None and item["cost_basis"] else 0
        items.append(item)
    return jsonify({"success":True,"data":items})


@app.route("/api/alerts", methods=["GET", "POST", "DELETE"])
@login_required
def api_alerts():
    uid=session["user_id"]
    with db_conn() as db:
        if request.method=="POST":
            d=request.get_json(silent=True) or {}
            try: target=float(d.get("target_price")); direction=d.get("direction","above")
            except (TypeError,ValueError): return jsonify({"success":False,"error":"Enter a valid target price"}),400
            currency=validate_currency(str(d.get("currency","usd")))
            if target<=0 or direction not in ("above","below") or not currency: return jsonify({"success":False,"error":"Invalid alert details"}),400
            db.execute("INSERT INTO alerts(user_id,coin_id,coin_name,target_price,direction,currency) VALUES(?,?,?,?,?,?)",(uid,str(d.get("coin_id","")),str(d.get("name","")),target,direction,currency))
            db.execute("INSERT INTO activity_log(user_id,action,details) VALUES(?,?,?)", (uid, "Alert created", str(d.get("name",""))))
        elif request.method=="DELETE": db.execute("DELETE FROM alerts WHERE user_id=? AND id=?",(uid,request.args.get("id",-1)))
        rows=db.execute("SELECT * FROM alerts WHERE user_id=? ORDER BY created_at DESC",(uid,)).fetchall()
    return jsonify({"success":True,"data":[dict(r) for r in rows]})


def check_user_alerts(currency, df):
    if df is None or df.empty: return
    prices={str(r["id"]):float(r["current_price"]) for _,r in df.iterrows() if r.get("current_price") is not None}
    with db_conn() as db:
        pending=db.execute("SELECT * FROM alerts WHERE is_triggered=0 AND currency=?",(currency,)).fetchall()
        for a in pending:
            price=prices.get(a["coin_id"])
            if price is not None and ((a["direction"]=="above" and price>=a["target_price"]) or (a["direction"]=="below" and price<=a["target_price"])):
                db.execute("UPDATE alerts SET is_triggered=1,triggered_at=CURRENT_TIMESTAMP WHERE id=?",(a["id"],))


@app.post("/api/activity")
@login_required
def api_activity():
    data=request.get_json(silent=True) or {}
    action=str(data.get("action",""))[:80]
    details=str(data.get("details",""))[:300]
    if action not in ("Page visit", "Search"):
        return jsonify({"success":False,"error":"Unsupported activity"}),400
    log_activity(action,details)
    return jsonify({"success":True})


@app.get("/api/history")
@login_required
def api_history():
    with db_conn() as db:
        rows=db.execute("SELECT action,details,created_at FROM activity_log WHERE user_id=? ORDER BY id DESC LIMIT 100",(session["user_id"],)).fetchall()
    return jsonify({"success":True,"data":[dict(r) for r in rows]})


@app.get("/api/admin/users")
@login_required
def api_admin_users():
    with db_conn() as db:
        me=db.execute("SELECT is_admin FROM users WHERE id=?",(session["user_id"],)).fetchone()
        if not me or not me["is_admin"]: return jsonify({"success":False,"error":"Admin access required"}),403
        rows=db.execute("SELECT id,username,email,is_admin,created_at FROM users ORDER BY id DESC").fetchall()
    return jsonify({"success":True,"total_users":len(rows),"data":[dict(r) for r in rows]})


# ============================================================
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
        host="0.0.0.0",
        port=5000
    )
