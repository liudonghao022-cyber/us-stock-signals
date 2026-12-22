/* ===== 5 年接口信号看板：筛选 / 列表 / 点击行弹 K 线 ===== */
const $ = id => document.getElementById(id);
const C_UP = "#e0483a", C_DOWN = "#188a5c", C_GRID = "#eef1f6", C_AXIS = "#6b7280";
const HOLD_BARS = 30, FUT_PAD = HOLD_BARS + 4;
const C_MA5 = "#f59e0b", C_MA20 = "#2563eb", C_MA60 = "#9ca3af";
let CURROW = new Map();
const P5 = (__SIGNALS_5Y || {n: [], st: [], ex: [], stat: [], src: [], ms: [], r: []});
const dstr = v => v ? String(v).slice(0, 4) + '-' + String(v).slice(4, 6) + '-' + String(v).slice(6, 8) : '';
const nz = v => (v === '' || v === null || v === undefined) ? null : v;
const RAW = P5.r.map(a => ({
  c: a[0], n: P5.n[a[1]], y: a[2] ? 'CE' : 'ES', st: P5.st[a[3]],
  d: dstr(a[4]), e: dstr(a[5]), cl: nz(a[6]), en: nz(a[7]),
  tp: nz(a[8]), sl: nz(a[9]), mh: a[10] === '' ? null : a[10], ex: P5.ex[a[11]],
  ret: nz(a[12]), hd: a[13] === '' ? null : a[13],
  src: P5.src[a[14]], ms: P5.ms[a[15]], sco: nz(a[16]), stat: P5.stat[a[17]],
  e1: P5.ex[a[18]], r1: nz(a[19]), x1: dstr(a[20]), h1: a[21] === '' ? null : a[21],
  e2: P5.ex[a[22]], r2: nz(a[23]), x2: dstr(a[24]), h2: a[25] === '' ? null : a[25],
  x: dstr(a[26]), pos: ''
}));
const STRATS = P5.st;
const EX_CN = {TP: "止盈", SL: "止损", EXP: "到期", OPEN: "未平",
               TAKE_PROFIT: "止盈", STOP_LOSS: "止损", EXPIRED: "到期"};
const MODE = () => $("fmode").value;
const fmtPct = v => (v === null || v === undefined) ? '<span class="na">—</span>'
  : `<span class="${v > 0 ? 'up' : (v < 0 ? 'down' : '')}">${v > 0 ? '+' : ''}${Number(v).toFixed(2)}</span>`;
const fmtNum = (v, d = 2) => (v === null || v === undefined || v === '') ? '—' : Number(v).toFixed(d);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

function cur(r, mode) {
  if (mode === 'official') return {ret: r.ret, ex: r.ex, tp: r.tp, sl: r.sl, x: r.x, hd: r.hd, tpp: r.tp, slp: r.sl};
  if (mode === '1:1') return {ret: r.r1, ex: r.e1, tp: 8, sl: -8, x: r.x1, hd: r.h1, tpp: 8, slp: -8};
  return {ret: r.r2, ex: r.e2, tp: 8, sl: -16, x: r.x2, hd: r.h2, tpp: 8, slp: -16};
}

let ROWS = [], PAGE = 1, SORT = {k: 'd', asc: false}, SEL = null;

