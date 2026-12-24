// Studio UI: hash router + views. No build step.
import { renderFilaments } from './filaments.js';
import { mountPrinterView, renderPrinterHeaderPill } from './printer.js';
import { queueAddHref, renderQueue } from './queue.js';
import { Viewer } from './viewer.js';

const $view = document.getElementById('view');
const $build = document.getElementById('build');
const $printerPill = document.getElementById('printer-pill');
const $logDialog = document.getElementById('log-dialog');

const state = {
  catalog: null,
  previews: [],
  info: null,
  status: null,
  printer: null,
  printerView: null, // the open tab, if it follows live printer updates: { update() }
  viewer: null,
  catalogStamp: '',
};
let routeSeq = 0;

// ---- helpers ------------------------------------------------------------------

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pretty = (stem) => stem.replace(/_/g, ' ');
const fmt = (n, d = 1) => (n == null ? '–' : Number(n).toLocaleString(undefined, { maximumFractionDigits: d }));
const STATUS_LABEL = { in_progress: 'In progress', planned: 'Planned', done: 'Done' };

function ago(iso) {
  if (!iso) return '';
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

function bytes(n) {
  if (n == null) return '';
  const u = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i ? 1 : 0)} ${u[i]}`;
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { msg = (await r.json()).detail || msg; } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json();
}

const modelsByName = () => new Map((state.catalog?.models || []).map((m) => [m.name, m]));
const bundleUrl = (m, file) => `/bundle/${m.base}${encodeURIComponent(file)}`;
const previewBundleUrl = (p, file) => `${p.bundle_base}${encodeURIComponent(file)}`;
const github = (path) => `${state.catalog?.github || 'https://github.com/dan-kirberger/3d-printing'}/blob/${state.catalog?.commit || 'main'}/${path}`;

function prLabel(pr) {
  if (!pr) return '';
  const raw = String(pr).trim();
  const num = raw.match(/^#?(\d+)$/);
  if (num) return `PR #${num[1]}`;
  if (/^https?:\/\//i.test(raw)) return 'PR';
  return raw;
}

function prLinkHtml(pr) {
  if (!pr) return '';
  const raw = String(pr).trim();
  const num = raw.match(/^#?(\d+)$/);
  if (num) {
    const repo = state.catalog?.github || 'https://github.com/dan-kirberger/3d-printing';
    return `<a href="${esc(repo)}/pull/${num[1]}" target="_blank" rel="noopener">PR #${num[1]}</a>`;
  }
  if (/^https?:\/\//i.test(raw)) {
    return `<a href="${esc(raw)}" target="_blank" rel="noopener">PR</a>`;
  }
  return `<span>${esc(raw)}</span>`;
}

function normKey(s) {
  return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

function previewMatchesProject(draft, proj) {
  if (!draft || !proj) return false;
  const dp = normKey(draft.project);
  if (dp && (dp === normKey(proj.id) || dp === normKey(proj.title))) return true;
  const modelName = draft.meta?.name;
  return Boolean(modelName && Array.isArray(proj.models) && proj.models.includes(modelName));
}

function draftTile(p, big = false) {
  const m = p.meta || {};
  const img = m.files?.thumb
    ? `<img loading="lazy" src="${previewBundleUrl(p, m.files.thumb)}" alt="">`
    : `<div class="noimg">${esc(m.status || 'DRAFT')}</div>`;
  const dims = m.metrics ? `${fmt(m.metrics.extents_mm.x, 0)}×${fmt(m.metrics.extents_mm.y, 0)}×${fmt(m.metrics.extents_mm.z, 0)} mm` : '';
  const metaParts = [p.branch || '', p.updated_at ? ago(p.updated_at) : '', big ? dims : '', grams(m)].filter(Boolean);
  return `<a class="tile is-draft" href="#/preview/${encodeURIComponent(p.slug)}" title="${esc(p.notes || m.summary || p.title || p.slug)}">
    <span class="draft-tag">DRAFT</span>
    ${m.status ? `<span class="st ${esc(m.status)}" title="${esc(m.status)}"></span>` : ''}
    ${img}
    <span class="name">${esc(p.title || pretty(p.slug))}</span>
    <span class="meta">${esc(metaParts.join(' · '))}</span>
  </a>`;
}

function draftsSectionHtml(list) {
  if (!list?.length) return '';
  const cards = list.map((p) => {
    const m = p.meta || {};
    const img = m.files?.thumb
      ? `<img loading="lazy" src="${previewBundleUrl(p, m.files.thumb)}" alt="">`
      : `<div class="noimg">${esc(m.status || 'DRAFT')}</div>`;
    const dims = m.metrics ? `${fmt(m.metrics.extents_mm.x, 0)}×${fmt(m.metrics.extents_mm.y, 0)}×${fmt(m.metrics.extents_mm.z, 0)} mm` : '';
    const chips = [
      p.branch ? `<code class="draft-chip">${esc(p.branch)}</code>` : '',
      p.pr ? `<span class="draft-chip">${esc(prLabel(p.pr))}</span>` : '',
      p.project ? `<span class="draft-chip">${esc(p.project)}</span>` : '',
    ].filter(Boolean).join('');
    const subParts = [p.updated_at ? ago(p.updated_at) : '', dims, grams(m)].filter(Boolean);
    return `<article class="draft-card" data-draft-slug="${esc(p.slug)}">
      <a class="draft-card-link" href="#/preview/${encodeURIComponent(p.slug)}">
        <div class="draft-thumb">
          ${m.status ? `<span class="st ${esc(m.status)}" title="${esc(m.status)}"></span>` : ''}
          ${img}
        </div>
        <div class="draft-body">
          <div class="draft-head">
            <span class="pill draft">DRAFT</span>
            <h3>${esc(p.title || pretty(p.slug))}</h3>
          </div>
          ${chips ? `<div class="draft-meta-row">${chips}</div>` : ''}
          ${subParts.length ? `<div class="draft-sub">${esc(subParts.join(' · '))}</div>` : ''}
          ${p.notes ? `<p class="draft-notes">${esc(p.notes)}</p>` : ''}
        </div>
      </a>
      <div class="draft-card-foot">
        <a class="draft-open" href="#/preview/${encodeURIComponent(p.slug)}">Open 3D</a>
        <span class="spacer"></span>
        <button type="button" class="ghost danger draft-del" data-del-preview="${esc(p.slug)}" title="Delete draft preview">Delete</button>
      </div>
    </article>`;
  }).join('');
  return `<section class="drafts-section" id="draft-previews">
    <h2>Draft Previews <span class="small">${list.length}</span></h2>
    <div class="draft-grid">${cards}</div>
  </section>`;
}

function wireDraftDeletes(root, onDeleted) {
  root.querySelectorAll('[data-del-preview]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      const slug = btn.dataset.delPreview;
      if (!slug) return;
      btn.disabled = true;
      try {
        await api(`/api/previews/${encodeURIComponent(slug)}`, { method: 'DELETE' });
        state.previews = state.previews.filter((p) => p.slug !== slug);
        if (onDeleted) onDeleted();
      } catch (err) {
        btn.disabled = false;
        alert(`Couldn't delete draft: ${err.message}`);
      }
    });
  });
}

