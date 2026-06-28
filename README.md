# MCP + Prefab UI
InvestTrack is a lightweight stock‑watchlist manager powered by a **Multi‑Channel Protocol (MCP)** backend and a **Prefab** UI frontend.
The agent‑driven workflow automatically:

1. Adds or removes symbols from watchlist.json.
2. Calculates key financial metrics (volatility, spike/drop, resistance, support, 20‑day SMA).
3. Persists the results back to the watchlist.
4. Updates a live dashboard that shows the current watchlist and the computed metrics.
<br>

## Watch the demo here

### Runtime logs present in logs.txt

[![IMAGE ALT TEXT HERE](https://img.youtube.com/vi/tDjRO6x6dg4/0.jpg)](https://youtu.be/tDjRO6x6dg4)

# MCP TOOLS
## CRUD Operations on watchlist.json
1. read_watchlist
2. write_to_watchlist
3. delete_from_watchlist
4. create_db

## Technical Indicators
1. calculate_volatility
2. calculate_spike_drop
3. calculate_resistance_support
4. calculate_20_day_sma

<br>

# PREFAB UI

Dashboard that consists of two tabs Market Results (watchlist table) and Advanced Metrics (metrics table). It shows agent's reasoning as THOUGHT and updates the UI 
with stock data and the metrics computed via mcp tools.

# Architecture

```
src/
├─ mcp_server.py          # MCP server exposing all tools
├─ AgenticPrefab.py       # Orchestrates the loop, UI updates, and tool calls
├─ generated_app.py       # Prefab UI template (auto‑generated each iteration)
└─ sandbox/
   └─ watchlist.json      # Persistent JSON store (watchlist + historical cache)

```
---