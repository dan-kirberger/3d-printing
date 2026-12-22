// Studio Filaments tab: brand / material / color catalog + BambuMan/Bambuddy CSV importer.

import { wallHtml } from './filament-wall.js';
import { esc, isClear, swatchAttrs } from './swatch.js';

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { msg = (await r.json()).detail || msg; } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json();
}

function normalizeHexInput(raw) {
  const s = String(raw || '').trim();
  if (!s) return '';
  const m = s.match(/^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/);
  if (!m) return null;
  let d = m[1].toUpperCase();
  if (d.length === 3) d = d.split('').map((c) => c + c).join('');
  if (d.length === 8) d = d.slice(0, 6);
  return `#${d}`;
}

/**
 * Spools in the printer right now, in slot order: `slots` maps catalog ids to badges, and `unlisted` holds
 * stand-in items for loaded spools with no match in the catalog, so a loaded color never goes missing.
 */
function loadedNow(snap) {
  const slots = new Map();
  const unlisted = [];
  const ams = snap?.connected ? snap.telemetry?.ams : null;
  const trays = [
    ...(ams?.units || []).flatMap((u) => u.trays.map((tray) => (
      { tray, nozzle: u.nozzle, where: u.trays.length === 1 ? u.name : `AMS ${tray.label}` }
    ))),
    ...(ams?.external || []).map((tray) => ({ tray, nozzle: tray.nozzle, where: tray.label })),
  ].filter(({ tray }) => !tray.empty);
  trays.forEach(({ tray, nozzle, where }, order) => {
    const badge = { where, nozzle, order };
    const id = tray.catalog_match?.id;
    if (id) {
      slots.set(id, [...(slots.get(id) || []), badge]);
    } else {
      unlisted.push({
        badge,
        brand: '',
        material: tray.material,
        subtype: tray.subtype,
        color_name: tray.alpha === 0 ? 'Clear' : tray.sub_brand || tray.material,
        color_hex: tray.color_hex,
        extra_colors: tray.extra_colors,
        spools: 1,
      });
    }
  });
  return { slots, unlisted, count: trays.length };
}

function badgesHtml(badges) {
  return badges.length ? `<div class="fil-slots">${badges.map((b) => (
    `<span class="fil-slot">${esc(b.where)}${b.nozzle === 'second' ? ' · 2nd nozzle' : ''}</span>`
  )).join('')}</div>` : '';
}

function unlistedCardHtml(item) {
  return `<article class="fil-card fil-loaded">
    <div ${swatchAttrs(item, 'fil-swatch')}>${badgesHtml([item.badge])}</div>
    <div class="fil-body">
      <div class="fil-title-row">
        <h3>${esc(item.color_name)}</h3>
        ${item.color_hex && !isClear(item) ? `<code class="fil-hex">${esc(item.color_hex)}</code>` : ''}
      </div>
      <div class="fil-tags"><span class="fil-tag tag-mat">${esc(item.material)}</span></div>
      <div class="fil-meta">Loaded, but it doesn't match a filament in this list. <a href="#/printer">Save it from the Printer tab</a></div>
    </div>
  </article>`;
}