function grams(m) {
  return m.metrics ? `~${fmt(m.metrics.est_pla_grams_typical, 0)} g` : '';
}

function tile(m, big = false) {
  const img = m.files?.thumb
    ? `<img loading="lazy" src="${bundleUrl(m, m.files.thumb)}" alt="">`
    : `<div class="noimg">${esc(m.status)}</div>`;
  const dims = m.metrics ? `${fmt(m.metrics.extents_mm.x, 0)}×${fmt(m.metrics.extents_mm.y, 0)}×${fmt(m.metrics.extents_mm.z, 0)} mm` : '';
  return `<a class="tile" href="#/m/${encodeURIComponent(m.name)}" title="${esc(m.summary || m.name)}">
    <span class="st ${esc(m.status)}" title="${esc(m.status)}"></span>
    ${img}
    <span class="name">${esc(pretty(m.name))}</span>
    <span class="meta">${big ? esc(dims) + ' · ' : ''}${esc(grams(m))}</span>
  </a>`;
}

function exposeViewer(v) {
  window.__studioViewer = v
    ? Object.freeze({
      state: () => v.inspectState(),
      capturePngDataUrl: () => v.capturePngDataUrl(),
    })
    : null;
}

function disposeViewer() {
  if (state.viewer) { state.viewer.dispose(); state.viewer = null; }
  exposeViewer(null);
}

// ---- views --------------------------------------------------------------------

async function viewProjects(seq, focusId) {
  await loadPreviews();
  if (seq !== routeSeq) return;
  const cat = state.catalog;
  const drafts = state.previews || [];
  if (!cat?.models?.length && !drafts.length) return emptyCatalog();
  const models = modelsByName();
  const used = new Set();
  const groups = { in_progress: [], planned: [], done: [] };
  for (const p of (cat?.projects || [])) {
    p.models.forEach((s) => used.add(s));
    (groups[p.status] || groups.planned).push(p);
  }
  const loose = (cat?.models || []).filter((m) => !used.has(m.name));

  const card = (p) => {
    const ms = p.models.map((s) => models.get(s)).filter(Boolean);
    const matchingDrafts = drafts.filter((d) => previewMatchesProject(d, p));
    const docs = [...p.docs, ...Object.entries(cat.project_docs || {})
      .filter(([stem]) => p.models.some((s) => s.startsWith(stem)) || slugMatch(p, stem))
      .map(([, path]) => path)];
    const links = [...new Set(docs)].map((d) => `<a href="${github(d)}" target="_blank" rel="noopener">${esc(d.replace(/^docs\//, ''))}</a>`).join('')
      + `<a href="${queueAddHref('project', p.id)}">Add to queue</a>`;
    const tilesHtml = [...matchingDrafts.map((d) => draftTile(d)), ...ms.map((m) => tile(m))].join('');
    return `<article class="project" data-project="${esc(p.id)}">
      <div class="project-head"><h3>${esc(p.title)}</h3>${matchingDrafts.length ? '<span class="pill draft">DRAFT</span>' : ''}<span class="pill ${p.status}">${STATUS_LABEL[p.status]}</span></div>
      ${p.next_step ? `<p class="next">${esc(p.next_step)}</p>` : ''}
      <div class="links">${links}</div>
      ${tilesHtml ? `<div class="tiles">${tilesHtml}</div>` : '<p class="small">No models yet.</p>'}
    </article>`;
  };

  let html = `<h1>Projects</h1><p class="sub">From MODELS.md at <code>${esc((cat?.commit || '').slice(0, 7))}</code> · ${(cat?.models || []).length} models${drafts.length ? ` · ${drafts.length} draft${drafts.length === 1 ? '' : 's'}` : ''}</p>`;
  html += draftsSectionHtml(drafts);
  for (const key of ['in_progress', 'planned', 'done']) {
    if (!groups[key].length) continue;
    html += `<h2>${STATUS_LABEL[key]}</h2><div class="projects">${groups[key].map(card).join('')}</div>`;
  }
  if (loose.length) {
    html += `<h2>Not in MODELS.md</h2><div class="tiles big">${loose.map((m) => tile(m, true)).join('')}</div>`;
  }
  $view.innerHTML = html;
  wireDraftDeletes($view, () => viewProjects(routeSeq));
  if (focusId) $view.querySelector(`[data-project="${CSS.escape(focusId)}"]`)?.scrollIntoView({ block: 'center' });
}

function slugMatch(p, docStem) {
  return p.title.toLowerCase().replace(/[^a-z0-9]+/g, '_').startsWith(docStem.toLowerCase());
}

