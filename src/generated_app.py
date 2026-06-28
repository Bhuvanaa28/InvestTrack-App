from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    Badge, Button, Card, CardContent, CardHeader, CardTitle,
    Checkbox, Column, DataTable, DataTableColumn, Embed, H1, H2, H3, Muted, Progress, Ring, Row,
    Tab, Tabs, Text,
)
from prefab_ui.components.charts import (
    BarChart, ChartSeries, LineChart, PieChart, Sparkline,
)

with PrefabApp(css_class="max-w-5xl mx-auto p-6") as app:
    with Column(gap=2):
        Text("💡 Thought: I have removed 'GOOGL' from the watchlist, added 'NVDA' and 'NDAQ', and successfully calculated and saved all financial metrics (volatility, extremes, resistance, support, and MA20) for both symbols to 'watchlist.json'.", bold=False)
        Embed(html='<script>\n    // Save tab selection to localStorage\n    document.addEventListener(\'click\', function(e) {\n        const tabEl = e.target.closest(\'[role="tab"], .prefab-tab, button\');\n        if (tabEl) {\n            const val = tabEl.getAttribute(\'data-value\') || tabEl.innerText.trim();\n            if (val && val.length < 50) {\n                localStorage.setItem(\'prefab_active_tab\', val);\n            }\n        }\n    });\n\n    // Restore tab selection\n    function restoreTab() {\n        const active = localStorage.getItem(\'prefab_active_tab\');\n        if (active) {\n            const tabs = document.querySelectorAll(\'[role="tab"], .prefab-tab, button\');\n            for (let t of tabs) {\n                if (t.innerText.trim() === active || t.getAttribute(\'data-value\') === active) {\n                    t.click();\n                    break;\n                }\n            }\n        }\n    }\n    setTimeout(restoreTab, 400);\n    setTimeout(restoreTab, 800); // Fail-safe second attempt\n    </script>', height="0px", width="0px")
        with Card():
            with CardHeader():
                CardTitle('INVESTTRACK FINANCIAL DASHBOARD')
            with CardContent():
                with Tabs():
                    with Tab('Market Results', value='market_results'):
                        with Column(gap=5):
                            with Row(gap=2):
                                Badge('AGENT STATUS: FINISHED', variant='success')
                            with Column(gap=2):
                                H3('Real-time Watchlist')
                                DataTable(columns=[DataTableColumn(key='Symbol', header='Symbol', align='left'), DataTableColumn(key='Price', header='Price', align='right'), DataTableColumn(key='Change %', header='Change %', align='right'), DataTableColumn(key='Prev Close', header='Prev Close', align='right'), DataTableColumn(key='Sector', header='Sector', align='left')], rows=[{'Symbol': 'NVDA', 'Price': '$192.53', 'Change %': '-1.64%', 'Prev Close': '$195.74', 'Sector': 'Not Found'}, {'Symbol': 'NDAQ', 'Price': '$78.56', 'Change %': '1.17%', 'Prev Close': '$77.65', 'Sector': 'Not Found'}])
                    with Tab('Advanced Metrics', value='advanced_metrics'):
                        with Column(gap=5):
                            with Column(gap=1):
                                H2('Advanced Metrics', bold=True)
                            with Column(gap=2):
                                DataTable(columns=[DataTableColumn(key='Symbol', header='Symbol', align='left'), DataTableColumn(key='Volatility %', header='Volatility %', align='right'), DataTableColumn(key='Peak Spike/Drop', header='Peak Spike/Drop', align='left'), DataTableColumn(key='Resistance', header='Resistance', align='left'), DataTableColumn(key='Support', header='Support', align='left'), DataTableColumn(key='SMA 20', header='SMA 20', align='left')], rows=[{'Symbol': 'NVDA', 'Volatility %': '2.61%', 'Peak Spike/Drop': '6.26% / 6.2%', 'Resistance': '235.74', 'Support': '192.53', 'SMA 20': '207.77'}, {'Symbol': 'NDAQ', 'Volatility %': '2.16%', 'Peak Spike/Drop': '2.58% / 6.72%', 'Resistance': '92.81', 'Support': '77.65', 'SMA 20': '86.06'}])
