/* 招聘 JD 技能分析 · 定制前端逻辑 */
'use strict';

const COLORS = {
  forest: '#0B5D4B', forestDeep: '#0A2E25', ink: '#12201B', ink2: '#2C3B34',
  muted: '#5F6E67', line: '#D8DFDA', lineSoft: '#E6EBE6', gold: '#A9822E', danger: '#A93B2E',
};
const PLOT_CFG = { displayModeBar: false, responsive: true };
const REDUCED_MOTION = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

const state = {
  meta: null,
  route: 'personalize',
  selectedSkills: ['Python', 'SQL', 'Excel'],
  years: 1,
  noYear: false,
  result: null,
  advice: null,
  filters: { role: '', city: '', remote: '全部', exp: '全部' },
};

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
const fmtInt = (n) => (n == null ? '—' : Math.round(n).toLocaleString('en-US'));
const fmtMoney = (n) => (n == null ? '—' : '$' + Math.round(n).toLocaleString('en-US'));
const fmtK = (n) => (n == null ? '—' : '$' + Math.round(n / 1000) + 'k');
const pct = (v, d = 0) => (v == null ? '—' : (v * 100).toFixed(d) + '%');

const EDU_LABEL = { high_school: '高中', associate: '大专', bachelor: '本科', master: '硕士', phd: '博士' };

async function api(path, opts) {
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (e) { /* ignore */ }
  if (!res.ok) throw new Error((data && data.error) || `请求失败（${res.status}）`);
  return data;
}

/* ---------------- tiny markdown renderer ---------------- */
function inlineMd(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>');
}
function mdToHtml(md) {
  const lines = String(md || '').replace(/\r/g, '').split('\n');
  let html = '', i = 0;
  const cells = (row) => row.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*$/.test(line)) { i++; continue; }
    if (/^### /.test(line)) { html += `<h3>${inlineMd(line.slice(4))}</h3>`; i++; continue; }
    if (/^## /.test(line)) { html += `<h2>${inlineMd(line.slice(3))}</h2>`; i++; continue; }
    if (/^# /.test(line)) { html += `<h1>${inlineMd(line.slice(2))}</h1>`; i++; continue; }
    if (/^---+\s*$/.test(line)) { html += '<hr>'; i++; continue; }
    if (/^\|/.test(line)) {
      const block = [];
      while (i < lines.length && /^\|/.test(lines[i])) { block.push(lines[i]); i++; }
      if (block.length >= 2) {
        const head = cells(block[0]);
        const body = block.slice(2).map(cells);
        html += '<div class="table-scroll"><table><thead><tr>' + head.map((h) => `<th>${inlineMd(h)}</th>`).join('') +
          '</tr></thead><tbody>' + body.map((r) => '<tr>' + r.map((c) => `<td>${inlineMd(c)}</td>`).join('') + '</tr>').join('') + '</tbody></table></div>';
      }
      continue;
    }
    if (/^\s*[-*] /.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*] /.test(lines[i])) { items.push(lines[i].replace(/^\s*[-*] /, '')); i++; }
      html += '<ul>' + items.map((x) => `<li>${inlineMd(x)}</li>`).join('') + '</ul>';
      continue;
    }
    const para = [];
    while (i < lines.length && !/^\s*$/.test(lines[i]) && !/^(#|\||- |\* |---)/.test(lines[i])) { para.push(lines[i]); i++; }
    if (para.length) html += `<p>${inlineMd(para.join(' '))}</p>`; else i++;
  }
  return html;
}

/* ---------------- plotly helpers ---------------- */
function baseLayout(extra) {
  return Object.assign({
    paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', showlegend: false,
    font: { family: '"Segoe UI Variable Text","Segoe UI","Microsoft YaHei UI",sans-serif', size: 12, color: COLORS.ink },
    margin: { l: 8, r: 24, t: 8, b: 8 },
    hoverlabel: { bgcolor: '#FCFDFB', bordercolor: COLORS.line, font: { family: '"Segoe UI",sans-serif', size: 12, color: COLORS.ink } },
    xaxis: { gridcolor: '#E4E8E4', zeroline: false, linecolor: COLORS.line, tickfont: { size: 11, color: COLORS.muted }, automargin: true },
    yaxis: { gridcolor: '#E4E8E4', zeroline: false, linecolor: COLORS.line, tickfont: { size: 11, color: COLORS.muted }, automargin: true },
  }, extra || {});
}
function barTrace(labels, values, opts) {
  return Object.assign({
    type: 'bar', x: values, y: labels, orientation: 'h', marker: { color: COLORS.forest },
    text: values.map((v, i) => (opts && opts.pct && v != null ? v.toFixed(1) + '%' : fmtInt(v))),
    textposition: 'outside', cliponaxis: false,
    textfont: { size: 11, color: COLORS.muted },
    hovertemplate: (opts && opts.hover) || '%{y}<br>%{x}<extra></extra>',
  }, opts && opts.extra ? opts.extra : {});
}
function metricBand(items) {
  return '<div class="metric-band">' + items.map(([label, value, sub]) =>
    `<div class="stat"><div class="stat-label">${esc(label)}</div><div class="stat-value">${esc(value)}</div>` +
    (sub ? `<div class="stat-sub">${esc(sub)}</div>` : '') + '</div>').join('') + '</div>';
}
function tableFromRows(rows, maxRows) {
  if (!rows || !rows.length) return '<p class="caption">暂无数据</p>';
  const shown = maxRows ? rows.slice(0, maxRows) : rows;
  const keys = Object.keys(shown[0]);
  return '<div class="table-scroll"><table><thead><tr>' + keys.map((k) => `<th>${esc(k)}</th>`).join('') +
    '</tr></thead><tbody>' + shown.map((r) => '<tr>' + keys.map((k) => `<td>${esc(r[k] ?? '')}</td>`).join('') + '</tr>').join('') +
    '</tbody></table></div>';
}

/* ---------------- skill picker ---------------- */
function renderChips() {
  const chips = $('skill-chips');
  chips.innerHTML = state.selectedSkills.map((s) =>
    `<span class="skill-chip">${esc(s)}<button type="button" data-remove="${esc(s)}" aria-label="移除 ${esc(s)}">×</button></span>`).join('');
}
function suggestSkills(q) {
  const all = (state.meta && state.meta.skills) || [];
  const selected = new Set(state.selectedSkills);
  const query = q.trim().toLowerCase();
  let list = all.filter((s) => !selected.has(s));
  if (query) {
    list = list.filter((s) => s.toLowerCase().includes(query));
    list.sort((a, b) => {
      const sa = a.toLowerCase().startsWith(query) ? 0 : 1;
      const sb = b.toLowerCase().startsWith(query) ? 0 : 1;
      return sa - sb || a.localeCompare(b);
    });
  } else {
    list = list.slice(0, 12);
  }
  return list.slice(0, 12);
}
function renderSuggest(q) {
  const box = $('skill-suggest');
  const list = suggestSkills(q);
  if (!list.length) {
    box.innerHTML = '<div class="empty">没有匹配的技能</div>';
  } else {
    box.innerHTML = list.map((s) => `<button type="button" data-add="${esc(s)}">${esc(s)}</button>`).join('');
  }
  box.hidden = false;
}
function addSkill(s) {
  if (!state.selectedSkills.includes(s)) state.selectedSkills.push(s);
  renderChips();
  $('skill-search').value = '';
  $('skill-suggest').hidden = true;
}
function setupSkillPicker() {
  const chips = $('skill-chips'), search = $('skill-search'), box = $('skill-suggest'), picker = $('skill-picker');
  renderChips();
  chips.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-remove]');
    if (!btn) return;
    state.selectedSkills = state.selectedSkills.filter((s) => s !== btn.dataset.remove);
    renderChips();
  });
  picker.addEventListener('click', (e) => { if (e.target === picker || e.target === chips) search.focus(); });
  search.addEventListener('focus', () => renderSuggest(search.value));
  search.addEventListener('input', () => renderSuggest(search.value));
  search.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const first = box.querySelector('button[data-add]');
      if (first && !box.hidden) addSkill(first.dataset.add);
    } else if (e.key === 'Escape') {
      box.hidden = true;
    } else if (e.key === 'Backspace' && search.value === '' && state.selectedSkills.length) {
      state.selectedSkills.pop();
      renderChips();
    }
  });
  box.addEventListener('mousedown', (e) => e.preventDefault());
  box.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-add]');
    if (btn) addSkill(btn.dataset.add);
  });
  document.addEventListener('click', (e) => {
    if (!picker.contains(e.target) && !box.contains(e.target)) box.hidden = true;
  });
}

