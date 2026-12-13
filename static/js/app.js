/* =========================================================
   CryptoTracker frontend logic
   Talks to the Flask API (app.py) which reuses the same
   CoinGecko data/logic as old_crypto_tracker.py.
========================================================= */

const state = {
  currency: 'usd',
  marketData: [],
  gainers: [],
  losers: [],
  filteredMarket: [],
  sortKey: 'rank',
  sortDir: 1,
  page: 1,
  pageSize: 20,
  searchTerm: '',
  charts: {},
};

const els = {
  pageTitle: document.getElementById('pageTitle'),
  lastUpdated: document.getElementById('lastUpdated'),
  currencySelect: document.getElementById('currencySelect'),
  refreshBtn: document.getElementById('refreshBtn'),
  searchInput: document.getElementById('searchInput'),
  summaryCards: document.getElementById('summaryCards'),
  overviewCount: document.getElementById('overviewCount'),
  trendingGrid: document.getElementById('trendingGrid'),
  gainersTable: document.querySelector('#gainersTable tbody'),
  losersTable: document.querySelector('#losersTable tbody'),
  marketTable: document.querySelector('#marketTable tbody'),
  pagination: document.getElementById('pagination'),
  toastContainer: document.getElementById('toastContainer'),

   // Settings
  settingsCurrencySelect: document.getElementById('settingsCurrencySelect'),
  autoRefreshToggle: document.getElementById('autoRefreshToggle'),
  refreshIntervalSelect: document.getElementById('refreshIntervalSelect'),
  pageSizeSelect: document.getElementById('pageSizeSelect'),
  saveSettingsBtn: document.getElementById('saveSettingsBtn'),
  resetSettingsBtn: document.getElementById('resetSettingsBtn'),
};

/* ---------------- Navigation ---------------- */
const pageTitles = { dashboard:'Dashboard', trending:'Trending Coins', gainers:'Top Gainers', losers:'Top Losers', market:'Market', analytics:'Analytics', settings:'Settings', about:'About', watchlist:'My Watchlist', portfolio:'Portfolio', alerts:'Price Alerts', history:'My History', admin:'Admin Panel' };

document.querySelectorAll('.nav-link').forEach(link => {
  link.addEventListener('click', (e) => {
    e.preventDefault();

    const target = link.dataset.page;

    navigateToPage(target);

    closeSidebar();
  });
});

/* ---------------- Mobile sidebar ---------------- */
const sidebar = document.getElementById('sidebar');
const overlay = document.getElementById('sidebarOverlay');
document.getElementById('hamburgerBtn').addEventListener('click', () => {
  sidebar.classList.add('open');
  overlay.classList.add('show');
});
overlay.addEventListener('click', closeSidebar);
function closeSidebar() {
  sidebar.classList.remove('open');
  overlay.classList.remove('show');
}

/* ---------------- Toasts ---------------- */
function toast(message, type = 'info') {
  const icons = { success: 'fa-circle-check', error: 'fa-circle-exclamation', info: 'fa-circle-info' };
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<i class="fa-solid ${icons[type]}"></i><span>${message}</span>`;
  els.toastContainer.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}
// Load all currencies supported by CoinGecko
async function loadSupportedCurrencies() {
    const selectIds = [
        'currencySelect',
        'settingsCurrencySelect',
        'holdingCurrency',
        'alertCurrency'
    ];

    try {
        const response = await fetch('/api/supported-currencies');
        const result = await response.json();

        if (!result.success || !Array.isArray(result.currencies)) {
            throw new Error('Unable to load currencies');
        }

        selectIds.forEach(id => {
            const select = document.getElementById(id);
            if (!select) return;

            const previousValue = select.value || 'usd';

            select.innerHTML = '';

            result.currencies.forEach(currency => {
                const option = document.createElement('option');

                option.value = currency;
                option.textContent = currency.toUpperCase();

                select.appendChild(option);
            });

            select.value = result.currencies.includes(previousValue)
                ? previousValue
                : 'usd';
        });

    } catch (error) {
        console.error('Currency loading error:', error);
    }
}
/* ---------------- Formatting helpers ---------------- */
function fmtPrice(val, currency) {
  if (val === null || val === undefined) return '—';
  const symbol = {
      usd: '$',
      inr: '₹',
      eur: '€',
      gbp: '£',
      jpy: '¥',
      aud: 'A$',
      cad: 'C$',
      sgd: 'S$',
      rub: '₽',
      cny: 'CN¥',
      chf: 'CHF ',
      krw: '₩',
      aed: 'د.إ',
      brl: 'R$',
      mxn: 'MX$',
      zar: 'R',
      try: '₺',
      sek: 'kr',
      nok: 'kr',
      dkk: 'kr',
      nzd: 'NZ$',
      hkd: 'HK$',
      pln: 'zł',
      thb: '฿'
  }[currency] || `${currency.toUpperCase()} `;
  if (val < 1) return `${symbol}${val.toFixed(6)}`;
  return `${symbol}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}
