/**
 * A股回测系统 - 前端交互逻辑
 */

const API_BASE = '';
let currentMode = 'single';
let comboResults = {}; // {code: resultData}
let activeStockCode = '';
let equityChart = null;
let klineChart = null;

// ==================== 模式切换 ====================

function toggleSidebar() {
  document.getElementById('sidebar').classList.toggle('open');
  document.getElementById('sidebarOverlay').classList.toggle('show');
}

function switchMode(mode, evt) {
  currentMode = mode;
  document.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
  evt.target.classList.add('active');
  // 手机上切换模式后关闭侧边栏
  if (window.innerWidth <= 768) {
    document.getElementById('sidebar').classList.remove('open');
    document.getElementById('sidebarOverlay').classList.remove('show');
  }

  document.getElementById('single-stock-input').style.display = mode === 'single' ? '' : 'none';
  document.getElementById('combo-stock-input').style.display = mode === 'combo' ? '' : 'none';
  document.getElementById('extreme-stock-input').style.display = mode === 'extreme' ? '' : 'none';

  // 极端模式隐藏不需要的配置区
  const hideSections = document.querySelectorAll('.config-section');
  hideSections.forEach(s => {
    if (s.querySelector('h3') && (s.querySelector('h3').textContent.includes('指标') || s.querySelector('h3').textContent.includes('规则'))) {
      s.style.display = mode === 'extreme' ? 'none' : '';
    }
  });

  // 清空结果
  document.getElementById('welcomeMsg').style.display = '';
  document.getElementById('resultsContainer').innerHTML = '';
  if (equityChart) { equityChart.destroy(); equityChart = null; }
  if (klineChart) { klineChart.destroy(); klineChart = null; }
}

// ==================== 买入/卖出方式切换 ====================

function switchBuyMode() {
  const mode = document.getElementById('buyMode').value;
  document.getElementById('buyLayersGroup').style.display = mode === 'layers' ? '' : 'none';
  document.getElementById('buySharesGroup').style.display = mode === 'fixed_shares' ? '' : 'none';
  document.getElementById('buyRatioGroup').style.display = mode === 'ratio' ? '' : 'none';
}


// ==================== 股票搜索自动补全 ====================

let stockList = [];  // {code, name, ts_code}

async function fetchStockList() {
  if (stockList.length > 0) return;
  try {
    const resp = await fetch(API_BASE + '/api/stocks/list');
    if (resp.ok) {
      stockList = await resp.json();
    }
  } catch (e) {
    console.log('获取股票列表失败，使用默认列表');
  }
}

function searchStock() {
  const input = document.getElementById('stockCode');
  const dropdown = document.getElementById('stockSuggestions');
  const query = input.value.trim().toLowerCase();

  if (!query || stockList.length === 0) {
    dropdown.classList.remove('show');
    return;
  }

  const matches = stockList.filter(s =>
    s.code.includes(query) || s.name.toLowerCase().includes(query) || s.ts_code.toLowerCase().includes(query)
  ).slice(0, 30);

  if (matches.length === 0) {
    dropdown.classList.remove('show');
    return;
  }

  dropdown.innerHTML = matches.map((s, i) =>
    '<div class="stock-suggestion-item' + (i === 0 ? ' active' : '') + '" data-code="' + s.code + '" onclick="selectStock(\'' + s.code + '\')">' +
    '<span class="scode">' + s.code + '</span>' +
    '<span class="sname">' + s.name + '</span>' +
    '</div>'
  ).join('');
  dropdown.classList.add('show');
}

function selectStock(code) {
  const input = document.getElementById('stockCode');
  const dropdown = document.getElementById('stockSuggestions');
  const stock = stockList.find(s => s.code === code);
  input.value = code;
  if (stock) {
    input.title = stock.name;
  }
  dropdown.classList.remove('show');
  input.dispatchEvent(new Event('change'));
}

document.addEventListener('click', function(e) {
  const wrap = document.querySelector('.stock-search-wrap');
  if (wrap && !wrap.contains(e.target)) {
    document.getElementById('stockSuggestions').classList.remove('show');
  }
});

fetchStockList();

// 极端回测股票搜索
function searchExtremeStock() {
  const input = document.getElementById('extremeStockCode');
  const dropdown = document.getElementById('extremeStockSuggestions');
  const query = input.value.trim().toLowerCase();
  if (!query || stockList.length === 0) { dropdown.classList.remove('show'); return; }
  const matches = stockList.filter(s => s.code.includes(query) || s.name.toLowerCase().includes(query)).slice(0, 30);
  if (matches.length === 0) { dropdown.classList.remove('show'); return; }
  dropdown.innerHTML = matches.map((s, i) =>
    '<div class="stock-suggestion-item' + (i === 0 ? ' active' : '') + '" onclick="selectExtremeStock(\'' + s.code + '\')"><span class="scode">' + s.code + '</span><span class="sname">' + s.name + '</span></div>'
  ).join('');
  dropdown.classList.add('show');
}

function selectExtremeStock(code) {
  document.getElementById('extremeStockCode').value = code;
  document.getElementById('extremeStockSuggestions').classList.remove('show');
}

async function runExtremeBacktest() {
  const code = document.getElementById('extremeStockCode').value.trim();
  if (!code) { alert('请输入股票代码'); return; }

  const requestData = {
    code: code,
    start_date: document.getElementById('startDate').value,
    end_date: document.getElementById('endDate').value,
    initial_capital: parseFloat(document.getElementById('initialCapital').value) || 50000
  };

  showLoading('正在计算极端回测...');
  document.getElementById('runBtn').disabled = true;

  try {
    const resp = await fetch(API_BASE + '/api/backtest/extreme', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(requestData)
    });
    if (!resp.ok) { const err = await resp.json(); throw new Error(err.detail || '回测失败'); }
    const data = await resp.json();
    window._lastBacktestResult = data;
    renderExtremeResult(data);
  } catch (err) {
    showError(err.message);
  } finally {
    hideLoading();
    document.getElementById('runBtn').disabled = false;
  }
}