/* ---------------- personalized query ---------------- */
function collectProfile() {
  return {
    role_family: $('f-role').value,
    city: $('f-city').value || null,
    education: $('f-edu').value || null,
    years: state.noYear ? null : Number($('f-years').value),
    user_skills: state.selectedSkills.slice(),
  };
}

async function submitQuery(e) {
  e.preventDefault();
  const btn = $('btn-query');
  const resultSection = $('result-section');
  const profile = collectProfile();
  if (!profile.role_family) return;
  btn.disabled = true; btn.textContent = '正在分析…';
  try {
    const res = await api('/api/query', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(profile) });
    state.result = res; state.advice = null;
    renderResult(res);
    resultSection.hidden = false;
    resultSection.scrollIntoView({ behavior: REDUCED_MOTION ? 'auto' : 'smooth', block: 'start' });
  } catch (err) {
    resultSection.hidden = false;
    resultSection.innerHTML = `<div class="error-box">分析失败：${esc(err.message)}。请确认后端服务已启动后重试。</div>`;
  } finally {
    btn.disabled = false; btn.textContent = '生成我的求职简报';
  }
}

function gapListHtml(gap) {
  if (!gap || !gap.length) {
    return '<p class="gap-hint">你的已有技能已覆盖全部 Top 10 高频技能，可以继续用项目经验巩固。</p>';
  }
  const rows = gap.slice(0, 8).map((g) =>
    `<div class="gap-row"><div class="gap-line"><span class="gap-skill">${esc(g.skill)}</span>` +
    `<span class="gap-pct">${Math.round(g.share * 100)}%</span></div>` +
    `<div class="gap-track"><div class="gap-fill" style="width:${Math.max(4, Math.min(100, g.share * 100))}%"></div></div></div>`).join('');
  const hint = gap.length > 1
    ? `建议优先补 <strong>${esc(gap[0].skill)}</strong>，其次是 ${esc(gap[1].skill)}。`
    : `建议优先补 <strong>${esc(gap[0].skill)}</strong>。`;
  return `<div class="gap-list">${rows}</div><p class="gap-hint">${hint}</p>`;
}

function salaryBandHtml(sal) {
  if (sal.median == null) return '<p class="gap-hint">该条件下没有足够的公开薪资样本。</p>';
  const scaleMax = Math.max(sal.p75 * 1.28, 1);
  const p25p = Math.max(0, Math.min(100, (sal.p25 / scaleMax) * 100));
  const p75p = Math.max(0, Math.min(100, (sal.p75 / scaleMax) * 100));
  const medp = Math.max(0, Math.min(100, (sal.median / scaleMax) * 100));
  return `<div class="salary-band">
    <div class="salary-median"><div class="stat-label">中位数</div><div class="stat-value">${fmtMoney(sal.median)}</div></div>
    <div class="salary-range">
      <div class="range-track">
        <div class="range-fill" style="left:${p25p}%;width:${Math.max(2, p75p - p25p)}%"></div>
        <div class="range-median" style="left:${medp}%"></div>
      </div>
      <div class="range-labels"><span>P25 ${fmtMoney(sal.p25)}</span><span>中位数</span><span>P75 ${fmtMoney(sal.p75)}</span></div>
    </div>
    <div class="salary-coverage"><strong>${(sal.coverage * 100).toFixed(1)}%</strong>有公开薪资的岗位覆盖率 · ${sal.salary_n} 条样本</div>
  </div>`;
}

