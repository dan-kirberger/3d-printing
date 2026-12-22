// Studio Printer tab + top-bar live status pill (fed by /api/printer/events SSE).

import { esc, finishClass } from './filament-wall.js';

const JOB_LABELS = {
  IDLE: 'Idle',
  PREPARE: 'Preparing',
  RUNNING: 'Printing',
  PAUSE: 'Paused',
  FINISH: 'Finished',
  FAILED: 'Failed',
  OFFLINE: 'Offline',
};

function fmtDuration(minutes) {
  if (minutes == null || Number.isNaN(Number(minutes))) return '–';
  const m = Math.max(0, Math.round(Number(minutes)));
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return rem ? `${h}h ${rem}m` : `${h}h`;
}

function fmtEta(iso) {
  if (!iso) return '–';
  try {
    return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  } catch {
    return '–';
  }
}

function fmtTemp(actual, target) {
  const a = actual != null ? `${Math.round(actual)}°C` : '–';
  if (target != null && target > 0) return `${a} / ${Math.round(target)}°C`;
  return a;
}

function fmtAgo(iso) {
  if (!iso) return '';
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 5) return 'just now';
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  return `${Math.round(s / 3600)}h ago`;
}

function traySwatchStyle(tray) {
  const colors = [];
  if (tray.color_hex) colors.push(tray.color_hex);
  for (const c of tray.extra_colors || []) {
    if (c && !colors.includes(c)) colors.push(c);
  }
  if (!colors.length) return '';
  if (colors.length === 1) return `background:${colors[0]}`;
  return `background:linear-gradient(125deg, ${colors.join(', ')})`;
}

function matchModelForJob(jobName, catalog) {
  if (!jobName || !catalog?.models?.length) return null;
  const norm = jobName.toLowerCase().replace(/[^a-z0-9]+/g, '_');
  let best = null;
  for (const m of catalog.models) {
    const stem = m.name.toLowerCase();
    if (norm === stem || norm.includes(stem)) {
      if (!best || stem.length > best.name.length) best = m;
    }
  }
  return best;
}

function connBadge(snap) {
  if (!snap?.configured) return { cls: 'muted', text: 'Not configured' };
  const st = snap.connection_state;
  if (snap.connected && snap.has_data) return { cls: 'live', text: 'Live' };
  if (snap.connected) return { cls: 'warn', text: 'Waiting for report…' };
  if (st === 'connecting') return { cls: 'warn', text: 'Connecting…' };
  if (st === 'reconnecting') return { cls: 'warn', text: 'Reconnecting…' };
  if (st === 'error') return { cls: 'err', text: 'Connection error' };
  return { cls: 'muted', text: 'Offline' };
}

export function renderPrinterHeaderPill($pill, snap) {
  if (!$pill) return;
  if (!snap || (!snap.configured && !snap.has_data)) {
    $pill.hidden = true;
    return;
  }
  $pill.hidden = false;

  const t = snap.telemetry;
  const job = t?.job;
  let dotCls = 'dot';
  let label = snap.name || 'Printer';
  let tip = `${snap.name || 'Printer'}`;

  if (!snap.connected && !snap.has_data) {
    dotCls += snap.connection_state === 'error' ? ' err' : ' warn';
    label = snap.connection_state === 'connecting' ? 'Printer…' : 'Printer offline';
    tip = snap.error || 'Connecting to printer…';
  } else if (job) {
    const st = job.state || 'IDLE';
    if (st === 'RUNNING' || st === 'PREPARE') {
      dotCls += ' run';
      const pct = job.progress_pct != null ? `${job.progress_pct}%` : (job.stage || 'Printing');
      const rem = job.remaining_min != null ? ` · ${fmtDuration(job.remaining_min)}` : '';
      label = `${pct}${rem}`;
      tip = `${job.name || 'Printing'} · ${job.stage || st}${job.layer != null && job.total_layers ? ` · Layer ${job.layer}/${job.total_layers}` : ''}`;
    } else if (st === 'PAUSE') {
      dotCls += ' warn';
      label = `Paused${job.progress_pct != null ? ` · ${job.progress_pct}%` : ''}`;
      tip = `${job.name || 'Print'} paused (${job.stage || 'Paused'})`;
    } else if (st === 'FAILED') {
      dotCls += ' err';
      label = 'Print failed';
      tip = job.name ? `${job.name} failed` : 'Print failed';
    } else if (st === 'FINISH') {
      label = 'Print done';
      tip = job.name ? `Finished: ${job.name}` : 'Print complete';
    } else {
      dotCls += snap.connected ? '' : ' warn';
      label = snap.connected ? 'Idle' : 'Offline';
      const bed = t?.temperatures?.bed_c;
      if (snap.connected && bed != null && bed >= 45) {
        label = `Idle · ${Math.round(bed)}°C bed`;
      }
      tip = `${snap.name} · ${label}`;
    }
  }

  $pill.title = tip;
  $pill.innerHTML = `<span class="${dotCls}"></span><span>${esc(label)}</span>`;
}