function renderExtremeResult(data) {
  if (equityChart) { equityChart.destroy(); equityChart = null; }
  if (klineChart) { klineChart.destroy(); klineChart = null; }
  document.getElementById('welcomeMsg').style.display = 'none';
  const container = document.getElementById('resultsContainer');
  const perf = data.performance;

  const eventsHtml = (data.events || []).map(e => {
    const cls = e.type === 'buy' ? 'trade-type-buy' : 'trade-type-sell';
    const label = e.type === 'buy' ? '买入' : e.type === 'sell_force' ? '强制卖出' : '卖出';
    return `<tr><td>${e.date}</td><td class="${cls}">${label}</td><td>${e.price.toFixed(2)}</td><td>100</td><td>${(e.price*100).toFixed(0)}</td><td>RSI(6)=${e.rsi.toFixed(1)}</td></tr>`;
  }).join('');

  container.innerHTML = `
    <div style="margin-bottom:20px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px;">
      <h2 style="color:#fff;font-size:18px;">${data.code} ${data.name} · 极端回测 · 周线</h2>
      <div style="display:flex;gap:8px;">
        <button class="export-btn" onclick="saveToHTML()">💾 保存报告</button>
        <button class="export-btn" onclick="pushToFeishu()">📤 飞书推送</button>
      </div>
    </div>
    <p style="color:#8b8fa3;font-size:13px;margin-bottom:16px;">RSI(6)周线历史最低10次买入 + 最高10次卖出，每次100股</p>
    <div class="perf-grid">
      <div class="perf-item"><div class="label">总收益率</div><div class="value ${perf.total_return >= 0 ? 'positive' : 'negative'}">${perf.total_return >= 0 ? '+' : ''}${perf.total_return}%</div></div>
      <div class="perf-item"><div class="label">最终权益</div><div class="value neutral">¥${(perf.final_capital||0).toLocaleString()}</div></div>
      <div class="perf-item"><div class="label">初始资金</div><div class="value neutral">¥${(perf.initial_capital||0).toLocaleString()}</div></div>
      <div class="perf-item"><div class="label">买入次数</div><div class="value neutral">${data.buy_count}</div></div>
      <div class="perf-item"><div class="label">卖出次数</div><div class="value neutral">${data.sell_count}</div></div>
      <div class="perf-item"><div class="label">剩余持股</div><div class="value neutral">${data.final_shares}股</div></div>
    </div>
    <div class="result-card">
      <h3>💰 权益曲线</h3>
      <div class="chart-container"><canvas id="equityChart"></canvas></div>
    </div>
    <div class="result-card">
      <h3>📊 K线图 + 买卖信号</h3>
      <div class="chart-container"><canvas id="klineChart"></canvas></div>
      <div style="display:flex;gap:16px;font-size:12px;color:#8b8fa3;margin-top:8px;">
        <span>🔴 买入</span><span>🟢 卖出</span>
      </div>
    </div>
    <div class="result-card">
      <h3>📋 交易事件（按时间顺序）</h3>
      <div class="table-wrapper" style="max-height:500px;">
        <table class="trade-table">
          <thead><tr><th>日期</th><th>方向</th><th>价格</th><th>数量</th><th>金额</th><th>RSI</th></tr></thead>
          <tbody>${eventsHtml}</tbody>
        </table>
      </div>
    </div>`;

  requestAnimationFrame(() => {
    setTimeout(() => {
      if (data.equity_curve && data.equity_curve.length > 0) {
        renderEquityChart(data.equity_curve);
      }
      if (data.kline_data && data.kline_data.length > 0) {
        renderKlineChart(data.kline_data);
      }
    }, 200);
  });
}

function switchSellMode() {
  const mode = document.getElementById('sellMode').value;
  document.getElementById('sellLayersGroup').style.display = mode === 'layers' ? '' : 'none';
  document.getElementById('sellSharesGroup').style.display = mode === 'fixed_shares' ? '' : 'none';
  document.getElementById('sellRatioGroup').style.display = mode === 'ratio' ? '' : 'none';
}

function getBuyParams() {
  const mode = document.getElementById('buyMode').value;
  if (mode === 'layers') {
    return { buy_mode: 'layers', buy_value: parseInt(document.getElementById('buyLayers').value) || 10 };
  } else if (mode === 'fixed_shares') {
    return { buy_mode: 'fixed_shares', buy_value: parseInt(document.getElementById('buyShares').value) || 100 };
  } else {
    return { buy_mode: 'ratio', buy_value: parseFloat(document.getElementById('buyRatio').value) || 0.3 };
  }
}

function getSellParams() {
  const mode = document.getElementById('sellMode').value;
  if (mode === 'layers') {
    return { sell_mode: 'layers', sell_value: parseInt(document.getElementById('sellLayers').value) || 10 };
  } else if (mode === 'fixed_shares') {
    return { sell_mode: 'fixed_shares', sell_value: parseInt(document.getElementById('sellShares').value) || 100 };
  } else {
    return { sell_mode: 'ratio', sell_value: parseFloat(document.getElementById('sellRatio').value) || 0.5 };
  }
}

// ==================== 规则管理 ====================

let ruleCounter = 0;

const DEFAULT_RULE = {
  indicator: 'RSI',
  params: { period: 6 },
  buy_rules: [{ condition: 'below', value: 20 }, { condition: 'below', value: 10 }],
  sell_rules: [{ condition: 'above', value: 80 }, { condition: 'above', value: 90 }]
};

const INDICATOR_PARAMS = {
  RSI: [{ key: 'period', label: '周期', default: 6, type: 'number' }],
  KDJ: [
    { key: 'n', label: 'N', default: 9, type: 'number' },
    { key: 'm1', label: 'M1', default: 3, type: 'number' },
    { key: 'm2', label: 'M2', default: 3, type: 'number' }
  ],
  MACD: [
    { key: 'fast', label: '快线', default: 12, type: 'number' },
    { key: 'slow', label: '慢线', default: 26, type: 'number' },
    { key: 'signal', label: '信号', default: 9, type: 'number' }
  ]
};

const INDICATOR_CONDITIONS = {
  RSI: [
    { value: 'below', label: '≤ (小于等于)' },
    { value: 'above', label: '≥ (大于等于)' }
  ],
  KDJ: [
    { value: 'below', label: '≤ (小于等于)' },
    { value: 'above', label: '≥ (大于等于)' },
    { value: 'golden_cross', label: '金叉 (K>D)' },
    { value: 'dead_cross', label: '死叉 (K<D)' }
  ],
  MACD: [
    { value: 'golden_cross', label: '金叉 (DIF>DEA)' },
    { value: 'dead_cross', label: '死叉 (DIF<DEA)' },
    { value: 'above_zero', label: 'DIF > 0' },
    { value: 'below_zero', label: 'DIF < 0' }
  ]
};

function addRule(preset) {
  const rule = preset ? JSON.parse(JSON.stringify(preset)) : JSON.parse(JSON.stringify(DEFAULT_RULE));
  rule._id = ++ruleCounter;
  renderRules();
  
  // 默认添加一条 RSI 规则
  if (!preset) {
    renderRules();
  }
}

function removeRule(ruleId) {
  const container = document.getElementById('rulesContainer');
  const cards = container.querySelectorAll('.rule-card');
  cards.forEach(card => {
    if (card.dataset.ruleId == ruleId) card.remove();
  });
}

function renderRules() {
  // 获取当前DOM中的规则或初始化为空
  const container = document.getElementById('rulesContainer');
  const existingCards = container.querySelectorAll('.rule-card');
  
  // 如果没有规则卡片，添加默认的RSI规则
  if (existingCards.length === 0 && ruleCounter === 0) {
    addDefaultRule();
    return;
  }
}

function addDefaultRule() {
  const rule = JSON.parse(JSON.stringify(DEFAULT_RULE));
  rule._id = ++ruleCounter;
  renderRuleCard(rule);
}

