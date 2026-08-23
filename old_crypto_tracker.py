import requests
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime

# User input for multiple currencies
curr_input = input(
    "Enter currency codes separated by space "
    "(usd inr eur gbp jpy aud cad sgd rub cny chf): "
)
currencies = curr_input.lower().split()

# API info
url = 'https://api.coingecko.com/api/v3/coins/markets'

# Timestamp
today = datetime.now().strftime('%d-%m-%y_%H-%M-%S')

for currency in currencies:
    param = {
        'vs_currency': currency,
        'order': 'market_cap_desc',
        'per_page': 250,
        'page': 1
    }

    response = requests.get(url, params=param)

    if response.status_code == 200:
        data = response.json()
        df = pd.DataFrame(data)

        df = df[['id','symbol','name','current_price','market_cap',
                 'price_change_percentage_24h','ath','atl']]

        print(f"\nDetected Cryptocurrencies in {currency.upper()}:")
        print(df[['id','symbol','name','current_price']].head(20))

        # Save CSV
        df.to_csv(f'crypto_data_{currency}_{today}.csv', index=False)

        # Top gainers and losers
        top_negative_10 = df.sort_values('price_change_percentage_24h').head(10)

        top_positive_10 = df.sort_values(
            'price_change_percentage_24h',
            ascending=False
        ).head(10)

        top_negative_10.to_csv(
            f'top_negative_10_{currency}_{today}.csv',
            index=False
        )

        top_positive_10.to_csv(
            f'top_positive_10_{currency}_{today}.csv',
            index=False
        )

        # Top 10 losers graph
        plt.figure(figsize=(10,6))
        plt.bar(
            top_negative_10['symbol'],
            top_negative_10['price_change_percentage_24h'],
            color='red'
        )

        for i, v in enumerate(
            top_negative_10['price_change_percentage_24h']
        ):
            plt.text(
                i,
                v,
                f"{v:.2f}%",
                ha='center',
                va='bottom',
                fontsize=8
            )

        plt.title(
            f'Top 10 Cryptos with Highest Price Decrease (24h) in {currency.upper()}'
        )

        plt.xlabel('Symbol')
        plt.ylabel('Price Change (%)')
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.show()

        # Top 10 gainers graph
        plt.figure(figsize=(10,6))
        plt.bar(
            top_positive_10['symbol'],
            top_positive_10['price_change_percentage_24h'],
            color='green'
        )

        for i, v in enumerate(
            top_positive_10['price_change_percentage_24h']
        ):
            plt.text(
                i,
                v,
                f"{v:.2f}%",
                ha='center',
                va='bottom',
                fontsize=8
            )

        plt.title(
            f'Top 10 Cryptos with Highest Price Increase (24h) in {currency.upper()}'
        )

        plt.xlabel('Symbol')
        plt.ylabel('Price Change (%)')
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.show()

        print(f"Data & graphs for {currency.upper()} saved successfully!")

    else:
        print(
            f"Connection Failed for {currency.upper()}! "
            f"Error Code: {response.status_code}"
        )
