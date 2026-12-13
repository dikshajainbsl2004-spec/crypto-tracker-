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
import requests
import pandas as pd

# Same API endpoint used in old_crypto_tracker.py
API_URL = "https://api.coingecko.com/api/v3/coins/markets"

# Same columns kept in old_crypto_tracker.py
COLUMNS = ['id', 'symbol', 'name', 'current_price', 'market_cap',
           'price_change_percentage_24h', 'ath', 'atl']

# Do not sleep/retry inside a web request on HTTP 429. The Flask
# cache layer will serve the last known-good data when available.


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

    try:
        response = requests.get(API_URL, params=params, timeout=12)
    except requests.exceptions.RequestException as e:
        return None, f"Network error: {e}"

    if response.status_code == 200:
        try:
            data = response.json()
        except ValueError:
            return None, "CoinGecko returned invalid JSON."
        if not data:
            return None, f"No data returned for currency '{currency}'."

        df = pd.DataFrame(data)
        missing = [column for column in COLUMNS if column not in df.columns]
        if missing:
            return None, "CoinGecko response is missing expected market fields."
        return df[COLUMNS], None

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "unknown")
        print(f"[RATE LIMIT] CoinGecko returned 429 for '{currency}'. Retry-After: {retry_after}. Serving cached data when available.")
        return None, f"CoinGecko rate limit reached for '{currency}'. Please try again later."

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
