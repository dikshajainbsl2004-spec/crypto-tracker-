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
const pageTitles = {
  dashboard: 'Dashboard', trending: 'Trending Coins', gainers: 'Top Gainers',
  losers: 'Top Losers', market: 'Market', analytics: 'Analytics',
  settings: 'Settings', about: 'About',
};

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
  }[currency] || '';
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

  // Persist just the currency choice (without resetting other saved settings)
  const settings = getSavedSettings();
  settings.currency = state.currency;
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));

  loadAllData(state.currency);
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

function getSavedSettings() {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    if (!raw) return { ...DEFAULT_SETTINGS };
    return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
  } catch (e) {
    return { ...DEFAULT_SETTINGS };
  }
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

  // Save in browser so settings persist across visits
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));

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
  // Remove saved settings
  localStorage.removeItem(SETTINGS_KEY);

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

/* ---------------- Init ---------------- */
loadSavedSettings();
loadAllData(state.currency);