function renderResult(res) {
  const sec = $('result-section');
  if (!res || res.error) {
    sec.innerHTML = `<div class="error-box">${esc((res && res.error) || '查询失败')}</div>`;
    return;
  }
  const p = res.profile || {};
  const stats = res.stats || {};
  const sal = stats.salary || {};
  const similar = res.similar_jds || [];
  const combos = stats.combos || [];
  const profileLine = [
    `<strong>${esc(p.role_family || '')}</strong>`,
    esc(p.city || '全部城市'),
    esc(EDU_LABEL[p.education] || '学历不限'),
    p.years == null ? '年限不限' : `${p.years} 年经验`,
    '已有技能：' + ((p.user_skills || []).length ? esc(p.user_skills.join(' / ')) : '未填写'),
  ].join(' · ');

  let html = `<div class="report-head"><h2>你的求职简报</h2><div class="report-profile">${profileLine}</div></div>`;
  if (res.relax_notes && res.relax_notes.length) {
    html += `<div class="notice">${res.relax_notes.map(esc).join('；')}</div>`;
  }
  html += `<div class="data-band">
    <div class="stat"><div class="stat-label">匹配岗位</div><div class="stat-value">${fmtInt(res.n_jobs)}</div><div class="stat-sub">${res.n_jobs < 30 ? '样本偏少，结果仅供参考' : '满足你全部条件的岗位数'}</div></div>
    <div class="stat"><div class="stat-label">薪资中位数</div><div class="stat-value">${sal.median != null ? fmtMoney(sal.median) : '—'}</div><div class="stat-sub">仅含有公开薪资的岗位</div></div>
    <div class="stat"><div class="stat-label">薪资覆盖率</div><div class="stat-value">${sal.coverage != null ? (sal.coverage * 100).toFixed(1) + '%' : '—'}</div><div class="stat-sub">${sal.salary_n != null ? sal.salary_n + ' 条有薪资样本' : '无样本'}</div></div>
    <div class="stat"><div class="stat-label">相似岗位</div><div class="stat-value">${similar.length}</div><div class="stat-sub">向量检索 Top-5</div></div>
  </div>`;

  if (res.n_jobs === 0) {
    html += '<div class="empty-state"><strong>没有匹配的岗位</strong>试着更换城市或学历条件，或者放宽工作年限后重新生成。</div>';
    sec.innerHTML = html;
    return;
  }

  html += '<div class="report-grid">';
  // skills chart
  html += `<section class="panel span-7">
    <div class="panel-head"><h3>需要掌握的技能</h3><span class="panel-meta">Top 10 · 岗位占比</span></div>
    <div id="chart-result-skills" class="chart" style="height:360px"></div>
    <p class="caption">岗位占比 = 要求该技能的岗位数 ÷ 当前匹配岗位数；占比越高说明在该条件下越通用。</p>
  </section>`;
  // gap
  html += `<section class="panel span-5">
    <div class="panel-head"><h3>技能差距</h3><span class="panel-meta">按市场需求排序</span></div>
    ${gapListHtml(stats.gap)}
    <p class="caption">仅列出高频技能中你尚未掌握的；百分比为要求该技能的岗位占比。</p>
  </section>`;
  // salary
  html += `<section class="panel span-12">
    <div class="panel-head"><h3>薪资参考</h3><span class="panel-meta">年薪（USD）· 仅含有公开薪资的岗位</span></div>
    ${salaryBandHtml(sal)}
    <p class="caption">P25–P75 为中间 50% 岗位的薪资区间；约三成岗位带公开薪资，覆盖率较低时数字仅作方向参考。</p>
  </section>`;
  // combos
  html += `<section class="panel span-4">
    <div class="panel-head"><h3>常见技能组合</h3><span class="panel-meta">同时出现比例</span></div>`;
  if (combos.length) {
    html += '<table class="data-table"><thead><tr><th>技能组合</th><th style="text-align:right">同时出现</th><th style="text-align:right">岗位数</th></tr></thead><tbody>' +
      combos.map((c) => `<tr><td>${esc(c.skill_a)} + ${esc(c.skill_b)}</td><td class="num" style="text-align:right">${(c.support * 100).toFixed(1)}%</td><td class="num" style="text-align:right">${fmtInt(c.jd_count)}</td></tr>`).join('') +
      '</tbody></table><p class="caption">两技能被同一岗位同时要求的比例（≥ 5% 才显示），可作为学习组合参考。</p>';
  } else {
    html += '<p class="gap-hint">样本较少，未发现明显技能组合（同时出现比例 ≥ 5%）。</p>';
  }
  html += '</section>';
  // similar
  html += `<section class="panel span-8">
    <div class="panel-head"><h3>相似真实岗位</h3><span class="panel-meta">bge-small + Chroma 向量检索 Top-5</span></div>`;
  if (similar.length) {
    html += '<table class="data-table"><thead><tr><th>职位</th><th>公司</th><th>城市</th><th>要求技能</th><th style="text-align:right">相似度</th></tr></thead><tbody>' +
      similar.map((s) => `<tr><td>${esc(s.title)}</td><td class="sub">${esc(s.company || '—')}</td><td class="sub">${esc(s.city || '—')}</td>` +
        `<td class="skills-cell">${esc((s.skills || []).slice(0, 6).join(', ') || '—')}</td>` +
        `<td><div class="sim-cell"><span class="sim-meter"><i style="width:${Math.round(s.similarity * 100)}%"></i></span><span class="sim-num">${Number(s.similarity).toFixed(2)}</span></div></td></tr>`).join('') +
      '</tbody></table><p class="caption">在 1 万条 JD 中按余弦相似度检索；相似度越高越贴近你的画像。</p>';
  } else {
    html += '<p class="gap-hint">未检索到相似岗位。</p>';
  }
  html += '</section></div>';

  html += `<section class="ai-panel">
    <div>
      <h3>本地模型建议</h3>
      <p class="ai-desc">基于上方统计与 ${similar.length} 条相似 JD 生成，不联网。生成后会校验技能、薪资与引用，不通过自动回退模板。</p>
      <button type="button" class="btn-ai" id="btn-advice">生成建议</button>
    </div>
    <div class="ai-output" id="ai-output">
      <div class="ai-placeholder">点击「生成建议」，本地 Qwen3.5-0.8B 会依据检索到的相似岗位写一段针对你的建议。</div>
    </div>
  </section>`;

  sec.innerHTML = html;

  // skills bar chart
  const top = (stats.top_skills || []).slice().reverse();
  if (top.length) {
    const vals = top.map((x) => +(x.share * 100).toFixed(1));
    Plotly.newPlot('chart-result-skills', [{
      type: 'bar', orientation: 'h', y: top.map((x) => x.skill), x: vals,
      text: vals.map((v) => v.toFixed(1) + '%'), textposition: 'outside', cliponaxis: false,
      marker: { color: COLORS.forest },
      textfont: { size: 11, color: COLORS.muted },
      hovertemplate: '%{y}　岗位占比 %{x:.1f}%<extra></extra>',
    }], baseLayout({
      height: 360, margin: { l: Math.min(190, Math.max(...top.map((x) => x.skill.length)) * 11 + 18), r: 48, t: 6, b: 26 },
      xaxis: { range: [0, Math.max(...vals) * 1.22], title: { text: '岗位占比（%）', font: { size: 11, color: COLORS.muted } }, gridcolor: '#E4E8E4', zeroline: false },
      yaxis: { gridcolor: 'transparent', tickfont: { size: 12, color: COLORS.ink } },
    }), PLOT_CFG);
  }
  $('btn-advice').addEventListener('click', handleAdvice);
}