function unconfiguredHtml(name) {
  return `<section class="pr-card pr-setup">
    <h2>Connect ${esc(name || 'your Bambu Lab printer')}</h2>
    <p>Studio connects directly over your LAN using local read-only MQTT (TLS port <code>8883</code>).
      <strong>No LAN-Only Mode needed</strong> — your printer stays connected to Bambu Cloud and Bambu Handy keeps working.</p>
    <ol class="pr-steps">
      <li>On the printer screen, open <b>Settings → Network</b> (or <b>General</b>) to note the <b>IP address</b>, <b>Serial Number</b>, and <b>Access Code</b>.</li>
      <li>Set three environment variables in the Unraid Docker template (or locally):
        <pre>STUDIO_PRINTER_HOST=192.168.1.50
STUDIO_PRINTER_SERIAL=01P00A000000000
STUDIO_PRINTER_ACCESS_CODE=12345678</pre>
      </li>
      <li>Restart Studio — live print progress, dual-nozzle temps, and AMS slot inventory appear here automatically.</li>
    </ol>
  </section>`;
}

function jobCardHtml(job, alerts, catalog) {
  const st = job.state || 'IDLE';
  const stateLabel = JOB_LABELS[st] || st;
  const active = st === 'RUNNING' || st === 'PREPARE' || st === 'PAUSE';
  const pct = job.progress_pct != null ? job.progress_pct : (st === 'FINISH' ? 100 : 0);
  const matched = matchModelForJob(job.name, catalog);
  const stateCls = st === 'RUNNING' || st === 'PREPARE'
    ? 'running'
    : st === 'PAUSE'
      ? 'paused'
      : st === 'FINISH'
        ? 'done'
        : st === 'FAILED'
          ? 'failed'
          : 'idle';

  const alertHtml = (job.print_error || (alerts && alerts.length))
    ? `<div class="pr-alert">
        <strong>Printer alert${alerts.length > 1 ? 's' : ''}:</strong>
        ${job.print_error ? `<code>ERR ${esc(job.print_error)}</code> ` : ''}
        ${alerts.map((a) => `<code>${esc(a.code)}</code>`).join(' ')}
      </div>`
    : '';

  if (st === 'IDLE' && !job.name) {
    return `<section class="pr-card pr-job pr-job-idle">
      <div class="pr-job-head">
        <div>
          <span class="pill pr-state idle">${esc(stateLabel)}</span>
          <h2 class="pr-job-title">Ready for next print</h2>
        </div>
      </div>
      ${alertHtml}
    </section>`;
  }

  const layerStr = job.layer != null && job.total_layers
    ? `${job.layer} / ${job.total_layers}`
    : (job.layer != null ? String(job.layer) : '–');
  const speedStr = job.speed_profile
    ? `${job.speed_profile}${job.speed_pct ? ` (${job.speed_pct}%)` : ''}`
    : (job.speed_pct ? `${job.speed_pct}%` : '–');

  return `<section class="pr-card pr-job">
    <div class="pr-job-head">
      <div class="pr-job-meta">
        <div class="pr-job-pills">
          <span class="pill pr-state ${stateCls}">${esc(stateLabel)}</span>
          ${job.stage && job.stage !== stateLabel ? `<span class="pr-stage">${esc(job.stage)}</span>` : ''}
        </div>
        <h2 class="pr-job-title">${esc(job.name || 'Current print')}</h2>
        ${matched ? `<a class="pr-model-link" href="#/m/${encodeURIComponent(matched.name)}">View 3D model: ${esc(matched.name.replace(/_/g, ' '))} →</a>` : ''}
      </div>
      <div class="pr-pct" aria-label="Print progress">${pct}%</div>
    </div>

    <div class="pr-progress-track" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
      <div class="pr-progress-fill ${stateCls}" style="width:${pct}%"></div>
    </div>

    <div class="pr-job-stats">
      <div class="pr-stat">
        <span class="pr-stat-k">Layers</span>
        <strong class="pr-stat-v">${esc(layerStr)}</strong>
      </div>
      <div class="pr-stat">
        <span class="pr-stat-k">Remaining</span>
        <strong class="pr-stat-v">${active ? esc(fmtDuration(job.remaining_min)) : '–'}</strong>
      </div>
      <div class="pr-stat">
        <span class="pr-stat-k">ETA</span>
        <strong class="pr-stat-v">${active ? esc(fmtEta(job.eta)) : '–'}</strong>
      </div>
      <div class="pr-stat">
        <span class="pr-stat-k">Speed</span>
        <strong class="pr-stat-v">${esc(speedStr)}</strong>
      </div>
    </div>
    ${alertHtml}
  </section>`;
}

