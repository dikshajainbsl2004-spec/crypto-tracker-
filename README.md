# CryptoTracker — Cryptocurrency Market Intelligence Dashboard

A professional, responsive web dashboard built **on top of** the original
`old_crypto_tracker.py` script. The original script is **untouched** — this
is a separate, new layer that reuses the exact same CoinGecko API logic.

## Project Structure

```
crypto-market-app/
├── old_crypto_tracker.py   <- YOUR ORIGINAL SCRIPT (unchanged, untouched)
├── crypto_tracker.py       <- refactored terminal version (from earlier version of the project)
├── crypto_service.py       <- NEW: reusable functions (same API, same logic) for the web app
├── app.py                  <- NEW: Flask backend, exposes /api/... endpoints
├── requirements.txt
├── templates/
│   └── index.html          <- dashboard page
└── static/
    ├── css/style.css       <- dark theme, glassmorphism styling
    └── js/app.js            <- fetches API data, renders charts/tables
```

## How It Works (for your viva)

1. **`old_crypto_tracker.py`** — your original terminal script. Not touched at all.
2. **`crypto_service.py`** — a small helper file that has the *same* API call,
   the *same* columns, and the *same* gainers/losers sorting logic as your
   original script — just wrapped in functions so a web server can call it.
3. **`app.py`** — a Flask web server. It has 4 API routes:
   - `/api/crypto?currency=usd` → full market data (top 250 coins) as JSON
   - `/api/gainers?currency=usd` → top 10 gainers as JSON
   - `/api/losers?currency=usd` → top 10 losers as JSON
   - `/api/export?currency=usd&type=all|gainers|losers` → downloads a CSV
4. **`index.html` + `style.css` + `app.js`** — the actual webpage. The
   JavaScript calls the API routes above using `fetch()`, then draws the
   charts (using Chart.js) and tables on screen.

**Flow:** Browser → JavaScript (`app.js`) → Flask API (`app.py`) →
`crypto_service.py` → CoinGecko API → back up the chain → rendered on screen.

## Features
- Sidebar navigation: Dashboard, Trending, Top Gainers, Top Losers, Market, Analytics
- Currency selector (USD/INR/EUR/GBP/JPY/AUD/CAD/SGD/RUB/CNY/CHF)
- Dashboard summary cards (BTC price, ETH price, top gainer, top loser, etc.)
- Top Gainers & Top Losers pages with interactive Chart.js bar charts
- Full market data table with search, column sorting, and pagination
- CSV export button on Gainers, Losers, and Market pages
- Refresh button with loading state, toast notifications for errors
- Fully responsive — sidebar collapses into a mobile menu on small screens

## How to Run

```bash
cd crypto-market-app
pip install -r requirements.txt
python app.py
```

Then open your browser at: **http://127.0.0.1:5000**

## Notes
- This needs an active internet connection (it calls the live CoinGecko API).
- If you still want the original terminal-only experience, `old_crypto_tracker.py`
  works exactly as before — just run `python old_crypto_tracker.py`.