async function handleAdvice() {
  const btn = $('btn-advice'), out = $('ai-output');
  if (!state.result) return;
  const p = state.result.profile || {};
  btn.disabled = true; btn.textContent = '正在生成…';
  out.innerHTML = '<div class="ai-status"><i></i>正在检索上下文并调用本地 0.8B 模型…</div>';
  try {
    const adv = await api('/api/advice', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role_family: p.role_family, city: p.city, education: p.education, years: p.years, user_skills: p.user_skills }),
    });
    state.advice = adv;
    const ok = adv.source === 'rag';
    let h = `<div class="ai-status ${ok ? '' : 'tpl'}"><i></i>${ok
      ? `本地模型生成 · ${Number(adv.latency_s || 0).toFixed(1)} 秒 · 基于 ${adv.n_similar || 0} 条相似 JD`
      : '模板生成（模型未启用或校验未通过）'}</div>`;
    h += `<div class="ai-text">${esc(adv.advice || '')}</div>`;
    if (adv.focus_skills && adv.focus_skills.length) {
      h += `<div class="ai-meta"><b>重点补强</b>　${adv.focus_skills.map(esc).join(' / ')}</div>`;
    }
    if (adv.cited_items && adv.cited_items.length) {
      h += `<div class="ai-meta"><b>引用依据</b>　${adv.cited_items.map((c) => `[${esc(c.id)}] ${esc(c.title)}`).join('　')}</div>`;
    }
    if (!ok && adv.errors && adv.errors.length) {
      h += `<div class="notice">回退原因：${esc(adv.errors.join('; ').slice(0, 200))}</div>`;
    }
    out.innerHTML = h;
  } catch (err) {
    out.innerHTML = `<div class="error-box">生成失败：${esc(err.message)}。请确认本地模型可用后重试。</div>`;
  } finally {
    btn.disabled = false; btn.textContent = '重新生成建议';
  }
}

/* ---------------- dashboard ---------------- */
const DASH_META = {
  overview: {
    title: '概览',
    deck: 'LinkedIn Job Postings（2023–2024），英文北美岗位；流程：清洗、去重、本地 0.8B 抽取，再到向量库、分析与建议。',
    filtered: false,
  },
  skills: {
    title: '技能需求',
    deck: '当前筛选岗位中最常被要求的技能，以及技能在不同岗位族的渗透率差异。',
    guide: '「岗位占比」= 要求该技能的岗位数 ÷ 当前筛选岗位数（未加权）。热力图每行一个技能、每列一个岗位族，数字为该岗位族中要求该技能的岗位占比（%），仅展示岗位数 ≥ 30 的岗位族。',
    filtered: true,
  },
  cooccur: {
    title: '技能组合',
    deck: '哪些技能经常被同时要求：支持度看常见程度，提升度看关联强度。',
    guide: '<b>支持度 support</b> = 两技能同时出现在同一岗位的比例；<b>提升度 lift</b> = 实际同时出现比例 ÷ 两技能各自出现概率之积。lift &gt; 1 表示倾向一起出现（如 SQL + Python 的 lift 约为 10.8）。仅统计岗位占比 ≥ 2% 的技能、支持度 ≥ 1% 的组合。',
    filtered: true,
  },
  salary: {
    title: '薪资',
    deck: '按岗位族、城市、经验的薪资分布，以及同一岗位族内掌握某技能的薪资溢价。',
    guide: '薪资字段为数据集 <code>normalized_salary</code>（年薪，美元），已剔除明显异常值（小于 1 万或大于 100 万美元/年，共 39 条）。约三成岗位带公开薪资，<b>结论只代表有公开薪资的岗位</b>；箱线图展示中位数与四分位区间并隐藏离群点。',
    filtered: true,
  },
  city: {
    title: '城市',
    deck: '不同城市的岗位数量、薪资水平与技能需求差异。',
    guide: '先看岗位数 Top 20 城市分布，再选择某个城市查看岗位数、薪资中位数与技能需求 Top 10。城市来自数据集 location 字段第一段（已过滤 United States、Remote 等非城市值）。',
    filtered: true,
  },
  quality: {
    title: '评测与成本',
    deck: '200 条 gold 集评测、基线对比、5 组消融与推理耗时统计。',
    guide: '技能 P / R / F1 为集合级微平均（P = 抽对技能 ÷ 抽取总数，R = 抽对技能 ÷ 标准答案总数）；学历、城市、远程、年限为字段准确率。岗位族准确率较低（0.325），分析层改用标题规则映射（0.650）。gold 集为 AI 辅助初标并按统一口径校验，见报告说明。',
    filtered: false,
  },
};

async function loadDashboard(page) {
  const body = $('dash-body');
  body.innerHTML = '<div class="loading">加载数据中</div>';
  const params = new URLSearchParams({ page });
  if (['skills', 'cooccur', 'salary', 'city'].includes(page)) {
    const f = state.filters;
    if (f.role) params.set('roles', f.role);
    if (f.city) params.set('cities', f.city);
    if (f.remote && f.remote !== '全部') params.set('remote', f.remote);
    if (f.exp && f.exp !== '全部') params.set('exp', f.exp);
  }
  try {
    const data = await api('/api/dashboard?' + params.toString());
    if (data.n != null && page !== 'overview' && page !== 'quality') {
      $('d-count').innerHTML = `当前筛选 <strong>${fmtInt(data.n)}</strong> / ${fmtInt(data.n_all)} 个岗位（${(data.n / Math.max(data.n_all, 1) * 100).toFixed(1)}%）`;
    }
    const renderer = { overview: renderOverview, skills: renderSkills, cooccur: renderCooccur, salary: renderSalary, city: renderCity, quality: renderQuality }[page];
    renderer(data);
  } catch (err) {
    body.innerHTML = `<div class="error-box">加载失败：${esc(err.message)}</div>`;
  }
}

