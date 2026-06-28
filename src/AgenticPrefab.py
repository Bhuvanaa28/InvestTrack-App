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

    def start(self, reload: bool = True) -> None:
        if self._proc and self._proc.poll() is None:
            print(f"  (Prefab server already running for {self.target.name})")
            return

        self._log = open(self.log_path, "a", encoding="utf-8")
        self._log.write(f"\n===== start {datetime.now()} =====\n")
        self._log.flush()
        
        scripts_dir = Path(sys.executable).parent
        prefab_bin = shutil.which("prefab", path=str(scripts_dir)) or "prefab"
        
        # Use relative path for the target
        target_name = self.target.name
        cmd = [str(prefab_bin), "serve", target_name]
        if reload:
            cmd.append("--reload")
        
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        # Prevent prefab from opening a new browser tab on every start
        env["BROWSER"] = "echo" 
        
        try:
            self._proc = subprocess.Popen(
                cmd,
                cwd=str(self.target.parent),
                stdout=self._log,
                stderr=subprocess.STDOUT,
                shell=False,
                env=env
            )
            print(f"  -> Started Prefab server (PID: {self._proc.pid}) with reload={'on' if reload else 'off'}")
        except Exception as e:
            print(f"  [ERROR] Failed to start Prefab server: {e}")

    def stop(self) -> None:
        if self._proc is not None:
            print(f"  -> Stopping Prefab server (PID: {self._proc.pid})...")
            if sys.platform == "win32":
                # Kill the entire process tree on Windows to ensure child/grandchild (Vite/Node) processes are also cleaned up
                try:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(self._proc.pid)], capture_output=True)
                except Exception as e:
                    print(f"  [Warning] Failed to taskkill process tree: {e}")
            else:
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
MODEL = os.getenv("MODEL", "gemini-3.1-flash-lite")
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

def dashboard(title: str | dict, tabs: list[dict], latest_thought: str = "", refresh: bool = True) -> str:
    # Normalise tabs.
    if not tabs:
        tabs = [{"name": "Main", "widgets": [{"kind": "text", "heading": "Empty dashboard"}]}]

    # Handle dictionary title (extract 'title' field)
    if isinstance(title, dict):
        title_text = title.get("title", title.get("heading", "Dashboard"))
    else:
        title_text = str(title)

    ctx: dict = {"uid": 0}
    TAB_INDENT = " " * 28          # body of `with Column(gap=5):` at 24 spaces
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
        "    Checkbox, Column, DataTable, DataTableColumn, Embed, H1, H2, H3, Muted, Progress, Ring, Row,",
        "    Tab, Tabs, Text,",
        ")",
        "from prefab_ui.components.charts import (",
        "    BarChart, ChartSeries, LineChart, PieChart, Sparkline,",
        ")",
        "",
        'with PrefabApp(css_class="max-w-5xl mx-auto p-6") as app:',
        "    with Column(gap=2):",
        f'        Text({f"💡 Thought: {latest_thought}"!r}, bold=False)',
    ]
    
    # Smart Tab Persistence Script (independent of reload)
    tab_persist_js = """<script>
    // Save tab selection to localStorage
    document.addEventListener('click', function(e) {
        const tabEl = e.target.closest('[role="tab"], .prefab-tab, button');
        if (tabEl) {
            const val = tabEl.getAttribute('data-value') || tabEl.innerText.trim();
            if (val && val.length < 50) {
                localStorage.setItem('prefab_active_tab', val);
            }
        }
    });

    // Restore tab selection
    function restoreTab() {
        const active = localStorage.getItem('prefab_active_tab');
        if (active) {
            const tabs = document.querySelectorAll('[role="tab"], .prefab-tab, button');
            for (let t of tabs) {
                if (t.innerText.trim() === active || t.getAttribute('data-value') === active) {
                    t.click();
                    break;
                }
            }
        }
    }
    setTimeout(restoreTab, 400);
    setTimeout(restoreTab, 800); // Fail-safe second attempt
    </script>"""
    parts.append(f'        Embed(html={tab_persist_js!r}, height="0px", width="0px")')

    if refresh:
        # Periodically refresh the browser so the user sees live updates during iterations
        parts.append('        Embed(html="<script>setTimeout(() => window.parent.location.reload(), 4000)</script>", height="0px", width="0px")')

    parts += [
        "        with Card():",
        "            with CardHeader():",
        f"                CardTitle({title_text!r})",
        "            with CardContent():",
        f"                with Tabs():",
    ]
    for name, value, body in built_tabs:
        parts.append(f'                    with Tab({name!r}, value={value!r}):')
        parts.append("                        with Column(gap=5):")
        parts.append(body)
    return "\n".join(parts) + "\n"