function fmtCompact(val) {
  if (val === null || val === undefined) return '—';
  return new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 }).format(val);
}
function fmtChange(val) {
  if (val === null || val === undefined) return '—';
  const sign = val >= 0 ? '+' : '';
  return `${sign}${val.toFixed(2)}%`;
}
function changeClass(val) { return val >= 0 ? 'up' : 'down'; }
function changeChip(val) {
  const cls = val >= 0 ? 'chip-up' : 'chip-down';
  const icon = val >= 0 ? 'fa-caret-up' : 'fa-caret-down';
  return `<span class="coin-change ${cls}"><i class="fa-solid ${icon}"></i>${fmtChange(val)}</span>`;
}

/* ---------------- API calls ---------------- */
async function fetchJSON(url) {
  const res = await fetch(url);
  const json = await res.json();
  if (!json.success) throw new Error(json.error || 'Unknown error');
  return json;
}

async function loadAllData(currency) {
  setLoadingState(true);
  try {
    const [marketRes, gainersRes, losersRes] = await Promise.all([
      fetchJSON(`/api/crypto?currency=${currency}`),
      fetchJSON(`/api/gainers?currency=${currency}`),
      fetchJSON(`/api/losers?currency=${currency}`),
    ]);

    state.marketData = marketRes.data.map((d, i) => ({ ...d, rank: i + 1 }));
    state.gainers = gainersRes.data;
    state.losers = losersRes.data;
    state.filteredMarket = [...state.marketData];
    state.page = 1;

    els.lastUpdated.textContent = `Last updated: ${marketRes.last_updated} · ${marketRes.count} coins`;

    renderSummaryCards();
    renderOverviewChart();
    renderTrending();
    renderMovers();
    renderMarketTable();
    renderComparisonChart();

    toast(`Live data refreshed for ${currency.toUpperCase()}`, 'success');
  } catch (err) {
    toast(`Failed to load data: ${err.message}`, 'error');
    renderErrorState(err.message);
  } finally {
    setLoadingState(false);
  }
}

function setLoadingState(loading) {
  els.refreshBtn.classList.toggle('spinning', loading);
  els.refreshBtn.disabled = loading;
  if (loading) {
    els.summaryCards.innerHTML = Array.from({ length: 6 }).map(() =>
      `<div class="stat-card"><div class="skeleton" style="height:14px;width:60%;margin-bottom:14px;"></div><div class="skeleton" style="height:24px;width:80%;"></div></div>`
    ).join('');
  }
}

function renderErrorState(message) {
  els.summaryCards.innerHTML = `<div class="error-state" style="grid-column:1/-1;"><i class="fa-solid fa-triangle-exclamation"></i>${message}<br><span class="muted">Check your internet connection and try Refresh again.</span></div>`;
}