function renderOverview(d) {
  const s = d.summary;
  let html = metricBand([
    ['抽取岗位', fmtInt(s.n_jobs), '去重后 9,644 条代表岗位 + 补抽 7 条评测集岗位'],
    ['抽取成功率', (s.ok_rate * 100).toFixed(1) + '%', '约束解码 + 校验通过率'],
    ['平均技能 / 条', Number(s.avg_skills).toFixed(2), '每条 JD 抽出的规范技能数量'],
    ['薪资覆盖率', (s.salary_coverage * 100).toFixed(1) + '%', '带公开薪资（已剔除异常值）的岗位占比'],
    ['远程标记', (s.remote_coverage * 100).toFixed(1) + '%', '原文明确写出 remote / hybrid / onsite 的比例'],
  ]);
  html += '<div class="guide">数据为<b>全行业</b>招聘 JD（含医疗、销售、行政等），技术 / 数据岗约占 10%。抽样采用<b>不等比例分层</b>：Data Engineering、Data Science / ML 全取，Software Engineering、Data Analytics / BI 各 2,000 条，其余按人口比例分配，并带 <code>sample_weight</code> 还原市场占比。岗位族为标题规则映射的 8 类。</div>';
  html += `<div class="figure-block"><h2>岗位族分布</h2><div class="figure-meta">标题规则映射 · 共 ${fmtInt(s.n_jobs)} 个岗位</div><div id="chart-dash" class="chart" style="height:340px"></div>` +
    '<p class="caption">8 类：Software Engineering / Data Engineering / Data Science / ML / Data Analytics / BI / Product / Project / Design / Marketing / Sales / Finance / Other。0.8B 模型判岗位族准确率仅 0.325，分析统一使用标题规则映射（0.650）。</p></div>';
  html += '<details class="audit"><summary>数据清洗、抽样与去重审计</summary>';
  const audits = d.audits || {};
  const blocks = [
    ['清洗审计', '123,849 条原始 JD 清洗到 110,571 条；完全重复（10.3%）是最主要删除项', audits.cleaning],
    ['抽样汇总', '清洗后按岗位族不等比例抽 10,000 条；sample_weight = 层人口 ÷ 层抽样数', audits.sampling],
    ['向量去重审计', 'bge-small 向量 + 0.95 阈值 + 标题闸门，去掉 356 条重复（3.56%）', audits.dedupe],
  ];
  blocks.forEach(([title, desc, rows]) => {
    html += `<h4>${title} — ${desc}</h4>` + tableFromRows(rows);
  });
  html += '</details>';
  $('dash-body').innerHTML = html;
  Plotly.newPlot('chart-dash', [{
    type: 'bar', x: d.role_counts.map((r) => r.role), y: d.role_counts.map((r) => r.count),
    text: d.role_counts.map((r) => fmtInt(r.count)), textposition: 'outside', cliponaxis: false,
    marker: { color: COLORS.forest }, textfont: { size: 11, color: COLORS.muted },
    hovertemplate: '%{x}<br>岗位数 %{y:,}<extra></extra>',
  }], baseLayout({
    height: 340, margin: { l: 8, r: 16, t: 8, b: 76 },
    xaxis: { tickangle: -18, gridcolor: 'transparent' },
    yaxis: { range: [0, Math.max(...d.role_counts.map((r) => r.count)) * 1.15], gridcolor: '#E4E8E4' },
  }), PLOT_CFG);
}

function renderSkills(d) {
  if (!d.n) {
    $('dash-body').innerHTML = '<div class="empty-state"><strong>当前筛选没有岗位</strong>请放宽筛选条件后再看。</div>';
    return;
  }
  const top = d.top || [];
  let html = '';
  html += '<div class="figure-block"><h2>技能需求 Top 20</h2><div class="figure-meta">基于当前筛选的 ' + fmtInt(d.n) + ' 个岗位 · 未加权岗位占比</div><div id="chart-dash" class="chart" style="height:' + Math.max(380, top.length * 26 + 40) + 'px"></div>' +
    '<p class="caption">百分比越高表示该技能在该条件下越通用。</p></div>';
  if (d.heatmap && d.heatmap.roles && d.heatmap.roles.length) {
    html += '<div class="figure-block"><h2>技能 × 岗位族 渗透率</h2><div class="figure-meta">单位：%；仅展示岗位数 ≥ 30 的岗位族</div><div id="chart-heatmap" class="chart" style="height:' + Math.max(380, 110 + d.heatmap.roles.length * 42) + 'px"></div>' +
      '<p class="caption">颜色越深、数字越大，表示该岗位族越常要求该技能。</p></div>';
  } else {
    html += '<div class="empty-state"><strong>岗位族样本不足</strong>当前筛选下没有岗位数 ≥ 30 的岗位族，无法绘制热力图。</div>';
  }
  html += '<details class="audit"><summary>查看完整 Top 20 数据表</summary>' + tableFromRows(top) + '</details>';
  $('dash-body').innerHTML = html;
  const rev = top.slice().reverse();
  Plotly.newPlot('chart-dash', [{
    type: 'bar', orientation: 'h', y: rev.map((x) => x.skill), x: rev.map((x) => x.share),
    text: rev.map((x) => x.share.toFixed(1) + '%'), textposition: 'outside', cliponaxis: false,
    marker: { color: COLORS.forest }, textfont: { size: 11, color: COLORS.muted },
    hovertemplate: '%{y}　岗位占比 %{x:.1f}%<extra></extra>',
  }], baseLayout({
    height: Math.max(380, top.length * 26 + 40), margin: { l: Math.min(190, Math.max(...top.map((x) => x.skill.length)) * 11 + 18), r: 50, t: 6, b: 26 },
    xaxis: { range: [0, Math.max(...top.map((x) => x.share)) * 1.2], title: { text: '岗位占比（%）', font: { size: 11, color: COLORS.muted } } },
    yaxis: { gridcolor: 'transparent', tickfont: { size: 12, color: COLORS.ink } },
  }), PLOT_CFG);
  if (d.heatmap && d.heatmap.roles && d.heatmap.roles.length) {
    const hm = d.heatmap;
    Plotly.newPlot('chart-heatmap', [{
      type: 'heatmap', z: hm.values, x: hm.roles, y: hm.skills,
      texttemplate: '%{z:.0f}', textfont: { size: 11 },
      colorscale: [[0, '#F1F3EF'], [0.22, '#DCE9E2'], [0.55, '#8DB7A7'], [0.82, '#2C7E68'], [1, '#0B5D4B']],
      colorbar: { thickness: 10, outlinewidth: 0, tickfont: { size: 10, color: COLORS.muted } },
      hovertemplate: '%{y} · %{x}<br>渗透率 %{z:.1f}%<extra></extra>',
    }], baseLayout({
      height: Math.max(380, 110 + hm.roles.length * 42), margin: { l: 8, r: 16, t: 6, b: 90 },
      xaxis: { tickangle: -22, gridcolor: 'transparent' },
      yaxis: { autorange: 'reversed', gridcolor: 'transparent', tickfont: { size: 11, color: COLORS.ink } },
    }), PLOT_CFG);
  }
}

