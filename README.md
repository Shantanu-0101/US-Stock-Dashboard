# US Stock Dashboard

A one-page Streamlit app for 6 US-listed stocks, with two boxes side by side:

- **Intraday Prices**: today's price for a stock, refreshed on demand, with its % change since the market opened and a chart of the day.
- **Stock Chatbot**: ask a question in plain English, for example *"Will Infosys grow in the next 5 years?"*. The app calculates the numbers from 10 years of daily prices and an AI model turns them into a short answer.

Behind the app, a Jupyter notebook (`EDA.ipynb`) collects 10 years of daily prices, cleans them and explores them with 7 charts. The full write-up is in [`report.pdf`](report.pdf).

![The app: Intraday Prices on the left, Stock Chatbot on the right](US_Stock_Dashboard_Mockup.png)

> Based on past prices only, not financial advice.

## The stocks

| Ticker | Company |
|---|---|
| AAPL | Apple |
| MSFT | Microsoft |
| TSLA | Tesla |
| NVDA | NVIDIA |
| AMZN | Amazon |
| INFY | Infosys (its NYSE listing) |

## How it works

1. **Data collection** (notebook): one call per stock to the Twelve Data API for about 2,520 trading days (10 years), saved untouched as `data/raw_daily.csv`.
2. **Cleaning** (notebook): fix types, sort, check for gaps, duplicates and stock splits, then add daily return and 50/200-day moving averages. Saved as `data/clean_daily.csv`.
3. **EDA** (notebook): price trends, growth of $100, CAGR, return spread, correlation, risk vs return and biggest fall, ending with key findings.
4. **App** (`app.py`):
   - The price box asks Twelve Data for the latest session's 5-minute prices. Results are kept for 60 seconds to stay inside the free limits; **🔄 Refresh** fetches again.
   - The chatbot finds the company in your question (by name or ticker; if none, it uses the stock picked on the left). It then calculates growth (CAGR), recent returns, volatility, biggest fall and every past 5-year outcome with pandas, and sends only those facts to the AI model. The model is told to answer from the facts alone. Click **Numbers used** under an answer to see them.

US market hours are 8:00 pm to 2:30 am IST (November to March) and 7:00 pm to 1:30 am IST (March to November). Outside them the app shows the last session's prices.

## Tools (all free)

| Tool | Used for |
|---|---|
| [Twelve Data API](https://twelvedata.com) | Daily and intraday stock prices (free plan: 800 calls a day, 8 a minute) |
| [Groq API](https://console.groq.com) | The chatbot's AI model (`openai/gpt-oss-120b`) |
| Python 3.11+ with `requests`, `pandas`, `numpy` | Calling the API and working with tables |
| `matplotlib`, `seaborn`, Jupyter | Charts in the notebook |
| `streamlit`, `plotly` | The web app and its chart |
| `groq`, `python-dotenv` | The AI call and reading keys from `.env` |

## Files

```
data/raw_daily.csv     10 years of daily prices, straight from the API
data/clean_daily.csv   the same after cleaning (used by the chatbot)
EDA.ipynb              data collection, cleaning and EDA
app.py                 the Streamlit app
requirements.txt       Python packages
.env.example           the API key names, with empty values
US_Stock_Dashboard_Mockup.png   screenshot of the app
report.pdf             project report: business and project understanding,
                       architecture, flowchart and results
```

## Setup

1. Create a virtual environment and install the packages:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Get two free API keys, from [twelvedata.com](https://twelvedata.com) and [console.groq.com](https://console.groq.com).
3. Copy `.env.example` to `.env` and paste the keys in:

   ```
   TWELVE_DATA_API_KEY=your_key_here
   GROQ_API_KEY=your_key_here
   ```

   `.env` is listed in `.gitignore`, so the keys are never committed.

## Run

The cleaned data is already in `data/`, so you can start the app straight away:

```powershell
streamlit run app.py
```

To redo the data collection and analysis, open the notebook and run all cells (this uses 6 Twelve Data calls):

```powershell
jupyter notebook EDA.ipynb
```

## If something goes wrong

- **"Could not load prices"**: check `TWELVE_DATA_API_KEY` in `.env`, or wait a minute, because the free plan allows 8 calls a minute.
- **"Sorry, I could not reach the chatbot"**: check `GROQ_API_KEY` in `.env`.
- **"Market closed: showing the last session"**: this is normal outside US market hours.