function renderRuleCard(rule) {
  const container = document.getElementById('rulesContainer');
  
  const conds = INDICATOR_CONDITIONS[rule.indicator] || [];
  const params = INDICATOR_PARAMS[rule.indicator] || [];
  
  let paramsHtml = params.map(p => {
    const val = rule.params[p.key] !== undefined ? rule.params[p.key] : p.default;
    return `<div style="display:flex;align-items:center;gap:4px;">
      <span style="font-size:11px;color:#8b8fa3;min-width:24px;">${p.label}</span>
      <input type="${p.type}" value="${val}" style="width:56px;padding:4px 6px;background:#0f1117;border:1px solid #2a2d3a;border-radius:4px;color:#e0e0e0;font-size:12px;outline:none;"
        onchange="updateRuleParam(${rule._id},'${p.key}',this.value)" data-param="${p.key}">
    </div>`;
  }).join('');
  
  let buyHtml = rule.buy_rules.map((br, i) => {
    let valInput = br.condition === 'below' || br.condition === 'above' 
      ? `<input type="number" value="${br.value}" class="rule-val" onchange="updateRuleItem(${rule._id},'buy',${i},'value',this.value)">`
      : '';
    return `<div class="rule-item">
      <select class="rule-cond" onchange="updateRuleItem(${rule._id},'buy',${i},'condition',this.value)">${conds.map(c => `<option value="${c.value}" ${c.value===br.condition?'selected':''}>${c.label}</option>`).join('')}</select>
      ${valInput}
      <span style="font-size:11px;color:#8b8fa3;">→ 买入</span>
      <button onclick="deleteRuleItem(${rule._id},'buy',${i})">×</button>
    </div>`;
  }).join('');
  
  let sellHtml = rule.sell_rules.map((sr, i) => {
    let valInput = sr.condition === 'below' || sr.condition === 'above' 
      ? `<input type="number" value="${sr.value}" class="rule-val" onchange="updateRuleItem(${rule._id},'sell',${i},'value',this.value)">`
      : '';
    return `<div class="rule-item">
      <select class="rule-cond" onchange="updateRuleItem(${rule._id},'sell',${i},'condition',this.value)">${conds.map(c => `<option value="${c.value}" ${c.value===sr.condition?'selected':''}>${c.label}</option>`).join('')}</select>
      ${valInput}
      <span style="font-size:11px;color:#8b8fa3;">→ 卖出</span>
      <button onclick="deleteRuleItem(${rule._id},'sell',${i})">×</button>
    </div>`;
  }).join('');
  
  const cardHtml = `
    <div class="rule-card" data-rule-id="${rule._id}">
      <div class="rule-header">
        <div class="rule-title">
          <select onchange="updateRuleIndicator(${rule._id},this.value)" style="background:#161823;border:1px solid #2a2d3a;border-radius:4px;color:#fff;font-size:14px;font-weight:600;padding:4px 8px;">
            <option value="RSI" ${rule.indicator==='RSI'?'selected':''}>RSI</option>
            <option value="KDJ" ${rule.indicator==='KDJ'?'selected':''}>KDJ</option>
            <option value="MACD" ${rule.indicator==='MACD'?'selected':''}>MACD</option>
          </select>
        </div>
        <button class="rule-delete" onclick="removeRule(${rule._id})" title="删除规则">🗑</button>
      </div>
      ${paramsHtml ? `<div style="display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap;">${paramsHtml}</div>` : ''}
      <div class="rule-subsection">
        <h4>📥 买入规则</h4>
        ${buyHtml}
        <button style="background:transparent;border:1px dashed #ef4444;color:#ef4444;padding:3px 8px;border-radius:4px;font-size:11px;cursor:pointer;margin-top:4px;" onclick="addRuleItem(${rule._id},'buy')">+ 添加买入条件</button>
      </div>
      <div class="rule-subsection">
        <h4>📤 卖出规则</h4>
        ${sellHtml}
        <button style="background:transparent;border:1px dashed #10b981;color:#10b981;padding:3px 8px;border-radius:4px;font-size:11px;cursor:pointer;margin-top:4px;" onclick="addRuleItem(${rule._id},'sell')">+ 添加卖出条件</button>
      </div>
    </div>
  `;
  
  container.insertAdjacentHTML('beforeend', cardHtml);
}

// 查找规则数据（存储在DOM中）
function findRuleData(ruleId) {
  const card = document.querySelector(`.rule-card[data-rule-id="${ruleId}"]`);
  if (!card) return null;
  
  const indicatorSelect = card.querySelector('.rule-title select');
  const indicator = indicatorSelect ? indicatorSelect.value : 'RSI';
  
  const params = {};
  const paramInputs = card.querySelectorAll('input[data-param]');
  paramInputs.forEach(inp => {
    const key = inp.dataset.param;
    const val = inp.type === 'number' ? parseFloat(inp.value) : inp.value;
    params[key] = val;
  });
  
  const buyRules = [];
  const buySections = card.querySelectorAll('.rule-subsection');
  let buySection = null;
  buySections.forEach(s => {
    if (s.querySelector('h4').textContent.includes('买入')) buySection = s;
  });
  if (buySection) {
    buySection.querySelectorAll('.rule-item').forEach(item => {
      const condSelect = item.querySelector('.rule-cond');
      const valInput = item.querySelector('.rule-val');
      const rule = { condition: condSelect ? condSelect.value : 'below' };
      if (valInput) rule.value = parseFloat(valInput.value) || 0;
      buyRules.push(rule);
    });
  }
  
  const sellRules = [];
  let sellSection = null;
  buySections.forEach(s => {
    if (s.querySelector('h4').textContent.includes('卖出')) sellSection = s;
  });
  if (sellSection) {
    sellSection.querySelectorAll('.rule-item').forEach(item => {
      const condSelect = item.querySelector('.rule-cond');
      const valInput = item.querySelector('.rule-val');
      const rule = { condition: condSelect ? condSelect.value : 'above' };
      if (valInput) rule.value = parseFloat(valInput.value) || 0;
      sellRules.push(rule);
    });
  }
  
  return { indicator, params, buy_rules: buyRules, sell_rules: sellRules, _id: ruleId };
}

function updateRuleIndicator(ruleId, newIndicator) {
  // 切换指标类型，需要重新渲染整个规则卡片
  const card = document.querySelector(`.rule-card[data-rule-id="${ruleId}"]`);
  if (!card) return;
  
  const oldData = findRuleData(ruleId);
  const newData = {
    indicator: newIndicator,
    params: {},
    buy_rules: [],
    sell_rules: [],
    _id: ruleId
  };
  
  // 设置默认参数
  (INDICATOR_PARAMS[newIndicator] || []).forEach(p => {
    newData.params[p.key] = p.default;
  });
  
  // 保留兼容的买卖规则
  const conds = INDICATOR_CONDITIONS[newIndicator] || [];
  if (conds.length > 0) {
    if (oldData && oldData.buy_rules.length > 0) {
      newData.buy_rules = oldData.buy_rules.map(r => ({
        condition: conds.find(c => c.value === r.condition) ? r.condition : conds[0].value,
        value: r.value || (conds[0].value === 'below' ? 30 : 0)
      }));
    }
    if (oldData && oldData.sell_rules.length > 0) {
      newData.sell_rules = oldData.sell_rules.map(r => ({
        condition: conds.find(c => c.value === r.condition) ? r.condition : conds[0].value,
        value: r.value || (conds[0].value === 'above' ? 70 : 0)
      }));
    }
  }
  
  card.remove();
  renderRuleCard(newData);
}

function updateRuleParam(ruleId, key, value) {
  // 参数直接存储在 input 中，构建请求时读取
}

function updateRuleItem(ruleId, type, index, field, value) {
  // 规则项直接存储在 input 中，构建请求时读取
}

function addRuleItem(ruleId, type) {
  const card = document.querySelector(`.rule-card[data-rule-id="${ruleId}"]`);
  if (!card) return;
  
  const indicator = card.querySelector('.rule-title select').value;
  const conds = INDICATOR_CONDITIONS[indicator] || [];
  if (conds.length === 0) return;
  
  const defaultCond = type === 'buy' ? conds[0].value : conds[conds.length > 1 ? 1 : 0].value;
  const defaultVal = type === 'buy' ? 30 : 70;
  
  let valInput = '';
  if (defaultCond === 'below' || defaultCond === 'above') {
    valInput = `<input type="number" value="${defaultVal}" class="rule-val">`;
  }
  
  const itemHtml = `
    <div class="rule-item">
      <select class="rule-cond">${conds.map(c => `<option value="${c.value}" ${c.value===defaultCond?'selected':''}>${c.label}</option>`).join('')}</select>
      ${valInput}
      <span style="font-size:11px;color:#8b8fa3;">→ ${type === 'buy' ? '买入' : '卖出'}</span>
      <button onclick="this.closest('.rule-item').remove()">×</button>
    </div>
  `;
  
  const sections = card.querySelectorAll('.rule-subsection');
  sections.forEach(s => {
    const h4 = s.querySelector('h4');
    if (h4 && h4.textContent.includes(type === 'buy' ? '买入' : '卖出')) {
      const addBtn = s.querySelector('button');
      if (addBtn) addBtn.insertAdjacentHTML('beforebegin', itemHtml);
    }
  });
}

