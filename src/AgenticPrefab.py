import asyncio
import json
import os
import sys
import re
import shutil
import subprocess
import ast
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv, find_dotenv
from google import genai
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

class AgenticPrefabServer:
    def __init__(self, target: Path, log_path: Path):
        self.target = target
        self.log_path = log_path
        self._proc: subprocess.Popen | None = None
        self._log = None

    def start(self) -> None:
        self._log = open(self.log_path, "a", encoding="utf-8")
        self._log.write("\n===== restart =====\n")
        self._log.flush()
        
        scripts_dir = Path(sys.executable).parent
        prefab_bin = shutil.which("prefab", path=str(scripts_dir)) or "prefab"
        
        # Use relative path for the target
        target_name = self.target.name
        cmd = [str(prefab_bin), "serve", target_name]        
        
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self.target.parent),
            stdout=self._log,
            stderr=subprocess.STDOUT,
            shell=False,
            env=env
        )

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
            self._proc = None
        if self._log is not None:
            self._log.close()
            self._log = None

    def restart(self) -> None:
        self.stop()
        self.start()


load_dotenv(find_dotenv())
MODEL = os.getenv("MODEL", "gemini-3.1-flash-lite-preview")
MAX_ITERATIONS = 25
LLM_SLEEP_SECONDS = 5
LLM_TIMEOUT = 30
HERE = Path(__file__).parent
GENERATED = HERE / "generated_app.py"

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# ---------------------------------------------------------------------------
# Widget renderers. Each returns a list of Python source lines with ZERO
# leading indentation. The dashboard template indents them into place.
# ---------------------------------------------------------------------------

def _slug(s: str, default: str = "k") -> str:
    out = re.sub(r"[^a-zA-Z0-9_]+", "_", str(s)).strip("_").lower()
    return out or default