/* ---------------- Dashboard summary cards ---------------- */
function renderSummaryCards() {
  const { marketData, gainers, losers, currency } = state;
  const btc = marketData.find(c => c.id === 'bitcoin');
  const eth = marketData.find(c => c.id === 'ethereum');
  const topGainer = gainers[0];
  const topLoser = losers[0];

  const cards = [
    { label: 'Coins Tracked', value: marketData.length, sub: 'Top by market cap' },
    { label: 'Bitcoin Price', value: btc ? fmtPrice(btc.current_price, currency) : '—', sub: btc ? fmtChange(btc.price_change_percentage_24h) : '', cls: btc ? changeClass(btc.price_change_percentage_24h) : '' },
    { label: 'Ethereum Price', value: eth ? fmtPrice(eth.current_price, currency) : '—', sub: eth ? fmtChange(eth.price_change_percentage_24h) : '', cls: eth ? changeClass(eth.price_change_percentage_24h) : '' },
    { label: 'Highest 24h Gainer', value: topGainer ? topGainer.symbol.toUpperCase() : '—', sub: topGainer ? fmtChange(topGainer.price_change_percentage_24h) : '', cls: 'up' },
    { label: 'Highest 24h Loser', value: topLoser ? topLoser.symbol.toUpperCase() : '—', sub: topLoser ? fmtChange(topLoser.price_change_percentage_24h) : '', cls: 'down' },
    { label: 'Selected Currency', value: currency.toUpperCase(), sub: 'Change in top bar' },
  ];

  els.summaryCards.innerHTML = cards.map(c => `
    <div class="stat-card">
      <div class="stat-label">${c.label}</div>
      <div class="stat-value">${c.value}</div>
      ${c.sub ? `<div class="stat-sub ${c.cls || ''}">${c.sub}</div>` : ''}
    </div>
  `).join('');

  els.overviewCount.textContent = `${marketData.length} coins tracked`;
}

/* ---------------- Trending coins ---------------- */
function renderTrending() {
  const top = state.marketData.slice(0, 12);
  if (!top.length) {
    els.trendingGrid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;"><i class="fa-solid fa-inbox"></i>No trending data available.</div>`;
    return;
  }
  els.trendingGrid.innerHTML = top.map(c => `
    <div class="coin-card">
      <div class="coin-card-top">
        <div style="display:flex;align-items:center;gap:10px;">
          <div class="coin-avatar">${c.symbol.slice(0, 2).toUpperCase()}</div>
          <div>
            <div class="coin-name">${c.name}</div>
            <div class="coin-symbol">${c.symbol}</div>
          </div>
        </div>
        <div class="coin-rank">#${c.rank}</div>
      </div>
      <div class="coin-price mono">${fmtPrice(c.current_price, state.currency)}</div>
      ${changeChip(c.price_change_percentage_24h)}
    </div>
  `).join('');
}

/* ---------------- Gainers / Losers ---------------- */
function renderMovers() {
  els.gainersTable.innerHTML = state.gainers.map((c, i) => `
    <tr>
      <td class="mono">${i + 1}</td>
      <td>${c.name}</td>
      <td class="mono">${c.symbol.toUpperCase()}</td>
      <td class="mono">${fmtPrice(c.current_price, state.currency)}</td>
      <td class="mono up">${fmtChange(c.price_change_percentage_24h)}</td>
    </tr>
  `).join('') || emptyRow(5);

  els.losersTable.innerHTML = state.losers.map((c, i) => `
    <tr>
      <td class="mono">${i + 1}</td>
      <td>${c.name}</td>
      <td class="mono">${c.symbol.toUpperCase()}</td>
      <td class="mono">${fmtPrice(c.current_price, state.currency)}</td>
      <td class="mono down">${fmtChange(c.price_change_percentage_24h)}</td>
    </tr>
  `).join('') || emptyRow(5);

  renderChart('gainersChart', state.gainers, '#2fd67a');
  renderChart('losersChart', state.losers, '#ff5470');
}

function emptyRow(colspan) {
  return `<tr><td colspan="${colspan}" class="empty-state"><i class="fa-solid fa-inbox"></i>No data</td></tr>`;
}

/* ---------------- Charts (Chart.js) ---------------- */
function destroyChart(id) {
  if (state.charts[id]) { state.charts[id].destroy(); delete state.charts[id]; }
}

function renderChart(canvasId, coins, color) {
  destroyChart(canvasId);
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;
  state.charts[canvasId] = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: coins.map(c => c.symbol.toUpperCase()),
      datasets: [{
        label: '24h % change',
        data: coins.map(c => c.price_change_percentage_24h),
        backgroundColor: color,
        borderRadius: 6,
        maxBarThickness: 36,
      }],
    },
    options: chartBaseOptions(),
  });
}

function renderOverviewChart() {
  destroyChart('overviewChart');
  const top10 = state.marketData.slice(0, 10);
  const ctx = document.getElementById('overviewChart');
  state.charts.overviewChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: top10.map(c => c.symbol.toUpperCase()),
      datasets: [{
        label: `Market Cap (${state.currency.toUpperCase()})`,
        data: top10.map(c => c.market_cap),
        backgroundColor: '#7c5cff',
        borderRadius: 6,
        maxBarThickness: 30,
      }],
    },
    options: chartBaseOptions(true),
  });
}

