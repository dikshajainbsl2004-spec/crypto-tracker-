"""
crypto_service.py
==================
NEW helper module for the Flask backend.

This does NOT modify old_crypto_tracker.py in any way.
It reuses the exact same CoinGecko API endpoint and the
exact same data-processing logic (same columns, same sorting,
same top-10 gainers/losers calculation), just wrapped in
functions so app.py can call it without needing user input()
from the terminal.
"""

import io
import time
import requests
import pandas as pd

# Same API endpoint used in old_crypto_tracker.py
API_URL = "https://api.coingecko.com/api/v3/coins/markets"

# Same columns kept in old_crypto_tracker.py
COLUMNS = ['id', 'symbol', 'name', 'current_price', 'market_cap',
           'price_change_percentage_24h', 'ath', 'atl']

# CoinGecko's free public API has a fairly tight rate limit.
# If we get a 429 (Too Many Requests), we wait briefly and
# retry a couple of times before giving up, instead of failing
# immediately on the very first hiccup.
MAX_RETRIES = 2
DEFAULT_RETRY_WAIT_SECONDS = 8


def fetch_market_data(currency: str, per_page: int = 250):
    """
    Same API call & params as old_crypto_tracker.py:
    vs_currency, order=market_cap_desc, per_page=250, page=1
    Returns (DataFrame, error_message). error_message is None on success.

    If CoinGecko responds with 429 (rate limited), this retries a
    couple of times with a short wait in between, respecting the
    'Retry-After' header when CoinGecko provides one.
    """
    params = {
        'vs_currency': currency,
        'order': 'market_cap_desc',
        'per_page': per_page,
        'page': 1
    }

    attempt = 0
    while True:
        try:
            response = requests.get(API_URL, params=params, timeout=15)
        except requests.exceptions.RequestException as e:
            return None, f"Network error: {e}"

        if response.status_code == 200:
            data = response.json()
            if not data:
                return None, f"No data returned for currency '{currency}'."

            df = pd.DataFrame(data)
            df = df[COLUMNS]
            return df, None

        if response.status_code == 429 and attempt < MAX_RETRIES:
            # CoinGecko is rate-limiting us. Wait and retry.
            wait_seconds = DEFAULT_RETRY_WAIT_SECONDS
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    wait_seconds = max(1, int(float(retry_after)))
                except ValueError:
                    pass

            print(
                f"[RATE LIMIT] CoinGecko returned 429 for '{currency}'. "
                f"Retrying in {wait_seconds}s (attempt {attempt + 1}/{MAX_RETRIES})..."
            )
            time.sleep(wait_seconds)
            attempt += 1
            continue

        # Any other error, or retries exhausted: give up.
        return None, f"Connection failed. Error code: {response.status_code}"


def get_top_movers(df: pd.DataFrame, n: int = 10):
    """Same sorting logic as old_crypto_tracker.py."""
    top_negative = df.sort_values('price_change_percentage_24h').head(n)
    top_positive = df.sort_values('price_change_percentage_24h', ascending=False).head(n)
    return top_positive, top_negative


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Convert a DataFrame to CSV bytes, ready to send as a file download."""
    buffer = io.StringIO()
    df.to_csv(buffer, index=False)
    return buffer.getvalue().encode('utf-8')