function tempTileHtml(title, actual, target, maxC, badge = '') {
  const heating = target != null && target > 0;
  const ratio = actual != null ? Math.max(0, Math.min(100, Math.round((actual / maxC) * 100))) : 0;
  return `<div class="pr-temp-tile${heating ? ' hot' : ''}">
    <div class="pr-temp-head">
      <span class="pr-temp-name">${esc(title)}</span>
      ${badge ? `<span class="pr-temp-badge">${esc(badge)}</span>` : ''}
    </div>
    <div class="pr-temp-val">${esc(fmtTemp(actual, target))}</div>
    <div class="pr-temp-bar"><div class="pr-temp-fill" style="width:${ratio}%"></div></div>
  </div>`;
}

function tempsCardHtml(temps, fans) {
  const tiles = [];
  for (const ext of temps.extruders || []) {
    const label = ext.label === 'Nozzle' ? 'Nozzle' : `${ext.label} Nozzle`;
    const parts = [];
    if (ext.active && (temps.extruders || []).length > 1) parts.push('Active');
    if (ext.diameter_mm) parts.push(`${ext.diameter_mm} mm`);
    tiles.push(tempTileHtml(label, ext.temp_c, ext.target_c, 300, parts.join(' · ')));
  }
  if (temps.bed_c != null || temps.bed_target_c != null) {
    tiles.push(tempTileHtml('Heatbed', temps.bed_c, temps.bed_target_c, 120));
  }
  if (temps.chamber_c != null || temps.chamber_target_c != null) {
    tiles.push(tempTileHtml('Chamber', temps.chamber_c, temps.chamber_target_c, 70));
  }

  const fanChips = [
    fans.part_pct != null ? `Part fan ${fans.part_pct}%` : '',
    fans.aux_pct != null ? `Aux fan ${fans.aux_pct}%` : '',
    fans.chamber_pct != null ? `Chamber fan ${fans.chamber_pct}%` : '',
  ].filter(Boolean);

  return `<section class="pr-card">
    <div class="pr-sec-head">
      <h3>Temperatures &amp; Fans</h3>
      ${fanChips.length ? `<div class="pr-fans">${fanChips.map((f) => `<span class="pr-fan-chip">${esc(f)}</span>`).join('')}</div>` : ''}
    </div>
    <div class="pr-temps">${tiles.join('') || '<p class="small">No temperature data yet.</p>'}</div>
  </section>`;
}

