import os
import re
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv
from groq import Groq, GroqError

load_dotenv()
TWELVE_DATA_API_KEY = os.getenv("TWELVE_DATA_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

TICKERS = {
    "AAPL": "Apple",
    "MSFT": "Microsoft",
    "TSLA": "Tesla",
    "NVDA": "NVIDIA",
    "AMZN": "Amazon",
    "INFY": "Infosys",
}
COLORS = {
    "AAPL": "#257de0",
    "MSFT": "#f47230",
    "TSLA": "#00b894",
    "NVDA": "#f2a600",
    "AMZN": "#ee7fac",
    "INFY": "#008a17",
}
IST = "Asia/Kolkata"
GROQ_MODEL = "openai/gpt-oss-120b"
SYSTEM_PROMPT = (
    "You are a stock data assistant. Answer only from the facts given. "
    "Use plain language, under 120 words. Never say a stock will definitely rise or fall. "
    'End with: "Based on past prices only, not financial advice."'
)


# ---------- Left box: intraday prices ----------

@st.cache_data(ttl=60, show_spinner="Fetching prices...")
def get_intraday(ticker):
    """The latest trading session's 5-minute prices for one stock, with times in IST."""
    params = {"symbol": ticker, "interval": "5min", "outputsize": 78}
    if ticker == "INFY":
        params["exchange"] = "NYSE"

    # The key goes in the header, so it never appears in an error message.
    headers = {"Authorization": f"apikey {TWELVE_DATA_API_KEY}"}
    response = requests.get("https://api.twelvedata.com/time_series",
                            params=params, headers=headers, timeout=15)
    data = response.json()
    if data.get("status") != "ok":
        raise ValueError(data.get("message", "unknown API error"))

    bars = pd.DataFrame(data["values"])
    bars["Time"] = pd.to_datetime(bars["datetime"]).dt.tz_localize(data["meta"]["exchange_timezone"])
    bars["Open"] = pd.to_numeric(bars["open"])
    bars["Close"] = pd.to_numeric(bars["close"])
    bars = bars.sort_values("Time")

    # 78 bars can reach back into the day before, so keep only the latest session (New York date).
    session_day = bars["Time"].dt.date.iloc[-1]
    bars = bars[bars["Time"].dt.date == session_day].copy()
    bars["Time"] = bars["Time"].dt.tz_convert(IST)

    fetched_at = pd.Timestamp.now(tz=IST)
    return bars[["Time", "Open", "Close"]], fetched_at


def show_intraday(ticker):
    """The latest price, its change since the session opened, and a chart of the session."""
    try:
        bars, fetched_at = get_intraday(ticker)
    except (ValueError, requests.RequestException) as error:
        st.error(f"Could not load prices for {ticker}: {error}")
        st.caption("Check TWELVE_DATA_API_KEY in .env, or wait a minute: "
                   "the free plan allows 8 calls per minute.")
        return

    latest = bars["Close"].iloc[-1]
    change = (latest / bars["Open"].iloc[0] - 1) * 100
    st.metric(f"{TICKERS[ticker]} ({ticker})", f"${latest:,.2f}",
              f"{change:+.2f}% since the session opened")

    chart = go.Figure(go.Scatter(
        x=bars["Time"].dt.tz_localize(None),  # plain IST clock times for the chart
        y=bars["Close"],
        mode="lines",
        line={"color": COLORS[ticker], "width": 2},
        hovertemplate="%{x|%d %b, %I:%M %p} IST<br>$%{y:,.2f}<extra></extra>",
    ))
    chart.update_layout(height=330, margin={"l": 10, "r": 10, "t": 10, "b": 10},
                        xaxis_title="Time (IST)", yaxis_tickprefix="$")
    st.plotly_chart(chart)

    last_bar = bars["Time"].iloc[-1]
    market_note = ""
    if fetched_at - last_bar > pd.Timedelta(minutes=15):
        market_note = " Market closed: showing the last session."
    st.caption(f"Last price at {last_bar:%d %b, %I:%M %p} IST, "
               f"fetched at {fetched_at:%I:%M:%S %p} IST.{market_note}")


# ---------- Right box: stock chatbot ----------

@st.cache_data
def load_daily():
    return pd.read_csv("data/clean_daily.csv", parse_dates=["Date"])


def find_tickers(question, selected):
    """The stocks named in the question, by ticker or company name. If none, the selected stock."""
    text = question.lower()
    found = [ticker for ticker, name in TICKERS.items()
             if re.search(rf"\b({ticker.lower()}|{name.lower()})\b", text)]
    return found or [selected]


def stock_facts(ticker):
    """Facts about one stock, calculated from the clean daily prices."""
    stock = load_daily().query("Ticker == @ticker").set_index("Date")
    close = stock["Close"]
    start, end = close.index[0], close.index[-1]

    years = (end - start).days / 365.25
    cagr = ((close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1) * 100

    recent = []
    for n in [1, 3, 5]:
        past_price = close[: end - pd.DateOffset(years=n)].iloc[-1]
        recent.append(f"{n} year{'s' if n > 1 else ''}: {(close.iloc[-1] / past_price - 1) * 100:+.1f}%")

    volatility = stock["Daily_Return_%"].std() * np.sqrt(252)

    drawdown = (close / close.cummax() - 1) * 100
    low_day = drawdown.idxmin()
    high_day = close[:low_day].idxmax()

    # Every past 5-year window (1,260 trading days): what $100 became.
    five_years = 252 * 5
    windows = (close.shift(-five_years) / close * 100).dropna()
    lost_share = (windows < 100).mean() * 100

    return "\n".join([
        f"{TICKERS[ticker]} ({ticker}), daily prices from {start:%d %b %Y} to {end:%d %b %Y}:",
        f"- Latest close: ${close.iloc[-1]:,.2f} on {end:%d %b %Y}",
        f"- Yearly growth (CAGR) over {years:.1f} years: {cagr:.1f}%",
        f"- Return over the last {', '.join(recent)}",
        f"- Annual volatility: {volatility:.1f}%",
        f"- Biggest fall: {drawdown.min():.1f}% (high on {high_day:%d %b %Y}, low on {low_day:%d %b %Y})",
        f"- 5-year scenarios: across {len(windows):,} past 5-year windows, $100 became "
        f"${windows.min():,.0f} at worst, ${windows.median():,.0f} in the middle (median) "
        f"and ${windows.max():,.0f} at best. {lost_share:.0f}% of the windows lost money.",
        "- Prices are split-adjusted. Returns leave out dividends.",
    ])


def ask_groq(question, facts):
    client = Groq(api_key=GROQ_API_KEY)
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Facts:\n{facts}\n\nQuestion: {question}"},
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content


def answer(question, selected):
    """Find the stocks, calculate their facts, and ask Groq. Returns a chat message."""
    facts = "\n\n".join(stock_facts(ticker) for ticker in find_tickers(question, selected))
    try:
        text = ask_groq(question, facts)
    except GroqError as error:
        text = (f"Sorry, I could not reach the chatbot ({type(error).__name__}). "
                "Check GROQ_API_KEY in .env and try again.")
    return {"role": "assistant", "content": text, "facts": facts}


def show_message(message):
    with st.chat_message(message["role"]):
        st.markdown(message["content"].replace("$", r"\$"))  # "$" would start a formula
        if "facts" in message:
            with st.expander("Numbers used"):
                st.text(message["facts"])


# ---------- The page ----------

st.set_page_config(page_title="US Stock Dashboard", page_icon="📈", layout="wide")
st.title("📈 US Stock Dashboard")
st.caption("Live intraday prices and a chatbot for 6 US-listed stocks. "
           "Based on past prices only, not financial advice.")

if "messages" not in st.session_state:
    st.session_state.messages = []

left, right = st.columns(2)

with left:
    with st.container(border=True):
        st.subheader("Intraday Prices")
        pick, refresh = st.columns([3, 1], vertical_alignment="bottom")
        ticker = pick.selectbox("Stock", list(TICKERS),
                                format_func=lambda t: f"{t} — {TICKERS[t]}")
        if refresh.button("🔄 Refresh"):
            get_intraday.clear()
        show_intraday(ticker)

with right:
    with st.container(border=True):
        st.subheader("Stock Chatbot")
        history = st.container(height=470, border=False)
        question = st.chat_input("Ask about a stock, e.g. Will Infosys grow in the next 5 years?")

        with history:
            if not st.session_state.messages and not question:
                st.caption("Ask about any of the 6 stocks by name or ticker. If you name none, "
                           "I use the stock picked on the left. Answers use 10 years of daily prices.")
            for message in st.session_state.messages:
                show_message(message)

            if question:
                user_message = {"role": "user", "content": question}
                show_message(user_message)
                st.session_state.messages.append(user_message)

                with st.spinner("Calculating the numbers and asking the chatbot..."):
                    reply = answer(question, ticker)
                show_message(reply)
                st.session_state.messages.append(reply)