function deleteRuleItem(ruleId, type, index) {
  const card = document.querySelector(`.rule-card[data-rule-id="${ruleId}"]`);
  if (!card) return;
  
  const sections = card.querySelectorAll('.rule-subsection');
  sections.forEach(s => {
    const h4 = s.querySelector('h4');
    if (h4 && h4.textContent.includes(type === 'buy' ? '买入' : '卖出')) {
      const items = s.querySelectorAll('.rule-item');
      if (items[index]) items[index].remove();
    }
  });
}

function collectRules() {
  const cards = document.querySelectorAll('.rule-card');
  const rules = [];
  cards.forEach(card => {
    const ruleId = parseInt(card.dataset.ruleId);
    const data = findRuleData(ruleId);
    if (data) {
      delete data._id;
      rules.push(data);
    }
  });
  return rules;
}

// ==================== API 调用 ====================

function showLoading(text) {
  document.getElementById('loadingOverlay').classList.add('show');
  document.querySelector('.loading-text').textContent = text || '正在运行回测...';
}

function hideLoading() {
  document.getElementById('loadingOverlay').classList.remove('show');
}

async function runBacktest() {
  const rules = collectRules();
  if (rules.length === 0) {
    alert('请至少配置一条指标规则');
    return;
  }
  
  if (currentMode === 'single') {
    await runSingleBacktest(rules);
  } else if (currentMode === 'extreme') {
    await runExtremeBacktest();
  } else {
    await runComboBacktest(rules);
  }
}

async function runSingleBacktest(rules) {
  const code = document.getElementById('stockCode').value.trim();
  if (!code) { alert('请输入股票代码'); return; }
  
  const buyParams = getBuyParams();
  const sellParams = getSellParams();
  const requestData = {
    code: code,
    start_date: document.getElementById('startDate').value,
    end_date: document.getElementById('endDate').value,
    freq: document.getElementById('freqSelect').value,
    base_shares: parseInt(document.getElementById('baseShares').value) || 0,
    initial_capital: parseFloat(document.getElementById('initialCapital').value) || 100000,
    buy_mode: buyParams.buy_mode,
    buy_value: buyParams.buy_value,
    sell_mode: sellParams.sell_mode,
    sell_value: sellParams.sell_value,
    rules: rules
  };

  showLoading(`正在获取 ${code} 数据并运行回测...`);
  document.getElementById('runBtn').disabled = true;
  
  try {
    const resp = await fetch(`${API_BASE}/api/backtest/single`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(requestData)
    });
    
    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || '回测失败');
    }
    
    const data = await resp.json();
    activeStockCode = data.code;
    comboResults = { [data.code]: data };
    renderSingleResult(data);
    
  } catch (err) {
    showError(err.message);
  } finally {
    hideLoading();
    document.getElementById('runBtn').disabled = false;
  }
}

async function runComboBacktest(rules) {
  const codeText = document.getElementById('stockCodeList').value.trim();
  if (!codeText) { alert('请输入股票代码'); return; }
  
  const codes = codeText.split('\n').map(s => s.trim()).filter(s => s);
  if (codes.length === 0) { alert('请输入至少一个股票代码'); return; }
  
  const buyParams = getBuyParams();
  const sellParams = getSellParams();
  const requestData = {
    codes: codes,
    start_date: document.getElementById('startDate').value,
    end_date: document.getElementById('endDate').value,
    freq: document.getElementById('freqSelect').value,
    base_shares: parseInt(document.getElementById('baseShares').value) || 0,
    initial_capital: parseFloat(document.getElementById('initialCapital').value) || 100000,
    buy_mode: buyParams.buy_mode,
    buy_value: buyParams.buy_value,
    sell_mode: sellParams.sell_mode,
    sell_value: sellParams.sell_value,
    rules: rules
  };
  
  showLoading(`正在回测 ${codes.length} 只股票...`);
  document.getElementById('runBtn').disabled = true;
  
  try {
    const resp = await fetch(`${API_BASE}/api/backtest/combo`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(requestData)
    });
    
    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || '组合回测失败');
    }
    
    const data = await resp.json();
    
    if (data.errors && data.errors.length > 0) {
      const errMsg = data.errors.map(e => `${e.code}: ${e.error}`).join('; ');
      if (data.results.length === 0) {
        showError(`所有股票回测失败: ${errMsg}`);
        return;
      }
      showError(`部分股票回测失败: ${errMsg}`, false);
    }
    
    comboResults = {};
    data.results.forEach(r => { comboResults[r.code] = r; });
    activeStockCode = data.results[0]?.code || '';
    
    renderComboResults(data.results, data.errors || []);
    
  } catch (err) {
    showError(err.message);
  } finally {
    hideLoading();
    document.getElementById('runBtn').disabled = false;
  }
}

// ==================== 结果渲染 ====================

function renderSingleResult(data) {
  document.getElementById('welcomeMsg').style.display = 'none';
  const container = document.getElementById('resultsContainer');

  // 保存最新结果供导出/推送使用
  window._lastBacktestResult = data;

  const perf = data.result.performance;

  container.innerHTML = `
    <div style="margin-bottom:20px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
      <h2 style="color:#fff;font-size:18px;">${data.code} ${data.name} · ${data.freq === 'daily' ? '日线' : '周线'}</h2>
      <div style="display:flex;gap:8px;">
        <button class="export-btn" onclick="saveToHTML()" title="保存回测报告到本地">💾 保存报告</button>
        <button class="export-btn" onclick="pushToFeishu()" title="推送到飞书机器人">📤 飞书推送</button>
        <button class="export-btn" id="optimizeBtn" onclick="runOptimize()" title="网格搜索最优RSI参数">🔍 优化参数</button>
      </div>
    </div>
    ${buildPerfGrid(perf)}
    <div class="result-card">
      <h3>💰 权益曲线</h3>
      <div class="chart-container"><canvas id="equityChart"></canvas></div>
    </div>
    <div class="result-card">
      <h3>📊 K线图 + 买卖信号</h3>
      <div class="chart-container"><canvas id="klineChart"></canvas></div>
      <div style="display:flex;gap:16px;font-size:12px;color:#8b8fa3;margin-top:8px;">
        <span>🔴 买入信号</span><span>🟢 卖出信号</span>
      </div>
    </div>
    <div class="result-card">
      <h3>📋 交易明细</h3>
      ${buildTradeTable(data.result.trades)}
    </div>
  `;

  // 渲染图表
  setTimeout(() => {
    renderEquityChart(data.result.equity_curve);
    renderKlineChart(data.result.kline_with_signals);
  }, 100);
}

