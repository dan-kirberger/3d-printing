// Studio Queue tab: an ordered list of things to print next, as a reminder. Nothing here talks to the printer.

import { esc, swatchAttrs } from './swatch.js';

const NOZZLE = { main: 'Main', second: '2nd nozzle' };
const json = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const filName = (f) => [f.color_name, f.material, f.subtype].filter(Boolean).join(' ');

/** Link that opens the queue with the add form filled in for a project or model. */
export const queueAddHref = (kind, id) => `#/queue?add=${encodeURIComponent(`${kind}:${id}`)}`;

/**
 * Draws the tab. `ctx` has `api(path, opts)`, `catalog` (models and projects), `thumbUrl(model)`,
 * `fileUrl(libraryPath)`, `pretty(name)` and `isCurrent()`, which turns false once another view has taken over the page.
 */
export async function renderQueue($view, params, ctx) {
  const { api, pretty } = ctx;
  $view.innerHTML = '<h1>Print queue</h1><div class="empty">Loading…</div>';

  let items;
  let files;
  let filaments = { items: [] };
  try {
    [{ items, files }, filaments] = await Promise.all([
      api('/api/queue'),
      api('/api/filaments').catch(() => filaments), // the queue still works without swatches
    ]);
  } catch (err) {
    if (ctx.isCurrent()) $view.innerHTML = `<h1>Print queue</h1><div class="empty">Couldn't load the queue: ${esc(err.message)}</div>`;
    return;
  }
  if (!ctx.isCurrent()) return;

  const models = new Map((ctx.catalog?.models || []).map((m) => [m.name, m]));
  const projects = new Map((ctx.catalog?.projects || []).map((p) => [p.id, p]));
  const byId = new Map(filaments.items.map((f) => [f.id, f]));

  /** Name, link and thumbnail of what a job points at, or null if it's gone (renamed or deleted). */
  function target(ref) {
    if (ref?.kind === 'model' && models.has(ref.id)) {
      return { name: pretty(ref.id), href: `#/m/${encodeURIComponent(ref.id)}`, thumb: ctx.thumbUrl(models.get(ref.id)) };
    }
    if (ref?.kind === 'project' && projects.has(ref.id)) {
      const p = projects.get(ref.id);
      const thumb = p.models.map((n) => models.get(n)).filter(Boolean).map(ctx.thumbUrl).find(Boolean);
      return { name: p.title, href: `#/?p=${encodeURIComponent(p.id)}`, thumb };
    }
    return null;
  }

  // ---- list ----

  function filamentHtml({ id, nozzle }) {
    const f = byId.get(id);
    const slots = (filaments.loaded?.[id] || []).map((l) => l.slot).join(', ');
    return `<span class="q-fil">
      <span ${swatchAttrs(f || {}, 'fil-dot')}></span>${f ? esc(filName(f)) : 'Deleted filament'}
      ${nozzle === 'second' ? `<span class="q-tag">${NOZZLE.second}</span>` : ''}
      ${slots ? `<span class="q-tag q-loaded" title="In the printer now">Loaded · ${esc(slots)}</span>` : ''}
    </span>`;
  }

  function fileHtml(path) {
    if (!path) return '';
    const f = files.find((x) => x.path === path);
    const name = path.split('/').pop();
    if (!f) return `<span class="q-file">${esc(name)} <span class="q-tag">File not found</span></span>`;
    return `<span class="q-file"><a class="q-link" href="${ctx.fileUrl(path)}?download=true" title="Download, then open in Bambu Studio">${esc(name)}</a>
      ${f.settings ? '<span class="q-tag q-loaded" title="Saved from Bambu Studio, so it opens with its print settings">Settings included</span>' : ''}</span>`;
  }

  function rowHtml(job) {
    const t = target(job.ref);
    const color = byId.get(job.filaments[0]?.id); // stands in for a missing picture
    const kind = job.ref?.kind === 'project' ? 'Project' : 'Model';
    const link = t && t.name !== job.title ? `<a class="q-link" href="${t.href}">${kind}: ${esc(t.name)}</a>` : '';
    return `<li class="q-row" data-id="${esc(job.id)}">
      <button type="button" class="q-grip ghost" aria-label="Move ${esc(job.title)}: drag, or use the up and down arrow keys" title="Drag to reorder">⠿</button>
      ${t?.thumb ? `<a class="q-thumb" href="${t.href}" tabindex="-1" aria-hidden="true"><img loading="lazy" draggable="false" src="${esc(t.thumb)}" alt=""></a>` : (color ? `<span ${swatchAttrs(color, 'fw-swatch q-thumb')}></span>` : '<span></span>')}
      <div class="q-body">
        <h3>${t ? `<a href="${t.href}">${esc(job.title)}</a>` : esc(job.title)}</h3>
        ${link}
        ${fileHtml(job.file)}
        ${job.note ? `<p class="q-note">${esc(job.note)}</p>` : ''}
        ${job.filaments.length ? `<div class="q-fils">${job.filaments.map(filamentHtml).join('')}</div>` : ''}
      </div>
      <div class="q-acts">
        <button type="button" class="ghost" data-act="edit" aria-label="Edit ${esc(job.title)}">Edit</button>
        <button type="button" class="ghost danger" data-act="remove" aria-label="Remove ${esc(job.title)}">Remove</button>
      </div>
    </li>`;
  }

  $view.innerHTML = `<div class="q-page">
    <div class="q-head"><h1>Print queue</h1><button type="button" class="primary" id="q-add">+ Add</button></div>
    <ol class="q-list" id="q-list"></ol>
    <div id="q-toast" role="status"></div>
    <dialog id="q-dialog" class="fil-dialog"></dialog>
  </div>`;
  const list = $view.querySelector('#q-list');
  const toastBox = $view.querySelector('#q-toast');
  const dialog = $view.querySelector('#q-dialog');

  function draw() {
    list.innerHTML = items.map(rowHtml).join('')
      || '<li class="empty">Nothing queued. Add something here, or press <b>Add to queue</b> on a project or model.</li>';
  }

  let toastTimer;
  function toast(text, undo) {
    clearTimeout(toastTimer);
    toastBox.innerHTML = `<div class="q-toast"><span>${esc(text)}</span>${undo ? '<button type="button">Undo</button>' : ''}</div>`;
    toastBox.querySelector('button')?.addEventListener('click', () => { toastBox.innerHTML = ''; undo(); });
    toastTimer = setTimeout(() => { toastBox.innerHTML = ''; }, 8000);
  }

  /** Run a change on the server, then show the list as the server has it, also when the change failed. */
  async function change(run) {
    try {
      await run();
    } catch (err) {
      toast(`That didn't save: ${err.message}`);
    }
    try {
      ({ items, files } = await api('/api/queue'));
    } catch { /* keep showing what we have */ }
    draw();
  }

  async function remove(job) {
    const index = items.indexOf(job);
    await change(async () => {
      await api(`/api/queue/${job.id}`, { method: 'DELETE' });
      toast(`Removed ${job.title}`, () => change(() => api('/api/queue', json('POST', { ...job, index }))));
    });
  }

  list.addEventListener('click', (e) => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    const job = act && items.find((i) => i.id === e.target.closest('.q-row').dataset.id);
    if (!job) return;
    if (act === 'edit') openDialog(job);
    else remove(job);
  });

  // ---- reorder ----
  // Neighbours move around the row, never the row itself: taking an element out of the page mid-drag
  // would drop its focus and its pointer.

  const moveUp = (row) => row.previousElementSibling && list.insertBefore(row.previousElementSibling, row.nextElementSibling);
  const moveDown = (row) => row.nextElementSibling && list.insertBefore(row.nextElementSibling, row);

  let saving = Promise.resolve(); // one at a time, so quick moves can't land out of order
  function saveOrder() {
    const ids = [...list.querySelectorAll('.q-row')].map((r) => r.dataset.id);
    if (ids.join() === items.map((i) => i.id).join()) return;
    items = ids.map((id) => items.find((i) => i.id === id));
    saving = saving.then(() => api('/api/queue/order', json('PUT', { ids }))).catch((err) => change(() => { throw err; }));
  }

  list.addEventListener('keydown', (e) => {
    if (!e.target.closest('.q-grip') || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    (e.key === 'ArrowUp' ? moveUp : moveDown)(e.target.closest('.q-row'));
    saveOrder();
  });

  list.addEventListener('pointerdown', (e) => {
    const row = e.target.closest('.q-grip') && e.button === 0 && e.target.closest('.q-row');
    if (!row) return;
    const grabbedAt = e.clientY - row.getBoundingClientRect().top;
    const middle = (el) => { const r = el.getBoundingClientRect(); return r.top + r.height / 2; };
    row.classList.add('dragging');

    const onMove = (ev) => {
      if (ev.pointerId !== e.pointerId) return;
      const y = ev.clientY;
      if (y < 90) window.scrollBy(0, -14);
      if (y > window.innerHeight - 60) window.scrollBy(0, 14);
      while (row.previousElementSibling && y < middle(row.previousElementSibling)) moveUp(row);
      while (row.nextElementSibling && y > middle(row.nextElementSibling)) moveDown(row);
      row.style.transform = '';
      row.style.transform = `translateY(${y - grabbedAt - row.getBoundingClientRect().top}px)`;
    };
    const onEnd = (ev) => {
      if (ev.pointerId !== e.pointerId) return;
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onEnd);
      window.removeEventListener('pointercancel', onEnd);
      row.classList.remove('dragging');
      row.style.transform = '';
      saveOrder();
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onEnd);
    window.addEventListener('pointercancel', onEnd);
  });

  // ---- add / edit ----

  function paletteHtml(picked) {
    const rank = new Map((filaments.color_order || []).map((id, n) => [id, n]));
    const groups = new Map();
    for (const f of filaments.items) {
      if (f.spools <= 0 && !picked.some((p) => p.id === f.id)) continue;
      groups.set(f.material, [...(groups.get(f.material) || []), f]);
    }
    return [...groups].map(([material, fs]) => `<div class="q-pal-group"><span class="small">${esc(material)}</span><div class="q-pal">${
      fs.sort((a, b) => (rank.get(a.id) ?? 1e6) - (rank.get(b.id) ?? 1e6)).map((f) => {
        const on = picked.some((p) => p.id === f.id);
        const name = [f.brand, filName(f)].filter(Boolean).join(' ');
        return `<button type="button" data-fil="${esc(f.id)}" aria-pressed="${on}" aria-label="${esc(name)}" title="${esc(name)}"><span ${swatchAttrs(f, 'fw-swatch')}></span></button>`;
      }).join('')}</div></div>`).join('');
  }

  function fileOptions(chosen) {
    const option = (path, label) => `<option value="${esc(path)}"${path === chosen ? ' selected' : ''}>${esc(label)}</option>`;
    const folders = new Map();
    for (const f of files) folders.set(f.folder, [...(folders.get(f.folder) || []), f]);
    return (chosen && !files.some((f) => f.path === chosen) ? option(chosen, `${chosen} (not found)`) : '')
      + [...folders].map(([folder, fs]) => `<optgroup label="${esc(folder === '.' ? 'prints' : folder)}">${
        fs.map((f) => option(f.path, f.name + (f.settings ? ' (settings included)' : ''))).join('')}</optgroup>`).join('');
  }

  function openDialog(job, presetRef = null) {
    const ref = job?.ref || presetRef;
    const refValue = ref ? `${ref.kind}:${ref.id}` : '';
    const parseRef = (v) => (v ? { kind: v.slice(0, v.indexOf(':')), id: v.slice(v.indexOf(':') + 1) } : null);
    const nameOf = (v) => target(parseRef(v))?.name || '';
    let picked = (job?.filaments || []).map((f) => ({ ...f }));

    const option = (value, label) => `<option value="${esc(value)}"${value === refValue ? ' selected' : ''}>${esc(label)}</option>`;
    const gone = ref && !target(ref) ? option(refValue, `${ref.id} (no longer in the catalog)`) : '';
    dialog.innerHTML = `<form method="dialog">
      <div class="dialog-head"><strong>${job ? 'Edit print' : 'Add to queue'}</strong><span class="spacer"></span>
        <button type="button" class="ghost" data-close aria-label="Close">✕</button></div>
      <div class="fil-form-body">
        <label>Project or model
          <select id="q-ref" class="fil-select"><option value="">None</option>${gone}
            <optgroup label="Projects">${[...projects.values()].map((p) => option(`project:${p.id}`, p.title)).join('')}</optgroup>
            <optgroup label="Models">${[...models.keys()].sort().map((n) => option(`model:${n}`, pretty(n))).join('')}</optgroup>
          </select></label>
        <label>Name <input type="text" id="q-title" maxlength="200" required value="${esc(job?.title || nameOf(refValue))}" placeholder="What to print"></label>
        ${files.length || job?.file ? `<label>Print file
          <select id="q-file" class="fil-select"><option value="">None</option>${fileOptions(job?.file)}</select></label>` : ''}
        <label>Note <textarea id="q-note" rows="3" maxlength="2000" placeholder="Anything to remember">${esc(job?.note || '')}</textarea></label>
        <div class="q-pick"><span class="q-pick-h">Filament</span>
          <div id="q-picked"></div>
          <div id="q-palette"></div>
        </div>
        <div class="fil-err" id="q-err" role="alert" hidden></div>
      </div>
      <div class="fil-dialog-foot"><button type="button" data-close>Cancel</button><button type="submit" class="primary">${job ? 'Save' : 'Add'}</button></div>
    </form>`;

    const $ref = dialog.querySelector('#q-ref');
    const $title = dialog.querySelector('#q-title');
    let autoName = nameOf(refValue);
    $ref.addEventListener('change', () => { // follow the link until the name has been typed over
      const name = nameOf($ref.value);
      if (!$title.value.trim() || $title.value === autoName) $title.value = name;
      autoName = name;
    });

    const drawPicked = () => {
      dialog.querySelector('#q-picked').innerHTML = picked.map((p, i) => {
        const name = byId.has(p.id) ? filName(byId.get(p.id)) : 'Deleted filament';
        return `<div class="q-picked-row"><span ${swatchAttrs(byId.get(p.id) || {}, 'fil-dot')}></span><span class="q-picked-name">${esc(name)}</span>
          <div class="seg" role="group" aria-label="Nozzle for ${esc(name)}">${Object.entries(NOZZLE).map(([k, label]) => (
          `<button type="button" data-i="${i}" data-nozzle="${k}" aria-pressed="${p.nozzle === k}" class="${p.nozzle === k ? 'on' : ''}">${label}</button>`)).join('')}</div>
          <button type="button" class="ghost" data-drop="${i}" aria-label="Remove ${esc(name)}">✕</button></div>`;
      }).join('') || `<p class="small">${filaments.items.length ? 'Tap the colors you have in mind.' : 'Add filaments in the Filaments tab to pick colors here.'}</p>`;
    };
    const $palette = dialog.querySelector('#q-palette');
    $palette.innerHTML = paletteHtml(picked);
    const drawFilaments = () => {
      drawPicked();
      $palette.querySelectorAll('[data-fil]').forEach((b) => b.setAttribute('aria-pressed', picked.some((p) => p.id === b.dataset.fil)));
    };
    drawFilaments();

    dialog.querySelector('.q-pick').addEventListener('click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      const { fil, nozzle, drop, i } = b.dataset;
      if (nozzle) picked[+i].nozzle = nozzle;
      else if (drop) picked.splice(+drop, 1);
      else if (picked.some((p) => p.id === fil)) picked = picked.filter((p) => p.id !== fil);
      // the second color picked is usually for the second nozzle; anything else starts on the main one
      else picked.push({ id: fil, nozzle: picked.length === 1 && picked[0].nozzle === 'main' ? 'second' : 'main' });
      drawFilaments();
      if (nozzle) dialog.querySelector(`[data-i="${i}"][data-nozzle="${nozzle}"]`).focus();
    });

    dialog.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => dialog.close()));
    dialog.querySelector('form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const save = dialog.querySelector('[type=submit]');
      const err = dialog.querySelector('#q-err');
      const body = { title: $title.value.trim(), ref: parseRef($ref.value), file: dialog.querySelector('#q-file')?.value || '', note: dialog.querySelector('#q-note').value.trim(), filaments: picked };
      if (!body.title) { $title.value = ''; $title.reportValidity(); return; }
      save.disabled = true;
      try {
        await (job ? api(`/api/queue/${job.id}`, json('PUT', body)) : api('/api/queue', json('POST', body)));
        dialog.close();
        await change(() => {});
      } catch (ex) {
        err.textContent = `That didn't save: ${ex.message}`;
        err.hidden = false;
        save.disabled = false;
      }
    });
    dialog.showModal();
    (ref && !job ? dialog.querySelector('#q-note') : $title).focus();
  }

  $view.querySelector('#q-add').addEventListener('click', () => openDialog(null));
  draw();

  const add = (params.get('add') || '').match(/^(project|model):(.+)$/);
  if (add) {
    history.replaceState(null, '', '#/queue'); // so a reload doesn't open the form again
    openDialog(null, { kind: add[1], id: add[2] });
  }
}