async function viewModels(params, seq) {
  await loadPreviews();
  if (seq !== routeSeq) return;
  const cat = state.catalog;
  const drafts = state.previews || [];
  if (!cat?.models?.length && !drafts.length) return emptyCatalog();
  const q = params.get('q') || '';
  const f = params.get('f') || 'all';
  $view.innerHTML = `<h1>Models</h1><p class="sub">Every script in <code>models/</code>, built at <code>${esc((cat?.commit || '').slice(0, 7))}</code>.</p>
    <div id="models-drafts">${draftsSectionHtml(drafts)}</div>
    <div class="toolbar">
      <input type="search" id="q" placeholder="Search models…" value="${esc(q)}">
      <div class="seg" id="f">${['all', 'PASS', 'WARN', 'FAIL', 'assemblies'].map((k) => `<button data-f="${k}" class="${k === f ? 'on' : ''}">${k === 'all' ? 'All' : k === 'assemblies' ? 'Assemblies' : k}</button>`).join('')}</div>
    </div>
    <div class="tiles big" id="grid"></div>`;
  wireDraftDeletes(document.getElementById('models-drafts'), () => viewModels(params, routeSeq));
  const draw = () => {
    const qq = document.getElementById('q').value.toLowerCase();
    const ff = document.querySelector('#f .on').dataset.f;
    const list = (cat?.models || []).filter((m) => {
      if (qq && !(`${m.name} ${m.summary}`.toLowerCase().includes(qq))) return false;
      if (ff === 'assemblies') return m.is_assembly;
      if (ff === 'FAIL') return m.status === 'FAIL' || m.status === 'ERROR';
      if (ff !== 'all') return m.status === ff;
      return true;
    });
    document.getElementById('grid').innerHTML = list.map((m) => tile(m, true)).join('') || '<div class="empty">Nothing matches.</div>';
    history.replaceState(null, '', `#/models?q=${encodeURIComponent(qq)}&f=${ff}`);
  };
  document.getElementById('q').addEventListener('input', draw);
  document.getElementById('f').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    document.querySelectorAll('#f button').forEach((x) => x.classList.toggle('on', x === b));
    draw();
  });
  draw();
}

function emptyCatalog() {
  const running = state.status?.running;
  $view.innerHTML = `<div class="empty">${running ? 'Building the models for the first time. This page fills in when it finishes.' : 'No models built yet. Open the build log (top right) and press <b>Rebuild now</b>.'}</div>`;
}

function checksHtml(m) {
  const items = [
    ...(m.errors || []).map((t) => `<li class="err">${esc(t)}</li>`),
    ...(m.warnings || []).map((t) => `<li class="warn">${esc(t)}</li>`),
  ];
  if (!items.length && m.status === 'PASS') {
    items.push(m.is_assembly
      ? '<li class="ok">Builds cleanly and every body is watertight. Reference assembly: the parts print separately.</li>'
      : '<li class="ok">Watertight, sits flat on Z = 0 and fits the X2D.</li>');
  }
  return `<ul class="checks">${items.join('')}</ul>`;
}

function statsHtml(m) {
  const x = m.metrics;
  if (!x) return '';
  const e = x.extents_mm;
  const fit = x.fits_x2d_dual_nozzle ? 'single + dual nozzle' : x.fits_x2d_single_nozzle ? 'single nozzle only' : 'too big for the plate';
  return `<dl class="stats">
    <dt>Size</dt><dd>${fmt(e.x)} × ${fmt(e.y)} × ${fmt(e.z)} mm</dd>
    <dt>Filament</dt><dd>~${fmt(x.est_pla_grams_typical, 0)} g PLA typical · ${fmt(x.est_pla_grams_solid, 0)} g solid</dd>
    <dt>Volume</dt><dd>${fmt(x.volume_cm3, 2)} cm³</dd>
    <dt>X2D fit</dt><dd>${fit}</dd>
    <dt>Bed contact</dt><dd>${fmt(x.bed_contact_mm2, 0)} mm²</dd>
    <dt>Overhang &gt;45°</dt><dd>${fmt(x.overhang_45deg_pct, 2)} % · &gt;60°: ${fmt(x.overhang_60deg_mm2, 0)} mm²</dd>
    <dt>Mesh</dt><dd>${fmt(x.triangle_count, 0)} triangles · ${x.body_count} bod${x.body_count === 1 ? 'y' : 'ies'}</dd>
  </dl>`;
}

function controlsHtml(nParts) {
  return `${nParts > 1 ? `<div class="ctl"><label for="explode">Explode</label><input type="range" id="explode" min="0" max="1" step="0.01" value="0"><output id="explode-o">0%</output></div>` : ''}
    <div class="ctl"><label for="section">Cut height</label><input type="range" id="section" min="0" max="1" step="0.005" value="1"><output id="section-o">off</output></div>`;
}

const KIND_LABEL = { printed: 'Printed', electronics: 'Electronics', cable: 'Cables' };
const kindsOf = (parts) => ['printed', 'electronics', 'cable'].filter((k) => parts.some((p) => (p.kind || 'printed') === k));

function partsHtml(parts) {
  const kinds = kindsOf(parts);
  const row = (p, i) => {
    const c = (p.colors && p.colors[0]) || [0.24, 0.72, 0.56];
    const sw = `rgb(${c.map((v) => Math.round(v * 255)).join(',')})`;
    const info = p.info ? `<span class="info">${esc(p.info)}</span>` : '';
    return `<li data-i="${i}" data-kind="${p.kind || 'printed'}"><label><input type="checkbox" checked data-i="${i}"><span class="sw${p.kind === 'cable' ? ' cable' : ''}" style="background:${sw}"></span><span>${esc(pretty(p.name))}${info}</span></label>
      <button class="solo ghost" data-solo="${i}" title="Show only this part (again to show all)">solo</button></li>`;
  };
  const items = kinds.length > 1
    ? kinds.flatMap((k) => [`<li class="kind-h">${KIND_LABEL[k]}</li>`, ...parts.map((p, i) => ((p.kind || 'printed') === k ? row(p, i) : '')).filter(Boolean)])
    : parts.map(row);
  return `<ul class="parts" id="parts">${items.join('')}</ul>`;
}

function layersHtml(parts) {
  const kinds = kindsOf(parts);
  if (kinds.length < 2) return '';
  return `<div class="layers">${kinds.map((k) => {
    const n = parts.filter((p) => (p.kind || 'printed') === k).length;
    return `<label><input type="checkbox" checked data-layer="${k}"> ${KIND_LABEL[k]} <span class="small">${n}</span></label>`;
  }).join('')}</div>`;
}