function renderComboResults(results, errors) {
  // 组合汇总
  let totalRet = 0, totalTr = 0, totalWin = 0;
  results.forEach(r => {
    const p = r.result.performance;
    totalRet += p.total_return;
    totalTr += p.total_trades;
    totalWin += p.win_trades;
  });
  const avgRet = results.length > 0 ? totalRet / results.length : 0;
  const comboWR = totalTr > 0 ? (totalWin / totalTr * 100) : 0;

  const summaryHtml = results.length > 0 ? '<div class="combo-summary"><h3>组合汇总</h3><div class="combo-summary-grid">' +
    '<div class="combo-summary-item"><div class="label">组合数</div><div class="value" style="color:#3a6ff7;">' + results.length + '</div></div>' +
    '<div class="combo-summary-item"><div class="label">平均收益</div><div class="value" style="color:' + (avgRet >= 0 ? '#ef4444' : '#10b981') + ';">' + (avgRet >= 0 ? '+' : '') + avgRet.toFixed(1) + '%</div></div>' +
    '<div class="combo-summary-item"><div class="label">总交易</div><div class="value" style="color:#e0e0e0;">' + totalTr + '</div></div>' +
    '<div class="combo-summary-item"><div class="label">整体胜率</div><div class="value" style="color:#e0e0e0;">' + comboWR.toFixed(0) + '%</div></div>' +
    '</div></div>' : '';

  const container = document.getElementById('resultsContainer');
  document.getElementById('welcomeMsg').style.display = 'none';
  
  let tabsHtml = results.map((r, i) => `
    <div class="stock-tab ${i === 0 ? 'active' : ''}" onclick="switchStockTab('${r.code}')" data-code="${r.code}">
      ${r.code} ${r.name}
    </div>
  `).join('');
  
  container.innerHTML = `
    ${summaryHtml}
    <div class="stock-tabs">${tabsHtml}</div>
    <div id="stockResultDetail"></div>
  `;
  
  if (results.length > 0) {
    renderStockDetail(results[0]);
  }
}

function switchStockTab(code) {
  document.querySelectorAll('.stock-tab').forEach(t => t.classList.remove('active'));
  const tab = document.querySelector(`.stock-tab[data-code="${code}"]`);
  if (tab) tab.classList.add('active');
  
  activeStockCode = code;
  const data = comboResults[code];
  if (data) renderStockDetail(data);
}

function renderStockDetail(data) {
  const detail = document.getElementById('stockResultDetail');
  if (!detail) return;

  // 保存最新结果供导出/推送使用
  window._lastBacktestResult = data;

  const perf = data.result.performance;

  detail.innerHTML = `
    <div style="margin-bottom:20px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
      <h2 style="color:#fff;font-size:18px;">${data.code} ${data.name}</h2>
      <div style="display:flex;gap:8px;">
        <button class="export-btn" onclick="saveToHTML()" title="保存回测报告到本地">💾 保存报告</button>
        <button class="export-btn" onclick="pushToFeishu()" title="推送到飞书机器人">📤 飞书推送</button>
        <button class="export-btn" id="optimizeBtn" onclick="runOptimize()" title="网格搜索最优RSI参数">🔍 优化参数</button>
      </div>
    </div>
    ${buildPerfGrid(perf)}
    <div class="result-card">
      <h3>💰 权益曲线</h3>
      <div class="chart-container"><canvas id="equityChart"></canvas></div>
    </div>
    <div class="result-card">
      <h3>📊 K线图 + 买卖信号</h3>
      <div class="chart-container"><canvas id="klineChart"></canvas></div>
      <div style="display:flex;gap:16px;font-size:12px;color:#8b8fa3;margin-top:8px;">
        <span>🔴 买入信号</span><span>🟢 卖出信号</span>
      </div>
    </div>
    <div class="result-card">
      <h3>📋 交易明细</h3>
      ${buildTradeTable(data.result.trades)}
    </div>
  `;
  
  setTimeout(() => {
    renderEquityChart(data.result.equity_curve);
    renderKlineChart(data.result.kline_with_signals);
  }, 100);
}

function buildPerfGrid(perf) {
  const totalRetClass = perf.total_return >= 0 ? 'positive' : 'negative';
  return `
    <div class="perf-grid">
      <div class="perf-item">
        <div class="label">总收益率</div>
        <div class="value ${totalRetClass}">${perf.total_return >= 0 ? '+' : ''}${perf.total_return}%</div>
      </div>
      <div class="perf-item">
        <div class="label">年化收益率</div>
        <div class="value ${perf.annual_return >= 0 ? 'positive' : 'negative'}">${perf.annual_return >= 0 ? '+' : ''}${perf.annual_return}%</div>
      </div>
      <div class="perf-item">
        <div class="label">最大回撤</div>
        <div class="value negative">-${perf.max_drawdown}%</div>
      </div>
      <div class="perf-item">
        <div class="label">夏普比率</div>
        <div class="value neutral">${perf.sharpe_ratio}</div>
      </div>
      <div class="perf-item">
        <div class="label">胜率</div>
        <div class="value neutral">${perf.win_rate}%</div>
      </div>
      <div class="perf-item">
        <div class="label">交易次数</div>
        <div class="value neutral">${perf.total_trades}</div>
      </div>
      ${perf.roic !== undefined ? `
      <div class="perf-item">
        <div class="label">已投本金</div>
        <div class="value neutral">¥${(perf.total_buy_amount || 0).toLocaleString()}</div>
      </div>
      <div class="perf-item">
        <div class="label">投入资金收益率</div>
        <div class="value ${perf.roic >= 0 ? 'positive' : 'negative'}">${perf.roic >= 0 ? '+' : ''}${perf.roic}%</div>
      </div>` : ''}
    </div>
  `;
}