def widget_lines(w: dict, ctx: dict) -> list[str]:
    kind = w.get("kind", "")
    ctx["uid"] = ctx.get("uid", 0) + 1
    uid = ctx["uid"]

    if kind == "stat":
        label = w.get("label", "")
        value = str(w.get("value", ""))
        sub = w.get("sub", "")
        out = [
            'with Column(gap=1):',
            f'    Muted({label!r})',
            f'    H3({value!r}, bold=True)',
        ]
        if sub:
            out.append(f'    Muted({sub!r})')
        return out

    if kind == "badges":
        items = w.get("items", [])
        out = ['with Row(gap=2):']
        for it in items:
            lbl = it.get("label", "") if isinstance(it, dict) else str(it)
            var = it.get("variant", "default") if isinstance(it, dict) else "default"
            out.append(f'    Badge({lbl!r}, variant={var!r})')
        return out or ['Muted("(no badges)")']

    if kind == "pie":
        title = w.get("title", "")
        data = w.get("data", [])
        name_key = w.get("name_key", "name")
        value_key = w.get("value_key", "value")
        # Ensure data is list of dicts with those keys.
        clean = []
        for row in data:
            if isinstance(row, dict) and name_key in row and value_key in row:
                clean.append({name_key: row[name_key], value_key: row[value_key]})
        out = ['with Column(gap=2):']
        if title:
            out.append(f'    H3({title!r})')
        out.append(
            f'    PieChart(data={clean!r}, data_key={value_key!r}, '
            f'name_key={name_key!r}, show_legend=True)'
        )
        return out

    if kind == "bar":
        title = w.get("title", "")
        data = w.get("data", [])
        x_key = w.get("x_key", "x")
        y_keys = w.get("y_keys", ["y"])
        if isinstance(y_keys, str):
            y_keys = [y_keys]
        series_lines = ", ".join(f'ChartSeries(data_key={yk!r}, label={yk!r})' for yk in y_keys)
        out = ['with Column(gap=2):']
        if title:
            out.append(f'    H3({title!r})')
        out += [
            f'    BarChart(data={data!r},',
            f'             series=[{series_lines}],',
            f'             x_axis={x_key!r}, show_legend={len(y_keys) > 1})',
        ]
        return out

    if kind == "line":
        title = w.get("title", "")
        data = w.get("data", [])
        x_key = w.get("x_key", "x")
        y_keys = w.get("y_keys", ["y"])
        if isinstance(y_keys, str):
            y_keys = [y_keys]
        series_lines = ", ".join(f'ChartSeries(data_key={yk!r}, label={yk!r})' for yk in y_keys)
        out = ['with Column(gap=2):']
        if title:
            out.append(f'    H3({title!r})')
        out += [
            f'    LineChart(data={data!r},',
            f'              series=[{series_lines}],',
            f'              x_axis={x_key!r}, show_legend={len(y_keys) > 1})',
        ]
        return out

    if kind == "sparkline":
        values = w.get("values", [])
        title = w.get("title", "")
        out = ['with Card():', '    with CardContent():', '        with Column(gap=2):']
        if title:
            out.append(f'            H3({title!r})')
        out.append(f'            Sparkline(data={values!r})')
        return out

    if kind == "table":
        title = w.get("title", "")
        columns = w.get("columns", [])
        rows = w.get("rows", [])
        out = ['with Column(gap=2):']
        if title:
            out.append(f'    H3({title!r})')
        
        # DataTable expects rows as list of dicts.
        # If we got list of lists, convert it.
        if rows and isinstance(rows[0], list):
            dict_rows = []
            for r in rows:
                dict_rows.append({str(col): val for col, val in zip(columns, r)})
            rows = dict_rows

        # Generate DataTableColumn definitions
        col_defs = []
        for col in columns:
            align = "left"
            # Smart alignment for financial columns
            low_col = str(col).lower()
            if any(x in low_col for x in ["price", "change", "pct", "%", "close", "high", "low", "vol"]):
                align = "right"
            col_defs.append(f'DataTableColumn(key={str(col)!r}, header={str(col)!r}, align={align!r})')
            
        out.append(f'    DataTable(columns=[{", ".join(col_defs)}], rows={rows!r})')
        return out

    if kind == "text":
        heading = w.get("heading", w.get("title", "")) # Handle both 'heading' and 'title'
        body = w.get("body", "")
        level = str(w.get("level", "h3")).lower()
        bold = w.get("bold", False)
        out = ['with Column(gap=1):']
        if heading:
            if level == "h1":
                out.append(f'    H1({heading!r}, bold={bold})')
            elif level == "h2":
                out.append(f'    H2({heading!r}, bold={bold})')
            else:
                out.append(f'    H3({heading!r}, bold={bold})')
        if body:
            out.append(f'    Text({body!r}, bold={bold})')
        return out

    return [f'Muted({f"Unknown widget kind: {kind!r}"!r})']


# ---------------------------------------------------------------------------
# The one template.
# ---------------------------------------------------------------------------

def dashboard(title: str | dict, tabs: list[dict]) -> str:
    # Normalise tabs.
    if not tabs:
        tabs = [{"name": "Main", "widgets": [{"kind": "text", "heading": "Empty dashboard"}]}]

    # Handle dictionary title (extract 'title' field)
    if isinstance(title, dict):
        title_text = title.get("title", title.get("heading", "Dashboard"))
    else:
        title_text = str(title)

    ctx: dict = {"uid": 0}
    TAB_INDENT = " " * 24          # body of `with Column(gap=5):` at 20 spaces
    WIDGET_SEP = "\n\n" + TAB_INDENT[:-4]  # tiny gap comment not required

    built_tabs: list[tuple[str, str, str]] = []  # (name, value, indented_body)
    for i, tab in enumerate(tabs):
        name = str(tab.get("name") or f"Tab {i+1}")
        value = _slug(tab.get("value") or name, f"tab_{i+1}")
        widgets = tab.get("widgets") or []
        body_lines: list[str] = []
        if not widgets:
            body_lines = [TAB_INDENT + 'Muted("(empty tab)")']
        else:
            for w in widgets:
                for line in widget_lines(w, ctx):
                    body_lines.append((TAB_INDENT + line) if line else "")
        built_tabs.append((name, value, "\n".join(body_lines)))

    first_value = built_tabs[0][1]

    parts = [
        "from prefab_ui.app import PrefabApp",
        "from prefab_ui.components import (",
        "    Badge, Button, Card, CardContent, CardHeader, CardTitle,",
        "    Checkbox, Column, DataTable, DataTableColumn, H1, H2, H3, Muted, Progress, Ring, Row,",
        "    Tab, Tabs, Text,",
        ")",
        "from prefab_ui.components.charts import (",
        "    BarChart, ChartSeries, LineChart, PieChart, Sparkline,",
        ")",
        "",
        'with PrefabApp(css_class="max-w-5xl mx-auto p-6") as app:',
        "    with Card():",
        "        with CardHeader():",
        f"            CardTitle({title_text!r})",
        "        with CardContent():",
        f"            with Tabs(value={first_value!r}):",
    ]
    for name, value, body in built_tabs:
        parts.append(f'                with Tab({name!r}, value={value!r}):')
        parts.append("                    with Column(gap=5):")
        parts.append(body)
    return "\n".join(parts) + "\n"


