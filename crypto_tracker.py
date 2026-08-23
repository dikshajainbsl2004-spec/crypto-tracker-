"""
=========================================================
 CRYPTOCURRENCY MARKET TRACKER
=========================================================

WHAT THIS PROJECT DOES (in simple words):
1. Asks the user which currencies they want (USD,INR,EUR,GBP,JPY,AUD,CAD,SGD,RUB,CNY,CHF, etc.)
2. Fetches LIVE data of top 250 cryptocurrencies from CoinGecko API
3. Saves the complete data as a CSV file
4. Finds Top 10 Gainers (price increased most in 24h)
   and Top 10 Losers (price decreased most in 24h)
5. Saves those as separate CSV files
6. Draws bar graphs (Green = Gainers, Red = Losers)
   and saves them as image files too, so you can use them
   directly in your PPT / report.

FLOW:
User Input --> API Call --> Data Processing --> CSV Storage --> Graph Output
=========================================================
"""

import requests
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
import os

# ---------------------------------------------------------
# CONFIGURATION (all constants kept together - easy to explain)
# ---------------------------------------------------------
API_URL = "https://api.coingecko.com/api/v3/coins/markets"
OUTPUT_FOLDER = "output"
COLUMNS_NEEDED = [
    'id', 'symbol', 'name', 'current_price',
    'market_cap', 'price_change_percentage_24h', 'ath', 'atl'
]


def get_user_currencies():
    """Step 1: Ask user which currencies they want data in."""
    curr_input = input(
        "Enter currency codes separated by space (usd inr eur gbp, etc.): "
    )
    return curr_input.lower().split()


def fetch_crypto_data(currency):
    """
    Step 2: Call the CoinGecko API and get top 250 cryptocurrencies
    for the given currency (e.g. usd, inr).
    Returns a pandas DataFrame, or None if the request failed.
    """
    params = {
        'vs_currency': currency,
        'order': 'market_cap_desc',
        'per_page': 250,
        'page': 1
    }
    try:
        response = requests.get(API_URL, params=params, timeout=15)
    except requests.exceptions.RequestException as e:
        print(f"Network error for {currency.upper()}: {e}")
        return None

    if response.status_code != 200:
        print(f"Connection Failed for {currency.upper()}! Error Code: {response.status_code}")
        return None

    data = response.json()
    df = pd.DataFrame(data)

    # Keep only the columns we actually need
    df = df[COLUMNS_NEEDED]
    return df


def save_csv(df, filename):
    """Step 3: Save any DataFrame as a CSV file inside the output folder."""
    path = os.path.join(OUTPUT_FOLDER, filename)
    df.to_csv(path, index=False)
    print(f"Saved: {path}")


def get_top_gainers_losers(df, n=10):
    """
    Step 4: Sort the data by 24h price change percentage.
    Returns (top_losers, top_gainers) as separate DataFrames.
    """
    top_losers = df.sort_values('price_change_percentage_24h').head(n)
    top_gainers = df.sort_values('price_change_percentage_24h', ascending=False).head(n)
    return top_losers, top_gainers


def plot_bar_chart(df, currency, title, color, filename):
    """
    Step 5: Draw a bar chart for the given DataFrame
    (used for both gainers and losers) and save it as an image.
    """
    plt.figure(figsize=(10, 6))
    plt.bar(df['symbol'], df['price_change_percentage_24h'], color=color)

    # show % value on top of every bar
    for i, value in enumerate(df['price_change_percentage_24h']):
        plt.text(i, value, f"{value:.2f}%", ha='center', va='bottom', fontsize=8)

    plt.title(f"{title} in {currency.upper()}")
    plt.xlabel('Symbol')
    plt.ylabel('Price Change (%)')
    plt.xticks(rotation=45)
    plt.tight_layout()

    path = os.path.join(OUTPUT_FOLDER, filename)
    plt.savefig(path)   # saved as image -> directly usable in PPT
    print(f"Graph saved: {path}")
    plt.show()           # keep the graph window open until closed manually
    plt.close()


def process_currency(currency, timestamp):
    """
    Runs the full pipeline for ONE currency:
    fetch -> save full data -> find gainers/losers -> save -> plot
    """
    print(f"\nFetching data for {currency.upper()} ...")
    df = fetch_crypto_data(currency)

    if df is None:
        return  # error already printed inside fetch_crypto_data

    print(f"Detected Cryptocurrencies in {currency.upper()}:")
    print(df[['id', 'symbol', 'name', 'current_price']].head(20))

    # Save full data
    save_csv(df, f"crypto_data_{currency}_{timestamp}.csv")

    # Top 10 gainers & losers
    top_losers, top_gainers = get_top_gainers_losers(df)
    save_csv(top_losers, f"top_negative_10_{currency}_{timestamp}.csv")
    save_csv(top_gainers, f"top_positive_10_{currency}_{timestamp}.csv")

    # Graphs
    plot_bar_chart(
        top_losers, currency,
        "Top 10 Cryptos with Highest Price Decrease (24h)",
        color='red',
        filename=f"top_losers_{currency}_{timestamp}.png"
    )
    plot_bar_chart(
        top_gainers, currency,
        "Top 10 Cryptos with Highest Price Increase (24h)",
        color='green',
        filename=f"top_gainers_{currency}_{timestamp}.png"
    )

    print(f"Data & graphs for {currency.upper()} saved successfully!")


def main():
    """Main entry point of the project."""
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    currencies = get_user_currencies()
    timestamp = datetime.now().strftime('%d-%m-%y_%H-%M-%S')

    for currency in currencies:
        process_currency(currency, timestamp)


if __name__ == "__main__":
    main()
