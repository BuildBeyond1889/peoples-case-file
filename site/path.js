// The People's Case: "how are these two companies connected?" (#path/<company>/<company>).
// Finds the shortest chain in nat/links.json (collector/links.py), where every link is one record's own statement.
// Three levels, never mixed silently: what records say now; past links too; mines that changed hands too.
(function () {
  'use strict';
  const MAX = 8, KEEP = 6;
  const LEVELS = [[1, 'Current records only'], [2, 'Past or undated links too'], [3, 'Mines that changed hands too']];
  const cost = (x) => (x.t === 'fam' || x.t === 'site' ? 16 : 10);          // a direct record beats "same corporate family"

  function index(d) {
    const nodes = new Map(d.nodes.map((x) => [x.id, x])), adj = new Map();
    for (const x of d.edges) for (const [p, q] of [[x.a, x.b], [x.b, x.a]]) { if (!adj.has(p)) adj.set(p, []); adj.get(p).push({ to: q, x }); }
    return { nodes, adj };
  }
  // every shortest chain (up to KEEP): [[{ from, to, x }, ...], ...]; [] when there is none within MAX links
  function find(ix, a, b, lv) {
    if (a === b || !ix.adj.has(a) || !ix.adj.has(b)) return [];
    const dist = new Map([[a, 0]]), prev = new Map(), buckets = [[a]];
    for (let c = 0; c < buckets.length; c++) for (const u of buckets[c] || []) {
      if (dist.get(u) !== c || (dist.has(b) && c >= dist.get(b))) continue;
      for (const { to, x } of ix.adj.get(u)) {
        if (x.lv > lv) continue;
        const n = c + cost(x), old = dist.has(to) ? dist.get(to) : Infinity;
        if (n > MAX * 16 || n > old) continue;
        if (n < old) { dist.set(to, n); prev.set(to, []); (buckets[n] = buckets[n] || []).push(to); }
        prev.get(to).push({ from: u, to, x });
      }
    }
    const out = [];
    (function back(v, tail) {
      if (out.length >= KEEP) return;
      if (v === a) { out.push(tail); return; }
      if (tail.length < MAX) for (const s of prev.get(v) || []) back(s.from, [s, ...tail]);
    })(b, []);
    return out;
  }

  const more = (H, k, what) => (k > 1 ? ` ${H.n(k - 1)} other mine${k === 2 ? '' : 's'} ${what}.` : '');
  const span = (f, t) => (f && t ? `from ${f} to ${t}` : t ? `until ${t} (no start date known)` : f ? `from ${f}, with no end date given` : 'with no dates given');
  // what the record says, in a sentence; tag: how strong; src: which source; url: the document
  function say(x, name, H) {
    const A = name(x.a), B = name(x.b), m = x.m || {}, mine = `${m.name || 'mine ' + m.id} (MSHA ${m.id})`;
    switch (x.t) {
      case 'run': return { text: `MSHA lists ${A} as the controller, and ${B} as the operator, of ${H.n(x.k)} mine${x.k === 1 ? '' : 's'}.`, tag: 'now', src: ['msha_mines'] };
      case 'ran': return { text: `MSHA’s history lists ${A} as the controller and ${B} as the operator of ${mine} at the same time, ${span(m.f1, m.t1)}.${more(H, x.k, 'had the same two, each with its own dates')}`, tag: 'past', src: ['msha_history'] };
      case 'hand': return { text: `The same mine, at different times: MSHA’s history lists ${A} as the ${x.role} of ${mine} ${span(m.f1, m.t1)}, and then ${B} ${m.t2 ? span(m.f2, m.t2) : m.f2 ? `from ${m.f2}` : '(no start date known)'}.${more(H, x.k, 'went the same way')}`, tag: 'mine changed hands', src: ['msha_history'] };
      case 'par': return { text: `${x.by} reported ${B} to the global company register as its ${x.how} parent${x.since ? `, since ${x.since}` : ''}${x.rep ? ` (reported ${x.rep})` : ''}.${x.old ? ' That entry was not renewed, so the owner may have changed since.' : ''}`, tag: x.old ? 'may be out of date' : 'now', src: ['gleif_rr'] };
      case 'lei': return { text: `${A} is matched to the register entry for ${B}: ${(x.why || []).join('; ')}.`, tag: 'same company', src: ['gleif_lei2'] };
      case 'cik': return { text: `${A} is matched to the SEC filer ${B}: ${(x.why || []).join('; ')}.`, tag: 'same company', src: ['sec_ex'] };
      case 'ex21': return { text: `${B}’s latest annual report (Exhibit 21) lists “${x.as}” as a subsidiary.`, tag: 'now', src: ['sec_ex'], url: x.url };
      case 'ex95': return { text: `${B}’s annual report (Exhibit 95, mine safety) lists ${H.n(x.k)} of ${A}’s mines${x.of ? ` (it has ${H.n(x.of)} active)` : ''}.${x.lv === 3 ? ' A few shared mines can be a sale, a swap, or a contractor reporting where it works. It doesn’t make it an owner.' : ''}`, tag: x.lv === 3 ? 'weak link' : 'now', src: ['sec_ex'], url: x.url };
      case 'fam': return { text: `${B} is tied to the corporate family of ${A} through ${(x.via || []).join(' and ')}.`, tag: 'now', src: ['gleif_rr', 'sec_ex'] };
      case 'site': return { text: `EPA’s record names both at ${H.n(x.k)} site${x.k === 1 ? '' : 's'}. At ${m.name} (FRS ${m.frs}), it gives ${A} as ${H.role(m.a)} and ${B} as ${H.role(m.b)}. EPA gives no dates, so one can have followed the other.`, tag: 'same site, no dates', src: ['frs_org'] };
      case 'sam': return { text: `${B} named ${A} as its parent company in SAM.gov, the government’s registry of contractors.`, tag: 'now', src: ['usas'] };
      default: return { text: '', tag: '', src: [] };
    }
  }
  const KIND = { c: 'mine controller (MSHA)', o: 'mine operator (MSHA)', p: 'parent company reported to EPA', e: 'company name in EPA records', w: 'company name in Labor Department, Medicare, nuclear, well, power plant or pipeline records', f: 'corporate family', lei: 'global company register entry', cik: 'SEC filer' };

  // H: { e, n, src, companies(q) -> [{ key, name, what }], label(key) -> { key, name } | null }
  function render(el, ix, a, b, H) {
    const e = H.e, ends = [a, b];
    const name = (id) => (ix.nodes.get(id) || {}).name || (H.label(id) || {}).name || id;
    const chains = a && b ? LEVELS.map(([lv]) => find(ix, a, b, lv)) : [];
    let at = chains.findIndex((c) => c.length), pick = 0;
    const card = (id) => { const k = id.split('-')[0];
      return `<div class="pt-n${ends.includes(id) ? ' end' : ''}"><b>${k === 'lei' ? `<a href="#tree/${e(id.slice(4))}">${e(name(id))}</a>` : k === 'cik' ? `<a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${e(id.slice(4))}" target="_blank" rel="noopener">${e(name(id))} ↗</a>` : `<a href="#company/${e(id)}">${e(name(id))}</a>`}</b><span>${e(KIND[k] || '')}</span></div>`; };
    const step = (s) => { const t = say(s.x, name, H);
      return `<div class="pt-l${s.x.lv > 1 ? ' weak' : ''}"><span class="pt-tag">${e(t.tag)}</span><p>${e(t.text)}</p><p class="muted-s">Source: ${t.src.map(H.src).filter(Boolean).join(' · ')}${t.url ? ` · <a href="${e(t.url)}" target="_blank" rel="noopener">the filing ↗</a>` : ''}</p></div>`; };
    const count = (c) => (c.length ? `${c[0].length} link${c[0].length === 1 ? '' : 's'}` : 'none');
    function result() {
      if (!a || !b) return '<p class="muted-s">Pick two companies. The page finds the shortest chain of official records between them.</p>';
      if (a === b) return `<p>These are the same company here: ${e(name(a))}. Its records are joined on <a href="#company/${e(a)}">one page</a>.</p>`;
      const tabs = `<div class="rg-chips" role="group" aria-label="Which records to use">${LEVELS.map(([, l], i) => `<button type="button" data-lv="${i}" aria-pressed="${i === at}"${chains[i].length ? '' : ' disabled'}>${e(l)} <span>${count(chains[i])}</span></button>`).join('')}</div>`;
      if (at < 0) return `${tabs}<p><b>No chain found</b> within ${MAX} links in the records we have. That is not proof there is no connection: most private companies report no parent anywhere public.</p>`;
      const c = chains[at], p = c[pick % c.length];
      const only = !chains[0].length ? (at === 1 ? '<p><b>No current record connects them.</b> This chain uses past, undated or out-of-date links.</p>' : '<p><b>No ownership or operating record connects them.</b> This chain needs a mine that went from one company to another, or a weak link. That is a fact about the mine, not a tie between the companies.</p>') : '';
      return `${tabs}${only}<div class="pt">${card(a)}${p.map((s) => step(s) + card(s.to)).join('')}</div>
        ${c.length > 1 ? `<p><button type="button" class="btn" data-next>Show another chain this short (${(pick % c.length) + 1} of ${c.length}${c.length === KEEP ? '+' : ''})</button></p>` : ''}
        <p class="muted-s">Each link is a separate record. A chain doesn’t mean the two companies at its ends work together or answer for each other, and the longer it is, the less it says. “Linked to” never means “did this”.</p>`;
    }
    const field = (i) => `<div class="pt-f"><label for="pt-${i}">${i ? 'and' : 'How is'}</label><input id="pt-${i}" type="search" autocomplete="off" placeholder="Type a company name" value="${e(ends[i] ? name(ends[i]) : '')}" aria-controls="pt-s${i}"><ul id="pt-s${i}" class="pt-s" hidden></ul></div>`;
    el.innerHTML = `<div class="fp-wrap prose wide"><div class="fp-crumb"><a href="#">Home</a> / <span>How two companies are connected</span></div>
      <header><p class="eyebrow">CONNECTIONS</p><h1 class="serif">How are they connected?</h1></header>
      <div class="pt-pick">${field(0)}${field(1)}</div><div class="pt-out" aria-live="polite">${result()}</div>
      <p class="note">Not legal advice. Covers companies with a page here: mine controllers and operators, parents of toxic-release facilities, and company names in EPA’s, Labor Department, Medicare, nuclear, state well, power plant and pipeline records (the last six only when a register, SEC filing or federal award ties them to another company). Two companies with the same name can share a page that is only a name. People are never included. <a href="#how">How this works</a> · <a href="#corrections">Request a correction</a>.</p></div>`;
    const out = el.querySelector('.pt-out');
    out.onclick = (ev) => { const l = ev.target.closest('[data-lv]');
      if (l) { at = +l.dataset.lv; pick = 0; out.innerHTML = result(); out.querySelector(`[data-lv="${at}"]`).focus(); }
      else if (ev.target.closest('[data-next]')) { pick++; out.innerHTML = result(); out.querySelector('[data-next]').focus({ preventScroll: true }); } };
    const go = () => { location.hash = `path/${ends[0] || ''}/${ends[1] || ''}`; };
    [0, 1].forEach((i) => {
      const inp = el.querySelector('#pt-' + i), ul = el.querySelector('#pt-s' + i); let turn = 0;
      inp.oninput = async () => { const q = inp.value.trim(), t = ++turn; if (q.length < 3) { ul.hidden = true; return; }
        const r = await H.companies(q); if (t !== turn) return;
        ul.innerHTML = r.length ? r.map((x) => `<li><button type="button" data-k="${e(x.key)}"><b>${e(x.name)}</b> <span>${e(x.what)}</span></button></li>`).join('') : '<li class="muted-s">No company page under that name.</li>'; ul.hidden = false; };
      inp.onfocus = () => inp.select();
      inp.onkeydown = (ev) => { const f = ul.querySelector('button'); if (ev.key === 'Escape') ul.hidden = true; else if (f && !ul.hidden && (ev.key === 'ArrowDown' || ev.key === 'Enter')) { ev.preventDefault(); ev.key === 'Enter' ? f.click() : f.focus(); } };
      ul.onkeydown = (ev) => { const li = ev.target.closest('li'); const to = ev.key === 'ArrowDown' ? li.nextElementSibling : ev.key === 'ArrowUp' ? li.previousElementSibling : null; if (to) { ev.preventDefault(); to.querySelector('button').focus(); } if (ev.key === 'Escape') { ul.hidden = true; inp.focus(); } };
      ul.onclick = (ev) => { const k = ev.target.closest('[data-k]'); if (k) { ends[i] = k.dataset.k; go(); } };
    });
    if (!a || !b) el.querySelector(a ? '#pt-1' : '#pt-0').focus({ preventScroll: true });
  }
  window.TPCPath = { index, find, say, render };
})();