TEMPLATES = {"dashboard": dashboard}

def write_app(iteration, status, latest_thought, watchlist_data, refresh: bool = True):
    """Refactored write_app that internalizes spec generation and writing."""
    spec = create_dashboard_spec(iteration, status, latest_thought, watchlist_data)
    
    name = spec.get("template", "dashboard")
    params = spec.get("params", {})
    if name not in TEMPLATES:
        raise ValueError(f"Unknown template {name!r}.")
    
    source = TEMPLATES[name](**params, latest_thought=latest_thought, refresh=refresh)
    compile(source, "<generated_app>", "exec")      # syntax check
    GENERATED.write_text(source, encoding="utf-8")
    # os.utime(GENERATED, None) # Not needed if we write every time, and prefab watches it.
    print(f"  -> updated dashboard ({GENERATED.name})")
    
    return spec


# ---------------------------------------------------------------------------
# UI Spec Generator
# ---------------------------------------------------------------------------

def create_dashboard_spec(iteration: int, status: str, latest_thought: str, watchlist_data: list):
    """Generate a Prefab dashboard JSON spec for the current state."""
    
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
    for m in watchlist_data:
        sym = m.get("symbol")

        vol = f"{m.get('volatility', 0.0)}%"
        # Support both the key names the LLM might use when saving metrics
        spike_val = m.get('spike', m.get('biggest_spike_pct', m.get('spike_pct', 0)))
        drop_val  = m.get('drop',  m.get('biggest_drop_pct',  m.get('drop_pct',  0)))
        spike = str(spike_val) + "%"
        drop  = str(drop_val)  + "%"
        res = str(m.get("resistance", "0.0"))
        sup = str(m.get("support", "0.0"))
        ma  = str(m.get("ma20", m.get("ma", m.get("sma20", m.get("moving_average", "0.0")))))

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
                }
            ]
        }
    }

# ---------------------------------------------------------------------------
# Agent Logic
# ---------------------------------------------------------------------------

async def generate_with_timeout(prompt: str, timeout: int = LLM_TIMEOUT):
    loop = asyncio.get_running_loop()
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
    if not value or str(value).lower() in ("none", "null", "j", "[]", "{}"):
        if schema_type == "string": return ""
        return None
    
    # If the value is already a list or dict (e.g. from a prior tool result passed back), return it
    if isinstance(value, (list, dict)):
        return value

    try:
        if schema_type == "integer": return int(float(str(value)))
        if schema_type == "number": return float(str(value))
        if schema_type == "boolean": return str(value).lower() in ("true", "1", "yes", "on")
        
        if schema_type in ("array", "object"):
            # Attempt to parse as JSON first
            try: 
                return json.loads(str(value))
            except (json.JSONDecodeError, TypeError):
                # If it looks like a Python dict/list, we could use ast.literal_eval for safety
                try:
                    return ast.literal_eval(str(value))
                except (ValueError, SyntaxError):
                    return None
    except (ValueError, TypeError):
        if schema_type == "string": return str(value)
        return None
        
    return value

