// The People's Case: relationship graph on company pages (docs/SPEC.md, "Relationship Graph").
// Draws only links that an official record states, and each one says which record. Never a line because two names
// look alike: "possibly the same" pages are left out. People are never nodes. nat.js passes the loaded pages and helpers.
(function () {
  'use strict';
  const CAP = 8, MORE = 25;
  const GROUPS = {                 // chip label, column (0 owners, 2 tied to the company, 3 run by the opened company)
    own: ['Parents and owners', 0], ctl: ['Controls its mines (MSHA)', 0], sec: ['Reports its mines to the SEC', 0],
    op: ['Runs its mines (MSHA)', 2], fam: ['Same corporate family', 2], sam: ['Name it as their parent (SAM.gov)', 2],
    mine: ['Mines', 2], fac: ['Facilities (EPA toxic releases)', 2], past: ['Mines it controlled before', 2],
  };
  const pl = (H, x, one, many) => `${H.n(x)} ${x === 1 ? one : many}`;

  // parts: the joined records of one company (or one family file); fams: its corporate family files.
  // -> { center, nodes: [{ id, g, name, sub, tone, key, url, link, text[], src[], weak }], mines: Map(operator id -> nodes) }
  function model(parts, fams, H) {
    const d = parts[0], nodes = [], have = new Set(), byOp = new Map();
    const mine = new Set(parts.map((p) => p.kind[0] + '-' + p.id));                      // this company's own pages
    const center = { id: 'center', name: d.name, key: d.kind === 'family' ? 'f-' + d.id : (d.company ? d.company.lead : d.kind[0] + '-' + d.id) };
    const add = (x) => { if (have.has(x.id)) return false; have.add(x.id); nodes.push(x); return true; };
    const me = d.name;

    if (d.kind === 'family') {
      for (const m of d.members) add({ id: m.key, g: 'fam', key: m.key, name: m.name, sub: m.kind, text: [`Tied to the corporate family of ${me} through ${m.via.join(' and ')}.`, 'Its own page says exactly why.'], src: ['gleif_rr', 'sec_ex'] });
      return { center, nodes, byOp };
    }

    // owners and parents, as reported to the global register, and SEC filings that name the company
    const lei = (parts.find((p) => p.corporate && p.corporate.lei) || { corporate: {} }).corporate.lei;
    const famKey = (l) => { const f = fams.find((x) => x.lei === l); return f ? 'f-' + f.id : null; };
    if (lei) {
      const D = lei.direct, U = lei.ultimate, when = (r) => [r.since ? 'since ' + r.since : '', r.reported ? 'reported ' + r.reported : '', r.status === 'lapsed' ? 'entry lapsed' : ''].filter(Boolean).join(' · ');
      const old = (r) => r.status === 'lapsed' || lei.registration === 'lapsed';
      const own = (r, what, weak) => ({ id: 'lei-' + r.lei, g: 'own', name: r.name || r.lei, sub: what + (old(r) ? `${r.reported ? ' as of ' + r.reported.slice(0, 4) : ''} · may be out of date` : ''), key: famKey(r.lei), tree: r.lei, url: 'https://search.gleif.org/#/record/' + r.lei, urlName: 'GLEIF record', src: ['gleif_rr'], weak: weak || old(r), when: when(r),
        note: old(r) ? 'The company stopped renewing this register entry, so its owner may have changed since. Check newer records before relying on it.' : '' });
      if (U && (!D || U.lei !== D.lei)) add({ ...own(U, 'ultimate parent', !!D), above: D ? 'lei-' + D.lei : null, text: [`${lei.name} reported it to the global company register as its ultimate parent: the company at the top that consolidates it in its accounts.`, D ? 'There can be more companies in between that this graph doesn’t show.' : ''] });
      if (D) add({ ...own(D, U && U.lei === D.lei ? 'direct and ultimate parent' : 'direct parent'), text: [`${lei.name} reported it to the global company register as its direct parent: the company that consolidates it in its accounts.`] });
    }
    for (const p of parts) for (const r of (p.corporate || {}).sec_parent_lists || []) add({ id: 'cik-' + r.cik, g: 'own', name: r.name || 'CIK ' + r.cik, sub: 'names it as a subsidiary', url: r.url, urlName: 'annual report', src: ['sec_ex'], text: [`Its latest annual report (Exhibit 21) lists “${r.as}” as a subsidiary.`] });
    for (const p of parts) for (const r of (p.corporate || {}).sec_reports || []) {
      const own = p.corporate.sec && p.corporate.sec.cik === r.cik; if (own) continue;   // the company's own filing
      add({ id: 'cik-' + r.cik, g: 'sec', name: r.name || 'CIK ' + r.cik, sub: `lists ${pl(H, r.mines, 'mine', 'mines')}`, url: r.url, urlName: 'annual report', src: ['sec_ex'], weak: !r.most,
        text: [`Its annual report’s mine-safety exhibit (Exhibit 95) lists ${H.n(r.mines)} of this company’s mines${r.of ? `, which has ${H.n(r.of)} active` : ''}.`, r.most ? '' : 'A few shared mines (a sale, a swap, or a contractor reporting where it works) do not make it an owner.'] });
    }

    // mines: who controls, who runs
    const seenMine = new Set();
    const mineNode = (m, text, g) => ({ id: 'mine-' + m.id, g, name: m.name || 'Mine ' + m.id, sub: g === 'past' ? `${m.from || '?'} to ${m.to || '?'}` : `${m.status || 'status unknown'} · ${pl(H, m.citations || 0, 'citation', 'citations')}`,
      tone: g === 'past' ? 'grey' : m.status === 'Active' ? 'mine' : 'grey', fips: m.fips, idText: 'MSHA mine ' + m.id, src: [g === 'past' ? 'msha_history' : 'msha_mines', ...(g === 'past' ? [] : ['msha_viol'])], weak: g === 'past', text });
    const person = (m) => (m.operator_person ? 'The operator name MSHA gives may be a person’s, so it isn’t drawn here; the mine list below has it as MSHA gives it.' : '');
    for (const p of parts) {
      const rows = H.rowsOf(p.mines);
      if (p.kind === 'controller') {
        const ops = new Map(H.opsOf(p).map((o) => [String(o.id), o]));
        for (const o of ops.values()) if (!mine.has('o-' + o.id)) {
          add({ id: 'o-' + o.id, g: 'op', key: o.mines > 1 ? 'o-' + o.id : null, name: o.name, sub: `runs ${pl(H, o.mines, 'mine', 'mines')}`, idText: 'MSHA operator ' + o.id, src: ['msha_mines'],
            text: [`MSHA lists ${o.name} as the operator, and ${p.name} as the controller, of ${pl(H, o.mines, 'mine', 'mines')}.`, o.other.length ? `MSHA also writes its name ${H.n(o.other.length)} other way${o.other.length === 1 ? '' : 's'} under the same ID.` : ''] });
        }
        for (const m of rows) {
          if (seenMine.has(m.id)) continue; seenMine.add(m.id);
          const k = 'o-' + m.operator_id;
          if (have.has(k) && !m.operator_person) { if (!byOp.has(k)) byOp.set(k, []); byOp.get(k).push(mineNode(m, [`MSHA lists ${ops.get(String(m.operator_id)).name} as this mine’s operator and ${p.name} as its controller.`], 'run')); }
          else add(mineNode(m, [`MSHA lists ${p.name} as this mine’s controller${mine.has(k) ? ' and operator' : ''}.`, person(m)], 'mine'));
        }
        for (const m of H.rowsOf(p.past)) add(mineNode(m, [`MSHA’s history lists ${p.name} as its controller from ${m.from || 'an unknown date'} to ${m.to || 'an unknown date'}.`], 'past'));
      }
    }
    for (const p of parts) if (p.kind === 'operator') {
      const rows = H.rowsOf(p.mines), by = new Map();
      for (const m of rows) if (m.controller_id && m.controller && /^[a-z0-9]+$/i.test(m.controller_id) && !mine.has('c-' + m.controller_id)) { const c = by.get(m.controller_id) || { name: m.controller, k: 0 }; c.k++; by.set(m.controller_id, c); }
      for (const [id, c] of by) add({ id: 'c-' + id, g: 'ctl', key: 'c-' + id, name: c.name, sub: `controls ${pl(H, c.k, 'mine', 'mines')}`, idText: 'MSHA controller ' + id, src: ['msha_mines'],
        text: [`MSHA lists ${c.name} as the controller of ${H.n(c.k)} of the ${pl(H, rows.length, 'mine', 'mines')} that ${p.name} runs.`] });
      for (const m of rows) if (!seenMine.has(m.id)) { seenMine.add(m.id); add(mineNode(m, [`MSHA lists ${p.name} as this mine’s operator.`], 'mine')); }
    }

    // toxic-release facilities that name this company as their parent
    for (const p of parts) if (p.kind === 'parent') for (const x of H.rowsOf(p.facilities)) add({ id: 'tri-' + x.tri, g: 'fac', name: x.name, sub: `${x.city ? H.title(x.city) + ', ' : ''}${x.state} · ${H.lbs(x.lbs)}`, tone: x.epa && x.epa.level ? 'flag' : 'fac', fips: x.fips, src: ['tri'],
      text: [`The facility reported ${p.name} to EPA as its parent company.`, x.epa && x.epa.level ? `It has a ${x.epa.level === 2 ? 'high-priority ' : ''}silence flag on its EPA compliance record.` : ''] });

    // the rest of its corporate family: a shared top company, not a direct link
    for (const f of fams) for (const m of f.members || []) if (!mine.has(m.key) && !(d.company && d.company.members.some((x) => x.key === m.key)))
      add({ id: m.key, g: 'fam', key: m.key, name: m.name, sub: m.kind, src: ['gleif_rr', 'sec_ex'], weak: true, text: [`Both are tied to the corporate family of ${f.name}, this one through ${m.via.join(' and ')}.`, 'That doesn’t mean either one owns the other.'] });

    // companies that name it as their parent in SAM.gov (never matched by name to the ones above)
    const uei = new Set(parts.flatMap((p) => (((p.money || {}).usas || {}).recipients || []).map((r) => r.uei)));
    for (const p of parts) for (const r of ((p.money || {}).usas || {}).sam_children || []) if (!uei.has(r.uei)) add({ id: 'uei-' + r.uei, g: 'sam', name: r.name, sub: `federal awards${r.state ? ' · ' + r.state : ''}`, idText: 'UEI ' + r.uei, url: r.url, urlName: 'its federal awards', src: ['usas'],
      text: [`It named ${me} as its parent company in SAM.gov, the government’s registry of contractors.`] });
    return { center, nodes, byOp };
  }

  // load(key) -> { parts, fams } | null
  function mount(el, first, load, H) {
    const e = H.e, trail = [];
    let M = model(first.parts, first.fams, H), S;
    if (!M.nodes.length) { el.remove(); return; }
    const reset = () => { const op = M.nodes.find((x) => x.g === 'op' && M.byOp.has(x.id)); S = { hide: new Set(['past']), cap: {}, open: op ? op.id : null, sel: null }; };
    reset();
    const narrow = () => el.clientWidth < 720;
    const find = (id) => M.nodes.find((x) => x.id === id) || [...M.byOp.values()].flat().find((x) => x.id === id);

    const box = (x) => `<button type="button" class="rg-n ${x.tone || (x.g === 'own' || x.g === 'ctl' || x.g === 'sec' ? 'own' : 'co')}${x.weak ? ' weak' : ''}" data-id="${e(x.id)}" aria-pressed="${S.sel === x.id}"><b>${e(x.name)}</b><span>${e(x.sub || '')}</span></button>`;
    const panel = (x) => !x ? `<p class="muted-s">Tap any box to see how it’s linked, and which record says so.</p>` : `<p class="eyebrow">HOW IT’S LINKED</p><h3>${e(x.name)}</h3>
      ${x.text.filter(Boolean).map((t) => `<p>${e(t)}</p>`).join('')}${x.when ? `<p class="muted-s">${e(x.when)}</p>` : ''}${x.note ? `<p><b>${e(x.note)}</b></p>` : ''}
      <p class="muted-s">${x.idText ? e(x.idText) + ' · ' : ''}Source: ${x.src.map(H.src).filter(Boolean).join(' · ') || 'see the sources below'}</p>
      <div class="btns">${x.key ? `<button type="button" class="btn" data-center="${e(x.key)}">Center the graph here</button><a class="btn" href="#company/${e(x.key)}">Open its page</a>` : ''}${x.tree && !x.key ? `<a class="btn" href="#tree/${e(x.tree)}">World tree</a>` : ''}${x.url ? `<a class="btn" href="${e(x.url)}" target="_blank" rel="noopener">${e(H.cap(x.urlName))} ↗</a>` : ''}${x.fips ? H.county(x.fips) : ''}</div>`;

    function group(g, list, title) {
      const cap = S.cap[g] || CAP, shown = list.slice(0, cap), nar = narrow();
      return `<section class="rg-g" data-g="${g}"><h3>${e(title)} <span>${H.n(list.length)}</span></h3>${shown.map((x) => box(x)
        + (nar && S.sel === x.id ? `<div class="rg-p" aria-live="polite">${panel(x)}</div>` : '')
        + (nar && S.open === x.id && M.byOp.has(x.id) ? `<div class="rg-sub">${group('run', M.byOp.get(x.id), 'Mines it runs')}</div>` : '')).join('')}
        ${list.length > cap ? `<button type="button" class="rg-more" data-more="${g}">Show ${H.n(Math.min(MORE, list.length - cap))} more of ${H.n(list.length)}</button>` : ''}</section>`;
    }
    function draw() {
      const nar = narrow(), has = (g) => M.nodes.filter((x) => x.g === g), on = Object.keys(GROUPS).filter((g) => has(g).length);
      const col = (c) => on.filter((g) => GROUPS[g][1] === c && !S.hide.has(g)).map((g) => group(g, has(g), GROUPS[g][0])).join('');
      const op = !nar && S.open && !S.hide.has('op') && M.byOp.has(S.open) ? find(S.open) : null;
      if (op && has('op').indexOf(op) >= (S.cap.op || CAP)) S.open = null;
      const sel = S.sel && find(S.sel), left = col(0), third = op && S.open ? group('run', M.byOp.get(op.id), 'Mines run by ' + op.name) : '';
      el.innerHTML = `<h2>How it’s connected</h2>
        <p class="muted-s">Every line is a link that an official record states. “Linked to” never means “did this”, and companies that only share a similar name are never joined by a line.</p>
        ${on.length > 1 ? `<div class="rg-chips" role="group" aria-label="Kinds of link to show">${on.map((g) => `<button type="button" data-chip="${g}" aria-pressed="${!S.hide.has(g)}">${e(GROUPS[g][0])} <span>${H.n(has(g).length)}</span></button>`).join('')}</div>` : ''}
        ${trail.length ? `<p class="rg-trail">Centered on <b>${e(M.center.name)}</b> · <button type="button" data-back>← Back to ${e(trail[trail.length - 1].M.center.name)}</button></p>` : ''}
        <div class="rg ${nar ? 'nar' : ''} ${left ? '' : 'noleft'} ${third ? 'third' : ''}"><svg aria-hidden="true"></svg>
          ${left ? `<div class="rg-c">${left}</div>` : ''}
          <div class="rg-c rg-mid"><div class="rg-n center" data-id="center"><b>${e(M.center.name)}</b><span>${trail.length ? '' : 'this page'}</span></div>${nar ? (sel ? '' : `<div class="rg-p">${panel(null)}</div>`) : `<div class="rg-p" aria-live="polite">${panel(sel)}</div>`}</div>
          <div class="rg-c">${col(2)}</div>${third ? `<div class="rg-c">${third}</div>` : ''}</div>
        <p class="rg-key"><span><i></i>current record</span><span><i class="weak"></i>past, out of date, or indirect</span></p>`;
      lines();
    }
    function lines() {
      const rg = el.querySelector('.rg'); if (!rg) return;
      const svg = rg.querySelector('svg'), R = rg.getBoundingClientRect(), nar = narrow();
      const at = (id) => { const x = rg.querySelector(`.rg-n[data-id="${CSS.escape(id)}"]`); if (!x) return null; const r = x.getBoundingClientRect(); return { l: r.left - R.left, r: r.right - R.left, t: r.top - R.top, b: r.bottom - R.top, y: (r.top + r.bottom) / 2 - R.top, x: (r.left + r.right) / 2 - R.left }; };
      const c = at('center'); if (!c) return;
      let out = '';
      const path = (p, x) => { out += `<path d="${p}" class="${x.weak ? 'weak ' : ''}${S.sel === x.id ? 'sel' : ''}"/>`; };
      for (const b of rg.querySelectorAll('.rg-n[data-id]:not(.center)')) {
        const x = find(b.dataset.id), q = at(x.id); if (!q) continue;
        const from = x.g === 'run' ? at(S.open) : x.above ? at(x.above) || c : c; if (!from) continue;
        if (nar) {                                      // phone: a spine down the left edge
          const sx = from.l - (x.g === 'run' ? -6 : 8);
          path(x.g === 'run' ? `M${sx} ${from.b}V${q.y}H${q.l}` : `M${from.l} ${from.y}H${sx}V${q.y}H${q.l}`, x);
        } else if (x.above && at(x.above)) path(`M${q.x} ${q.b}V${from.t}`, x);
        else { const L = GROUPS[x.g] && GROUPS[x.g][1] === 0, x1 = L ? q.r : from.r, y1 = L ? q.y : from.y, x2 = L ? from.l : q.l, y2 = L ? from.y : q.y, m = (x1 + x2) / 2; path(`M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x2} ${y2}`, x); }
      }
      svg.setAttribute('width', rg.clientWidth); svg.setAttribute('height', rg.scrollHeight); svg.innerHTML = out;
    }
    el.addEventListener('click', async (ev) => {
      const q = (s) => ev.target.closest(s);
      let b;
      if ((b = q('[data-chip]'))) { const g = b.dataset.chip; S.hide.has(g) ? S.hide.delete(g) : S.hide.add(g); draw(); el.querySelector(`[data-chip="${g}"]`).focus(); return; }
      if ((b = q('.rg-more'))) { ev.stopPropagation(); const g = b.dataset.more; S.cap[g] = (S.cap[g] || CAP) + MORE; draw(); return; }
      if (q('[data-back]')) { ({ M, S } = trail.pop()); draw(); return; }
      if ((b = q('[data-center]'))) {
        b.disabled = true; b.textContent = 'Loading…';
        const got = await load(b.dataset.center);
        if (!got) { b.textContent = 'Couldn’t load it'; return; }
        trail.push({ M, S }); M = model(got.parts, got.fams, H); reset(); draw(); el.scrollIntoView({ behavior: 'smooth', block: 'start' }); return;
      }
      if ((b = q('button.rg-n'))) {
        const id = b.dataset.id, x = find(id);
        if (M.byOp.has(id)) { if (S.open !== id) delete S.cap.run; S.open = narrow() && S.open === id && S.sel === id ? null : id; }
        S.sel = S.sel === id && !M.byOp.has(id) ? null : id; draw();
        const nb = el.querySelector(`.rg-n[data-id="${CSS.escape(x.id)}"]`); if (nb) nb.focus({ preventScroll: true });
      }
    });
    let was = null;
    new ResizeObserver(() => { if (!el.isConnected) return; const nar = narrow(); if (was !== null && nar !== was) draw(); else lines(); was = nar; }).observe(el);
    draw();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(lines);
  }
  window.TPCGraph = { model, mount };
})();
