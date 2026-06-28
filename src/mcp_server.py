"""
MCP server

Covers the core MCP building blocks in one file:
  1. Tools              — metrics
  2. DB File CRUD       — read_watchlist / write_to_watchlist / delete_from_watchlist / delete_db (sandboxed)
  3. Prompts            — reusable prompt templates

Run:
  # stdio (how an MCP client launches it)
  python mcp_server.py

  # dev inspector
  mcp dev mcp_server.py

Install:
  pip install "mcp[cli]" requests
"""

from __future__ import annotations

import sys
import os

# Mitigate VSCode / Windows Terminal broken pipe bugs where stderr inherits as a Bad File Descriptor
log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.log")
sys.stderr = open(log_path, "a", encoding="utf-8", buffering=1)

# Ensure the current directory (src) is in sys.path for local imports
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

import shutil
import time
import json
from datetime import datetime
from pathlib import Path
import statistics
import requests, httpx
from mcp.server.fastmcp import FastMCP, Image

# Import from app.py
try:
    from app import fetch_quote_finnhub, fetch_quote_yahoo, fetch_sector_finnhub, fetch_sector_yahoo, fetch_history_yahoo
except ImportError:
    # Fallback for different execution contexts
    import sys
    sys.path.append(os.getcwd())
    from app import fetch_quote_finnhub, fetch_quote_yahoo, fetch_sector_finnhub, fetch_sector_yahoo, fetch_history_yahoo

mcp = FastMCP("InvestTrackMCP")

SANDBOX = Path(__file__).parent / "sandbox"
SANDBOX.mkdir(exist_ok=True)

def _safe_path(relative: str | None) -> Path:
    """Resolve `relative` inside SANDBOX and refuse anything that escapes."""
    if relative is None:
        relative = ""
    p = (SANDBOX / str(relative)).resolve()
    if SANDBOX.resolve() not in p.parents and p != SANDBOX.resolve():
        raise ValueError(f"Path '{relative}' escapes the sandbox")
    return p

# ===========================================================================
# 0. HELPERS
# ===========================================================================

def get_prices_from_storage(symbol: str, path: str = "watchlist.json") -> list[float]:
    """Helper to fetch historical closes from the sandbox storage."""
    p = _safe_path(path)
    if not p.exists():
        return []
    try:
        with open(p, 'r') as f:
            data = json.load(f)
        cache = data.get("historicalCache", {})
        # Exact match first
        hist = cache.get(symbol.upper())
        if not hist:
            # Try searching keys if exact match fails
            for k, v in cache.items():
                if k.upper().startswith(symbol.upper()):
                    hist = v
                    break
        return hist.get("closes", []) if hist else []
    except Exception:
        return []

# ===========================================================================
# 1. TOOLS
# ===========================================================================

@mcp.tool()
def calculate_volatility(symbol: str, window: int = 30, prices: any = None) -> float:
    """
    How much price fluctuates using Standard deviation of daily returns (last N days)
    :param symbol: Stock ticker symbol.
    :param window: Number of days to consider (default 30).
    :param prices: Optional in-memory price list (list of floats).
    :return: Standard deviation of returns in percentage.
    """
    window = int(window)
    if not prices:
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

@mcp.tool()
def calculate_extremes(symbol: str, n_days: int = 30, prices: any = None) -> dict:
    """
    Biggest drop and spike in last n days using historical prices.
    :param symbol: Stock ticker symbol.
    :param n_days: Window size (default 30).
    :param prices: Optional in-memory price list (list of floats).
    :return: dict with 'biggest_spike_pct' and 'biggest_drop_pct'.
    """
    n_days = int(n_days)
    if not prices:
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

@mcp.tool()
def get_resistance(symbol: str, window: int = 30, prices: any = None) -> float:
    """
    Resistance: recent max price in the given window.
    :param symbol: Stock ticker symbol.
    :param window: Window size (default 30).
    :param prices: Optional in-memory price list (list of floats).
    :return: Max price in window.
    """
    window = int(window)
    if not prices:
        prices = get_prices_from_storage(symbol)
    relevant = prices[-window:]
    return round(max(relevant),2) if relevant else 0.0