function applyFilters() {
  const kw = $("kw").value.trim().toUpperCase();
  const stg = $("fstrat").value, cls = $("fcls").value, stat = $("fstat").value;
  const yr = $("fyear").value, d1 = $("d1").value, d2 = $("d2").value;
  const exf = $("fexit").value, mode = MODE();
  const rmin = $("rmin").value === '' ? null : +$("rmin").value;
  const rmax = $("rmax").value === '' ? null : +$("rmax").value;
  ROWS = RAW.filter(r => {
    if (kw && !(r.c.toUpperCase().includes(kw) || (r.n || '').toUpperCase().includes(kw))) return false;
    if (stg && r.st !== stg) return false;
    if (cls && r.y !== cls) return false;
    if (stat && r.stat !== stat) return false;
    if (yr && r.d.slice(0, 4) !== yr) return false;
    if (d1 && r.d < d1) return false;
    if (d2 && r.d > d2) return false;
    const c = cur(r, mode);
    if (exf && c.ex !== exf && !(exf === 'TP' && c.ex === 'TAKE_PROFIT')
        && !(exf === 'SL' && c.ex === 'STOP_LOSS')) return false;
    if (rmin !== null && (c.ret === null || c.ret < rmin)) return false;
    if (rmax !== null && (c.ret === null || c.ret > rmax)) return false;
    return true;
  });
  const k = SORT.k, asc = SORT.asc ? 1 : -1;
  ROWS.sort((a, b) => {
    let x = a[k], y = b[k];
    if (k === 'ret' || k === 'r1' || k === 'r2') { x = cur(a, mode).ret; y = cur(b, mode).ret; }
    if (k === 'ex') { x = cur(a, mode).ex; y = cur(b, mode).ex; }
    if (typeof x === 'string' || typeof y === 'string') return String(x == null ? '' : x).localeCompare(String(y == null ? '' : y)) * asc;
    x = (x === null || x === undefined) ? -1e9 : x;
    y = (y === null || y === undefined) ? -1e9 : y;
    return (x - y) * asc;
  });
}

function renderStats() {
  const mode = MODE();
  let n = ROWS.length, cl = 0, tp = 0, net = 0, gp = 0, gl = 0, sum = 0, es = 0, ce = 0;
  for (const r of ROWS) {
    if (r.y === 'ES') es++; else if (r.y === 'CE') ce++;
    const c = cur(r, mode);
    if (c.ret === null || c.ret === undefined) continue;
    cl++; sum += c.ret;
    if (c.ret > 0) { net++; gp += c.ret; } else { gl += -c.ret; }
    if (c.ex === 'TP' || c.ex === 'TAKE_PROFIT') tp++;
  }
  const f = (v, suf = '%') => v === null ? '—' : v.toFixed(2) + suf;
  $("stats").innerHTML = `
    <div><span class="k">筛选结果</span><b>${n.toLocaleString()}</b><span class="muted12">ES ${es.toLocaleString()} / CE ${ce.toLocaleString()}</span></div>
    <div><span class="k">仅+8%止盈（分母全部）</span><b>${n ? f(tp / n * 100) : '—'}</b><span class="muted12">${tp.toLocaleString()} 条</span></div>
    <div><span class="k">净胜（分母全部）</span><b>${n ? f(net / n * 100) : '—'}</b><span class="muted12">止盈 + 到期浮盈</span></div>
    <div><span class="k">已平净胜</span><b>${cl ? f(net / cl * 100) : '—'}</b><span class="muted12">已平 ${cl.toLocaleString()}</span></div>
    <div><span class="k">平均收益</span><b class="${sum / (cl || 1) > 0 ? 'up' : 'down'}">${cl ? f(sum / cl) : '—'}</b></div>
    <div><span class="k">盈亏比 PF</span><b>${gl ? (gp / gl).toFixed(3) : '—'}</b></div>
    <div><span class="k">当前口径</span><b style="font-size:13px">${mode === 'official' ? '官方自带参数' : mode}</b><span class="muted12">${mode === 'official' ? '各策略原档' : '+8% 止盈 / 30 交易日'}</span></div>`;
}

const ACT_COLS = {'official': ['tp', 'sl', 'hd', 'ex', 'ret'],
                  '1:1': ['tp', 'sl', 'hd', 'ex', 'ret'],
                  '1:2': ['tp', 'sl', 'hd', 'ex', 'ret']};