function simulationHtml(sim) {
  if (!sim) return '';
  if (sim.error) {
    return `<section><h4>Simulation</h4><ul class="checks"><li class="err">The simulator failed: ${esc(sim.error)}</li></ul>
      ${sim.traceback ? `<details class="trace"><summary class="small">Traceback</summary><pre>${esc(sim.traceback)}</pre></details>` : ''}</section>`;
  }
  const c = sim.counts || {};
  const pills = ['PASS', 'WARN', 'FAIL', 'SKIP'].filter((s) => c[s]).map((s) => `<span class="pill sim-${s}">${c[s]} ${s.toLowerCase()}</span>`).join(' ');
  const cls = { PASS: 'ok', WARN: 'warn', FAIL: 'err', SKIP: '' };
  const notable = sim.checks.filter((k) => k.status === 'WARN' || k.status === 'FAIL');
  const cables = (sim.cables || []).map((k) => `<li class="${cls[k.status] || ''}"><b>${esc(pretty(k.id))}</b>: ${fmt(k.length_mm, 0)} mm cable, routed ${fmt(k.routed_mm, 0)} + ${fmt(k.bend_mm, 0)} mm bends, <b>slack ${k.slack_mm >= 0 ? '+' : ''}${fmt(k.slack_mm)} mm</b></li>`).join('');
  const byCat = {};
  for (const k of sim.checks) (byCat[k.category] ||= []).push(k);
  const all = Object.entries(byCat).map(([cat, ks]) => `<h5>${esc(cat)}</h5><ul class="checks">${ks.map((k) => `<li class="${cls[k.status] || ''}">${esc(k.message)}</li>`).join('')}</ul>`).join('');
  return `<section><h4>Simulation</h4>
    <p class="small" style="margin-bottom:8px">${pills} · ${fmt(sim.elapsed_s, 0)} s in <code>simulate_assembly</code></p>
    ${notable.length ? `<ul class="checks">${notable.map((k) => `<li class="${cls[k.status]}">${esc(k.message)}</li>`).join('')}</ul>` : ''}
    ${cables ? `<h5>Cables</h5><ul class="checks">${cables}</ul>` : ''}
    <details class="all-checks"><summary class="small">All ${sim.checks.length} checks</summary>${all}</details>
  </section>`;
}

function hudHtml(hasAssembly = false) {
  const asmBar = hasAssembly ? `<div class="asm-bar" id="asm-bar" hidden>
    <div class="asm-row">
      <button type="button" id="asm-play" class="primary" title="Play or pause assembly">▶ Play</button>
      <input type="range" id="asm-scrub" min="0" max="1" step="0.002" value="1" aria-label="Assembly timeline">
      <button type="button" id="asm-drag" title="Drag parts along their insertion axis with live collision checks">Drag to fit</button>
    </div>
    <div class="asm-info">
      <span id="asm-step" class="asm-step">Assembled</span>
      <span id="asm-detent" class="pill sim-WARN asm-detent" hidden>CLICK · detent</span>
    </div>
    <div class="drag-bar" id="drag-bar" hidden>
      <select id="drag-part" aria-label="Part to drag"></select>
      <input type="range" id="drag-slider" min="-0.15" max="1.15" step="0.005" value="1" aria-label="Insertion position">
      <span id="drag-readout" class="drag-readout">seated</span>
      <span id="drag-hit" class="pill sim-PASS">Clear</span>
      <button type="button" id="drag-reset" title="Reset all parts to seated">Reset</button>
    </div>
  </div>` : '';
  return `${asmBar}<div class="hud">
    <button data-hud="fit" title="Reset the camera">Reset view</button>
    <button data-hud="xray" title="See-through parts">X-ray</button>
    <button data-hud="edges" class="on" title="Feature edges">Edges</button>
    <button data-hud="bed" class="on" title="X2D 256 × 256 mm plate">Plate</button>
  </div><div class="tip" id="tip"></div><div class="loading" id="loading">Loading model…</div>`;
}

function wireViewer(v, root) {
  root.querySelector('.hud').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const k = b.dataset.hud;
    if (k === 'fit') return v.fit();
    b.classList.toggle('on');
    const on = b.classList.contains('on');
    if (k === 'xray') v.setXray(on);
    if (k === 'edges') v.setEdges(on);
    if (k === 'bed') v.setBed(on);
  });
  const ex = root.querySelector('#explode');
  if (ex) ex.addEventListener('input', () => {
    if (v.dragMode) {
      v.setDragMode(false);
      root.querySelector('#asm-drag')?.classList.remove('on');
      const db = root.querySelector('#drag-bar');
      if (db) db.hidden = true;
    }
    v.setExplode(+ex.value);
    root.querySelector('#explode-o').textContent = `${Math.round(ex.value * 100)}%`;
  });
  const sec = root.querySelector('#section');
  sec.addEventListener('input', () => {
    const z = v.setSection(+sec.value);
    root.querySelector('#section-o').textContent = +sec.value >= 0.999 ? 'off' : `${z.toFixed(1)} mm`;
  });
  const parts = root.querySelector('#parts');
  root.querySelector('.layers')?.addEventListener('change', (e) => {
    const vis = v.setLayer(e.target.dataset.layer, e.target.checked);
    parts?.querySelectorAll('input[type=checkbox]').forEach((cb) => { cb.checked = vis[+cb.dataset.i]; });
  });
  if (parts) {
    parts.addEventListener('change', (e) => { const i = +e.target.dataset.i; v.setPartVisible(i, e.target.checked); });
    parts.addEventListener('click', (e) => {
      const b = e.target.closest('[data-solo]');
      if (!b) return;
      const vis = v.solo(+b.dataset.solo);
      parts.querySelectorAll('input[type=checkbox]').forEach((cb) => { cb.checked = vis[+cb.dataset.i]; });
    });
    parts.addEventListener('mouseover', (e) => { const li = e.target.closest('li[data-i]'); if (li) v.highlight(+li.dataset.i); });
    parts.addEventListener('mouseleave', () => v.highlight(-1));
  }
  const tip = root.querySelector('#tip');
  v.onHover = (i, at) => {
    root.querySelectorAll('#parts li').forEach((li) => li.classList.toggle('hot', +li.dataset.i === i));
    if (i < 0 || !at) { tip.style.display = 'none'; return; }
    const info = v.parts[i].info ? ` · ${v.parts[i].info}` : '';
    tip.textContent = pretty(v.parts[i].name) + info;
    tip.style.display = 'block';
    tip.style.left = `${at.x + 14}px`;
    tip.style.top = `${at.y + 10}px`;
  };
}