function trayCardHtml(tray, unitIdx, trayIdx) {
  if (tray.empty) {
    return `<article class="pr-slot empty">
      <div class="pr-slot-head">
        <span class="pr-slot-label">${esc(tray.label)}</span>
        <span class="small">Empty</span>
      </div>
      <div class="pr-slot-empty-body">No spool loaded</div>
    </article>`;
  }

  const sw = traySwatchStyle(tray);
  const sheen = tray.translucent ? ' translucent' : finishClass(tray);
  const activeText = tray.active
    ? (tray.active_nozzle === 'left'
      ? 'Left nozzle'
      : tray.active_nozzle === 'right'
        ? 'Right nozzle'
        : 'Loaded')
    : '';
  const cm = tray.catalog_match;
  const title = cm?.color_name || tray.sub_brand || tray.material || 'Unknown';
  const tags = [
    tray.material ? `<span class="fil-tag tag-mat">${esc(tray.material)}</span>` : '',
    tray.subtype ? `<span class="fil-tag tag-sub">${esc(tray.subtype)}</span>` : '',
    tray.is_bambu ? '<span class="fil-tag">RFID</span>' : '',
  ].filter(Boolean).join('');

  const remainHtml = tray.remain != null
    ? `<div class="pr-remain">
        <div class="pr-remain-row"><span>Remaining</span><strong>${tray.remain}%</strong></div>
        <div class="pr-remain-track"><div class="pr-remain-fill" style="width:${tray.remain}%"></div></div>
      </div>`
    : '<div class="pr-remain-na">Remaining level n/a (non-RFID)</div>';

  const catalogHtml = cm
    ? `<a class="pr-cat-match" href="#/filaments?q=${encodeURIComponent(cm.color_name)}" title="Matched in Studio Filaments (${esc(cm.match)})">
        In Filaments: ${esc(cm.brand ? `${cm.brand} · ${cm.color_name}` : cm.color_name)}
      </a>`
    : `<button type="button" class="pr-save-fil" data-save-unit="${unitIdx}" data-save-tray="${trayIdx}">+ Save to Filaments</button>`;

  return `<article class="pr-slot${tray.active ? ' active' : ''}">
    <div class="pr-slot-swatch${sw ? '' : ' empty'}${sheen}"${sw ? ` style="${sw}"` : ''}>
      <span class="pr-slot-badge">${esc(tray.label)}</span>
      ${activeText ? `<span class="pr-active-badge">● ${esc(activeText)}</span>` : ''}
    </div>
    <div class="pr-slot-body">
      <div class="pr-slot-title-row">
        <h4>${esc(title)}</h4>
        ${tray.color_hex ? `<code class="fil-hex">${esc(tray.color_hex)}</code>` : ''}
      </div>
      <div class="fil-tags">${tags}</div>
      ${remainHtml}
    </div>
    <div class="pr-slot-foot">
      ${catalogHtml}
    </div>
  </article>`;
}

const NOZZLE_LABEL = { main: 'Feeds main nozzle (left)', second: 'Feeds 2nd nozzle (right)' };

function amsSectionHtml(ams) {
  const units = ams?.units || [];
  const ext = ams?.external || [];
  const loadedExt = ext.filter((t) => !t.empty);

  if (!units.length && !ext.length) {
    return `<section class="pr-card">
      <h3>AMS Inventory</h3>
      <p class="small">No AMS units reported by the printer yet.</p>
    </section>`;
  }

  const unitCards = units.map((u, uIdx) => {
    const humCls = u.humidity_label === 'Dry' ? 'ok' : (u.humidity_label === 'Wet' ? 'err' : 'warn');
    const humParts = [];
    if (u.humidity_pct != null) humParts.push(`${u.humidity_pct}% RH`);
    if (u.humidity_index != null) humParts.push(`Level ${u.humidity_index}/5`);
    if (u.humidity_label) humParts.push(u.humidity_label);

    const pills = [
      u.nozzle ? `<span class="pill pr-feeds">${NOZZLE_LABEL[u.nozzle]}</span>` : '',
      humParts.length ? `<span class="pill pr-hum ${humCls}">${esc(humParts.join(' · '))}</span>` : '',
      u.temp_c != null ? `<span class="pill">${esc(u.temp_c)}°C</span>` : '',
      u.dry_time_min ? `<span class="pill pr-drying">Drying · ${esc(fmtDuration(u.dry_time_min))}</span>` : '',
    ].filter(Boolean).join(' ');

    const loadedCount = (u.trays || []).filter((t) => !t.empty).length;
    const slotsClass = (u.trays || []).length === 1 ? 'pr-slots single' : 'pr-slots';

    return `<section class="pr-card pr-ams">
      <div class="pr-sec-head">
        <div>
          <h3>${esc(u.name)} <span class="small">· ${loadedCount}/${(u.trays || []).length} loaded</span></h3>
        </div>
        <div class="pr-ams-pills">${pills}</div>
      </div>
      <div class="${slotsClass}">
        ${(u.trays || []).map((tray, tIdx) => trayCardHtml(tray, uIdx, tIdx)).join('')}
      </div>
    </section>`;
  }).join('');

  const extHtml = loadedExt.length
    ? `<section class="pr-card pr-ams">
        <div class="pr-sec-head"><h3>External Spool${loadedExt.length > 1 ? 's' : ''}</h3></div>
        <div class="pr-slots">${loadedExt.map((t, idx) => trayCardHtml(t, -1, idx)).join('')}</div>
      </section>`
    : (ext.length ? `<p class="small pr-ext-empty">External spool holder: empty</p>` : '');

  return `${unitCards}${extHtml}`;
}