function render() {
  applyFilters();
  renderStats();
  const size = +$("psize").value || 100;
  const maxp = Math.max(1, Math.ceil(ROWS.length / size));
  PAGE = Math.max(1, Math.min(PAGE, maxp));
  const slice = ROWS.slice((PAGE - 1) * size, PAGE * size);
  const mode = MODE();
  const act = new Set(ACT_COLS[mode]);
  document.querySelectorAll('#tbl th').forEach(th => th.classList.toggle('actcol', act.has(th.dataset.k)));
  const rowsHtml = slice.map(r => {
    const c = cur(r, mode);
    const td = (k, v, cls = '') => `<td data-k="${k}" class="${cls}${act.has(k) ? ' actcol' : ''}">${v}</td>`;
    const clsTag = r.y === 'ES' ? '<span class="badge es">ES</span>' : '<span class="badge ce">CE</span>';
    return `<tr data-c="${esc(r.c)}" data-d="${esc(r.d)}">
      ${td('st', esc(r.st), 'l')}
      ${td('c', '<b>' + esc(r.c) + '</b>', 'l')}
      ${td('n', esc(r.n), 'l')}
      ${td('y', clsTag)}
      ${td('d', esc(r.d), 'mono')}
      ${td('e', esc(r.e), 'mono')}
      ${td('cl', fmtNum(r.cl), 'mono')}
      ${td('en', fmtNum(r.en), 'mono')}
      ${td('tp', c.tp == null ? '—' : fmtNum(c.tp, 2), 'mono')}
      ${td('sl', c.sl == null ? '—' : fmtNum(c.sl, 2), 'mono')}
      ${td('hd', c.hd == null ? '—' : c.hd, 'mono')}
      ${td('ex', c.ex ? (EX_CN[c.ex] || c.ex) : '—')}
      ${td('ret', fmtPct(c.ret), 'mono')}
      ${td('r1', fmtPct(r.r1), 'mono')}
      ${td('r2', fmtPct(r.r2), 'mono')}
      ${td('sco', fmtNum(r.sco, 3), 'mono')}
      ${td('src', esc(r.src), 'l')}
      ${td('ms', esc(r.ms), 'l')}
    </tr>`;
  }).join('');
  $("tb").innerHTML = rowsHtml || '<tr><td colspan="18" class="empty hint">没有符合条件的信号</td></tr>';
  $("tb").querySelectorAll('tr[data-c]').forEach(tr => {
    tr.onclick = () => {
      const r = ROWS.find(x => x.c === tr.dataset.c && x.d === tr.dataset.d);
      if (r) openFloat(r);
    };
  });
  $("pinfo").textContent = `共 ${ROWS.length.toLocaleString()} 条 · 第 ${PAGE} / ${maxp} 页`;
  if (SEL) highlightRow(SEL);
}

function highlightRow(r) {
  document.querySelectorAll('#tb tr.sel').forEach(x => x.classList.remove('sel'));
  const tr = document.querySelector(`#tb tr[data-c="${CSS.escape(r.c)}"][data-d="${r.d}"]`);
  if (tr) { tr.classList.add('sel'); tr.scrollIntoView({block: 'nearest'}); }
}

/* ===== K 线浮窗 ===== */
let CHART_REQ = 0;
const BAR_CACHE = new Map();

async function openFloat(r) {
  try { return await openFloatInner(r); }
  catch (e) {
    $("loading").style.display = 'block';
    $("loading").textContent = '弹窗出错：' + (e && e.stack ? e.stack.split('\n').slice(0, 3).join(' | ') : e);
    console.error(e);
  }
}

async function openFloatInner(r) {
  SEL = r;
  $("cfloat").classList.remove('hide');
  highlightRow(r);
  const req = ++CHART_REQ;
  $("loading").style.display = 'block';
  let data = BAR_CACHE.get(r.c);
  if (!data) {
    try {
      const resp = await fetch('api/bars5y?code=' + encodeURIComponent(r.c));
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      data = await resp.json();
      if (data.bars) BAR_CACHE.set(r.c, data);
    } catch (e) {
      $("loading").style.display = 'none';
      drawFallback('行情加载失败 · ' + r.c, [String(e), '请通过 python dashboard/serve.py 启动本地服务后打开']);
      return;
    }
  }
  if (req !== CHART_REQ) return;
  $("loading").style.display = 'none';
  if (!data.bars || !data.bars.length) {
    drawFallback('缺少 ' + r.c + ' 的 K 线', ['该标的没有本地日线文件']);
    return;
  }
  VIEW.code = r.c;
  VIEW.bars = data.bars;
  const pos = {};
  data.bars.forEach((b, i) => { pos[b[0]] = i; });
  const mode = MODE();
  const seen = new Set();
  VIEW.marks = [];
  CURROW = new Map();
  for (const s of RAW) {
    if (s.c !== r.c) continue;
    const c = cur(s, mode);
    if (s.en) {
      const tpx = (c.tp != null && c.tp !== '') ? +(s.en * (1 + c.tp / 100)).toFixed(4) : null;
      const slx = (c.sl != null && c.sl !== '') ? +(s.en * (1 + c.sl / 100)).toFixed(4) : null;
      CURROW.set(s.c + '|' + s.d, {en: s.en, tpx, slx, tpp: c.tpp, slp: c.slp, ex: c.ret});
    }
    if (seen.has(s.d)) continue;
    const i = pos[s.d];
    if (i === undefined) continue;
    seen.add(s.d);
    VIEW.marks.push({t: s.d, i, ei: pos[s.e] === undefined ? -1 : pos[s.e],
                     xi: pos[c.x] === undefined ? -1 : pos[c.x],
                     lbl: s.st, x: '', xw: EX_CN[c.ex] || '信号', st: 'trend', en: s.en});
  }
  VIEW.marks.sort((a, b) => a.i - b.i);
  calcIndicators(VIEW.bars);
  sizeCanvas();
  let k = VIEW.marks.findIndex(m => m.t === r.d);
  VIEW.active = Math.max(0, k);
  VIEW.i0 = 0; VIEW.span = 180; VIEW.dx = 0; VIEW.fitBox = false; VIEW.hover = -1;
  $("cfit").classList.remove('on');
  fitSignal();
  renderInfo();
}

