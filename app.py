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
from threading import Lock
from datetime import datetime
import pandas as pd
import math

from flask import Flask, render_template, jsonify, request, Response

from crypto_service import (
    fetch_market_data,
    get_top_movers,
    df_to_csv_bytes
)


app = Flask(__name__)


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

def validate_currency(currency):

    currency = currency.lower().strip()

    if currency not in SUPPORTED_CURRENCIES:
        return None

    return currency

# ============================================================
# HELPER: CONVERT PANDAS DATA TO VALID JSON
# ============================================================

def clean_data_for_json(df):

    records = df.to_dict(orient="records")

    for record in records:
        for key, value in record.items():

            if isinstance(value, float):
                if math.isnan(value) or math.isinf(value):
                    record[key] = None

    return records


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


# ============================================================
# API: FULL CRYPTO MARKET DATA
# ============================================================

@app.route("/api/crypto")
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


    return jsonify({

        "success": True,

        "currency": currency,

        "count": len(df),

        "last_updated": datetime.now().strftime(
            "%d %b %Y, %I:%M %p"
        ),

       "data": clean_data_for_json(df)

    })


# ============================================================
# API: TOP GAINERS
# ============================================================

@app.route("/api/gainers")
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

        "data": clean_data_for_json(gainers)
    })


# ============================================================
# API: TOP LOSERS
# ============================================================

@app.route("/api/losers")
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

        "data": clean_data_for_json(losers)
    })


# ============================================================
# API: EXPORT CSV
# ============================================================

@app.route("/api/export")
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


    # Important:
    # We do NOT immediately force another CoinGecko request.
    #
    # This endpoint clears the application's cache for the
    # selected currency. The next request will fetch fresh data.
    #
    # To prevent 429 errors, frontend refreshes should not happen
    # repeatedly within a short time.

    with cache_lock:

        if currency in CACHE:

            del CACHE[currency]


    print(
        f"[CACHE CLEARED] "
        f"{currency.upper()}"
    )


    return jsonify({

        "success": True,

        "message":
            f"Cache cleared for {currency.upper()}. "
            f"Fresh data will be loaded."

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
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=True,
        host="0.0.0.0",
        port=5000
    )