function buildTradeTable(trades) {
  if (!trades || trades.length === 0) {
    return '<p style="color:#8b8fa3;text-align:center;padding:20px;">无交易记录</p>';
  }
  
  const rows = trades.map((t, i) => {
    const typeClass = t.type.includes('买') ? 'trade-type-buy' : 'trade-type-sell';
    return `<tr>
      <td>${t.date}</td>
      <td class="${typeClass}">${t.type}</td>
      <td>${t.price.toFixed(2)}</td>
      <td>${t.shares}</td>
      <td>${t.amount.toFixed(2)}</td>
      <td style="font-size:11px;color:#8b8fa3;">${t.reason}</td>
    </tr>`;
  }).join('');
  
  return `
    <div class="table-wrapper">
      <table class="trade-table">
        <thead><tr>
          <th>日期</th><th>方向</th><th>价格</th><th>数量</th><th>金额</th><th>触发原因</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

// ==================== 图表渲染 ====================

function renderEquityChart(curve) {
  const canvas = document.getElementById('equityChart');
  if (!canvas) return;
  
  if (equityChart) equityChart.destroy();
  
  const labels = curve.map(p => p.date);
  const data = curve.map(p => p.value);
  
  const initialCapital = data[0] || 100000;
  const isUp = data[data.length - 1] >= initialCapital;
  const lineColor = isUp ? '#ef4444' : '#10b981';
  const fillColor = isUp ? 'rgba(239,68,68,0.08)' : 'rgba(16,185,129,0.08)';
  
  equityChart = new Chart(canvas, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [{
        label: '账户权益',
        data: data,
        borderColor: lineColor,
        backgroundColor: fillColor,
        fill: true,
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.1
      }, {
        label: '初始资金',
        data: Array(labels.length).fill(initialCapital),
        borderColor: '#555',
        borderDash: [5, 5],
        borderWidth: 1,
        pointRadius: 0,
        fill: false
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: { color: '#8b8fa3', font: { size: 11 } }
        },
        tooltip: {
          callbacks: {
            label: ctx => `${ctx.dataset.label}: ¥${ctx.parsed.y.toLocaleString()}`
          }
        }
      },
      scales: {
        x: {
          ticks: { color: '#555', maxTicksLimit: 12, font: { size: 10 } },
          grid: { color: '#1e2030' }
        },
        y: {
          ticks: {
            color: '#555',
            font: { size: 10 },
            callback: v => '¥' + (v / 10000).toFixed(1) + '万'
          },
          grid: { color: '#1e2030' }
        }
      },
      interaction: { intersect: false, mode: 'index' }
    }
  });
}

function renderKlineChart(klines) {
  const canvas = document.getElementById('klineChart');
  if (!canvas) return;

  if (klineChart) klineChart.destroy();

  const labels = klines.map(k => k.date);
  const closePrices = klines.map(k => k.close);

  // 检测可用的指标列
  const indicatorKeys = [];
  if (klines.length > 0) {
    const k0 = klines[0];
    for (const key of Object.keys(k0)) {
      if (key.startsWith('rsi_') || key.startsWith('kdj_') || key.startsWith('macd_') || key.startsWith('ma_') || key.startsWith('boll_')) {
        indicatorKeys.push(key);
      }
    }
  }

  // 买卖信号点
  const buyPoints = [];
  const sellPoints = [];
  klines.forEach(k => {
    if (k.signal === 1) buyPoints.push({ x: k.date, y: k.close });
    if (k.signal === -1) sellPoints.push({ x: k.date, y: k.close });
  });

  const maxLabels = 200;
  let step = 1;
  if (labels.length > maxLabels) {
    step = Math.ceil(labels.length / maxLabels);
  }

  // 构建数据集
  const datasets = [
    {
      label: '收盘价',
      data: closePrices,
      borderColor: '#f0b90b',
      backgroundColor: 'rgba(240,185,11,0.03)',
      borderWidth: 1.5,
      pointRadius: 0,
      tension: 0.05,
      fill: false,
      order: 3,
      yAxisID: 'y'
    },
    {
      label: '买入',
      data: buyPoints,
      type: 'scatter',
      backgroundColor: '#ef4444',
      borderColor: '#ef4444',
      pointRadius: 5,
      pointStyle: 'triangle',
      rotation: 0,
      showLine: false,
      order: 1,
      yAxisID: 'y'
    },
    {
      label: '卖出',
      data: sellPoints,
      type: 'scatter',
      backgroundColor: '#10b981',
      borderColor: '#10b981',
      pointRadius: 5,
      pointStyle: 'triangle',
      rotation: 180,
      showLine: false,
      order: 2,
      yAxisID: 'y'
    }
  ];

  const indColors = ['#ff6b6b', '#51cf66', '#339af0', '#f06595', '#cc5de8', '#ff922b'];

  indicatorKeys.forEach((key, idx) => {
    const indData = klines.map(k => k[key] !== undefined ? k[key] : null);
    const color = indColors[idx % indColors.length];
    datasets.push({
      label: key.replace(/_/g, ' ').toUpperCase(),
      data: indData,
      borderColor: color,
      backgroundColor: 'transparent',
      borderWidth: 1,
      pointRadius: 0,
      tension: 0.1,
      fill: false,
      hidden: true,
      order: 4,
      yAxisID: 'yIndicator'
    });
  });

  const hasIndicator = indicatorKeys.length > 0;

  klineChart = new Chart(canvas, {
    type: 'line',
    data: { labels: labels, datasets: datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: { color: '#8b8fa3', font: { size: 11 }, usePointStyle: true }
        },
        tooltip: {
          callbacks: {
            title: items => items[0]?.label || '',
            label: ctx => {
              if (ctx.dataset.label === '收盘价') {
                const idx = ctx.dataIndex;
                const k = klines[idx];
                if (k) return ['开: ' + k.open.toFixed(2), '高: ' + k.high.toFixed(2), '低: ' + k.low.toFixed(2), '收: ' + k.close.toFixed(2)];
                return '收: ' + ctx.parsed.y?.toFixed(2);
              }
              if (ctx.dataset.label === '买入') return '买入 ¥' + ctx.raw.y?.toFixed(2);
              if (ctx.dataset.label === '卖出') return '卖出 ¥' + ctx.raw.y?.toFixed(2);
              return ctx.dataset.label + ': ' + (ctx.parsed.y?.toFixed ? ctx.parsed.y.toFixed(2) : ctx.parsed.y);
            }
          }
        }
      },
      scales: {
        x: {
          ticks: {
            color: '#555', maxTicksLimit: 12, font: { size: 10 },
            callback: function (val, index) {
              if (index % step !== 0) return '';
              return this.getLabelForValue(val);
            }
          },
          grid: { color: '#1e2030' }
        },
        y: {
          type: 'linear',
          position: 'left',
          ticks: { color: '#555', font: { size: 10 }, callback: v => '¥' + v.toFixed(1) },
          grid: { color: '#1e2030' }
        },
        yIndicator: {
          type: 'linear',
          position: 'right',
          display: hasIndicator,
          ticks: { color: '#8b8fa3', font: { size: 9 } },
          grid: { display: false }
        }
      },
      interaction: { intersect: false, mode: 'index' }
    }
  });

  // 生成指标开关
  let toggleHtml = '';
  if (hasIndicator) {
    toggleHtml = '<div class="indicator-toggle" style="margin-top:8px;">';
    indicatorKeys.forEach((key, idx) => {
      const id = 'indToggle_' + idx;
      toggleHtml += '<label style="cursor:pointer;margin-right:10px;"><input type="checkbox" id="' + id + '" onchange="toggleIndicator(' + idx + ', this.checked)"> ' + key.replace(/_/g, ' ').toUpperCase() + '</label>';
    });
    toggleHtml += '</div>';
  }

  const chartContainer = canvas.parentElement;
  let oldToggle = chartContainer.parentElement.querySelector('.indicator-toggle');
  if (oldToggle) oldToggle.remove();
  if (toggleHtml) {
    chartContainer.insertAdjacentHTML('afterend', toggleHtml);
  }

  window._indicatorDatasets = indicatorKeys;
}

function toggleIndicator(idx, show) {
  if (!klineChart) return;
  const dsIdx = 3 + idx;
  if (dsIdx < klineChart.data.datasets.length) {
    klineChart.setDatasetVisibility(dsIdx, show);
    klineChart.update();
  }
}

// ==================== 导出与推送 ====================

function saveToHTML() {
  const data = window._lastBacktestResult;
  if (!data) { alert('没有可保存的回测结果'); return; }

  const perf = data.result.performance;
  const freqLabel = data.freq === 'daily' ? '日线' : '周线';
  const now = new Date().toLocaleString('zh-CN');

  let tradesHtml = '';
  if (data.result.trades && data.result.trades.length > 0) {
    tradesHtml = data.result.trades.map(t => `
      <tr>
        <td>${t.date}</td>
        <td class="${t.type.includes('买') ? 'buy' : 'sell'}">${t.type}</td>
        <td>${t.price.toFixed(2)}</td>
        <td>${t.shares}</td>
        <td>${t.amount.toFixed(2)}</td>
        <td>${t.reason}</td>
      </tr>`).join('');
  } else {
    tradesHtml = '<tr><td colspan="6" style="text-align:center;color:#999;">无交易记录</td></tr>';
  }

  const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>回测报告 - ${data.code} ${data.name}</title>
<style>
  body { font-family: -apple-system, "Microsoft YaHei", sans-serif; max-width: 900px; margin: 40px auto; padding: 0 20px; color: #333; background: #fff; }
  h1 { font-size: 24px; border-bottom: 2px solid #333; padding-bottom: 10px; }
  .meta { color: #666; font-size: 13px; margin-bottom: 20px; }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 24px; }
  .item { padding: 16px; border: 1px solid #e0e0e0; border-radius: 8px; text-align: center; }
  .item .label { font-size: 12px; color: #999; margin-bottom: 4px; }
  .item .value { font-size: 22px; font-weight: 700; }
  .positive { color: #cf1322; } .negative { color: #389e0d; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th { background: #f5f5f5; padding: 10px; text-align: left; border-bottom: 2px solid #e0e0e0; }
  td { padding: 8px 10px; border-bottom: 1px solid #f0f0f0; }
  .buy { color: #cf1322; font-weight: 600; } .sell { color: #389e0d; font-weight: 600; }
  .footer { text-align: center; color: #bbb; font-size: 11px; margin-top: 30px; }
  @media print { body { margin: 0; } }
</style>
</head>
<body>
<h1>📈 A股回测报告</h1>
<p class="meta">
  股票: ${data.code} ${data.name} | 级别: ${freqLabel} | 生成时间: ${now}
</p>
<div class="grid">
  <div class="item"><div class="label">总收益率</div><div class="value ${perf.total_return >= 0 ? 'positive' : 'negative'}">${perf.total_return >= 0 ? '+' : ''}${perf.total_return}%</div></div>
  <div class="item"><div class="label">年化收益率</div><div class="value ${perf.annual_return >= 0 ? 'positive' : 'negative'}">${perf.annual_return >= 0 ? '+' : ''}${perf.annual_return}%</div></div>
  <div class="item"><div class="label">最大回撤</div><div class="value negative">-${perf.max_drawdown}%</div></div>
  <div class="item"><div class="label">夏普比率</div><div class="value">${perf.sharpe_ratio}</div></div>
  <div class="item"><div class="label">胜率</div><div class="value">${perf.win_rate}%</div></div>
  <div class="item"><div class="label">交易次数</div><div class="value">${perf.total_trades}</div></div>
</div>
<h2>交易明细</h2>
<table>
<thead><tr><th>日期</th><th>方向</th><th>价格</th><th>数量</th><th>金额</th><th>触发原因</th></tr></thead>
<tbody>${tradesHtml}</tbody>
</table>
<p class="footer">A股回测系统 · ${now}</p>
</body>
</html>`;

  const blob = new Blob([html], { type: 'text/html;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `回测报告_${data.code}_${data.name}_${new Date().toISOString().slice(0, 10)}.html`;
  a.click();
  URL.revokeObjectURL(url);
}

async function pushToFeishu() {
  const data = window._lastBacktestResult;
  if (!data) { alert('没有可推送的回测结果'); return; }

  const webhook = document.getElementById('feishuWebhook').value.trim();
  if (webhook) localStorage.setItem('feishu_webhook', webhook);
  if (!webhook) { alert('请先在左侧「结果导出与推送」中填写飞书机器人 Webhook URL'); return; }
  if (!webhook.startsWith('https://open.feishu.cn/open-apis/bot/v2/hook/')) {
    if (!confirm('Webhook URL 格式看起来不太对，仍然继续推送吗？')) return;
  }

  const perf = data.result.performance;
  const freqLabel = data.freq === 'daily' ? '日线' : '周线';
  const trend = perf.total_return >= 0 ? '📈' : '📉';

  // 全部交易记录
  const allTrades = data.result.trades || [];
  let tradesText = allTrades.map(t => `${t.date} ${t.type} ${t.price.toFixed(2)}x${t.shares}股 ${t.amount.toFixed(0)}元 ${t.reason}`).join('\n');

  // 飞书单条消息约 20KB 限制，超过 4000 字截断
  if (tradesText.length > 4000) {
    tradesText = allTrades.slice(0, 30).map(t => `${t.date} ${t.type} ${t.price.toFixed(2)}x${t.shares}股 ${t.amount.toFixed(0)}元 ${t.reason}`).join('\n');
    tradesText += `\n...共${allTrades.length}笔交易，仅显示前30笔`;
  }

  const roicLine = perf.roic !== undefined ? `\n**投入资金收益率**: ${perf.roic >= 0 ? '+' : ''}${perf.roic}%（已投本金 ¥${(perf.total_buy_amount || 0).toLocaleString()}）` : '';

  const text = `${trend} **A股回测报告**
**股票**: ${data.code} ${data.name} (${freqLabel})
**总收益**: ${perf.total_return >= 0 ? '+' : ''}${perf.total_return}%
**年化收益**: ${perf.annual_return >= 0 ? '+' : ''}${perf.annual_return}%
**最大回撤**: -${perf.max_drawdown}%
**夏普比率**: ${perf.sharpe_ratio}
**胜率**: ${perf.win_rate}%
**交易次数**: ${perf.total_trades}${roicLine}
${allTrades.length > 0 ? '\n**全部交易**:\n' + tradesText : ''}
---
A股回测系统 · ${new Date().toLocaleString('zh-CN')}`;

  try {
    const resp = await fetch('/api/push/feishu', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ webhook_url: webhook, content: text })
    });
    if (resp.ok) {
      alert('已推送到飞书！');
    } else {
      const err = await resp.json();
      throw new Error(err.detail || '推送失败');
    }
  } catch (err) {
    alert('飞书推送失败: ' + err.message);
  }
}