async def main():
    mcp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")
    sandbox_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox")
    os.makedirs(sandbox_dir, exist_ok=True)
    watchlist_path = os.path.join(sandbox_dir, "watchlist.json")

    def load_data():
        if os.path.exists(watchlist_path):
            try:
                # Check file size first to avoid JSONDecodeError on empty file
                if os.path.getsize(watchlist_path) == 0:
                    return []
                with open(watchlist_path, 'r', encoding="utf-8") as f:
                    j = json.load(f)
                    return j.get("watchlist", [])
            except (json.JSONDecodeError, OSError):
                # Silently handle empty/invalid JSON as it might be initialized later
                pass
        return []
    
    # Initialize Prefab (using local robust server)
    log_path = Path(__file__).parent / "prefab_server.log"
    # Ensure log file exists or clear it at startup
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(f"--- Prefab Server started at {datetime.now()} ---\n", encoding="utf-8")
    
    server = AgenticPrefabServer(GENERATED, log_path)
    
    # Initial app write to ensure file exists before server starts
    watchlist_data = load_data()
    write_app(0, "Starting", "Initializing dashboard...", watchlist_data, refresh=True)
    
    server.start(reload=True)  # --reload: Prefab watches generated_app.py and hot-reloads the browser on each write
    print(f"Prefab dashboard expected at http://127.0.0.1:5175")
    
    server_params = StdioServerParameters(command=sys.executable, args=[mcp_path])

    latest_thought = "Connecting to market tools..."
    iteration = 0
    status = "Running"

    try:
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                tools_desc = describe_tools(tools)
                
                system_prompt = f"""You are a professional financial analyst agent.
Available tools:
{tools_desc}

Constraint:
- You operate in a loop. Each response must contain EXACTLY ONE action.
- Format your response as:
  THOUGHT: <your reasoning for the next step>
  ACTION: tool_name|arg1|arg2|...
  OR if done:
  THOUGHT: <summary>
  FINAL_ANSWER: <summary>
- Do NOT issue multiple ACTIONs in one response. ONE action per turn only.
- IMPORTANT: Provide arguments in the EXACT order shown in the tool description.
- For optional arguments you don't have data for, use 'none'.
- When calling 'save_advanced_metrics', the 'metrics' arg MUST be a JSON object using EXACTLY these keys:
  {{"volatility": <float>, "spike": <float>, "drop": <float>, "resistance": <float>, "support": <float>, "ma20": <float>}}
  Map tool results: calculate_volatility→volatility, biggest_spike_pct→spike, biggest_drop_pct→drop,
  get_resistance→resistance, get_support→support, calculate_ma→ma20.

Goal:
0. Call 'read_watchlist' on 'watchlist.json' first to see what symbols are already present.
   - If the stock is already there, skip 'write_to_watchlist' and proceed directly to step 2.
   - If the file does not exist yet, call 'create_db' first, then 'write_to_watchlist'.
1. Add any missing stocks to the watchlist using 'write_to_watchlist' (one at a time).
2. Delete any stocks from the watchlist using 'delete_from_watchlist' (one at a time).
3. For each stock, calculate ALL of: Volatility, Extremes, Resistance, Support, and MA (one tool call per turn).
4. After all 5 metrics are ready for a stock, call 'save_advanced_metrics' with ALL metrics in one JSON object.
5. Once all stocks are fully analyzed and saved, emit FINAL_ANSWER.
"""
                task = "Remove 'GOOGL' from the watchlist. Add NVDA and NDAQ to the watchlist. Analyze and calculate all metrics and save them to the watchlist."

                history = []
                for i in range(1, MAX_ITERATIONS + 1):
                    iteration = i
                    print(f"\n--- Iteration {iteration} ---")

                    # Simplified history for the prompt
                    history_text = "\n".join(history[-6:]) if history else "(no prior steps)"
                    prompt = f"{system_prompt}\n\nTask: {task}\n\nRecent History:\n{history_text}\n\nNext single Action?"

                    await asyncio.sleep(LLM_SLEEP_SECONDS)
                    try:
                        response = await generate_with_timeout(prompt)
                    except Exception as e:
                        print(f"  [LLM ERROR] {e}")
                        latest_thought = f"LLM Error: {e}"
                        status = "Error"
                        # Refresh UI with error state
                        watchlist_data = load_data()
                        write_app(iteration, status, latest_thought, watchlist_data)
                        break

                    full_text = (response.text or "").strip()
                    print(f"LLM Output:\n{full_text}")

                    # Extract THOUGHT (first match only)
                    thought_match = re.search(r"THOUGHT:\s*(.*)", full_text, re.IGNORECASE)
                    if thought_match:
                        latest_thought = thought_match.group(1).splitlines()[0].strip()

                    # Update UI with thought immediately (before tool call)
                    watchlist_data = load_data()
                    write_app(iteration, status, latest_thought, watchlist_data)

                    if "FINAL_ANSWER:" in full_text:
                        status = "Finished"
                        latest_thought = full_text.split("FINAL_ANSWER:")[1].strip().splitlines()[0].strip()
                        watchlist_data = load_data()
                        write_app(iteration, status, latest_thought, watchlist_data, refresh=False)
                        print(f"\n--- MISSION COMPLETE ---\n{latest_thought}")

                        print("\nDashboard is online at http://127.0.0.1:5175")
                        print("Keep this terminal open to view the dashboard. Press Ctrl+C to terminate.")
                        try:
                            while True:
                                await asyncio.sleep(3600)
                        except (asyncio.CancelledError, KeyboardInterrupt):
                            pass
                        return

                    # Extract only the FIRST ACTION line (prevent multi-action skip)
                    action_match = re.search(r"^ACTION:\s*(.+)", full_text, re.IGNORECASE | re.MULTILINE)
                    if not action_match:
                        # Fallback: last non-empty line
                        action_line = next((l.strip() for l in reversed(full_text.splitlines()) if l.strip()), "")
                    else:
                        action_line = action_match.group(1).strip()

                    if not action_line or "tool_name|arg1" in action_line:
                        history.append(f"Iteration {iteration}: LLM gave placeholder/empty action. Retrying.")
                        continue

                    # Parse and execute the single tool call
                    try:
                        call = action_line.replace("FUNCTION_CALL:", "").strip()
                        parts = [p.strip() for p in call.split("|")]
                        func_name = parts[0]
                        raw_args = parts[1:]

                        tool = next((t for t in tools if t.name == func_name), None)
                        if not tool:
                            history.append(f"Iteration {iteration}: Unknown tool '{func_name}'")
                            continue

                        props = (tool.inputSchema or {}).get("properties", {})
                        arguments = {n: coerce(v, p.get("type", "string")) for (n, p), v in zip(props.items(), raw_args)}

                        print(f"  [TOOL] Calling {func_name}({arguments})...")
                        result = await session.call_tool(func_name, arguments=arguments)

                        content = ""
                        if result.content:
                            for c in result.content:
                                if hasattr(c, 'text'): content += c.text
                                else: content += str(c)
                        else:
                            content = "Success (no output)"

                        print(f"  [TOOL RESULT] {content}")
                        history.append(f"Iteration {iteration}: {func_name}({arguments}) -> {content}")

                        # Refresh UI immediately after tool writes data
                        watchlist_data = load_data()
                        write_app(iteration, status, latest_thought, watchlist_data)

                    except Exception as e:
                        print(f"  [TOOL ERROR] {e}")
                        history.append(f"Iteration {iteration}: Error calling tool: {e}")
                
                # Final update
                watchlist_data = load_data()
                write_app(iteration, status, latest_thought, watchlist_data, refresh=False)

                print("\nReached max iterations.")
                print("\nDashboard is online at http://127.0.0.1:5175")
                print("Keep this terminal open to view the dashboard. Press Ctrl+C to terminate.")
                try:
                    while True:
                        await asyncio.sleep(3600)
                except (asyncio.CancelledError, KeyboardInterrupt):
                    pass

    except Exception as e:
        print(f"  [FATAL ERROR] {e}")
    finally:
        print("\nShutting down...")
        server.stop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
