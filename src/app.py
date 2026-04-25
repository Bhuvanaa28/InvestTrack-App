import json
import os
import time
import uuid
import asyncio
import httpx
import urllib.parse
from datetime import datetime
from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from apscheduler.schedulers.background import BackgroundScheduler
import analysis_tools as tools
from analysis_tools import TOOL_REGISTRY, set_alert, calculate_ma
from utils import load_storage, save_storage, BASE_DIR
from agent import run_agent

app = Flask(__name__, 
            template_folder=os.path.join(BASE_DIR, 'templates'),
            static_folder=os.path.join(BASE_DIR, 'static'))
CORS(app)

FINNHUB_BASE = 'https://finnhub.io/api/v1'

async def fetch_quote_finnhub(symbol, api_key, client=None):
    # Finnhub usually handles ^ index prefixes differently or not at all, 
    # so we encode it just in case, but keep in mind indices might fail here.
    encoded_symbol = urllib.parse.quote(symbol)
    url = f"{FINNHUB_BASE}/quote?symbol={encoded_symbol}&token={api_key}"
    should_close = False
    if client is None:
        client = httpx.AsyncClient(timeout=10.0)
        should_close = True
        
    try:
        res = await client.get(url, follow_redirects=True)
        if res.status_code == 403: return {"error": "Premium required"}
        if res.status_code == 429: return {"error": "Rate limit hit"}
        data = res.json()
        if data.get('c') == 0 and (data.get('pc') == 0 or data.get('pc') is None):
            return {"error": "Symbol not found"}
        return data
    except Exception as e:
        return {"error": str(e)}
    finally:
        if should_close: await client.aclose()

async def fetch_quote_yahoo(symbol, client=None):
    encoded_symbol = urllib.parse.quote(symbol)
    # v8 chart endpoint is more permissive (less 401s) than v7 quote
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded_symbol}?range=1d&interval=1m"
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36'}
    should_close = False
    if client is None:
        client = httpx.AsyncClient(headers=headers, timeout=10.0)
        should_close = True
        
    try:
        res = await client.get(url, follow_redirects=True)
        data = res.json()
        chart_result = data.get('chart', {}).get('result', [])
        
        # Discovery: If not found and no suffix, try common global suffixes
        if not chart_result and "." not in symbol:
            suffixes = [".NS", ".BO", ".L", ".DE", ".HK", ".TO", ".SI"]
            for sfx in suffixes:
                alt_symbol = f"{symbol}{sfx}"
                encoded_alt = urllib.parse.quote(alt_symbol)
                url_alt = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded_alt}?range=1d&interval=1m"
                try:
                    res_alt = await client.get(url_alt, follow_redirects=True)
                    data_alt = res_alt.json()
                    chart_alt = data_alt.get('chart', {}).get('result', [])
                    if chart_alt:
                        chart_result = chart_alt
                        symbol = alt_symbol
                        break
                except Exception:
                    continue
            
        if not chart_result:
            return {"error": "Yahoo fallback failed"}
        
        meta = chart_result[0].get('meta', {})
        c = meta.get('regularMarketPrice')
        pc = meta.get('chartPreviousClose') or meta.get('previousClose') or c
        
        if c is None:
             return {"error": "No price data in Yahoo meta"}

        d = c - pc
        dp = (d / pc) * 100 if pc != 0 else 0
        
        return {
            "c": c, 
            "d": d, 
            "dp": dp, 
            "pc": pc, 
            "currency": meta.get('currency'),
            "name": symbol, # v8 chart doesn't always have full long name
            "symbol": symbol
        }
    except Exception as e:
        return {"error": str(e)}
    finally:
        if should_close: await client.aclose()

async def fetch_history_yahoo(symbol, client=None):
    encoded_symbol = urllib.parse.quote(symbol)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded_symbol}?range=3mo&interval=1d"
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36'}

    should_close = False
    if client is None:
        client = httpx.AsyncClient(headers=headers, timeout=15.0)
        should_close = True
        
    try:
        res = await client.get(url, follow_redirects=True)
        data = res.json()
        result = data.get('chart', {}).get('result', [None])[0]
        if not result or not result.get('timestamp') or not result.get('indicators', {}).get('quote', [{}])[0].get('close'):
            return None
        
        timestamps = result['timestamp']
        closes = result['indicators']['quote'][0]['close']
        
        clean_closes = []
        clean_dates = []
        for i in range(len(closes)):
            if closes[i] is not None:
                clean_closes.append(closes[i])
                clean_dates.append(datetime.fromtimestamp(timestamps[i]).isoformat().split('T')[0])
        
        return {
            "dates": clean_dates,
            "closes": clean_closes,
            "currency": result.get('meta', {}).get('currency')
        }
    except Exception:
        return None
    finally:
        if should_close: await client.aclose()