function renderComparisonChart() {
  destroyChart('comparisonChart');
  const top8 = state.marketData.slice(0, 8);
  const ctx = document.getElementById('comparisonChart');
  state.charts.comparisonChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: top8.map(c => c.symbol.toUpperCase()),
      datasets: [{
        label: '24h % change',
        data: top8.map(c => c.price_change_percentage_24h),
        borderColor: '#22d3ee',
        backgroundColor: 'rgba(34,211,238,0.15)',
        tension: 0.35,
        fill: true,
        pointBackgroundColor: '#22d3ee',
      }],
    },
    options: chartBaseOptions(),
  });
}

function chartBaseOptions(compactY = false) {
  return {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      x: { ticks: { color: '#8891a7', font: { family: 'JetBrains Mono', size: 11 } }, grid: { color: 'rgba(255,255,255,0.04)' } },
      y: {
        ticks: {
          color: '#8891a7', font: { family: 'JetBrains Mono', size: 11 },
          callback: v => compactY ? fmtCompact(v) : v + '%',
        },
        grid: { color: 'rgba(255,255,255,0.06)' },
      },
    },
  };
}

/* ---------------- Market table: search, sort, pagination ---------------- */
function applyFilters() {
  const term = state.searchTerm.trim().toLowerCase();

  state.filteredMarket = state.marketData.filter((coin) => {
    if (!term) return true;

    const name = (coin.name || '').toLowerCase();
    const symbol = (coin.symbol || '').toLowerCase();

    return (
      name.includes(term) ||
      symbol.includes(term)
    );
  });

  sortMarketData();

  state.page = 1;

  renderMarketTable();

  // Automatically navigate to Market page when searching
  if (term) {
    document.querySelectorAll('.nav-link').forEach(link => {
      link.classList.remove('active');
    });

    document.querySelectorAll('.page').forEach(page => {
      page.classList.remove('active');
    });

    const marketPage = document.getElementById('page-market');

    if (marketPage) {
      marketPage.classList.add('active');
    }

    const marketNav = document.querySelector(
      '.nav-link[data-page="market"]'
    );

    if (marketNav) {
      marketNav.classList.add('active');
    }

    els.pageTitle.textContent = 'Market';
  }
}

function sortMarketData() {
  const { sortKey, sortDir } = state;
  state.filteredMarket.sort((a, b) => {
    let av = a[sortKey], bv = b[sortKey];
    if (typeof av === 'string') { av = av.toLowerCase(); bv = bv.toLowerCase(); }
    if (av < bv) return -1 * sortDir;
    if (av > bv) return 1 * sortDir;
    return 0;
  });
}

document.querySelectorAll('#marketTable th[data-sort]').forEach(th => {
  th.addEventListener('click', () => {
    const key = th.dataset.sort;
    if (state.sortKey === key) { state.sortDir *= -1; } else { state.sortKey = key; state.sortDir = 1; }
    sortMarketData();
    renderMarketTable();
  });
});

function renderMarketTable() {
  const start = (state.page - 1) * state.pageSize;
  const pageItems = state.filteredMarket.slice(start, start + state.pageSize);

    if (!pageItems.length) {
    els.marketTable.innerHTML = `
      <tr>
        <td colspan="8" class="empty-state">
          <i class="fa-solid fa-magnifying-glass"></i>
          No cryptocurrency found for
          <strong>"${state.searchTerm}"</strong>
        </td>
      </tr>
    `;
  } else {
    els.marketTable.innerHTML = pageItems.map(c => `
      <tr>
        <td class="mono">${c.rank}</td>
        <td>${c.name}</td>
        <td class="mono">${c.symbol.toUpperCase()}</td>
        <td class="mono">${fmtPrice(c.current_price, state.currency)}</td>
        <td class="mono">${fmtCompact(c.market_cap)}</td>
        <td class="mono ${changeClass(c.price_change_percentage_24h)}">
          ${fmtChange(c.price_change_percentage_24h)}
        </td>
        <td class="mono">${fmtPrice(c.ath, state.currency)}</td>
        <td class="mono">${fmtPrice(c.atl, state.currency)}</td>
        <td><button class="watch-star" title="Add to watchlist" onclick="addWatch('${String(c.id).replace(/'/g, "\\'")}','${String(c.name).replace(/'/g, "\\'")}','${String(c.symbol).replace(/'/g, "\\'")}')">★</button></td>
      </tr>
    `).join('');
  }

  renderPagination();
}