function wireAssembly(v, root, asm) {
  const bar = root.querySelector('#asm-bar');
  if (!bar || !asm?.phases?.length) return;
  bar.hidden = false;

  const playBtn = root.querySelector('#asm-play');
  const scrub = root.querySelector('#asm-scrub');
  const dragBtn = root.querySelector('#asm-drag');
  const stepEl = root.querySelector('#asm-step');
  const detentEl = root.querySelector('#asm-detent');
  const dragBar = root.querySelector('#drag-bar');
  const dragPart = root.querySelector('#drag-part');
  const dragSlider = root.querySelector('#drag-slider');
  const dragReadout = root.querySelector('#drag-readout');
  const dragHit = root.querySelector('#drag-hit');
  const dragReset = root.querySelector('#drag-reset');
  const ex = root.querySelector('#explode');
  const exO = root.querySelector('#explode-o');
  const totalPhases = asm.phases.length;

  const resetExplode = () => {
    if (ex && +ex.value !== 0) { ex.value = 0; if (exO) exO.textContent = '0%'; }
  };

  v.onAssemblyState = ({ t, playing, phase, substep, detentActive }) => {
    playBtn.textContent = playing ? '⏸ Pause' : (t >= 0.999 ? '↻ Replay' : '▶ Play');
    if (document.activeElement !== scrub) scrub.value = t.toFixed(3);
    if (t >= 0.999) {
      stepEl.textContent = `Assembled (${totalPhases}/${totalPhases} steps)`;
    } else if (t <= 0.001) {
      stepEl.textContent = `Start · Ready for step 1/${totalPhases}`;
    } else if (phase) {
      const label = substep?.label || phase.label || pretty(phase.carrier_ids?.[0] || '');
      stepEl.textContent = `Step ${phase.index + 1}/${totalPhases} · ${label}`;
    }
    detentEl.hidden = !detentActive;
  };

  v.onDragState = (st) => {
    if (!st) return;
    if (dragPart.value !== st.partId) dragPart.value = st.partId;
    if (document.activeElement !== dragSlider) dragSlider.value = st.u.toFixed(3);
    const pct = Math.round(st.u * 100);
    const rot = Math.abs(st.angleDeg) > 0.5 ? ` · ${st.angleDeg.toFixed(0)}°` : '';
    dragReadout.textContent = pct === 100 ? 'seated' : `${pct}% (${st.travelMm.toFixed(1)}/${st.totalTravelMm.toFixed(0)} mm${rot})`;
    if (!st.collisions.length) {
      dragHit.textContent = 'Clear';
      dragHit.className = 'pill sim-PASS';
    } else if (st.isDetentContact) {
      dragHit.textContent = `Detent · ${st.collisions.map(pretty).join(', ')}`;
      dragHit.className = 'pill sim-WARN';
    } else {
      dragHit.textContent = `Clash · ${st.collisions.map(pretty).join(', ')}`;
      dragHit.className = 'pill sim-FAIL';
    }
  };

  v.setAssembly(asm);

  const carriers = v.movableCarriers();
  dragPart.innerHTML = carriers.map((c) => {
    const riders = c.riders?.length ? ` (+${c.riders.map(pretty).join(', ')})` : '';
    return `<option value="${esc(c.id)}">${esc(pretty(c.id))}${esc(riders)}</option>`;
  }).join('');

  playBtn.addEventListener('click', () => {
    resetExplode();
    if (v.dragMode) {
      v.setDragMode(false);
      dragBtn.classList.remove('on');
      dragBar.hidden = true;
    }
    if (v._asmPlaying) v.pauseAssembly();
    else v.playAssembly();
  });

  scrub.addEventListener('input', () => {
    const t = +scrub.value;
    resetExplode();
    if (v.dragMode) {
      v.setDragMode(false);
      dragBtn.classList.remove('on');
      dragBar.hidden = true;
    }
    v.pauseAssembly(false);
    v.setAssemblyTime(t);
  });

  dragBtn.addEventListener('click', () => {
    resetExplode();
    const on = !v.dragMode;
    dragBtn.classList.toggle('on', on);
    dragBar.hidden = !on;
    v.setDragMode(on);
    stepEl.textContent = on
      ? 'Drag any movable part in 3D along its insertion path (orbit on empty space)'
      : `Assembled (${totalPhases}/${totalPhases} steps)`;
    if (!on) v.setAssemblyTime(v._asmTime);
  });

  dragPart.addEventListener('change', () => {
    v.selectDragPart(dragPart.value);
    dragSlider.value = (v._dragProgress.get(dragPart.value) ?? 1).toFixed(3);
  });
  dragSlider.addEventListener('input', () => v.setDragProgress(+dragSlider.value, dragPart.value));
  dragReset.addEventListener('click', () => {
    v.resetDrag();
    dragSlider.value = '1.000';
  });
}

async function mountModelViewer(m, opts) {
  $view.classList.add('full');
  const files = m.files || {};
  const fileUrl = opts.fileUrl;
  const dl = (kind, label, primary) => files[kind] ? `<a class="${primary ? 'primary' : ''}" href="${fileUrl(files[kind])}" download>${label}</a>` : '';
  const hasDownloads = Boolean(files.step || files['3mf'] || files.stl || files.glb);
  $view.innerHTML = `<div class="model-page">
    <div class="viewer" id="viewer">${hudHtml(Boolean(files.assembly))}</div>
    <aside class="side">
      <div>
        <div class="crumbs">${opts.crumbsHtml}</div>
        ${opts.titleHtml}
        ${opts.subHtml || ''}
      </div>
      ${opts.extraTopHtml || ''}
      ${m.summary ? `<p>${esc(m.summary)}</p>` : ''}
      <section><h4>Checks <span class="pill">${esc(m.status || 'DRAFT')}</span></h4>${checksHtml(m)}
        ${m.traceback ? `<details class="trace"><summary class="small">Traceback</summary><pre>${esc(m.traceback)}</pre></details>` : ''}</section>
      ${m.metrics ? `<section><h4>Print</h4>${statsHtml(m)}</section>` : ''}
      ${m.parts?.length ? `<section><h4>View</h4>${controlsHtml(m.parts.length)}</section>` : ''}
      ${m.parts?.length > 1 ? `<section><h4>Parts (${m.parts.length})</h4>${layersHtml(m.parts)}${partsHtml(m.parts)}</section>` : ''}
      ${simulationHtml(m.simulation)}
      ${hasDownloads ? `<section><h4>Download</h4><div class="downloads">${dl('step', 'STEP', true)}${dl('3mf', '3MF')}${dl('stl', 'STL')}${dl('glb', 'GLB')}</div>
        ${files.step ? '<p class="small" style="margin-top:8px">STEP drags straight into Bambu Studio.</p>' : ''}</section>` : ''}
      ${opts.extraBottomHtml || ''}
    </aside>
  </div>`;
  if (opts.afterRender) opts.afterRender($view);
  if (!files.glb) { document.getElementById('loading').textContent = 'This model failed to build.'; return; }
  const root = $view.querySelector('.model-page');
  const v = new Viewer(document.getElementById('viewer'));
  state.viewer = v;
  exposeViewer(v);
  wireViewer(v, root);
  try {
    const [asm] = await Promise.all([
      files.assembly ? api(fileUrl(files.assembly)).catch(() => null) : Promise.resolve(null),
      v.loadBundle(fileUrl(files.glb), m),
    ]);
    if (state.viewer !== v) return;
    v.parts.forEach((p, i) => { p.info = m.parts[i]?.info || ''; });
    document.getElementById('loading')?.remove();
    if (v.hasElectronics()) { // the point of the electronics layer is seeing inside
      v.setXray(true);
      root.querySelector('[data-hud="xray"]').classList.add('on');
    }
    if (asm) wireAssembly(v, root, asm);
  } catch (err) {
    if (state.viewer !== v) return;
    document.getElementById('loading').textContent = `Couldn't load the model: ${err.message}`;
  }
}

