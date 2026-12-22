// Filament swatch helpers shared by the Filaments and Printer tabs.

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
  ['matte', /\bmatte\b/i],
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