function renderPagination() {
  const totalPages = Math.max(1, Math.ceil(state.filteredMarket.length / state.pageSize));
  let html = '';
  html += `<button class="page-btn" ${state.page === 1 ? 'disabled' : ''} data-page="${state.page - 1}"><i class="fa-solid fa-chevron-left"></i></button>`;
  for (let p = 1; p <= totalPages; p++) {
    if (p === 1 || p === totalPages || Math.abs(p - state.page) <= 1) {
      html += `<button class="page-btn ${p === state.page ? 'active' : ''}" data-page="${p}">${p}</button>`;
    } else if (Math.abs(p - state.page) === 2) {
      html += `<span class="muted" style="align-self:center;">…</span>`;
    }
  }
  html += `<button class="page-btn" ${state.page === totalPages ? 'disabled' : ''} data-page="${state.page + 1}"><i class="fa-solid fa-chevron-right"></i></button>`;
  els.pagination.innerHTML = html;

  els.pagination.querySelectorAll('.page-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const p = parseInt(btn.dataset.page);
      if (p >= 1 && p <= totalPages) { state.page = p; renderMarketTable(); }
    });
  });
}

/* ---------------- Export CSV ---------------- */
document.querySelectorAll('[data-export]').forEach(btn => {
  btn.addEventListener('click', () => {
    const type = btn.dataset.export;
    window.location.href = `/api/export?currency=${state.currency}&type=${type}`;
    toast(`Exporting ${type} data as CSV…`, 'info');
  });
});

/* ---------------- Event bindings ---------------- */
els.currencySelect.addEventListener('change', (e) => {
  state.currency = e.target.value;

  // Keep the Settings page dropdown in sync
  if (els.settingsCurrencySelect) {
    els.settingsCurrencySelect.value = state.currency;
  }

  const settings = getSavedSettings();
  settings.currency = state.currency;
  serverSettings = { ...settings };
  if (authenticated) {
    fetch('/api/settings', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(settings)}).catch(()=>{});
    loadAllData(state.currency);
  } else {
    loadPublicDashboard();
  }
});

els.refreshBtn.addEventListener('click', () => { loadAllData(state.currency)});

let searchDebounce;

els.searchInput.addEventListener('input', (e) => {
  clearTimeout(searchDebounce);

  searchDebounce = setTimeout(() => {
    state.searchTerm = e.target.value;
    applyFilters();
  }, 200);
});


els.searchInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();

    clearTimeout(searchDebounce);

    state.searchTerm = els.searchInput.value;

    applyFilters();
  }
});
/* ---------------- Settings ---------------- */

const SETTINGS_KEY = 'cryptoTrackerSettings';

const DEFAULT_SETTINGS = {
  currency: 'usd',
  pageSize: 20,
  autoRefresh: false,
  refreshInterval: 60,
};

let autoRefreshTimer = null;

let serverSettings = { ...DEFAULT_SETTINGS };
function getSavedSettings() { return { ...serverSettings }; }
async function fetchSavedSettings() {
  try { const r = await fetch('/api/settings'); const j = await r.json(); if (j.success) serverSettings = { ...DEFAULT_SETTINGS, ...j.settings }; }
  catch (e) { serverSettings = { ...DEFAULT_SETTINGS }; }
  return serverSettings;
}

function applySettingsToUI(settings) {
  if (els.currencySelect) els.currencySelect.value = settings.currency;
  if (els.settingsCurrencySelect) els.settingsCurrencySelect.value = settings.currency;
  if (els.pageSizeSelect) els.pageSizeSelect.value = String(settings.pageSize);
  if (els.autoRefreshToggle) els.autoRefreshToggle.checked = settings.autoRefresh;
  if (els.refreshIntervalSelect) els.refreshIntervalSelect.value = String(settings.refreshInterval);
}

function applySettingsToState(settings) {
  state.currency = settings.currency;
  state.pageSize = Number(settings.pageSize);
  state.page = 1;
}

