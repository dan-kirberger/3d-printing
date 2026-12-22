// Color wall for the Filaments tab: compact swatches grouped by material, then finish. Picking one opens
// a panel with what to load in the X2D's second nozzle next to it.

import { esc, swatchAttrs } from './swatch.js';

const inStock = (item) => (item.spools || 0) > 0;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const shortLabel = (item) => [item.brand, item.material, item.subtype].filter(Boolean).join(' ');

const NOZZLE = { main: 'main nozzle', second: '2nd nozzle' };
const ROLE = { part: 'Main', color: '2nd color', support: 'Support' };

function tileHtml(item, role, badges) {
  const count = !inStock(item) ? 'Out' : item.spools > 1 ? `×${item.spools}` : '';
  const slots = badges.map((b) => `<span class="fil-slot">${esc(b.where)}</span>`).join('');
  const where = badges.map((b) => (NOZZLE[b.nozzle] ? `${b.where}, feeds the ${NOZZLE[b.nozzle]}` : b.where)).join('; ');
  const tip = [`${shortLabel(item)} ${item.color_name}`, item.badge ? 'not in this list yet' : plural(item.spools || 0, 'spool'),
    where && `loaded in ${where}`].filter(Boolean).join(' · ');
  const cls = `fw-tile${inStock(item) ? '' : ' out'}${badges.length ? ' loaded' : ''}${role ? ` is-${role}` : ''}`;
  const body = `<span ${swatchAttrs(item, 'fw-swatch')}>${role ? `<span class="fw-role">${ROLE[role]}</span>` : ''}${slots ? `<span class="fw-slots">${slots}</span>` : ''}</span>
    <span class="fw-name">${esc(item.color_name)}</span>
    <span class="fw-sub">${[item.badge ? 'Not in list' : esc(item.brand), count].filter(Boolean).join(count === 'Out' ? ' · ' : ' ')}</span>`;
  // A loaded spool with no catalog entry is saved from the Printer tab.
  return item.badge
    ? `<a class="${cls}" href="#/printer" title="${esc(tip)}">${body}</a>`
    : `<button type="button" class="${cls}" data-id="${esc(item.id)}" title="${esc(tip)}">${body}</button>`;
}

/** The picked filament with its second-nozzle options, or null when nothing is picked. */
function currentPair(data, sel) {
  const byId = new Map((data.items || []).map((i) => [i.id, i]));
  const part = byId.get(sel.part);
  if (!part) return null;
  const use = (role) => {
    const options = (data.pairings?.[part.id]?.[role] || []).filter((o) => byId.has(o.id));
    const option = options.find((o) => o.id === sel[role]) || options[0] || null;
    return { role, options, option, item: option && byId.get(option.id) };
  };
  return { part, color: use('color'), support: use('support'), byId };
}

/** " · loaded in X" when it feeds the nozzle it is needed on, otherwise where it sits instead. */
function slotNote(badges, nozzle) {
  const right = badges.find((b) => b.nozzle === nozzle);
  if (right) return ` · <span class="fw-kind">loaded in ${esc(right.where)}</span>`;
  if (!badges.length) return '';
  const [b] = badges;
  return NOZZLE[b.nozzle]
    ? ` · <span class="fw-moved">in ${esc(b.where)}, which feeds the ${NOZZLE[b.nozzle]}</span>`
    : ` · loaded in ${esc(b.where)}`;
}

function pickHtml(title, item, note) {
  return `<div class="fw-pick">
    <span ${swatchAttrs(item, 'fw-pick-swatch')}></span>
    <div>
      <div class="fw-pick-title">${title}</div>
      <strong>${esc(item.color_name)}</strong>
      <div class="small">${esc(shortLabel(item))}${note}</div>
    </div>
  </div>`;
}