function activeRec() {
  const m = VIEW.marks[VIEW.active];
  if (!m) return null;
  return RAW.find(r => r.c === VIEW.code && r.d === m.t) || null;
}

function renderInfo() {
  const r = activeRec(), box = $("cinfo");
  if (!r) { box.innerHTML = '<div class="hint">暂无信号详情</div>'; return; }
  const c = cur(r, MODE());
  const exName = v => v ? (EX_CN[v] || v) : '未平';
  const kv = (k, v) => `<div>${k} <b>${v}</b></div>`;
  const line = (tag, cc) => `<div style="margin:4px 0"><span class="badge" style="background:#fff;border:1px solid #f3d9a0;color:#92400e">${tag}</span>
    ${exName(cc.ex)} · 收益 ${fmtPct(cc.ret)} · ${cc.tp != null ? '+' + fmtNum(cc.tp, 1) + '% / ' + fmtNum(cc.sl, 1) + '%' : '—'} · ${cc.hd != null ? cc.hd + '日' : ''} · ${cc.x || '—'}</div>`;
  box.innerHTML = `
    <h3>${esc(r.c)} ${esc(r.n || '')}</h3>
    <div><span class="badge ${r.y === 'ES' ? 'es' : 'ce'}">${r.y === 'ES' ? '股票 ES' : 'ETF CE'}</span>
      <span class="tag">${esc(r.st)}</span><span class="tag">${esc(r.src || '')}</span></div>
    <div class="sec">信号与建仓</div>
    <div class="kv">
      ${kv('信号日', esc(r.d))}${kv('建仓日', esc(r.e))}
      ${kv('信号日收盘', fmtNum(r.cl))}${kv('次日开盘价', fmtNum(r.en))}
      ${kv('评分', fmtNum(r.sco, 3))}${kv('市场状态', esc(r.ms || '—'))}
    </div>
    <div class="sec">三套口径结果</div>
    ${line('1:2 统一', cur(r, '1:2'))}
    ${line('1:1 统一', cur(r, '1:1'))}
    ${line('官方原档', cur(r, 'official'))}
    <div class="sec">官方信号原始参数</div>
    <div class="kv">
      ${kv('止盈目标', r.tp == null ? '—' : fmtNum(r.tp, 2) + '%')}
      ${kv('止损设置', r.sl == null ? '—' : fmtNum(r.sl, 2) + '%')}
      ${kv('最大持有', r.mh == null ? '—' : r.mh + '日')}
      ${kv('出场日', esc(r.x || '—'))}
    </div>
    <div style="margin-top:8px;color:#92400e;font-size:11.5px">图上蓝/红区为当前口径（${MODE()}）的持仓窗与止盈止损价；切换顶部口径后重新点行可更新。</div>`;
}