function startAutoRefresh(settings) {
  stopAutoRefresh();
  if (settings.autoRefresh) {
    autoRefreshTimer = setInterval(() => {
      loadAllData(state.currency);
    }, Number(settings.refreshInterval) * 1000);
  }
}

function stopAutoRefresh() {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer);
    autoRefreshTimer = null;
  }
}

function loadSavedSettings() {
  const settings = getSavedSettings();
  applySettingsToUI(settings);
  applySettingsToState(settings);
  startAutoRefresh(settings);
}


function saveSettings() {
  const settings = {
    currency: els.settingsCurrencySelect ? els.settingsCurrencySelect.value : DEFAULT_SETTINGS.currency,
    pageSize: els.pageSizeSelect ? Number(els.pageSizeSelect.value) : DEFAULT_SETTINGS.pageSize,
    autoRefresh: els.autoRefreshToggle ? els.autoRefreshToggle.checked : DEFAULT_SETTINGS.autoRefresh,
    refreshInterval: els.refreshIntervalSelect ? Number(els.refreshIntervalSelect.value) : DEFAULT_SETTINGS.refreshInterval,
  };

  fetch('/api/settings', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(settings) })
    .then(r=>r.json()).then(j=>{ if(!j.success) throw new Error(j.error); serverSettings={...settings}; toast('Settings saved to your account','success'); })
    .catch(e=>toast(e.message,'error'));

  applySettingsToUI(settings);
  applySettingsToState(settings);
  startAutoRefresh(settings);

  toast('Settings saved successfully', 'success');

  // Reload data with the newly selected currency/page size
  loadAllData(state.currency);

  // Navigate to Dashboard after saving
  navigateToPage('dashboard');
}


function resetSettings() {
  fetch('/api/settings', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(DEFAULT_SETTINGS)}).catch(()=>{});
  serverSettings = { ...DEFAULT_SETTINGS };

  const settings = { ...DEFAULT_SETTINGS };

  applySettingsToUI(settings);
  applySettingsToState(settings);
  startAutoRefresh(settings);

  toast('Settings reset to default', 'info');

  // Reload data
  loadAllData(settings.currency);

  // Navigate to Dashboard
  navigateToPage('dashboard');
}


/* ---------------- Navigation Helper ---------------- */

function navigateToPage(target) {
  document.querySelectorAll('.nav-link').forEach(link => {
    link.classList.remove('active');
  });

  document.querySelectorAll('.page').forEach(page => {
    page.classList.remove('active');
  });

  const targetPage = document.getElementById(`page-${target}`);

  if (targetPage) {
    targetPage.classList.add('active');
  }

  const targetNav = document.querySelector(
    `.nav-link[data-page="${target}"]`
  );

  if (targetNav) {
    targetNav.classList.add('active');
  }

  els.pageTitle.textContent =
    pageTitles[target] || target;
}


/* ---------------- Settings Button Events ---------------- */

if (els.saveSettingsBtn) {
  els.saveSettingsBtn.addEventListener('click', (e) => {
    e.preventDefault();
    saveSettings();
  });
}


if (els.resetSettingsBtn) {
  els.resetSettingsBtn.addEventListener('click', (e) => {
    e.preventDefault();
    resetSettings();
  });
}