async def fetch_sector_finnhub(symbol, api_key, client=None):
    # Finnhub profile2 uses base symbol without suffixes usually
    clean_symbol = symbol.split('.')[0]
    url = f"{FINNHUB_BASE}/stock/profile2?symbol={clean_symbol}&token={api_key}"
    
    should_close = False
    if client is None:
        client = httpx.AsyncClient(timeout=10.0)
        should_close = True
        
    try:
        res = await client.get(url, follow_redirects=True)
        data = res.json()
        return data.get('finnhubIndustry')
    except Exception:
        return None
    finally:
        if should_close: await client.aclose()

async def fetch_sector_yahoo(symbol, client=None):
    # Fallback to Yahoo if Finnhub fails
    encoded_symbol = urllib.parse.quote(symbol)
    url = f"https://query1.finance.yahoo.com/v7/finance/quoteSummary/{encoded_symbol}?modules=assetProfile"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'en-US,en;q=0.9'
    }
    
    should_close = False
    if client is None:
        client = httpx.AsyncClient(headers=headers, timeout=10.0)
        should_close = True
        
    try:
        res = await client.get(url, follow_redirects=True)
        if res.status_code != 200:
            # Try v10 as last resort
            url_v10 = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{encoded_symbol}?modules=assetProfile"
            res = await client.get(url_v10, follow_redirects=True)
            
        data = res.json()
        result = data.get('quoteSummary', {}).get('result', [])
        if result:
            return result[0].get('assetProfile', {}).get('sector')
        return "Not Found"
    except Exception:
        return None
    finally:
        if should_close: await client.aclose()

def evaluate_alerts(item, prices=None):
    triggered = []
    symbol = item['symbol']
    price = item.get('price', 0)
    now = datetime.now().isoformat()
    active_alerts = item.get('alerts', [])
    
    for alert in active_alerts:
        alert_id = alert.get('id')
        atype = alert.get('type')
        direction = alert.get('direction', 'down')
        val = alert.get('threshold_value', 0)
        should_trigger = False
        msg = ""

        if atype == 'price_level':
            if direction == 'down' and price <= val:
                should_trigger = True
                msg = f"{symbol} hit price target: {price:.2f} (<= {val})"
            elif direction == 'up' and price >= val:
                should_trigger = True
                msg = f"{symbol} hit price target: {price:.2f} (>= {val})"
        
        elif atype == 'price_change':
            days = 7 if alert.get('time_window') == '7d' else 30
            # Use in-memory prices if available to avoid stale disk reads
            extremes = tools.calculate_extremes(symbol, n_days=days, prices=prices)
            if direction == 'down' and extremes['biggest_drop_pct'] >= val:
                should_trigger = True
                msg = f"{symbol} dropped {extremes['biggest_drop_pct']}% in last {days}d"
            elif direction == 'up' and extremes['biggest_spike_pct'] >= val:
                should_trigger = True
                msg = f"{symbol} spiked {extremes['biggest_spike_pct']}% in last {days}d"
                
        elif atype == 'volatility':
            vol = tools.calculate_volatility(symbol, prices=prices)
            if vol >= val:
                should_trigger = True
                msg = f"Volatility surge in {symbol}: {vol}% (Threshold: {val}%)"

        if should_trigger:
            triggered.append({
                "id": str(uuid.uuid4()),
                "alert_rule_id": alert_id,
                "symbol": symbol,
                "type": atype,
                "message": msg,
                "timestamp": now,
                "confidence": alert.get("confidence", "medium"),
                "source": alert.get("source", "inferred")
            })
    return triggered