TEMPLATES = {"dashboard": dashboard}

def write_app(iteration, status, latest_thought, watchlist_data, metrics_db, historical_cache=None):
    """Refactored write_app that internalizes spec generation and writing."""
    spec = create_dashboard_spec(iteration, status, latest_thought, watchlist_data, metrics_db, historical_cache)
    
    name = spec.get("template", "dashboard")
    params = spec.get("params", {})
    if name not in TEMPLATES:
        raise ValueError(f"Unknown template {name!r}.")
    
    source = TEMPLATES[name](**params)
    compile(source, "<generated_app>", "exec")      # syntax check
    GENERATED.write_text(source, encoding="utf-8")
    os.utime(GENERATED, None)
    print(f"  → updated dashboard ({GENERATED.name})")
    
    return spec


# ---------------------------------------------------------------------------
# UI Spec Generator
# ---------------------------------------------------------------------------

def create_dashboard_spec(iteration: int, status: str, latest_thought: str, watchlist_data: list, metrics_db: dict, historical_cache: dict = None):
    """Generate a Prefab dashboard JSON spec for the current state."""
    historical_cache = historical_cache or {}
    
    # Results Tab Table
    results_rows = []
    for item in watchlist_data:
        results_rows.append([
            item.get('symbol', ''),
            f"${item.get('price', 0):.2f}",
            item.get("changePct", "0%"),
            f"${item.get('prevClose', 0):.2f}",
            item.get("sector", "Unknown")
        ])
        
    # Advanced Metrics Tab Table
    metrics_rows = []
    for item in watchlist_data:
        sym = item.get("symbol")
        m = {**item, **metrics_db.get(sym, {})} # Merge DB and Live
        
        vol = f"{m.get('volatility', 0.0)}%"
        spike = str(m.get('spike', 0)) + "%"
        drop = str(m.get('drop', 0)) + "%"
        res = str(m.get("resistance", "0.0"))
        sup = str(m.get("support", "0.0"))
        ma = str(m.get("ma20", "0.0"))

        metrics_rows.append([sym, vol, f"{spike} / {drop}", res, sup, ma])
    
    return {
        "template": "dashboard",
        "params": {
            "title": {"kind": "text", "title": "INVESTTRACK FINANCIAL DASHBOARD", "bold": True, "level":"h1"},
            "tabs": [
                {
                    "name": "Market Results",
                    "widgets": [
                        {
                            "kind": "badges",
                            "items": [
                                {"label": f"AGENT STATUS: {status.upper()}", "variant": "success" if status == "Finished" else "warning"}
                            ]
                        },
                        {"kind": "text", "body": f"💡 Thought: {latest_thought}"},
                        {"kind": "table", "title": "Real-time Watchlist", "columns": ["Symbol", "Price", "Change %", "Prev Close", "Sector"],
                        "rows": results_rows if results_rows else [["-", "-", "-", "-", "-"]]
                        }
                    ]
                },
                {
                    "name": "Advanced Metrics",
                    "widgets": [
                        {
                            "kind": "text", "heading": "Advanced Metrics", "bold": True, "level": "h2"},
                        {
                            "kind": "table",
                            "columns": ["Symbol", "Volatility %", "Peak Spike/Drop", "Resistance", "Support", "SMA 20"],
                            "rows": metrics_rows if metrics_rows else [["-", "-", "-", "-", "-", "-"]]
                        }
                    ]
                },
                {
                    "name": "Market Trends",
                    "widgets": [
                        {"kind": "text", "heading": "Historical Price Trends", "bold": True, "level": "h2"},
                        *[
                            {"kind": "sparkline", "title": f"{item.get('symbol')} Historical (3mo - {len(historical_cache.get(item.get('symbol'), {}).get('closes', []))} pts)", "values": historical_cache.get(item.get('symbol'), {}).get('closes', [])}
                            for item in watchlist_data if historical_cache.get(item.get('symbol'), {}).get('closes')
                        ]
                    ]
                }
            ]
        }
    }