function useHtml({ role, options, option, item }, byId, badgesOf) {
  const title = role === 'color' ? '2nd nozzle: second color' : '2nd nozzle: support interface';
  if (!item) {
    const why = role === 'color' ? 'No other color of this material that suits the 2nd nozzle.'
      : 'Nothing suitable in stock. Design it to print without supports.';
    return `<div class="fw-use" data-role="${role}"><div class="fw-pick-title">${title}</div><p class="fw-none">${why}</p></div>`;
  }
  const kind = option.kind === 'dedicated' ? ' · support filament' : '';
  const alts = options.length > 1
    ? `<div class="fw-alts"><span class="small">Also works:</span>${options.filter((o) => o !== option).map((o) => (
      `<button type="button" data-use="${role}" data-pick="${esc(o.id)}" title="${esc(o.label)}" aria-label="Use ${esc(o.label)}"><span ${swatchAttrs(byId.get(o.id), 'fil-dot')}></span></button>`
    )).join('')}</div>` : '';
  return `<div class="fw-use" data-role="${role}"${role === 'support' ? ` title="${esc(option.why)}"` : ''}>${pickHtml(title, item, `${kind}${slotNote(badgesOf(item), 'second')}`)}${alts}</div>`;
}

function pairPanelHtml(data, pair, badgesOf) {
  const { part, color, support, byId } = pair;
  let second;
  if (!inStock(part)) second = '<p class="fw-none">Out of stock.</p>';
  else if (!data.pairings?.[part.id]) second = '<p class="fw-none">This is a support filament: load it in the 2nd nozzle.</p>';
  else second = useHtml(color, byId, badgesOf) + useHtml(support, byId, badgesOf);
  return `<section class="fw-pair" aria-label="Nozzle pairing">
    <div class="fw-uses"><div class="fw-use">${pickHtml('Print with', part, slotNote(badgesOf(part), 'main'))}</div>${second}</div>
    <div class="fw-pair-acts">
      <button type="button" data-edit="${esc(part.id)}">Edit</button>
      <button type="button" class="ghost" data-clear-pair aria-label="Close">✕</button>
    </div>
  </section>`;
}

/** Splits `items` by a text field, ignoring case, into `[label, items]` pairs with the most spools first. */
function groupBy(items, field) {
  const groups = new Map();
  for (const item of items) {
    const label = item[field] || '';
    const key = label.toLowerCase();
    if (!groups.has(key)) groups.set(key, [label, []]);
    groups.get(key)[1].push(item);
  }
  return [...groups.values()].sort((a, b) => spools(b[1]) - spools(a[1]) || a[0].localeCompare(b[0]));
}

const spools = (list) => list.reduce((n, i) => n + (i.badge ? 0 : i.spools || 0), 0);

/** `badgesOf(item)` gives the slots an item is loaded in; `sel` holds the picked ids. */
export function wallHtml(data, items, sel, badgesOf) {
  const pair = currentPair(data, sel);
  const roles = new Map(pair ? [[pair.support.item, 'support'], [pair.color.item, 'color'], [pair.part, 'part']] : []);
  const order = new Map((data.color_order || []).map((id, n) => [id, n]));
  const byColor = (a, b) => inStock(b) - inStock(a) || (order.get(a.id) ?? 1e6) - (order.get(b.id) ?? 1e6);
  const sections = groupBy(items, 'material').map(([material, list]) => {
    const finishes = groupBy(list, 'subtype').map(([finish, members], _, all) => `<div class="fw-finish">
        ${finish || all.length > 1 ? `<h3>${esc(finish || 'No finish set')}</h3>` : ''}
        <div class="fw-tiles">${members.sort(byColor).map((i) => tileHtml(i, roles.get(i) || '', badgesOf(i))).join('')}</div>
      </div>`).join('');
    return `<section class="fw-group">
      <h2>${esc(material)} <span class="small">${plural(list.length, 'filament')} · ${plural(spools(list), 'spool')}</span></h2>
      <div class="fw-finishes">${finishes}</div>
    </section>`;
  }).join('');
  return sections + (pair ? pairPanelHtml(data, pair, badgesOf) : '');
}