@mcp.tool()
def get_support(symbol: str, window: int = 30, prices: any = None) -> float:
    """
    Support: recent min price in the given window.
    :param symbol: Stock ticker symbol.
    :param window: Window size (default 30).
    :param prices: Optional in-memory price list (list of floats).
    :return: Min price in window.
    """
    window = int(window)
    if not prices:
        prices = get_prices_from_storage(symbol)
    relevant = prices[-window:]
    return round(min(relevant),2) if relevant else 0.0

@mcp.tool()
def calculate_ma(symbol: str, period: int = 20, prices: any = None) -> float:
    """
    Calculate Simple Moving Average for a given period.
    :param symbol: Stock ticker symbol.
    :param period: Period for MA calculation (e.g., 20, 50).
    :param prices: Optional in-memory price list (list of floats).
    :return: MA value or None if insufficient data.
    """
    period = int(period)
    if not prices:
        prices = get_prices_from_storage(symbol)
        
    if not prices or len(prices) < period:
        return None
    relevant = prices[-period:]
    return round(sum(relevant) / period, 2)

# ===========================================================================
# 2. FILE CRUD
# ===========================================================================

@mcp.tool()
def list_dbs(subdir: str = "") -> list[str]:
    """List files and folders inside the sandbox (optionally under subdir)."""
    target = _safe_path(subdir) if subdir else SANDBOX
    return sorted(str(p.relative_to(SANDBOX)) for p in target.iterdir())

@mcp.tool()
def create_db(dbname: str) -> str:
    """Create a new db file with the given name."""
    target = _safe_path(dbname)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, 'w') as f:
        json.dump({"watchlist": []}, f, indent=2)
    return f"Created db file: {dbname}"

@mcp.tool()
def read_watchlist(path: str) -> list:
    """Read the db file and return stocks present in the watchlist"""
    stocks = []
    p = _safe_path(path)
    if not p.exists() or p.stat().st_size == 0:
        return []
        
    try:
        with open(p, 'r', encoding="utf-8") as f:
            data = json.load(f)
            watchlist = data.get("watchlist", [])
        
        for item in watchlist:
            stocks.append(item["symbol"].upper())
    except:
        return []
        
    return stocks

@mcp.tool()
async def write_to_watchlist(path: str, symbol: str) -> dict:
    """Add stock to watchlist by creating/overwriting the db file."""
    p = _safe_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)

    data = {"watchlist": []}
    if p.exists() and p.stat().st_size > 0:
        try:
            with open(p, 'r', encoding="utf-8") as f:
                data = json.load(f)
        except:
            pass
    
    existing = next((i for i in data['watchlist'] if i['symbol'] == symbol), None)
    if existing:
        return {
            "already_exists": True,
            "message": f"{symbol} is already in your watchlist — skipping fetch, using existing data.",
            "symbol": existing["symbol"],
            "price": existing.get("price"),
            "sector": existing.get("sector"),
        }

    # Fetch data
    api_key = data.get('apiKey')
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers={'User-Agent': 'Mozilla/5.0'}) as client:
        res = await fetch_quote_finnhub(symbol, api_key, client=client)
        if 'error' in res:
            res = await fetch_quote_yahoo(symbol, client=client)            
        if 'error' in res:
            return {"error": f"Symbol '{symbol}' not found on global exchanges. Tried suffixes: .NS, .BO, .L, etc."}            
        final_symbol = res.get('symbol', symbol) # Might have a suffix now

        # Check duplicate again with discovered symbol (in case of NDAQ -> NDAQ.NS etc)
        if any(i['symbol'] == final_symbol for i in data['watchlist']):
             return {"error": f"{final_symbol} is already in your watchlist."}

        # Create fully populated item
        new_item = {
            "symbol": final_symbol,
            "name": res.get('name', final_symbol),
            "price": res['c'],
            "change": res['d'],
            "changePct": f"{res['dp']:.2f}%" if res.get('dp') is not None else "0%",
            "prevClose": res['pc'],
            "lastUpdated": datetime.now().isoformat(),
            "currency": res.get('currency', 'USD'),
            "sector": (await fetch_sector_finnhub(final_symbol, api_key, client=client)) or (await fetch_sector_yahoo(final_symbol, client=client)),
            "alerts": []
        }

        history = await fetch_history_yahoo(final_symbol, client=client)
        if "historicalCache" not in data:
            data["historicalCache"] = {}
        if history:
            data['historicalCache'][final_symbol] = {**history, "fetchedAt": time.time()}
            print(f"STORED HISTORY for {final_symbol}: {len(history.get('closes', []))} points", file=sys.stderr)
        else:
            print(f"FAILED TO FETCH HISTORY for {final_symbol}", file=sys.stderr)
    data['watchlist'].append(new_item)
    try:
        with open(_safe_path(path), 'w') as f:
            json.dump(data, f, indent=2)
        return {"message": f"Added {symbol} to watchlist."}
    except Exception as e:
        return {"error": f"Error saving storage: {e}"}

