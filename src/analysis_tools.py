import uuid
from datetime import datetime
import statistics
from collections import Counter, defaultdict

from utils import load_storage, save_storage, get_prices_from_storage, _file_lock

TOOL_REGISTRY = {}

def tool(func):
    TOOL_REGISTRY[func.__name__] = func
    return func

@tool
def analyze_watchlist():
    """
    Analyze the watchlist and return insights.
    """

    data = load_storage()
    watchlist = data.get("watchlist", [])
    # Classify stocks
    classified_data = []
    for s in watchlist:
        price, ma20, ma50 = s["price"], s["ma20"], s["ma50"]

        if price > ma20 > ma50:
            trend = "uptrend"
        elif price < ma20 < ma50:
            trend = "downtrend"
        else:
            trend = "sideways"

        momentum = "positive" if price > ma20 else "negative" if price < ma20 else "neutral"

        classified_data.append({**s, "trend": trend, "momentum": momentum})

    #Aggregation
    total = len(classified_data)
    trend_counts = Counter(d["trend"] for d in classified_data)
    positive_today = sum(1 for d in classified_data if d["change"] > 0)
    above_ma20 = sum(1 for d in classified_data if d["price"] > d["ma20"])

    sector_perf = defaultdict(list)
    for d in classified_data:
        s = d.get("sector")
        if s!="Not Found":
            sector_perf[s].append(d.get("change", 0))
        else:
            sector_perf["Others"].append(d.get("change", 0))

    sector_avg = {
        k: round(sum(v)/len(v), 2) for k, v in sector_perf.items()
    }

    aggregation = {
        "total_stocks": total,
        "uptrend": trend_counts["uptrend"],
        "downtrend": trend_counts["downtrend"],
        "sideways": trend_counts["sideways"],
        "positive_today": positive_today,
        "above_ma20": above_ma20,
        "sector_perf": sector_avg
    }

    #Overall label (rule-based)
    up = aggregation["uptrend"]
    down = aggregation["downtrend"]
    total = aggregation["total_stocks"]

    if total > 0:
        if up / total > 0.6:
            label = "Bullish"
        elif down / total > 0.6:
            label = "Bearish"
        else:
            label = "Neutral"
    else:
        label = "Neutral"

    return {"aggregation": aggregation, "overall_label": label}

@tool
def calculate_volatility(symbol, window=30, prices=None):
    """
    How much price fluctuates using Standard deviation of daily returns (last N days)
    :param symbol: Stock ticker symbol.
    :param window: Number of days to consider (default 30).
    :param prices: Optional in-memory price list.
    :return: Standard deviation of returns in percentage.
    """
    if prices is None:
        prices = get_prices_from_storage(symbol)
    
    window_prices = prices[-window:]
    
    if len(window_prices) < 2:
        return 0.0
    
    # Calculate daily returns
    returns = []
    for i in range(1, len(window_prices)):
        if window_prices[i-1] == 0: continue
        ret = (window_prices[i] - window_prices[i-1]) / window_prices[i-1]
        returns.append(ret)

    
    if len(returns) < 2:
        return 0.0
        
    vol = statistics.stdev(returns)
    return round(vol * 100, 2)

@tool
def calculate_extremes(symbol, n_days=30, prices=None):
    """
    Biggest drop and spike in last n days using historical prices.
    :param symbol: Stock ticker symbol.
    :param n_days: Window size (default 30).
    :param prices: Optional in-memory price list.
    :return: dict with 'biggest_spike_pct' and 'biggest_drop_pct'.
    """
    if prices is None:
        prices = get_prices_from_storage(symbol)
        
    window = prices[-n_days:]
    
    if len(window) < 2:
        return {"biggest_spike_pct": 0.0, "biggest_drop_pct": 0.0}

        
    max_spike = 0.0
    max_drop = 0.0
    
    for i in range(1, len(window)):
        if window[i-1] == 0: continue
        change = (window[i] - window[i-1]) / window[i-1]
        if change > max_spike:
            max_spike = change
        if change < max_drop:
            max_drop = change
            
    return {
        "biggest_spike_pct": round(max_spike * 100, 2),
        "biggest_drop_pct": round(abs(max_drop) * 100, 2)
    }

@tool
def get_resistance(symbol, window=30, prices=None):
    """
    Resistance: recent max price in the given window.
    :param symbol: Stock ticker symbol.
    :param window: Window size (default 30).
    :param prices: Optional in-memory price list.
    :return: Max price in window.
    """
    if prices is None:
        prices = get_prices_from_storage(symbol)
    relevant = prices[-window:]
    return max(relevant) if relevant else 0.0

@tool
def get_support(symbol, window=30, prices=None):
    """
    Support: recent min price in the given window.
    :param symbol: Stock ticker symbol.
    :param window: Window size (default 30).
    :param prices: Optional in-memory price list.
    :return: Min price in window.
    """
    if prices is None:
        prices = get_prices_from_storage(symbol)
    relevant = prices[-window:]
    return min(relevant) if relevant else 0.0

@tool
def calculate_ma(prices, period):
    """
    Calculate Simple Moving Average for a given period.
    :param prices: List of historical prices.
    :param period: Period for MA calculation (e.g., 20, 50).
    :return: MA value or None if insufficient data.
    """
    if not prices or len(prices) < period:
        return None
    relevant = prices[-period:]
    return round(sum(relevant) / period, 2)

@tool
def set_alert(symbol: str, alert_type: str, direction: str, threshold: float, timeframe: str = '30d'):
    """
    Configures a smart alert for a specific stock.
    :param symbol: Stock ticker symbol.
    :param alert_type: Type of alert ('price_level', 'change', or 'volatility').
    :param direction: 'up' (for spike/target) or 'down' (for drop/target).
    :param threshold: The value or percentage to trigger the alert.
    :param timeframe: Time window for comparison ('active' for level, '7d', or '30d').
    :return: Confirmation message.
    """
    symbol = symbol.upper()
    data = load_storage()
    
    alert_rule = {
        "id": str(uuid.uuid4()),
        "symbol": symbol,
        "type": alert_type,
        "direction": direction,
        "threshold_value": threshold,
        "threshold_unit": 'price' if alert_type == 'price_level' else 'percent',
        "time_window": 'intraday' if timeframe == 'active' else timeframe,
        "confidence": 'medium',
        "source": 'agent',
        "created_at": datetime.now().isoformat()
    }
    
    found = False
    for item in data['watchlist']:
        if item['symbol'] == symbol:
            if 'alerts' not in item: item['alerts'] = []
            item['alerts'].append(alert_rule)
            found = True
            break
            
    if not found:
        return f"Could not set alert: {symbol} is not in your watchlist. Add it first!"
        
    save_storage(data)
    return f"Set {alert_type} alert for {symbol} when it goes {direction} beyond {threshold} ({timeframe})."