function cardHtml(item, support, badges) {
  const out = (item.spools || 0) <= 0;
  const hexLabel = isClear(item) ? '' : [item.color_hex, ...(item.extra_colors || [])].filter(Boolean).join(' · ');
  const tags = [
    item.brand ? `<span class="fil-tag tag-brand">${esc(item.brand)}</span>` : '',
    `<span class="fil-tag tag-mat">${esc(item.material)}</span>`,
    item.subtype ? `<span class="fil-tag tag-sub">${esc(item.subtype)}</span>` : '',
  ].filter(Boolean).join('');
  const metaParts = [
    item.location ? `📍 ${esc(item.location)}` : '',
    item.material_number ? `<code>${esc(item.material_number)}</code>` : '',
    item.rfid_uids?.length ? `RFID ×${item.rfid_uids.length}` : '',
  ].filter(Boolean).join(' · ');
  const countText = out
    ? '<span class="pill fil-out-pill" title="Out of stock">Out</span>'
    : `<strong>${item.spools}</strong> spool${item.spools === 1 ? '' : 's'}`;

  return `<article class="fil-card${out ? ' fil-out' : ''}${badges.length ? ' fil-loaded' : ''}" data-id="${esc(item.id)}">
    <div ${swatchAttrs(item, 'fil-swatch')}>${badgesHtml(badges)}</div>
    <div class="fil-body">
      <div class="fil-title-row">
        <h3>${esc(item.color_name)}</h3>
        ${hexLabel ? `<code class="fil-hex">${esc(hexLabel)}</code>` : ''}
      </div>
      <div class="fil-tags">${tags}</div>
      ${metaParts ? `<div class="fil-meta">${metaParts}</div>` : ''}
      ${item.notes ? `<p class="fil-notes">${esc(item.notes)}</p>` : ''}
      ${support ? `<div class="fil-meta fil-support" title="Best support interface to load in the 2nd nozzle"><span ${swatchAttrs(support, 'fil-dot')}></span>Support interface: ${esc([support.color_name, support.material].join(' '))}</div>` : ''}
    </div>
    <div class="fil-foot">
      <div class="fil-stepper" aria-label="Spool count">
        <button type="button" class="fil-step" data-step="-1" ${out ? 'disabled' : ''} title="Remove 1 spool">−</button>
        <span class="fil-count">${countText}</span>
        <button type="button" class="fil-step" data-step="1" title="Add 1 spool">+</button>
      </div>
      <div class="fil-acts">
        <button type="button" class="ghost" data-act="edit">Edit</button>
        <button type="button" class="ghost danger" data-act="delete" title="Delete filament">Delete</button>
      </div>
    </div>
  </article>`;
}

function datalistOptions(values) {
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b))
    .map((v) => `<option value="${esc(v)}"></option>`).join('');
}

// Whether the extra filters are open is remembered per device. Storage can be blocked, so it's best effort.
const MORE_KEY = 'studio.filaments.moreFilters';
function savedMore() {
  try { return localStorage.getItem(MORE_KEY) === '1'; } catch { return false; }
}
function saveMore(open) {
  try { localStorage.setItem(MORE_KEY, open ? '1' : '0'); } catch { /* not remembered */ }
}

/** Draws the tab and returns `{ update }`, to call whenever the live printer snapshot changes. */
export function renderFilaments($view, params, getPrinter) {
  const view = { update() {} }; // replaced once the inventory has loaded
  mount($view, params, getPrinter, view);
  return view;
}