// ==================== 参数优化 ====================

async function runOptimize() {
  const btn = document.getElementById('optimizeBtn');
  if (!btn) return;
  btn.disabled = true;
  btn.textContent = '⏳ 优化中...';

  const buyParams = getBuyParams();
  const sellParams = getSellParams();

  const reqBody = {
    code: document.getElementById('stockCode').value.trim(),
    start_date: document.getElementById('startDate').value,
    end_date: document.getElementById('endDate').value,
    freq: document.getElementById('freqSelect').value,
    initial_capital: parseFloat(document.getElementById('initialCapital').value) || 50000,
    base_shares: parseInt(document.getElementById('baseShares').value) || 0,
    buy_mode: buyParams.buy_mode,
    buy_value: buyParams.buy_value,
    sell_mode: sellParams.sell_mode,
    sell_value: sellParams.sell_value,
    indicator: 'RSI',
    indicator_params: { period: 6 },
    buy_min: 10,
    buy_max: 40,
    sell_min: 60,
    sell_max: 90,
    step: 5
  };

  try {
    const resp = await fetch(API_BASE + '/api/backtest/optimize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(reqBody)
    });

    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || '优化失败');
    }

    const data = await resp.json();
    showOptimizeResult(data);

  } catch (err) {
    alert('参数优化失败: ' + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = '🔍 优化参数';
  }
}