# ---------------------------------------------------------------------------
# Agent Logic
# ---------------------------------------------------------------------------

async def generate_with_timeout(prompt: str, timeout: int = LLM_TIMEOUT):
    loop = asyncio.get_event_loop()
    return await asyncio.wait_for(
        loop.run_in_executor(
            None,
            lambda: client.models.generate_content(model=MODEL, contents=prompt),
        ),
        timeout=timeout,
    )

def describe_tools(tools) -> str:
    lines = []
    for i, t in enumerate(tools, 1):
        props = (t.inputSchema or {}).get("properties", {})
        params = ", ".join(f"{n}: {p.get('type', '?')}" for n, p in props.items()) or "no params"
        lines.append(f"{i}. {t.name}({params}) — {t.description or ''}")
    return "\n".join(lines)

def coerce(value: str, schema_type: str):
    if not value or value.lower() in ("none", "null", "j", "[]", "{}"):
        return None
    if schema_type == "integer": return int(value)
    if schema_type == "number": return float(value)
    if schema_type in ("array", "object"):
        # Attempt to parse as JSON first
        try: 
            return json.loads(value)
        except: 
            # If it looks like a Python dict/list, we could use ast.literal_eval for safety
            try:
                return ast.literal_eval(value)
            except:
                return None
    if schema_type == "boolean": return value.lower() in ("true", "1", "yes")
    return value

