// Color wall for the Filaments tab: swatches grouped by material, plus the X2D nozzle pair panel.

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

// Bambu tags store uncolored filament as #000000 with alpha 0, so the hex alone would show black.
// Mirrors `is_clear` in studio/filament_pairing.py.
export function isClear(item) {
  return /\b(clear|transparent)\b/i.test(item.color_name || '')
    && ['', '#000000', '#FFFFFF'].includes(item.color_hex || '');
}

function isTranslucent(item) {
  return /translucent|transparent|clear/i.test(`${item.subtype || ''} ${item.color_name || ''}`);
}

const FINISHES = [
  ['wood', /\bwood\b/i],
  ['metal', /\bmetal(lic)?\b/i],
  ['silk', /\bsilk\b/i],
  ['sparkle', /\b(sparkle|galaxy|glitter)\b/i],
  ['marble', /\bmarble\b/i],
  ['fiber', /\b(cf|gf)\b/i],
];

/** Extra swatch class (with a leading space) that hints at the finish, or '' for plain ones. */
export function finishClass(item) {
  const text = `${item.material || ''} ${item.subtype || ''}`;
  const hit = FINISHES.find(([, re]) => re.test(text));
  return hit ? ` fin-${hit[0]}` : '';
}

/** Class and style attributes that paint an element in a filament's color(s). */
export function swatchAttrs(item, cls) {
  if (isClear(item)) return `class="${cls} clear"`;
  const colors = [...new Set([item.color_hex, ...(item.extra_colors || [])].filter(Boolean))];
  if (!colors.length) return `class="${cls} empty"`;
  const bg = colors.length === 1 ? colors[0] : `linear-gradient(125deg, ${colors.join(', ')})`;
  return `class="${cls}${isTranslucent(item) ? ' translucent' : finishClass(item)}" style="background:${esc(bg)}"`;
}

const inStock = (item) => (item.spools || 0) > 0;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const shortLabel = (item) => [item.brand, item.material, item.subtype].filter(Boolean).join(' ');

const ROLE_FLAG = { part: 'Main', color: '2nd color', support: 'Support' };
const NOZZLE = { main: 'main nozzle', second: '2nd nozzle' };
const slotsOf = (data, item) => data.loaded?.[item.id] || [];

function tileHtml(item, role, slots) {
  const out = !inStock(item);
  const flag = role ? `<span class="fw-role">${ROLE_FLAG[role]}</span>` : '';
  const count = out ? '<span class="fw-count">Out</span>'
    : item.spools > 1 ? `<span class="fw-count">×${item.spools}</span>` : '';
  const where = slots.map((s) => (NOZZLE[s.nozzle] ? `${s.slot} feeds the ${NOZZLE[s.nozzle]}` : s.slot)).join(', ');
  const ams = slots.length ? `<span class="fw-ams" title="${esc(`Loaded: ${where}`)}">${slots.map((s) => esc(s.slot)).join(' · ')}</span>` : '';
  const sub = [item.brand, item.subtype].filter(Boolean).join(' · ');
  return `<button type="button" class="fw-tile${out ? ' out' : ''}${role ? ` is-${role}` : ''}" data-id="${esc(item.id)}"
      title="${esc(`${shortLabel(item)} ${item.color_name} · ${plural(item.spools || 0, 'spool')}`)}">
    <span ${swatchAttrs(item, 'fw-swatch')}>${flag}${ams}${count}</span>
    <span class="fw-name">${esc(item.color_name)}</span>
    <span class="fw-sub">${esc(sub)}</span>
  </button>`;
}

function slotHtml(title, item, extra = '') {
  return `<div class="fw-slot">
    <span ${swatchAttrs(item, 'fw-slot-swatch')}></span>
    <div>
      <div class="fw-slot-title">${title}</div>
      <strong>${esc(item.color_name)}</strong>
      <div class="small">${esc(shortLabel(item))}${extra}</div>
    </div>
  </div>`;
}

/** Which part filament the panel is showing, and the second-nozzle pick for each of its two uses. */
export function currentPair(data, sel) {
  const byId = new Map((data.items || []).map((i) => [i.id, i]));
  const picked = byId.get(sel.part);
  const part = picked || byId.get(data.test_run?.part?.id);
  if (!part) return null;
  const use = (role) => {
    const options = (data.pairings?.[part.id]?.[role] || []).filter((o) => byId.has(o.id));
    const option = options.find((o) => o.id === sel[role]) || options[0] || null;
    return { role, options, option, item: option && byId.get(option.id) };
  };
  return { part, suggested: !picked, color: use('color'), support: use('support'), byId };
}