async function viewModel(name) {
  const m = modelsByName().get(name);
  if (!m) { $view.innerHTML = `<div class="empty">No model called <code>${esc(name)}</code>.</div>`; return; }
  const projects = (state.catalog?.projects || []).filter((p) => p.models.includes(name));
  const lc = m.last_change;
  return mountModelViewer(m, {
    fileUrl: (file) => bundleUrl(m, file),
    crumbsHtml: projects.map((p) => `<a href="#/">${esc(p.title)}</a>`).join(' · ') || '<a href="#/models">Models</a>',
    titleHtml: `<h1>${esc(pretty(m.name))}</h1>`,
    subHtml: `<div class="small"><a href="${github(m.path)}" target="_blank" rel="noopener">${esc(m.path)}</a>${lc ? ` · changed ${esc(ago(lc.date))}` : ''}</div>`,
    extraTopHtml: `<div><a class="btn-link" href="${queueAddHref('model', name)}">Add to queue</a></div>`,
    extraBottomHtml: lc ? `<section><h4>Last change</h4><p class="small">${esc(lc.subject)}<br><code>${esc(lc.commit.slice(0, 7))}</code> · ${esc(new Date(lc.date).toLocaleString())}</p></section>` : '',
  });
}

async function viewPreview(slug, seq) {
  let p;
  try {
    p = await api(`/api/previews/${encodeURIComponent(slug)}`);
  } catch (err) {
    if (seq !== routeSeq) return;
    $view.innerHTML = `<div class="empty">No draft preview called <code>${esc(slug)}</code> (${esc(err.message)}). <a href="#/">Back to Projects</a></div>`;
    return;
  }
  if (seq !== routeSeq) return;
  const m = p.meta || {};
  const metaBits = [
    p.branch ? `<code>${esc(p.branch)}</code>` : '',
    prLinkHtml(p.pr),
    p.created_by ? `by ${esc(p.created_by)}` : '',
    p.updated_at ? `updated ${esc(ago(p.updated_at))}` : '',
  ].filter(Boolean);
  return mountModelViewer(m, {
    fileUrl: (file) => previewBundleUrl(p, file),
    crumbsHtml: `<a href="#/">Draft previews</a>${p.project ? ` · <span>${esc(p.project)}</span>` : ''}`,
    titleHtml: `<div class="preview-title-row"><h1>${esc(p.title || pretty(p.slug))}</h1><span class="pill draft">DRAFT</span></div>`,
    subHtml: metaBits.length ? `<div class="small preview-meta-line">${metaBits.join(' · ')}</div>` : '',
    extraTopHtml: `<div class="preview-banner">
      ${p.notes ? `<p class="preview-notes">${esc(p.notes)}</p>` : '<p class="small">Unmerged draft preview uploaded directly to Studio.</p>'}
      <div class="preview-banner-foot">
        <span class="small">${p.expires_at ? `Expires ${esc(new Date(p.expires_at).toLocaleString())}` : 'No expiry'}${p.size_bytes ? ` · ${esc(bytes(p.size_bytes))}` : ''}</span>
        <button type="button" class="ghost danger" id="preview-delete">Delete draft</button>
      </div>
    </div>`,
    afterRender: (root) => {
      const del = root.querySelector('#preview-delete');
      if (del) {
        del.addEventListener('click', async () => {
          del.disabled = true;
          try {
            await api(`/api/previews/${encodeURIComponent(p.slug)}`, { method: 'DELETE' });
            state.previews = state.previews.filter((item) => item.slug !== p.slug);
            location.hash = '#/';
          } catch (err) {
            del.disabled = false;
            alert(`Couldn't delete draft: ${err.message}`);
          }
        });
      }
    },
  });
}

// ---- library ------------------------------------------------------------------

const ICON = { folder: '📁', model: '🧊', image: '🖼️', doc: '📄', video: '🎞️', other: '📦' };
const libUrl = (path) => `/library/${path.split('/').map(encodeURIComponent).join('/')}`;

