"""
crypto_service.py
=================
CoinGecko API helper for the Flask backend.
The original old_crypto_tracker.py is intentionally untouched.
"""
import io
import requests
import pandas as pd

API_URL = "https://api.coingecko.com/api/v3/coins/markets"
COLUMNS = [
    "id", "symbol", "name", "current_price", "market_cap",
    "price_change_percentage_24h", "ath", "atl"
]

def fetch_market_data(currency: str, per_page: int = 250):
    """
    Fetch market data without sleeping/retrying inside a web request.
    A 429 is returned immediately so app.py can serve stale cached data
    rather than tying up a Gunicorn worker for Retry-After seconds.
    """
    params = {
        "vs_currency": currency,
        "order": "market_cap_desc",
        "per_page": per_page,
        "page": 1
    }

    try:
        response = requests.get(API_URL, params=params, timeout=(5, 12))
    except requests.exceptions.RequestException as exc:
        return None, f"Network error: {exc}"

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "unknown")
        return None, (
            f"CoinGecko rate limit reached for '{currency}'. "
            f"Retry-After: {retry_after}. Existing cached data will be used when available."
        )

    if response.status_code != 200:
        return None, f"Connection failed. Error code: {response.status_code}"

    try:
        data = response.json()
    except ValueError:
        return None, "CoinGecko returned an invalid JSON response."

    if not isinstance(data, list) or not data:
        return None, f"No data returned for currency '{currency}'."

    df = pd.DataFrame(data)
    missing = [column for column in COLUMNS if column not in df.columns]
    if missing:
        return None, "CoinGecko response is missing fields: " + ", ".join(missing)

    return df[COLUMNS], None


def get_top_movers(df: pd.DataFrame, n: int = 10):
    top_negative = df.sort_values("price_change_percentage_24h").head(n)
    top_positive = df.sort_values(
        "price_change_percentage_24h", ascending=False
    ).head(n)
    return top_positive, top_negative


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    buffer = io.StringIO()
    df.to_csv(buffer, index=False)
    return buffer.getvalue().encode("utf-8")