/** " · loaded in X" when it feeds the nozzle it is needed on, otherwise where it sits instead. */
function slotNote(data, item, nozzle) {
  const slots = slotsOf(data, item);
  const right = slots.find((s) => s.nozzle === nozzle);
  if (right) return ` · <span class="fw-kind">loaded in ${esc(right.slot)}</span>`;
  if (!slots.length) return '';
  const [s] = slots;
  return NOZZLE[s.nozzle]
    ? ` · <span class="fw-moved">in ${esc(s.slot)}, which feeds the ${NOZZLE[s.nozzle]}</span>`
    : ` · loaded in ${esc(s.slot)}`;
}

function useHtml(data, { role, options, option, item }, byId) {
  const title = role === 'color' ? 'Second color' : 'Support interface';
  if (!item) {
    const why = role === 'color' ? 'No other color of this material that suits the 2nd nozzle.'
      : 'Nothing suitable in stock. Design it to print without supports.';
    return `<div class="fw-use" data-role="${role}"><div class="fw-slot-title">${title}</div><p class="fw-none">${why}</p></div>`;
  }
  const kind = option.kind === 'dedicated' ? ' · support filament' : '';
  const alts = options.length > 1
    ? `<div class="fw-alts"><span class="small">Also works:</span>${options.filter((o) => o !== option).map((o) => (
      `<button type="button" data-use="${role}" data-pick="${esc(o.id)}" title="${esc(o.label)}" aria-label="Use ${esc(o.label)}"><span ${swatchAttrs(byId.get(o.id), 'fw-dot')}></span></button>`
    )).join('')}</div>` : '';
  const tip = role === 'color' ? ''
    : `<p class="fw-tip">${esc(option.why)} Use it for the interface only, with top Z distance and interface spacing at 0.</p>`;
  return `<div class="fw-use" data-role="${role}">${slotHtml(title, item, `${kind}${slotNote(data, item, 'second')}`)}${alts}${tip}</div>`;
}

function pairPanelHtml(data, sel) {
  const pair = currentPair(data, sel);
  if (!pair) return '';
  const { part, color, support, byId } = pair;
  const suggestion = data.test_run?.ready_now ? 'Loaded and ready for a test print' : 'Good combo for a test print';
  let second;
  if (!inStock(part)) second = '<p class="fw-none">Out of stock.</p>';
  else if (!data.pairings?.[part.id]) second = '<p class="fw-none">This is a support filament: load it in the 2nd nozzle.</p>';
  else second = `<div class="fw-uses">${useHtml(data, color, byId)}${useHtml(data, support, byId)}</div>`;
  return `<section class="fw-pair" aria-label="Nozzle pairing">
    <div class="fw-pair-head">
      <h2>${pair.suggested ? suggestion : `Print with ${esc(part.color_name)}`}</h2>
      <button type="button" class="ghost" data-edit="${esc(part.id)}">Edit</button>
      ${pair.suggested ? '' : '<button type="button" class="ghost" data-clear-pair>Clear</button>'}
    </div>
    <div class="fw-pair-body">
      <div class="fw-nozzle"><h3>Main nozzle</h3>${slotHtml('Part', part, slotNote(data, part, 'main'))}</div>
      <div class="fw-nozzle fw-second"><h3>2nd nozzle <span class="small">· use it for either</span></h3>${second}</div>
    </div>
  </section>`;
}

export function wallHtml(data, items, sel) {
  const pair = currentPair(data, sel);
  const roles = new Map(pair ? [[pair.support.item, 'support'], [pair.color.item, 'color'], [pair.part, 'part']] : []);
  const order = new Map((data.color_order || []).map((id, n) => [id, n]));
  const groups = new Map();
  for (const item of items) {
    if (!groups.has(item.material)) groups.set(item.material, []);
    groups.get(item.material).push(item);
  }
  const spools = (list) => list.reduce((n, i) => n + (i.spools || 0), 0);
  const sections = [...groups].sort((a, b) => spools(b[1]) - spools(a[1]) || a[0].localeCompare(b[0]))
    .map(([material, list]) => {
      list.sort((a, b) => inStock(b) - inStock(a) || (order.get(a.id) ?? 1e6) - (order.get(b.id) ?? 1e6));
      const tiles = list.map((i) => tileHtml(i, roles.get(i) || '', slotsOf(data, i))).join('');
      return `<section class="fw-group">
        <h2>${esc(material)} <span class="small">${plural(list.length, 'filament')} · ${plural(spools(list), 'spool')}</span></h2>
        <div class="fw-tiles">${tiles}</div>
      </section>`;
    }).join('');
  return pairPanelHtml(data, sel) + sections;
}
