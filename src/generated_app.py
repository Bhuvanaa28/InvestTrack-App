from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    Badge, Button, Card, CardContent, CardHeader, CardTitle,
    Checkbox, Column, DataTable, DataTableColumn, H1, H2, H3, Muted, Progress, Ring, Row,
    Tab, Tabs, Text,
)
from prefab_ui.components.charts import (
    BarChart, ChartSeries, LineChart, PieChart, Sparkline,
)

with PrefabApp(css_class="max-w-5xl mx-auto p-6") as app:
    with Card():
        with CardHeader():
            CardTitle('INVESTTRACK FINANCIAL DASHBOARD')
        with CardContent():
            with Tabs(value='market_results'):
                with Tab('Market Results', value='market_results'):
                    with Column(gap=5):
                        with Row(gap=2):
                            Badge('AGENT STATUS: FINISHED', variant='success')
                        with Column(gap=1):
                            Text('💡 Thought: FINAL_ANSWER: Analysis for GOOGL and NVDA is complete and saved to watchlist.json. All metrics (volatility, extremes, resistance, support, and moving average) have been successfully processed and stored.', bold=False)
                        with Column(gap=2):
                            H3('Real-time Watchlist')
                            DataTable(columns=[DataTableColumn(key='Symbol', header='Symbol', align='left'), DataTableColumn(key='Price', header='Price', align='right'), DataTableColumn(key='Change %', header='Change %', align='right'), DataTableColumn(key='Prev Close', header='Prev Close', align='right'), DataTableColumn(key='Sector', header='Sector', align='left')], rows=[{'Symbol': 'GOOGL', 'Price': '$385.69', 'Change %': '0.23%', 'Prev Close': '$384.80', 'Sector': 'Communication Services'}, {'Symbol': 'NVDA', 'Price': '$198.45', 'Change %': '-0.56%', 'Prev Close': '$199.57', 'Sector': 'Technology'}])
                with Tab('Advanced Metrics', value='advanced_metrics'):
                    with Column(gap=5):
                        with Column(gap=1):
                            H2('Advanced Metrics', bold=True)
                        with Column(gap=2):
                            DataTable(columns=[DataTableColumn(key='Symbol', header='Symbol', align='left'), DataTableColumn(key='Volatility %', header='Volatility %', align='right'), DataTableColumn(key='Peak Spike/Drop', header='Peak Spike/Drop', align='left'), DataTableColumn(key='Resistance', header='Resistance', align='left'), DataTableColumn(key='Support', header='Support', align='left'), DataTableColumn(key='SMA 20', header='SMA 20', align='left')], rows=[{'Symbol': 'GOOGL', 'Volatility %': '2.68%', 'Peak Spike/Drop': '9.96% / 3.85%', 'Resistance': '385.69', 'Support': '273.5', 'SMA 20': '0.0'}, {'Symbol': 'NVDA', 'Volatility %': '2.35%', 'Peak Spike/Drop': '5.59% / 4.63%', 'Resistance': '216.61', 'Support': '165.17', 'SMA 20': '0.0'}])
                with Tab('Market Trends', value='market_trends'):
                    with Column(gap=5):
                        with Column(gap=1):
                            H2('Historical Price Trends', bold=True)
                        with Card():
                            with CardContent():
                                with Column(gap=2):
                                    H3('GOOGL Historical (3mo - 63 pts)')
                                    Sparkline(data=[343.69000244140625, 339.7099914550781, 333.0400085449219, 331.25, 322.8599853515625, 324.32000732421875, 318.5799865722656, 310.9599914550781, 309.0, 305.7200012207031, 302.0199890136719, 303.3299865722656, 302.8500061035156, 314.9800109863281, 311.489990234375, 310.8999938964844, 312.8999938964844, 307.3800048828125, 311.760009765625, 306.5199890136719, 303.5799865722656, 303.1300048828125, 300.8800048828125, 298.5199890136719, 306.3599853515625, 307.0400085449219, 308.70001220703125, 303.54998779296875, 302.2799987792969, 305.55999755859375, 310.9200134277344, 307.69000244140625, 307.1300048828125, 301.0, 302.05999755859375, 290.44000244140625, 290.92999267578125, 280.9200134277344, 274.3399963378906, 273.5, 287.55999755859375, 297.3900146484375, 295.7699890136719, 299.989990234375, 305.4599914550781, 317.32000732421875, 318.489990234375, 317.239990234375, 321.30999755859375, 332.9100036621094, 337.1199951171875, 336.0199890136719, 341.67999267578125, 337.4200134277344, 332.2900085449219, 339.32000732421875, 338.8900146484375, 344.3999938964844, 350.3399963378906, 349.7799987792969, 349.94000244140625, 384.79998779296875, 385.69000244140625])
                        with Card():
                            with CardContent():
                                with Column(gap=2):
                                    H3('NVDA Historical (3mo - 63 pts)')
                                    Sparkline(data=[185.61000061035156, 180.33999633789062, 174.19000244140625, 171.8800048828125, 185.41000366210938, 190.0399932861328, 188.5399932861328, 190.0500030517578, 186.94000244140625, 182.80999755859375, 184.97000122070312, 187.97999572753906, 187.89999389648438, 189.82000732421875, 191.5500030517578, 192.85000610351562, 195.55999755859375, 184.88999938964844, 177.19000244140625, 182.47999572753906, 180.0500030517578, 183.0399932861328, 183.33999633789062, 177.82000732421875, 182.64999389648438, 184.77000427246094, 186.02999877929688, 183.13999938964844, 180.25, 183.22000122070312, 181.92999267578125, 180.39999389648438, 178.55999755859375, 172.6999969482422, 175.63999938964844, 175.1999969482422, 178.67999267578125, 171.24000549316406, 167.52000427246094, 165.1699981689453, 174.39999389648438, 175.75, 177.38999938964844, 177.63999938964844, 178.10000610351562, 182.0800018310547, 183.91000366210938, 188.6300048828125, 189.30999755859375, 196.50999450683594, 198.8699951171875, 198.35000610351562, 201.67999267578125, 202.05999755859375, 199.8800048828125, 202.5, 199.63999938964844, 208.27000427246094, 216.61000061035156, 213.1699981689453, 209.25, 199.57000732421875, 198.4499969482422])