/* ---------------- Authentication and personal tools ---------------- */
let authMode = 'login';
let currentUserIsAdmin = false;
let authenticated = false;
const authPanel = document.getElementById('authPanel');
function setAuthMode(mode){ authMode=mode; document.getElementById('usernameWrap').hidden=mode!=='register'; document.getElementById('authUsername').required=mode==='register'; document.getElementById('authEmail').hidden=mode!=='register'; document.getElementById('authEmail').required=mode==='register'; document.getElementById('authIdentity').hidden=mode==='register'; document.getElementById('authIdentity').required=mode==='login'; document.getElementById('authSubmit').textContent=mode==='register'?'Create account':'Login'; document.getElementById('authMessage').textContent=''; }
document.getElementById('loginTab').onclick=()=>setAuthMode('login');
document.getElementById('registerTab').onclick=()=>setAuthMode('register');
document.getElementById('authForm').addEventListener('submit',async e=>{e.preventDefault(); const payload=authMode==='login'?{identity:document.getElementById('authIdentity').value,password:document.getElementById('authPassword').value}:{username:document.getElementById('authUsername').value,email:document.getElementById('authEmail').value,password:document.getElementById('authPassword').value}; try{const r=await fetch('/api/'+authMode,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const j=await r.json();if(!j.success)throw new Error(j.error);await enterAccount();}catch(err){document.getElementById('authMessage').textContent=err.message;}});
document.getElementById('guestBtn').onclick=()=>{authPanel.classList.remove('show'); authenticated=false; loadPublicDashboard();};
async function enterAccount(){authenticated=true;authPanel.classList.remove('show');document.getElementById('logoutBtn').hidden=false;const me=await fetch('/api/me').then(r=>r.json()).catch(()=>({}));currentUserIsAdmin=!!(me.user&&me.user.is_admin);document.getElementById('adminNav').hidden=!currentUserIsAdmin;await fetchSavedSettings();loadSavedSettings();loadAllData(state.currency);}
async function loadPublicDashboard(){try{const r=await fetch('/api/public-summary?currency='+state.currency);const j=await r.json();if(!j.success)throw new Error(j.error);state.marketData=j.data.map((d,i)=>({...d,rank:i+1}));state.gainers=[];state.losers=[];state.filteredMarket=[...state.marketData];renderSummaryCards();renderTrending();renderMarketTable();document.getElementById('lastUpdated').textContent='Public preview · '+j.count+' market assets available after login';}catch(e){toast(e.message,'error');}}
async function apiFeature(url,method='GET',body=null){const opts={method,headers:{'Content-Type':'application/json'}};if(body)opts.body=JSON.stringify(body);const r=await fetch(url,opts);const j=await r.json();if(!j.success)throw new Error(j.error||'Request failed');return j;}
async function renderWatchlist(){const box=document.getElementById('watchlistContent');try{const j=await apiFeature('/api/watchlist');box.innerHTML=j.data.length?j.data.map(x=>`<div class="feature-row"><span><b>${x.coin_name}</b> (${x.coin_symbol.toUpperCase()})</span><button onclick="removeWatch('${x.coin_id}')">Remove</button></div>`).join(''):'Your watchlist is empty. Use the star button from market rows to add coins.';}catch(e){box.textContent=e.message;}}
window.addWatch=async(id,name,symbol)=>{if(!authenticated){authPanel.classList.add('show');return;}try{await apiFeature('/api/watchlist','POST',{coin_id:id,name,symbol});toast(name+' added to watchlist','success');}catch(e){toast(e.message,'error');}};
window.removeWatch=async id=>{try{await apiFeature('/api/watchlist?coin_id='+encodeURIComponent(id),'DELETE');renderWatchlist();}catch(e){toast(e.message,'error');}};
async function renderPortfolio(){const box=document.getElementById('portfolioContent');try{const j=await apiFeature('/api/portfolio');box.innerHTML=j.data.length?j.data.map(x=>`<div class="feature-row"><span><b>${x.coin_name}</b> · ${x.quantity} ${x.coin_symbol.toUpperCase()} · Value ${Number(x.current_value||0).toFixed(2)} ${x.currency.toUpperCase()} · P/L <b class="${x.pnl>=0?'up':'down'}">${Number(x.pnl||0).toFixed(2)} (${Number(x.pnl_pct||0).toFixed(2)}%)</b></span><button onclick="removeHolding(${x.id})">Remove</button></div>`).join(''):'No holdings added yet.';const canvas=document.getElementById('portfolioChart');if(canvas&&window.Chart){if(window.portfolioPie)window.portfolioPie.destroy();if(j.data.length)window.portfolioPie=new Chart(canvas,{type:'doughnut',data:{labels:j.data.map(x=>x.coin_name),datasets:[{data:j.data.map(x=>Math.max(0,Number(x.current_value||0)))}]},options:{responsive:true,plugins:{legend:{labels:{color:'#cbd5e1'}}}}});}}catch(e){box.textContent=e.message;}}
window.removeHolding=async id=>{await apiFeature('/api/portfolio?id='+id,'DELETE');renderPortfolio();};
async function renderAlerts(){const box=document.getElementById('alertsContent');try{const j=await apiFeature('/api/alerts');box.innerHTML=j.data.length?j.data.map(x=>`<div class="feature-row"><span><b>${x.coin_name}</b> ${x.direction} ${x.target_price} ${x.currency.toUpperCase()} · ${x.is_triggered?'Triggered '+(x.triggered_at||''): 'Pending'}</span><button onclick="removeAlert(${x.id})">Remove</button></div>`).join(''):'No alerts created yet.';}catch(e){box.textContent=e.message;}}
window.removeAlert=async id=>{await apiFeature('/api/alerts?id='+id,'DELETE');renderAlerts();};
async function renderHistory(){const box=document.getElementById('historyContent');try{const j=await apiFeature('/api/history');box.innerHTML=j.data.map(x=>`<div class="feature-row"><span>${x.action} — ${x.details||''}</span><small>${x.created_at}</small></div>`).join('')||'No activity yet.';}catch(e){box.textContent=e.message;}}
async function renderAdmin(){const box=document.getElementById('adminContent');if(!currentUserIsAdmin){box.textContent='Admin access required.';return;}try{const j=await apiFeature('/api/admin/users');box.innerHTML=`<div class="feature-row"><strong>Total registered users: ${j.total_users ?? j.data.length}</strong></div>`+ (j.data.map(x=>`<div class="feature-row"><span><b>${x.username}</b> · ${x.email}</span><small>${x.is_admin?'Admin':'User'} · ${x.created_at}</small></div>`).join('')||'No users found.');}catch(e){box.textContent=e.message;}}
document.getElementById('holdingForm').addEventListener('submit',async e=>{e.preventDefault();try{await apiFeature('/api/portfolio','POST',{coin_id:document.getElementById('holdingCoin').value,name:document.getElementById('holdingName').value,symbol:document.getElementById('holdingSymbol').value,quantity:document.getElementById('holdingQty').value,buy_price:document.getElementById('holdingPrice').value,currency:document.getElementById('holdingCurrency').value});e.target.reset();renderPortfolio();}catch(err){toast(err.message,'error');}});
document.getElementById('alertForm').addEventListener('submit',async e=>{e.preventDefault();try{await apiFeature('/api/alerts','POST',{coin_id:document.getElementById('alertCoin').value,name:document.getElementById('alertName').value,target_price:document.getElementById('alertPrice').value,direction:document.getElementById('alertDirection').value,currency:document.getElementById('alertCurrency').value});e.target.reset();renderAlerts();}catch(err){toast(err.message,'error');}});
const oldNavigateToPage=navigateToPage;
navigateToPage=function(target){if(target==='admin'&&!currentUserIsAdmin){toast('Admin access required','error');return;}if(['trending','gainers','losers','market','analytics','settings','watchlist','portfolio','alerts','history','admin'].includes(target)&&!authenticated){authPanel.classList.add('show');setAuthMode('login');return;}oldNavigateToPage(target);if(authenticated)apiFeature('/api/activity','POST',{action:'Page visit',details:target}).catch(()=>{});if(target==='watchlist')renderWatchlist();if(target==='portfolio')renderPortfolio();if(target==='alerts')renderAlerts();if(target==='history')renderHistory();if(target==='admin')renderAdmin();if(target==='settings')fetchSavedSettings().then(applySettingsToUI);};
document.getElementById('searchInput').addEventListener('change',()=>{if(authenticated&&state.searchTerm)apiFeature('/api/activity','POST',{action:'Search',details:state.searchTerm}).catch(()=>{});});
document.getElementById('logoutBtn').addEventListener('click', async (e) => {
  e.preventDefault();
  const button = document.getElementById('logoutBtn');
  button.disabled = true;
  try {
    const response = await fetch('/api/logout', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json' },
      cache: 'no-store'
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok || result.success !== true) {
      throw new Error(result.error || `Logout failed (HTTP ${response.status})`);
    }

    authenticated = false;
    currentUserIsAdmin = false;
    button.hidden = true;
    document.getElementById('adminNav').hidden = true;
    authPanel.classList.remove('show');
    navigateToPage('dashboard');
    loadPublicDashboard();
    toast('Logged out successfully', 'success');
  } catch (error) {
    toast(error.message || 'Unable to logout. Please try again.', 'error');
  } finally {
    button.disabled = false;
  }
});
(async()=>{
  await loadSupportedCurrencies();
  try{const r=await fetch('/api/me');const j=await r.json();if(j.authenticated){await enterAccount();}else{loadPublicDashboard();authPanel.classList.add('show');}}catch(e){loadPublicDashboard();}})();