async function viewLibrary(path) {
  if (!state.info?.library) {
    $view.innerHTML = `<h1>Library</h1><div class="empty">No library share is mounted. On Unraid, map <code>/mnt/user/studio</code> to <code>/library</code>; locally, set <code>STUDIO_LIBRARY</code>.</div>`;
    return;
  }
  let data;
  try { data = await api(`/api/library?path=${encodeURIComponent(path)}`); } catch (err) {
    $view.innerHTML = `<h1>Library</h1><div class="empty">${esc(err.message)}</div>`;
    return;
  }
  const parts = data.path ? data.path.split('/') : [];
  const crumbs = [`<a href="#/library">library</a>`, ...parts.map((p, i) => `/ <a href="#/library/${parts.slice(0, i + 1).map(encodeURIComponent).join('/')}">${esc(p)}</a>`)].join(' ');
  const rows = data.entries.map((e) => {
    const href = e.dir ? `#/library/${e.path.split('/').map(encodeURIComponent).join('/')}` : (e.viewable ? `#/file/${e.path.split('/').map(encodeURIComponent).join('/')}` : libUrl(e.path));
    const ico = e.kind === 'image' ? `<img loading="lazy" src="${libUrl(e.path)}" alt="">` : ICON[e.kind] || ICON.other;
    const acts = e.dir ? '' : `${e.viewable ? `<a href="#/file/${e.path.split('/').map(encodeURIComponent).join('/')}">View</a>` : ''}<a href="${libUrl(e.path)}?download=true">Download</a>`;
    return `<div class="file"><div class="ico">${ico}</div>
      <a class="fname" href="${href}" ${!e.dir && !e.viewable ? 'target="_blank" rel="noopener"' : ''}>${esc(e.name)}</a>
      <span class="fmeta">${e.dir ? '' : bytes(e.size) + ' · '}${new Date(e.mtime * 1000).toLocaleDateString()}</span>
      <div class="acts">${acts}</div></div>`;
  }).join('');
  $view.innerHTML = `<h1>Library</h1>
    <p class="sub">The <code>studio</code> share: photos, downloaded meshes and reference files. Drop files anywhere on this page to upload them here.</p>
    <div class="toolbar"><div class="crumbbar">${crumbs}</div><span class="spacer"></span>
      <button id="mkdir">New folder</button>
      <button class="primary" id="upbtn">Upload…</button><input type="file" id="pick" multiple hidden>
    </div>
    <div id="up-note"></div>
    <div class="files">${rows || '<div class="empty" style="border:0">Empty folder.</div>'}</div>
    <div class="drop" id="drop">Drop to upload to /${esc(data.path)}</div>`;
  document.getElementById('upbtn').addEventListener('click', () => document.getElementById('pick').click());

  const upload = async (files) => {
    if (!files.length) return;
    const note = document.getElementById('up-note');
    note.innerHTML = `<div class="notice">Uploading ${files.length} file${files.length > 1 ? 's' : ''}…</div>`;
    const fd = new FormData();
    for (const f of files) fd.append('files', f, f.name);
    try {
      const r = await api(`/api/library/upload?path=${encodeURIComponent(data.path)}`, { method: 'POST', body: fd });
      note.innerHTML = `<div class="notice">Saved ${r.saved.map((s) => `<code>${esc(s)}</code>`).join(', ')}</div>`;
      setTimeout(() => viewLibrary(path), 600);
    } catch (err) {
      note.innerHTML = `<div class="notice">Upload failed: ${esc(err.message)}</div>`;
    }
  };
  document.getElementById('pick').addEventListener('change', (e) => upload([...e.target.files]));
  document.getElementById('mkdir').addEventListener('click', async () => {
    const name = prompt('Folder name');
    if (!name) return;
    try {
      await api('/api/library/mkdir', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path: data.path, name }) });
      viewLibrary(path);
    } catch (err) { alert(err.message); }
  });
  const drop = document.getElementById('drop');
  let depth = 0;
  $view.ondragenter = (e) => { if ([...e.dataTransfer.types].includes('Files')) { depth++; drop.classList.add('on'); } };
  $view.ondragleave = () => { depth = Math.max(0, depth - 1); if (!depth) drop.classList.remove('on'); };
  $view.ondragover = (e) => e.preventDefault();
  $view.ondrop = (e) => { e.preventDefault(); depth = 0; drop.classList.remove('on'); upload([...e.dataTransfer.files]); };
}

async function viewFile(path) {
  const name = path.split('/').pop();
  const ext = name.includes('.') ? name.slice(name.lastIndexOf('.')) : '';
  const folder = path.split('/').slice(0, -1).map(encodeURIComponent).join('/');
  $view.classList.add('full');
  $view.innerHTML = `<div class="model-page">
    <div class="viewer" id="viewer">${hudHtml()}</div>
    <aside class="side">
      <div><div class="crumbs"><a href="#/library/${folder}">library/${esc(path.split('/').slice(0, -1).join('/'))}</a></div><h1>${esc(name)}</h1></div>
      <section><h4>Measured</h4><div id="measured" class="small">Loading…</div></section>
      <section><h4>View</h4>${controlsHtml(1)}</section>
      <div id="file-parts"></div>
      <section><h4>Download</h4><div class="downloads"><a class="primary" href="${libUrl(path)}?download=true">${esc(ext.slice(1).toUpperCase() || 'File')}</a></div></section>
    </aside></div>`;
  const v = new Viewer(document.getElementById('viewer'));
  state.viewer = v;
  exposeViewer(v);
  try {
    await v.loadFile(libUrl(path), ext);
    document.getElementById('loading')?.remove();
    const st = v.stats();
    document.getElementById('measured').innerHTML = `<dl class="stats">
      <dt>Size</dt><dd>${fmt(st.size.x)} × ${fmt(st.size.y)} × ${fmt(st.size.z)} mm</dd>
      <dt>Mesh</dt><dd>${fmt(st.triangles, 0)} triangles · ${st.parts} bod${st.parts === 1 ? 'y' : 'ies'}</dd></dl>
      <p class="small" style="margin-top:6px">Assumes the file is in millimetres.</p>`;
    if (st.parts > 1) {
      document.getElementById('file-parts').innerHTML = `<section><h4>Parts (${st.parts})</h4>${partsHtml(v.parts.map((p) => ({ name: p.name, colors: [[0.24, 0.72, 0.56]] })))}</section>`;
    }
    wireViewer(v, $view.querySelector('.model-page'));
  } catch (err) {
    document.getElementById('loading').textContent = `Couldn't open this file: ${err.message}`;
  }
}

// ---- build status ---------------------------------------------------------------

function renderBuild() {
  const st = state.status;
  if (!st) return;
  const cat = state.catalog;
  let dot = 'dot', text;
  if (st.running) {
    dot += ' run';
    const p = st.progress || {};
    text = p.total ? `Building ${p.index}/${p.total} · ${pretty(p.current || '')}` : 'Starting build…';
  } else if (st.error) {
    dot += ' err';
    text = st.error;
  } else if (cat?.commit) {
    const failed = st.progress?.failed;
    text = `<code>${esc(cat.commit.slice(0, 7))}</code> · built ${esc(ago(cat.built_at))}${failed ? ` · ${failed} failed` : ''}`;
  } else {
    text = 'Not built yet';
  }
  $build.innerHTML = `<span class="${dot}"></span><span>${st.error && !st.running ? esc(text) : text}</span>`;
}