async def refresh_symbol(item, api_key, historical_cache, force_history, pending_alerts, client):
    symbol = item['symbol']
    # 1. Fetch Quote (Finnhub -> Yahoo Fallback)
    res = await fetch_quote_finnhub(symbol, api_key, client=client)
    if 'error' in res:
        res = await fetch_quote_yahoo(symbol, client=client)
    
    if 'error' not in res:
        item['price'] = res['c']
        item['change'] = res['d']
        item['changePct'] = f"{res['dp']:.2f}%" if res.get('dp') is not None else "0%"
        item['prevClose'] = res['pc']
        item['lastUpdated'] = datetime.now().isoformat()
        if res.get('currency'): item['currency'] = res['currency']
        if res.get('name'): item['name'] = res['name']
        
        # 2. Selective History Refresh
        cached = historical_cache.get(symbol)
        day_ago = time.time() - 24 * 60 * 60
        
        # Only refresh history if a rule needs it OR it's missing/old
        needs_hist = any(a.get('type') in ['volatility', 'price_change', 'resistance', 'support'] 
                        for a in item.get('alerts', []))
        
        if force_history or not cached or (needs_hist and cached.get('fetchedAt', 0) < day_ago):
            history = await fetch_history_yahoo(symbol, client=client)
            if history:
                historical_cache[symbol] = {**history, "fetchedAt": time.time()}
        
        # 3. Sector Refresh
        if not item.get('sector'):
            sector = await fetch_sector_finnhub(symbol, api_key, client=client)
            if not sector:
                sector = await fetch_sector_yahoo(symbol, client=client)
            if sector: item['sector'] = sector

        # 4. Compute Moving Averages
        fresh_prices = historical_cache.get(symbol, {}).get('closes', [])
        if fresh_prices:
            item['ma20'] = calculate_ma(fresh_prices, 20)
            item['ma50'] = calculate_ma(fresh_prices, 50)

        # 5. Evaluate Alerts (passing fresh prices)
        new_triggered = evaluate_alerts(item, prices=fresh_prices)

        for nt in new_triggered:
            exists = any(p.get('alert_rule_id') == nt['alert_rule_id'] for p in pending_alerts)
            if not exists:
                pending_alerts.append(nt)
    else:
        print(f"[{datetime.now()}] Refresh failed for {symbol}: {res.get('error')}")

async def refresh_all(force_history=False):
    print(f"[{datetime.now()}] Async refresh started...")
    start_time = time.time()
    data = load_storage()
    api_key = data.get('apiKey')
    watchlist = data.get('watchlist', [])
    historical_cache = data.get('historicalCache', {})
    pending_alerts = data.get('pendingAlerts', [])

    if not api_key: return

    # Use a single client for all requests in this session
    headers = {'User-Agent': 'Mozilla/5.0'}
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        tasks = [refresh_symbol(item, api_key, historical_cache, force_history, pending_alerts, client) for item in watchlist]
        await asyncio.gather(*tasks)


    data['watchlist'] = watchlist
    data['historicalCache'] = historical_cache
    data['pendingAlerts'] = pending_alerts
    save_storage(data)
    
    elapsed = time.time() - start_time
    print(f"[{datetime.now()}] Async refresh complete in {elapsed:.2f}s.")


# --- API Routes ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/storage', methods=['GET'])
def get_storage():
    return jsonify(load_storage())

async def add_stock_to_watchlist_core(symbol: str):
    """
    Unified logic for adding a stock. 
    Handles: Case-insensitive duplicates, Global Suffix Discovery, Immediate Population.
    """
    symbol = symbol.strip().upper()
    if not symbol: return {"error": "No symbol provided."}
    
    data = load_storage()
    if any(i['symbol'] == symbol for i in data['watchlist']):
        return {"error": f"{symbol} is already in your watchlist."}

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
        
        # Populate MAs if history is already in cache (unlikely for new stock, but good for consistency)
        hist = data.get('historicalCache', {}).get(final_symbol)
        if hist:
            new_item['ma20'] = calculate_ma(hist['closes'], 20)
            new_item['ma50'] = calculate_ma(hist['closes'], 50)

    # Critical section managed by analysis_tools._file_lock inside save_storage
    data = load_storage() 
    data['watchlist'].append(new_item)
    save_storage(data)
    
    # Trigger background work
    asyncio.create_task(refresh_all())
    return {"success": True, "symbol": final_symbol, "watchlist": data['watchlist']}