async def main():
    mcp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")
    sandbox_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox")
    os.makedirs(sandbox_dir, exist_ok=True)
    watchlist_path = os.path.join(sandbox_dir, "watchlist.json")

    def load_data():
        if os.path.exists(watchlist_path):
            try:
                with open(watchlist_path, 'r') as f:
                    j = json.load(f)
                    return j.get("watchlist", []), j.get("historicalCache", {})
            except: pass
        return [], {}
    
    # Initialize Prefab (using local robust server)
    log_path = Path(__file__).parent / "prefab_server.log"
    log_path.write_text("")
    server = AgenticPrefabServer(GENERATED, log_path)
    server.start()
    print(f"Prefab dashboard started at http://127.0.0.1:5175")
    
    server_params = StdioServerParameters(command=sys.executable, args=[mcp_path])

    latest_thought = ""
    iteration = 0
    status = "Running"
    metrics_db = {} # Symbol -> {volatility, extremes, resistance, etc}

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            tools_desc = describe_tools(tools)
            
            system_prompt = f"""You are a stock market analyst agent.
Available tools:
{tools_desc}

Rule:
- Respond ONLY with EXACTLY ONE line in these formats:
  FUNCTION_CALL: tool_name|arg1|arg2|...
  FINAL_ANSWER: <summary>
- IMPORTANT: If a tool parameter is optional (like 'prices'), DO NOT pass it. Just skip it.
- Never use placeholders like 'none' or 'j' for arguments.

Tasks:
1. Initialize 'watchlist.json' and add 'GOOGL', 'NVDA'.
2. For each stock, calculate: Volatility, Extremes, Resistance, Support, and MA.
3. IMPORTANT: After calculation of the metrics, call 'save_advanced_metrics' with the results.
4. The 'metrics' argument for save_advanced_metrics MUST be a JSON-like dictionary, e.g. {{"volatility": 2.5, "resistance": 150}}.
5. Iterate through all stocks until complete, then emit FINAL_ANSWER.
"""
            task = "Setup the watchlist and perform a complete financial analysis (Volatility, Extremes, Res/Sup, MA) for all stocks."

            history = []
            for i in range(1, MAX_ITERATIONS + 1):
                iteration = i
                
                # Fetch watchlist data
                watchlist_data, historical_cache = load_data()
                
                # Refresh UI
                spec = write_app(iteration, status, latest_thought, watchlist_data, metrics_db, historical_cache)
                server.restart()
                
                print(f"--- Iteration {iteration} ---")
                context = "\n".join(history) if history else "(no prior steps)"
                prompt = f"{system_prompt}\nTask: {task}\n\nPrevious steps:\n{context}\n\nNext Action?"

                await asyncio.sleep(LLM_SLEEP_SECONDS)
                try:
                    response = await generate_with_timeout(prompt)
                except Exception as e:
                    latest_thought = f"LLM Error: {e}"
                    status = "Error"
                    break

                full_text = (response.text or "").strip()
                print(f"LLM Response (raw): {full_text}")
                lines = full_text.splitlines()
                first_line = lines[0] if lines else "Thinking..."
                
                # Look for FINAL_ANSWER
                if "FINAL_ANSWER" in full_text:
                    status = "Finished"
                    # Capture the line with FINAL_ANSWER as the thought
                    latest_thought = next((l for l in lines if "FINAL_ANSWER" in l), first_line)
                    break

                # Look for FUNCTION_CALL
                call_line = next((l for l in lines if "FUNCTION_CALL:" in l), None)
                if call_line:
                    latest_thought = first_line if "FUNCTION_CALL:" not in first_line else "Executing tool..."
                    print(f"Executing Tool: {call_line}")
                    call = call_line.split("FUNCTION_CALL:")[1].strip()
                    parts = [p.strip() for p in call.split("|")]
                    func_name, raw_args = parts[0], parts[1:]
                    
                    tool = next((t for t in tools if t.name == func_name), None)
                    if not tool:
                        history.append(f"Iteration {iteration}: Unknown tool {func_name}")
                        continue
                    
                    props = (tool.inputSchema or {}).get("properties", {})
                    arguments = {n: coerce(v, p.get("type", "string")) for (n, p), v in zip(props.items(), raw_args)}
                    
                    try:
                        result = await session.call_tool(func_name, arguments=arguments)
                        content = result.content[0].text if result.content and hasattr(result.content[0], 'text') else str(result)
                        
                        # Logic to capture metrics from specific tools for LIVE UI refresh
                        sym = arguments.get("symbol")
                        if sym:
                            if sym not in metrics_db: metrics_db[sym] = {}
                            if func_name == "calculate_volatility":
                                metrics_db[sym]["volatility"] = content
                            elif func_name == "get_resistance":
                                metrics_db[sym]["resistance"] = content
                            elif func_name == "get_support":
                                metrics_db[sym]["support"] = content
                            elif func_name == "calculate_ma":
                                if arguments.get("period") == 20: metrics_db[sym]["ma20"] = content
                                elif arguments.get("period") == 50: metrics_db[sym]["ma50"] = content
                            elif func_name == "calculate_extremes":
                                # Handle dict return
                                try:
                                    if isinstance(content, str):
                                        try:
                                            ext = json.loads(content)
                                        except:
                                            ext = ast.literal_eval(content)
                                    else:
                                        ext = content
                                    metrics_db[sym]["spike"] = ext.get("biggest_spike_pct")
                                    metrics_db[sym]["drop"] = ext.get("biggest_drop_pct")
                                except: pass

                        history.append(f"Iteration {iteration}: {func_name}({arguments}) -> {content}")
                        payload = content
                    except Exception as e:
                        history.append(f"Iteration {iteration}: Tool Error ({func_name}): {e}")
                        payload = f"Error: {e}"
                else:
                    latest_thought = first_line
                    # If no tool and no final answer, we might be stuck - add a small hint in history
                    history.append(f"Iteration {iteration}: (No tool call detected in response)")
                    payload = "No action taken."
            
            # Final UI Update
            watchlist_data, historical_cache = load_data()
            spec = write_app(iteration, status, latest_thought, watchlist_data, metrics_db, historical_cache)
            server.restart()

    print("\nAnalysis complete. Keeping dashboard alive.")
    try:
        while True: await asyncio.sleep(1)
    except KeyboardInterrupt:
        server.stop()

if __name__ == "__main__":
    asyncio.run(main())