function showOptimizeResult(data) {
  const best = data.best;
  if (!best) return;

  const topRows = data.top_results.map((r, i) => {
    const isBest = i === 0;
    return '<tr style="' + (isBest ? 'background:rgba(58,111,247,0.1);' : '') + '">' +
      '<td>' + (isBest ? '⭐ ' : '') + (i + 1) + '</td>' +
      '<td>RSI ≤ ' + r.buy_below + '</td>' +
      '<td>RSI ≥ ' + r.sell_above + '</td>' +
      '<td style="color:' + (r.total_return >= 0 ? '#ef4444' : '#10b981') + ';">' + (r.total_return >= 0 ? '+' : '') + r.total_return + '%</td>' +
      '<td>' + r.total_trades + '</td>' +
      '<td>' + r.win_rate + '%</td>' +
      '<td>' + r.max_drawdown + '%</td>' +
      '</tr>';
  }).join('');

  const html = '<div class="result-card" id="optimizeCard">' +
    '<h3>🔍 RSI参数优化结果 <span style="font-size:11px;color:#8b8fa3;font-weight:400;">(' + data.total_combinations + '种组合)</span>' +
    '<button onclick="this.closest(\'.result-card\').remove()" style="float:right;background:none;border:none;color:#888;cursor:pointer;font-size:16px;">×</button></h3>' +
    '<p style="font-size:13px;color:#8b8fa3;margin-bottom:12px;">' +
    '最优参数: <b style="color:#fff;">RSI ≤ ' + best.buy_below + ' 买入，RSI ≥ ' + best.sell_above + ' 卖出</b>' +
    ' | 收益: <b style="color:' + (best.total_return >= 0 ? '#ef4444' : '#10b981') + ';">' + (best.total_return >= 0 ? '+' : '') + best.total_return + '%</b>' +
    ' | 交易: ' + best.total_trades + '次' +
    '</p>' +
    '<div class="table-wrapper" style="max-height:320px;">' +
    '<table class="trade-table">' +
    '<thead><tr><th>排名</th><th>买入条件</th><th>卖出条件</th><th>收益率</th><th>交易次数</th><th>胜率</th><th>最大回撤</th></tr></thead>' +
    '<tbody>' + topRows + '</tbody>' +
    '</table></div></div>';

  // Insert after the perf grid
  const container = document.getElementById('resultsContainer');
  const existingCard = document.getElementById('optimizeCard');
  if (existingCard) existingCard.remove();

  // Find the first result-card and insert before it
  const firstCard = container.querySelector('.result-card');
  if (firstCard) {
    firstCard.insertAdjacentHTML('beforebegin', html);
  } else {
    container.insertAdjacentHTML('afterbegin', html);
  }
}

// ==================== AI 面板 ====================

// AI 面板拖拽调整宽度
let aiResizing = false;
let aiStartX = 0;
let aiStartWidth = 0;

function initAIResize() {
  const handle = document.getElementById('aiResizeHandle');
  if (!handle) return;
  
  handle.addEventListener('mousedown', function(e) {
    aiResizing = true;
    aiStartX = e.clientX;
    const panel = document.getElementById('aiPanel');
    aiStartWidth = panel.offsetWidth;
    handle.classList.add('dragging');
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
    e.preventDefault();
  });
  
  document.addEventListener('mousemove', function(e) {
    if (!aiResizing) return;
    const panel = document.getElementById('aiPanel');
    const diff = aiStartX - e.clientX;
    let newWidth = aiStartWidth + diff;
    newWidth = Math.max(260, Math.min(600, newWidth));
    panel.style.flex = '0 0 ' + newWidth + 'px';
    panel.style.minWidth = newWidth + 'px';
    panel.style.maxWidth = newWidth + 'px';
  });
  
  document.addEventListener('mouseup', function() {
    if (!aiResizing) return;
    aiResizing = false;
    const handle = document.getElementById('aiResizeHandle');
    if (handle) handle.classList.remove('dragging');
    document.body.style.cursor = '';
    document.body.style.userSelect = '';
  });
}

function toggleAIPanel() {
  const panel = document.getElementById('aiPanel');
  panel.classList.toggle('show');
  // 延迟初始化拖拽（面板首次打开时DOM才可用）
  if (panel.classList.contains('show') && !panel.dataset.resizeInit) {
    setTimeout(initAIResize, 100);
    panel.dataset.resizeInit = '1';
  }
}

function aiQuickQuery(question) {
  document.getElementById('aiQueryInput').value = question;
  aiQuery();
}

// AI 模式切换
function switchAIMode(mode) {
  document.getElementById('aiModeApi').classList.toggle('active', mode === 'api');
  document.getElementById('aiModeWeb').classList.toggle('active', mode === 'web');
  document.getElementById('aiApiSection').style.display = mode === 'api' ? '' : 'none';
  document.getElementById('aiWebSection').style.display = mode === 'web' ? '' : 'none';
  localStorage.setItem('ai_mode', mode);
}

// 加载时恢复保存的设置
function loadAISettings() {
  const savedKey = localStorage.getItem('ai_api_key') || '';
  const savedMode = localStorage.getItem('ai_mode') || 'api';
  document.getElementById('aiApiKey').value = savedKey;
  switchAIMode(savedMode);
}

function openAIWeb() {
  const query = document.getElementById('aiWebQuery').value.trim();
  const stockCode = document.getElementById('stockCode')?.value || '';
  const fullQuery = stockCode ? stockCode + ' ' + query : query;
  window.open('https://chat.deepseek.com/?q=' + encodeURIComponent(fullQuery), '_blank');
}

function aiQuery() {
  const query = document.getElementById('aiQueryInput').value.trim();
  if (!query) return;

  const apiKey = document.getElementById('aiApiKey').value.trim();
  if (apiKey) localStorage.setItem('ai_api_key', apiKey);

  const responseDiv = document.getElementById('aiResponse');
  responseDiv.innerHTML = '<p style="color:#8b8fa3;">查询中...</p>';

  // 收集回测上下文
  let context = '';
  const data = window._lastBacktestResult;
  if (data) {
    const p = data.result.performance;
    const freqLabel = data.freq === 'daily' ? '日线' : '周线';
    const recentTrades = (data.result.trades || []).slice(-5)
      .map(t => t.date + ' ' + t.type + ' ' + t.price.toFixed(2) + 'x' + t.shares)
      .join(', ');
    context = '\n\n【回测上下文】股票: ' + data.code + ' ' + data.name +
      ', 级别: ' + freqLabel +
      ', 初始资金: ' + p.initial_capital + '元' +
      ', 总收益率: ' + (p.total_return >= 0 ? '+' : '') + p.total_return + '%' +
      ', 年化收益: ' + (p.annual_return >= 0 ? '+' : '') + p.annual_return + '%' +
      ', 最大回撤: -' + p.max_drawdown + '%' +
      ', 夏普比率: ' + p.sharpe_ratio +
      ', 胜率: ' + p.win_rate + '%' +
      ', 交易次数: ' + p.total_trades +
      ', 最终资金: ' + p.final_capital + '元' +
      (recentTrades ? ', 最近交易: ' + recentTrades : '');
  }

  const fullQuery = query + context;

  fetch(API_BASE + '/api/ai/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query: fullQuery, api_key: apiKey })
  })
  .then(r => r.json())
  .then(data => {
    if (data.answer) {
      responseDiv.innerHTML = '<p style="white-space:pre-wrap;">' + data.answer.replace(/</g, '&lt;').replace(/>/g, '&gt;') + '</p>';
    } else {
      responseDiv.innerHTML = '<p style="color:#ff4d4f;">' + (data.detail || '查询失败') + '</p>';
    }
  })
  .catch(err => {
    responseDiv.innerHTML = '<p style="color:#ff4d4f;">请求失败，请检查网络或 API Key。</p>';
  });
}

// ==================== 初始化 ====================

function init() {
  // 添加默认 RSI 规则
  addDefaultRule();
  // 预加载股票列表
  fetchStockList();
  loadAISettings();
  // 恢复飞书URL
  const savedFeishu = localStorage.getItem('feishu_webhook');
  if (savedFeishu) document.getElementById('feishuWebhook').value = savedFeishu;
  // 自动更新结束日期到最新数据日期
  fetchDataRange();
}

async function fetchDataRange() {
  try {
    const resp = await fetch(API_BASE + '/api/data/range');
    if (resp.ok) {
      const range = await resp.json();
      document.getElementById('endDate').value = range.max_date;
      document.getElementById('startDate').min = range.min_date;
      document.getElementById('endDate').max = range.max_date;
    }
  } catch (e) { /* 忽略 */ }
}

// ESC 关闭建议列表
document.addEventListener('keydown', function(e) {
  if (e.key === 'Escape') {
    document.getElementById('stockSuggestions').classList.remove('show');
  }
});

// 页面加载完成后初始化
document.addEventListener('DOMContentLoaded', init);