function renderCooccur(d) {
  if (d.error) {
    $('dash-body').innerHTML = `<div class="empty-state"><strong>样本不足</strong>${esc(d.error)}，请放宽筛选条件。</div>`;
    return;
  }
  let html = '';
  html += '<div class="figure-block"><h2>技能对 Top 30</h2><div class="figure-meta">按 lift 降序 · 基于当前筛选的 ' + fmtInt(d.n) + ' 个岗位</div>';
  if (d.pairs && d.pairs.length) {
    html += '<div class="table-scroll"><table><thead><tr><th>技能 A</th><th>技能 B</th><th style="text-align:right">支持度 %</th><th style="text-align:right">lift</th><th style="text-align:right">岗位数</th></tr></thead><tbody>' +
      d.pairs.map((r) => `<tr><td>${esc(r.a)}</td><td>${esc(r.b)}</td><td class="num" style="text-align:right">${r.support.toFixed(2)}</td><td class="num" style="text-align:right">${r.lift.toFixed(2)}</td><td class="num" style="text-align:right">${fmtInt(r.count)}</td></tr>`).join('') +
      '</tbody></table></div><p class="caption">lift 越高，说明两技能越倾向于被同一岗位同时要求；支持度 = 同时出现的岗位比例。</p>';
  } else {
    html += '<p class="caption">当前筛选下没有满足条件的技能对（支持度 ≥ 1%）。</p>';
  }
  html += '</div>';
  html += '<div class="figure-block"><h2>技能三元组 Top 15</h2><div class="figure-meta">按支持度降序 · 仅在前 25 个高频技能中搜索</div>';
  if (d.triples && d.triples.length) {
    html += '<div class="table-scroll"><table><thead><tr><th>技能 A</th><th>技能 B</th><th>技能 C</th><th style="text-align:right">支持度 %</th><th style="text-align:right">lift</th><th style="text-align:right">岗位数</th></tr></thead><tbody>' +
      d.triples.map((r) => `<tr><td>${esc(r.a)}</td><td>${esc(r.b)}</td><td>${esc(r.c)}</td><td class="num" style="text-align:right">${r.support.toFixed(2)}</td><td class="num" style="text-align:right">${r.lift.toFixed(2)}</td><td class="num" style="text-align:right">${fmtInt(r.count)}</td></tr>`).join('') +
      '</tbody></table></div><p class="caption">三个技能同时出现在同一岗位的比例。</p>';
  } else {
    html += '<p class="caption">当前筛选下没有满足条件的三元组。</p>';
  }
  html += '</div>';
  $('dash-body').innerHTML = html;
}

