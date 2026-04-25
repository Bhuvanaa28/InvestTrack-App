// ── InvestTrack Premium Dashboard Controller ───────────────────────────
// Handles SPA-style navigation, real-time updates, and complex UI rendering.

(() => {
    'use strict';

    // ── DOM References ───────────────────────────────────────────────────
    const $ = (s) => document.querySelector(s);
    const $$ = (s) => document.querySelectorAll(s);

    // Navigation & Paneling
    const navItems = $$('.nav-item');
    const panels = $$('.panel');

    // Dashboard Items
    const elWatchlistDb = $('#watchlist-dashboard');
    const elAlertsDb = $('#alerts-dashboard');
    const elWatchlistEmptyDb = $('#watchlist-empty-dashboard');
    const elAlertsEmptyDb = $('#alerts-empty-dashboard');
    const elStatWatchlistCount = $('#stat-watchlist-count');
    const elStatDailyPerf = $('#stat-daily-perf');
    const elStatAlertsCount = $('#stat-alerts-count');

    // Global Watchlist
    const elWatchlist = $('#watchlist');
    const elWatchlistEmpty = $('#watchlist-empty');

    // Global Alerts
    const elPendingList = $('#alerts-pending-list');
    const elHistoryList = $('#alerts-history-list');
    const elPendingEmpty = $('#alerts-pending-empty');
    const elHistoryEmpty = $('#alerts-history-empty');
    const elBtnClearHistory = $('#btn-clear-history');
    const elPendingCountLabel = $('#pending-count-label');
    const elAlertBadge = $('#alert-badge');


    // Actions & Inputs
    const elInputSymbol = $('#input-symbol');
    const elBtnAdd = $('#btn-add');
    const elBtnRefresh = $('#btn-refresh');
    const elBtnAckAll = $('#btn-ack-all');

    // Settings
    const elInputApiKey = $('#input-apikey');
    const elBtnSaveKey = $('#btn-save-apikey');
    const elBtnTestApi = $('#btn-test-api');
    const elApiKeyStatus = $('#apikey-status');

    // Alert Modal
    const elAlertOverlay = $('#alert-config-overlay');
    const elBtnCloseAlert = $('#btn-close-alert-config');
    const elAlertSymbol = $('#alert-config-symbol');
    const elSelectAlertType = $('#select-alert-type');
    const elSelectAlertDirection = $('#select-alert-direction');
    const elSelectAlertWindow = $('#select-alert-window');
    const elInputAlertThreshold = $('#input-alert-threshold');
    const elAlertUnitSymbol = $('#alert-unit-symbol');
    const elAlertSetupPreview = $('#alert-setup-preview');
    const elBtnSaveAlert = $('#btn-save-alert');
    const elActiveRulesArea = $('#section-active-rules');
    const elActiveRulesList = $('#list-active-rules');

    // Assistant Chat
    const elChatHistory = $('#chat-history');
    const elInputChat = $('#input-chat');
    const elBtnSendChat = $('#btn-send-chat');




    let currentAlertSymbol = null;
    let currentAlertMode = 'price';
    let lastSeenAlertCount = 0;

    // ── API Configuration ───────────────────────────────────────────────
    const API_BASE = '/api';

    async function apiRequest(endpoint, method = 'GET', body = null) {
        const options = {
            method,
            headers: { 'Content-Type': 'application/json' }
        };
        if (body) options.body = JSON.stringify(body);
        try {
            const res = await fetch(`${API_BASE}${endpoint}`, options);
            return await res.json();
        } catch (e) {
            console.error(`API Error (${endpoint}):`, e);
            return null;
        }
    }

    // ── Init ─────────────────────────────────────────────────────────────
    async function init() {
        await refreshData();
        bindEvents();
        // Auto-refresh every 30 seconds for live feel
        setInterval(refreshData, 30000);
    }

    async function refreshData() {
        const data = await apiRequest('/storage');
        if (data) {
            updateDashboard(data);
            renderWatchlist(data.watchlist);
            renderAlerts(data.pendingAlerts, data.alertHistory);
            loadSettings(data.apiKey);
        }
    }


    // ── Dashboard Section ───────────────────────────────────────────────
    function updateDashboard(data) {
        const watchlist = data.watchlist || [];
        const alerts = data.pendingAlerts || [];

        // Stats
        elStatWatchlistCount.textContent = watchlist.length;
        elStatAlertsCount.textContent = alerts.length;
        elStatAlertsCount.parentElement.classList.toggle('red', alerts.length > 0);


        let avgChange = 0;
        if (watchlist.length > 0) {
            const validChanges = watchlist.filter(i => i.changePct).map(i => parseFloat(i.changePct));
            if (validChanges.length > 0) {
                avgChange = validChanges.reduce((a, b) => a + b, 0) / validChanges.length;
            }
        }
        elStatDailyPerf.textContent = `${avgChange >= 0 ? '+' : ''}${avgChange.toFixed(2)}%`;
        elStatDailyPerf.parentElement.className = `stat-card accent ${avgChange >= 0 ? 'green' : 'red'}`;

        // Mini Watchlist
        elWatchlistDb.innerHTML = '';
        console.log(`Updating Dashboard: ${watchlist.length} items found.`);
        const priority = watchlist; // Show all items to ensure visibility

        elWatchlistEmptyDb.classList.toggle('hidden', priority.length > 0);
        priority.forEach(item => {
            const li = document.createElement('li');
            const sym = getCurrencySymbol(item.symbol, item.currency);
            li.innerHTML = `
                <span class="db-sym">${item.symbol}</span>
                <span class="db-price ${getChangeClass(item.change)}">${sym}${item.price?.toFixed(2) || '---'}</span>
            `;
            elWatchlistDb.appendChild(li);
        });

        // Mini Alerts
        elAlertsDb.innerHTML = '';
        const recentAlerts = alerts.slice(-3).reverse();
        elAlertsEmptyDb.classList.toggle('hidden', recentAlerts.length > 0);
        recentAlerts.forEach(a => {
            const li = document.createElement('li');
            li.innerHTML = `
                <span class="db-alert-msg">${a.message}</span>
                <span class="db-alert-time">${formatTime(a.timestamp)}</span>
            `;
            elAlertsDb.appendChild(li);
        });
    }

    // ── Components Rendering ──────────────────────────────────────────────
    function renderWatchlist(watchlist = []) {
        elWatchlistEmpty.classList.toggle('hidden', watchlist.length > 0);
        elWatchlist.innerHTML = '';

        watchlist.forEach(item => {
            const div = document.createElement('div');
            div.className = 'stock-card';
            const sym = getCurrencySymbol(item.symbol, item.currency);
            const moveCls = getChangeClass(item.change);

            div.innerHTML = `
                <div class="card-header">
                   <div>
                      <div class="card-symbol">${item.symbol}</div>
                      <div class="stock-updated">${formatTime(item.lastUpdated)}</div>
                   </div>
                   <div class="item-actions">
                      <button class="action-btn btn-alert ${item.alerts?.length > 0 ? 'alert-active' : ''}" title="Alerts">
                         <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.73 21a2 2 0 0 1-3.46 0" />
                         </svg>
                      </button>
                      <button class="action-btn btn-delete" title="Remove">
                         <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                             <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
                         </svg>
                      </button>
                   </div>
                </div>
                <div class="price-view">
                   <div class="price-now">${sym}${item.price?.toFixed(2) || '---'}</div>
                   <div class="price-change ${moveCls}">${item.change?.toFixed(2) || '0.00'} (${item.changePct || '0%'})</div>
                </div>
                ${item.alerts?.length > 0 ? `<div class="active-rules-chip">${item.alerts.length} Rules Active</div>` : ''}
            `;


            div.querySelector('.btn-delete').onclick = () => removeStock(item.symbol);
            div.querySelector('.btn-alert').onclick = () => openAlertConfig(item.symbol, item);

            const elChip = div.querySelector('.active-rules-chip');
            if (elChip) elChip.onclick = () => openAlertConfig(item.symbol, item);

            elWatchlist.appendChild(div);

        });
    }

    function renderAlerts(pending = [], history = []) {
        // Pending
        elPendingList.innerHTML = '';
        elPendingEmpty.classList.toggle('hidden', pending.length > 0);
        elPendingCountLabel.textContent = `${pending.length} New`;

        const currentPendingCount = pending.length;
        if (currentPendingCount > lastSeenAlertCount) {
            elAlertBadge.textContent = currentPendingCount > 99 ? '99+' : currentPendingCount;
            elAlertBadge.classList.remove('hidden');
        } else if (currentPendingCount === 0) {
            elAlertBadge.classList.add('hidden');
        }

        pending.slice().reverse().forEach(a => {
            const li = document.createElement('li');
            li.className = 'alert-item pending';
            li.innerHTML = `
                <div class="alert-header">
                   <span class="alert-type-badge">${a.type.toUpperCase()}</span>
                   <span class="alert-symbol">${a.symbol}</span>
                   <span class="alert-time">${formatTime(a.timestamp)}</span>
                </div>
                <div class="alert-message">${a.message}</div>
                <button class="btn-ack" title="Acknowledge">
                   <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <polyline points="20 6 9 17 4 12" />
                   </svg>
                </button>
            `;
            li.querySelector('.btn-ack').onclick = () => acknowledgeAlert(a.id);
            elPendingList.appendChild(li);
        });

        // History
        elHistoryList.innerHTML = '';
        elHistoryEmpty.classList.toggle('hidden', history.length > 0);
        history.slice().reverse().forEach(a => {
            const li = document.createElement('li');
            li.className = 'alert-item archived';
            li.innerHTML = `
                <div class="alert-header">
                   <span class="alert-type-badge">${a.type.toUpperCase()}</span>
                   <span class="alert-symbol">${a.symbol}</span>
                   <span class="alert-time">${formatTime(a.timestamp)}</span>
                </div>
                <div class="alert-message">${a.message}</div>
            `;
            elHistoryList.appendChild(li);
        });
    }

    async function acknowledgeAlert(id) {
        const res = await apiRequest(`/alerts/acknowledge/${id}`, 'POST');
        if (res && res.success) {
            refreshData();
        }
    }


    function loadSettings(apiKey) {
        if (apiKey) elInputApiKey.value = apiKey;
    }

    // ── Navigation & Events ─────────────────────────────────────────────
    function bindEvents() {
        navItems.forEach(item => {
            item.onclick = async () => {
                const target = item.dataset.tab;
                navItems.forEach(i => i.classList.toggle('active', i === item));
                panels.forEach(p => p.classList.toggle('active', p.id === `panel-${target}`));

                if (target === 'alerts') {
                    const data = await apiRequest('/storage');
                    lastSeenAlertCount = (data.triggeredAlerts || []).length;
                    elAlertBadge.classList.add('hidden');
                }
            };
        });

        elBtnAdd.onclick = addStock;
        elInputSymbol.onkeydown = (e) => { if (e.key === 'Enter') addStock(); };

        elBtnRefresh.onclick = async () => {
            elBtnRefresh.classList.add('spinning');
            const data = await apiRequest('/refresh', 'POST');
            if (data) {
                updateDashboard(data);
                renderWatchlist(data.watchlist);
                renderAlerts(data.pendingAlerts, data.alertHistory);
            }
            elBtnRefresh.classList.remove('spinning');
        };


        elBtnSaveKey.onclick = async () => {
            const apiKey = elInputApiKey.value.trim();
            const res = await apiRequest('/settings', 'POST', { apiKey });
            if (res && res.success) showStatus(elApiKeyStatus, 'Settings saved ✓', 'success');
        };

        elBtnTestApi.onclick = async () => {
            const apiKey = elInputApiKey.value.trim();
            showStatus(elApiKeyStatus, 'Testing...', 'neutral');
            const res = await apiRequest('/test-api', 'POST', { apiKey });
            if (res && res.ok) showStatus(elApiKeyStatus, `Success!`, 'success');
            else showStatus(elApiKeyStatus, `Failed: ${res?.error || 'Unknown error'}`, 'error');
        };

        elBtnClearHistory.onclick = async () => {
            if (confirm('Permanently purge alert history?')) {
                await apiRequest('/alerts/history/clear', 'POST');
                refreshData();
            }
        };

        elBtnSendChat.onclick = sendChatMessage;
        elInputChat.onkeydown = (e) => { if (e.key === 'Enter') sendChatMessage(); };



        elBtnCloseAlert.onclick = () => elAlertOverlay.classList.add('hidden');
        elBtnSaveAlert.onclick = saveAlert;

        elSelectAlertType.onchange = updateAlertUI;
        elSelectAlertDirection.onchange = updateAlertUI;
        elSelectAlertWindow.onchange = updateAlertUI;
        elInputAlertThreshold.oninput = updateAlertUI;

        elBtnAckAll.onclick = async () => {
            if (confirm('Acknowledge all pending alerts? They will be moved to history.')) {
                await apiRequest('/alerts/acknowledge/all', 'POST');
                refreshData();
            }
        };
    }

    // ── Logic Functions ──────────────────────────────────────────────────
    async function addStock() {
        const symbol = elInputSymbol.value.trim().toUpperCase();
        if (!symbol) return;
        const res = await apiRequest('/watchlist', 'POST', { symbol });
        if (res && !res.error) {
            elInputSymbol.value = '';
            refreshData();
        } else {
            alert(res?.error || 'Failed to add stock. Symbol might be invalid.');
        }

    }

    async function removeStock(symbol) {
        if (confirm(`Remove ${symbol} from watchlist?`)) {
            await apiRequest(`/watchlist/${symbol}`, 'DELETE');
            refreshData();
        }
    }

    function openAlertConfig(symbol, item) {
        currentAlertSymbol = symbol;
        elAlertSymbol.textContent = symbol;

        // Render Existing Rules
        const alerts = item.alerts || [];
        elActiveRulesArea.classList.toggle('hidden', alerts.length === 0);
        elActiveRulesList.innerHTML = '';

        alerts.forEach(rule => {
            const li = document.createElement('li');
            li.className = 'mini-rule-item';

            const typeLabel = rule.type === 'price_level' ? 'Target Price' :
                rule.type === 'price_change' ? 'Target Change' :
                    rule.type === 'volatility' ? 'Volatility' : rule.type;

            const condition = rule.type === 'price_level' ? `$${rule.threshold_value}` :
                `${rule.threshold_value}%`;

            li.innerHTML = `
                <div class="rule-info">
                    <span class="rule-type">${typeLabel}</span>
                    <span class="rule-detail">${rule.direction.toUpperCase()} ${condition} (${rule.time_window})</span>
                </div>
                <button class="btn-rule-del" title="Delete Rule">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
                    </svg>
                </button>
            `;
            li.querySelector('.btn-rule-del').onclick = () => removeAlertRule(symbol, rule.id);
            elActiveRulesList.appendChild(li);
        });

        // Reset Add Rule form
        elSelectAlertType.value = 'price_level';
        elSelectAlertDirection.value = 'down';
        elSelectAlertWindow.value = 'active';
        elInputAlertThreshold.value = '';

        elAlertOverlay.classList.remove('hidden');
        updateAlertUI();
    }

    async function removeAlertRule(symbol, alertId) {
        if (!confirm(`Remove this alert rule for ${symbol}?`)) return;
        const res = await apiRequest(`/watchlist/${symbol}/alert/${alertId}`, 'DELETE');
        if (res && res.success) {
            refreshData();
            // Re-open/update the modal to show it's gone
            const data = await apiRequest('/storage');
            const item = data.watchlist.find(i => i.symbol === symbol);
            if (item) openAlertConfig(symbol, item);
            else elAlertOverlay.classList.add('hidden');
        }
    }



    function updateAlertUI() {
        const type = elSelectAlertType.value;
        const dir = elSelectAlertDirection.value;
        const win = elSelectAlertWindow.value;
        const val = elInputAlertThreshold.value || '0';

        elAlertUnitSymbol.textContent = type === 'price_level' ? '$' : '%';

        let text = "";
        if (type === 'price_level') {
            text = `Trigger when price hits ${dir === 'up' ? '>= ' : '<= '}$${val}`;
        } else if (type === 'price_change') {
            text = `Trigger if a ${val}% ${dir === 'up' ? 'spike' : 'drop'} occurs within ${win === 'active' ? 'Intraday' : win}`;
        } else if (type === 'volatility') {
            text = `Trigger if volatility exceeds ${val}%`;
        }
        elAlertSetupPreview.textContent = text;
    }

    async function saveAlert() {
        const val = parseFloat(elInputAlertThreshold.value);
        if (isNaN(val)) return;

        const payload = {
            alert_type: elSelectAlertType.value,
            direction: elSelectAlertDirection.value,
            threshold_value: val,
            threshold_unit: elSelectAlertType.value === 'price_level' ? 'price' : 'percent',
            time_window: elSelectAlertWindow.value === 'active' ? 'intraday' : elSelectAlertWindow.value,
            confidence: 'high',
            source: 'user_defined'
        };

        const res = await apiRequest(`/watchlist/${currentAlertSymbol}/alert`, 'POST', payload);
        if (res && res.success) {
            elAlertOverlay.classList.add('hidden');
            refreshData();
        }
    }


    async function sendChatMessage() {
        const msg = elInputChat.value.trim();
        if (!msg) return;

        appendMessage('user', msg);
        elInputChat.value = '';

        const loader = appendLoadingIndicator();

        const res = await apiRequest('/chat', 'POST', { message: msg });
        loader.remove();

        if (res && res.response) {
            appendMessage('ai', res.response);
        } else {
            appendMessage('ai', "I'm sorry, I encountered an error processing your request.");
        }
    }

    function appendMessage(role, text) {
        const div = document.createElement('div');
        div.className = `chat-msg ${role}`;
        div.innerHTML = `<div class="bubble">${text}</div>`;
        elChatHistory.appendChild(div);
        elChatHistory.scrollTop = elChatHistory.scrollHeight;
    }

    function appendLoadingIndicator() {
        const div = document.createElement('div');
        div.className = 'typing-indicator';
        div.textContent = 'AI is processing...';
        elChatHistory.appendChild(div);
        elChatHistory.scrollTop = elChatHistory.scrollHeight;
        return div;
    }


    // ── Utils ────────────────────────────────────────────────────────────

    function getChangeClass(change) {
        if (!change) return 'neutral';
        return change > 0 ? 'up' : 'down';
    }

    function formatTime(iso) {
        if (!iso) return 'Never';
        const d = new Date(iso);
        const options = { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' };
        return d.toLocaleString([], options);
    }

    function getCurrencySymbol(symbol, code) {
        if (code === 'INR') return '₹';
        if (code === 'GBP' || code === 'GBp') return '£';
        if (code === 'EUR') return '€';
        if (code === 'HKD') return 'HK$';
        if (code === 'CAD') return 'C$';
        const suffixes = { '.NS': '₹', '.BO': '₹', '.L': '£', '.HK': 'HK$', '.TO': 'C$', '.SI': 'S$' };
        for (const s in suffixes) if (symbol?.endsWith(s)) return suffixes[s];
        return '$';
    }

    function showStatus(el, msg, type) {
        el.textContent = msg;
        el.className = `status-msg ${type}`;
        setTimeout(() => { el.textContent = ''; el.className = 'status-msg'; }, 3000);
    }

    // Start
    init();
})();