async function mount($view, params, getPrinter, view) {
  $view.innerHTML = '<h1>Filaments</h1><div class="empty">Loading filament inventory…</div>';

  let data;
  try {
    data = await api('/api/filaments');
  } catch (err) {
    $view.innerHTML = `<h1>Filaments</h1><div class="empty">Couldn't load filaments: ${esc(err.message)}</div>`;
    return;
  }

  const filter = {
    q: params.get('q') || '',
    material: params.get('m') || 'all',
    brand: params.get('b') || 'all',
    finish: params.get('f') || 'all',
    stock: ['all', 'out'].includes(params.get('s')) ? params.get('s') : 'in',
    loaded: params.get('l') === '1',
    view: params.get('v') === 'cards' ? 'cards' : 'wall',
  };

  const moreCount = () => [filter.finish !== 'all', filter.brand !== 'all', filter.stock !== 'in'].filter(Boolean).length;
  let moreOpen = savedMore() || moreCount() > 0;
  const pairSel = { part: '', color: '', support: '' }; // color wall: picked filament and its 2nd nozzle picks
  let loaded = loadedNow(getPrinter());
  const state = { data, notice: '', pendingCsv: '', pendingPreview: null };

  const reload = async (notice = '') => {
    state.data = await api('/api/filaments');
    state.notice = notice;
    drawPage();
  };

  function summaryText() {
    const inStock = (state.data.items || []).filter((i) => (i.spools || 0) > 0);
    const spools = inStock.reduce((acc, i) => acc + i.spools, 0);
    return `${inStock.length} filament${inStock.length === 1 ? '' : 's'} · ${spools} spool${spools === 1 ? '' : 's'}`;
  }

  const badgesOf = (item) => (item.badge ? [item.badge] : loaded.slots.get(item.id) || []);

  /** Matching filaments, with the loaded ones first in slot order. */
  function filteredItems(stock = filter.stock) {
    const q = filter.q.trim().toLowerCase();
    const slotOrder = (item) => badgesOf(item)[0]?.order ?? Infinity;
    return [...(state.data.items || []), ...loaded.unlisted].filter((item) => {
      if (filter.material !== 'all' && item.material.toLowerCase() !== filter.material.toLowerCase()) return false;
      if (filter.brand !== 'all' && item.brand.toLowerCase() !== filter.brand.toLowerCase()) return false;
      if (filter.finish !== 'all' && (item.subtype || '').toLowerCase() !== filter.finish.toLowerCase()) return false;
      const isLoaded = badgesOf(item).length > 0;
      if (filter.loaded && !isLoaded) return false;
      if (stock === 'in' && (item.spools || 0) <= 0 && !isLoaded) return false; // loaded, so not really out
      if (stock === 'out' && (item.spools || 0) > 0) return false;
      if (q) {
        const hay = `${item.brand} ${item.material} ${item.subtype} ${item.color_name} ${item.color_hex} ${item.location || ''} ${item.material_number || ''} ${item.notes || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    }).sort((a, b) => {
      const [x, y] = [slotOrder(a), slotOrder(b)];
      return x === y ? 0 : x - y;
    });
  }

  function syncUrl() {
    const sp = new URLSearchParams();
    if (filter.q) sp.set('q', filter.q);
    if (filter.material !== 'all') sp.set('m', filter.material);
    if (filter.brand !== 'all') sp.set('b', filter.brand);
    if (filter.finish !== 'all') sp.set('f', filter.finish);
    if (filter.stock !== 'in') sp.set('s', filter.stock);
    if (filter.loaded) sp.set('l', '1');
    if (filter.view !== 'wall') sp.set('v', filter.view);
    const qs = sp.toString();
    history.replaceState(null, '', `#/filaments${qs ? `?${qs}` : ''}`);
  }

  /** Offer only the finishes the chosen material comes in, dropping a choice that no longer applies. */
  function drawFinishOptions() {
    const sel = $view.querySelector('#fil-finish');
    const mat = filter.material.toLowerCase();
    const finishes = (state.data.facets?.subtypes || []).filter((s) => (state.data.items || []).some((i) => (
      i.subtype === s && (mat === 'all' || i.material.toLowerCase() === mat)
    )));
    const chosen = finishes.find((s) => s.toLowerCase() === filter.finish.toLowerCase());
    filter.finish = chosen || 'all';
    sel.innerHTML = `<option value="all">All finishes</option>${finishes.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('')}`;
    sel.value = filter.finish;
    sel.hidden = !finishes.length;
  }

  function drawGridOnly() {
    const list = filteredItems();
    const grid = $view.querySelector('#fil-grid');
    if (!grid) return;
    const wall = filter.view === 'wall';
    grid.className = wall ? 'fil-wall' : 'fil-grid';
    if (!(state.data.items || []).length) {
      grid.innerHTML = `<div class="empty fil-empty">No filaments yet. Click <b>Add filament</b> or <b>Import CSV</b> (or drop a BambuMan CSV anywhere on this page).</div>`;
    } else if (!list.length) {
      const why = filter.loaded && !loaded.count
        ? 'The printer isn\'t reporting any loaded spools. It may be off or offline.'
        : 'No filaments match your filter.'; // the line below says if out-of-stock ones do
      grid.innerHTML = `<div class="empty fil-empty">${why}</div>`;
    } else {
      const byId = new Map(state.data.items.map((i) => [i.id, i]));
      grid.innerHTML = wall ? wallHtml(state.data, list, pairSel, badgesOf) : list.map((i) => (i.badge
        ? unlistedCardHtml(i)
        : cardHtml(i, byId.get(state.data.pairings?.[i.id]?.support?.[0]?.id), badgesOf(i)))).join('');
    }
    const hidden = filter.stock === 'in' ? filteredItems('all').length - list.length : 0;
    $view.querySelector('#fil-hidden').innerHTML = hidden
      ? `${hidden} out of stock hidden <button type="button" class="ghost" id="fil-show-out">Show</button>` : '';
    const n = moreCount();
    $view.querySelector('#fil-more-btn').textContent = n ? `Filters · ${n}` : 'Filters';
    const sub = $view.querySelector('#fil-sub');
    if (sub) sub.textContent = summaryText();
    syncUrl();
  }

  function drawPage() {
    const items = state.data.items || [];
    const facets = state.data.facets || { brands: [], materials: [], locations: [] };
    const sug = state.data.suggestions || { brands: [], materials: [], subtypes: [] };

    if (filter.material !== 'all' && !facets.materials.some((m) => m.toLowerCase() === filter.material.toLowerCase())) {
      filter.material = 'all';
    }
    if (filter.brand !== 'all' && !facets.brands.some((b) => b.toLowerCase() === filter.brand.toLowerCase())) {
      filter.brand = 'all';
    }

    const matButtons = ['all', ...facets.materials].map((m) => {
      const on = m.toLowerCase() === filter.material.toLowerCase() ? 'on' : '';
      return `<button type="button" data-mat="${esc(m)}" class="${on}">${m === 'all' ? 'All' : esc(m)}</button>`;
    }).join('');

    const brandSelect = facets.brands.length > 1
      ? `<select id="fil-brand" class="fil-select" aria-label="Filter by brand">
          <option value="all">All brands</option>
          ${facets.brands.map((b) => `<option value="${esc(b)}"${b.toLowerCase() === filter.brand.toLowerCase() ? ' selected' : ''}>${esc(b)}</option>`).join('')}
        </select>`
      : '';

    const stockButtons = [['in', 'In stock'], ['out', 'Out of stock'], ['all', 'Both']].map(([k, lbl]) => (
      `<button type="button" data-stock="${k}" class="${filter.stock === k ? 'on' : ''}">${lbl}</button>`
    )).join('');

    const viewButtons = [['wall', 'Colors'], ['cards', 'Details']].map(([k, lbl]) => (
      `<button type="button" data-view="${k}" class="${filter.view === k ? 'on' : ''}">${lbl}</button>`
    )).join('');

    $view.innerHTML = `
      <div class="fil-title">
        <h1>Filaments</h1>
        <span class="sub" id="fil-sub">${esc(summaryText())}</span>
      </div>

      <div class="toolbar fil-toolbar">
        <div class="seg" id="fil-view" aria-label="View">${viewButtons}</div>
        <input type="search" id="fil-q" placeholder="Search color, brand, material, notes…" value="${esc(filter.q)}">
        ${facets.materials.length > 1 ? `<div class="seg" id="fil-mat" aria-label="Material filter">${matButtons}</div>` : ''}
        <button type="button" class="fil-toggle" id="fil-loaded" aria-pressed="${filter.loaded}" title="Only what's in the printer now">Loaded</button>
        <button type="button" class="fil-toggle" id="fil-more-btn" aria-expanded="${moreOpen}" aria-controls="fil-more">Filters</button>
      </div>
      <div class="toolbar" id="fil-more"${moreOpen ? '' : ' hidden'}>
        <select id="fil-finish" class="fil-select" aria-label="Filter by finish"></select>
        ${brandSelect}
        <div class="seg" id="fil-stock" aria-label="Stock filter">${stockButtons}</div>
      </div>

      <div class="fil-grid" id="fil-grid"></div>
      <p class="small fil-hidden" id="fil-hidden"></p>
      <div class="fil-acts-row">
        <button type="button" id="fil-add-btn">+ Add filament</button>
        <button type="button" id="fil-import-btn">Import CSV</button>
        ${items.length ? '<a class="btn-link" href="/api/filaments/export.csv" download="filaments.csv">Export CSV</a>' : ''}
      </div>
      ${state.notice ? `<div class="fil-toast" id="fil-notice" role="status">${esc(state.notice)}</div>` : ''}
      <div class="drop" id="fil-drop">Drop CSV to preview filament import</div>

      <datalist id="dl-brands">${datalistOptions([...sug.brands, ...facets.brands])}</datalist>
      <datalist id="dl-materials">${datalistOptions([...sug.materials, ...facets.materials])}</datalist>
      <datalist id="dl-subtypes">${datalistOptions([...sug.subtypes, ...(facets.subtypes || [])])}</datalist>
      <datalist id="dl-locations">${datalistOptions(facets.locations)}</datalist>

      <dialog id="fil-edit-dialog" class="fil-dialog">
        <form id="fil-edit-form" method="dialog">
          <div class="dialog-head">
            <strong id="fil-edit-title">Add filament</strong>
            <span class="spacer"></span>
            <button type="button" class="ghost" id="fil-edit-close" aria-label="Close">✕</button>
          </div>
          <div class="fil-form-body">
            <input type="hidden" id="fe-id">
            <div class="fil-form-grid">
              <label>Brand
                <input type="text" id="fe-brand" list="dl-brands" placeholder="Bambu Lab">
              </label>
              <label>Material *
                <input type="text" id="fe-material" list="dl-materials" placeholder="PLA, PETG, TPU…" required>
              </label>
              <label>Subtype / Finish
                <input type="text" id="fe-subtype" list="dl-subtypes" placeholder="Basic, Matte, Silk, Translucent…">
              </label>
              <label>Color name *
                <input type="text" id="fe-color-name" placeholder="Charcoal, Jade White…" required>
              </label>
              <label>Color hex
                <div class="fil-color-pick">
                  <input type="color" id="fe-color-picker" value="#31b48a" aria-label="Pick color">
                  <input type="text" id="fe-color-hex" placeholder="#2B2B2B">
                </div>
              </label>
              <label>Spools
                <input type="number" id="fe-spools" min="0" max="999" value="1">
              </label>
              <label>Location
                <input type="text" id="fe-location" list="dl-locations" placeholder="AMS, Dry box, Shelf…">
              </label>
              <label>Extra colors (multi-color)
                <input type="text" id="fe-extra-colors" placeholder="#FF00AA, #00CCFF">
              </label>
            </div>
            <label class="fil-full">Notes
              <input type="text" id="fe-notes" placeholder="Optional notes (e.g. refill spool, nozzle temp, finish)">
            </label>
            <div class="fil-err" id="fe-err" hidden></div>
          </div>
          <div class="fil-dialog-foot">
            <button type="button" id="fe-cancel">Cancel</button>
            <button type="submit" class="primary" id="fe-save">Save</button>
          </div>
        </form>
      </dialog>

      <dialog id="fil-import-dialog" class="fil-dialog wide">
        <div class="dialog-head">
          <strong>Import filaments from CSV</strong>
          <span class="spacer"></span>
          <button type="button" class="ghost" id="fi-close" aria-label="Close">✕</button>
        </div>
        <div class="fil-form-body">
          <p class="small" style="margin:0 0 10px">
            Works with <b>BambuMan</b> ("No backend" CSV export), <b>Bambuddy</b>, or any spreadsheet with
            <code>brand, material, subtype, color_name, rgba</code> (or <code>color_hex</code>). Re-scanning the same RFID tag never adds a spool; it only fills in missing details.
          </p>
          <div class="fil-import-tools">
            <button type="button" id="fi-pick-btn">Choose CSV file…</button>
            <input type="file" id="fi-file" accept=".csv,text/csv,text/plain" hidden>
            <button type="button" id="fi-preview-btn">Preview pasted CSV</button>
          </div>
          <textarea id="fi-text" rows="5" placeholder="brand,material,subtype,color_name,rgba&#10;Bambu Lab,PLA,Matte,Charcoal,2B2B2BFF"></textarea>
          <div class="fil-err" id="fi-err" hidden></div>
          <div id="fi-preview"></div>
        </div>
        <div class="fil-dialog-foot">
          <button type="button" id="fi-cancel">Cancel</button>
          <button type="button" class="primary" id="fi-commit" disabled>Import</button>
        </div>
      </dialog>
    `;

    drawFinishOptions();
    drawGridOnly();
    wireEvents();
  }

  function openEditDialog(item = null) {
    const dlg = $view.querySelector('#fil-edit-dialog');
    const errEl = $view.querySelector('#fe-err');
    errEl.hidden = true;
    errEl.textContent = '';

    $view.querySelector('#fil-edit-title').textContent = item ? 'Edit filament' : 'Add filament';
    $view.querySelector('#fe-id').value = item?.id || '';
    $view.querySelector('#fe-brand').value = item?.brand || '';
    $view.querySelector('#fe-material').value = item?.material || '';
    $view.querySelector('#fe-subtype').value = item?.subtype || '';
    $view.querySelector('#fe-color-name').value = item?.color_name || '';
    $view.querySelector('#fe-color-hex').value = item?.color_hex || '';
    $view.querySelector('#fe-color-picker').value = item?.color_hex || '#31b48a';
    $view.querySelector('#fe-spools').value = item ? String(item.spools ?? 1) : '1';
    $view.querySelector('#fe-location').value = item?.location || '';
    $view.querySelector('#fe-extra-colors').value = (item?.extra_colors || []).join(', ');
    $view.querySelector('#fe-notes').value = item?.notes || '';

    dlg.showModal();
    $view.querySelector('#fe-brand').focus();
  }

  function renderImportPreview(res) {
    const box = $view.querySelector('#fi-preview');
    const commitBtn = $view.querySelector('#fi-commit');
    if (!res) {
      box.innerHTML = '';
      commitBtn.disabled = true;
      commitBtn.textContent = 'Import';
      return;
    }
    const actionable = (res.added || 0) + (res.merged || 0) + (res.updated || 0);
    const pills = [
      res.added ? `<span class="pill sim-PASS">+${res.added} new</span>` : '',
      res.merged ? `<span class="pill in_progress">+${res.merged} merged</span>` : '',
      res.updated ? `<span class="pill sim-WARN">${res.updated} updated</span>` : '',
      res.skipped ? `<span class="pill">${res.skipped} skipped</span>` : '',
    ].filter(Boolean).join(' ');

    const warns = (res.warnings || []).length
      ? `<ul class="checks" style="margin:8px 0">${res.warnings.map((w) => `<li class="warn">${esc(w)}</li>`).join('')}</ul>`
      : '';

    const rows = (res.preview || []).slice(0, 100).map((r) => {
      const sw = r.color_hex ? `<span class="fi-sw" style="background:${r.color_hex}"></span>` : '<span class="fi-sw"></span>';
      const badgeCls = r.action === 'add' ? 'sim-PASS' : r.action === 'merge' ? 'in_progress' : r.action === 'update' ? 'sim-WARN' : '';
      return `<tr>
        <td>${sw} ${esc(r.color_name)}</td>
        <td>${esc(r.brand || '—')}</td>
        <td>${esc([r.material, r.subtype].filter(Boolean).join(' '))}</td>
        <td><span class="pill ${badgeCls}">${esc(r.action)}</span> <span class="small">${esc(r.reason)}</span></td>
      </tr>`;
    }).join('');

    box.innerHTML = `
      <div class="fi-summary">${pills || '<span class="small">No rows found.</span>'}</div>
      ${warns}
      ${rows ? `<div class="fi-table-wrap"><table class="fi-table"><thead><tr><th>Color</th><th>Brand</th><th>Material</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div>` : ''}
    `;

    commitBtn.disabled = actionable === 0;
    commitBtn.textContent = actionable ? `Import ${actionable} change${actionable === 1 ? '' : 's'}` : 'Nothing new to import';
  }

  async function runPreview(csvText) {
    const errEl = $view.querySelector('#fi-err');
    errEl.hidden = true;
    state.pendingCsv = csvText;
    state.pendingPreview = null;
    if (!csvText.trim()) {
      renderImportPreview(null);
      return;
    }
    try {
      const res = await api('/api/filaments/import?dry_run=true', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ csv: csvText, dry_run: true }),
      });
      state.pendingPreview = res;
      renderImportPreview(res);
    } catch (err) {
      renderImportPreview(null);
      errEl.textContent = err.message;
      errEl.hidden = false;
    }
  }

  function openImportDialog(initialCsv = '') {
    const dlg = $view.querySelector('#fil-import-dialog');
    const ta = $view.querySelector('#fi-text');
    const errEl = $view.querySelector('#fi-err');
    errEl.hidden = true;
    ta.value = initialCsv;
    renderImportPreview(null);
    dlg.showModal();
    if (initialCsv) runPreview(initialCsv);
  }

  function wireEvents() {
    $view.querySelector('#fil-add-btn').addEventListener('click', () => openEditDialog(null));
    $view.querySelector('#fil-import-btn').addEventListener('click', () => openImportDialog(''));

    $view.querySelector('#fil-q').addEventListener('input', (e) => {
      filter.q = e.target.value;
      drawGridOnly();
    });

    $view.querySelector('#fil-mat')?.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-mat]');
      if (!b) return;
      filter.material = b.dataset.mat;
      $view.querySelectorAll('#fil-mat button').forEach((x) => x.classList.toggle('on', x === b));
      drawFinishOptions();
      drawGridOnly();
    });

    $view.querySelector('#fil-finish').addEventListener('change', (e) => {
      filter.finish = e.target.value;
      drawGridOnly();
    });

    $view.querySelector('#fil-brand')?.addEventListener('change', (e) => {
      filter.brand = e.target.value;
      drawGridOnly();
    });

    const setStock = (stock) => {
      filter.stock = stock;
      $view.querySelectorAll('#fil-stock button').forEach((x) => x.classList.toggle('on', x.dataset.stock === stock));
      drawGridOnly();
    };
    $view.querySelector('#fil-stock').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-stock]');
      if (b) setStock(b.dataset.stock);
    });
    $view.querySelector('#fil-hidden').addEventListener('click', (e) => {
      if (e.target.closest('#fil-show-out')) setStock('all');
    });

    $view.querySelector('#fil-loaded').addEventListener('click', (e) => {
      filter.loaded = !filter.loaded;
      e.currentTarget.setAttribute('aria-pressed', filter.loaded);
      drawGridOnly();
    });

    $view.querySelector('#fil-more-btn').addEventListener('click', (e) => {
      moreOpen = !moreOpen;
      saveMore(moreOpen);
      e.currentTarget.setAttribute('aria-expanded', moreOpen);
      $view.querySelector('#fil-more').hidden = !moreOpen;
    });

    $view.querySelector('#fil-view').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-view]');
      if (!b) return;
      filter.view = b.dataset.view;
      $view.querySelectorAll('#fil-view button').forEach((x) => x.classList.toggle('on', x === b));
      drawGridOnly();
    });

    // Color wall: pick a filament to see its nozzle pairing, swap the second color or support, or edit
    $view.querySelector('#fil-grid').addEventListener('click', (e) => {
      const b = e.target.closest('button.fw-tile, [data-pick], [data-edit], [data-clear-pair]');
      if (!b) return;
      if (b.dataset.edit) {
        openEditDialog(state.data.items.find((i) => i.id === b.dataset.edit));
        return;
      }
      const was = pairSel.part;
      if (b.dataset.pick) {
        pairSel[b.dataset.use] = b.dataset.pick;
      } else {
        const id = b.dataset.id || '';
        Object.assign(pairSel, { part: id === was ? '' : id, color: '', support: '' });
      }
      drawGridOnly();
      // The redraw drops keyboard focus
      const tile = $view.querySelector(`.fw-tile[data-id="${CSS.escape(pairSel.part || was)}"]`);
      tile?.focus({ preventScroll: true });
      if (pairSel.part && !b.dataset.pick) tile?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });

    // Card actions: +/- spools, Edit, Delete
    $view.querySelector('#fil-grid').addEventListener('click', async (e) => {
      const card = e.target.closest('.fil-card[data-id]');
      if (!card) return;
      const item = (state.data.items || []).find((i) => i.id === card.dataset.id);
      if (!item) return;

      const stepBtn = e.target.closest('button[data-step]');
      if (stepBtn) {
        const delta = Number(stepBtn.dataset.step);
        const next = Math.max(0, Math.min(999, (item.spools || 0) + delta));
        if (next === item.spools) return;
        stepBtn.disabled = true;
        try {
          await api(`/api/filaments/${encodeURIComponent(item.id)}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ spools: next }),
          });
          await reload('');
        } catch (err) {
          stepBtn.disabled = false;
          state.notice = `Update failed: ${err.message}`;
          drawPage();
        }
        return;
      }

      const actBtn = e.target.closest('button[data-act]');
      if (!actBtn) return;
      if (actBtn.dataset.act === 'edit') {
        openEditDialog(item);
      } else if (actBtn.dataset.act === 'delete') {
        const label = [item.brand, item.material, item.subtype, item.color_name].filter(Boolean).join(' ');
        if (!confirm(`Delete "${label}" from filament inventory?`)) return;
        try {
          await api(`/api/filaments/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
          await reload(`Removed ${label}.`);
        } catch (err) {
          state.notice = `Delete failed: ${err.message}`;
          drawPage();
        }
      }
    });

    // Add / Edit dialog wiring
    const editDlg = $view.querySelector('#fil-edit-dialog');
    const picker = $view.querySelector('#fe-color-picker');
    const hexInput = $view.querySelector('#fe-color-hex');
    picker.addEventListener('input', () => { hexInput.value = picker.value.toUpperCase(); });
    hexInput.addEventListener('input', () => {
      const norm = normalizeHexInput(hexInput.value);
      if (norm) picker.value = norm;
    });
    $view.querySelector('#fil-edit-close').addEventListener('click', () => editDlg.close());
    $view.querySelector('#fe-cancel').addEventListener('click', () => editDlg.close());

    $view.querySelector('#fil-edit-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errEl = $view.querySelector('#fe-err');
      errEl.hidden = true;
      const id = $view.querySelector('#fe-id').value;
      const payload = {
        brand: $view.querySelector('#fe-brand').value,
        material: $view.querySelector('#fe-material').value,
        subtype: $view.querySelector('#fe-subtype').value,
        color_name: $view.querySelector('#fe-color-name').value,
        color_hex: $view.querySelector('#fe-color-hex').value,
        extra_colors: $view.querySelector('#fe-extra-colors').value,
        spools: Number($view.querySelector('#fe-spools').value || 0),
        location: $view.querySelector('#fe-location').value,
        notes: $view.querySelector('#fe-notes').value,
      };
      try {
        if (id) {
          await api(`/api/filaments/${encodeURIComponent(id)}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
        } else {
          await api('/api/filaments', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
        }
        editDlg.close();
        await reload(id ? `Updated ${payload.color_name}.` : `Added ${payload.color_name}.`);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.hidden = false;
      }
    });

    // CSV Import dialog wiring
    const impDlg = $view.querySelector('#fil-import-dialog');
    $view.querySelector('#fi-close').addEventListener('click', () => impDlg.close());
    $view.querySelector('#fi-cancel').addEventListener('click', () => impDlg.close());
    $view.querySelector('#fi-pick-btn').addEventListener('click', () => $view.querySelector('#fi-file').click());
    $view.querySelector('#fi-file').addEventListener('change', async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      const text = await f.text();
      $view.querySelector('#fi-text').value = text;
      e.target.value = '';
      await runPreview(text);
    });
    $view.querySelector('#fi-preview-btn').addEventListener('click', () => {
      runPreview($view.querySelector('#fi-text').value);
    });
    $view.querySelector('#fi-commit').addEventListener('click', async () => {
      const errEl = $view.querySelector('#fi-err');
      errEl.hidden = true;
      const csvText = $view.querySelector('#fi-text').value;
      try {
        const res = await api('/api/filaments/import', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ csv: csvText, dry_run: false }),
        });
        impDlg.close();
        const parts = [
          res.added ? `${res.added} added` : '',
          res.merged ? `${res.merged} merged` : '',
          res.updated ? `${res.updated} updated` : '',
          res.skipped ? `${res.skipped} skipped` : '',
        ].filter(Boolean);
        await reload(`CSV import complete: ${parts.join(', ') || 'no changes'}.`);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.hidden = false;
      }
    });

    // Drag-and-drop CSV anywhere on the Filaments page
    const drop = $view.querySelector('#fil-drop');
    let depth = 0;
    $view.ondragenter = (e) => { if ([...e.dataTransfer.types].includes('Files')) { depth++; drop.classList.add('on'); } };
    $view.ondragleave = () => { depth = Math.max(0, depth - 1); if (!depth) drop.classList.remove('on'); };
    $view.ondragover = (e) => e.preventDefault();
    $view.ondrop = async (e) => {
      e.preventDefault();
      depth = 0;
      drop.classList.remove('on');
      const file = [...e.dataTransfer.files].find((f) => f.name.toLowerCase().endsWith('.csv') || f.type.includes('csv') || f.type.includes('text')) || e.dataTransfer.files[0];
      if (!file) return;
      openImportDialog(await file.text());
    };
  }

  drawPage();

  // Status events arrive every second or so during a print; redraw only when a spool changes.
  view.update = () => {
    const next = loadedNow(getPrinter());
    if (JSON.stringify([...next.slots, next.unlisted]) === JSON.stringify([...loaded.slots, loaded.unlisted])) return;
    loaded = next;
    drawGridOnly();
    // The server ranks pairings by what is loaded, so fetch those again too.
    api('/api/filaments').then((fresh) => { state.data = fresh; drawGridOnly(); }).catch(() => {});
  };
  view.update();
}