function renderSalary(d) {
  if (!d.n_sal) {
    $('dash-body').innerHTML = '<div class="empty-state"><strong>当前筛选下没有薪资样本</strong>请放宽筛选条件后再看。</div>';
    return;
  }
  let html = '';
  html += '<div class="figure-block"><h2>薪资分布</h2><div class="figure-meta">按岗位族 · 仅含公开薪资岗位 · 已隐藏离群点</div><div id="chart-dash" class="chart" style="height:400px"></div>' +
    '<p class="caption">箱体为 P25–P75，中间横线为中位数；纵轴按 99.5 分位截断；岗位族按中位数从高到低排序。</p></div>';
  const c1 = '<div class="figure-block"><h2>城市薪资中位数</h2><div class="figure-meta">Top 12 · 薪资样本 ≥ 20</div><div id="chart-city" class="chart" style="height:340px"></div><p class="caption">悬停可查看样本量。</p></div>';
  const c2 = '<div class="figure-block"><h2>经验年限与薪资</h2><div class="figure-meta">按抽取的最低经验年限分组</div><div id="chart-exp" class="chart" style="height:340px"></div><p class="caption">仅统计带公开薪资的岗位；未写明经验的岗位不计入。</p></div>';
  html += `<div class="report-grid">${c1.replace('figure-block', 'figure-block span-5')}${c2.replace('figure-block', 'figure-block span-7')}</div>`;
  html += '<div class="figure-block"><h2>技能薪资溢价</h2><div class="figure-meta">同一岗位族内 · 两组各 ≥ 30 条有薪资记录</div>';
  if (d.premium && d.premium.length) {
    html += '<div class="table-scroll"><table><thead><tr><th>岗位族</th><th>技能</th><th style="text-align:right">有技能</th><th style="text-align:right">无技能</th><th style="text-align:right">有技能中位数</th><th style="text-align:right">无技能中位数</th><th style="text-align:right">溢价（美元）</th><th style="text-align:right">溢价 %</th></tr></thead><tbody>' +
      d.premium.map((r) => `<tr><td>${esc(r.role)}</td><td>${esc(r.skill)}</td><td class="num" style="text-align:right">${fmtInt(r.n_yes)}</td><td class="num" style="text-align:right">${fmtInt(r.n_no)}</td><td class="num" style="text-align:right">${fmtMoney(r.median_yes)}</td><td class="num" style="text-align:right">${fmtMoney(r.median_no)}</td><td class="num" style="text-align:right">${fmtMoney(r.premium)}</td><td class="num" style="text-align:right">${r.premium_pct}%</td></tr>`).join('') +
      '</tbody></table></div><p class="caption">溢价为正表示该技能在该岗位族与更高薪资相关，但不等于因果。</p>';
  } else {
    html += '<p class="caption">当前筛选下没有同时满足两组样本量要求的技能-岗位族组合。</p>';
  }
  html += '</div>';
  $('dash-body').innerHTML = html;

  // box plot
  const traces = d.box.map((g) => ({
    type: 'box', name: g.role, y: g.values, boxpoints: false, boxmean: false,
    marker: { color: COLORS.forest }, line: { color: COLORS.forest, width: 1.2 },
    fillcolor: 'rgba(11,93,75,.16)', hovertemplate: `${esc(g.role)}<br>%{y:$,.0f}<extra></extra>`,
  }));
  const allVals = d.box.flatMap((g) => g.values).sort((a, b) => a - b);
  const q995 = allVals[Math.floor(0.995 * (allVals.length - 1))];
  Plotly.newPlot('chart-dash', traces, baseLayout({
    height: 400, margin: { l: 76, r: 16, t: 8, b: 96 }, boxmode: 'group',
    xaxis: { tickangle: -18, gridcolor: 'transparent', automargin: true },
    yaxis: { automargin: true, range: [0, Math.min(q995 * 1.08, 420000)], tickprefix: '$', tickformat: ',.0f', title: { text: '年薪（USD）', font: { size: 11, color: COLORS.muted } } },
  }), PLOT_CFG);

  // city bar
  const cm = d.city_med.slice().reverse();
  Plotly.newPlot('chart-city', [{
    type: 'bar', orientation: 'h', y: cm.map((x) => x.city), x: cm.map((x) => x.median),
    text: cm.map((x) => fmtK(x.median)), textposition: 'outside', cliponaxis: false,
    marker: { color: COLORS.forest }, textfont: { size: 10.5, color: COLORS.muted },
    customdata: cm.map((x) => x.count), hovertemplate: '%{y}<br>中位数 %{x:$,.0f}<br>样本 %{customdata}<extra></extra>',
  }], baseLayout({
    height: 340, margin: { l: Math.min(160, Math.max(...cm.map((x) => x.city.length)) * 9 + 22), r: 54, t: 6, b: 26 },
    xaxis: { tickprefix: '$', tickformat: ',.0f', title: { text: '中位年薪（USD）', font: { size: 11, color: COLORS.muted } } },
    yaxis: { gridcolor: 'transparent', tickfont: { size: 11, color: COLORS.ink } },
  }), PLOT_CFG);

  // exp bar
  Plotly.newPlot('chart-exp', [{
    type: 'bar', x: d.exp.map((x) => x.label), y: d.exp.map((x) => x.median),
    text: d.exp.map((x) => fmtK(x.median)), textposition: 'outside', cliponaxis: false,
    marker: { color: COLORS.ink }, textfont: { size: 10.5, color: COLORS.muted },
    customdata: d.exp.map((x) => x.n), hovertemplate: '%{x}<br>中位数 %{y:$,.0f}<br>样本 %{customdata}<extra></extra>',
  }], baseLayout({
    height: 340, margin: { l: 72, r: 16, t: 8, b: 26 },
    xaxis: { gridcolor: 'transparent', automargin: true },
    yaxis: { automargin: true, tickprefix: '$', tickformat: ',.0f', range: [0, Math.max(...d.exp.map((x) => x.median)) * 1.2], title: { text: '中位年薪（USD）', font: { size: 11, color: COLORS.muted } } },
  }), PLOT_CFG);
}

function renderCity(d) {
  if (!d.cities || !d.cities.length) {
    $('dash-body').innerHTML = '<div class="empty-state"><strong>当前筛选没有带城市信息的岗位</strong>请放宽筛选条件后再看。</div>';
    return;
  }
  let html = '<div class="figure-block"><h2>岗位数 Top 20 城市</h2><div class="figure-meta">基于当前筛选的 ' + fmtInt(d.n) + ' 个带城市信息岗位</div><div id="chart-dash" class="chart" style="height:360px"></div></div>';
  html += '<div class="figure-block"><div class="panel-head"><h2 style="margin:0">城市详情</h2><select id="city-detail-select" aria-label="选择城市"></select></div>' +
    '<div id="city-detail"></div></div>';
  $('dash-body').innerHTML = html;

  Plotly.newPlot('chart-dash', [{
    type: 'bar', x: d.cities.map((c) => c.city), y: d.cities.map((c) => c.job_n),
    text: d.cities.map((c) => fmtInt(c.job_n)), textposition: 'outside', cliponaxis: false,
    marker: { color: COLORS.forest }, textfont: { size: 10.5, color: COLORS.muted },
    hovertemplate: '%{x}<br>岗位数 %{y:,}<extra></extra>',
  }], baseLayout({
    height: 360, margin: { l: 8, r: 16, t: 8, b: 76 },
    xaxis: { tickangle: -18, gridcolor: 'transparent' },
    yaxis: { range: [0, Math.max(...d.cities.map((c) => c.job_n)) * 1.16], gridcolor: '#E4E8E4' },
  }), PLOT_CFG);

  const sel = $('city-detail-select');
  sel.innerHTML = d.cities.map((c) => `<option value="${esc(c.city)}">${esc(c.city)}</option>`).join('');
  const drawDetail = () => {
    const city = sel.value;
    const meta = d.cities.find((c) => c.city === city) || {};
    const skills = (d.top_skills && d.top_skills[city]) || [];
    const box = $('city-detail');
    let dh = metricBand([
      ['岗位数', fmtInt(meta.job_n), city],
      ['薪资中位数', meta.median != null ? fmtMoney(meta.median) : '样本不足', '仅统计带公开薪资的岗位'],
      ['薪资样本', fmtInt(meta.salary_n), `覆盖率 ${meta.job_n ? ((meta.salary_n / meta.job_n) * 100).toFixed(0) : 0}%`],
    ]);
    dh += '<div id="chart-city-detail" class="chart" style="height:360px"></div><p class="caption">该城市当前筛选下最常要求的技能（岗位占比 %）。</p>';
    box.innerHTML = dh;
    const rev = skills.slice().reverse();
    if (rev.length) {
      const vals = rev.map((x) => x.share);
      Plotly.newPlot('chart-city-detail', [{
        type: 'bar', orientation: 'h', y: rev.map((x) => x.skill), x: vals,
        text: vals.map((v) => v.toFixed(1) + '%'), textposition: 'outside', cliponaxis: false,
        marker: { color: COLORS.forest }, textfont: { size: 10.5, color: COLORS.muted },
        hovertemplate: '%{y}　%{x:.1f}%<extra></extra>',
      }], baseLayout({
        height: 360, margin: { l: Math.min(190, Math.max(...rev.map((x) => x.skill.length)) * 11 + 18), r: 48, t: 6, b: 26 },
        xaxis: { range: [0, Math.max(...vals) * 1.25], gridcolor: '#E4E8E4' },
        yaxis: { gridcolor: 'transparent', tickfont: { size: 11.5, color: COLORS.ink } },
      }), PLOT_CFG);
    }
  };
  sel.addEventListener('change', drawDetail);
  drawDetail();
}