@mcp.tool()
def save_advanced_metrics(path: str, symbol: str, metrics: any) -> str:
    """
    Save calculated financial metrics to a specific symbol in the watchlist.
    :param path: DB file name (e.g. 'watchlist.json')
    :param symbol: Stock ticker symbol.
    :param metrics: Dictionary or JSON string of metrics.
    """
    p = _safe_path(path)
    if not p.exists():
        return f"Error: DB file {path} does not exist."
        
    try:
        if isinstance(metrics, str):
            # LLMs sometimes use single quotes in JSON-like structures
            sanitized = metrics.replace("'", '"')
            metrics = json.loads(sanitized)
    except Exception as e:
        return f"Error: Could not parse metrics as JSON: {e}. Provided: {metrics}"

    if not isinstance(metrics, dict):
        return f"Error: Metrics MUST be a dictionary or JSON object. Got {type(metrics)}"

    with open(p, 'r') as f:
        data = json.load(f)
    
    found = False
    target_sym = symbol.upper()
    for item in data.get('watchlist', []):
        if item['symbol'].upper() == target_sym:
            item.update(metrics)
            found = True
            break
            
    if not found:
        return f"Error: Symbol {symbol} not found in watchlist. Available: {[i['symbol'] for i in data.get('watchlist', [])]}"
        
    with open(p, 'w') as f:
        json.dump(data, f, indent=2)
    return f"Successfully updated metrics for {symbol}."

@mcp.tool()
def delete_from_watchlist(path: str, symbol: str) -> str:
    """Delete a stock from watchlist"""
    p = _safe_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)

    with open(_safe_path(path), 'r') as f:
        data = json.load(f)

    data['watchlist'] = [i for i in data['watchlist'] if i['symbol'] != symbol]
    with open(_safe_path(path), 'w') as f:
        json.dump(data, f, indent=2)
    return f"Deleted {symbol} from watchlist."

@mcp.tool()
def delete_db(path: str) -> str:
    """Delete a db file from the sandbox."""
    p = _safe_path(path)
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
    return f"Deleted {path}"

# ===========================================================================
# 3. PROMPTS — reusable templates
# ===========================================================================

@mcp.prompt()
def review_code(code: str) -> str:
    """Ask the model to review a block of code."""
    return f"Please review this code and point out bugs, smells, and fixes:\n\n{code}"

@mcp.prompt()
def build_ui(code: str) -> str:
    """Ask the model to build a UI for the given code."""
    return f"Please build a UI for the given code:\n\n{code}"


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"STARTING — sandbox at {SANDBOX}", file=sys.stderr)
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "dev":
            mcp.run()
        else:
            mcp.run(transport="stdio")
    except BaseException as e:
        import traceback
        traceback.print_exc(file=sys.stderr)
        raise