# --- Register Tools for Agent ---
TOOL_REGISTRY['add_to_watchlist'] = add_stock_to_watchlist_core

@app.route('/api/watchlist', methods=['POST'])
async def api_add_to_watchlist():
    symbol = request.json.get('symbol', '')
    result = await add_stock_to_watchlist_core(symbol)
    if "error" in result:
        return jsonify(result), 404 if "not found" in result["error"] else 200
    
    return jsonify(result['watchlist'])

@app.route('/api/watchlist/<symbol>', methods=['DELETE'])
def remove_from_watchlist(symbol):
    data = load_storage()
    data['watchlist'] = [i for i in data['watchlist'] if i['symbol'] != symbol]
    save_storage(data)
    return jsonify(data['watchlist'])

@app.route('/api/watchlist/<symbol>/alert', methods=['POST'])
def api_set_alert(symbol):
    config = request.json
    result = set_alert(
        symbol=symbol,
        alert_type=config.get('alert_type', 'price_level'),
        direction=config.get('direction', 'up'),
        threshold=config.get('threshold_value', 0),
        timeframe=config.get('time_window', '30d')
    )
    if "Could not" in result:
        return jsonify({"error": result}), 400
        
    return jsonify({"success": True, "message": result})

@app.route('/api/watchlist/<symbol>/alert/<alert_id>', methods=['DELETE'])
def remove_alert_rule(symbol, alert_id):
    data = load_storage()
    for item in data['watchlist']:
        if item['symbol'] == symbol:
            item['alerts'] = [a for a in item.get('alerts', []) if a['id'] != alert_id]
            break
    save_storage(data)
    return jsonify({"success": True})

@app.route('/api/chat', methods=['POST'])
async def api_chat():
    message = request.json.get('message', '')
    if not message: return jsonify({"error": "No message"}), 400
    
    # Run the now-async agent
    response = await run_agent(message)
    return jsonify({"response": response})

@app.route('/api/settings', methods=['POST'])
def save_settings():
    api_key = request.json.get('apiKey')
    data = load_storage()
    data['apiKey'] = api_key
    save_storage(data)
    return jsonify({"success": True})

@app.route('/api/refresh', methods=['POST'])
async def trigger_refresh():
    await refresh_all(force_history=True)
    return jsonify(load_storage())

@app.route('/api/alerts/clear', methods=['POST'])
def clear_alerts():
    data = load_storage()
    data['pendingAlerts'] = []
    data['alertHistory'] = []
    save_storage(data)
    return jsonify({"success": True})

@app.route('/api/alerts/acknowledge/<alert_id>', methods=['POST'])
def acknowledge_alert(alert_id):
    data = load_storage()
    pending = data.get('pendingAlerts', [])
    history = data.get('alertHistory', [])
    
    # Find alert
    alert = next((a for a in pending if a['id'] == alert_id), None)
    if alert:
        pending.remove(alert)
        history.append(alert)
        data['pendingAlerts'] = pending
        data['alertHistory'] = history
        save_storage(data)
        return jsonify({"success": True})
    return jsonify({"error": "Alert not found"}), 404

@app.route('/api/alerts/acknowledge/all', methods=['POST'])
def acknowledge_all():
    data = load_storage()
    pending = data.get('pendingAlerts', [])
    history = data.get('alertHistory', [])
    
    if pending:
        history.extend(pending)
        data['pendingAlerts'] = []
        data['alertHistory'] = history
        save_storage(data)
    return jsonify({"success": True})

@app.route('/api/alerts/history/clear', methods=['POST'])
def clear_history():
    data = load_storage()
    data['alertHistory'] = []
    save_storage(data)
    return jsonify({"success": True})

@app.route('/api/test-api', methods=['POST'])
async def test_api():
    key = request.json.get('apiKey')
    res = await fetch_quote_finnhub('IBM', key)
    if 'error' not in res:
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": res['error']})

# --- Scheduler ---
def run_refresh_sync():
    """Sync wrapper to run the async refresh in a background thread."""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(refresh_all())
        loop.close()
    except Exception as e:
        print(f"Error in background refresh: {e}")

scheduler = BackgroundScheduler()
scheduler.add_job(func=run_refresh_sync, trigger="interval", minutes=15)
scheduler.start()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