function renderQuality(d) {
  const s = d.summary;
  let html = metricBand([
    ['平均延迟 / 条', (s.avg_latency != null ? s.avg_latency.toFixed(2) + 's' : '—'), '8 路并行下每条请求平均等待时间'],
    ['中位延迟', (s.median_latency != null ? s.median_latency.toFixed(2) + 's' : '—'), '全量 9,644 条耗时 113.3 分钟，1.42 条/秒'],
    ['平均 prompt tokens', fmtInt(s.avg_prompt), '每条 JD 提示词平均 token 数'],
    ['平均 completion tokens', fmtInt(s.avg_completion), '每条抽取结果平均 token 数'],
    ['JSON 成功率', (s.ok_rate * 100).toFixed(1) + '%', '约束解码 + 校验通过率'],
  ]);
  html += '<div class="figure-block"><h2>抽取延迟分布</h2><div class="figure-meta">8 路并行 · 全量 9,644 条 · 显存峰值 2971 MiB</div><div id="chart-dash" class="chart" style="height:300px"></div></div>';
  html += '<div class="figure-block"><h2>评测与消融报告</h2><div class="figure-meta">outputs/evaluation_report.md</div><div class="report-md">' + mdToHtml(d.report_md) + '</div></div>';
  $('dash-body').innerHTML = html;
  if (d.latency_hist && d.latency_hist.length) {
    Plotly.newPlot('chart-dash', [{
      type: 'bar', x: d.latency_hist.map((h) => h.x), y: d.latency_hist.map((h) => h.count),
      marker: { color: COLORS.forest }, hovertemplate: '延迟约 %{x:.2f}s<br>岗位数 %{y}<extra></extra>',
    }], baseLayout({
      height: 300, margin: { l: 8, r: 16, t: 8, b: 30 },
      xaxis: { title: { text: '单条延迟（秒）', font: { size: 11, color: COLORS.muted } }, gridcolor: '#E4E8E4' },
      yaxis: { title: { text: '岗位数', font: { size: 11, color: COLORS.muted } }, gridcolor: '#E4E8E4' },
    }), PLOT_CFG);
  }
}

/* ---------------- router ---------------- */
function routeFromHash() {
  const r = (location.hash || '').replace(/^#\/?/, '');
  return ['personalize', 'overview', 'skills', 'cooccur', 'salary', 'city', 'quality'].includes(r) ? r : 'personalize';
}

async function onRoute() {
  const route = routeFromHash();
  state.route = route;
  document.querySelectorAll('.nav a').forEach((a) => a.classList.toggle('active', a.dataset.route === route));
  const vp = $('view-personalize'), vd = $('view-dashboard');
  if (route === 'personalize') {
    vp.hidden = false; vd.hidden = true;
    document.title = '个性化查询 · 招聘 JD 技能分析';
    return;
  }
  vp.hidden = true; vd.hidden = false;
  const m = DASH_META[route];
  $('dash-title').textContent = m.title;
  $('dash-deck').textContent = m.deck;
  const guide = $('dash-guide');
  if (m.guide) { guide.innerHTML = m.guide; guide.hidden = false; } else { guide.hidden = true; }
  $('dash-filters').hidden = !m.filtered;
  document.title = m.title + ' · 招聘 JD 技能分析';
  if (!m.filtered) $('d-count').textContent = '';
  await loadDashboard(route);
}

function setupFilters() {
  const bind = (id, key) => {
    $(id).addEventListener('change', () => {
      state.filters[key] = $(id).value;
      loadDashboard(state.route);
    });
  };
  bind('d-role', 'role'); bind('d-city', 'city'); bind('d-remote', 'remote'); bind('d-exp', 'exp');
  $('btn-reset-filters').addEventListener('click', () => {
    state.filters = { role: '', city: '', remote: '全部', exp: '全部' };
    $('d-role').value = ''; $('d-city').value = ''; $('d-remote').value = '全部'; $('d-exp').value = '全部';
    loadDashboard(state.route);
  });
}

function setupForm() {
  const years = $('f-years'), yearsVal = $('years-val'), noYear = $('f-noyear');
  years.addEventListener('input', () => { yearsVal.textContent = years.value + ' 年'; });
  noYear.addEventListener('change', () => {
    state.noYear = noYear.checked;
    years.disabled = state.noYear;
    yearsVal.textContent = state.noYear ? '不限' : years.value + ' 年';
  });
  $('query-form').addEventListener('submit', submitQuery);
}

async function init() {
  setupSkillPicker();
  setupForm();
  setupFilters();
  try {
    const meta = await api('/api/meta');
    state.meta = meta;
    $('meta-jobs').textContent = fmtInt(meta.summary.n_jobs);
    const roleSel = $('f-role'), citySel = $('f-city');
    roleSel.innerHTML = meta.roles.map((r) => `<option value="${esc(r)}">${esc(r)}</option>`).join('');
    if (meta.roles.includes('Data Analytics / BI')) roleSel.value = 'Data Analytics / BI';
    citySel.innerHTML = '<option value="">不限城市</option>' + meta.cities.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    if (meta.cities.includes('New York')) citySel.value = 'New York';
    const dRole = $('d-role'), dCity = $('d-city');
    dRole.innerHTML = '<option value="">全部岗位族</option>' + meta.roles.map((r) => `<option value="${esc(r)}">${esc(r)}</option>`).join('');
    dCity.innerHTML = '<option value="">全部城市</option>' + meta.cities.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    renderChips();
  } catch (err) {
    $('result-section').hidden = false;
    $('result-section').innerHTML = `<div class="error-box">无法连接后端服务：${esc(err.message)}。请确认已运行 <code>webapp/server.py</code>。</div>`;
  }
  window.addEventListener('hashchange', onRoute);
  await onRoute();
}

document.addEventListener('DOMContentLoaded', init);