function gotoSig(k) {
  if (!VIEW.marks.length) return;
  VIEW.active = Math.max(0, Math.min(VIEW.marks.length - 1, k));
  fitSignal();
  renderInfo();
  const m = VIEW.marks[VIEW.active];
  const r = RAW.find(x => x.c === VIEW.code && x.d === m.t);
  if (r) highlightRow(r);
}
function selectSignal(k, syncList) { gotoSig(k); }

function closeFloat() {
  $("cfloat").classList.add('hide');
  CHART_REQ++;
}

/* ===== 初始化 ===== */
function init() {
  const fs = $("fstrat"), fy = $("fyear");
  STRATS.forEach(s => { const o = document.createElement('option'); o.value = s; o.textContent = s; fs.appendChild(o); });
  const yrs = [...new Set(RAW.map(r => r.d.slice(0, 4)))].sort();
  yrs.forEach(y => { const o = document.createElement('option'); o.value = y; o.textContent = y + ' 年'; fy.appendChild(o); });
  ["fstrat", "fcls", "fstat", "fyear", "kw", "d1", "d2", "fmode", "fexit", "rmin", "rmax"].forEach(id => {
    $(id).addEventListener('input', () => { PAGE = 1; render(); if (!$("cfloat").classList.contains('hide')) { const r = activeRec(); if (r) openFloat(r); } });
    $(id).addEventListener('change', () => { PAGE = 1; render(); if (!$("cfloat").classList.contains('hide')) { const r = activeRec(); if (r) openFloat(r); } });
  });
  $("reset").onclick = () => {
    $("fstrat").value = ''; $("fcls").value = ''; $("fstat").value = 'SELECTED';
    $("fyear").value = ''; $("kw").value = ''; $("d1").value = ''; $("d2").value = '';
    $("fexit").value = ''; $("rmin").value = ''; $("rmax").value = ''; $("fmode").value = '1:2';
    PAGE = 1; render();
  };
  $("psize").onchange = () => { PAGE = 1; render(); };
  $("prev").onclick = () => { if (PAGE > 1) { PAGE--; render(); } };
  $("next").onclick = () => { PAGE++; render(); };
  document.querySelectorAll('#tbl th').forEach(th => th.onclick = () => {
    const k = th.dataset.k;
    if (SORT.k === k) SORT.asc = !SORT.asc; else SORT = {k, asc: ['c', 'n', 'st', 'src', 'ms'].includes(k)};
    PAGE = 1; render();
  });
  $("exp").onclick = () => {
    const mode = MODE();
    const head = ['策略', '代码', '名称', '类型', '信号日', '建仓日', '信号日收盘', '建仓价', '止盈%', '止损%', '持有日', '出场', '当前口径收益%', '1:1收益%', '1:2收益%', '官方收益%', '评分', '来源', '市场', '状态'];
    const lines = [head.join(',')];
    ROWS.forEach(r => {
      const c = cur(r, mode);
      lines.push([`"${r.st}"`, r.c, `"${r.n || ''}"`, r.y, r.d, r.e, r.cl ?? '', r.en ?? '',
        c.tp ?? '', c.sl ?? '', c.hd ?? '', c.ex || '', c.ret ?? '', r.r1 ?? '', r.r2 ?? '',
        r.ret ?? '', r.sco ?? '', r.src || '', r.ms || '', r.stat].join(','));
    });
    const blob = new Blob(['\ufeff' + lines.join('\n')], {type: 'text/csv;charset=utf-8'});
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
    a.download = '5年接口信号_筛选结果.csv'; a.click(); URL.revokeObjectURL(a.href);
  };
  $("tblonly").onclick = () => {
    const el = $("cfloat"); el.classList.toggle('hide');
    $("tblonly").textContent = el.classList.contains('hide') ? '显示 K 线窗' : '只看表格';
  };
  $("cclose").onclick = closeFloat;
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeFloat(); });
  $("sigfold").onclick = () => {
    const f = $("cfloat"); f.classList.toggle('sigcollapsed');
    $("sigfold").textContent = f.classList.contains('sigcollapsed') ? '展开 ▾' : '收起 ▸';
  };
  $("sighandle").onclick = () => {
    const f = $("cfloat"); f.classList.remove('sigcollapsed');
    $("sigfold").textContent = '收起 ▸';
  };
  bindChart();
  render();
}
init();