let pollTimer;
async function pollStatus() {
  clearTimeout(pollTimer);
  try {
    const was = state.status?.running;
    state.status = await api('/api/status');
    if (was && !state.status.running) await loadCatalog(true);
    renderBuild();
    if ($logDialog.open) refreshLog();
  } catch { /* server restarting */ }
  pollTimer = setTimeout(pollStatus, state.status?.running ? 2000 : 20000);
}

async function loadCatalog(rerender) {
  const cat = await api('/api/catalog');
  const stamp = `${cat.commit}|${cat.built_at}`;
  const changed = stamp !== state.catalogStamp;
  state.catalog = cat;
  state.catalogStamp = stamp;
  if (rerender && changed) route();
}

async function loadPreviews() {
  try {
    const res = await api('/api/previews');
    state.previews = Array.isArray(res?.previews) ? res.previews : [];
  } catch {
    state.previews = [];
  }
}

async function refreshLog() {
  const r = await fetch('/api/log');
  const pre = document.getElementById('log-text');
  const atBottom = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 20;
  pre.textContent = (await r.text()) || 'No build has run since the app started.';
  if (atBottom) pre.scrollTop = pre.scrollHeight;
}

$build.addEventListener('click', () => { $logDialog.showModal(); refreshLog(); });
document.getElementById('log-close').addEventListener('click', () => $logDialog.close());
const rebuild = async (force) => {
  await api(`/api/rebuild?force=${force}`, { method: 'POST' });
  pollStatus();
};
document.getElementById('rebuild-btn').addEventListener('click', () => rebuild(false));
document.getElementById('rebuild-force-btn').addEventListener('click', () => rebuild(true));

// ---- live printer SSE ------------------------------------------------------------

let printerSource = null;
let printerRetryTimer = null;
let printerSeq = 0;

function applyPrinterSnapshot(snap) {
  printerSeq++;
  state.printer = snap;
  renderPrinterHeaderPill($printerPill, snap);
  if (state.printerView) state.printerView.update();
}

async function fetchPrinterSnapshot() {
  const seq = printerSeq;
  try {
    const snap = await api('/api/printer');
    if (seq === printerSeq) applyPrinterSnapshot(snap);
  } catch { /* server restarting */ }
}

async function refreshPrinter(triggerPushall = true) {
  if (triggerPushall) {
    const seq = printerSeq;
    const res = await api('/api/printer/refresh', { method: 'POST' });
    if (res?.snapshot && seq === printerSeq) applyPrinterSnapshot(res.snapshot);
  } else {
    await fetchPrinterSnapshot();
  }
}

function connectPrinterEvents() {
  if (printerSource) { printerSource.close(); printerSource = null; }
  clearTimeout(printerRetryTimer);
  if (typeof EventSource === 'undefined') {
    fetchPrinterSnapshot();
    return;
  }
  const es = new EventSource('/api/printer/events');
  printerSource = es;
  es.addEventListener('status', (ev) => {
    try {
      applyPrinterSnapshot(JSON.parse(ev.data));
    } catch { /* ignore malformed event */ }
  });
  es.onerror = () => {
    if (es.readyState === EventSource.CLOSED) {
      printerRetryTimer = setTimeout(connectPrinterEvents, 5000);
    }
  };
}

// ---- router ----------------------------------------------------------------------

function route() {
  const seq = ++routeSeq;
  disposeViewer();
  state.printerView = null;
  $view.classList.remove('full');
  $view.ondragenter = $view.ondragleave = $view.ondragover = $view.ondrop = null;
  const hash = location.hash.slice(1) || '/';
  const [pathPart, query] = hash.split('?');
  const params = new URLSearchParams(query || '');
  const segs = pathPart.split('/').filter(Boolean).map(decodeURIComponent);
  const nav = segs[0] === 'models' || segs[0] === 'm' || segs[0] === 'preview'
    ? 'models'
    : segs[0] === 'library' || segs[0] === 'file'
      ? 'library'
      : ['queue', 'filaments', 'printer'].includes(segs[0])
        ? segs[0]
        : 'projects';
  document.querySelectorAll('[data-nav]').forEach((a) => a.classList.toggle('active', a.dataset.nav === nav));
  window.scrollTo(0, 0);
  if (segs[0] === 'preview' && segs[1]) return viewPreview(segs[1], seq);
  if (segs[0] === 'm' && segs[1]) return viewModel(segs[1]);
  if (segs[0] === 'models') return viewModels(params, seq);
  if (segs[0] === 'queue') {
    return renderQueue($view, params, {
      api,
      pretty,
      catalog: state.catalog,
      thumbUrl: (m) => (m.files?.thumb ? bundleUrl(m, m.files.thumb) : ''),
      fileUrl: libUrl,
      isCurrent: () => seq === routeSeq,
    });
  }
  if (segs[0] === 'filaments') {
    state.printerView = renderFilaments($view, params, () => state.printer);
    return;
  }
  if (segs[0] === 'printer') {
    state.printerView = mountPrinterView($view, {
      getSnapshot: () => state.printer,
      getCatalog: () => state.catalog,
      onRefresh: refreshPrinter,
    });
    if (!state.printer) fetchPrinterSnapshot();
    return;
  }
  if (segs[0] === 'library') return viewLibrary(segs.slice(1).join('/'));
  if (segs[0] === 'file') return viewFile(segs.slice(1).join('/'));
  return viewProjects(seq, params.get('p'));
}

window.addEventListener('hashchange', route);

(async () => {
  try {
    [state.info] = await Promise.all([api('/api/info'), loadCatalog(false), loadPreviews()]);
  } catch (err) {
    $view.innerHTML = `<div class="empty">Can't reach the studio server: ${esc(err.message)}</div>`;
    return;
  }
  const v = state.info.version;
  document.querySelector('.brand').title = `studio ${v}${state.info.commit ? ` (${state.info.commit.slice(0, 7)})` : ''}`;
  route();
  pollStatus();
  connectPrinterEvents();
})();
