// The People's Case: national federal layer (docs/NATIONWIDE.md, Phase A).
// Reads nat/meta.json, nat/counties.json, nat/c/<FIPS>.json and nat/search.json, written by collector/national.py.
// app.js calls NAT.init(T) once its map and data are ready; T carries the shared helpers.
(function () {
  'use strict';
  const NAT = (window.NAT = {});
  let T = null, meta = null, idx = [], byFips = {}, searchRows = null;
  let initDone; const initReady = new Promise((r) => (initDone = r));   // a direct #county/ link can route before init
  const cache = new Map();                 // fips -> Promise<county>
  const PILOT = { '21095': 'harlan', '26049': 'flint' };   // richer pilot layers already on the map
  const MSHA_LOOKUP = 'https://www.msha.gov/mine-data-retrieval-system';
  const dfr = (frs) => 'https://echo.epa.gov/detailed-facility-report?fid=' + encodeURIComponent(frs);
  const frsUrl = (frs) => 'https://frs-public.epa.gov/ords/frs_public2/fii_query_detail.disp_program_facility?p_registry_id=' + encodeURIComponent(frs);   // EPA's registry record: loads even when ECHO's report is busy
  const frsBtn = (frs) => `<a class="btn" href="${e(frsUrl(frs))}" target="_blank" rel="noopener" title="EPA Facility Registry Service: the same ID in EPA's master list">EPA registry record ↗</a>`;
  const obj = (cols, r) => { const o = {}; cols.forEach((c, i) => (o[c] = r[i])); return o; };
  const e = (s) => T.esc(s), n = (x) => T.num(x), usd = (x) => T.usd(x);
  const lbs = (x) => (x >= 1e6 ? (x / 1e6).toFixed(1).replace(/\.0$/, '') + ' million' : n(x)) + ' lbs';
  // Record kinds added after pipelines: sect.js has one block for each.
  const XS = window.TPCSect({ e, n, usd, meta: () => meta || {}, get STATES() { return STATES; }, get byFips() { return byFips; }, place: (c) => place(c), cplace: (f) => cplace(f), famLink: (k, v) => famLink(k, v), andList: (a) => andList(a), big: (v) => big(v) }), XL = Object.entries(XS);
  const title = (s) => String(s || '').toLowerCase().replace(/\b([a-z])/g, (m) => m.toUpperCase()).replace(/\b(Llc|Lp|Llp|Inc|Co|Corp)\b/g, (m) => m.toUpperCase());

  NAT.load = () => NAT._loaded || (NAT._loaded = initReady.then(() => Promise.all([T.getJSON('nat/meta.json'), T.getJSON('nat/counties.json')])
    .then(([m, c]) => { meta = m; idx = c.rows.map((r) => obj(c.cols, r)); for (const x of idx) byFips[x.fips] = x; return true; }))
    .catch(() => { NAT._loaded = null; return false; }));                 // a failed load is tried again on the next page

  // County, company and search files are published gzipped (collector/pack_nat.py; meta.gz says so) and unpacked here.
  // The other name is tried too: a page opened before a deploy still holds the old meta.
  let tooOld = false;
  async function natJSON(path) {
    let last;
    for (const gz of meta && meta.gz ? [true, false] : [false, true]) {
      const r = await fetch(path + (gz ? '.gz' : ''), { cache: 'no-cache' });
      if (!r.ok) { last = new Error(path + ' ' + r.status); if (r.status === 404) continue; throw last; }
      const b = await r.arrayBuffer(), h = new Uint8Array(b, 0, Math.min(2, b.byteLength));
      if (h[0] !== 0x1f || h[1] !== 0x8b) return JSON.parse(new TextDecoder().decode(b));     // plain, or already unpacked by the browser
      if (typeof DecompressionStream === 'undefined') { tooOld = true; throw new Error('this browser cannot unpack the data files'); }
      return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
    }
    throw last;
  }
  const OLD = '<div class="fp-wrap prose"><h1 class="serif">This browser is too old for this page</h1><p>County and company files need a browser from 2023 or later (Chrome or Edge 80, Safari 16.4, Firefox 113). Please update it and try again.</p></div>';

  function county(f) {
    if (!cache.has(f)) cache.set(f, natJSON('nat/c/' + f + '.json').then((d) => {
      d.fac = d.fac.map((r) => obj(meta.cols.fac, r)); d.mines = d.mines.map((r) => obj(meta.cols.mines, r));
      d.tri = d.tri.map((r) => obj(meta.cols.tri, r)); d.water = d.water.map((r) => obj(meta.cols.water, r));
      d.ej = meta.cols.ej && d.ej ? d.ej.map((r) => obj(meta.cols.ej, r)) : [];
      d.cases = meta.cols.cases && d.cases ? d.cases.map((r) => obj(meta.cols.cases, r)) : [];
      const at = new Map(d.fac.map((x) => [x.frs, x]));
      for (const r of (meta.cols.own && d.own) || []) { const o = obj(meta.cols.own, r), x = at.get(o.frs); if (x) (x.own = x.own || []).push(o); }
      for (const x of d.fac) if (x.own) x.pg = d.pages;                        // which of these names have a company page
      for (const c of d.cases) { c.pg = d.pages; c.at = c.frs.map((f) => at.get(f)).filter(Boolean); for (const x of c.at) (x.cases = x.cases || []).push(c); }
      d.land = meta.cols.land && d.land ? d.land.map((r) => obj(meta.cols.land, r)) : [];
      d.coal = meta.cols.coal && d.coal ? d.coal.map((r) => obj(meta.cols.coal, r)) : [];
      const wn = Object.fromEntries(d.water.map((w) => [w.pwsid, w.name]));     // names for the EJ drinking-water line
      for (const x of d.ej) x.wn = wn;
      return d;
    }).catch((err) => { cache.delete(f); throw err; }));
    return cache.get(f);
  }
  const place = (c) => `${c.name}, ${c.state}`;
  const estNote = (x) => (x.county_from === 'l' ? '<p class="note">County estimated from the map location: the agency record has no current county code.</p>' : '')
    + (!x.loc_ok ? '<p class="note">The location on record is far outside this county, so it isn’t drawn on the map.</p>' : '');

  // ------------------------------------------------------------ flags, in words ----
  function flagEvidence(code, x) {
    return {
      serious_no_enforcement: 'EPA flags significant noncompliance; formal enforcement actions in 5 years: 0',
      violations_no_penalty: `Out of compliance ${x.qtrs_nc} of the last 12 quarters; no warning letter, formal action or penalty on record in those 3 years`,
      warnings_only: `Out of compliance ${x.qtrs_nc} of the last 12 quarters; the response on record is warning letters (informal actions${x.last_informal ? ', latest ' + x.last_informal : ''}), with no formal action or penalty in those 3 years`,
      not_inspected: `Last inspection on record: ${x.last_inspection || 'unknown'}; out of compliance ${x.qtrs_nc} of 12 quarters`,
      no_inspection_record: `No inspection date in EPA data, while out of compliance ${x.qtrs_nc} of 12 quarters`,
    }[code] || '';
  }
  // EPA's 3-year history: one letter per quarter, oldest first; the last is the quarter in progress.
  const Q_WORD = { V: 'violation', S: 'serious violation', U: 'not yet determined', _: 'no violation' };
  function quarterStrip(x) {
    const h = x.history || '';
    if (h.length < 2) return '';
    const cells = h.split('').map((c, i) => `<span class="q q-${c === '_' ? 'ok' : c.toLowerCase()}" title="${i === h.length - 1 ? 'Quarter in progress' : (h.length - 1 - i) + ' quarter(s) ago'}: ${Q_WORD[c] || 'no data'}"></span>`).join('');
    return `<div class="qstrip-w"><div class="qstrip">${cells}</div><div class="qlegend"><span>3 years ago</span><span>now</span></div></div>`;
  }
  function complianceNote(x) {
    const now = x.status ? `<b>EPA's status now: ${e(x.status)}.</b> ` : '';
    const wh = x.water_health_5y;
    const water = x.programs && x.programs.includes('D') && wh != null
      ? (wh ? ` Of this site's drinking-water violations in the last 5 years, ${n(wh)} were health-based (a contaminant over its limit or a treatment failure).`
            : ' Its drinking-water violations in the last 5 years were all monitoring or reporting violations (a missed or late test, sample or report), none health-based.')
      : '';
    return `<p class="note">${now}A quarter counts as “out of compliance” if any EPA program here had a violation open during it, including paperwork violations. The count covers the past 3 years, so it can be high while today's status is clean.${water}</p>`;
  }
  const flagList = (x) => (x.flags || []).map((c) => ({ label: meta.flags[c] || c, evidence: flagEvidence(c, x) }));
  const programs = (s) => (s || '').split('').map((c) => meta.programs[c]).filter(Boolean).join(', ') || 'none listed';
  const srcLine = (keys) => `<p class="src">SOURCE: ${keys.map((k) => meta.sources[k]).filter(Boolean).map((s) =>
    `<a href="${e(s.url)}" target="_blank" rel="noopener">${e(s.title)}</a>${s.year ? ' ' + e(s.year) : ''}, pulled ${e((s.pulled || '').slice(0, 10))}, SHA-256 ${e((s.sha256 || '').slice(0, 12))}…${s.raw_published ? '' : ' (raw file not published: it can contain contact details or people’s names)'}`).join(' · ')}. “Linked to” never means “did this.”</p>`;
  // Every company operator has a page once a build carries the one-mine ones too (collector/families.py).
  const allOps = () => !!((meta.families || {}).operators_one_mine);
  const opLink = (m) => allOps() && /^[A-Za-z0-9]+$/.test(m.operator_id || '') ? `<a href="#company/o-${e(m.operator_id)}">${e(m.operator)}</a>` : e(m.operator);
  const ctlLine = (m) => m.controller ? (m.controller_person
    ? `<p class="muted-s">Listed controller in MSHA records: ${e(m.controller)} (individual, as named in MSHA records)</p>`
    : `<p>Controlled by <b>${m.controller_id ? `<a href="#company/c-${e(m.controller_id)}">${e(m.controller)}</a>` : e(m.controller)}</b> <span class="muted-s">(MSHA controller ${e(m.controller_id || '')}${m.controller_id ? ' · every mine it controls, all states' : ''})</span></p>`) : '';

  // Water-discharge permits (EPA ICIS-NPDES, individual permits): [ID, status, effective, end date]. An end date is not a public notice.
  const day = (add) => new Date(Date.now() + add * 864e5).toISOString().slice(0, 10);
  const pmKind = (p) => p[1] === 'ADC' ? 'late' : p[1] === 'EXP' ? 'expired' : !p[3] ? 'ok' : p[3] < day(0) ? 'passed' : p[3] <= day(365) ? 'soon' : 'ok';
  const pmText = (p) => ({ late: `end date passed${p[3] ? ' ' + e(p[3]) : ''}, still in force while renewal is pending`, expired: `expired${p[3] ? ' ' + e(p[3]) : ''} in EPA’s record`,
    passed: `end date passed ${e(p[3])}; EPA’s record still says in force`, soon: `in force, ends ${e(p[3])}`, ok: p[3] ? `in force until ${e(p[3])}` : 'in force' }[pmKind(p)]);
  const PM_NOTE = 'Renewing a permit normally includes a public notice and a comment period. An end date is only an early sign of one: ask the state agency for the actual notice.';
  function permitHtml(x) {
    if (!meta.sources.npdes || !(x.programs || '').includes('W')) return '';
    if (!x.permits || !x.permits.length) return '<p class="muted-s">Water permit: no current individual permit in EPA’s file. It may be covered by a general permit, which we don’t list yet.</p>';
    return `<h3 class="fp-sub" style="margin-top:18px">Water-discharge permit${x.permits.length === 1 ? '' : 's'}</h3><ul class="mines-list">${x.permits.map((p) => `<li><span><b>${e(p[0])}</b><br><span class="${pmKind(p) === 'expired' ? 'hot' : 'muted-s'}">${pmText(p)}</span>${p[2] ? ` <span class="muted-s">· this version took effect ${e(p[2])}</span>` : ''}</span></li>`).join('')}</ul>
      ${x.permits.some((p) => pmKind(p) !== 'ok') ? `<p class="note">${PM_NOTE}</p>` : ''}`;
  }
  // One row per permit (a permit shared by several sites is listed once): ending soonest, then past the end date (oldest first), then the rest.
  const PM_ORDER = { soon: 0, passed: 1, late: 1, expired: 2, ok: 3 };
  const permitRows = (fac) => [...new Map(fac.flatMap((x) => (x.permits || []).map((p) => [p[0], { p, x }]))).values()]
    .sort((a, b) => PM_ORDER[pmKind(a.p)] - PM_ORDER[pmKind(b.p)] || String(a.p[3] || '9').localeCompare(String(b.p[3] || '9')));

  // Coal mining permits (OSMRE GeoMine, sent in by the state programs; collector/coal_permits.py).
  const CP = { active: 'active', inactive: 'inactive', revoked: 'revoked', abandoned: 'abandoned', none: 'no status given', interim: 'early permit (first years of the 1977 mining law, or before)', released: 'released: land reclaimed, bond returned' };
  const cpName = (x) => x.withheld ? 'name not shown (may be an individual)' : x.name ? e(x.name) : 'no permit holder given';
  const cpRow = (x) => `<li data-t="${e([x.permit, x.name, x.operator, x.mine, x.status].filter(Boolean).join(' ').toLowerCase())}"><span><b>${cpName(x)}</b> <span class="muted-s">permit ${e(x.permit)}${x.mine ? ' · ' + e(x.mine) : ''}${x.msha ? ' · MSHA ' + e(x.msha) : ''}</span>${x.operator ? `<br><span class="muted-s">other company on the permit: ${e(x.operator)}</span>` : ''}</span><span class="count ${x.status === 'revoked' ? 'hot' : ''}">${e(CP[x.status] || x.status)}${x.approved ? ' · approved ' + e(x.approved) : ''}</span></li>`;
  // Mining plans, exploration notices and coal cases on federal land (BLM; collector/blm_cases.py).
  const LC = { plan: 'mining plan', notice: 'exploration notice', coal: 'coal case' };
  const LS = { pending: 'pending', authorized: 'authorized', interim: 'interim', closed: 'closed' };
  const lcRow = (x) => `<li data-t="${e([x.case, x.name, x.title, x.mineral, x.type, LC[x.kind], x.status].filter(Boolean).join(' ').toLowerCase())}"><span><b>${x.withheld ? 'name not shown (may be an individual)' : x.name ? e(x.name) : 'no company given'}</b>${x.role ? ` <span class="muted-s">(${e(x.role.toLowerCase())})</span>` : ''} <span class="muted-s">${LC[x.kind]} ${e(x.case)}${x.title ? ' · ' + e(x.title) : ''}</span><br><span class="muted-s">${[x.kind !== 'plan' && x.type ? e(x.type) : '', x.mineral ? e(x.mineral) : '', x.acres ? n(x.acres) + (x.acres === 1 ? ' acre' : ' acres') : '', x.start ? 'started ' + e(x.start) : '', x.end ? 'end date ' + e(x.end) : ''].filter(Boolean).join(' · ')}</span></span><span class="count">${e(LS[x.status] || x.status)}${x.since ? ' since ' + e(x.since) : ''}</span></li>`;
  const LC_NOTE = 'As the Bureau of Land Management (BLM) lists them, with the one company it names for each case; others may be involved. The status is BLM’s own word. BLM says these data can have errors and are not legal documents, so check with the BLM office before relying on one.';
  const CP_NOTE = 'Listed as the federal surface-mining office (OSMRE) has them from the state program. States send updates at different speeds, so check with the state before relying on a status.';

  // Workplace inspections (OSHA and the state programs; collector/osha.py).
  const OI = { A: 'after an accident', B: 'after a complaint', C: 'after a referral', D: 'monitoring', E: 'variance', F: 'follow-up', G: 'tied to another inspection', H: 'planned', I: 'planned, tied to another', J: 'unplanned', K: 'planned', L: 'other', M: 'after a death or catastrophe', N: 'emphasis program' };
  const NAICS = { 11: 'farming, forestry, fishing', 21: 'mining, oil and gas', 22: 'utilities', 23: 'construction', 31: 'manufacturing', 32: 'manufacturing', 33: 'manufacturing', 42: 'wholesale', 44: 'retail', 45: 'retail', 48: 'transport', 49: 'delivery and warehousing', 51: 'information', 52: 'finance', 53: 'real estate and rental', 54: 'professional services', 55: 'management', 56: 'support and waste services', 61: 'education', 62: 'health care', 71: 'entertainment', 72: 'hotels and restaurants', 81: 'other services', 92: 'government' };
  const oshaUrl = (id) => 'https://www.osha.gov/ords/imis/establishment.inspection_detail?id=' + encodeURIComponent(id) + '.015';
  // Nursing homes (Medicare; collector/homes.py). Roles: what the home told Medicare about each company.
  const NR = { L: 'runs it (legal name)', D: 'direct owner', I: 'indirect owner', P: 'partner', M: 'manages or controls it', T: 'trustee', C: 'officer or director', S: 'lender with a mortgage or security interest', A: 'other disclosed party' };
  const nrText = (v) => [...(v || '')].map((c) => NR[c]).filter(Boolean).join(', ');
  const homeUrl = (id) => 'https://www.medicare.gov/care-compare/details/nursing-home/' + encodeURIComponent(id) + '/view-all/';
  const HOME_NOTE = 'Owners and roles are what each home reported to Medicare. “Other disclosed party” can be a landlord, an accountant or a supplier, and doesn’t mean it owns or runs the home. Citations and fines cover about the last 3 years; citations still in dispute are left out, and fines can be reduced on appeal. Star ratings are Medicare’s own.';
  const homeFacts = (x) => [x.watch === 'S' ? '<span class="hot">on Medicare’s special focus list (serious problems)</span>' : x.watch === 'C' ? '<span class="hot">candidate for Medicare’s special focus list</span>' : '', x.abuse ? '<span class="hot">Medicare’s abuse warning icon</span>' : '',
    x.ij ? `${n(x.ij)} immediate-jeopardy citation${x.ij === 1 ? '' : 's'}` : '', x.harm ? `${n(x.harm)} actual-harm citation${x.harm === 1 ? '' : 's'}` : ''].filter(Boolean).join(' · ');
  const homeSide = (x) => `<span class="count ${x.watch || x.abuse || x.ij ? 'hot' : ''}">${x.rating ? `${x.rating} of 5 stars` : 'not rated'}${x.fined ? `<br>${usd(x.fined)} in fines` : ''}</span>`;
  const homeName = (x) => `<b><a href="${e(homeUrl(x.ccn))}" target="_blank" rel="noopener">${x.home ? e(x.home) : 'nursing home ' + e(x.ccn)} ↗</a></b>`;
  const homeRow = (x) => { const own = (x.owners || []).map((o) => ({ name: o[0], roles: o[1], pct: o[2], since: o[3], page: (x.pages || {})[o[0]] })), nm = (o) => (o.page ? famLink(o.page, o.name) : e(o.name)),
      li = (o) => `<li><span>${nm(o)} <span class="muted-s">${e(nrText(o.roles))}${o.pct ? `, ${n(o.pct)}%` : ''}${o.since ? `, since ${e(o.since)}` : ''}</span></span></li>`, stake = own.filter((o) => /[DIPMT]/.test(o.roles)), rest = own.filter((o) => !/[DIPMT]/.test(o.roles));
    const hid = [x.people ? `${n(x.people)} individual${x.people === 1 ? '' : 's'}` : '', x.unnamed ? `${n(x.unnamed)} other name${x.unnamed === 1 ? '' : 's'} that may be a person’s or a family trust’s` : ''].filter(Boolean).join(' and ');
    return `<li data-t="${e([x.home, x.name, x.chain, x.city, ...own.map((o) => o.name)].filter(Boolean).join(' ').toLowerCase())}"><span>${homeName(x)} <span class="muted-s">${[x.city ? e(x.city) : '', x.kind ? e(x.kind.toLowerCase()) : '', x.beds ? `${n(x.beds)} beds` : ''].filter(Boolean).join(' · ')}</span><br><span class="muted-s">${x.name ? `run by ${x.page ? famLink(x.page, x.name) : e(x.name)}` : 'legal name not shown (may be an individual)'}${x.chain ? ` · chain: ${e(x.chain)}${x.chain_homes ? ` (${n(x.chain_homes)} homes)` : ''}` : ''}${x.changed ? ' · changed owners in the last year' : ''}${homeFacts(x) ? '<br>' + homeFacts(x) : ''}</span>
      ${own.length || hid ? `<details><summary>Owners and other parties${stake.length ? ` (${n(stake.length)} compan${stake.length === 1 ? 'y' : 'ies'} with a stake)` : ''}</summary>${stake.length ? `<ul class="mines-list">${stake.map(li).join('')}</ul>` : ''}${rest.length ? `<p class="muted-s">Also disclosed, not as owner or operator:</p><ul class="mines-list">${rest.map(li).join('')}</ul>` : ''}${hid ? `<p class="muted-s">Not named here: ${hid}.</p>` : ''}</details>` : ''}</span>${homeSide(x)}</li>`; };
  const homeCoRow = (x) => `<li data-t="${e([x.home, x.city, x.state, nrText(x.roles)].filter(Boolean).join(' ').toLowerCase())}"><span>${homeName(x)} <span class="muted-s">${[x.city ? e(x.city) + ', ' + e(x.state) : e(x.state), cplace(x.fips)].filter(Boolean).join(' · ')}</span><br><span class="muted-s">${e(nrText(x.roles))}${x.pct ? `, ${n(x.pct)}%` : ''}${x.since ? `, since ${e(x.since)}` : ''}${homeFacts(x) ? ' · ' + homeFacts(x) : ''}</span></span>${homeSide(x)}</li>`;
  // Nuclear plants and enforcement actions (NRC and EIA; collector/nuclear.py).
  const NK = { P: 'power plant', D: 'power plant, shut down and being taken apart', F: 'nuclear fuel plant' };
  const NC = { 1: 'normal oversight', 2: 'extra oversight (level 2 of 5)', 3: 'degraded performance (level 3 of 5)', 4: 'serious repeated problems (level 4 of 5)', 5: 'unacceptable performance (level 5 of 5)' };
  const NT = { N: 'notice of violation', F: 'violation with a fine', O: 'order' };
  const NLR = { O: 'operator', W: 'owner', L: 'licensee in the latest action there' };
  const nrc = (h, t) => (h ? `<a href="https://www.nrc.gov${e(h)}" target="_blank" rel="noopener">${t} ↗</a>` : t);
  const nukeSev = (x) => e((x || '').replace(/SL /g, 'severity level '));
  const NUKE_NOTE = 'From the Nuclear Regulatory Commission (NRC) and, for owners and their shares, the Energy Information Administration. These are the NRC’s “escalated” actions since 1996: its more serious ones. Inspection findings are ranked green, white, yellow, red, with red the worst; other violations by severity level, with I the worst. A fine is the amount the list gives; withdrawn fines are left out.';
  const actLi = (a) => `<li><span>${a[1] ? e(a[1]) : 'date unclear'} · ${nrc(a[5], e(NT[a[2]] || 'action'))}${a[3] ? ` <span class="${/Red|Yellow|SL I\b|SL II\b/.test(a[3]) ? 'hot' : 'muted-s'}">${nukeSev(a[3])}</span>` : ''}</span>${a[4] ? `<span class="count">${usd(a[4])}</span>` : ''}</li>`;
  const nukeSite = (x) => { const own = x.owners || [], pg = (nm) => ((x.pages || {})[nm] ? famLink(x.pages[nm], nm) : e(nm)), run = (x.units || []).filter((u) => u[1] === 'R'), shut = (x.units || []).filter((u) => u[1] === 'D');
    return `<li data-t="${e([x.title, x.name, x.place, ...own.map((o) => o[0])].filter(Boolean).join(' ').toLowerCase())}"><span><b>${e(x.title)}</b> <span class="muted-s">${e(NK[x.kind])}${x.place ? ' · ' + e(x.place) : ''}</span><br><span class="muted-s">${x.name ? (x.kind === 'F' ? `licensee in the latest action here${x.named_on ? ` (${e(x.named_on)})` : ''}: ` : 'run by ') + pg(x.name) : ''}${run.length ? `${x.name ? '<br>' : ''}Reactors: ${run.map((u) => `${nrc(u[3], e(u[0]))}${u[2] ? `, <span class="${u[2] > 1 ? 'hot' : ''}">${NC[u[2]]}</span>` : ''}`).join('; ')}` : ''}${shut.length ? `${x.name || run.length ? '<br>' : ''}Shut for good: ${shut.map((u) => nrc(u[3], e(u[0]))).join('; ')}` : ''}</span>
      ${own.length ? `<details><summary>Owners (${n(own.length)})</summary><ul class="mines-list">${own.map((o) => `<li><span>${pg(o[0])}${o[3] ? ` <span class="muted-s">${e(o[3])}</span>` : ''}</span><span class="count">${e(o[2])}</span></li>`).join('')}</ul></details>` : ''}
      ${x.acts && x.acts.length ? `<details><summary>Enforcement actions since 1996 (${n(x.actions)})</summary><p class="muted-s">They stay with the plant. Whoever owns or runs it now may not have held the licence then.</p><ul class="mines-list">${x.acts.map(actLi).join('')}</ul></details>` : ''}</span><span class="count ${x.serious ? 'hot' : ''}">${x.actions ? `${n(x.actions)} action${x.actions === 1 ? '' : 's'}` : 'none listed'}${x.fined ? `<br>${usd(x.fined)} in fines` : ''}</span></li>`; };
  const nukeRow = (x) => (x.site ? `<li data-t="${e([x.title, x.state, x.name].filter(Boolean).join(' ').toLowerCase())}"><span><b>${e(x.title)}</b> <span class="muted-s">${e(NK[x.kind])}${x.fips ? ' · ' + cplace(x.fips) : ''}</span><br><span class="muted-s">${[...(x.roles || '')].map((c) => NLR[c]).join(' and ')}${x.pct ? `, ${e(x.pct)}` : ''}${x.column ? ` · <span class="${x.column > 1 ? 'hot' : ''}">${NC[x.column]}</span>` : ''}</span></span><span class="count">${n(x.actions)} action${x.actions === 1 ? '' : 's'} at the plant since 1996${x.fined ? `<br>${usd(x.fined)} in fines there` : ''}</span></li>`
    : `<li data-t="${e([x.name, x.state, x.date].filter(Boolean).join(' ').toLowerCase())}"><span>${x.date ? e(x.date) : 'date unclear'} · ${nrc(x.link, e(NT[x.type] || 'action'))}${x.sev ? ` <span class="${/SL I\b|SL II\b/.test(x.sev) ? 'hot' : 'muted-s'}">${nukeSev(x.sev)}</span>` : ''}<br><span class="muted-s">${[e(x.name), x.title ? e(x.title) : '', e(x.state)].filter(Boolean).join(' · ')}</span></span><span class="count">${x.fine ? `${usd(x.fine)} fine` : ''}</span></li>`);

  // Oil and gas wells (state files; collector/wells.py): one row per company and county, never a single well.
  const wk = (x) => [[x.active, 'active'], [x.idle, 'idle'], [x.orphan, 'orphaned'], [x.plugged, 'plugged'], [x.new, 'permitted or being drilled'], [x.other, 'other or unclear']].filter(([v]) => v).map(([v, t]) => (t === 'orphaned' ? `<span class="hot">${n(v)} ${t}</span>` : `${n(v)} ${t}`)).join(', ');
  const wellsN = (v) => `${n(v)} well${v === 1 ? '' : 's'}`;
  const wellCo = (x) => `<li data-t="${e((x.name || '').toLowerCase())}"><span><b>${x.page ? famLink(x.page, x.name) : e(x.name)}</b><br><span class="muted-s">${wk(x)}</span></span><span class="count">${wellsN(x.wells)}</span></li>`;
  const wellRow = (x) => `<li data-t="${e([(byFips[x.fips] ? place(byFips[x.fips]) : ''), x.state, STATES[x.state], x.name].filter(Boolean).join(' ').toLowerCase())}"><span>${cplace(x.fips)}<br><span class="muted-s">${x.first ? 'first drilled by this name; the file doesn’t say who runs them now' : wk(x)}</span></span><span class="count">${wellsN(x.wells + x.first)}</span></li>`;
  const wellStates = () => ((meta.stats || {}).well || {}).states || [];
  const ORPHAN_WORDS = 'Orphaned means the state found no working operator for the well or has put it on its own plugging list; the company named is the last one on record. ', NO_ORPHAN = 'The file doesn’t mark orphaned wells, so none showing here doesn’t mean there are none. ';
  const WELL_WORDS = 'Idle includes shut in and temporarily abandoned. “Permitted or being drilled” can include old permits nobody closed. ';
  const WY_DATE = () => (((((meta.stats || {}).well || {}).by_state || {}).WY || {}).date || '');
  const wellNote = (st) => (st === 'KY' ? 'Kentucky’s file names the company that <b>first drilled</b> each well, which may have nothing to do with it today. It says which wells are plugged or were dry; for the rest it doesn’t give today’s status, so they are “other or unclear”. '
    : `The company is the operator on the state’s record; for a plugged well, the last one. ${WELL_WORDS}${['OK', 'WY', 'NM', 'MI', 'OH'].includes(st) ? ORPHAN_WORDS : NO_ORPHAN}${st === 'WY' && WY_DATE() ? `Wyoming’s public copy is from ${e(WY_DATE())}, so newer changes are missing. ` : ''}${st === 'KS' ? 'Kansas gives no current operator for about half its wells, mostly old plugged ones. ' : ''}${st === 'OH' ? 'Ohio lists almost half its wells under “historic owner” instead of a company. ' : ''}${st === 'MI' ? 'Test holes, brine wells and mineral wells are left out. ' : ''}${st === 'WV' ? 'Idle also includes the wells West Virginia calls abandoned: not plugged, but not producing. ' : ''}${st === 'CA' ? 'Wells off the coast are counted with the county they are off. ' : ''}`);
  // Power plants (EIA form 860 and EPA eGRID; collector/plants.py).
  const FU = { coal: 'coal', gas: 'natural gas', oil: 'oil', nuclear: 'nuclear', hydro: 'hydro', wind: 'wind', solar: 'solar', battery: 'batteries', geothermal: 'geothermal', biomass: 'wood, waste or landfill gas', other: 'other' };
  const ET = { M: 'city utility', C: 'cooperative', P: 'public power district', S: 'state', F: 'federal', I: 'investor-owned utility' };
  const mw = (v) => (v < 10 ? `${v}` : Math.round(v).toLocaleString('en-US')) + ' MW', plantsN = (v) => `${n(v)} power plant${v === 1 ? '' : 's'}`, tons = (v) => { const r = v > 0 && v < 1 ? 'under 1' : n(Math.round(v)); return r + (r === '1' || r === 'under 1' ? ' ton' : ' tons'); };
  const ASH = { OP: 'in use', SB: 'on standby', OS: 'out of service', OA: 'out of service for now' };
  const fuelMix = (v) => (v || []).map(([k, x]) => (v.length > 1 ? `${FU[k]} ${mw(x)}` : cap(FU[k]))).join(', ');
  const plantSt = () => (meta.stats || {}).plant || {};
  const PLANT_NOTE = () => `Plants of 1 megawatt (MW) or more, from the yearly report every one has to file with the Energy Information Administration (${e(plantSt().year || '')}). Size is the most a plant is built to make, not what it makes. Pollution is EPA’s figure for ${e(plantSt().air_year || '')}, in US tons.`;
  const plantOwn = (x, pg) => { const o = x.owners || [], left = 1 - o.reduce((t, v) => t + v[1], 0), pct = (v) => (v >= 0.9995 ? '' : ` ${v < 0.001 ? 'under 0.1' : (v * 100).toFixed(1).replace(/\.0$/, '')}%`);
    if (o.length === 1 && o[0][0] === x.name && left < 0.001) return 'also the owner';
    return [o.length ? `owned by ${o.slice(0, 6).map((v) => pg(v[0]) + pct(v[1])).join(', ')}${o.length > 6 ? ` and ${n(o.length - 6)} more` : ''}` : '', left > 0.001 && o.length ? `${pct(left).trim() || 'the rest'} by owners not named here` : ''].filter(Boolean).join('; '); };
  const plantNew = (x) => (x.new || []).map(([k, v, y, b]) => `${mw(v)} of ${FU[k]} ${b ? 'being built' : 'planned'}${y ? `, due by ${y}` : ''}`).join('; ');
  const plantLi = (x) => { const pg = (nm) => ((x.pages || {})[nm] ? famLink(x.pages[nm], nm) : e(nm));
    return `<li data-t="${e([x.title, x.name, ...(x.fuels || []).map((v) => FU[v[0]]), ...(x.new || []).map((v) => FU[v[0]]), ...(x.owners || []).map((o) => o[0])].filter(Boolean).join(' ').toLowerCase())}"><span><b>${e(x.title || 'Power plant (name left out: it may be a person’s)')}</b> <span class="muted-s">${x.mw ? e(fuelMix(x.fuels)) : 'not running yet'}${x.since ? ` · since ${x.since}` : ''}</span><br><span class="muted-s">${x.name ? `Run by ${pg(x.name)}${ET[x.otype] ? ` (${ET[x.otype]})` : ''}` : 'Operator not named here'}${plantOwn(x, pg) ? ', ' + plantOwn(x, pg) : ''}</span>${[plantNew(x), x.idle_mw ? `${mw(x.idle_mw)} out of service` : '', x.retire ? `${x.retire[1] >= x.mw ? 'due to close' : mw(x.retire[1]) + ' due to close'} by ${x.retire[0]}` : '', x.ash ? `<span class="hot">coal ash pond on site${ASH[x.ash] ? ', ' + ASH[x.ash] : ''}</span>` : ''].filter(Boolean).map((t) => `<br><span class="muted-s">${t}</span>`).join('')}</span><span class="count">${x.mw ? mw(x.mw) : `${mw(x.new_mw)} planned`}${x.co2 != null ? `<br>${tons(x.co2)} CO₂` : ''}${x.so2 ? `<br>${tons(x.so2)} SO₂` : ''}${x.nox ? `<br>${tons(x.nox)} NOₓ` : ''}</span></li>`; };
  const plantRow = (x) => `<li data-t="${e([x.title, x.state, STATES[x.state], byFips[x.fips] ? place(byFips[x.fips]) : '', ...(x.fuels || []).map((v) => FU[v[0]])].filter(Boolean).join(' ').toLowerCase())}"><span><b>${e(x.title || 'Power plant')}</b> <span class="muted-s">${x.mw ? e(fuelMix(x.fuels)) : 'not running yet'} · ${x.fips ? cplace(x.fips) : e(STATES[x.state] || x.state)}</span><br><span class="muted-s">${x.roles === 'OW' ? 'operator and owner' : x.roles === 'O' ? 'operator' : 'owner'}${x.share != null && x.share < 0.9995 ? `, about ${(x.share * 100).toFixed(1).replace(/\.0$/, '')}% owned` : ''}</span></span><span class="count">${x.mw ? mw(x.mw) : `${mw(x.new_mw)} planned`}${x.run && x.co2 ? `<br>${tons(x.co2)} CO₂` : ''}</span></li>`;
  // Pipelines (PHMSA; collector/pipelines.py).
  const PK = { G: 'gas line to homes or businesses', T: 'long-distance, gathering or storage gas line', L: 'oil, fuel or other liquids line', N: 'liquefied gas plant' };
  const PF = { crude: 'crude oil', fuel: 'fuel or other refined product', hvl: 'pressurized liquid that turns to gas (propane, ammonia and the like)', co2: 'carbon dioxide', bio: 'biofuel', gas: 'natural gas', lng: 'liquefied natural gas', propane: 'propane', hydrogen: 'hydrogen' };
  const PQ = { C: 'corrosion', E: 'equipment failure', X: 'digging damage', I: 'operating mistake', M: 'pipe or weld failure', N: 'weather, earth movement or another natural force', F: 'outside force, such as a vehicle or a fire nearby', O: 'other or unknown' };
  const PC = { CV: 'notice of probable violation', CW: 'warning letter', CA: 'notice to amend its procedures', CO: 'corrective action order', CS: 'safety order' };
  const pipeSt = () => (meta.stats || {}).pipe || {}, few1 = (v) => (v < 10 ? `${Math.round(v * 100) / 100}` : n(Math.round(v)));
  const pipesN = (v) => `${n(v)} pipeline record${v === 1 ? '' : 's'}`;
  const barrels = (v) => `${few1(v)} barrel${v === 1 ? '' : 's'}`, milesN = (v) => `${n(v)} mile${v === 1 ? '' : 's'}`;
  const pipeAmt = (x) => (!x.amt || x.fluid === 'none' ? '' : x.what === 'L' ? barrels(x.amt) : x.what === 'N' ? '' : `${few1(x.amt)} thousand cubic feet`);
  const PIPE_NOTE = () => `Companies must report a spill or accident to the federal pipeline regulator (PHMSA) when it passes set limits; these are the reports filed since ${e(pipeSt().first || '2010')}, as of ${e(pipeSt().as_of || '')}. A report isn’t a finding that the company did wrong: some start with someone else’s digging or a vehicle. PHMSA calls one significant when someone was killed or hospitalized, when it cost or released a lot, or when a liquid caught fire or exploded. Costs are the company’s own estimate. A barrel is 42 gallons.`;
  const pipeBits = (x) => { const hurt = [x.killed ? `${n(x.killed)} killed` : '', x.hurt ? `${n(x.hurt)} hospitalized` : ''].filter(Boolean).join(', ');
    return [hurt ? `<span class="hot">${hurt}</span>` : '', x.fire === 2 ? 'explosion' : x.fire ? 'fire' : '', x.evac ? `${n(x.evac)} evacuated` : '', x.water ? 'reached water' : '', `cause: ${PQ[x.cause] || PQ.O}`].filter(Boolean).join(' · '); };
  const pipeSide = (x) => `<span class="count">${[pipeAmt(x), x.rec ? `${few1(x.rec)} recovered` : '', x.cost ? `${usd(x.cost)} cost` : ''].filter(Boolean).join('<br>')}</span>`;
  const pipeLi = (x) => `<li data-t="${e([x.date, x.name, x.city, PK[x.what], PF[x.fluid], PQ[x.cause]].filter(Boolean).join(' ').toLowerCase())}"><span><b>${e(x.date)}</b> · ${e(PF[x.fluid] || PK[x.what])}${x.sig ? ' <span class="muted-s">(significant)</span>' : ''}<br><span class="muted-s">${e(PK[x.what])}${x.city ? `, ${e(x.city)}` : ''} · ${x.name ? `operator: ${x.page ? famLink(x.page, x.name) : e(x.name)}` : 'operator not named here'}</span><br><span class="muted-s">${pipeBits(x)}</span></span>${pipeSide(x)}</li>`;
  const pipeRow = (x) => { const t = e([x.date, x.state, STATES[x.state], byFips[x.fips] ? place(byFips[x.fips]) : '', PK[x.what], PF[x.fluid], PC[x.what], PQ[x.cause]].filter(Boolean).join(' ').toLowerCase());
    if (x.what === 'S') return `<li data-t="${t}"><span><b>Gas system in ${e(STATES[x.state] || x.state)}</b><br><span class="muted-s">lines to homes and businesses, ${e(pipeSt().gas_year || '')}</span></span><span class="count">${milesN(x.miles)} of mains${x.services ? `<br>${n(x.services)} customer line${x.services === 1 ? '' : 's'}` : ''}</span></li>`;
    if (x.what[0] === 'C') return `<li data-t="${t}"><span><b>${e(x.date)}</b> · <a href="https://primis.phmsa.dot.gov/enforcement-data/case/${encodeURIComponent(x.id)}" target="_blank" rel="noopener">${e(PC[x.what] || 'enforcement case')}</a><br><span class="muted-s">federal case ${e(x.id)}, ${x.open ? 'open' : 'closed'}</span></span><span class="count">${x.fine ? `${usd(x.fine)} assessed` : x.proposed ? `${usd(x.proposed)} proposed${x.open ? '' : ', none assessed'}` : ''}</span></li>`;
    return `<li data-t="${t}"><span><b>${e(x.date)}</b> · ${e(PF[x.fluid] || PK[x.what])}${x.sig ? ' <span class="muted-s">(significant)</span>' : ''}<br><span class="muted-s">${e(PK[x.what])} · ${x.fips ? cplace(x.fips) : x.state ? e(STATES[x.state] || x.state) : 'offshore'}</span><br><span class="muted-s">${pipeBits(x)}</span></span>${pipeSide(x)}</li>`; };
  // Wage and hour cases (Department of Labor; collector/wage.py).
  const LAW = { FLSA: 'minimum wage and overtime', FLSA_CL: 'child labor', FMLA: 'family and medical leave', DBRA: 'federal construction pay', SCA: 'federal service contract pay', CWHSSA: 'overtime on federal contracts', PCA: 'federal supply contract pay', H2A: 'farm guest workers (H-2A)', H2B: 'guest workers (H-2B)', H1B: 'skilled visa workers (H-1B)', H1A: 'visa nurses (H-1A)', MSPA: 'farm worker protection', OSHA: 'farm field sanitation', EPPA: 'lie detector tests', CCPA: 'wage garnishment', FLSA_SMW14: 'pay for workers with disabilities', FLSA_HMWKR: 'work done at home' };
  const REPEAT = { R: 'marked a repeat violator', W: 'marked a willful violator', RW: 'marked a repeat and willful violator' };
  const WAGE_NOTE = 'These are finished federal cases only: open ones, and cases run by state labor departments, are not in the file. The dates are the period the findings cover, not when the case opened or closed. Back wages are what the employer agreed to pay, not proof it was paid. Penalties are the amounts assessed; the final amount can be much lower.';
  const wageRow = (x) => { const w = NAICS[(x.naics || '').slice(0, 2)], laws = (x.laws || '').split(' ').filter((l) => LAW[l]).map((l) => LAW[l]).join(', ');
    return `<li data-t="${e([x.name, x.trade, x.city, w, laws, x.case].filter(Boolean).join(' ').toLowerCase())}"><span><b>${x.name ? (x.page ? famLink(x.page, x.name) : e(x.name)) : 'legal name not shown (may be an individual)'}</b> <span class="muted-s">${[x.trade ? 'trading as ' + e(x.trade) : '', x.city ? e(x.city) + (x.fips === undefined ? '' : ', ' + e(x.state)) : x.state ? e(x.state) : '', w || ''].filter(Boolean).join(' · ')}</span><br><span class="muted-s">${x.start ? `${e(x.start)} to ${e(x.end)}` : `period ending ${e(x.end)}`}${laws ? ' · ' + e(laws) : ''}${x.fips ? ` · ${cplace(x.fips)} (estimated)` : ''} · case ${e(x.case)}${x.repeat ? ` · <span class="hot">${REPEAT[x.repeat]}</span>` : ''}${x.minors ? ` · <span class="hot">${n(x.minors)} minor${x.minors === 1 ? '' : 's'} employed in violation</span>` : ''}</span></span><span class="count ${x.repeat || x.minors ? 'hot' : ''}">${x.viol ? `${n(x.viol)} violation${x.viol === 1 ? '' : 's'}${x.back ? `<br>${usd(x.back)} back wages${x.workers ? `, ${n(x.workers)} worker${x.workers === 1 ? '' : 's'}` : ''}` : ''}${x.penalty ? `<br>${usd(x.penalty)} penalty` : ''}` : 'none found'}</span></li>`; };
  const oshaRow = (x) => { const w = NAICS[(x.naics || '').slice(0, 2)], kinds = [[x.willful, 'willful'], [x.repeat, 'repeat'], [x.serious, 'serious']].filter(([v]) => v).map(([v, k]) => `${n(v)} ${k}`).join(', ');
    return `<li data-t="${e([x.name, x.city, w, OI[x.type], x.insp].filter(Boolean).join(' ').toLowerCase())}"><span><b>${x.name ? (x.page ? famLink(x.page, x.name) : e(x.name)) : 'name not shown (may be an individual)'}</b> <span class="muted-s">${[x.city ? e(x.city) + (x.fips === undefined ? '' : ', ' + e(x.state)) : x.state ? e(x.state) : '', w || ''].filter(Boolean).join(' · ')}</span><br><span class="muted-s">${e(x.date)} · ${e(OI[x.type] || 'inspection')} · ${x.by === 'S' ? 'state program' : 'federal OSHA'} · ${x.name ? `<a href="${e(oshaUrl(x.insp))}" target="_blank" rel="noopener">inspection ${e(x.insp)} ↗</a>` : `inspection ${e(x.insp)}`}${x.deaths ? ` · <span class="hot">${n(x.deaths)} death${x.deaths === 1 ? '' : 's'} recorded</span>` : ''}${x.open ? ` · ${n(x.open)} not final${x.contested ? ` (${n(x.contested)} contested)` : ''}` : ''}</span></span><span class="count ${x.willful || x.repeat ? 'hot' : ''}">${x.viol ? `${n(x.viol)} violation${x.viol === 1 ? '' : 's'}${kinds ? `<br>${kinds}` : ''}${x.penalty ? `<br>${usd(x.penalty)}` : ''}` : x.closed ? 'none cited' : 'none cited so far'}</span></li>`; };
  const OSHA_NOTE = 'OSHA generally has six months to issue citations, so recent inspections can still get some. A violation counts here as OSHA classed it; some are later dropped or settled, and those marked “not final” still can be. Penalties are the current amounts, not what was paid. A recorded death is not a finding that the employer caused it. OSHA adds deaths long after they happen, so the last year or two are far from complete.';

  // Owners and operators as reported to EPA (FRS), and EPA's formal enforcement cases (ICIS; collector/epa_owners.py).
  const OR = { O: 'owner', P: 'operator', C: 'parent company' };
  const roleText = (r) => [...r].map((c) => OR[c]).join(', ').replace(/, ([^,]*)$/, ' and $1');
  const LAWS = { CAA: 'Clean Air Act', CWA: 'Clean Water Act', RCRA: 'hazardous waste (RCRA)', TSCA: 'toxic substances (TSCA)', CERCLA: 'Superfund (CERCLA)', SDWA: 'Safe Drinking Water Act', EPCRA: 'chemical reporting (EPCRA)', FIFRA: 'pesticides (FIFRA)' };
  const caseUrl = (id) => 'https://echo.epa.gov/enforcement-case-report?id=' + encodeURIComponent(id);
  const casePen = (c) => [c.federal ? usd(c.federal) + ' federal penalty' : '', c.state_local ? usd(c.state_local) + ' state or local penalty' : ''].filter(Boolean).join(' + ');
  const nameLink = (x, pg) => (pg && pg[x] ? `<a href="#company/${e(pg[x])}">${e(x)}</a>` : e(x));
  const parties = (c) => { const p = c.parties || [], o = c.others || 0; return p.length ? p.slice(0, 4).map((x) => nameLink(x, c.pg)).join('; ') + (p.length > 4 ? ` and ${n(p.length - 4)} more` : '') + (o ? ` (and ${n(o)} not named here)` : '') : o ? `${n(o)} part${o === 1 ? 'y' : 'ies'}, not named here (the name isn’t plainly a company’s)` : 'no party given'; };
  const caseRow = (c) => `<li data-t="${e([c.case, ...(c.parties || []), ...(c.at || []).map((x) => x.name), ...(c.laws || []), c.year].filter(Boolean).join(' ').toLowerCase())}"><span><b>${parties(c)}</b> <span class="muted-s"><a href="${e(caseUrl(c.case))}" target="_blank" rel="noopener">EPA case ${e(c.case)} ↗</a>${c.year ? ' · fiscal year ' + e(c.year) : ''}${c.court ? ' · in court' : ''}</span><br><span class="muted-s">${[(c.laws || []).map((l) => e(LAWS[l] || l)).join(', '), c.at && c.at.length ? 'site: ' + c.at.slice(0, 3).map((x) => e(x.name)).join('; ') + (c.at.length > 3 ? ` and ${n(c.at.length - 3)} more here` : '') : '', c.sites > 1 ? `covers ${n(c.sites)} sites` : '', c.settled ? 'settled ' + e(c.settled) : '', c.cost ? usd(c.cost) + ' for required work' : '', c.sep ? usd(c.sep) + ' for environmental projects' : ''].filter(Boolean).join(' · ')}</span></span><span class="count">${casePen(c) || 'no penalty listed'}<br>${e(c.outcome || c.status || 'no outcome recorded')}</span></li>`;
  const CASE_NOTE = 'Formal cases EPA led, from its enforcement case file; most state cases are not in it. Amounts are for the whole case, which can cover several sites and companies, so don’t add them up. Being named in a case is not proof of a violation: some were settled without admitting one, withdrawn or dismissed.';
  const OWN_NOTE = 'As reported to EPA or a state agency. It can be out of date, and one EPA site ID can cover several businesses.';
  const ownHtml = (x) => (x.own ? `<h3 class="fp-sub" style="margin-top:18px">Who runs it, as reported to EPA</h3><ul class="clean">${x.own.slice(0, 8).map((o) => `<li><b>${nameLink(o.name, x.pg)}</b> <span class="muted-s">${roleText(o.roles)} · source: ${e(o.program)}</span></li>`).join('')}</ul>${x.own.length > 8 ? `<p class="muted-s">and ${n(x.own.length - 8)} more on record</p>` : ''}<p class="note">${OWN_NOTE}</p>` : meta.sources.frs_org ? '<p class="muted-s">No company or government owner on record at EPA. Names that may be individuals are not shown.</p>' : '')
    + (x.cases ? `<h3 class="fp-sub" style="margin-top:18px">EPA enforcement cases (${n(x.cases.length)})</h3><ul class="list">${x.cases.slice(0, 10).map(caseRow).join('')}</ul>${x.cases.length > 10 ? `<p class="muted-s">The latest 10 are shown; the county page lists them all.</p>` : ''}<p class="note">${CASE_NOTE}</p>` : '');

  // Discharge readings over limits (EPA ICIS-NPDES, last 3 years): same layout as the pilot's permit cards.
  const over = (v) => `${n(v)}% over`;
  function dmrHtml(x) {
    if (!x.dmr || !x.dmr.length) return (x.programs || '').includes('W') && meta.sources.npdes_eff ? '<p class="note good">No discharge readings over its limits in the last 3 years of reports to EPA.</p>' : '';
    return `<h3 class="fp-sub" style="margin-top:18px">Discharge readings over permit limits</h3>${x.dmr.map((ex) => `<div class="exc"><p class="exc-h"><b class="hot">Permit ${e(ex.id)}: over its limits ${n(ex.exceedances)} time${ex.exceedances === 1 ? '' : 's'}</b> in the last 3 years (${n(ex.months)} month${ex.months === 1 ? '' : 's'})</p>
      <ol class="hist">${ex.parameters.map((p) => `<li><b>${e(p.name)}</b> · ${n(p.count)}× · worst <span class="hot">${over(p.max_pct)}</span>${p.worst ? `<span class="when">${e(p.worst.value)} vs limit ${e(p.worst.limit)} ${e(p.worst.unit || '')} (${e((p.worst.stat || '').toLowerCase())}) · ${e(p.worst.date || '')} · outfall ${e(p.worst.outfall || '?')} · typical ${over(p.median_pct)}</span>` : ''}</li>`).join('')}</ol>
      <a class="rlink" href="${e(ex.url)}" target="_blank" rel="noopener">EPA effluent charts for ${e(ex.id)}</a></div>`).join('')}
      <p class="note">Each is a value the facility itself reported to EPA above its permit limit; the % is EPA’s. Counted once per reported value.</p>`;
  }

  // ------------------------------------------------------------ map cards ----
  function facCard(x, c) {
    const fl = flagList(x);
    T.show(`<p class="eyebrow">EPA-REGULATED SITE · ${e(place(c).toUpperCase())}</p><h2 class="serif">${e(x.name)}</h2>
      <p class="muted-s">${e(x.city || '')}${x.city ? ' · ' : ''}${x.active ? 'Active' : 'Inactive (enforcement history on record)'}${x.major ? ' · major facility' : ''}</p>
      <div class="stats"><div class="stat"><span class="k">Out of compliance</span><span class="v ${x.qtrs_nc >= 4 ? 'warm' : ''}">${n(x.qtrs_nc)}</span><span class="s">of the last 12 quarters</span></div>
        <div class="stat"><span class="k">Responses</span><span class="v">${n((x.informal_5y || 0) + (x.formal_5y || 0))}</span><span class="s">${n(x.informal_5y || 0)} warning, ${n(x.formal_5y)} formal · 5 yrs</span></div>
        <div class="stat"><span class="k">Penalties</span><span class="v">${usd(x.penalties_5y)}</span><span class="s">last 5 years</span></div>
        <div class="stat"><span class="k">Last inspection</span><span class="v sm">${e(x.last_inspection || (x.programs === 'D' ? 'not in EPA data' : 'none'))}</span><span class="s">${!x.last_inspection && x.programs === 'D' ? 'state drinking-water visits aren’t reliably in EPA data' : 'any EPA program'}</span></div></div>
      ${quarterStrip(x)}${x.qtrs_nc || x.status ? complianceNote(x) : ''}
      ${x.penalties_5y ? '<p class="note">Penalties are EPA’s 5-year total for this site. One enforcement action can cover several sites, so don’t add sites together.</p>' : ''}
      ${fl.length ? T.flagsHtml(fl, '', x.level === 2 ? 'high' : 'medium') : ''}
      ${ownHtml(x)}${permitHtml(x)}${dmrHtml(x)}
      <p class="muted-s">EPA programs: ${e(programs(x.programs))}${x.naics ? ' · industry code (NAICS) ' + e(x.naics) : ''}</p>
      <div class="btns"><a class="btn primary" href="${e(dfr(x.frs))}" target="_blank" rel="noopener">EPA facility report ↗</a>${frsBtn(x.frs)}<a class="btn" href="#county/${e(c.fips)}">${e(c.name)} page</a></div>
      ${estNote(x)}${T.recordActions('facility', x.frs, x.name)}${srcLine(['echo'].concat(x.own ? ['frs_org'] : [], x.cases ? ['epa_cases'] : [], x.permits ? ['npdes'] : [], x.dmr ? ['npdes_eff'] : []))}`);
  }
  function mineCard(x, c) {
    T.show(`<p class="eyebrow">MINE · ${e(x.kind.toUpperCase())} · ${e(place(c).toUpperCase())}</p><h2 class="serif">${e(x.name)}</h2>
      <p class="muted-s">${e(x.type || 'Mine')} · ${e(x.status || 'status unknown')}${x.status_date ? ' since ' + e(x.status_date) : ''} · MSHA mine ID ${e(x.id)}</p>
      ${x.operator ? (x.operator_person ? `<p>Operator in MSHA records: ${e(x.operator)} <span class="muted-s">(individual, as named in MSHA records)</span></p>` : `<p>Operated by <b>${opLink(x)}</b></p>`) : ''}${ctlLine(x)}
      <div class="stats"><div class="stat"><span class="k">Safety citations</span><span class="v">${n(x.citations)}</span><span class="s">${x.first_citation ? e(x.first_citation.slice(0, 4)) + '–' + e((x.last_citation || '').slice(0, 4)) : 'none on record'}</span></div>
        <div class="stat"><span class="k">Serious (S&amp;S)</span><span class="v ${x.sig_sub ? 'warm' : ''}">${n(x.sig_sub)}</span><span class="s">likely to cause injury</span></div>
        <div class="stat"><span class="k">Last 5 years</span><span class="v">${n(x.last5)}</span><span class="s">citations issued</span></div>
        <div class="stat"><span class="k">Penalties paid</span><span class="v">${usd(x.paid)}</span><span class="s">of ${usd(x.proposed)} proposed</span></div></div>
      <p class="note">All owners over the mine's life. Operator citations only; vacated and contractor citations left out. ${x.operators_ever > 1 ? `This mine has had ${n(x.operators_ever)} operators.` : ''}</p>
      <div class="btns"><a class="btn primary" href="${MSHA_LOOKUP}" target="_blank" rel="noopener">Look up on MSHA ↗</a><a class="btn" href="#county/${e(c.fips)}">${e(c.name)} page</a></div>
      ${estNote(x)}${T.recordActions('mine', x.id, x.name)}${srcLine(['msha_mines', 'msha_history', 'msha_viol'])}`);
  }
  function triCard(x, c) {
    T.show(`<p class="eyebrow">TOXIC RELEASE REPORTER · ${e(place(c).toUpperCase())}</p><h2 class="serif">${e(x.name)}</h2>
      <p class="muted-s">${e(x.city || '')} · TRI ID ${e(x.tri)}</p>
      ${x.parent ? `<p>Parent company reported to EPA: <b><a href="#company/p-${e(famSlug(x.parent))}">${e(x.parent)}</a></b> <span class="muted-s">· every facility reporting it, all states</span></p>` : '<p class="muted-s">No parent company reported.</p>'}
      ${x.foreign_parent ? `<p>Foreign parent reported: <b>${e(x.foreign_parent)}</b></p>` : ''}
      <div class="stats"><div class="stat"><span class="k">Released ${e(x.year)}</span><span class="v">${lbs(x.lbs)}</span><span class="s">${n(x.chemicals)} chemicals</span></div>
        <div class="stat"><span class="k">To air</span><span class="v">${lbs(x.air)}</span></div><div class="stat"><span class="k">To water</span><span class="v">${lbs(x.water)}</span></div>
        <div class="stat"><span class="k">Carcinogens</span><span class="v ${x.carcinogen_lbs ? 'warm' : ''}">${lbs(x.carcinogen_lbs)}</span><span class="s">${x.pfas ? 'reports PFAS' : ''}</span></div></div>
      <p class="note">Self-reported by the facility to EPA. The total counts releases on site and amounts sent elsewhere for disposal. Releases are legal unless they break a permit: these are amounts, not violations.</p>
      <div class="btns">${x.frs ? `<a class="btn primary" href="${e(dfr(x.frs))}" target="_blank" rel="noopener">EPA facility report ↗</a>${frsBtn(x.frs)}` : ''}<a class="btn" href="#county/${e(c.fips)}">${e(c.name)} page</a></div>
      ${estNote(x)}${T.recordActions('tri', x.tri, x.name)}${srcLine(['tri'])}`);
  }

  // A drinking-water system and the area it serves. `here`: other systems mapped at the same spot.
  const WATER_COLORS = ['#4FC3D3', '#E3A44E', '#EE7D67'];
  const waterDfr = (id) => 'https://echo.epa.gov/detailed-facility-report?fid=' + encodeURIComponent(id) + '&sys=SDWIS';
  function areaNote(a) {
    if (!a) return 'EPA’s national map has no service area for this system.';
    return (a[3] === 1 ? 'This boundary is <b>EPA’s estimate</b>, from a computer model. The real edge can differ.'
      : a[3] === 0 ? 'This boundary was drawn from the water system’s, state’s or local records, as collected by EPA.' : 'EPA’s map doesn’t say where this boundary comes from.')
      + ' It is simplified for the map. To be sure who supplies your home, check your water bill.';
  }
  function waterCard(x, counties, here) {
    selectWater(x.pwsid);
    T.show(`<p class="eyebrow">DRINKING WATER SYSTEM · ${e(counties.map(place).join(' · ').toUpperCase())}</p><h2 class="serif">${e(x.name)}</h2>
      <p class="muted-s">Serves homes year-round · ${x.population ? n(x.population) + ' people · ' : ''}${e(x.source || 'source not stated')} · system ID ${e(x.pwsid)}</p>
      <div class="stats"><div class="stat"><span class="k">Health-based violations</span><span class="v ${x.health_last5 ? 'warm' : ''}">${n(x.health_last5)}</span><span class="s">last 5 years · ${n(x.health)} on record</span></div>
        <div class="stat"><span class="k">All violations</span><span class="v">${n(x.last5)}</span><span class="s">last 5 years · ${n(x.violations)} on record</span></div>
        <div class="stat"><span class="k">Lead and copper rule</span><span class="v">${n(x.lead_copper)}</span><span class="s">violations on record</span></div>
        <div class="stat"><span class="k">Not yet resolved</span><span class="v">${n(x.open)}</span><span class="s">open or being addressed, in EPA’s records</span></div></div>
      <p class="note">Health-based means a contaminant over its limit or a treatment failure. The others are missed or late tests, samples or reports.${x.latest ? ' Latest violation began ' + e(x.latest) + '.' : ''} No violation on record doesn’t prove the water is safe.</p>
      <p class="note">${areaNote(x.area)}</p>
      ${here && here.length ? `<p class="muted-s">Also mapped at this spot:</p><ul class="natlist">${here.map((w) => `<li><button type="button" data-nwk="${e(w.k)}" data-nwf="${e(w.f)}"><span>${e(w.name)}</span><span class="count ${w.hb ? 'hot' : ''}">${n(w.hb)} health-based</span></button></li>`).join('')}</ul>` : ''}
      <div class="btns"><a class="btn primary" href="${e(waterDfr(x.pwsid))}" target="_blank" rel="noopener">EPA water system report ↗</a>${counties.slice(0, 3).map((c) => `<a class="btn" href="#county/${e(c.fips)}">${e(c.name)} page</a>`).join('')}</div>
      ${T.recordActions('water', x.pwsid, x.name)}${srcLine(['sdwa', 'cws_areas'])}`);
  }
  let waterHere = [];                       // systems under the last tap: [{k, f, hb, name}]
  function selectWater(k) { const m = T.map; if (m && m.getLayer('nat-water-sel')) m.setFilter('nat-water-sel', ['==', ['get', 'k'], k || '']); }
  async function openWater(k, f) {
    const fs = String(f).split(','), d = await county(fs[0]), x = d.water.find((w) => w.pwsid === k);
    if (x) waterCard(x, fs.map((i) => byFips[i]).filter(Boolean), waterHere.filter((w) => w.k !== k));
  }

  // ------------------------------------------------------------ map layers ----
  const loaded = new Map();                 // fips -> county data currently drawn
  let busy = false, again = false;
  function feats(list, kind) {
    const out = [];
    for (const [f, d] of loaded) {
      if (PILOT[f]) continue;               // the pilot counties keep their richer layers
      for (const x of d[kind]) if (x.loc_ok && x.lon != null) out.push({ type: 'Feature', geometry: { type: 'Point', coordinates: [x.lon, x.lat] },
        properties: { f, k: kind === 'fac' ? x.frs : kind === 'mines' ? x.id : x.tri, level: x.level || 0, active: x.active ? 1 : (x.status === 'Active' ? 1 : 0), cites: x.citations || 0, lbs: x.lbs || 0 } });
    }
    return { type: 'FeatureCollection', features: out };
  }
  function redraw() {
    T.map.getSource('nat-fac').setData(feats(loaded, 'fac'));
    T.map.getSource('nat-mines').setData(feats(loaded, 'mines'));
    T.map.getSource('nat-tri').setData(feats(loaded, 'tri'));
  }
  async function refresh() {
    if (busy) { again = true; return; }
    busy = true;
    try {
      const m = T.map, z = m.getZoom();
      if (tiles()) {                        // national tiles: the map library loads what's on screen by itself
        for (const id of ['nat-fac', 'nat-mines', 'nat-tri']) m.setLayoutProperty(id, 'visibility', z >= dotZ() && layerOn[id] ? 'visible' : 'none');
        m.setLayoutProperty('nat-cty', 'visibility', (z < TILE_Z || byDots()) && layerOn['nat-cty'] ? 'visible' : 'none');
        for (const id of ['nat-ej', 'nat-ej-line']) if (m.getLayer(id)) m.setLayoutProperty(id, 'visibility', layerOn['nat-ej'] ? 'visible' : 'none');
        for (const id of WATER_LAYERS) if (m.getLayer(id)) m.setLayoutProperty(id, 'visibility', layerOn['nat-water'] ? 'visible' : 'none');
        return;
      }
      const showPts = z >= 8;
      for (const id of ['nat-fac', 'nat-mines', 'nat-tri']) if (m.getLayer(id)) m.setLayoutProperty(id, 'visibility', showPts && layerOn[id] ? 'visible' : 'none');
      m.setLayoutProperty('nat-cty', 'visibility', (!showPts || byDots()) && layerOn['nat-cty'] ? 'visible' : 'none');
      if (!showPts) return;
      const b = m.getBounds(), cen = m.getCenter();
      const want = idx.filter((c) => { const pad = c.radius_km / 80; return c.lon > b.getWest() - pad && c.lon < b.getEast() + pad && c.lat > b.getSouth() - pad && c.lat < b.getNorth() + pad; })
        .sort((a, c) => Math.hypot(a.lon - cen.lng, a.lat - cen.lat) - Math.hypot(c.lon - cen.lng, c.lat - cen.lat)).slice(0, 24);
      const keep = new Set(want.map((c) => c.fips));
      for (const f of [...loaded.keys()]) if (!keep.has(f)) loaded.delete(f);
      const got = await Promise.all(want.filter((c) => !loaded.has(c.fips)).map((c) => county(c.fips).then((d) => [c.fips, d]).catch(() => null)));
      for (const g of got) if (g && keep.has(g[0])) loaded.set(g[0], g[1]);
      redraw();
    } finally { busy = false; if (again) { again = false; refresh(); } }
  }
  const layerOn = { 'nat-cty': true, 'nat-fac': true, 'nat-mines': true, 'nat-tri': true, 'nat-ej': false, 'nat-water': false };
  const WATER_LAYERS = ['nat-water', 'nat-water-line', 'nat-water-est', 'nat-water-sel'];
  const TILE_Z = 6;                         // with tiles: county dots below this zoom, records from it
  const tiles = () => !!(meta.tiles && meta.tiles.points && window.pmtiles);
  const tileUrl = (t) => 'pmtiles://' + new URL('nat/' + t.file, location.href).href;
  const EJ_COLORS = ['#1E2630', '#33505E', '#7E8A6A', '#D9963F', '#EE7D67'];
  function ejCard(x, c) {
    T.show(`<p class="eyebrow">NEIGHBORHOOD · OPEN EJ SCORE · ${e(place(c).toUpperCase())}</p><h2 class="serif">${e(bgName(x.geoid))}</h2>
      <ul class="natlist">${ejRow(x, c.state).replace('<details>', '<details open>')}</ul>
      <p class="note">Our own open formula, not EPA’s EJScreen. It counts records near where people live, not exposure or illness. Census figures are estimates with margins of error.</p>
      <div class="btns"><a class="btn primary" href="#county/${e(c.fips)}">${e(c.name)} page</a><a class="btn" href="#how-ej">How it works</a></div>
      ${srcLine(['echo', 'tri', 'msha_viol', 'sdwa', 'cws_areas', 'cenpop', 'acs_c17002', 'acs_b01001'])}`);
  }
  // ------------------------------------------------------------ map choices: color counties by, state, topics ----
  // Totals per county come from nat/cty.json (collector/county_index.py), read when a choice first needs them.
  // [group, menu name, what the number is, source keys, per-resident view makes sense, dollars]
  const BY = {
    epa_high: ['Environment', 'High-priority silence flags', 'high-priority silence flags on EPA sites', ['echo'], 0],
    epa_cases: ['Environment', 'EPA enforcement cases', 'EPA enforcement cases at sites here, all years on file', ['epa_cases'], 1],
    epa_over: ['Environment', 'Discharges over permit limits', 'discharge readings over limits, about the last 3 years', ['npdes_eff'], 0],
    water_health: ['Environment', 'Drinking water violations', 'health-based drinking water violations, last 5 years', ['sdwa'], 0],
    tri_lbs: ['Environment', 'Toxic releases', 'pounds of toxic releases, latest year each site reported', ['tri'], 0],
    mine_cites: ['Mining and energy', 'Mine safety citations', 'mine safety citations, all years on file', ['msha_viol'], 0],
    wells: ['Mining and energy', 'Oil and gas wells', 'oil and gas wells, plugged ones included', [], 0],
    orphans: ['Mining and energy', 'Orphaned oil and gas wells', 'orphaned oil and gas wells', [], 0],
    power_mw: ['Mining and energy', 'Power plant size', 'megawatts of power plants that can run', ['eia860'], 0],
    power_co2: ['Mining and energy', 'Power plant carbon dioxide', 'US tons of carbon dioxide from power plants in a year', ['egrid'], 0],
    power_new: ['Mining and energy', 'Power plants planned', 'megawatts of power plants planned or being built', ['eia860'], 0],
    spills: ['Mining and energy', 'Pipeline spills and accidents', 'pipeline spills and accidents reported since 2010', ['phmsa_inc'], 0],
    spill_bbl: ['Mining and energy', 'Pipeline oil and fuel spilled', 'barrels of oil, fuel and other liquids spilled from pipelines since 2010', ['phmsa_inc'], 0],
    nuke: ['Mining and energy', 'Nuclear sites', 'nuclear sites', ['nrc_list'], 0],
    ...Object.assign({}, ...XL.map(([, x]) => x.by)),
    osha_serious: ['Workers', 'Serious safety violations', 'serious workplace safety violations, last 10 years', ['osha_viol'], 1],
    osha_deaths: ['Workers', 'Worker deaths investigated', 'worker deaths in OSHA investigations, last 10 years', ['osha_inj'], 1],
    wage_back: ['Workers', 'Back pay owed', 'back pay found owed to workers, last 10 years', ['whd'], 1, 1],
    wage_workers: ['Workers', 'Workers owed back pay', 'workers found owed back pay, last 10 years', ['whd'], 1],
    care_serious: ['Health care', 'Serious nursing home citations', 'nursing home citations for actual harm or immediate jeopardy, last 3 years', ['nh_cite'], 1],
    care_fined: ['Health care', 'Nursing home fines', 'nursing home fines, last 3 years', ['nh_fine'], 1, 1],
  };
  const BY_COLORS = ['#5A6270', '#4C7F96', '#A3A96A', '#E3A44E', '#EE7D67'], MIN_POP = 1000;
  let by = 'epa_high', perCap = false, stSel = '', flagsOnly = false, ctyCols = null, tip = null, byRun = 0;
  const inState = () => (stSel ? idx.filter((c) => c.state === stSel) : idx);
  const loadCty = () => ctyCols || (ctyCols = natJSON('nat/cty.json').then((d) => { for (const r of d.rows) { const o = obj(d.cols, r); if (byFips[o.fips]) byFips[o.fips].by = o; } })
    .catch((err) => { ctyCols = null; throw err; }));
  const byRate = () => perCap && !!BY[by][4];
  function byVal(c) {                       // null: no data here; undefined: too few residents for a fair rate
    const v = by === 'epa_high' ? c.epa_high : c.by ? c.by[by] : null;
    if (v == null || !byRate()) return v == null ? null : v;
    return c.by.pop >= MIN_POP ? (v / c.by.pop) * 1e4 : undefined;
  }
  const byFmt = (v) => { const t = byRate() && v < 10 && v > 0 ? (v < 0.1 ? 'under 0.1' : v.toFixed(1)) : Math.round(v).toLocaleString('en-US'); return BY[by][5] ? '$' + t : t; };
  const nice = (v) => { if (byRate() && v < 10) return Math.max(0.1, Math.round(v * 10) / 10); const p = Math.pow(10, Math.max(0, Math.floor(Math.log10(v)) - 1)); return Math.max(1, Math.round(v / p) * p); };
  // Colors compare the whole country, whatever state is picked: half the counties with any are in the first color, then 30%, 15% and the top 5%.
  function byBreaks() {
    const v = idx.map(byVal).filter((x) => x > 0).sort((a, b) => a - b); if (!v.length) return [];
    return [...new Set([0.5, 0.8, 0.95].map((q) => nice(v[Math.floor(q * (v.length - 1))])))].filter((t) => t > v[0]);
  }
  function countyFeats(br) {
    return { type: 'FeatureCollection', features: idx.map((c) => { const v = br ? byVal(c) : 0;
      return { type: 'Feature', geometry: { type: 'Point', coordinates: [c.lon, c.lat] }, properties: { f: c.fips, s: c.state, epa: c.epa, high: c.epa_high, mines: c.mines,
        k: v == null ? -1 : v > 0 ? 1 + br.filter((t) => v >= t).length : 0 } }; }) };
  }
  const CTY_COLOR = ['step', ['get', 'high'], '#33505E', 5, '#A87A70', 25, '#EE7D67'], CTY_SIZE = ['interpolate', ['linear'], ['sqrt', ['get', 'epa']], 0, 2, 30, 5, 120, 14];
  const bySize = (m) => ['match', ['get', 'k'], -1, 1.6 * m, 0, 1.8 * m, 1, 2.8 * m, 2, 4 * m, 3, 5.6 * m, 7.6 * m];
  const byDots = () => by !== 'epa_high';   // a county total is picked: the counties stay on when zoomed in, and the single records wait until COLOR_Z so they don't bury the colors
  const COLOR_Z = 8, dotZ = () => (byDots() ? COLOR_Z : TILE_Z);
  async function paintCounties() {
    const m = T.map, run = ++byRun, lg = document.getElementById('mfLegend'), rl = document.getElementById('mfRate'), on = byDots();
    rl.hidden = !on || !BY[by][4];
    if (on) {
      try { lg.innerHTML = '<p class="muted-s">Loading…</p>'; await loadCty(); }
      catch (err) { if (run === byRun) { lg.innerHTML = '<p class="muted-s">These totals didn’t load. Pick again to retry.</p>'; } return; }
      if (run !== byRun) return;            // another choice was made while this one loaded
    }
    const br = on ? byBreaks() : null, col = (i) => BY_COLORS[br.length < 3 && i ? i + 3 - br.length : i];
    m.getSource('nat-cty').setData(countyFeats(br));
    m.setLayoutProperty('nat-cty', 'circle-sort-key', on ? ['get', 'k'] : 0);
    m.setPaintProperty('nat-cty', 'circle-color', on ? ['match', ['get', 'k'], -1, 'rgba(0,0,0,0)', 0, col(0), 1, col(1), 2, br.length > 0 ? col(2) : col(1), 3, br.length > 1 ? col(3) : col(1), BY_COLORS[4]] : CTY_COLOR);
    m.setPaintProperty('nat-cty', 'circle-radius', on ? ['interpolate', ['linear'], ['zoom'], 3, bySize(1), 6, bySize(1.7), 10, bySize(3)] : CTY_SIZE);
    m.setPaintProperty('nat-cty', 'circle-stroke-color', on ? ['match', ['get', 'k'], -1, '#4A525E', '#0A0C0F'] : '#0A0C0F');
    const dot = (c, t, hollow) => `<span><i class="dot" style="${hollow ? 'box-shadow:inset 0 0 0 1px #6B7482' : 'background:' + c}"></i>${t}</span>`;
    if (!on) { mapKey(''); lg.innerHTML = `<div class="mfkey">${dot('#33505E', '0 to 4')}${dot('#A87A70', '5 to 24')}${dot('#EE7D67', '25 or more')}</div><p class="muted-s">High-priority silence flags in the county. A bigger dot has more EPA sites.</p>`; await refresh(); return; }
    const vals = idx.map(byVal), whole = !byRate(), lo = Math.min(...vals.filter((v) => v > 0)), steps = [lo, ...br];
    const range = (i) => { const a = steps[i], b = steps[i + 1];
      if (b == null) return i ? `${byFmt(a)} or more` : byFmt(a);
      return whole && !BY[by][5] && a >= 1 ? (b - 1 <= a ? byFmt(a) : `${byFmt(a)} to ${byFmt(b - 1)}`) : i ? `${byFmt(a)} to under ${byFmt(b)}` : `under ${byFmt(b)}`; };
    const ix = meta.county_index.states[by], few = vals.some((v) => v === undefined);
    const gap = ix ? `Only these states’ files ${by === 'orphans' ? 'mark orphaned wells' : 'are in'}: ${andList(ix.map((s) => STATES[s]))}. Everywhere else is “no data”, not zero.` : '';
    const mix = by.startsWith('care') || by.startsWith('osha') || by === 'mine_cites' ? 'More inspections can also mean more found.' : by === 'wage_back' || by === 'wage_workers' ? 'Only cases the Labor Department looked into.' : by === 'power_co2' ? 'Plants EPA gives no figure for add nothing.' : by === 'power_new' ? 'Some planned plants are never built.' : by === 'spill_bbl' ? 'Some of it was recovered.' : XL.map(([, x]) => (x.mix || {})[by] || '').join('');
    const key = `<div class="mfkey">${vals.some((v) => v === 0) ? dot(col(0), 'none') : ''}${steps.map((s, i) => dot(col(i + 1), range(i))).join('')}${vals.some((v) => v === null) ? dot('', 'no data', 1) : ''}${few ? dot('', `under ${n(MIN_POP)} residents`, 1) : ''}</div>`;
    mapKey(`<b>${e(BY[by][1])}${byRate() ? ' per 10,000 residents' : ''}</b>${key}`);
    lg.innerHTML = `${key}
      <p class="muted-s">${e(cap(BY[by][2]))}${byRate() ? ', per 10,000 residents' : ''}. ${gap} ${byRate() ? '' : 'Places with more people or industry usually show more.'} ${mix} It counts records, not blame.</p>
      <details><summary class="muted-s">Source${ix && ix.length > 1 ? 's' : ''}</summary>${srcLine(ix ? ix.map((s) => 'wells_' + s.toLowerCase()) : BY[by][3])}</details> <a class="muted-s" href="#how-colors">How the colors work</a>`;
    await refresh();
  }
  const view = () => {                      // the picked state, or the country
    if (!stSel) { T.map.jumpTo({ center: [-96.5, 38.5], zoom: 3.6 }); return; }
    const box = [180, 90, -180, -90];
    for (const c of inState()) { const y = c.radius_km / 111, x = y / Math.cos(c.lat * Math.PI / 180), lon = c.lon > 100 ? c.lon - 360 : c.lon;   // Alaska's last islands lie past the date line
      box[0] = Math.min(box[0], lon - x); box[1] = Math.min(box[1], c.lat - y); box[2] = Math.max(box[2], lon + x); box[3] = Math.max(box[3], c.lat + y); }
    T.map.fitBounds([[box[0], box[1]], [box[2], box[3]]], { padding: 24, duration: 0, maxZoom: byDots() ? COLOR_Z - 0.1 : 24 });
  };
  function mapKey(html) {                   // the same key on the map itself: the panel can be off screen
    const box = T.map.getContainer(); let k = box.querySelector('.mapkey');
    if (!k && html) { k = document.createElement('div'); k.className = 'mapkey'; box.appendChild(k); }
    if (k) { k.innerHTML = html; k.hidden = !html; }
  }
  function showMap() {                      // on a phone or a narrow window the panel is below the map: go back up to see what changed
    const b = T.map.getContainer().getBoundingClientRect();
    if (Math.min(b.bottom, window.innerHeight) - Math.max(b.top, 0) < b.height / 2) T.map.getContainer().scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  function countyTip(c) {
    const v = byVal(c), what = by === 'epa_high' ? `${n(c.epa_high)} high-priority silence flag${c.epa_high === 1 ? '' : 's'}, ${n(c.epa)} EPA site${c.epa === 1 ? '' : 's'}`
      : v === null ? 'no data for this county' : v === undefined ? 'too few residents for a fair rate' : `${byFmt(v)}${byRate() ? ' per 10,000 residents' : ''}`;
    return `<b>${e(place(c))}</b><br>${by === 'epa_high' ? '' : e(BY[by][1]) + ': '}${e(what)}`;
  }
  // One state at a time: every national layer, and the Harlan and Flint detail, keep only that state's records.
  function applyFilters() {
    const m = T.map, code = stSel && (inState()[0] || {}).fips.slice(0, 2);
    const one = code && ['==', ['slice', ['get', 'f'], 0, 2], code], any = code && ['in', ',' + code, ['concat', ',', ['get', 'f']]];     // a water area can lie in several counties
    const set = (id, ...fs) => { if (!m.getLayer(id)) return; const f = fs.filter(Boolean); m.setFilter(id, f.length > 1 ? ['all', ...f] : f[0] || null); };
    for (const id of ['nat-cty', 'nat-mines', 'nat-tri', 'nat-ej', 'nat-ej-line']) set(id, one);
    set('nat-fac', one, flagsOnly && ['==', ['get', 'level'], 2]);
    set('nat-water', any); set('nat-water-line', ['!=', ['get', 'm'], 1], any); set('nat-water-est', ['==', ['get', 'm'], 1], any);
    if (T.pilotState) T.pilotState(stSel);
  }
  function pickState(s, move) {
    stSel = s; applyFilters(); const sel = document.getElementById('mfState'); if (sel) sel.value = s;
    if (!move) return;
    showMap();
    view();
  }
  NAT.clearState = () => { if (stSel && T.map.getLayer('nat-cty')) pickState('', false); };      // going to one place must not land on a map filtered to another state
  function buildPanel(useTiles) {
    const box = $l(), pilot = [...box.children], have = (k) => k === 'epa_high' || !!(meta.county_index && meta.county_index.cols.includes(k)), keys = Object.keys(BY).filter(have);
    const layer = (id, name, c) => `<label><input type="checkbox" data-nat="${id}" ${layerOn[id] ? 'checked' : ''}>${e(name)} <span class="count">${c}</span></label>`;
    const chips = (g) => { const k = keys.filter((x) => BY[x][0] === g); return k.length > 1 || (k.length && g !== 'Environment') ? `<div class="mfchips" role="group" aria-label="${e(g)}: color counties by">${k.map((x) => `<button type="button" data-by="${x}" aria-pressed="${x === by}">${e(BY[x][1])}</button>`).join('')}</div>` : ''; };
    const group = (g, html) => (html || chips(g) ? `<p class="eyebrow natsep">${g.toUpperCase()}</p>${html}${chips(g)}` : '');
    const env = layer('nat-fac', 'EPA-regulated sites', n(meta.stats.epa.listed)) + '<div id="mfFlag"></div>' + layer('nat-tri', 'Toxic release reporters', n(meta.stats.tri.facilities))
      + (useTiles && meta.tiles.water ? layer('nat-water', 'Drinking water service areas', n(meta.tiles.features && meta.tiles.features.water))
        + `<div class="ejlegend">${['no health-based violations, 5 yrs', '1 to 4', '5 or more'].map((t, i) => `<span><i style="background:${WATER_COLORS[i]}"></i>${t}</span>`).join('')}<span>dashed edge: EPA’s estimate</span></div>` : '')
      + (useTiles && meta.tiles.ej ? layer('nat-ej', 'Neighborhoods: Open EJ Score', n(meta.stats.ej.block_groups))
        + `<div class="ejlegend">${EJ_COLORS.map((c, i) => `<span><i style="background:${c}"></i>${i * 20}–${i * 20 + 20}</span>`).join('')}</div>` : '');
    box.innerHTML = `<label class="mfs" for="mfState">State</label><select id="mfState"><option value="">Every state</option>${[...new Set(idx.map((c) => c.state))].sort((a, b) => (STATES[a] || a).localeCompare(STATES[b] || b)).map((s) => `<option value="${e(s)}">${e(STATES[s] || s)}</option>`).join('')}</select>
      ${layer('nat-cty', 'County dots', n(idx.length))}
      ${keys.length > 1 ? `<label class="mfs" for="mfBy">Color counties by</label><select id="mfBy">${[...new Set(keys.map((k) => BY[k][0]))].map((g) => `<optgroup label="${e(g)}">${keys.filter((k) => BY[k][0] === g).map((k) => `<option value="${k}">${e(BY[k][1])}</option>`).join('')}</optgroup>`).join('')}</select>` : ''}
      <label id="mfRate" hidden><input type="checkbox" id="mfPer">Per 10,000 residents</label>
      <div id="mfLegend" aria-live="polite"></div>
      ${group('Environment', env)}${group('Mining and energy', layer('nat-mines', 'Mines', n(meta.stats.mines.mines)))}${group('Workers', '')}${group('Health care', '')}
      <p class="muted-s">${useTiles ? 'Zoom in for every site (the most serious show first) and for neighborhood colors.' : 'Zoom in to see sites.'} The buttons color the county dots. Data built ${e(meta.built)}.</p>
      <details class="mfpilot"><summary>Harlan County and Flint: extra detail</summary></details>`;
    const flag = pilot.find((x) => x.classList.contains('flagonly'));      // app.js's own choices keep working where they are put
    for (const x of pilot) (x === flag ? document.getElementById('mfFlag') : box.querySelector('.mfpilot')).appendChild(x);
    flagsOnly = !!(flag && flag.querySelector('input').checked);
    const choose = (k) => { by = k; const s = document.getElementById('mfBy'); if (s) s.value = k;
      box.querySelectorAll('[data-by]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.by === k)));
      if (!layerOn['nat-cty']) { layerOn['nat-cty'] = true; box.querySelector('[data-nat="nat-cty"]').checked = true; }
      if (T.pilotZoom) T.pilotZoom(dotZ());
      if (byDots() && T.map.getZoom() >= COLOR_Z - 1) view();             // too close in to compare counties
      showMap(); return paintCounties(); };
    box.addEventListener('click', (ev) => { const b = ev.target.closest('[data-by]'); if (b) choose(b.dataset.by === by ? 'epa_high' : b.dataset.by); });
    box.addEventListener('change', (ev) => { const t = ev.target;
      if (t.id === 'mfState') return pickState(t.value, true);
      if (t.id === 'mfBy') return choose(t.value);
      if (t.id === 'mfPer') { perCap = t.checked; return paintCounties(); }
      if (t.id === 'flagOnly') { flagsOnly = t.checked; return applyFilters(); }
      const id = t.dataset.nat; if (!id) return; layerOn[id] = t.checked; refresh();
      const twin = { 'nat-fac': 'facilities', 'nat-mines': 'mines', 'nat-tri': 'tri' }[id], cb = twin && box.querySelector(`[data-l="${twin}"]`);   // Harlan and Flint's own dots follow
      if (cb && cb.checked !== t.checked) { cb.checked = t.checked; cb.dispatchEvent(new Event('change', { bubbles: true })); } });
    T.map.on('mousemove', 'nat-cty', (ev) => { const c = byFips[ev.features[0].properties.f]; if (!c) return;
      tip = tip || new maplibregl.Popup({ closeButton: false, closeOnClick: true, className: 'mftip', maxWidth: '260px' }); tip.setLngLat([c.lon, c.lat]).setHTML(countyTip(c)).addTo(T.map); });
    T.map.on('mouseleave', 'nat-cty', () => { if (tip) tip.remove(); });
    paintCounties(); if (flagsOnly) applyFilters();
  }
  function addLayers() {
    const m = T.map;
    const useTiles = tiles();
    if (useTiles && !NAT._proto) { NAT._proto = new pmtiles.Protocol(); maplibregl.addProtocol('pmtiles', NAT._proto.tile); }
    m.addSource('nat-cty', { type: 'geojson', data: countyFeats(null) });
    const src = {};                          // layer id -> source (+ source-layer when tiled)
    if (useTiles) {
      m.addSource('nat-pts', { type: 'vector', url: tileUrl(meta.tiles.points), attribution: 'EPA ECHO · MSHA · EPA TRI' });
      for (const [id, sl] of [['nat-fac', 'fac'], ['nat-mines', 'mines'], ['nat-tri', 'tri']]) src[id] = { source: 'nat-pts', 'source-layer': sl };
    } else {
      for (const id of ['nat-fac', 'nat-mines', 'nat-tri']) { m.addSource(id, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } }); src[id] = { source: id }; }
    }
    const before = m.getLayer('mines') ? 'mines' : undefined;   // national points sit under the pilot layers
    if (useTiles && meta.tiles.ej) {
      m.addSource('nat-ej', { type: 'vector', url: tileUrl(meta.tiles.ej), attribution: 'US Census Bureau' });
      const under = m.getLayer('ej') ? 'ej' : before;
      m.addLayer({ id: 'nat-ej', type: 'fill', source: 'nat-ej', 'source-layer': 'ej', minzoom: TILE_Z, layout: { visibility: 'none' }, paint: {
        'fill-color': ['case', ['==', ['get', 'score'], null], '#14181E', ['step', ['get', 'score'], EJ_COLORS[0], 20, EJ_COLORS[1], 40, EJ_COLORS[2], 60, EJ_COLORS[3], 80, EJ_COLORS[4]]],
        'fill-opacity': 0.55 } }, under);
      m.addLayer({ id: 'nat-ej-line', type: 'line', source: 'nat-ej', 'source-layer': 'ej', minzoom: 9, layout: { visibility: 'none' },
        paint: { 'line-color': '#0A0C0F', 'line-width': 0.6, 'line-opacity': 0.7 } }, under);
      m.on('click', 'nat-ej', async (ev) => {
        if (m.queryRenderedFeatures(ev.point).some((f) => f.layer.type === 'circle' || f.layer.id === 'ej' || f.layer.id === 'nat-water')) return;   // a record, a water area or the pilot score on top wins
        const p = ev.features[0].properties, d = await county(p.f), x = d.ej.find((r) => r.geoid === p.g);
        if (x) ejCard(x, byFips[p.f] || d);
      });
    }
    if (useTiles && meta.tiles.water) {
      m.addSource('nat-water', { type: 'vector', url: tileUrl(meta.tiles.water), attribution: 'EPA water service areas' });
      const w = { source: 'nat-water', 'source-layer': 'water', minzoom: TILE_Z };
      const color = ['step', ['get', 'hb'], WATER_COLORS[0], 1, WATER_COLORS[1], 5, WATER_COLORS[2]];
      m.addLayer({ id: 'nat-water', type: 'fill', ...w, layout: { visibility: 'none', 'fill-sort-key': ['get', 'o'] }, paint: { 'fill-color': color, 'fill-opacity': ['case', ['==', ['get', 'm'], 1], 0.2, 0.34] } }, before);
      m.addLayer({ id: 'nat-water-line', type: 'line', ...w, minzoom: 8, filter: ['!=', ['get', 'm'], 1], layout: { visibility: 'none' }, paint: { 'line-color': color, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.5, 11, 1.6] } }, before);
      m.addLayer({ id: 'nat-water-est', type: 'line', ...w, minzoom: 8, filter: ['==', ['get', 'm'], 1], layout: { visibility: 'none' }, paint: { 'line-color': color, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.7, 11, 1.4], 'line-dasharray': [3, 2] } }, before);
      m.addLayer({ id: 'nat-water-sel', type: 'line', ...w, filter: ['==', ['get', 'k'], ''], layout: { visibility: 'none' }, paint: { 'line-color': '#FFFFFF', 'line-width': 2.4 } }, before);
      m.on('click', 'nat-water', async (ev) => {
        if (m.queryRenderedFeatures(ev.point).some((f) => f.layer.type === 'circle' || f.layer.id === 'ej')) return;   // a record or the pilot score on top wins
        const by = new Map(ev.features.map((f) => [f.properties.k, f.properties]));
        const at = [...by.values()].sort((a, b) => b.o - a.o).slice(0, 12);                                             // smallest area first
        waterHere = (await Promise.all(at.map(async (p) => { const d = await county(p.f.split(',')[0]), x = d.water.find((r) => r.pwsid === p.k); return x && { k: p.k, f: p.f, hb: p.hb, name: x.name }; }))).filter(Boolean);
        if (waterHere.length) openWater(waterHere[0].k, waterHere[0].f);
      });
      document.addEventListener('click', (ev) => { const b = ev.target.closest && ev.target.closest('[data-nwk]'); if (b) openWater(b.dataset.nwk, b.dataset.nwf); });
    }
    m.addLayer({ id: 'nat-cty', type: 'circle', source: 'nat-cty', paint: {
      'circle-color': CTY_COLOR,
      'circle-radius': CTY_SIZE,
      'circle-opacity': 0.75, 'circle-stroke-color': '#0A0C0F', 'circle-stroke-width': 0.6 } }, before);
    m.addLayer({ id: 'nat-fac', type: 'circle', ...src['nat-fac'], layout: { visibility: 'none', 'circle-sort-key': ['get', 'level'] }, paint: {
      'circle-color': ['match', ['get', 'level'], 2, '#EE7D67', 1, '#A87A70', ['case', ['==', ['get', 'active'], 1], '#86B6CC', '#4A525E']],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 8, ['match', ['get', 'level'], 2, 4, 1, 3, 1.6], 13, ['match', ['get', 'level'], 2, 8, 1, 6, 4]],
      'circle-opacity': 0.85, 'circle-stroke-color': '#0A0C0F', 'circle-stroke-width': 0.6 } }, before);
    m.addLayer({ id: 'nat-tri', type: 'circle', ...src['nat-tri'], layout: { visibility: 'none' }, paint: {
      'circle-color': '#C39BD3', 'circle-radius': ['interpolate', ['linear'], ['zoom'], 6, ['interpolate', ['linear'], ['sqrt', ['get', 'lbs']], 0, 1.5, 1000, 2.5, 4000, 4.5], 10, ['interpolate', ['linear'], ['sqrt', ['get', 'lbs']], 0, 3, 1000, 7, 4000, 14]],
      'circle-opacity': 0.85, 'circle-stroke-color': '#0A0C0F', 'circle-stroke-width': 1 } }, before);
    m.addLayer({ id: 'nat-mines', type: 'circle', ...src['nat-mines'], layout: { visibility: 'none', 'circle-sort-key': ['get', 'cites'] }, paint: {
      'circle-color': ['case', ['==', ['get', 'active'], 1], '#E3A44E', '#5A6270'],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 6, ['interpolate', ['linear'], ['sqrt', ['get', 'cites']], 0, 1.5, 10, 2.5, 40, 4.5], 10, ['interpolate', ['linear'], ['sqrt', ['get', 'cites']], 0, 3, 10, 7, 40, 14]],
      'circle-opacity': 0.9, 'circle-stroke-color': '#0A0C0F', 'circle-stroke-width': 1 } }, before);
    m.on('click', 'nat-cty', (ev) => {
      if (m.queryRenderedFeatures(ev.point).some((f) => f.layer.type === 'circle' && f.layer.id !== 'nat-cty')) return;      // a record on top wins
      if (tip) tip.remove(); location.hash = '#county/' + ev.features[0].properties.f; });
    const pick = (kind, card) => async (ev) => {
      if (m.queryRenderedFeatures(ev.point).some((f) => ['mines', 'facilities', 'tri', 'water'].includes(f.layer.id))) return;   // pilot layer on top wins
      const p = ev.features[0].properties, d = await county(p.f), key = kind === 'fac' ? 'frs' : kind === 'mines' ? 'id' : 'tri';
      const x = d[kind].find((r) => String(r[key]) === String(p.k)); if (x) card(x, byFips[p.f] || d);
    };
    m.on('click', 'nat-fac', pick('fac', facCard)); m.on('click', 'nat-mines', pick('mines', mineCard)); m.on('click', 'nat-tri', pick('tri', triCard));
    for (const id of ['nat-cty', 'nat-fac', 'nat-mines', 'nat-tri', 'nat-ej', 'nat-water']) {
      m.on('mouseenter', id, () => (m.getCanvas().style.cursor = 'pointer')); m.on('mouseleave', id, () => (m.getCanvas().style.cursor = ''));
    }
    m.on('moveend', refresh);
    buildPanel(useTiles);
    refresh();
  }
  const $l = () => document.getElementById('layerList');

  NAT.init = async (t) => {
    T = t; initDone(); NAT.map = () => T.map;
    if (!(await NAT.load())) return;
    try { await T.drawn; } catch (err) { return; }      // the pages above don't need the map; the layers do
    addLayers(); layersDone();
  };
  let focusWater = null;                    // a system opened from its county page: go to its area instead of the whole county
  let layersDone; const layersReady = new Promise((r) => (layersDone = r));
  NAT.flyTo = async (f) => { await NAT.load(); try { await T.mapMade; } catch (err) { return; } const c = byFips[f], w = focusWater; focusWater = null; if (c && stSel && c.state !== stSel) NAT.clearState();
    if (w && w.f === f) {
      const [lon, lat, size] = w.x.area;
      T.map.jumpTo({ center: [lon, lat], zoom: Math.min(13, Math.max(TILE_Z + 0.5, Math.log2(360 / Math.max(size, 0.002)) - 0.5)) });
      layerOn['nat-water'] = true; const cb = document.querySelector('[data-nat="nat-water"]'); if (cb) cb.checked = true;
      waterHere = []; await layersReady; await refresh(); waterCard(w.x, [c], []);
      // on a phone the card scrolls into view; here the area itself was asked for, so go back up to the map
      if (window.innerWidth <= 760) T.map.getContainer().scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    if (c) T.map.jumpTo({ center: [c.lon, c.lat], zoom: Math.max(8.2, 11.5 - Math.log2(Math.max(c.radius_km, 5) / 5)) }); };

  // ------------------------------------------------------------ Open EJ Score (national) ----
  // Our own open formula, NOT EPA's EJScreen. Built per Census block group by collector/national.py.
  const bgName = (g) => `Block group ${g.slice(11)}, tract ${String(Number(g.slice(5, 9)))}${g.slice(9, 11) === '00' ? '' : '.' + g.slice(9, 11)}`;
  const EJN = [['p_sites', 'Problem sites nearby', 'w_sites', (x) => `${n(x.n_sites)} flagged EPA site${x.n_sites === 1 ? '' : 's'}${x.n_high ? ` (${n(x.n_high)} high priority)` : ''} within 3 miles`],
    ['p_exceed', 'Discharges over permit limits', 'w_exceed', (x) => x.n_exceed ? `${n(x.exceed)} readings over limits, last 13 quarters (weighted), ${n(x.n_exceed)} permit holder${x.n_exceed === 1 ? '' : 's'} within 3 miles` : 'no permit holder over its limits within 3 miles'],
    ['p_tri', 'Toxic releases', 'w_tri', (x) => x.n_tri ? `${lbs(x.tri_lbs)} (weighted) from ${n(x.n_tri)} reporter${x.n_tri === 1 ? '' : 's'} within 3 miles` : 'no reporter within 3 miles'],
    ['p_mines', 'Mine safety citations', 'w_mines', (x) => x.n_mines ? `${n(x.mine_cit)} citations, 5 yrs (weighted), ${n(x.n_mines)} mine${x.n_mines === 1 ? '' : 's'} within 3 miles` : 'no cited mine within 3 miles'],
    ['p_water', 'Drinking water', 'w_water', (x) => x.water == null ? 'no mapped water-system service area here (private wells, or not mapped)' : `${n(x.water)} health-based violation${x.water === 1 ? '' : 's'} in 5 yrs · served by ${(x.water_ids || '').split(' ').map((id) => x.wn[id] ? `${x.wn[id]} (${id})` : id).join(', ')}${x.n_water > 5 ? ` and ${n(x.n_water - 5)} more` : ''}`],
    ['p_vuln', 'Vulnerability (income, age)', 'w_vuln', (x) => x.low_income_pct == null ? 'no Census estimate' : `${x.low_income_pct}% below twice the poverty line · ${x.age_pct}% under 5 or over 64`]];
  const ejW = () => Object.fromEntries(Object.entries(meta.ej_weights).map(([k, v]) => ['w_' + k, v]));
  function ejRow(x, st) {
    const w = ejW(), top = (x.p_score || 0) >= 80;
    return `<li data-t="${e(bgName(x.geoid).toLowerCase())}"><details><summary><span>${e(bgName(x.geoid))} <span class="muted-s">about ${n(x.pop)} people</span></span>
      <span class="count ${top ? 'hot' : ''}">${x.score == null ? 'no score' : `${x.score}/100${top ? ` · top fifth in ${e(st)}` : ''}`}</span></summary>
      <div class="ejparts">${EJN.filter(([k]) => k in x).map(([k, name, wk, txt]) => `<div class="ejpart"><span>${e(name)}${x[k] == null ? ` <i class="muted-s">(${k !== 'p_water' ? 'not available in this state' : x.water == null ? 'not available here' : 'no health-based violations on record in this state'})</i>` : ''} <i class="muted-s">weight ${w[wk]}</i></span>
        <span class="ejbar"><i style="width:${x[k] == null ? 0 : Math.max(1, x[k])}%"></i></span><span class="mono-s">${x[k] == null ? '—' : T.ord(x[k]) + ' pct in ' + e(st)} · ${e(txt(x))}</span></div>`).join('')}
</div>
      <p class="muted-s">${x.p_score == null ? 'No score.' : x.p_score >= 100 ? `Among the very highest in ${e(st)}.` : `Higher than ${x.p_score}% of neighborhoods in ${e(st)}.`} Distances are from the block group's 2020 population center. <a href="https://data.census.gov/profile?g=1500000US${e(x.geoid)}" target="_blank" rel="noopener">Census profile</a></p></details></li>`;
  }

  // ------------------------------------------------------------ county page ----
  function summary(c, d) {
    const k = d.counts, s = [], pl = (x, one, many) => n(x) + ' ' + (x === 1 ? one : many);
    const closed = k.epa_listed - k.epa_active;
    s.push(`${place(c)} has ${n(k.epa_active)} active EPA-regulated sites on record${closed ? `, plus ${pl(closed, 'closed site', 'closed sites')} with an enforcement history` : ''}.`);
    if (k.epa_high) s.push(`${n(k.epa_high)} of them have high-priority silence flags: violations still open with no enforcement response on record, or no inspection in over 5 years.`);
    if (k.epa_flagged > k.epa_high) s.push(`${n(k.epa_flagged - k.epa_high)} ${k.epa_high ? 'more have' : 'have'} lower-priority flags, such as repeated violations answered only with warning letters.`);
    if (k.epa_over_limits) s.push(`${pl(k.epa_over_limits, 'site', 'sites')} reported ${pl(k.epa_readings_over_limits, 'discharge reading', 'discharge readings')} over ${k.epa_over_limits === 1 ? 'its' : 'their'} water-permit limits in the last 3 years.`);
    if (k.permits_ending_1y || k.permits_continued) s.push([k.permits_ending_1y ? `${pl(k.permits_ending_1y, 'water-discharge permit ends', 'water-discharge permits end')} within a year` : '', k.permits_continued ? `${pl(k.permits_continued, 'water-discharge permit is', 'water-discharge permits are')} past the end date but still in force while renewal is pending` : ''].filter(Boolean).join(', and ') + '.');
    if (k.mines) s.push(`MSHA lists ${n(k.mines)} mines here (${n(k.mines_active)} active), with ${n(k.mine_citations)} safety citations over the years.`);
    if (k.tri) s.push(`${n(k.tri)} facilities reported ${lbs(k.tri_lbs)} of toxic chemical releases in ${e(meta.sources.tri.year)} (on site, and sent elsewhere for disposal).`);
    if (k.ej_block_groups) s.push(k.ej_top_fifth ? `${pl(k.ej_top_fifth, 'neighborhood', 'neighborhoods')} (about ${n(k.ej_top_fifth_people)} people) ${k.ej_top_fifth === 1 ? 'is' : 'are'} in ${e(c.state)}’s top fifth on our Open EJ Score, which counts these records near where people live alongside income and age.` : `None of its ${pl(k.ej_block_groups, 'neighborhood', 'neighborhoods')} is in ${e(c.state)}’s top fifth on our Open EJ Score.`);
    if (k.water_systems) s.push(`${n(k.water_systems)} community water systems serve the county${k.water_health_last5 ? `, with ${pl(k.water_health_last5, 'health-based violation', 'health-based violations')} in the last 5 years` : ', with no health-based violations on record in the last 5 years'}.`);
    return s.join(' ');
  }
  const LIMIT = 150;
  // Quick filters on long lists. Kind of list -> [group, label, test]: buttons in one group widen the list, different groups narrow it.
  const since = (y) => `${new Date().getFullYear() - y}${new Date().toISOString().slice(4, 10)}`;
  const EPAF = [[1, 'High-priority flag', (x) => x.level === 2], [1, 'Lower flag', (x) => x.level === 1], [2, 'Out of compliance in the last 3 years', (x) => x.qtrs_nc > 0], [3, 'Penalized, last 5 years', (x) => x.penalties_5y > 0]];
  const CASEF = [...Object.entries(LAWS).map(([l, t]) => [1, cap(t), (x) => (x.laws || []).includes(l)]), [2, 'Federal penalty', (x) => x.federal > 0], [3, 'In court', (x) => !!x.court], [4, 'Last 5 years', (x) => +x.year >= new Date().getFullYear() - 5]];
  const QF = {
    flag: [...EPAF, [4, 'Readings over discharge limits', (x) => x.exceed_13q > 0]],
    fac: [[0, 'Active', (x) => !!x.active], ...EPAF.map(([g, t, f]) => [g, t, (x) => f(x.epa || x)]), [4, 'Readings over discharge limits', (x) => (x.epa ? x.epa.readings_over_limits : x.exceed_13q) > 0], [5, 'Reports PFAS', (x) => !!x.pfas]],
    esite: [[0, 'Named as owner', (x) => x.roles.includes('O')], [0, 'Named as operator', (x) => x.roles.includes('P')], [0, 'Named as parent company', (x) => x.roles.includes('C')], ...EPAF],
    case: CASEF, ecase: CASEF,
    permit: [[1, 'Ending within a year', (x) => pmKind(x.p) === 'soon'], [1, 'Past the end date, still in force', (x) => ['late', 'passed'].includes(pmKind(x.p))], [1, 'Expired', (x) => pmKind(x.p) === 'expired']],
    mine: [[1, 'Active', (x) => x.status === 'Active'], [2, 'Cited in the last 5 years', (x) => x.last5 > 0], [3, 'Underground', (x) => x.type === 'Underground'], [3, 'Surface', (x) => x.type === 'Surface'], [3, 'Processing plants and other sites', (x) => x.type === 'Facility']],
    coal: Object.entries(CP).map(([k, t]) => [1, cap(t.split(/[:(]/)[0].trim()), (x) => x.status === k]),
    land: [...Object.entries(LC).map(([k, t]) => [1, cap(t) + 's', (x) => x.kind === k]), ...Object.entries(LS).map(([k, t]) => [2, cap(t), (x) => x.status === k])],
    osha: [[1, 'Found violations', (x) => x.viol > 0], [2, 'Serious', (x) => x.serious > 0], [2, 'Repeat', (x) => x.repeat > 0], [2, 'Willful', (x) => x.willful > 0], [3, 'Death recorded', (x) => x.deaths > 0], [4, 'After a complaint', (x) => x.type === 'B'], [5, 'Last 3 years', (x) => x.date >= since(3)]],
    wage: [[1, 'Found violations', (x) => x.viol > 0], [2, 'Back wages agreed', (x) => x.back > 0], [3, 'Child labor', (x) => x.minors > 0], [4, 'Repeat or willful', (x) => !!x.repeat]],
    care: [[1, 'It owns, runs or manages the home', (x) => !!x.stake], [2, '1 star', (x) => x.rating === 1], [2, '2 stars', (x) => x.rating === 2], [3, 'Immediate-jeopardy citations', (x) => x.ij > 0], [4, 'Abuse icon', (x) => !!x.abuse], [5, 'Fined', (x) => x.fined > 0]],
    nuke: [[1, 'Plants', (x) => !!x.site], [1, 'Enforcement actions', (x) => !x.site], [2, 'Fined', (x) => x.fine > 0]],
    well: [[1, 'With orphaned wells', (x) => x.orphan > 0], [1, 'With idle wells', (x) => x.idle > 0], [1, 'With active wells', (x) => x.active > 0]],
    plant: [...Object.entries(FU).filter(([k]) => k !== 'other').map(([k, t]) => [1, cap(t), (x) => (x.fuels || []).some((v) => v[0] === k)]), [2, 'Planned or being built', (x) => !!(x.new || []).length], [3, 'Coal ash site', (x) => !!x.ash]],
    pipe: [[1, 'Spills and accidents', (x) => PK[x.what]], [1, 'Federal cases', (x) => !!PC[x.what]], [1, 'Gas systems', (x) => x.what === 'S'], [2, 'Significant', (x) => !!x.sig], [3, 'Killed or hospitalized', (x) => x.killed > 0 || x.hurt > 0], [4, 'Corrosion', (x) => PK[x.what] && x.cause === 'C'], [5, 'Last 5 years', (x) => x.what !== 'S' && x.date >= since(5)]],
    tri: [[1, 'Carcinogens', (x) => x.carcinogen_lbs > 0], [2, 'PFAS', (x) => !!x.pfas]],
    water: [[1, 'Health-based violations, last 5 years', (x) => x.health_last5 > 0], [2, 'Lead and copper rule violations', (x) => x.lead_copper > 0], [3, 'Open violations', (x) => x.open > 0]],
    ej: [[1, 'Top fifth in the state', (x) => x.p_score >= 80]],
    ...Object.fromEntries(XL.map(([t, x]) => [t, x.filters])),
  };
  const lists = new Map(); let listNo = 0;                 // every list on the page: its rows, how to draw one, and what is picked
  const rowState = (x) => (x.p && x.x ? '' : (byFips[x.fips] || {}).state || x.state || '');
  function table(rows, head, rowFn, id) {
    if (!rows.length) return '<p class="muted-s">None on record.</p>';
    const uid = id + '-' + (++listNo), long = rows.length > 12, kind = id.split('-')[1];
    const chips = long ? (QF[kind] || []).map(([g, t, f], i) => [i, t, rows.filter(f).length]).filter(([, , k]) => k && k < rows.length) : [];
    const by = {}; if (long) for (const x of rows) { const s = rowState(x); if (s) by[s] = (by[s] || 0) + 1; }
    const sts = Object.keys(by).sort((a, b) => (STATES[a] || a).localeCompare(STATES[b] || b));
    lists.set(uid, { rows, rowFn, qf: QF[kind] || [], on: new Set(), st: '', q: '', all: false });
    return `${long ? `<div class="lf"><input type="search" class="ffilter" data-filter="${uid}" aria-label="Filter this list" placeholder="${kind === 'ej' ? 'Filter by tract, e.g. 9710' : 'Filter by name or town'}">${sts.length > 1 ? `<select class="ffilter lfst" data-lstate="${uid}" aria-label="State"><option value="">All ${n(sts.length)} states</option>${sts.map((s) => `<option value="${e(s)}">${e(STATES[s] || s)} (${n(by[s])})</option>`).join('')}</select>` : ''}
        ${chips.length ? `<div class="mfchips" role="group" aria-label="Quick filters">${chips.map(([i, t, k]) => `<button type="button" aria-pressed="false" data-lchip="${uid}" data-i="${i}">${e(t)} <span>${n(k)}</span></button>`).join('')}</div>` : ''}<p class="muted-s lfn" id="${uid}-hit" aria-live="polite"></p></div>` : ''}
      <ul class="natlist" id="${uid}">${rows.slice(0, LIMIT).map(rowFn).join('')}</ul>
      ${long ? `<p class="muted-s" id="${uid}-more">${moreNote(uid, rows.length, Math.min(rows.length, LIMIT))}</p>` : ''}`;
  }
  const moreNote = (uid, hit, shown) => (hit > shown ? `Showing ${n(shown)} of ${n(hit)}. <button type="button" class="linkbtn" data-lmore="${uid}">Show all</button>` : '');
  function hitNote(uid, hit) {
    const l = lists.get(uid); if (!(l.on.size || l.st || l.q)) return '';
    return `${hit ? `${n(hit)} of the ${n(l.rows.length)} listed match${hit === 1 ? 'es' : ''}.` : `None of the ${n(l.rows.length)} listed match.`} <button type="button" class="linkbtn" data-lclear="${uid}">Clear filters</button>`;
  }
  function drawList(uid) {
    const l = lists.get(uid), ul = document.getElementById(uid); if (!l || !ul) return;
    const groups = {}; for (const i of l.on) (groups[l.qf[i][0]] = groups[l.qf[i][0]] || []).push(l.qf[i][2]);
    const rows = l.rows.filter((x) => (!l.st || rowState(x) === l.st) && Object.values(groups).every((g) => g.some((f) => f(x))));
    let hit = rows.length, out;
    if (l.q) { const tmp = document.createElement('ul'); tmp.innerHTML = rows.map(l.rowFn).join(''); const li = [...tmp.children].filter((x) => x.dataset.t.includes(l.q)); hit = li.length; out = (l.all ? li : li.slice(0, LIMIT)).map((x) => x.outerHTML); }
    else out = (l.all ? rows : rows.slice(0, LIMIT)).map(l.rowFn);
    ul.innerHTML = out.join('');
    const p = document.getElementById(uid + '-more'); if (p) p.innerHTML = moreNote(uid, hit, out.length);
    const h = document.getElementById(uid + '-hit'); if (h) h.innerHTML = hitNote(uid, hit);
  }
  function listInput(ev) {
    const t = ev.target.closest('[data-filter]'), s = ev.target.closest('[data-lstate]'), l = lists.get(t ? t.dataset.filter : s ? s.dataset.lstate : ''); if (!l) return;
    if (t) l.q = t.value.toLowerCase().trim(); else l.st = s.value;
    l.all = false; drawList(t ? t.dataset.filter : s.dataset.lstate);
  }
  function listClick(ev) {                                 // true when the click was on a list's own buttons
    const c = ev.target.closest('[data-lchip]'), m = ev.target.closest('[data-lmore]'), x = ev.target.closest('[data-lclear]');
    const uid = c ? c.dataset.lchip : m ? m.dataset.lmore : x ? x.dataset.lclear : '', l = lists.get(uid); if (!l) return false;
    if (m) l.all = true;
    else if (c) { const i = +c.dataset.i, on = !l.on.has(i); if (on) l.on.add(i); else l.on.delete(i); c.setAttribute('aria-pressed', String(on)); l.all = false; }
    else { l.on.clear(); l.st = l.q = ''; l.all = false; const box = document.getElementById(uid).previousElementSibling;
      box.querySelectorAll('[data-lchip]').forEach((b) => b.setAttribute('aria-pressed', 'false')); box.querySelectorAll('input,select').forEach((v) => { v.value = ''; }); const f = box.querySelector('input'); if (f) f.focus(); }
    drawList(uid); return true;
  }
  NAT.renderCounty = async (f, el) => {
    await initReady; lists.clear();
    el.innerHTML = '<div class="fp-wrap prose wide"><p class="muted-s">Loading county…</p></div>';
    if (!(await NAT.load()) || !byFips[f]) { el.innerHTML = '<div class="fp-wrap prose"><h1 class="serif">County not found</h1><p>No national data for that county yet.</p><p><a href="#">Home</a></p></div>'; return; }
    const c = byFips[f]; let d;
    try { d = await county(f); } catch (err) { el.innerHTML = tooOld ? OLD : '<div class="fp-wrap prose"><p class="flag">This county’s file didn’t load. Try again.</p></div>'; return; }
    const k = d.counts, flagged = d.fac.filter((x) => x.level > 0);
    const ownName = (x) => { const o = (x.own || []).find((y) => y.roles.includes('P')) || (x.own || [])[0]; return o && o.name.toLowerCase() !== x.name.toLowerCase() ? o : null; };
    const facRow = (x) => `<li data-t="${e([x.name, x.city, ...(x.own || []).map((o) => o.name)].filter(Boolean).join(' ').toLowerCase())}"><button type="button" data-nf="${e(x.frs)}"><span>${e(x.name)} <span class="muted-s">${e(x.city || '')}${x.active ? '' : ' · inactive'}${ownName(x) ? ` · ${roleText(ownName(x).roles)}: ${e(ownName(x).name)}` : ''}</span></span><span class="count ${x.level === 2 ? 'hot' : ''}">${x.level ? (x.level === 2 ? 'high' : 'flag') : x.penalties_5y ? usd(x.penalties_5y) : x.qtrs_nc ? n(x.qtrs_nc) + ' qtrs' : ''}</span></button></li>`;
    const pms = permitRows(d.fac);
    const pmRow = ({ p, x }) => `<li data-t="${e((p[0] + ' ' + x.name + ' ' + (x.city || '')).toLowerCase())}"><button type="button" data-nf="${e(x.frs)}"><span>${e(x.name)} <span class="muted-s">${e(p[0])}${x.city ? ' · ' + e(x.city) : ''}</span></span><span class="count ${pmKind(p) === 'expired' ? 'hot' : ''}">${pmText(p)}</span></button></li>`;
    const mineRow = (x) => `<li data-t="${e((x.name + ' ' + (x.operator || '')).toLowerCase())}"><button type="button" data-nm="${e(x.id)}"><span>${e(x.name)} <span class="muted-s">${e(x.operator || '')}${x.operator_person ? ' (individual, as named in MSHA records)' : ''} · ${e(x.status || '')}</span></span><span class="count">${n(x.citations)} citations</span></button></li>`;
    const triRow = (x) => `<li data-t="${e((x.name + ' ' + (x.parent || '')).toLowerCase())}"><button type="button" data-nt="${e(x.tri)}"><span>${e(x.name)} <span class="muted-s">${x.parent ? 'parent: ' + e(x.parent) : ''}</span></span><span class="count">${lbs(x.lbs)}</span></button></li>`;
    const areaOn = !!(meta.tiles && meta.tiles.water), mapped = d.water.filter((x) => x.area).length;
    const waterRow = (x) => `<li data-t="${e(x.name.toLowerCase())}">${areaOn && x.area ? `<button type="button" data-nw="${e(x.pwsid)}" title="See its service area on the map">` : ''}<span><b>${e(x.name)}</b> <span class="muted-s">${x.population ? n(x.population) + ' people · ' : ''}${e(x.source || '')} · ${e(x.pwsid)}</span></span><span class="count ${x.health_last5 ? 'hot' : ''}">${n(x.health_last5)} health-based (5 yrs) · ${n(x.violations)} violations, all years</span>${areaOn && x.area ? '</button>' : ''}</li>`;
    el.innerHTML = `<div class="fp-wrap prose wide">
      <div class="fp-crumb"><a href="#">Home</a> / <a href="#map">Map</a> / <span>${e(place(c))}</span></div>
      <header><p class="eyebrow">COUNTY · FIPS ${e(f)} · FEDERAL RECORDS</p><h1 class="serif">${e(place(c))}</h1>
      <p class="lede2">${summary(c, d)}</p></header>
      <div class="btns"><a class="btn primary" href="#map/c/${e(f)}">See it on the map</a>${PILOT[f] ? `<a class="btn" href="#map/${PILOT[f]}">Pilot area: more detail</a>` : ''}<a class="btn" href="#how-national">How this works</a></div>
      <div class="statstrip">${[[n(k.epa_active), 'active EPA sites'], [n(k.epa_high), 'high-priority flags'], ['~' + usd(k.epa_penalties_5y), 'EPA penalties, 5 yrs (shared actions counted once)'], [n(k.mines), 'mines'], [n(k.mine_citations), 'mine citations'], [n(k.tri), 'toxic release reporters'], [n(k.water_systems), 'water systems']].concat(k.ej_block_groups ? [[n(k.ej_top_fifth_people || 0), `people in ${e(c.state)}’s top-fifth EJ neighborhoods`]] : [])
        .map(([v, l]) => `<div><span class="v">${v}</span><span class="k">${l}</span></div>`).join('')}</div>
      <article><h2>Silence flags (${n(flagged.length)})</h2><p class="muted-s">Questions worth asking the agency, not findings of wrongdoing. High priority first.</p>${table(flagged, '', facRow, 'nl-flag')}</article>
      ${d.ej.length ? `<article><h2>Neighborhoods: Open EJ Score (${n(d.ej.length)})</h2><p class="muted-s">Our own open formula, <b>not</b> EPA’s EJScreen. One score per Census block group, compared with the rest of ${e(c.state)}: records near where people live, plus income and age. It counts records near people, not exposure or illness; Census figures are estimates with margins of error. Highest first. <a href="#how-ej">How it works</a></p>${table(d.ej, '', (x) => ejRow(x, c.state), 'nl-ej')}</article>` : ''}
      <article><h2>EPA-regulated sites (${n(d.fac.length)})</h2><p class="muted-s">Active sites, plus closed sites with any enforcement on record. ${n(k.epa_sites - k.epa_listed)} closed sites with nothing on record are counted but not listed.${meta.sources.frs_org ? ` ${n(k.epa_with_owner || 0)} have a company or government owner or operator on record at EPA; you can search by that name.` : ''}</p>${table(d.fac, '', facRow, 'nl-fac')}</article>
      ${(d.cases || []).length ? `<article><h2>EPA enforcement cases (${n(d.cases.length)})</h2><p class="muted-s">Newest first. ${CASE_NOTE}</p>${table(d.cases, '', caseRow, 'nl-case')}</article>` : ''}
      ${meta.sources.npdes ? `<article><h2>Water-discharge permits (${n(pms.length)})</h2><p class="muted-s">Permits written for one facility, which can last at most 5 years before renewal. Ending within a year first, then those past their end date, oldest first. ${PM_NOTE} Coverage under general permits is not listed yet.</p>${table(pms, '', pmRow, 'nl-permit')}</article>` : ''}
      <article><h2>Mines (${n(d.mines.length)})</h2>${table(d.mines, '', mineRow, 'nl-mine')}</article>
      ${(d.coal || []).length ? `<article><h2>Coal mining permits (${n(d.coal.length)})</h2><p class="muted-s">${n(k.coal_active || 0)} active, ${n(k.coal_revoked || 0)} revoked. Active first. ${CP_NOTE}</p>${table(d.coal, '', cpRow, 'nl-coal')}</article>` : ''}
      ${(d.land || []).length ? `<article><h2>Mining plans and coal leases on federal land (${n(d.land.length)})</h2><p class="muted-s">${['plan', 'notice', 'coal'].map((t) => [t, d.land.filter((x) => x.kind === t).length]).filter(([, c]) => c).map(([t, c]) => `${n(c)} ${LC[t]}${c === 1 ? '' : 's'}`).join(', ')}${k.land_pending ? `; ${n(k.land_pending)} pending, listed first` : ''}. ${LC_NOTE}</p>${table(d.land, '', lcRow, 'nl-land')}</article>` : ''}
      ${k.osha_inspections ? `<article><h2>Workplace inspections, last 10 years (${n(k.osha_inspections)})</h2><p class="muted-s">OSHA or the state’s own program inspected workplaces here ${n(k.osha_inspections)} time${k.osha_inspections === 1 ? '' : 's'}; ${n(k.osha_cited)} found violations${k.osha_violations ? ` (${n(k.osha_violations)} violations: ${n(k.osha_serious)} serious, ${n(k.osha_repeat)} repeat, ${n(k.osha_willful)} willful)` : ''}, with ${usd(k.osha_penalty)} in current penalties. ${k.osha_fatal ? `${n(k.osha_fatal)} followed a death or catastrophe. ` : ''}Those two kinds are listed, newest first. OSHA gives no county: it is estimated from the ZIP code, and about 1 in 25 may belong to a county next door. ${OSHA_NOTE}</p><div id="nl-osha-box"><p class="muted-s">${k.osha_cited || k.osha_fatal ? 'Loading…' : 'None on record.'}</p></div></article>` : ''}
      ${k.wage_cases ? `<article><h2>Wage and hour cases, last 10 years (${n(k.wage_cases)})</h2><p class="muted-s">The federal Wage and Hour Division finished ${n(k.wage_cases)} case${k.wage_cases === 1 ? '' : 's'} about employers here; ${n(k.wage_found)} found violations. ${k.wage_back ? `Employers agreed to pay ${usd(k.wage_back)} in back wages to ${n(k.wage_workers)} worker${k.wage_workers === 1 ? '' : 's'}. ` : ''}${k.wage_penalty ? `Penalties: ${usd(k.wage_penalty)}. ` : ''}${k.wage_minors ? `${n(k.wage_minors)} minor${k.wage_minors === 1 ? ' was' : 's were'} found employed in violation of child labor rules. ` : ''}Cases that found violations are listed, newest first. The county is estimated from the ZIP code, and about 1 in 25 may belong to a county next door. ${WAGE_NOTE}</p><div id="nl-wage-box"><p class="muted-s">${k.wage_found ? 'Loading…' : 'None on record.'}</p></div></article>` : ''}
      ${k.care_homes ? `<article><h2>Nursing homes (${n(k.care_homes)})</h2><p class="muted-s">${n(k.care_homes)} active home${k.care_homes === 1 ? '' : 's'} certified by Medicare or Medicaid, with about ${n(k.care_residents)} residents. ${[k.care_one_star ? `${n(k.care_one_star)} ${k.care_one_star === 1 ? 'has' : 'have'} Medicare’s lowest rating, 1 star of 5` : '', k.care_watch ? `${n(k.care_watch)} ${k.care_watch === 1 ? 'is' : 'are'} on Medicare’s special focus list or a candidate for it` : '', k.care_abuse ? `${n(k.care_abuse)} ${k.care_abuse === 1 ? 'carries' : 'carry'} its abuse warning icon` : ''].filter(Boolean).map((t) => t + '. ').join('')}In about 3 years: ${n(k.care_ij)} immediate-jeopardy and ${n(k.care_harm)} actual-harm citations, and ${usd(k.care_fined)} in fines. Homes with the most serious records come first. ${HOME_NOTE}</p><div id="nl-care-box"><p class="muted-s">Loading…</p></div></article>` : ''}
      ${k.nuke_sites ? `<article><h2>Nuclear sites (${n(k.nuke_sites)})</h2><p class="muted-s">${k.nuke_actions ? `${n(k.nuke_actions)} serious enforcement action${k.nuke_actions === 1 ? '' : 's'} since 1996${k.nuke_fined ? `, with ${usd(k.nuke_fined)} in fines` : ''}. ` : 'No serious enforcement actions listed since 1996. '}${k.nuke_running ? (k.nuke_watched ? 'A plant here is under extra oversight now. ' : 'No plant here is under extra oversight now. ') : ''}${NUKE_NOTE}</p><div id="nl-nuke-box"><p class="muted-s">Loading…</p></div></article>` : ''}
      ${k.well_total ? `<article><h2>Oil and gas wells (${n(k.well_total)})</h2><p class="muted-s">${wk({ active: k.well_active, idle: k.well_idle, orphan: k.well_orphan, plugged: k.well_plugged, new: k.well_new, other: k.well_other })}. From the state’s own well file, added up by company. ${wellNote(c.state)}${k.well_none ? `${wellsN(k.well_none)} ha${k.well_none === 1 ? 's' : 've'} no company on the state’s record. ` : ''}${k.well_private ? `${wellsN(k.well_private)} ${k.well_private === 1 ? 'is' : 'are'} under names that may be a person’s: counted, not named.` : ''}</p>${k.well_total > (k.well_none || 0) + (k.well_private || 0) ? '<div id="nl-well-box"><p class="muted-s">Loading…</p></div>' : ''}</article>` : ''}
      ${k.plant_sites || k.plant_planned ? `<article><h2>Power plants (${n(k.plant_total)})</h2><p class="muted-s">${k.plant_sites ? `${n(k.plant_sites)} can run, ${mw(k.plant_mw)} in all${k.plant_fossil_mw ? (k.plant_fossil_mw === k.plant_mw ? ', all of it coal, gas or oil' : `, ${mw(k.plant_fossil_mw)} of it coal, gas or oil`) : ''}. ` : 'None running. '}${k.plant_planned ? `${mw(k.plant_new_mw)} more is planned or being built at ${n(k.plant_planned)}; plans often change. ` : ''}${k.plant_co2 ? `In a year ${k.plant_sites === 1 ? 'it' : 'they'} put out ${tons(k.plant_co2)} of carbon dioxide (CO₂), ${tons(k.plant_so2)} of sulfur dioxide (SO₂) and ${tons(k.plant_nox)} of nitrogen oxides (NOₓ). ` : ''}${k.plant_ash ? `${n(k.plant_ash)} ha${k.plant_ash === 1 ? 's' : 've'} a coal ash pond on site, in use or not. ` : ''}${PLANT_NOTE()}${k.plant_private ? ` ${n(k.plant_private)} ${k.plant_private === 1 ? 'has an operator whose name may be a person’s, so it isn’t' : 'have operators whose names may be a person’s, so they aren’t'} shown.` : ''}</p><div id="nl-plant-box"><p class="muted-s">Loading…</p></div></article>` : ''}
      ${k.pipe_total ? `<article><h2>Pipeline spills and accidents (${n(k.pipe_total)})</h2><p class="muted-s">${[`${n(k.pipe_sig)} significant`, k.pipe_killed ? `${n(k.pipe_killed)} killed` : '', k.pipe_hurt ? `${n(k.pipe_hurt)} hospitalized` : '', k.pipe_cost ? `${usd(k.pipe_cost)} in reported costs` : ''].filter(Boolean).join(', ')}. ${k.pipe_liquid ? `${n(k.pipe_liquid)} ${k.pipe_liquid === 1 ? 'was' : 'were'} from oil, fuel or other liquids lines: ${barrels(k.pipe_bbl)} spilled${k.pipe_rec ? `, ${few1(k.pipe_rec)} of them recovered` : ''}. ` : ''}${PIPE_NOTE()} The town isn’t shown for lines to homes and businesses.${k.pipe_private ? ` ${n(k.pipe_private)} ${k.pipe_private === 1 ? 'has an operator whose name isn’t' : 'have operators whose names aren’t'} plainly a company’s, so ${k.pipe_private === 1 ? 'it isn’t' : 'they aren’t'} shown.` : ''}</p><div id="nl-pipe-box"><p class="muted-s">Loading…</p></div></article>` : ''}
      ${XL.map(([t, x]) => { const h = meta.cols[t] && x.county(k, c); return h ? `<article><h2>${h[0]}</h2><p class="muted-s">${h[1]}</p><div id="nl-${t}-box">${x.any(k) ? '<p class="muted-s">Loading…</p>' : ''}</div></article>` : ''; }).join('')}
      <article><h2>Toxic release reporters (${n(d.tri.length)})</h2><p class="muted-s">Self-reported to EPA for ${e(meta.sources.tri.year)}. Parent companies as reported.</p>${table(d.tri, '', triRow, 'nl-tri')}</article>
      <article><h2>Drinking water (${n(d.water.length)})</h2><p class="muted-s">Active community water systems serving this county, most health-based violations first.${areaOn && mapped ? ` ${mapped === d.water.length ? 'Tap one' : `EPA’s map has a service area for ${n(mapped)} of ${n(d.water.length)}: tap one of those`} to see the area it serves.` : ''}</p>${table(d.water, '', waterRow, 'nl-water')}</article>
      <article><h2>What this page has, and what it doesn't</h2><ul class="coverage">
        <li>✓ EPA-regulated sites, compliance, enforcement and penalties (ECHO)</li>${meta.sources.frs_org ? '<li>✓ Owners and operators of EPA sites, where one was reported to EPA (FRS)</li>' : ''}${meta.sources.epa_cases ? `<li>${(d.cases || []).length ? '✓ Formal enforcement cases EPA led' : '✓ Formal enforcement cases EPA led: none on record here'}</li>` : ''}<li>✓ Mines, operators, controllers and safety citations (MSHA)</li>
        <li>✓ Toxic releases and reported parent companies (TRI)</li><li>✓ Community drinking-water systems and violations (SDWIS)</li>
        <li>${d.ej.length ? '✓ Neighborhood Open EJ Score: problem sites, discharges over limits, toxic releases, mine citations, drinking water, income and age' : '✗ Neighborhood Open EJ Score: no Census data for this county'}</li>${meta.sources.npdes ? '<li>✓ Water-discharge permits and their end dates (EPA; permits written for one facility only)</li>' : ''}${(d.coal || []).length ? '<li>✓ Coal mining permits (OSMRE, from the state program)</li>' : meta.sources.osmre ? `<li>${c.state === 'TN' ? '✗ Coal mining permits: the federal file’s map points for Tennessee are wrong, so they can’t be placed in a county; matched ones are on company pages' : '✗ Coal mining permits: the federal file lists none here'}</li>` : ''}${(d.land || []).length ? '<li>✓ Mining plans, exploration notices and coal leases on federal land (BLM)</li>' : meta.sources.blm_plans ? '<li>✗ Mining plans and coal leases on federal land: BLM’s files place none here (they can’t map every case)</li>' : ''}${meta.sources.osha_insp ? `<li>${k.osha_inspections ? '✓ Workplace inspections, violations and penalties (OSHA and state programs), last 10 years' : '✗ Workplace inspections (OSHA): none placed here in the last 10 years'}</li>` : ''}${meta.sources.whd ? `<li>${k.wage_cases ? '✓ Federal wage and hour cases: back wages, penalties and child labor, last 10 years' : '✗ Federal wage and hour cases: none placed here in the last 10 years'}</li>` : ''}${meta.sources.nh_info ? `<li>${k.care_homes ? '✓ Nursing homes: who owns and runs them, ratings, serious citations and fines (Medicare)' : '✗ Nursing homes: Medicare lists none here'}</li>` : ''}${meta.sources.nrc_list ? `<li>${k.nuke_sites ? '✓ Nuclear plants: owners, oversight level and serious enforcement actions (NRC, EIA)' : '✗ Nuclear power and fuel plants: none here'}</li>` : ''}${wellStates().length ? `<li>${k.well_total ? '✓ Oil and gas wells: how many, their status and the companies on record (the state’s well file)' : wellStates().includes(c.state) ? '✗ Oil and gas wells: the state’s file has none here' : `✗ Oil and gas wells: not connected for this state yet (we have ${e(andList(wellStates().map((s) => STATES[s])))})`}</li>` : ''}${plantSt().year ? `<li>${k.plant_sites || k.plant_planned ? '✓ Power plants: fuel, size, owners, plans and air pollution (EIA, EPA)' : '✗ Power plants: none of 1 megawatt or more here'}</li>` : ''}${pipeSt().as_of ? `<li>${k.pipe_total ? '✓ Pipeline spills and accidents since 2010 (PHMSA)' : '✗ Pipeline spills and accidents: none reported here since 2010'}</li>` : ''}${XL.map(([t, x]) => (meta.cols[t] ? `<li>${x.any(k) ? '✓ ' + x.countyHas : '✗ ' + x.countyNone}</li>` : '')).join('')}<li>✗ ${meta.sources.npdes ? (meta.sources.osmre ? 'Non-coal mining, drilling, air and general permits' : 'Mining, drilling, air and general permits') : 'State permits'}, and public-comment alerts: not connected for this state yet${PILOT[f] ? ' (the pilot area has them)' : ''}</li>
        <li>${regLine(c.state)}</li><li>✗ State campaign money: not connected yet</li></ul>
        <p class="muted-s">A blank here means “not collected”, never “clean”.</p></article>
      <p class="note">Not legal advice. For help with a specific problem, contact a legal aid office or a lawyer.</p>
      ${srcLine(['echo', 'frs_org', 'epa_cases', 'npdes', 'npdes_eff', 'msha_mines', 'msha_history', 'msha_viol', ...((d.coal || []).length ? ['osmre'] : []), ...((d.land || []).length ? ['blm_plans', 'blm_notices', 'blm_coal'] : []), ...(k.osha_inspections ? ['osha_insp', 'osha_viol', 'osha_inj'] : []), ...(k.wage_cases ? ['whd'] : []), ...(k.care_homes ? ['nh_info', 'nh_own', 'nh_fine', 'nh_cite'] : []), ...(k.nuke_sites ? ['nrc_list', 'nrc_matrix', 'nrc_actions', 'eia860'] : []), ...(k.plant_sites || k.plant_planned ? [...(k.nuke_sites ? [] : ['eia860']), 'egrid'] : []), ...(k.pipe_total ? ['phmsa_inc'] : []), ...XL.flatMap(([, x]) => (x.any(k) ? x.src : [])), ...(k.well_total ? ['wells_' + c.state.toLowerCase()] : []), 'tri', 'sdwa', 'cws_areas', 'gaz', 'cenpop', 'acs_c17002', 'acs_b01001'])}
    </div>`;
    for (const [sect, sub, row, any] of [['osha', 'os', oshaRow, k.osha_cited || k.osha_fatal], ['wage', 'wh', wageRow, k.wage_found], ['care', 'nh', homeRow, k.care_homes], ['nuke', 'nu', nukeSite, k.nuke_sites], ['well', 'we', wellCo, k.well_total > (k.well_none || 0) + (k.well_private || 0)], ['plant', 'pp', plantLi, k.plant_sites || k.plant_planned], ['pipe', 'pi', pipeLi, k.pipe_total], ...XL.map(([t, x]) => [t, x.sub, x.li, meta.cols[t] && x.any(k)])]) if (any) natJSON(`nat/${sub}/${f}.json`)
      .then((o) => { const got = o[sect].map((r) => { const x = obj(meta.cols[sect], r); x.page = x.name && (o.pages || {})[x.name]; if (sect === 'care' || sect === 'nuke' || sect === 'plant' || XS[sect]) x.pages = o.pages; return x; }); return table(got, '', row, 'nl-' + sect); })
      .catch(() => '<p class="flag">This list didn’t load. Reload the page to try again.</p>').then((h) => { const b = el.querySelector(`#nl-${sect}-box`); if (b && location.hash === '#county/' + f) b.innerHTML = h; });
    el.oninput = listInput;
    el.onclick = (ev) => {
      if (listClick(ev)) return;
      const go = (find, card) => { location.hash = '#map/c/' + f; setTimeout(() => card(find, c), 400); };
      const a = ev.target.closest('[data-nf]'); if (a) return go(d.fac.find((x) => x.frs === a.dataset.nf), facCard);
      const b = ev.target.closest('[data-nm]'); if (b) return go(d.mines.find((x) => x.id === b.dataset.nm), mineCard);
      const w = ev.target.closest('[data-nw]'); if (w) { focusWater = { f, x: d.water.find((x) => x.pwsid === w.dataset.nw) }; location.hash = '#map/c/' + f; return; }
      const t = ev.target.closest('[data-nt]'); if (t) return go(d.tri.find((x) => x.tri === t.dataset.nt), triCard);
    };
  };

  // ------------------------------------------------------------ company family pages (Phase C) ----
  const famSlug = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 80);
  const famLink = (key, name) => `<a href="#company/${e(key)}">${e(name)}</a>`;
  const rowsOf = (t) => (t && t.cols ? t.rows.map((r) => obj(t.cols, r)) : t || []);
  const cplace = (f) => (byFips[f] ? `<a href="#county/${e(f)}">${e(place(byFips[f]))}</a>` : '');
  // MSHA often spells one operator several ways under the same ID: one entry per ID, under the spelling on most mines.
  function opsOf(d) {
    const by = new Map();
    for (const o of d.operators || []) { const x = by.get(String(o.id)); if (!x) by.set(String(o.id), { ...o, top: o.mines, other: [] }); else { x.mines += o.mines; if (o.mines > x.top) { x.other.push(x.name); x.name = o.name; x.top = o.mines; } else x.other.push(o.name); } }
    return [...by.values()].sort((a, b) => b.mines - a.mines);
  }
  // A company page is one short version and a list of topics that open. A topic: title, count, one line, a few rows, the whole list, and what it does and doesn't mean.
  const TT = { osha: 'Workplace safety', wage: 'Wage cases', esite: 'EPA sites', ecase: 'EPA enforcement cases', care: 'Nursing homes', land: 'Mining plans and federal coal leases', nuke: 'Nuclear plants and enforcement', coal: 'Coal mining permits' };
  const ORDER = ['ban', 'mine', 'fac', 'osha', 'truck', 'rail', 'labor', 'wage', 'esite', 'ecase', 'state', 'coal', 'land', 'pipe', 'well', 'plant', 'nuke', 'care', 'health', 'recall', 'goods', 'meat', 'bank', 'trade', 'seccase', 'court', 'nonprofit', 'raise', 'ops', 'past', 'by'];
  const HIGH = (k) => `high-priority flag${k === 1 ? '' : 's'}: open violations with no enforcement on record, or no inspection in over 5 years`;
  const SOLO = /\b(recall|order|letter|accident|collision|crash(?=es)|plant|ban|suit|complaint|violation|charge|case|home|action|provider)(e?s)\b/;
  // -> { sub: one line under the title, top: [weight, big figure, words, 1 if red] for the short version }
  function brief(k, d, x) {
    const o = d[k] || {}, t = d.totals, pl = (v, a, b) => `${n(v)} ${v === 1 ? a : b || a + 's'}`;
    if (XS[k]) { const st = XS[k].strip(o).filter(([v, l]) => v !== x.num && !/^(\$?0|1 of 1)$/.test(v)).map(([v, l]) => `${v} ${v === '1' ? l.replace(SOLO, '$1') : l}`); return { sub: st, top: XS[k].top(o) }; }
    const found = (c, all) => (all === 1 ? (c ? 'found violations' : 'no violations found') : `${n(c)} of ${n(all)} found violations`);
    if (k === 'osha') return { sub: [found(o.cited, o.total), o.deaths ? `${pl(o.deaths, 'death')} recorded` : '', o.penalty ? `${big(o.penalty)} in penalties` : ''],
      top: [o.deaths && [95, pl(o.deaths, 'death'), 'recorded in workplace inspections, last 10 years', 1], o.serious && [48, n(o.serious), `serious safety violation${o.serious === 1 ? '' : 's'} found in workplace inspections, last 10 years`], [34, pl(o.total, 'inspection'), `of its workplaces in 10 years${o.cited ? '' : '; none found violations'}`]] };
    if (k === 'wage') return { sub: [found(o.cited, o.total), o.back ? `${big(o.back)} agreed for ${pl(o.workers, 'worker')}` : ''],
      top: [o.back && [o.back >= 1e6 ? 65 : 50, big(o.back), `in back wages agreed for ${pl(o.workers, 'worker')}, last 10 years`], o.minors && [67, pl(o.minors, 'minor'), 'found working in violation of child labor rules, last 10 years', 1]] };
    if (k === 'care') return { sub: [o.cited ? `it owns, runs or manages ${n(o.cited)}, in part or whole` : 'it is a lender, officer or other party, not an owner'],
      top: [o.cited && o.ij && [70, n(o.ij), `immediate-jeopardy citation${o.ij === 1 ? '' : 's'} in about 3 years at homes it owns, runs or manages, in part or whole`], [33, pl(o.total, 'nursing home'), 'name it in Medicare’s ownership file']] };
    if (k === 'nuke') return { sub: [o.site ? pl(o.site, 'plant') : '', o.viol ? `${pl(o.viol, 'serious enforcement action')} since 1996` : ''], top: [o.viol && [61, pl(o.viol, 'action'), 'of serious enforcement by nuclear regulators since 1996'], o.site && [33, pl(o.site, 'nuclear plant'), 'list it as owner, operator or licensee']] };
    if (k === 'well') return { sub: [o.wells ? wk(o) : 'first driller only, in Kentucky'], top: [o.orphan && [68, pl(o.orphan, 'orphaned well'), 'with it as the last operator on the state’s record', 1], [34, pl(o.wells || o.first, 'well'), o.wells ? 'with it as operator on the state’s record' : 'it first drilled, on Kentucky’s record']] };
    if (k === 'plant') return { sub: [o.run ? `runs ${n(o.run)}, ${mw(o.run_mw)}` : '', o.own ? `owns all or part of ${n(o.own)}` : '', o.co2 ? `${tons(o.co2)} of carbon dioxide a year` : ''], top: [[34, pl(o.total, 'power plant'), o.run || o.own ? 'it runs or owns, in part or whole' : 'planned, not running yet']] };
    if (k === 'pipe') return { sub: [o.spills ? pl(o.spills, 'spill or accident', 'spills and accidents') : '', o.killed ? `${n(o.killed)} killed` : '', o.cases ? pl(o.cases, 'federal case') : '', o.miles ? `${milesN(o.miles)} of gas mains` : ''],
      top: [o.killed && [92, `${n(o.killed)} killed`, 'in pipeline accidents it reported since 2010', 1], o.sig && [60, pl(o.sig, 'significant spill or accident', 'significant spills and accidents').replace(/ (significant .*)/, ' $1'), 'on pipelines it reported since 2010'], o.fine && [57, big(o.fine), 'in federal pipeline penalties since 2002'], [33, pl(o.total, 'record'), 'from the federal pipeline regulator']] };
    if (k === 'mine') return { sub: [`${n(t.active)} active`, t.last5 ? `${pl(t.last5, 'citation')} in 5 years` : 'no citations in 5 years'],
      top: [t.last5 ? [t.last5 < 10 ? 47 : d.kind === 'controller' ? 76 : 75, pl(t.last5, 'citation'), `for mine safety in 5 years, at mines it ${d.kind === 'controller' ? 'controls' : 'runs'} now`] : [35, pl(t.mines, 'mine'), `it ${d.kind === 'controller' ? 'controls' : 'runs'} now, ${n(t.active)} active`]] };
    if (k === 'past') return { sub: ['from MSHA’s history, with dates'] };
    if (k === 'ops') return { sub: ['one per MSHA ID'] };
    if (k === 'fac') return { sub: [`${lbs(t.lbs)} released in ${e(meta.sources.tri.year)}`, t.flagged ? `${n(t.flagged)} with silence flags` : ''],
      top: [t.lbs && [t.lbs >= 1000 ? 59 : 31, lbs(t.lbs), `of toxic releases its facilities reported for ${e(meta.sources.tri.year)}`], t.high && [77, n(t.high), `of its facilities with a ${HIGH(1)}`, 1]] };
    if (k === 'esite') { const hi = x.rows.filter((r) => r.level === 2).length, fl = d.epa_sites.flagged; return { hot: hi, sub: [hi ? `${n(hi)} with a high-priority flag` : fl ? `${n(fl)} with silence flags` : 'owner, operator or parent on EPA’s record'],
      top: [hi && [79, pl(hi, 'site'), `with a ${HIGH(1)}`, 1], [33, pl(d.epa_sites.total, 'site'), 'on EPA’s record with it as owner, operator or parent']] }; }
    if (k === 'ecase') { const m = x.rows.reduce((a, r) => ((r.federal || 0) > (a.federal || 0) ? r : a), {}), shared = (m.parties || []).length + (m.others || 0) > 1, all = d.epa_cases.total <= x.rows.length;
      return { sub: [m.federal ? `largest${all ? '' : ' listed'}: ${big(m.federal)}${m.year ? ` in ${e(m.year)}` : ''}${m.sites > 1 ? `, covering ${n(m.sites)} sites` : ''}` : 'no federal penalty listed'],
        top: [m.federal && [m.federal >= 1e6 ? 85 : m.federal >= 1e5 ? 58 : 46, big(m.federal), `EPA penalty${m.year ? ` in ${e(m.year)}` : ''} in a case naming it${shared ? ' and others' : ''}${m.sites > 1 ? `, covering ${n(m.sites)} sites` : ''}`, m.federal >= 1e6 ? 1 : 0], [37, pl(d.epa_cases.total, 'EPA case'), 'naming it. Being named is not proof of a violation']] }; }
    if (k === 'coal') return { sub: Object.keys(CP).filter((s) => ((d.coal || {}).by || {})[s]).map((s) => `${n(d.coal.by[s])} ${e(CP[s].split(/[:(]/)[0].trim())}`), top: [[36, pl(d.coal.total, 'coal permit'), 'for its mines or in its own name']] };
    if (k === 'land') return { sub: Object.keys(LS).filter((s) => ((d.land || {}).by || {})[s]).map((s) => `${n(d.land.by[s])} ${LS[s]}`), top: [[31, pl(d.land.total, 'case'), 'of mining plans or coal leases on federal land']] };
    return { sub: [] };
  }
  function topicOf(d, x) {
    const k = x.id.split('-')[1], m = /^(.*) \(([\d,]+)\)$/.exec(x.h) || [0, x.h, ''], y = { ...x, k, kind: d.kind, num: x.num !== undefined ? x.num : m[2] };
    if (!y.num && XS[k]) y.num = XS[k].strip(d[k])[0][0];
    y.title = TT[k] || m[1];
    if (x.sub !== undefined) return { ...y, top: [] };
    const b = brief(k, d, y), top = (b.top || []).filter((v) => v && v[0]).sort((p, q) => q[0] - p[0]);
    return { ...y, sub: (b.sub || []).filter(Boolean).join(' · '), top, hot: b.hot || (top[0] || [])[3] };
  }
  const SHOW = 3;                                          // rows a topic shows before the whole list is asked for
  const topicHtml = (x) => { const r = x.rows || [], few = r.length <= SHOW + 2;
    return `<details class="tp" id="tp-${e(x.id)}"${x.open ? ' open' : ''}><summary><span class="tt"><b>${x.title}</b>${x.sub ? `<span>${x.sub}</span>` : ''}</span>${x.num ? `<span class="tn${x.hot ? ' hot' : ''}">${x.num}</span>` : ''}</summary>
      <div class="ti">${x.html || `<div data-list="${e(x.id)}">${few ? '' : `<p class="lab">First ${SHOW}</p>`}<ul class="natlist">${r.slice(0, few ? r.length : SHOW).map(x.fn).join('')}</ul></div>`}
      ${x.html ? '' : `<div class="acts">${few ? '' : `<button type="button" class="btn" data-all="${e(x.id)}">${x.num && x.num !== n(r.length) ? `See the ${n(r.length)} listed` : `See all ${n(r.length)}`}</button>`}${x.note ? '<button type="button" class="lk" data-why aria-expanded="false">What this does and doesn’t mean</button>' : ''}</div>${x.note ? `<p class="nt" hidden>${x.note}</p>` : ''}`}</div></details>`; };
  function companyPart(d) {
      const t = d.totals, states = (t.states || []).join(', ');
      const mines = rowsOf(d.mines), past = rowsOf(d.past), facs = rowsOf(d.facilities);
      const isC = d.kind === 'controller';
      const mineLi = (m) => `<li data-t="${e((m.name + ' ' + (m.operator || '') + ' ' + m.state).toLowerCase())}"><span><b>${e(m.name)}</b> <span class="muted-s">${e(m.kind || '')} · ${e(m.status || '')} · ${cplace(m.fips)} · MSHA ${e(m.id)}</span><br><span class="muted-s">${d.kind === 'controller' ? (m.operator ? `operated by ${m.operator_person ? e(m.operator) + ' (individual, as named in MSHA records)' : e(m.operator)}` : '') : (m.controller ? `controlled by ${famLink('c-' + m.controller_id, m.controller)}` : '')}</span></span><span class="count ${m.last5 ? 'hot' : ''}">${n(m.citations)} citations${m.last5 ? ` · ${n(m.last5)} in 5 yrs` : ''}</span></li>`;
      const pastLi = (m) => `<li data-t="${e((m.name || '').toLowerCase())}"><span><b>${e(m.name || 'Mine ' + m.id)}</b> <span class="muted-s">MSHA ${e(m.id)}${m.fips ? ' · ' + cplace(m.fips) : ''}${m.status ? ' · ' + e(m.status) : ''}</span><br><span class="muted-s">${isC ? 'controlled' : 'ran it'} ${e(m.from || 'date unknown')} to ${e(m.to || 'date unknown')}${m.operator ? ` · operator then: ${e(m.operator)}${m.operator_person ? ' (individual, as named in MSHA records)' : ''}` : ''}</span></span></li>`;
      const pmShort = (ps) => { const c = (k) => (ps || []).filter((p) => k.includes(pmKind(p))).length, w = (m) => `water permit${m === 1 ? '' : 's'}`, a = c(['late', 'passed']), b = c(['soon']), x = c(['expired']);
        return (b ? ` · ${n(b)} ${w(b)} ending within a year` : '') + (a ? ` · ${n(a)} ${w(a)} past the end date, still in force` : '') + (x ? ` · ${n(x)} ${w(x)} expired in EPA’s record` : ''); };
      const facLi = (x) => { const p = x.epa; return `<li data-t="${e((x.name + ' ' + (x.city || '') + ' ' + x.state).toLowerCase())}"><span><b>${e(x.name)}</b> <span class="muted-s">${e(x.city || '')} · ${cplace(x.fips)}${x.frs ? ' · FRS ' + e(x.frs) : ''}</span><br><span class="muted-s">${p ? `${p.level === 2 ? '<span class="hot">high-priority silence flag</span> · ' : p.level ? 'silence flag · ' : ''}out of compliance ${n(p.qtrs_nc)} of 12 quarters · ${n(p.formal_5y)} formal action${p.formal_5y === 1 ? '' : 's'}, ${usd(p.penalties_5y)} penalties (5 yrs)${p.readings_over_limits ? ` · <span class="hot">${n(p.readings_over_limits)} discharge readings over limits</span> (3 yrs)` : ''}${pmShort(p.permits)}` : 'no EPA compliance record linked by ID'}${x.pfas ? ' · reports PFAS' : ''}</span></span><span class="count">${lbs(x.lbs)}</span></li>`; };
      const T0 = [], add = (id, h, note, rows, fn) => T0.push({ id, h, note, rows, fn });
      let lede = '', who = '', more = '';
      if (d.kind === 'parent') {
        who = 'Parent company, as facilities report it to EPA’s toxics inventory.';
        lede = `${n(t.facilities)} facilit${t.facilities === 1 ? 'y' : 'ies'} in ${n((t.states || []).length)} state${(t.states || []).length === 1 ? '' : 's'} (${e(states)}) report ${e(d.name)} as their parent company. Together they reported ${lbs(t.lbs)} of toxic releases in ${e(meta.sources.tri.year)}, ${lbs(t.carcinogen_lbs)} of it carcinogens.${t.epa_linked ? ` Of the ${n(t.epa_linked)} with an EPA compliance record linked by ID, ${n(t.flagged)} ha${t.flagged === 1 ? 's' : 've'} silence flags (${n(t.high)} high priority)${t.readings_over_limits ? ` and they reported ${n(t.readings_over_limits)} discharge readings over their permit limits in the last 3 years` : ''}.` : ''}`;
        add('cf-fac-' + d.kind[0], `Facilities reporting toxic releases (${n(facs.length)})`, `${lede}${t.foreign_parents && t.foreign_parents.length ? ` Foreign parent reported by some facilities: <b>${t.foreign_parents.map(e).join(', ')}</b>.` : ''} Largest releases first. Parent company as each facility reported it to EPA (EPA’s standardized name); a facility can report a different parent next year.`, facs, facLi);
      } else if (d.kind === 'employer') {
        more = 'These records give no company ID, so this page is about a name, not a confirmed company.';
      } else if (d.kind === 'epa') {
        const terr = t.states.some((s) => /^(DC|PR|VI|GU|AS|MP)$/.test(s));
        more = 'EPA gives companies no ID number, so this page is about a name.';
        if (t.states.length > 1) T0.push({ id: 'cf-by-e', h: `EPA records, state by state (${n(t.states.length)})`, sub: 'sites, silence flags and EPA cases in each', num: '', last: 1, html: `<p class="nt">Most sites first. A case that covers several states is counted in each.</p><table class="mtab"><thead><tr><th>${terr ? 'State or territory' : 'State'}</th><th>Sites</th><th>With silence flags</th><th>EPA cases</th></tr></thead><tbody>${t.by_state.map(([s, a, b, c]) => `<tr><td>${e(STATES[s] || s)}</td><td>${n(a)}</td><td>${n(b)}</td><td>${n(c)}</td></tr>`).join('')}</tbody></table>` });
      } else {
        who = `${isC ? 'Mine controller' : 'Mine operator'}, MSHA ID ${e(d.id)}.`;
        lede = `MSHA lists ${e(d.name)} as the current ${isC ? 'controller' : 'operator'} of ${n(t.mines)} mine${t.mines === 1 ? '' : 's'} (${n(t.active)} active) in ${n((t.states || []).length)} state${(t.states || []).length === 1 ? '' : 's'} (${e(states)}) and ${n(t.counties)} count${t.counties === 1 ? 'y' : 'ies'}. MSHA has issued ${t.mines === 1 ? 'that mine' : 'those mines'} ${n(t.citations)} citations over the years (${n(t.sig_sub)} significant and substantial, ${n(t.last5)} in the last 5 years), with ${usd(t.proposed)} in proposed penalties and ${usd(t.paid)} paid. These totals are ${t.mines === 1 ? 'the' : 'each'} mine’s whole record, including any years under earlier ${isC ? 'controllers' : 'operators'}: they are linked to the mine${t.mines === 1 ? '' : 's'}, not all to this company.`;
        const ops = opsOf(d);
        add('cf-mine-' + d.kind[0], `${isC ? 'Mines it controls' : 'Mines it runs'} (${n(t.mines)})`, `${lede} Active first, then by citations.`, mines, mineLi);
        if (past.length) add('cf-past-' + d.kind[0], `Mines it ${isC ? 'controlled' : 'ran'} before (${n(d.past_total)})`, `From MSHA’s ${isC ? 'controller' : 'operator'} history, most recent first. Dates as MSHA records them; a blank date is unknown, not ongoing.`, past, pastLi);
        if (isC && ops.length) add('cf-ops-c', `Companies running its mines (${n(ops.length)})`, 'The companies MSHA lists as running this controller’s mines now, one per MSHA ID.', ops, (o) => `<li data-t="${e(o.name.toLowerCase())}"><span>${o.mines > 1 || allOps() ? famLink('o-' + o.id, o.name) : e(o.name)} <span class="muted-s">MSHA operator ${e(o.id)}${o.other.length ? ' · also written ' + o.other.slice(0, 4).map(e).join('; ') + (o.other.length > 4 ? ` and ${n(o.other.length - 4)} more ways` : '') : ''}</span></span><span class="count">${n(o.mines)} mine${o.mines === 1 ? '' : 's'}</span></li>`);
      }
    const cover = d.kind === 'employer' ? 'OSHA inspections, federal wage cases, nursing homes, nuclear records, state well files, power plant reports, pipeline records and ' + XL.filter(([t]) => meta.cols[t]).map(([, x]) => x.cover + ', ').join('') + 'other records that name a company written this way' : d.kind === 'epa' ? 'EPA sites that name it as owner, operator or parent, and EPA enforcement cases that name it as a party, by exact legal name' : d.kind === 'parent' ? 'Facilities that report this parent to EPA, with each one’s EPA compliance record and discharge readings (linked by EPA ID)' : 'Mines MSHA lists under this company, with citations and penalties (linked by MSHA ID)';
    const coal = rowsOf(d.coal), cb = (d.coal && d.coal.by) || {};
    const coalLi = (x) => cpRow(x).replace('</span><span class="count', `<br><span class="muted-s">${x.fips ? cplace(x.fips) : e(STATES[x.state] || x.state)} · ${x.via === 'mine' ? 'matched by MSHA mine ID' : 'matched by legal name and state'}</span></span><span class="count`);
    if (coal.length) add('cf-coal-' + d.kind[0], `Coal mining permits (${n(d.coal.total)})`, `${Object.keys(CP).filter((s) => cb[s]).map((s) => `${n(cb[s])} ${e(CP[s].split(/[:(]/)[0].trim())}`).join(', ')}. Permits for mines this company ${d.kind === 'controller' ? 'controls' : 'runs'} now (the permit may be in another company’s name), and permits in its own legal name in states where it has records.${d.coal.total > coal.length ? ` The first ${n(coal.length)} are listed.` : ''} ${CP_NOTE}`, coal, coalLi);
    const esites = rowsOf(d.epa_sites), ecases = rowsOf(d.epa_cases);
    const siteLi = (x) => `<li data-t="${e([x.name, x.owner].join(' ').toLowerCase())}"><span><b>${e(x.name)}</b> <span class="muted-s">${cplace(x.fips)} · FRS ${e(x.frs)}</span><br><span class="muted-s">${roleText(x.roles)} on record: ${e(x.owner)}${x.active ? '' : ' · inactive'}${x.qtrs_nc ? ` · out of compliance ${n(x.qtrs_nc)} of 12 quarters` : ''}</span></span><span class="count ${x.level === 2 ? 'hot' : ''}">${x.level ? (x.level === 2 ? 'high-priority flag' : 'flag') : ''}${x.level && x.penalties_5y ? '<br>' : ''}${x.penalties_5y ? usd(x.penalties_5y) + ', 5 yrs' : ''}</span></li>`;
    const NAMED = d.kind === 'epa' || d.kind === 'employer' ? 'under this exact legal name (“LLC” and “Inc” stay apart)' : 'in this company’s own legal name, in states where it has records, and only where no other company here has that name';
    if (esites.length) add('cf-esite-' + d.kind[0], `EPA sites that name it as owner, operator or parent (${n(d.epa_sites.total)})`, `Sites ${NAMED}. ${d.epa_sites.flagged ? `${n(d.epa_sites.flagged)} with silence flags. ` : ''}${OWN_NOTE}${d.epa_sites.rows_total > esites.length ? ` The first ${n(esites.length)} are listed.` : ''}${d.kind === 'epa' ? '' : ' Sites already listed above under another record can appear here too.'}`, esites, siteLi);
    if (ecases.length) add('cf-ecase-' + d.kind[0], `EPA enforcement cases that name it (${n(d.epa_cases.total)})`, `Cases ${NAMED}. ${d.epa_cases.alone ? `It is the only party in ${n(d.epa_cases.alone)}${d.epa_cases.federal_alone ? `, with ${usd(d.epa_cases.federal_alone)} in federal penalties` : ''}. ` : ''}${CASE_NOTE}${d.epa_cases.total > ecases.length ? ` The latest ${n(ecases.length)} are listed.` : ''}`, ecases, caseRow);
    const os = d.osha || {}, osRows = os.cols ? os.rows.map((r) => obj(os.cols, r)) : [];
    const osLi = (x) => (x.fips ? oshaRow(x).replace(' · inspection ', ` · ${cplace(x.fips)} · inspection `).replace(' · <a href="https://www.osha', ` · ${cplace(x.fips)} (estimated) · <a href="https://www.osha`) : oshaRow(x));
    if (osRows.length) add('cf-osha-' + d.kind[0], `Workplace inspections, last 10 years (${n(os.total)})`, `Inspections by OSHA or a state program of an employer ${NAMED}. ${n(os.cited)} of ${n(os.total)} found violations${os.viol ? `: ${n(os.viol)} in all (${n(os.serious)} serious, ${n(os.repeat)} repeat, ${n(os.willful)} willful), ${usd(os.penalty)} in current penalties` : ''}.${os.open ? ` ${n(os.open)} of the violations ${os.open === 1 ? 'is' : 'are'} not final yet.` : ''}${os.deaths ? ` ${n(os.deaths)} death${os.deaths === 1 ? '' : 's'} recorded.` : ''} Those with violations come first.${os.total > osRows.length ? ` The first ${n(osRows.length)} are listed.` : ''} Inspections under a shorter or different name (a store name, a trade name) are not counted here. ${OSHA_NOTE}`, osRows, osLi);
    const wg = d.wage || {}, wgRows = wg.cols ? wg.rows.map((r) => obj(wg.cols, r)) : [];
    if (wgRows.length) add('cf-wage-' + d.kind[0], `Wage and hour cases, last 10 years (${n(wg.total)})`, `Finished federal cases about an employer ${NAMED}. ${n(wg.cited)} of ${n(wg.total)} found violations${wg.back ? `, with ${usd(wg.back)} in back wages agreed for ${n(wg.workers)} worker${wg.workers === 1 ? '' : 's'}` : ''}${wg.penalty ? `${wg.back ? ' and' : ', with'} ${usd(wg.penalty)} in penalties` : ''}.${wg.minors ? ` ${n(wg.minors)} minor${wg.minors === 1 ? ' was' : 's were'} found employed in violation of child labor rules.` : ''} Those with violations come first.${wg.total > wgRows.length ? ` The first ${n(wgRows.length)} are listed.` : ''} Cases under a shorter or different name (a store name, a franchise owner’s name) are not counted here. ${WAGE_NOTE}`, wgRows, wageRow);
    const cr = d.care || {}, crRows = cr.cols ? cr.rows.map((r) => obj(cr.cols, r)) : [];
    if (crRows.length) add('cf-care-' + d.kind[0], `Nursing homes linked to it (${n(cr.total)})`, `Homes that name a company ${NAMED}. ${cr.cited ? `${n(cr.cited)} reported it as an owner, operator or manager; ${cr.cited === 1 ? 'that one comes' : 'those come'} first. In about 3 years, ${cr.cited === 1 ? 'that home' : 'those homes'} had ${n(cr.ij)} immediate-jeopardy and ${n(cr.harm)} actual-harm citations and ${usd(cr.fined)} in fines; ${n(cr.abuse)} carr${cr.abuse === 1 ? 'ies' : 'y'} Medicare’s abuse warning icon. These are the homes’ records, not findings against this company. An indirect or part owner may not run them day to day, and some homes report outside firms, such as accountants, as having control.` : 'None reported it as an owner, operator or manager.'}${cr.total > crRows.length ? ` The first ${n(crRows.length)} are listed.` : ''} ${HOME_NOTE}`, crRows, homeCoRow);
    const nk = d.nuke || {}, nkRows = nk.cols ? nk.rows.map((r) => obj(nk.cols, r)) : [];
    if (nkRows.length) add('cf-nuke-' + d.kind[0], `Nuclear plants and enforcement (${n(nk.total)})`, `${[nk.site ? `Plants with an owner, operator or licensee ${NAMED}: ${n(nk.site)}. A plant’s actions stay with the plant and aren’t added up here, because this company may not have held the licence then` : '', nk.viol ? `Actions that name it: ${n(nk.viol)}${nk.counted ? `, with ${usd(nk.counted)} in fines` : ''}. Most licences like these are for radioactive sources used in medicine, testing and building work, not for reactors` : ''].filter(Boolean).join('. ')}.${nk.total > nkRows.length ? ` The first ${n(nkRows.length)} are listed.` : ''} ${NUKE_NOTE}`, nkRows, nukeRow);
    const land = rowsOf(d.land), lb = (d.land && d.land.by) || {};
    const landLi = (x) => lcRow(x).replace('</span></span><span class="count', ` · ${x.fips ? cplace(x.fips) : e(STATES[x.state] || x.state) + ' (not mapped by BLM)'} · matched by legal name and state</span></span><span class="count`);
    if (land.length) add('cf-land-' + d.kind[0], `Mining plans and coal leases on federal land (${n(d.land.total)})`, `${Object.keys(LS).filter((s) => lb[s]).map((s) => `${n(lb[s])} ${LS[s]}`).join(', ')}. Cases in this company’s own legal name, in states where it has records.${d.land.total > land.length ? ` The first ${n(land.length)} are listed.` : ''} ${LC_NOTE}`, land, landLi);
    if ((d.beside || []).length) add('cf-side-' + d.kind[0], `Companies at the same EPA sites (${n(d.beside_total)})`, SIDE_NOTE + (d.beside_total > d.beside.length ? ` The ${n(d.beside.length)} with the most sites are listed.` : ''), d.beside, sideRow);
    const wl = d.well || {}, wlRows = wl.cols ? wl.rows.map((r) => obj(wl.cols, r)) : [];
    if (wlRows.length) add('cf-well-' + d.kind[0], `Oil and gas wells (${n(wl.wells + wl.first)})`, `Wells whose ${wl.wells ? 'operator' : 'first driller'} on the state’s record is ${NAMED}${wl.wells ? `: ${wk(wl)}` : ''}. From state well files (${e(andList(wellStates().map((s) => STATES[s])))} only), added up by county. ${wl.wells ? `For a plugged well this is the last operator. ${WELL_WORDS}${wl.orphan ? ORPHAN_WORDS : ''}Only Oklahoma, New Mexico and Wyoming mark orphaned wells in these files. ` : ''}${wl.first ? `Kentucky (${wellsN(wl.first)}) is different: its file names whoever first drilled a well, who may not own it now. ` : ''}${wlRows.some((r) => r.state === 'WY') && WY_DATE() ? `Wyoming’s copy is from ${e(WY_DATE())}. ` : ''}${wl.total > wlRows.length ? `The ${n(wlRows.length)} counties with the most wells are listed, of ${n(wl.total)}.` : ''}`, wlRows, wellRow);
    const pw = d.plant || {}, pwRows = pw.cols ? pw.rows.map((r) => obj(pw.cols, r)) : [];
    if (pwRows.length) add('cf-plant-' + d.kind[0], `Power plants (${n(pw.total)})`, `Plants with an operator or owner ${NAMED}. ${pw.run ? `It runs ${n(pw.run)} that can make power, ${mw(pw.run_mw)} in all${pw.co2 ? `, which put out ${tons(pw.co2)} of carbon dioxide in a year` : ''}. ` : ''}${pw.own ? `It owns all or part of ${n(pw.own)}; its share comes to ${mw(pw.own_mw)}. ` : ''}Carbon dioxide is added up only for plants it runs. Big owners often hold each plant through a separate company with its own name, so this can be far from everything a parent company has. ${PLANT_NOTE()}${pw.total > pwRows.length ? ` The ${n(pwRows.length)} biggest are listed.` : ''}`, pwRows, plantRow);
    const pi = d.pipe || {}, piRows = pi.cols ? pi.rows.map((r) => obj(pi.cols, r)) : [];
    if (piRows.length) add('cf-pipe-' + d.kind[0], `Pipelines (${n(pi.total)})`, `Pipeline records with the operator ${NAMED}. ${pi.spills ? `Spills and accidents: ${n(pi.spills)}, ${n(pi.sig)} of them significant${pi.killed ? `, ${n(pi.killed)} killed` : ''}${pi.hurt ? `, ${n(pi.hurt)} hospitalized` : ''}${pi.bbl ? `, ${barrels(pi.bbl)} of oil, fuel or other liquids spilled` : ''}${pi.cost ? `, ${usd(pi.cost)} in reported costs` : ''}. ` : ''}${pi.cases ? `Federal enforcement cases since 2002: ${n(pi.cases)}${pi.fine ? `, with ${usd(pi.fine)} in federal penalties assessed` : ', no federal penalties assessed'}. State agencies’ own cases and fines aren’t in this file. A case can be a warning letter or an allegation; it isn’t always a finding. Cases don’t say where the pipeline is, so they are tied here by the states the operator reports from. ` : ''}${pi.miles ? `It runs ${milesN(pi.miles)} of gas mains to homes and businesses (${e(pipeSt().gas_year || '')}). ` : ''}${pi.spills ? PIPE_NOTE() : ''} Big owners often run each pipeline through a separate company with its own name.${pi.total > piRows.length ? ` ${n(piRows.length)} are listed, the more serious ones first.` : ''}`, piRows, pipeRow);
    for (const [t, x] of XL) { const r = d[t] || {}, v = r.cols ? r.rows.map((y) => obj(r.cols, y)) : []; if (!v.length) continue;
      const h = x.company(r, NAMED); add('cf-' + t + '-' + d.kind[0], `${h[0]}`, `${h[1]}${r.total > v.length ? ` ${n(v.length)} are listed, the more serious ones first.` : ''}`, v, x.row); }
    return { who, more, topics: T0.map((x) => topicOf(d, x)), cover };
  }
  const lei = (x) => x && x.lei ? `<a href="https://search.gleif.org/#/record/${e(x.lei)}" target="_blank" rel="noopener">${e(x.name || x.lei)}</a> <span class="muted-s">LEI ${e(x.lei)}${x.country ? ' · ' + e(x.country) : ''}</span>` : '';
  const REASON = { 'non consolidating': 'no company consolidates it in its accounts (it reports itself as the top of its group)',
    'natural persons': 'it is controlled by one or more individuals, not a company', 'no known person': 'it reports no known controlling person or company',
    'no lei': 'its parent has no LEI', 'non public': 'the parent was not disclosed, as GLEIF’s rules allow; this is not proof of anything',
    'binding legal commitments': 'not disclosed: the company cites legal commitments', 'legal obstacles': 'not disclosed: the company cites legal obstacles',
    'disclosure detrimental': 'not disclosed: the company says disclosure would harm it', 'consent not obtained': 'not disclosed: the parent did not consent',
    'detriment not excluded': 'not disclosed: harm to the company could not be ruled out' };
  const reason = (r) => REASON[r] || ('reason given: ' + r);
  const placeName = (j) => { if (!j) return '';
    const us = /^US-(.+)$/.exec(j); if (us) return STATES[us[1]] || us[1];
    try { return new Intl.DisplayNames(['en'], { type: 'region' }).of(j) || j; } catch { return j; } };
  // What states charge for a copy of their business register. Each price was read on the state's own page on PAY_DATE; only those are listed.
  const PAY_DATE = 'December 23, 2026';
  const PAY = {
    DE: ['No complete list is offered. Looking up one company’s status costs $10, or $20 with details', 'https://corp.delaware.gov/faqs/'],
    GA: ['$1,000 for one copy, or $500 a month plus $100 to open an account', 'https://georgia.gov/bulk-corporations-data'],
    IN: ['$8,000 for one copy, $9,500 with monthly updates', 'https://www.in.gov/sos/business/files/Regulatory-Analysis-Business-Entity-Bulk-Data-Fees-LSA-25-155-OMB-2025-01R.pdf'],
    KS: ['$200 for active for-profit businesses', 'https://kssos.org/forms/Elections/RAR.pdf'],
    KY: ['$2,000 a month for commercial users. The state says non-commercial users, such as researchers, pay no monthly fee, but they must sign up', 'https://www.sos.ky.gov/bus/Pages/Bulk-Data-Service.aspx'],
    NC: ['$750 to set up, plus $2,000 a year', 'https://sosnc.gov/fees/by_title/_data_subscriptions'],
    ND: ['$40 for each type of active business, or $1,440 a month for all records', 'https://www.sos.nd.gov/services/data-list-requests'],
    NE: ['$800 to $1,000 a month, or $300 a week, set by law', 'https://nebraskalegislature.gov/laws/statutes.php?statute=33-101'],
    OK: ['$500 for one copy', 'https://oklahoma.gov/sos/businesses/business-services/bulk-orders.html'],
    RI: ['$250 for active corporate records, $50 for inactive ones', 'https://sos.ri.gov/divisions/business-services/business-data-hub/data-subscription'],
    UT: ['1 cent per record for the full list', 'https://secure.utah.gov/datarequest/businesses/index.html'],
    WI: ['$40 per file', 'https://dfi.wi.gov/Documents/BusinessServices/BusinessEntities/Forms/CORP51.pdf'],
    WV: ['$12,000 for one copy, set by law; updates cost extra', 'https://code.wvlegislature.gov/11-12C-3/'],
    WY: ['$850 for one month, $10,200 a year', 'https://sos.wyo.gov/Forms/Business/General/WYSOS-BusinessDatabaseDownload.pdf'],
  };
  const payLink = (s) => `<a href="${e(PAY[s][1])}" target="_blank" rel="noopener">state source</a>`;
  const payList = () => { const el = document.getElementById('paywall-list'); if (el) el.innerHTML = Object.keys(PAY).sort((a, b) => STATES[a].localeCompare(STATES[b])).map((s) => `<li><b>${e(STATES[s])}:</b> ${e(PAY[s][0])} (${payLink(s)})</li>`).join(''); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', payList); else setTimeout(payList);   // STATES is defined further down
  const regLine = (s) => regStates().includes(STATES[s]) ? '✓ State business register: checked for where companies were formed (on company pages)' : PAY[s] ? `✗ State business register, <b>behind a paywall</b>: ${e(PAY[s][0])} (${payLink(s)}, read ${PAY_DATE}). <a href="#how-paywall">All paywalled registers</a>` : '✗ State business register: not connected yet';
  // State business registers (collector/registry.py): where the company was formed. Names only the registers this build really read.
  const regStates = () => Object.keys((meta && meta.sources) || {}).filter((k) => /^reg_[a-z]{2}$/.test(k)).map((k) => STATES[k.slice(4).toUpperCase()]).filter(Boolean).sort();
  const andList = (a) => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
  // A page that is only a name can cover two companies of that name in different states; a matched record is about one of them.
  const nameOnly = (list) => list.some((p) => (p.kind === 'epa' || p.kind === 'employer') && ((p.totals || {}).states || []).length > 1);
  const WIDE = '<p class="note"><b>This page covers one name in several states.</b> A match below to a register, SEC filing, award, PAC or lobbying report is for the company of this name in the state the match gives. It may not be the company behind every record on this page.</p>';
  function regHtml(list) {
    const R = [...new Map(list.flatMap((p) => p.registry || []).map((r) => [r.state + r.number, r])).values()]; if (!R.length) return '';
    const home = R[0].home, homeName = placeName(home);
    return `<div><h3 class="big">Where it was formed: ${e(homeName)}</h3>
      <ul class="mines-list">${R.map((r) => `<li><span><b>${e(STATES[r.state] || r.state)} business register:</b> <a href="${e(r.url)}" target="_blank" rel="noopener">${e(r.name)}</a> <span class="muted-s">No. ${e(r.number)} · ${e((r.status || '').toLowerCase())}${r.since ? ` · on the register since ${e(r.since)}` : ''}</span><br>${r.home === 'US-' + r.state ? `Formed in ${e(homeName)}.` : `Formed in ${e(homeName)}, registered to do business in ${e(STATES[r.state] || r.state)}.`}<br><span class="muted-s">matched because: ${r.why.map(e).join(' · ')}</span></span></li>`).join('')}</ul>
      ${home === 'US-DE' ? '<p class="muted-s">Delaware does not publish who owns a company formed there. Forming a company in Delaware is legal and common, and is not a sign of wrongdoing.</p>' : ''}
      <p class="muted-s">So far we check only these state registers: ${e(andList(regStates()))}, and only current registrations. No record from another state means we haven’t looked there. Company names can repeat: if this isn’t the same company, <a href="#corrections">tell us</a>.</p></div>`;
  }
  function corpHtml(d) {
    const c = d.corporate; if (!c || !Object.keys(c).length) return '';
    const li = [];
    if (c.lei) {
      const L = c.lei;
      li.push(`<li><span><b>Global company register (GLEIF):</b> ${lei(L)}${L.jur ? ` <span class="muted-s">· registered in ${e(L.jur)}</span>` : ''}<br><span class="muted-s">matched because: ${L.why.map(e).join(' · ')}</span>
        <br><span class="muted-s">GLEIF record ${e(L.registration || '')}${L.updated ? ', last updated ' + e(L.updated) : ''}${L.registration === 'lapsed' ? ': not renewed, so it may be out of date' : ''}. Parents are as the company last reported them to GLEIF.</span>
        ${L.direct ? `<br>Direct parent: ${lei(L.direct)}${L.direct.since ? ` <span class="muted-s">since ${e(L.direct.since)}</span>` : ''}${L.direct.reported ? ` <span class="muted-s">· reported ${e(L.direct.reported)}${L.direct.status === 'lapsed' ? ' (lapsed: may be out of date)' : ''}</span>` : ''}` : L.direct_not_reported ? `<br><span class="muted-s">No direct parent reported to GLEIF; ${e(reason(L.direct_not_reported))}</span>` : ''}
        ${L.ultimate && (!L.direct || L.ultimate.lei !== L.direct.lei) ? `<br>Ultimate parent: ${lei(L.ultimate)}` : L.ultimate_not_reported && !L.direct_not_reported ? `<br><span class="muted-s">No ultimate parent reported; ${e(reason(L.ultimate_not_reported))}</span>` : ''}</span></li>`);
    }
    if (c.sec) {
      const S = c.sec;
      li.push(`<li><span><b>SEC filer:</b> <a href="${e(S.edgar)}" target="_blank" rel="noopener">${e(S.name)}</a> <span class="muted-s">CIK ${e(S.cik)}${S.tickers && S.tickers.length ? ' · ' + S.tickers.map(e).join(', ') + (S.exchanges && S.exchanges.length ? ' (' + S.exchanges.map(e).join(', ') + ')' : '') : ''}${S.inc ? ' · incorporated in ' + e(S.inc) : ''}${S.hq ? ' · HQ ' + e(S.hq) : ''}</span><br><span class="muted-s">matched because: ${S.why.map(e).join(' · ')}</span></span></li>`);
    }
    for (const r of c.sec_reports || []) li.push(`<li><span><b>SEC mine-safety exhibit:</b> ${r.url ? `<a href="${e(r.url)}" target="_blank" rel="noopener">${e(r.name || 'CIK ' + r.cik)}</a>` : e(r.name || 'CIK ' + r.cik)}’s annual report (Exhibit 95) lists ${n(r.mines)} of the mines on this page${r.of ? ` (the page has ${n(r.of)} active mines)` : ''}.${r.most ? '' : ' <span class="muted-s">A few shared mines (a sale, a swap, or a contractor reporting where it works) do not make it the same corporate family.</span>'}</span></li>`);
    for (const r of c.sec_parent_lists || []) li.push(`<li><span><b>Named as a subsidiary:</b> ${r.url ? `<a href="${e(r.url)}" target="_blank" rel="noopener">${e(r.name)}</a>` : e(r.name)}’s latest annual report (Exhibit 21) lists “${e(r.as)}”.<br><span class="muted-s">matched because: ${e(r.why)}</span></span></li>`);
    const fams = (c.families || []).map((f) => `<a href="#company/f-${e(f.id)}">${e(f.name || 'corporate family')}</a> <span class="muted-s">(${n(f.pages)} company pages)</span>`);
    return `<div><h3 class="big">Owners and parents: global register and SEC</h3>
      ${fams.length ? `<p><b>Corporate family:</b> ${fams.join(' · ')}</p>` : ''}
      <ul class="mines-list">${li.join('')}</ul>
      <p class="muted-s">A parent or subsidiary is a separate company, responsible for its own records: “linked to” never means “did this”. Matches use the same legal name plus a fact that ties them, and only when one company qualifies.</p></div>`;
  }
  // ------------------------------------------------------------ money: awards, PAC, lobbying (Phase C step 4) ----
  const big = (x) => { const a = Math.abs(x || 0), sg = x < 0 ? '−' : '';
    return sg + (a >= 1e9 ? '$' + (a / 1e9).toFixed(2).replace(/\.?0+$/, '') + ' billion' : a >= 1e6 ? '$' + (a / 1e6).toFixed(1).replace(/\.0$/, '') + ' million' : usd(a)); };
  const ext = (u, t) => u ? `<a href="${e(u)}" target="_blank" rel="noopener">${t}</a>` : t;
  const PARTY = { DEM: 'Democrats', REP: 'Republicans', IND: 'independents', LIB: 'Libertarians', other: 'other or unlisted' };
  const OFFICE = { H: 'House', S: 'Senate', P: 'President' };
  function moneyHtml(list) {
    const ue = new Map(), kids = new Map(), pac = new Map(), cl = new Map();
    for (const m of list) { if (!m) continue;
      for (const r of (m.usas || {}).recipients || []) ue.set(r.uei, r);
      for (const r of (m.usas || {}).sam_children || []) kids.set(r.uei, r);
      for (const p of m.fec || []) pac.set(p.id, p);
      for (const c of m.lda || []) cl.set(c.id, c); }
    for (const k of ue.keys()) kids.delete(k);
    if (!ue.size && !pac.size && !cl.size) return '';
    const why = (w) => `<br><span class="muted-s">matched because: ${w.map(e).join(' · ')}</span>`;
    const fyRows = (r) => Object.entries(r.fy).map(([y, v]) => `<tr><td>FY${e(y)}</td><td>${v.contract_awards ? `${big(v.contracts)} <span class="muted-s">(${n(v.contract_awards)} award${v.contract_awards === 1 ? '' : 's'})</span>` : '—'}</td><td>${v.assistance_awards ? `${big(v.assistance)} <span class="muted-s">(${n(v.assistance_awards)} award${v.assistance_awards === 1 ? '' : 's'})</span>` : '—'}${v.loan_face ? `<br><span class="muted-s">loans: ${big(v.loan_face)} face value</span>` : ''}</td></tr>`).join('');
    const parts = [];
    if (ue.size) {
      const kidList = [...kids.values()], ktot = (r) => Object.values(r.fy).reduce((a, v) => a + v.contracts + v.assistance, 0);
      parts.push(`<h3>Federal contracts, grants and loans (USAspending)</h3>
        <p class="muted-s">Net money the government obligated to this company in each federal fiscal year (October to September); a negative figure means money taken back. Each year’s file as USAspending last published it (${e((meta && meta.sources && meta.sources.usas && meta.sources.usas.pulled) || '')}).</p>
        ${[...ue.values()].map((r) => `<div class="mrec"><p><b>${e(r.name)}</b> <span class="muted-s">UEI ${e(r.uei)} · ${e(r.state || '')}</span>${why(r.why)}</p>
          <table class="mtab"><thead><tr><th></th><th>Contracts</th><th>Grants, loans and other assistance</th></tr></thead><tbody>${fyRows(r)}</tbody></table>
          ${r.agencies.length ? `<p class="muted-s">Mostly from: ${r.agencies.map(([a, v]) => `${e(a)} (${big(v)})`).join(' · ')}</p>` : ''}
          ${r.top.length ? `<p class="muted-s">Largest awards: ${r.top.map((t) => `${ext(t.url, big(t.amt))} ${e(t.agency || '')}${t.what ? ': ' + e(t.what.toLowerCase()) : ''}`).join(' · ')}</p>` : ''}</div>`).join('')}
        ${kidList.length ? `<details><summary>${n(kidList.length)}${kidList.length >= 20 ? '+' : ''} other recipients name it as their parent in SAM.gov</summary><ul class="mines-list">${kidList.map((r) => `<li><span>${e(r.name)} <span class="muted-s">UEI ${e(r.uei)} · ${e(r.state || '')}</span></span><span class="count">${big(ktot(r))}</span></li>`).join('')}</ul>
          <p class="muted-s">Separate companies, each responsible for its own records; the parent link is what they gave SAM.gov, the government’s registry of contractors.</p></details>` : ''}`);
    }
    if (pac.size) {
      parts.push(`<h3>The company’s political action committee (FEC)</h3>
        <p class="muted-s">A corporate PAC raises voluntary contributions from the company’s employees and shareholders; federal law bars the company itself from giving to candidates. Two-year election cycles.</p>
        ${[...pac.values()].map((p) => `<div class="mrec"><p><b>${ext(p.url, e(p.name))}</b> <span class="muted-s">FEC ${e(p.id)} · ${e(p.state || '')} · connected organization as filed: ${e(p.connected)}</span>${why(p.why)}</p>
          <ul class="mines-list">${Object.entries(p.cycles).map(([cy, c]) => `<li><span><b>${e(cy)} cycle</b> <span class="muted-s">${c.through ? 'through ' + e(c.through) : ''}</span><br>
            ${c.receipts != null ? `raised ${big(c.receipts)} · spent ${big(c.disbursed)} · ` : ''}gave ${big(c.to_candidates)} directly to candidates${Object.keys(c.by_party || {}).length ? ` (${Object.entries(c.by_party).map(([k, v]) => `${big(v)} to ${e(PARTY[k] || k)}`).join(', ')})` : ''}
            ${c.top.length ? `<br><span class="muted-s">largest: ${c.top.map((t) => `${ext(t.url, e(t.name ? title(t.name) : t.id))}${t.party ? ' (' + e(t.party[0]) + (t.office ? ', ' + e(OFFICE[t.office] || t.office) : '') + (t.state ? ' ' + e(t.state) : '') + ')' : ''} ${big(t.amt)}`).join(' · ')}</span>` : ''}</span></li>`).join('')}</ul></div>`).join('')}`);
    }
    if (cl.size) {
      const iss = (meta && meta.lda_issues) || {};
      parts.push(`<h3>Federal lobbying (Lobbying Disclosure Act reports)</h3>
        <p class="muted-s">What lobbying firms reported being paid by this company, or what it reported spending when it lobbies with its own staff (amounts rounded to $10,000; reports under $5,000 give no amount). A company’s own figure already includes what it pays outside firms, so the two are not added together. Calendar years.</p>
        <p class="muted-s"><b>This may not be all of it.</b> Only registrations with the same legal name and a matching state are shown. When a report leaves off the “Inc” or “Corp”, it is shown only if one company here fits, and the match says so. Reports filed under another name, by an affiliate, or from an office in another state (often Washington, DC) are not counted here.</p>
        ${[...cl.values()].map((c) => `<div class="mrec"><p><b>${ext(c.url, e(c.name))}</b> <span class="muted-s">${c.in_house ? 'lobbies in-house' : 'hires lobbying firms'} · ${e(c.state || c.ppb || '')}</span>${why(c.why)}</p>
          <p>${Object.entries(c.years).map(([y, v]) => `${e(y)}: ${v.amt ? big(v.amt) : 'no amount'} <span class="muted-s">(${n(v.reports)} report${v.reports === 1 ? '' : 's'}${v.under_5k ? `, ${n(v.under_5k)} under $5,000 or none given` : ''})</span>`).join(' · ')}</p>
          ${c.firms.length ? `<p class="muted-s">Firms: ${c.firms.map(([f, v]) => `${e(f)}${v ? ' (' + big(v) + ')' : ''}`).join(' · ')}</p>` : ''}
          ${c.issues.length ? `<p class="muted-s">Issues reported: ${c.issues.map((k) => e(iss[k] || k)).join(' · ')}</p>` : ''}
          ${c.latest ? `<p class="muted-s">${ext(c.latest, 'Latest report ↗')}</p>` : ''}</div>`).join('')}`);
    }
    return `<div class="money"><h3 class="big">Money and influence: federal awards, PAC, lobbying</h3>${parts.join('')}
      <p class="muted-s">Each record is tied to this page by the same legal name (a lobbying report may leave off the “Inc” or “Corp”) plus the record placing the company in a state where it has records, and only when it fits one company. All amounts are as the government publishes them. Money is not wrongdoing: these are public records of who is paid and who pays to be heard.</p></div>`;
  }
  function familyMoneyHtml(m) {
    if (!m) return '';
    const li = [];
    if (m.usas) li.push(`<li><span><b>Federal awards (USAspending):</b> ${n(m.usas.recipients)} registration${m.usas.recipients === 1 ? '' : 's'} · ${Object.entries(m.usas.fy).map(([y, v]) => `FY${e(y)} ${big(v.contracts + v.assistance)}`).join(' · ')}</span></li>`);
    for (const p of m.fec || []) li.push(`<li><span><b>PAC:</b> ${ext(p.url, e(p.name))} · gave candidates ${Object.entries(p.to_candidates).map(([cy, v]) => `${big(v)} (${e(cy)} cycle)`).join(', ')}</span></li>`);
    const ly = (t) => Object.entries(t || {}).sort().map(([y, v]) => `${e(y)} ${v ? big(v) : 'no amount'}`).join(' · ');
    if (m.lda) li.push(`<li><span><b>Lobbying:</b> ${[ly(m.lda.in_house) && 'own reported spending ' + ly(m.lda.in_house), ly(m.lda.firms) && 'paid to outside firms ' + ly(m.lda.firms)].filter(Boolean).join('; ')} <span class="muted-s">(${n(m.lda.clients)} client registration${m.lda.clients === 1 ? '' : 's'}; own spending already includes outside firms; may not be all of it)</span></span></li>`);
    return `<article><h2>Money and influence across the family</h2><ul class="mines-list">${li.join('')}</ul><p class="muted-s">Each record counted once, from the company pages above; each page shows the details and why it matched.</p></article>`;
  }
  // The relationship graph (graph.js): the loaded records of one company, plus its corporate family files.
  async function graphData(key) {
    let d = await famGet(key); if (!d) return null;
    if (d.company && d.company.lead !== key) d = (await famGet(d.company.lead)) || d;
    const parts = [d];
    if (d.company) for (const m of d.company.members) if (m.key !== d.kind[0] + '-' + d.id) { const x = await famGet(m.key); if (x) parts.push(x); }
    return { parts, fams: await famFiles(parts) };
  }
  async function famFiles(parts) {
    const ids = [...new Set(parts.flatMap((p) => ((p.corporate || {}).families || []).map((f) => f.id)))].slice(0, 4);
    return (await Promise.all(ids.map((i) => famGet('f-' + i)))).filter(Boolean);
  }
  const graphTools = () => ({ e, n, title, role: roleText, st: (f) => (byFips[f] ? byFips[f].state : undefined), state: (s) => STATES[s] || s, lbs, rowsOf, opsOf, cap: (s) => s.charAt(0).toUpperCase() + s.slice(1), county: (f) => (byFips[f] ? `<a class="btn" href="#county/${e(f)}">${e(place(byFips[f]))}</a>` : ''),
      src: srcRef, paths: !!(meta.families && meta.families.links) });
  async function drawGraph(el, parts) {
    const box = el.querySelector('#relgraph'); if (!box || !window.TPCGraph) return;
    try { window.TPCGraph.mount(box, { parts, fams: await famFiles(parts) }, graphData, graphTools()); } catch (err) { console.error(err); box.remove(); }   // the page works without it
  }
  const STATES = Object.fromEntries('AL Alabama,AK Alaska,AZ Arizona,AR Arkansas,CA California,CO Colorado,CT Connecticut,DE Delaware,DC District of Columbia,FL Florida,GA Georgia,HI Hawaii,ID Idaho,IL Illinois,IN Indiana,IA Iowa,KS Kansas,KY Kentucky,LA Louisiana,ME Maine,MD Maryland,MA Massachusetts,MI Michigan,MN Minnesota,MS Mississippi,MO Missouri,MT Montana,NE Nebraska,NV Nevada,NH New Hampshire,NJ New Jersey,NM New Mexico,NY New York,NC North Carolina,ND North Dakota,OH Ohio,OK Oklahoma,OR Oregon,PA Pennsylvania,RI Rhode Island,SC South Carolina,SD South Dakota,TN Tennessee,TX Texas,UT Utah,VT Vermont,VA Virginia,WA Washington,WV West Virginia,WI Wisconsin,WY Wyoming,PR Puerto Rico,VI U.S. Virgin Islands,GU Guam,AS American Samoa,MP Northern Mariana Islands'.split(',').map((x) => [x.slice(0, 2), x.slice(3)]));
  const GRAPH = '<article id="relgraph"></article>';
  async function renderFamily(key, el, d) {
    el.innerHTML = `<div class="fp-wrap prose wide">
      <div class="fp-crumb"><a href="#">Home</a> / <span>Corporate family</span></div>
      <header><p class="eyebrow">CORPORATE FAMILY${d.lei ? ' · LEI ' + e(d.lei) : ''}${d.cik ? ' · SEC CIK ' + e(d.cik) : ''}</p><h1 class="serif">${e(d.name || 'Corporate family')}</h1>
      <p class="lede2">${n(d.members.length)} company pages on The People’s Case are tied to ${e(d.name || 'this company')} through the global company register (GLEIF) or its SEC filings: as the company itself, a subsidiary its annual report names, or a mine operator whose mines its mine-safety exhibit lists.</p></header>
      <div class="btns">${d.lei ? `<a class="btn" href="https://search.gleif.org/#/record/${e(d.lei)}" target="_blank" rel="noopener">GLEIF record ↗</a>` : ''}${d.cik ? `<a class="btn" href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${e(d.cik)}" target="_blank" rel="noopener">SEC filings ↗</a>` : ''}</div>
      ${GRAPH}
      <article><h2>Companies in this family (${n(d.members.length)})</h2><ul class="mines-list">${d.members.map((m) => `<li><span>${famLink(m.key, m.name)} <span class="muted-s">${e(m.kind)}</span><br><span class="muted-s">tied through ${m.via.map(e).join(' and ')}${m.lei ? ' · LEI ' + e(m.lei) : ''}${m.sec ? ' · CIK ' + e(m.sec) : ''}</span></span></li>`).join('')}</ul>
      <p class="muted-s">Each company page says exactly why it is tied here. A parent and its subsidiaries are separate companies, each responsible for its own records.</p></article>
      ${familyMoneyHtml(d.money)}
      <p class="note">Not legal advice. Named here? <a href="#corrections">Request a correction or publish a reply</a>.</p>
      ${srcLine(Object.keys(d.sources || {}))}
    </div>`;
    drawGraph(el, [d]);
  }
  // Companies EPA's record names at the same sites, and pages with the same legal name that nothing ties together.
  const sideRow = (x) => `<li data-t="${e((x.name + ' ' + x.site).toLowerCase())}"><span><b>${famLink(x.key, x.name)}</b> <span class="muted-s">${roleText(x.theirs)} where this one is ${roleText(x.mine)}</span><br><span class="muted-s">for example ${e(x.site)}, ${cplace(x.fips)} · FRS ${e(x.frs)}</span></span><span class="count">${n(x.sites)} site${x.sites === 1 ? '' : 's'}</span></li>`;
  const SIDE_NOTE = 'Companies EPA’s record gives as owner, operator or parent of a site where it also gives this one. EPA puts no dates on these, so one can have followed the other, and it doesn’t mean either owns the other.';
  const sameHtml = (d) => { const v = d.same_name || []; if (!v.length) return '';
    return `<p class="muted-s">${d.kind === 'epa' || d.kind === 'employer' ? 'These pages have the same legal name. The records on this page are the ones nothing ties to them: they are in other states, or more than one company here has the name.' : 'There are more records under this legal name, in states where this company has none here, or where more than one company has the name. Nothing in them shows whether it’s the same company.'}</p><ul class="mines-list">${v.map((x) => `<li><span>${famLink(x.key, x.name)} <span class="muted-s">${e(x.kind)}</span></span>${x.states ? `<span class="count">${x.inspections || x.wage_cases || x.homes || x.nuclear || x.wells || x.plants || x.pipelines || Object.keys(x.more || {}).length ? [x.inspections ? `${n(x.inspections)} OSHA inspection${x.inspections === 1 ? '' : 's'}` : '', x.wage_cases ? `${n(x.wage_cases)} wage case${x.wage_cases === 1 ? '' : 's'}` : '', x.homes ? `named by ${n(x.homes)} nursing home${x.homes === 1 ? '' : 's'}` : '', x.nuclear ? `${n(x.nuclear)} nuclear record${x.nuclear === 1 ? '' : 's'}` : '', x.wells ? wellsN(x.wells) : '', x.plants ? plantsN(x.plants) : '', x.pipelines ? pipesN(x.pipelines) : '', ...XL.map(([t, y]) => ((x.more || {})[t] ? y.word(x.more[t]) : ''))].filter(Boolean).join(', ') : `${n(x.sites)} site${x.sites === 1 ? '' : 's'}, ${n(x.cases)} case${x.cases === 1 ? '' : 's'}`} in ${n(x.states.length)} state${x.states.length === 1 ? '' : 's'}</span>` : ''}</li>`).join('')}</ul>`; };
  // Pages for names only EPA's records have come in bundles (collector/epa_companies.py computes the same number).
  const bundleOf = (k) => { let h = 0; for (let i = 0; i < k.length; i++) h = (h * 31 + k.charCodeAt(i)) % 65521; return h % 1024; };
  const bundles = new Map();
  const ecoGet = async (k) => { const b = bundleOf(k); if (!bundles.has(b)) { if (bundles.size > 20) bundles.clear(); bundles.set(b, await natJSON('nat/eco/' + b + '.json')); } return bundles.get(b)[k] || null; };
  // Employers only the Labor Department's records have: the same bundles, with the column names kept once per file (collector/osha_companies.py).
  const wpGet = async (k) => { const f = 'nat/wp/' + bundleOf(k) + '.json'; if (!bundles.has(f)) { if (bundles.size > 20) bundles.clear(); bundles.set(f, await natJSON(f)); } const w = bundles.get(f), d = w.pages[k]; if (!d) return null;
    const c = Array.isArray(w.cols) ? { osha: w.cols } : w.cols, o = { ...d, kind: 'employer', totals: { osha: d.totals.by_state, ...d.totals } };   // the older layout had inspections only
    for (const t of ['osha', 'wage', 'care', 'nuke', 'well', 'plant', 'pipe', ...Object.keys(XS)]) if (d[t]) o[t] = { ...d[t], cols: c[t] };
    return o; };
  const famGet = async (k) => { if (k.startsWith('w-')) { try { return await wpGet(k); } catch (err) { return null; } } if (k.startsWith('e-')) { try { return await ecoGet(k); } catch (err) { return null; } } try { return await natJSON('nat/fam/' + k + '.json'); } catch (err) { return null; } };
  const maybeHtml = (d) => d.maybe && d.maybe.length ? `<h3>Possibly the same company (${n(d.maybe.length)})</h3><p class="muted-s">Same or nearly the same name, but nothing in the records confirms it, so these stay separate until checked. Never treat these as the same company.</p><ul class="mines-list">${d.maybe.map((m) => `<li><span>${famLink(m.key, m.name)} <span class="muted-s">${e(m.kind)}</span><br><span class="muted-s">${m.why.map(e).join(' · ')}</span></span></li>`).join('')}</ul>` : '';
  NAT.renderCompany = async (key, el) => {
    await initReady; lists.clear();
    el.innerHTML = '<div class="fp-wrap prose wide"><p class="muted-s">Loading company…</p></div>';
    let d = /^[copfew]-[a-z0-9-]+$/i.test(key) && (await NAT.load()) ? await famGet(key) : null;
    if (!d) { el.innerHTML = tooOld ? OLD : '<div class="fp-wrap prose"><h1 class="serif">Company not found</h1><p>No company page under that name. Try the search box.</p><p><a href="#">Home</a></p></div>'; return; }
    if (d.kind === 'family') { renderFamily(key, el, d); return; }
    if (d.company && d.company.lead !== key) { location.replace('#company/' + d.company.lead); return; }
    const parts = [d];
    if (d.company) for (const m of d.company.members.slice(1)) { const x = await famGet(m.key); if (x) parts.push(x); }
    const wp = parts.filter((x) => x.well);                 // joined records can each carry the same wells: show them once
    if (wp.length > 1 && wp.every((x) => x.well.total === x.well.rows.length)) {
      const w = wp[0].well, c = w.cols, id = c.indexOf('id'), all = [...new Map(wp.flatMap((x) => x.well.rows).map((r) => [r[id], r])).values()];
      const sum = (k) => all.reduce((t, r) => t + (r[c.indexOf(k)] || 0), 0), size = (r) => r[c.indexOf('wells')] + r[c.indexOf('first')];
      parts[parts.indexOf(wp[0])] = { ...wp[0], sources: Object.assign({}, ...wp.map((x) => x.sources)), well: { ...w, rows: all.sort((p, q) => size(q) - size(p)), total: all.length, ...Object.fromEntries(['wells', 'active', 'idle', 'orphan', 'plugged', 'new', 'other', 'first'].map((k) => [k, sum(k)])) } };
      for (const x of wp.slice(1)) parts[parts.indexOf(x)] = { ...x, well: null };
    }
    const pp = parts.filter((x) => x.plant);              // the same for power plants
    if (pp.length > 1 && pp.every((x) => x.plant.total === x.plant.rows.length)) {
      const w = pp[0].plant, c = w.cols, at = (k) => c.indexOf(k), all = [...new Map(pp.flatMap((x) => x.plant.rows).map((r) => [r[at('id')] + r[at('name')], r])).values()];
      const sum = (k) => Math.round(all.reduce((t, r) => t + (r[at(k)] || 0), 0) * 10) / 10;
      parts[parts.indexOf(pp[0])] = { ...pp[0], sources: Object.assign({}, ...pp.map((x) => x.sources)), plant: { ...w, rows: all.sort((p, q) => q[at('mw')] - p[at('mw')] || q[at('new_mw')] - p[at('new_mw')]), total: new Set(all.map((r) => r[at('id')])).size, ...Object.fromEntries(['run', 'own', 'run_mw', 'own_mw', 'co2'].map((k) => [k, sum(k)])) } };
      for (const x of pp.slice(1)) parts[parts.indexOf(x)] = { ...x, plant: null };
    }
    const pj = parts.filter((x) => x.pipe);               // and for pipelines
    if (pj.length > 1 && pj.every((x) => x.pipe.total === x.pipe.rows.length)) {
      const w = pj[0].pipe, c = w.cols, at = (k) => c.indexOf(k), all = [...new Map(pj.flatMap((x) => x.pipe.rows).map((r) => [r[at('id')], r])).values()];
      const sum = (k) => Math.round(all.reduce((t, r) => t + (r[at(k)] || 0), 0) * 10) / 10, first = (r) => (r[at('what')] === 'S' ? 0 : r[at('viol')] ? 1 : 2);
      parts[parts.indexOf(pj[0])] = { ...pj[0], sources: Object.assign({}, ...pj.map((x) => x.sources)), pipe: { ...w, rows: all.sort((p, q) => first(p) - first(q) || (p[at('date')] < q[at('date')] ? 1 : -1)), total: all.length, ...Object.fromEntries(['spills', 'sig', 'killed', 'hurt', 'bbl', 'cost', 'cases', 'fine', 'miles', 'services'].map((k) => [k, sum(k)])) } };
      for (const x of pj.slice(1)) parts[parts.indexOf(x)] = { ...x, pipe: null };
    }
    // and for inspections, wage cases, EPA sites and EPA cases: each record once, with the totals added up again from the rows
    const ONCE = { osha: ['insp', ['viol', 'serious', 'willful', 'repeat', 'open', 'penalty', 'deaths'], (r) => [r.viol ? 0 : 1, r.date]], wage: ['case', ['viol', 'workers', 'back', 'penalty', 'minors'], (r) => [r.viol ? 0 : 1, r.end]],
      epa_sites: ['frs', [], (r) => [-r.level, '']], epa_cases: ['case', [], (r) => [0, String(r.year || '')]] };
    for (const [t, [id, sums, by]] of Object.entries(ONCE)) {
      const pt = parts.filter((y) => y[t] && y[t].cols), w = pt.length > 1 && pt[0][t]; if (!w || !pt.every((y) => (y[t].rows_total || y[t].total) === y[t].rows.length && y[t].cols.join() === w.cols.join())) continue;
      const at = w.cols.indexOf(id), all = [...new Map(pt.flatMap((y) => y[t].rows).map((r) => [r[at], r])).values()].map((r) => [obj(w.cols, r), r]).map(([o, r]) => [by(o), o, r]).sort((p, q) => p[0][0] - q[0][0] || (p[0][1] < q[0][1] ? 1 : p[0][1] > q[0][1] ? -1 : 0));
      const os = all.map((v) => v[1]), only = os.filter((o) => (o.parties || []).length === 1 && !o.others), add = (k, v = os) => v.reduce((a, o) => a + (o[k] || 0), 0);
      const extra = t === 'epa_sites' ? { rows_total: os.length, flagged: os.filter((o) => o.level).length } : t === 'epa_cases' ? { alone: only.length, federal_alone: add('federal', only) } : { cited: os.filter((o) => o.viol).length };
      parts[parts.indexOf(pt[0])] = { ...pt[0], sources: Object.assign({}, ...pt.map((y) => y.sources)), [t]: { ...w, rows: all.map((v) => v[2]), total: os.length, ...Object.fromEntries(sums.map((k) => [k, add(k)])), ...extra } };
      for (const y of pt.slice(1)) parts[parts.indexOf(y)] = { ...y, [t]: null };
    }
    for (const [t, x] of XL) {                            // and for every kind in sect.js
      const pt = parts.filter((y) => y[t]); if (pt.length < 2 || !pt.every((y) => y[t].total === y[t].rows.length)) continue;
      const w = pt[0][t], c = w.cols, id = c.indexOf('id'), all = [...new Map(pt.flatMap((y) => y[t].rows).map((r) => [r[id], r])).values()].map((r) => [x.order(obj(c, r)), r]);
      all.sort((p, q) => p[0] - q[0] || (p[1][c.indexOf('date')] < q[1][c.indexOf('date')] ? 1 : -1));
      parts[parts.indexOf(pt[0])] = { ...pt[0], sources: Object.assign({}, ...pt.map((y) => y.sources)), [t]: { ...w, rows: all.map((v) => v[1]), total: all.length, ...Object.fromEntries(x.sums.map((k) => [k, all.reduce((a, v) => a + (v[1][c.indexOf(k)] || 0), 0)])) } };
      for (const y of pt.slice(1)) parts[parts.indexOf(y)] = { ...y, [t]: null };
    }
    const ps = parts.map(companyPart);
    const one = parts.length === 1, bare = d.kind === 'epa' || d.kind === 'employer', checked = !bare || !!(meta.families || {}).name_pages;   // older data hadn't matched these names
    const nm = (k) => (d.company.members.find((x) => x.key === k) || {}).name || '';
    // topics, most serious first, then a fixed order
    const sig = new Set(), twin = (x) => { if (one || !x.rows || ['mine', 'past', 'fac', 'ops'].includes(x.k)) return false; const v = x.k + JSON.stringify(x.rows); return sig.has(v) || (sig.add(v), false); };   // joined records can each carry the very same list: show it once
    const all = ps.flatMap((p, i) => p.topics.map((x) => ({ ...x, id: one ? x.id : x.id + i, part: i }))).filter((x) => !twin(x)), side = all.filter((x) => x.k === 'side');
    const best = {}; for (const x of all) if (x.top[0] && (!best[x.k] || x.top[0][0] > best[x.k].top[0][0])) best[x.k] = x;
    if (best.esite && best.esite.hot && best.fac && best.fac.top[0][3] && best.fac.top[1]) best.fac = { ...best.fac, top: best.fac.top.slice(1) };   // one line about flags is enough
    const ranked = Object.values(best).sort((a, b) => b.top[0][0] - a.top[0][0]).slice(0, 5), short = ranked.length > 1 ? ranked : [];
    const rank = (x) => { const k = x.last ? -1 : short.findIndex((y) => y.id === x.id); return k < 0 ? 50 + ORDER.indexOf(x.k) : k; };
    const main = all.filter((x) => x.k !== 'side').sort((a, b) => rank(a) - rank(b));
    for (const x of main) if (main.some((y) => y !== x && y.title === x.title)) x.sub = [x.sub, `from its ${{ controller: 'mine controller', operator: 'mine operator', parent: 'toxics inventory', epa: 'EPA', employer: 'other' }[x.kind]} record`].filter(Boolean).join(' · ');
    if (main.length < 3) for (const x of main) x.open = true;
    // who is behind it
    const wide = nameOnly(parts), corp = parts.map((x) => x.corporate || {}), sec = (corp.find((x) => x.sec) || {}).sec, reg = parts.flatMap((x) => x.registry || [])[0], money = moneyHtml(parts.map((x) => x.money)), M = parts.map((x) => x.money).filter(Boolean);
    const own = [...new Set([regHtml(parts), ...parts.map(corpHtml), money])].filter(Boolean).join(''), fams = corp.some((x) => (x.families || []).length);
    const tick = sec && (sec.tickers || [])[0], exch = sec && (sec.exchanges || [])[0];
    const ownSub = [sec ? (tick ? `traded as ${e(tick)}${exch ? ` on ${e(exch)}` : ''}` : 'files with the SEC') : '', reg ? `formed in ${e(placeName(reg.home))}` : '', fams ? 'part of a corporate family' : corp.some((x) => x.lei) && !sec ? 'in the global company register' : '',
      M.length ? andList([M.some((m) => ((m.usas || {}).recipients || []).length) ? 'federal contracts and grants' : '', M.some((m) => (m.fec || []).length) ? 'PAC' : '', M.some((m) => (m.lda || []).length) ? 'lobbying' : ''].filter(Boolean)) : ''].filter(Boolean).join(' · ').replace(/^./, (c) => c.toUpperCase());
    const same = [...new Set([...parts.map(sameHtml), ...parts.map(maybeHtml)])].filter(Boolean).join(''), sameN = new Set(parts.flatMap((x) => [...(x.same_name || []), ...(x.maybe || [])].map((y) => y.key))).size;
    const graph = !(d.kind === 'employer' && !d.corporate && !((d.money || {}).usas || {}).sam_children_total) && window.TPCGraph;
    const behind = [own ? { id: 'own', title: money && own !== money ? 'Owners and money' : money ? 'Federal money and influence' : 'Owners and registers', sub: ownSub, num: '', html: (wide ? WIDE : '') + own } : null, ...side.map((x) => ({ ...x, sub: 'owner, operator or parent of the same sites' })),
      same ? { id: 'same', title: 'Same name, not joined', sub: 'pages that may or may not be this company', num: n(sameN), html: same } : null, graph ? { id: 'graph', title: 'How it’s connected', sub: 'the map of linked companies, and the path between two of them', num: '', html: GRAPH } : null].filter(Boolean);
    const byId = new Map([...main, ...behind].map((x) => [x.id, x]));
    // what this page goes by
    const sts = [...new Set(parts.flatMap((x) => x.totals.states || []))], terr = sts.some((x) => /^(DC|PR|VI|GU|AS|MP)$/.test(x)), also = [...new Set(parts.flatMap((x) => x.also || []))];
    const hqName = (v) => { const [c, ...r] = v.split(','); return e([title(c), ...r].join(',')); };
    const hq = sec && sec.hq ? (wide ? ` The company of this name that files with the SEC has its head office in ${hqName(sec.hq)}.` : ` Head office in ${hqName(sec.hq)}.`) : '';
    const why = one ? (bare ? `${ps[0].more} Two businesses in different states can have the same legal name. “LLC” and “Inc” stay apart.` : '') : `These records are joined as one company under our open matching rule: the same legal name (legal form kept, so “LLC” and “Inc” stay apart) plus a fact that ties them. Each record keeps its own official ID: ${d.company.members.map((m) => `<b>${e(m.name)}</b> (${e(m.kind)})`).join('; ')}.<br><b>Why:</b> ${d.company.why.map((w) => `${e(nm(w.a))} + ${e(nm(w.b))}: ${w.why.map(e).join(', ')}`).join('; ')}. Joins are re-made from the records every week. Wrong join? <a href="#corrections">Tell us</a>.${parts.some((x) => x.kind === 'controller') && parts.some((x) => x.kind === 'operator') ? ' Mines it both controls and runs are in both lists, so don’t add them up.' : ''}`;
    const goes = one ? (bare ? (sts.length > 1 ? 'This page goes by the exact name, which can be more than one company.' : 'This page goes by the exact legal name.') : ps[0].who) : `${n(parts.length)} federal records joined as one company.`;
    const whyText = [why, also.length ? `Also written: ${also.slice(0, 12).map(e).join('; ')}.` : ''].filter(Boolean).join(' ');
    el.innerHTML = `<div class="fp-wrap prose cp">
      <div class="fp-crumb"><a href="#">Home</a> / <span>Company</span></div>
      <header><h1 class="serif">${e(d.name)}</h1>${sts.length || hq ? `<p class="who">${sts.length ? `On record in ${sts.length === 1 ? e(STATES[sts[0]] || sts[0]) : `${n(sts.length)} states${terr ? ' and territories' : ''}`}.` : ''}${hq}</p>` : ''}
      <div class="goes"><p>${goes}${whyText ? ' <button type="button" class="lk" data-why aria-expanded="false">Why?</button>' : ''}</p>${whyText ? `<p class="nt" hidden>${whyText}</p>` : ''}</div></header>
      ${short.length ? `<section class="short" aria-labelledby="cpShort"><h2 id="cpShort">THE SHORT VERSION</h2><ul>${short.map((x) => `<li><button type="button" data-open="${e(x.id)}"><b${x.top[0][3] ? ' class="hot"' : ''}>${x.top[0][1]}</b><span>${x.top[0][2]}</span><i aria-hidden="true">›</i></button></li>`).join('')}</ul></section>` : ''}
      ${main.length ? `<section><h2 class="grp">EVERYTHING ON RECORD</h2>${main.map(topicHtml).join('')}</section>` : ''}
      ${behind.length ? `<section><h2 class="grp">WHO IS BEHIND IT</h2>${behind.map(topicHtml).join('')}</section>` : ''}
      <div class="cpend"><button type="button" class="lk" data-show="cpHas" aria-expanded="false">What this page has, and what it doesn’t</button><a class="lk" href="#corrections">Report a mistake or reply</a><button type="button" class="lk" data-show="cpSrc" aria-expanded="false">Archive and sources</button></div>
      <div id="cpHas" hidden><ul class="coverage">
        ${ps.map((p) => `<li>✓ ${p.cover}</li>`).join('')}${meta.sources.osha_insp ? `<li>${parts.some((x) => x.osha) ? '✓ Workplace inspections (OSHA and state programs), last 10 years, where the employer has this legal name' : '✗ Workplace inspections (OSHA): none in the last 10 years under this exact legal name in the states above (an employer can be listed under a store or trade name)'}</li>` : ''}${meta.sources.whd ? `<li>${parts.some((x) => x.wage) ? '✓ Federal wage and hour cases, last 10 years, where the employer has this legal name' : '✗ Federal wage and hour cases: none in the last 10 years under this exact legal name in the states above'}</li>` : ''}${meta.sources.nh_own ? `<li>${parts.some((x) => x.care) ? '✓ Nursing homes that name it as owner, operator, lender or other party (Medicare)' : '✗ Nursing homes: Medicare’s ownership file doesn’t have this exact legal name in the states above'}</li>` : ''}${meta.sources.nrc_list ? `<li>${parts.some((x) => x.nuke) ? '✓ Nuclear plants it owns or runs, or nuclear enforcement actions that name it (NRC, EIA)' : '✗ Nuclear plants and enforcement: this exact legal name isn’t in those lists for the states above'}</li>` : ''}${wellStates().length ? `<li>${parts.some((x) => x.well) ? '✓' : '✗'} Oil and gas wells (${e(andList(wellStates().map((s) => STATES[s])))} only)${parts.some((x) => x.well) ? ', where the operator (in Kentucky, the first driller) has this legal name' : ': none under this exact legal name in the states above'}</li>` : ''}${plantSt().year ? `<li>${parts.some((x) => x.plant) ? '✓ Power plants it runs or owns (EIA), with their carbon dioxide (EPA)' : '✗ Power plants: EIA lists none under this exact legal name in the states above'}</li>` : ''}${XL.map(([t, x]) => (meta.cols[t] ? `<li>${parts.some((y) => y[t]) ? '✓ ' + x.has : '✗ ' + x.none}</li>` : '')).join('')}${pipeSt().as_of ? `<li>${parts.some((x) => x.pipe) ? '✓ Pipeline spills, federal pipeline cases and gas systems (PHMSA)' : '✗ Pipelines: PHMSA’s files have none under this exact legal name in the states above'}</li>` : ''}
        ${d.kind === 'employer' && !checked ? '<li>✗ Not checked yet for names that come only from other federal or state records: the global company register (GLEIF), SEC filings, state business registers, federal contracts and grants, the company’s PAC and lobbying</li><li>✗ EPA sites, EPA cases, mines and toxic releases: nothing joined to this name here</li></ul>' : `<li>${parts.some((x) => x.corporate && Object.keys(x.corporate).length) ? '✓ Global company register (GLEIF LEI) and SEC filings, where the records tie them' : bare && d.same_name ? '✗ Global company register (GLEIF) and SEC filings: not matched, because another page here has the same legal name' : bare ? '✗ No clear match in the global company register (GLEIF) or SEC filings (most private companies have neither, and a name that more than one company has there is never matched)' : '✗ No match in the global company register (GLEIF) or SEC filings (most private companies have neither)'}</li>${bare && !checked ? '<li>✗ Not checked yet for names that come only from EPA’s records: state business registers, federal contracts and grants, the company’s PAC and lobbying</li>' : ''}${checked && regStates().length ? `<li>${parts.some((x) => x.registry) ? `✓ State business registers (${e(andList(regStates()))} only): where the company was formed` : `✗ State business registers: no clear match in the ones we check (${e(andList(regStates()))})`}</li>` : ''}${!checked ? '' : `<li>${parts.some((x) => x.money) ? '✓' : '✗'} Federal contracts and grants (USAspending), the company’s PAC (FEC) and federal lobbying (LDA)${parts.some((x) => x.money) ? ', where a record matches this company' : ': nothing matched this company’s legal name and states (a company can file under another name)'}${meta && meta.sources && !meta.sources.lda ? '. Lobbying reports: not collected yet' : ''}</li>`}${d.kind === 'employer' ? '<li>✗ EPA sites, EPA cases, mines and toxic releases: nothing joined to this name here</li>' : ''}${one && !bare ? `<li>✗ Not yet joined: ${d.kind === 'parent' ? 'mines' : 'EPA sites and toxic releases'} of the same company where the records don’t confirm it’s the same company</li>` : ''}</ul>`}</div>
      <div id="cpSrc" hidden>${srcLine([...new Set(parts.flatMap((x) => Object.keys(x.sources || {}).filter((k) => !k.startsWith('wells_') || x.well && (x.well.total > x.well.rows.length || x.well.rows.some((w) => 'wells_' + String(w[x.well.cols.indexOf('state')]).toLowerCase() === k)))))])}</div>
      <p class="muted-s">A blank means “not collected”, never “clean”. “Linked to” never means “did this”. Not legal advice.</p>
    </div>`;
    const drawn = new Set(), open = (id) => { const x = document.getElementById('tp-' + id); if (!x) return; x.open = true; x.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' }); x.querySelector('summary').focus({ preventScroll: true }); };
    el.oninput = listInput;
    el.onclick = (ev) => {
      const w = ev.target.closest('[data-why]'), o = ev.target.closest('[data-open]'), a = ev.target.closest('[data-all]'), h = ev.target.closest('[data-show]');
      if (w || h) { const box = h ? document.getElementById(h.dataset.show) : w.closest('.ti, .goes').querySelector('.nt'), b = w || h; box.hidden = !box.hidden; b.setAttribute('aria-expanded', String(!box.hidden)); if (h && !box.hidden) box.scrollIntoView({ block: 'nearest' }); }
      else if (o) open(o.dataset.open);
      else if (a) { const x = byId.get(a.dataset.all), box = el.querySelector(`[data-list="${CSS.escape(x.id)}"]`); box.innerHTML = table(x.rows, '', x.fn, x.id); a.remove(); const f = box.querySelector('input'); if (f) f.focus({ preventScroll: true }); }
      else listClick(ev);
    };
    const gr = el.querySelector('#tp-graph');
    if (gr) { famFiles(parts).then((f) => { if (!window.TPCGraph.model(parts, f, graphTools()).nodes.length) gr.remove(); }).catch(() => gr.remove());
      gr.addEventListener('toggle', () => { if (gr.open && !drawn.has(gr)) { drawn.add(gr); drawGraph(el, parts); } }); }
  };

  // ------------------------------------------------------------ how two companies are connected (path.js) ----
  const srcRef = (k) => { const s = meta.sources[k]; return s ? `<a href="${e(s.url)}" target="_blank" rel="noopener">${e(s.title)}</a>, pulled ${e((s.pulled || '').slice(0, 10))}` : ''; };
  let linkIx = null;
  async function pages() { if (!searchRows) { try { searchRows = (await natJSON('nat/search.json')).rows; } catch (err) { searchRows = []; } } return searchRows; }
  // [id, name, sites, cases, states] for every name-only page; loaded with the first search
  let nameRows = null;
  async function names() { if (!nameRows) { try { nameRows = meta.families && meta.families.epa_names ? (await natJSON('nat/names.json')).rows : []; } catch (err) { nameRows = []; } } return nameRows; }
  const nameWhat = (r) => { const k = r[4].split(' ').length; return `${[r[2] ? `${n(r[2])} EPA site${r[2] === 1 ? '' : 's'}` : '', r[3] ? `${n(r[3])} EPA case${r[3] === 1 ? '' : 's'}` : ''].filter(Boolean).join(', ')} · ${k === 1 ? e(STATES[r[4]] || r[4]) : n(k) + ' states'}`; };
  const nameHits = (rows, v, k) => { const q = (s) => s.toLowerCase().replace(/[.,]/g, ' ').replace(/\s+/g, ' ').trim(), w = q(v);
    return rows.map((r) => [q(r[1]), r]).filter(([s]) => s.includes(w)).sort((x, y) => (y[0].startsWith(w) - x[0].startsWith(w)) || (y[1][2] + y[1][3]) - (x[1][2] + x[1][3])).slice(0, k).map(([, r]) => r); };
  NAT.renderPath = async (a, b, el) => {
    await initReady;
    el.innerHTML = '<div class="fp-wrap prose wide"><p class="muted-s">Loading the links between companies…</p></div>';
    const ok = (k) => (/^[copfew]-[a-z0-9-]+$/i.test(k || '') ? k : null);
    try { if (!(await NAT.load())) throw new Error('no data'); linkIx = linkIx || window.TPCPath.index(await natJSON('nat/links.json')); } catch (err) {
      el.innerHTML = tooOld ? OLD : '<div class="fp-wrap prose"><h1 class="serif">Not available right now</h1><p>The list of links between companies didn’t load. Try again in a few minutes.</p><p><a href="#">Home</a></p></div>'; return; }
    const what = { controller: 'MSHA controller', operator: 'mine operator', parent: 'parent company (TRI)', family: 'corporate family' }, by = new Map(), [rows, extra] = await Promise.all([pages(), names()]);
    for (const r of rows) if (r[4]) { by.set(r[4], { key: r[5] || r[4], name: r[2] }); }
    for (const r of extra) by.set('e-' + r[0], { key: 'e-' + r[0], name: r[1] });
    for (const [k, x] of linkIx.nodes) if (k.startsWith('w-')) by.set(k, { key: k, name: x.name });
    const lead = (k) => (ok(k) && by.has(k) ? by.get(k).key : null);
    window.TPCPath.render(el, linkIx, lead(a), lead(b), { e, n, role: roleText, src: srcRef, label: (k) => by.get(k),
      companies: async (q) => { const v = q.toLowerCase(), seen = new Set();
        const more = (await wsFind(q, 2000).catch(() => ({ rows: [] }))).rows.filter((r) => linkIx.adj.has('w-' + r[0])).slice(0, 8);
        return rows.filter((r) => r[4] && (r[2] || '').toLowerCase().includes(v)).sort((x, y) => (y[2].toLowerCase().startsWith(v) - x[2].toLowerCase().startsWith(v)) || y[3].length - x[3].length)
          .filter((r) => { const k = r[5] || r[4]; return seen.has(k) ? false : seen.add(k); }).slice(0, 12)
          .map((r) => ({ key: r[5] || r[4], name: r[2], what: `${what[r[0]] || ''} · ${n(r[3].length)} ${r[3].length === 1 ? 'county' : 'counties'}` })).concat(nameHits(extra, q, 8).map((r) => ({ key: 'e-' + r[0], name: r[1], what: `name in EPA records · ${nameWhat(r).replace(/<[^>]*>/g, '')}` }))).concat(more.map((r) => ({ key: 'w-' + r[0], name: r[1], what: 'name in other federal or state records' }))); } });
  };

  // ------------------------------------------------------------ search ----
  // Employers only the Labor Department's records have are too many for one list: they are filed by the first three letters of each word, and a search
  // opens the smallest list that can answer it. Every word typed must start a word of the name (collector/osha_companies.py: words, starts).
  const wsWords = (s) => { const out = []; let run = '';
    for (const w of [...s.toLowerCase().replace(/[.'’]/g, '').replace(/[^a-z0-9]+/g, ' ').trim().split(' '), '']) { if (/^[a-z]$/.test(w)) { run += w; continue; } if (run) out.push(run); run = ''; if (w) out.push(w); }
    return out; };
  let wsIndex = null;
  const wsFind = async (q, k) => { if (!meta.families || !(meta.families.employer_names || meta.families.osha_names)) return { rows: [], total: 0 };
    wsIndex = wsIndex || await natJSON('nat/ws/index.json');
    const ws = wsWords(q), at = ws.map((w) => w.slice(0, 3)).filter((w) => wsIndex[w]).sort((a, b) => wsIndex[a] - wsIndex[b])[0];
    if (!at) return { rows: [], total: 0 };
    const key = ws.join(' '), hit = (await natJSON('nat/ws/' + bundleOf(at) + '.json'))[at].map((r) => [wsWords(r[1]), r]).filter(([v]) => ws.every((w) => v.some((x) => x.startsWith(w)))).map(([v, r]) => [v.join(' ').startsWith(key), r]);
    return { rows: hit.sort((a, b) => (b[0] - a[0]) || weight(b[1]) - weight(a[1])).slice(0, k).map(([, r]) => r), total: hit.length }; };
  const weight = (r) => r[2] + (r[5] || 0) + (r[7] || 0) + (r[8] || 0) + Math.min(r[9] || 0, 100) + (r[10] || 0) + r.slice(13).reduce((a, v) => a + v, 0);      // a company can have thousands of wells
  // The kinds of record a company page has, one letter each (collector/osha_companies.py: HAS). Data made before the letters has none: no buttons then.
  const HAS = { M: 'Mines', E: 'EPA sites', C: 'EPA cases', T: 'Toxic releases', K: 'Coal permits and federal land', O: 'Workplace inspections', W: 'Wage cases', H: 'Nursing homes', N: 'Nuclear', G: 'Oil and gas wells', P: 'Power plants', L: 'Pipelines', ...Object.fromEntries(XL.map(([, x]) => [x.letter, x.label])), A: 'Federal contracts and grants', B: 'PAC or lobbying' };
  document.addEventListener('click', async (ev) => {
    const b = ev.target.closest('[data-stype]'), box = b && b.closest('#natRes'); if (!box) return;
    const k = b.dataset.stype, html = await searchBody(box.dataset.q, k); if (!document.contains(box)) return;
    box.innerHTML = html; const p = document.getElementById('pilotRes'); if (p) p.hidden = !!k && k !== 'M';
    const f = box.querySelector(`[data-stype="${k}"]`); if (f) f.focus();
  });
  NAT.search = async (q) => { const h = await searchBody(q, ''); return h.trim() ? `<div id="natRes" data-q="${e(q)}">${h}</div>` : ''; };
  const searchBody = async (q, type) => {
    if (!(await NAT.load())) return '';
    const v = q.toLowerCase().replace(/[.,]/g, ' ').replace(/\s+/g, ' ').trim();
    const words = v.replace(/\b(county|parish|borough)\b/g, '').trim();
    const st = (v.match(/\b([a-z]{2})$/) || [])[1];
    const cties = idx.filter((c) => { const nm = c.name.toLowerCase().replace(/\b(county|parish|borough|census area|municipality)\b/g, '').trim();
      const w = st ? words.replace(/\s[a-z]{2}$/, '').trim() : words; return w && nm.startsWith(w) && (!st || c.state.toLowerCase() === st); }).slice(0, 12);
    if (!searchRows) { try { const s = await natJSON('nat/search.json'); searchRows = s.rows; } catch (err) { searchRows = []; } }
    const ecoAll = v.length < 3 ? [] : nameHits(await names(), v, Infinity);
    const seen = new Set();
    const cosAll = v.length < 3 ? [] : searchRows.filter((r) => (r[2] || '').toLowerCase().includes(v)).sort((a, b) => b[3].length - a[3].length)
      .filter((r) => !r[4] || !r[5] || (seen.has(r[5]) ? false : seen.add(r[5])));
    const empAll = v.length < 3 ? { rows: [], total: 0 } : await wsFind(q, Infinity).catch(() => ({ rows: [], total: 0, failed: true }));
    const kinds = {}; for (const h of [...cosAll.map((r) => r[7]), ...ecoAll.map((r) => r[5]), ...empAll.rows.map((r) => r[12])]) for (const k of h || '') kinds[k] = (kinds[k] || 0) + 1;
    const ok = (h) => !type || (h || '').includes(type), most = type ? 50 : 25;
    const cos = cosAll.filter((r) => ok(r[7])).slice(0, type ? 50 : 15), eco0 = ecoAll.filter((r) => ok(r[5])), eco = eco0.slice(0, most), emp0 = empAll.rows.filter((r) => ok(r[12])), emp = { rows: emp0.slice(0, most), total: emp0.length, failed: empAll.failed };
    const pick = Object.keys(HAS).filter((k) => kinds[k]), total = cosAll.length + ecoAll.length + empAll.rows.length;
    const chips = pick.length > 1 ? `<div class="mfchips sfchips" role="group" aria-label="Show companies with">${[['', 'All', total], ...pick.map((k) => [k, HAS[k], kinds[k]])].map(([k, t, c]) => `<button type="button" data-stype="${k}" aria-pressed="${k === type}">${e(t)} <span>${n(c)}</span></button>`).join('')}</div>` : '';
    if (!cties.length && !cos.length && !eco.length && !emp.total && !emp.failed) return '';
    const label = { controller: 'MSHA controller', operator: 'Mine operator', parent: 'Parent company (TRI)', family: 'Corporate family (GLEIF / SEC)' };
    return `${chips}${cties.length && !type ? `<details open><summary>Counties (${cties.length})</summary><ul class="mines-list">${cties.map((c) =>
      `<li><a class="rowlink" href="#county/${e(c.fips)}"><span>${e(place(c))}</span><span class="count">${n(c.epa)} EPA sites</span></a></li>`).join('')}</ul></details>` : ''}
      ${cos.length ? `<details open><summary>Companies, every county (${cos.length})</summary><ul class="mines-list">${cos.map((r) =>
        `<li><span><b>${r[4] ? `<a href="#company/${e(r[5] || r[4])}">${e(r[2])}</a>` : e(r[2])}</b> <span class="muted-s">${e(r[5] ? 'Company in ' + (r[6] || 2) + ' federal records' : label[r[0]])} · ${n(r[3].length)} ${r[3].length === 1 ? 'county' : 'counties'}</span><br>${r[3].slice(0, 8).map((f) => byFips[f] ? `<a href="#county/${e(f)}">${e(place(byFips[f]))}</a>` : '').join(' · ')}${r[3].length > 8 ? ' …' : ''}</span></li>`).join('')}</ul></details>` : ''}
      ${eco.length ? `<details open><summary>Company names in EPA’s records (${n(eco0.length)})</summary><ul class="mines-list">${eco.map((r) => `<li><span><b><a href="#company/e-${e(r[0])}">${e(r[1])}</a></b></span><span class="count">${nameWhat(r)}</span></li>`).join('')}</ul>${eco0.length > eco.length ? `<p class="muted-s">The first ${n(eco.length)} are listed. Add another word of the name to narrow it down.</p>` : ''}</details>` : ''}
      ${emp.total ? `<details open><summary>More companies in other federal and state records (${n(emp.total)})</summary><ul class="mines-list">${emp.rows.map((r) => { const st = r[4].split(' '); return `<li><span><b><a href="#company/w-${e(r[0])}">${e(r[1])}</a></b></span><span class="count">${[r[2] ? `${n(r[2])} inspection${r[2] === 1 ? '' : 's'}${r[3] ? `, ${n(r[3])} with violations` : ''}` : '', r[5] ? `${n(r[5])} wage case${r[5] === 1 ? '' : 's'}${r[6] ? `, ${usd(r[6])} back wages` : ''}` : '', r[7] ? `named by ${n(r[7])} nursing home${r[7] === 1 ? '' : 's'}` : '', r[8] ? `${n(r[8])} nuclear record${r[8] === 1 ? '' : 's'}` : '', r[9] ? wellsN(r[9]) : '', r[10] ? plantsN(r[10]) : '', r[11] ? pipesN(r[11]) : '', ...XL.map(([, x], i) => (r[13 + i] ? x.word(r[13 + i]) : ''))].filter(Boolean).join(' · ')} · ${st.length === 1 ? e(STATES[st[0]] || st[0]) : n(st.length) + ' states'}</span></li>`; }).join('')}</ul>${emp.total > emp.rows.length ? `<p class="muted-s">The first ${n(emp.rows.length)} are listed. Add another word of the name to narrow it down.</p>` : ''}</details>` : ''}
      ${emp.failed ? '<p class="muted-s">The list of companies in other federal and state records didn’t load. Try again in a moment.</p>' : ''}`;
  };
})();