export function mountPrinterView($view, { getSnapshot, getCatalog, onRefresh }) {
  let notice = '';
  const root = document.createElement('div');
  root.className = 'pr-root';
  $view.innerHTML = '';
  $view.appendChild(root);

  function draw() {
    const snap = getSnapshot();
    const catalog = getCatalog();
    const badge = connBadge(snap);
    const t = snap?.telemetry;
    const subParts = [
      snap?.last_message_at ? `Updated ${fmtAgo(snap.last_message_at)}` : '',
      t?.wifi_signal ? `Wi-Fi ${t.wifi_signal}` : '',
    ].filter(Boolean).join(' · ');

    let body = '';
    if (!snap || (!snap.configured && !snap.has_data)) {
      body = unconfiguredHtml(snap?.name);
    } else if (!snap.has_data || !t) {
      body = `<section class="pr-card pr-waiting">
        <h2>${esc(badge.text)}</h2>
        <p class="small">${snap.error ? esc(snap.error) : 'Waiting for the first MQTT telemetry report from the printer…'}</p>
      </section>`;
    } else {
      body = `
        ${jobCardHtml(t.job, t.alerts, catalog)}
        ${tempsCardHtml(t.temperatures, t.fans)}
        <h2 class="pr-section-h">AMS &amp; Loaded Filaments</h2>
        ${amsSectionHtml(t.ams)}
      `;
    }

    root.innerHTML = `
      <div class="fil-head">
        <div>
          <div class="pr-title-row">
            <h1>${esc(snap?.name || 'Printer')}</h1>
            <span class="pill pr-conn ${badge.cls}"><span class="pr-conn-dot"></span>${esc(badge.text)}</span>
          </div>
          <p class="sub">${esc(subParts || 'Live local MQTT telemetry (read-only)')}</p>
        </div>
        ${snap?.configured ? `<div class="fil-head-acts">
          <button type="button" id="pr-refresh-btn">Refresh</button>
        </div>` : ''}
      </div>
      ${notice ? `<div class="notice">${esc(notice)}</div>` : ''}
      ${body}
    `;
  }

  root.addEventListener('click', async (e) => {
    const refBtn = e.target.closest('#pr-refresh-btn');
    if (refBtn) {
      refBtn.disabled = true;
      refBtn.textContent = 'Refreshing…';
      try {
        await onRefresh();
        notice = '';
      } catch (err) {
        notice = `Refresh failed: ${err.message}`;
      }
      draw();
      return;
    }

    const saveBtn = e.target.closest('[data-save-unit]');
    if (saveBtn) {
      const snap = getSnapshot();
      const uIdx = Number(saveBtn.dataset.saveUnit);
      const tIdx = Number(saveBtn.dataset.saveTray);
      const ams = snap?.telemetry?.ams;
      const tray = uIdx === -1
        ? (ams?.external || []).filter((t) => !t.empty)[tIdx]
        : ams?.units?.[uIdx]?.trays?.[tIdx];
      if (!tray || tray.empty) return;

      saveBtn.disabled = true;
      saveBtn.textContent = 'Saving…';
      const payload = {
        brand: tray.is_bambu ? 'Bambu Lab' : '',
        material: tray.material || 'PLA',
        subtype: tray.subtype || '',
        color_name: tray.sub_brand || tray.color_hex || tray.material || 'Loaded spool',
        color_hex: tray.color_hex || '',
        extra_colors: tray.extra_colors || [],
        spools: 1,
        location: tray.label ? `AMS ${tray.label}` : '',
        rfid_uids: tray.rfid_uid ? [tray.rfid_uid] : [],
        notes: 'Added from live AMS slot',
      };
      try {
        const r = await fetch('/api/filaments', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (!r.ok) {
          let msg = `${r.status} ${r.statusText}`;
          try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
          throw new Error(msg);
        }
        notice = `Saved ${tray.label} (${payload.material}) to Filaments.`;
        await onRefresh(false);
      } catch (err) {
        notice = `Couldn't save filament: ${err.message}`;
      }
      draw();
    }
  });

  draw();
  return { update: draw };
}
