/* The kinds of record added after pipelines. Each block here is everything one kind needs on the site: its county list, its part of a company
   page, its map colors, its quick filters and its words. top: lines for the short version of a company page: [weight, big figure, words, 1 if red]. nat.js loops over them (XS). The collector's list is collector/sections.py.
   sub: folder of the county files. letter: the search filter's (collector/osha_companies.py: HAS). */
window.TPCSect = (H) => {
  const e = (v) => H.e(v), n = (v) => H.n(v), usd = (v) => H.usd(v), pl = (k, a, b) => `${n(k)} ${k === 1 ? a : b || a + 's'}`;
  const st = (k) => (H.meta().stats || {})[k] || {}, li = (t, main, side) => `<li data-t="${e(t.filter(Boolean).join(' ').toLowerCase())}"><span>${main}</span><span class="count">${side}</span></li>`;
  const ago = (y) => `${new Date().getFullYear() - y}${new Date().toISOString().slice(4, 10)}`, at = (x) => (x.fips ? H.cplace(x.fips) : e(H.STATES[x.state] || x.state)), inSt = (x) => [x.state, H.STATES[x.state], x.fips && H.byFips[x.fips] ? H.place(H.byFips[x.fips]) : ''];
  const owner = (x, nm) => ((x.pages || {})[nm] ? H.famLink(x.pages[nm], nm) : e(nm));

  // Railroads (FRA; collector/rail.py)
  const RT = { D: 'derailment', C: 'train collision', O: 'train hit an obstruction', F: 'fire or explosion', I: 'impact in train or yard work', Z: 'other train accident', U: 'collision at a public road crossing', V: 'collision at a private crossing' };
  const RC = { H: 'human error', T: 'track, roadbed or structure', E: 'equipment failure', S: 'signals or communication', M: 'other causes' };
  const RU = { car: 'car', truck: 'truck', semi: 'truck with trailer', pickup: 'pickup', van: 'van', bus: 'bus', school: 'school bus', cycle: 'motorcycle', foot: 'pedestrian', other: 'other road user' };
  const railName = (x) => (x.what === 'A' ? `<a href="https://safetydata.fra.dot.gov/Officeofsafety/Publicsite/FORM54/F54Report.aspx?RepType=SQL&amp;txtf54key=${encodeURIComponent(x.id.slice(0, -6) + x.date.replace(/-/g, ''))}" target="_blank" rel="noopener">${RT[x.type] || 'accident'} ↗</a>` : RT[x.type]);
  const railFacts = (x) => [x.killed || x.hurt ? `<span class="hot">${[x.killed ? `${n(x.killed)} killed` : '', x.hurt ? `${n(x.hurt)} hurt` : ''].filter(Boolean).join(', ')}</span>` : '', x.hz ? `<span class="hot">hazardous material released from ${pl(x.hz, 'car')}</span>` : '', x.evac ? `${n(x.evac)} evacuated` : '',
    x.what === 'A' && RC[x.cause] ? `main cause: ${RC[x.cause]}` : '', x.what === 'X' ? `road user: ${RU[x.user] || RU.other}` : '', x.road ? e(x.road) : '', x.cross ? `crossing ${e(x.cross)}` : ''].filter(Boolean).join(' · ');
  const railText = (x) => [x.date, x.name, ...(x.owners || []).map((o) => o[0]), RT[x.type], RC[x.cause], RU[x.user], x.road, x.cross];
  const railNote = () => `From the Federal Railroad Administration (FRA), ${e(st('rail').first || '')} to ${e(st('rail').as_of || '')}. Railroads must report a train accident when the damage passes a set limit, and every collision at a crossing. One that several railroads reported counts once. A report isn’t a finding that the railroad was at fault. Damage is to track and equipment only, as the railroad reported it. Deaths and injuries include trespassers; the FRA reports suicides separately and they aren’t counted here.`;
  const people = (r) => `${n(r.dead)} killed${r.tdead || r.wdead ? ` (${[r.tdead ? pl(r.tdead, 'trespasser') : '', r.wdead ? `${pl(r.wdead, 'worker')} on duty` : ''].filter(Boolean).join(', ')})` : ''} and ${n(r.injured)} hurt${r.whurt ? ` (${pl(r.whurt, 'worker')} on duty)` : ''}`;
  const rail = {
    sub: 'rr', letter: 'R', label: 'Railroads', caps: 'RAILROAD', word: (v) => pl(v, 'railroad record'), src: ['fra_acc', 'fra_cross', 'fra_cas'],
    any: (k) => k.rail_total,
    li: (x) => li(railText(x), `<b>${e(x.date)}</b> · ${railName(x)}<br><span class="muted-s">${x.name ? owner(x, x.name) : 'railroad not named here'}${(x.owners || []).length ? ` · also reported by ${x.owners.map((o) => owner(x, o[0])).join(', ')}` : ''}</span>${railFacts(x) ? `<br><span class="muted-s">${railFacts(x)}</span>` : ''}`, x.cost ? `${usd(x.cost)} damage` : ''),
    row: (x) => (x.what === 'P' ? li(inSt(x), `<b>Everyone hurt or killed in ${e(H.STATES[x.state] || x.state)}</b><br><span class="muted-s">all of this railroad’s casualty reports since ${e(st('rail').first || '')}: ${people(x)}</span>`, '')
      : li([...railText({ ...x, name: '' }), ...inSt(x)], `<b>${e(x.date)}</b> · ${railName(x)}<br><span class="muted-s">${at(x)}</span>${railFacts(x) ? `<br><span class="muted-s">${railFacts(x)}</span>` : ''}`, x.cost ? `${usd(x.cost)} damage` : '')),
    county: (k, c) => { if (!k.rail_total && !k.rail_dead && !k.rail_hurt) return ''; const ct = c.state === 'CT';
      return [`Railroad accidents (${n(k.rail_total)})`, `${k.rail_total ? `${pl(k.rail_trains, 'train accident')}${ct ? '' : ` and ${pl(k.rail_cross, 'collision')} at road crossings`} since ${e(st('rail').first || '')}${k.rail_cost ? `, with ${usd(k.rail_cost)} in damage` : ''}${k.rail_hz ? `; ${n(k.rail_hz)} released hazardous material` : ''}. ` : ''}${k.rail_dead || k.rail_hurt ? `In all their reports here, railroads list ${people({ dead: k.rail_dead, tdead: k.rail_tdead, wdead: k.rail_wdead, injured: k.rail_hurt, whurt: k.rail_whurt })}. ` : ''}${ct ? 'Crossing collisions, deaths and injuries in Connecticut can’t be placed here: the FRA files them under the state’s old counties. ' : ''}${railNote()} The road is left out for private crossings.${k.rail_private ? ` ${pl(k.rail_private, 'has', 'have')} a railroad name that isn’t plainly a company’s, so it isn’t shown.` : ''}`]; },
    company: (r, NAMED) => [`Railroad accidents (${n(r.trains + r.crossings)})`, `Reports filed since ${e(st('rail').first || '')} by a railroad ${NAMED}. ${r.trains ? `${pl(r.trains, 'train accident')} it reported, with ${usd(r.cost)} in damage. ` : ''}${r.crossings ? `${pl(r.crossings, 'collision')} at road crossings. ` : ''}${r.dead || r.injured ? `In all its reports, ${people(r)}. ` : ''}Two railroads can report the same accident, so don’t add their totals up. ${railNote()}`],
    lede: (r, who) => `Federal railroad records name ${who}: ${H.andList([r.trains ? pl(r.trains, 'train accident') : '', r.crossings ? `${pl(r.crossings, 'collision')} at road crossings` : '', r.dead || r.injured ? `${n(r.dead)} people killed and ${n(r.injured)} hurt in all its reports` : ''].filter(Boolean))}, since ${e(st('rail').first || '')}. `,
    strip: (r) => [...(r.trains ? [[n(r.trains), 'train accidents reported']] : []), ...(r.crossings ? [[n(r.crossings), 'crossing collisions']] : []), [n(r.dead), 'killed, trespassers included'], [n(r.injured), 'hurt']],
    top: (r) => [r.dead && [88, `${n(r.dead)} killed`, `in all its railroad reports since ${e(st('rail').first || '')}, trespassers included`], [38, n(r.trains + r.crossings), 'railroad accidents reported. A report doesn’t mean it was at fault']],
    cover: 'railroad accident reports', has: 'Railroad accidents and casualties (FRA), where the railroad has this legal name', none: 'Railroad accidents (FRA): none reported under this exact legal name in the states above',
    countyHas: 'Railroad accidents, crossing collisions, deaths and injuries (FRA)', countyNone: 'Railroad accidents: none reported here',
    sums: ['trains', 'crossings', 'cost', 'dead', 'wdead', 'tdead', 'injured', 'whurt'], order: (x) => (x.what === 'P' ? 0 : x.viol ? 1 : 2),
    by: { rail_acc: ['Transport', 'Railroad accidents', 'train accidents and road-crossing collisions, last 10 years', ['fra_acc', 'fra_cross'], 0], rail_dead: ['Transport', 'People killed on railroads', 'people killed on railroads, last 10 years', ['fra_cas'], 1] },
    mix: { rail_dead: 'Most were trespassers. Suicides aren’t counted.' },
    filters: [[1, 'Train accidents', (x) => x.what === 'A'], [1, 'Crossing collisions', (x) => x.what === 'X'], [2, 'Someone killed', (x) => x.what !== 'P' && x.killed > 0], [2, 'Someone hurt', (x) => x.what !== 'P' && x.hurt > 0], [3, 'Derailments', (x) => x.type === 'D'], [3, 'Train collisions', (x) => x.type === 'C'],
      [4, 'Hazardous material released', (x) => x.hz > 0], [5, 'Evacuation', (x) => x.evac > 0], [6, 'Track problem', (x) => x.cause === 'T'], [6, 'Human error', (x) => x.cause === 'H'], [7, 'Last 3 years', (x) => x.what !== 'P' && x.date >= ago(3)]],
  };
  // Trucks and buses (FMCSA; collector/truck.py)
  const TO = { U: 'rated unsatisfactory and unfit to operate', F: 'didn’t pay a fine within 90 days', I: 'an imminent hazard', D: 'refused inspectors access' }, TR = { S: 'satisfactory', C: 'conditional', U: 'unsatisfactory' };
  const truckNote = () => `From the Federal Motor Carrier Safety Administration (FMCSA), ${e(st('truck').first || '')} to ${e(st('truck').as_of || '')}. Police report a crash when someone was killed, someone was taken for treatment, or a vehicle was towed. The file doesn’t say who was at fault, and a company in it may have done nothing wrong.`;
  const truckFacts = (x) => [x.killed || x.hurt ? `<span class="hot">${[x.killed ? `${n(x.killed)} killed` : '', x.hurt ? `${n(x.hurt)} hurt` : ''].filter(Boolean).join(', ')}</span>` : '', x.hz ? '<span class="hot">hazardous material released</span>' : '', pl(x.veh, 'vehicle'), x.bus ? 'bus involved' : ''].filter(Boolean).join(' · ');
  const safer = (d) => `<a href="https://safer.fmcsa.dot.gov/query.asp?searchtype=ANY&amp;query_type=queryCarrierSnapshot&amp;query_param=USDOT&amp;query_string=${e(d)}" target="_blank" rel="noopener">USDOT ${e(d)} ↗</a>`;
  const truck = {
    sub: 'tk', letter: 'U', label: 'Trucks and buses', caps: 'TRUCK AND BUS', word: (v) => pl(v, 'truck or bus record'), src: ['fmcsa_crash', 'fmcsa_census'],
    any: (k) => k.truck_fatal || k.truck_hz,
    li: (x) => li([x.date, x.id, ...x.names.flat(), x.bus ? 'bus' : 'truck'], `<b>${e(x.date)}</b> · ${truckFacts(x)}<br><span class="muted-s">${[...x.names.map(([c, s]) => ((x.pages || {})[c + '|' + s] ? H.famLink(x.pages[c + '|' + s], c) : e(c)) + (s ? ` (${e(s)})` : '')), x.hidden ? pl(x.hidden, 'carrier') + ' not named here' : ''].filter(Boolean).join(' · ')}</span>`, `report ${e(x.id)}`),
    row: (x) => (x.what === 'P' ? li([x.name, x.states, H.STATES[x.states], x.dot], `<b>${e(x.name)}</b> <span class="muted-s">registered in ${e(H.STATES[x.states] || x.states || 'no state given')} · ${safer(x.dot)}${x.units ? ' · ' + pl(x.units, 'truck or bus', 'trucks and buses') : ''}</span><br><span class="muted-s">${[x.order ? `<span class="hot">ordered to stop operating ${e(x.ordered)}: ${TO[x.order]}</span>` : '', x.rating ? `safety rating: ${TR[x.rating]}${x.rated ? ` (${e(x.rated)})` : ''}` : 'no safety rating', `${pl(x.crashes, 'crash', 'crashes')}: ${n(x.dead)} killed, ${n(x.injured)} hurt`, x.insp ? `${pl(x.insp, 'roadside inspection')}: ${pl(x.iviol, 'violation')}, ${n(x.ioos)} bad enough to take a truck or driver off the road` : ''].filter(Boolean).join(' · ')}</span>`, '')
      : li([x.date, x.id, ...inSt(x), x.bus ? 'bus' : 'truck'], `<b>${e(x.date)}</b> · ${truckFacts(x)}<br><span class="muted-s">${at(x)}</span>`, `report ${e(x.id)}`)),
    county: (k) => (k.truck_total ? [`Truck and bus crashes (${n(k.truck_total)})`, `${pl(k.truck_total, 'crash', 'crashes')} with a truck or bus since ${e(st('truck').first || '')}: ${n(k.truck_dead)} killed and ${n(k.truck_hurt)} hurt${k.truck_bus ? `; ${n(k.truck_bus)} involved a bus` : ''}. ${truck.any(k) ? 'Listed: the ones that killed someone or released hazardous material. ' : 'None killed anyone or released hazardous material, so none is listed. '}${truckNote()} Many carriers are one person, so a name shows only when it’s plainly a company’s.`] : ''),
    company: (r, NAMED) => [`Truck and bus safety`, `Carriers registered with a name ${NAMED}: ${pl(r.crashes, 'crash', 'crashes')} since ${e(st('truck').first || '')}, ${n(r.fatal)} of them deadly, with ${n(r.dead)} killed and ${n(r.injured)} hurt in all.${r.insp ? ` Inspectors found ${pl(r.iviol, 'violation')} in ${pl(r.insp, 'roadside inspection')}, ${n(r.ioos)} of them bad enough to take a truck or driver off the road.` : ''} Crashes that killed someone or released hazardous material are listed. ${truckNote()}`],
    lede: (r, who) => `Federal trucking records name ${who}: ${H.andList([r.crashes ? `${pl(r.crashes, 'crash', 'crashes')} since ${e(st('truck').first || '')}${r.dead ? `, with ${n(r.dead)} people killed` : ''}` : 'no crashes in the last 5 years', r.insp ? `${pl(r.iviol, 'violation')} found in ${pl(r.insp, 'roadside inspection')}` : ''].filter(Boolean))}. `,
    strip: (r) => [[n(r.crashes), 'truck and bus crashes'], [n(r.dead), 'killed in them'], ...(r.insp ? [[n(r.ioos), 'violations that took a truck or driver off the road']] : [])],
    top: (r) => [r.dead && [90, `${n(r.dead)} killed`, `in crashes its trucks or buses were in since ${e(st('truck').first || '')}. The file doesn’t say who was at fault`], r.crashes && [39, n(r.crashes), `truck and bus crashes since ${e(st('truck').first || '')}. The file doesn’t say who was at fault`]],
    cover: 'truck and bus carrier records', has: 'Truck and bus crashes, inspections and orders to stop (FMCSA), where a carrier has this legal name', none: 'Truck and bus records (FMCSA): none found under this exact legal name in the states above. Carriers with fewer than 5 crashes, no deadly one and no order to stop aren’t looked up',
    countyHas: 'Truck and bus crashes police reported (FMCSA)', countyNone: 'Truck and bus crashes: none here that killed someone or released hazardous material',
    sums: ['crashes', 'fatal', 'dead', 'injured', 'insp', 'iviol', 'ioos'], order: (x) => (x.what === 'P' ? 0 : 1),
    by: { truck_all: ['Transport', 'Truck and bus crashes', 'truck and bus crashes, last 5 years', ['fmcsa_crash'], 1], truck_dead: ['Transport', 'People killed in truck and bus crashes', 'people killed in truck and bus crashes, last 5 years', ['fmcsa_crash'], 1] },
    mix: { truck_all: 'Busy highways see more.', truck_dead: 'Busy highways see more.' },
    filters: [[1, 'Someone killed', (x) => x.what !== 'P' && x.killed > 0], [1, 'Hazardous material released', (x) => x.hz > 0], [2, 'Bus involved', (x) => x.bus > 0], [3, 'Three or more vehicles', (x) => x.veh > 2], [4, 'Ordered to stop operating', (x) => !!x.order], [4, 'Conditional or unsatisfactory rating', (x) => x.rating === 'C' || x.rating === 'U'], [5, 'Last 3 years', (x) => x.what !== 'P' && x.date >= ago(3)]],
  };
  // Unfair labor charges against employers (NLRB; collector/labor.py)
  const LE = { R: 'closed with a settlement, a remedy or an order carried out', N: 'withdrawn or dismissed without a remedy', X: 'closed; the board’s order was not followed' };
  const labNote = () => `From the National Labor Relations Board (NLRB), ${e(st('labor').first || '')} to ${e(st('labor').as_of || '')}. A charge is a claim that anyone can file, not a finding: many are withdrawn or dismissed. Charges against unions aren’t included.`;
  const labFacts = (x) => [x.open ? 'open' : `${LE[x.end] || 'closed'}${x.closed ? ` ${e(x.closed)}` : ''}${x.reason ? ` (${e(x.reason)})` : ''}`, x.workers ? pl(x.workers, 'worker') + ' at the site' : ''].filter(Boolean).join(' · ');
  const labClaims = (x) => (x.claims || []).map((c) => e(c.replace(/^8\(a\)\(\d\)\s*/, '').replace(/\s*\((incl'g|e\.g\.)[^)]*\)\s*$/i, ''))).filter((c, i, a) => a.indexOf(c) === i).join('; ');
  const labId = (x) => `<a href="https://www.nlrb.gov/case/${e(x.id)}" target="_blank" rel="noopener">${e(x.id)} ↗</a>`;
  const labText = (x) => [x.date, x.id, x.name, x.city, x.reason, ...(x.claims || [])];
  const labor = {
    sub: 'lb', letter: 'J', label: 'Labor charges', caps: 'LABOR BOARD', word: (v) => pl(v, 'labor charge'), src: ['nlrb'],
    any: (k) => k.labor_total,
    li: (x) => li(labText(x), `<b>${x.name ? (x.page ? H.famLink(x.page, x.name) : e(x.name)) : 'employer not named here'}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">filed ${e(x.date)} · ${labFacts(x)}</span>${labClaims(x) ? `<br><span class="muted-s">claims: ${labClaims(x)}</span>` : ''}`, labId(x)),
    row: (x) => li([...labText(x), ...inSt(x)], `<b>filed ${e(x.date)}</b> <span class="muted-s">${x.city ? e(x.city) + ', ' : ''}${at(x)}</span><br><span class="muted-s">${labFacts(x)}</span>${labClaims(x) ? `<br><span class="muted-s">claims: ${labClaims(x)}</span>` : ''}`, labId(x)),
    county: (k) => (k.labor_total ? [`Labor charges against employers (${n(k.labor_total)})`, `Charges filed here since ${e(st('labor').first || '')} that an employer broke the law on unions and workers organizing. ${n(k.labor_open)} ${k.labor_open === 1 ? 'is' : 'are'} open and ${n(k.labor_remedy)} ended with a settlement, a remedy or an order carried out. ${n(k.labor_fired)} ${k.labor_fired === 1 ? 'claims' : 'claim'} someone was fired, punished or treated worse for it; ${n(k.labor_refuse)} ${k.labor_refuse === 1 ? 'claims' : 'claim'} the employer refused to bargain or share information. ${labNote()} The board gives a town, so the county is an estimate.${k.labor_private ? ` ${pl(k.labor_private, 'has', 'have')} an employer name that isn’t plainly a company’s, so it isn’t shown.` : ''}`] : ''),
    company: (r, NAMED) => [`Labor charges (${n(r.total)})`, `Charges filed against an employer ${NAMED}: ${n(r.open)} open, ${n(r.remedy)} ended with a settlement, a remedy or an order carried out. ${n(r.fired)} ${r.fired === 1 ? 'claims' : 'claim'} someone was fired, punished or treated worse; ${n(r.refuse)} ${r.refuse === 1 ? 'claims' : 'claim'} it refused to bargain or share information. ${labNote()}`],
    lede: (r, who) => `Labor board records name ${who} in ${pl(r.total, 'unfair labor charge')} filed since ${e(st('labor').first || '')}. `,
    strip: (r) => [[n(r.total), 'labor charges filed'], [n(r.remedy), 'ended with a settlement or remedy']],
    top: (r) => [[r.total < 5 ? 42 : 54, pl(r.total, 'charge'), `filed at the labor board since ${e(st('labor').first || '')}. These are claims, not findings`]],
    cover: 'labor board charges', has: 'Unfair labor charges (NLRB), where the employer has this legal name', none: 'Unfair labor charges (NLRB): none found under this exact legal name in the states above',
    countyHas: 'Unfair labor charges against employers (NLRB)', countyNone: 'Unfair labor charges: none found here',
    sums: ['open', 'remedy', 'fired', 'refuse'], order: (x) => (x.viol ? 0 : 1),
    by: { labor_all: ['Workers', 'Labor charges', 'unfair labor charges against employers, last 5 years', ['nlrb'], 1] },
    mix: { labor_all: 'A charge is a claim, not a finding.' },
    filters: [[1, 'Open', (x) => x.open > 0], [1, 'Ended with a remedy', (x) => x.end === 'R'], [1, 'Ended without one', (x) => x.end === 'N'], [2, 'Fired or punished', (x) => (x.claims || []).some((c) => /^8\(a\)\(3\)|discharg|retaliat|disciplin/i.test(c))], [2, 'Refused to bargain', (x) => (x.claims || []).some((c) => /^8\(a\)\(5\)/.test(c))],
      [2, 'Threats or spying', (x) => (x.claims || []).some((c) => /Coercive|Interrogation/.test(c))], [3, 'Last 2 years', (x) => x.date >= ago(2)]],
  };
  // Hospitals, home health agencies and hospices (Medicare; collector/health.py)
  const HK = { H: 'hospital', A: 'home health agency', S: 'hospice' }, HT = { P: 'for-profit', N: 'nonprofit', G: 'government' };
  const HR = { L: 'runs it under this name', D: 'direct owner', I: 'indirect owner', P: 'partner', M: 'runs or controls it', T: 'trustee', C: 'officer or director', S: 'lender', A: 'other party' };
  const HF = { E: 'private equity', R: 'real estate trust', V: 'investment firm', C: 'chain office' };
  const roles = (r, p, since, f) => [(r || '').split('').map((c) => HR[c]).filter(Boolean).join(', '), p ? `${n(p)}%` : '', since ? `since ${e(since.slice(0, 4))}` : '', ...(f || '').split('').map((c) => (HF[c] ? `<span class="hot">${HF[c]}</span>` : ''))].filter(Boolean).join(', ');
  const hsFacts = (x) => [HK[x.kind], HT[x.type] || '', x.rating ? `${n(x.rating)} of 5 stars` : 'no star rating', x.cut ? '<span class="hot">paid less by Medicare for infections and injuries</span>' : '', x.warn ? `<span class="hot">${pl(x.warn, 'notice')} for not posting prices</span>` : ''].filter(Boolean).join(' · ');
  const hsNote = () => `From Medicare, ${e((st('health').as_of || '').slice(0, 7))}. Owners and their roles are what each provider reported. An owner can hold a small share through other companies; big index funds show up that way. People are counted, never named.`;
  const ownLi = (x) => (o) => `${owner(x, o[0])} (${roles(o[1], o[2], o[3], o[4])})`;
  const health = {
    sub: 'hs', letter: 'X', label: 'Hospitals and home care', caps: 'MEDICARE PROVIDER', word: (v) => `named by ${pl(v, 'hospital or home care provider')}`, src: ['hc_own_h', 'hc_enr_h', 'hc_own_a', 'hc_enr_a', 'hc_own_s', 'hc_enr_s', 'hc_rate_h', 'hc_rate_a', 'hc_hac', 'hc_price'],
    any: (k) => k.health_total,
    li: (x) => { const v = x.owners || [], f = ownLi(x);
      return li([x.place, x.name, x.city, HK[x.kind], HT[x.type], ...v.map((o) => o[0]), x.pe ? 'private equity' : ''], `<b>${e(x.place || x.name || 'name not shown')}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">${hsFacts(x)}</span><br><span class="muted-s">${x.name ? `run by ${x.page ? H.famLink(x.page, x.name) : e(x.name)}` : 'legal name not shown'}${v.length ? ` · ${v.slice(0, 4).map(f).join('; ')}` : ''}${v.length > 4 ? ` <details><summary>${n(v.length - 4)} more</summary>${v.slice(4).map(f).join('; ')}</details>` : ''}${x.people ? ` · ${pl(x.people, 'person', 'people')} not named` : ''}</span>`, `ID ${e(x.id)}`); },
    row: (x) => li([x.place, HK[x.kind], x.city, ...inSt(x)], `<b>${e(x.place || HK[x.kind] + ' ' + x.id)}</b> <span class="muted-s">${x.city ? e(x.city) + ', ' : ''}${at(x)}</span><br><span class="muted-s">${hsFacts(x)}</span><br><span class="muted-s">this company: ${roles(x.roles, x.pct, x.since, x.flags)}</span>`, `ID ${e(x.id)}`),
    county: (k) => (k.health_total ? [`Hospitals and home care (${n(k.health_total)})`, `${[k.health_hosp ? pl(k.health_hosp, 'hospital') : '', k.health_home ? pl(k.health_home, 'home health agency', 'home health agencies') : '', k.health_hospice ? pl(k.health_hospice, 'hospice') : ''].filter(Boolean).join(', ')} enrolled in Medicare; ${n(k.health_profit)} for-profit${k.health_pe ? `, ${n(k.health_pe)} with a private equity owner` : ''}.${k.health_low ? ` ${n(k.health_low)} ${k.health_low === 1 ? 'has' : 'have'} one or two stars.` : ''}${k.health_cut ? ` Medicare is paying ${pl(k.health_cut, 'hospital')} less this year for infections and injuries caught there.` : ''} ${hsNote()} The county comes from the ZIP code.`] : ''),
    company: (r, NAMED) => [`Hospitals and home care (${n(r.total)})`, `Medicare providers that report a company ${NAMED}. ${r.cited ? `It owns, runs or controls ${H.andList([r.hospitals ? pl(r.hospitals, 'hospital') : '', r.agencies ? pl(r.agencies, 'home health agency', 'home health agencies') : '', r.hospices ? pl(r.hospices, 'hospice') : ''].filter(Boolean))}, in part or whole: ${n(r.low)} with one or two stars${r.cuts ? `, ${n(r.cuts)} paid less by Medicare for infections and injuries` : ''}${r.warns ? `, and ${pl(r.warns, 'notice')} for not posting prices` : ''}. ` : 'It is a lender, officer or other party to these, not an owner. '}${hsNote()}`],
    lede: (r, who) => `Medicare’s records name ${who} for ${pl(r.total, 'hospital or home care provider')}. `,
    strip: (r) => (r.cited ? [[n(r.cited), 'hospitals and home care providers it owns or runs, in part or whole']] : [[n(r.total), 'hospitals and home care providers that name it']]),
    top: (r) => [r.cited && [33, pl(r.cited, 'provider'), 'of hospital or home care that it owns or runs, in part or whole']],
    cover: 'hospital and home care ownership', has: 'Hospitals, home health agencies and hospices that report this legal name to Medicare', none: 'Hospitals, home health agencies and hospices (Medicare): none report this exact legal name in the states above',
    countyHas: 'Hospitals, home health agencies and hospices, with owners (Medicare)', countyNone: 'Hospitals, home health agencies and hospices: none enrolled in Medicare here',
    sums: ['hospitals', 'agencies', 'hospices', 'low', 'cuts', 'warns'], order: (x) => (x.stake ? 0 : 1),
    by: { hosp_cut: ['Health care', 'Hospitals paid less for infections', 'hospitals Medicare pays less this year for infections and injuries caught there', ['hc_hac'], 0], health_pe: ['Health care', 'Private equity in hospitals and home care', 'hospitals, home health agencies and hospices with a private equity owner', ['hc_own_h', 'hc_own_a', 'hc_own_s'], 0] },
    mix: { health_pe: 'As the providers reported it to Medicare.' },
    filters: [[1, 'Hospitals', (x) => x.kind === 'H'], [1, 'Home health', (x) => x.kind === 'A'], [1, 'Hospices', (x) => x.kind === 'S'], [2, 'For-profit', (x) => x.type === 'P'], [2, 'Nonprofit', (x) => x.type === 'N'], [3, 'Private equity owner', (x) => x.pe > 0 || (x.flags || '').includes('E')], [4, 'One or two stars', (x) => x.rating > 0 && x.rating < 3],
      [5, 'Paid less for infections', (x) => x.cut > 0], [6, 'Price notices', (x) => x.warn > 0], [7, 'Owns or runs it', (x) => x.stake > 0]],
  };
  // FDA recalls and warning letters (collector/recalls.py)
  const FK = { F: 'food', D: 'drug', V: 'medical device' }, FC = { 1: '<span class="hot">could seriously hurt or kill (Class I)</span>', 2: 'could cause a passing or treatable problem (Class II)', 3: 'not likely to harm (Class III)' };
  const recNote = () => `From the Food and Drug Administration (FDA), recalls started since ${e(st('recall').first || '')}. Most are started by the company itself. A recall counts once, however many products it covers.`;
  const recBody = (x) => `${x.what ? `<br><span class="muted-s">${e(x.what)}</span>` : ''}${x.why ? `<br><span class="muted-s">why: ${e(x.why)}</span>` : ''}`;
  const recFacts = (x) => [FC[x.cls] || 'not yet rated', x.items > 1 ? pl(x.items, 'product') : '', x.open ? 'still open' : ''].filter(Boolean).join(' · ');
  const recall = {
    sub: 'fd', letter: 'F', label: 'FDA recalls', caps: 'FDA', word: (v) => pl(v, 'FDA record'), src: ['fda_food', 'fda_drug', 'fda_device'],
    any: (k) => k.recall_total,
    li: (x) => li([x.date, x.name, x.city, FK[x.kind], x.what, x.why], `<b>${x.name ? (x.page ? H.famLink(x.page, x.name) : e(x.name)) : 'company not named here'}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">${e(x.date)} · ${FK[x.kind]} · ${recFacts(x)}</span>${recBody(x)}`, `event ${e(x.id.slice(1))}`),
    row: (x) => (x.kind === 'W' ? li([x.date, 'warning letter', x.why], `<b>${e(x.date)}</b> · <span class="hot">warning letter</span>${recBody(x)}`, '')
      : li([x.date, FK[x.kind], x.what, x.why, ...inSt(x)], `<b>${e(x.date)}</b> · ${FK[x.kind]} recall<br><span class="muted-s">${x.city ? e(x.city) + ', ' : ''}${at(x)} · ${recFacts(x)}</span>${recBody(x)}`, `event ${e(x.id.slice(1))}`)),
    county: (k) => (k.recall_total ? [`FDA recalls (${n(k.recall_total)})`, `By companies with an office here: ${[k.recall_food ? `${n(k.recall_food)} food` : '', k.recall_drug ? `${n(k.recall_drug)} drug` : '', k.recall_device ? `${n(k.recall_device)} medical device` : ''].filter(Boolean).join(', ')}. ${n(k.recall_serious)} could seriously hurt or kill someone, and ${n(k.recall_open)} ${k.recall_open === 1 ? 'is' : 'are'} still open. The product may have been made and sold somewhere else. ${recNote()}${k.recall_private ? ` ${pl(k.recall_private, 'has', 'have')} a company name that isn’t plainly a company’s, so it isn’t shown.` : ''}`] : ''),
    company: (r, NAMED) => [`FDA recalls and warning letters (${n(r.total)})`, `${r.recalls ? `${pl(r.recalls, 'recall')} by a company ${NAMED}: ${n(r.serious)} could seriously hurt or kill someone, ${n(r.open)} still open. ` : ''}${r.letters ? `${pl(r.letters, 'warning letter')} to a company with this name. A letter tells a company the FDA thinks it broke the rules; it isn’t a final decision, and we only have some of them. ` : ''}${recNote()}`],
    lede: (r, who) => `FDA records name ${who}: ${H.andList([r.recalls ? `${pl(r.recalls, 'recall')} since ${e(st('recall').first || '')}` : '', r.letters ? pl(r.letters, 'warning letter') : ''].filter(Boolean))}. `,
    strip: (r) => [...(r.recalls ? [[n(r.recalls), 'FDA recalls'], [n(r.serious), 'of them could seriously hurt or kill']] : []), ...(r.letters ? [[n(r.letters), 'FDA warning letters']] : [])],
    top: (r) => [r.serious && [72, pl(r.serious, 'FDA recall'), 'of food, drugs or devices that could seriously hurt or kill someone', 1], r.recalls && [41, pl(r.recalls, 'FDA recall'), 'of food, drugs or medical devices']],
    cover: 'FDA recalls and warning letters', has: 'FDA recalls by this legal name', none: 'FDA recalls: none found under this exact legal name in the states above',
    countyHas: 'FDA recalls by companies with an office here', countyNone: 'FDA recalls: none by a company with an office here',
    sums: ['recalls', 'serious', 'letters', 'open'], order: (x) => (x.viol ? 0 : 1),
    by: { recalls: ['Health care', 'FDA recalls', 'recalls of food, drugs and medical devices by companies based there, last 10 years', ['fda_food', 'fda_drug', 'fda_device'], 0] },
    mix: { recalls: 'Counted where the company’s office is, not where the product went.' },
    filters: [[1, 'Food', (x) => x.kind === 'F'], [1, 'Drugs', (x) => x.kind === 'D'], [1, 'Medical devices', (x) => x.kind === 'V'], [1, 'Warning letters', (x) => x.kind === 'W'], [2, 'Most serious (Class I)', (x) => x.cls === 1], [3, 'Still open', (x) => x.open > 0], [4, 'Last 3 years', (x) => x.date >= ago(3)]],
  };
  // Banks and lenders (FDIC, OCC, Federal Reserve, CFPB; collector/banks.py)
  const bankNote = () => 'Orders come from the OCC, the Federal Reserve and the Consumer Financial Protection Bureau (CFPB). An order can be settled without the bank admitting anything. The FDIC’s own orders aren’t here.';
  const ordFacts = (x) => [e(x.agency), x.fine ? `<span class="hot">${usd(x.fine)}</span>` : '', x.ended ? `ended ${e(x.ended)}` : ''].filter(Boolean).join(' · ');
  const ord = (x) => `${x.url ? `<a href="${e(x.url)}" target="_blank" rel="noopener">${e(x.type)} ↗</a>` : e(x.type)}`;
  const bank = {
    sub: 'bk', letter: 'Z', label: 'Banks and lenders', caps: 'BANK', word: (v) => pl(v, 'bank or lender record'), src: ['fdic', 'occ', 'fed', 'cfpb_act', 'cfpb_talk'],
    any: (k) => k.bank_total,
    li: (x) => (x.what === 'K' ? li([x.name, x.city, x.parent, 'bank'], `<b>${x.name ? (x.page ? H.famLink(x.page, x.name) : e(x.name)) : 'name not shown'}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}${x.parent ? `<br><span class="muted-s">owned by ${owner(x, x.parent)}</span>` : ''}`, `${usd(x.assets)} in assets`)
      : li([x.date, x.name, x.city, x.agency, x.type, x.about], `<b>${e(x.date)}</b> · ${ord(x)}<br><span class="muted-s">${x.name ? (x.page ? H.famLink(x.page, x.name) : e(x.name)) : 'name not shown'}${x.city ? `, ${e(x.city)}` : ''} · ${ordFacts(x)}</span>${x.about ? `<br><span class="muted-s">${e(x.about)}</span>` : ''}`, '')),
    row: (x) => (x.what === 'T' ? li(['complaints'], `<b>${pl(x.complaints, 'consumer complaint')} since ${e(st('bank').since || '')}</b><br><span class="muted-s">${n(x.paid)} closed with money back · ${n(x.late)} answered late</span>${(x.top || []).length ? `<br><span class="muted-s">most about: ${x.top.map(([k, v]) => `${e(k.toLowerCase())} (${n(v)})`).join(', ')}</span>` : ''}`, '')
      : x.what === 'K' ? li([x.about, x.city, 'bank', ...inSt(x)], `<b>${x.role === 'P' ? `Owns ${e(x.about || 'a bank')}` : 'Insured bank'}</b><br><span class="muted-s">main office: ${x.city ? e(x.city) + ', ' : ''}${at(x)}${x.role !== 'P' && x.parent ? ` · owned by ${e(x.parent)}` : ''}</span>`, `${usd(x.assets)} in assets`)
        : li([x.date, x.agency, x.type, x.about, ...inSt(x)], `<b>${e(x.date)}</b> · ${ord(x)}<br><span class="muted-s">${x.state ? `${x.city ? e(x.city) + ', ' : ''}${at(x)} · ` : ''}${ordFacts(x)}</span>${x.about ? `<br><span class="muted-s">${e(x.about)}</span>` : ''}`, '')),
    county: (k) => (k.bank_total ? [`Banks (${n(k.bank_banks)})`, `${k.bank_banks ? `${pl(k.bank_banks, 'insured bank has', 'insured banks have')} a main office here, with ${usd(k.bank_assets)} in assets. ` : ''}Branches of banks based elsewhere aren’t counted. ${k.bank_orders ? `${pl(k.bank_orders, 'order')} against banks or their owners here, past and present${k.bank_fines ? `, with ${usd(k.bank_fines)} in penalties` : ''}. ` : ''}${bankNote()}`] : ''),
    company: (r, NAMED) => [`Banks and lenders (${n(r.total)})`, `${r.complaints ? `Customers sent the CFPB ${pl(r.complaints, 'complaint')} about a company ${NAMED} since ${e(st('bank').since || '')}. These are what people reported, not findings, and big companies get more. ` : ''}${r.banks ? `${pl(r.banks, 'insured bank')} ${r.banks === 1 ? 'is or is' : 'are or are'} owned by a company ${NAMED}. ` : ''}${r.orders ? `${pl(r.orders, 'federal order')} against it${r.fine ? `, with ${usd(r.fine)} in penalties` : ''}. ${bankNote()}` : ''}`],
    lede: (r, who) => `Banking records name ${who}: ${H.andList([r.banks ? pl(r.banks, 'insured bank') : '', r.orders ? `${pl(r.orders, 'federal order')}${r.fine ? ` (${usd(r.fine)} in penalties)` : ''}` : '', r.complaints ? pl(r.complaints, 'consumer complaint') : ''].filter(Boolean))}. `,
    strip: (r) => [...(r.complaints ? [[n(r.complaints), 'consumer complaints, last 3 years']] : []), ...(r.orders ? [[n(r.orders), 'federal banking orders'], [usd(r.fine), 'in penalties under them']] : [])],
    top: (r) => [r.orders && [r.fine >= 1e6 ? 78 : 64, r.fine ? H.big(r.fine) : pl(r.orders, 'order'), r.fine ? `in penalties under ${pl(r.orders, 'federal banking order')}` : 'from federal banking regulators', r.fine >= 1e6 ? 1 : 0], r.complaints && [45, pl(r.complaints, 'complaint'), 'from customers in 3 years. These are what people reported, not findings']],
    cover: 'banking orders and consumer complaints', has: 'Banks, orders and complaint totals (FDIC, OCC, Federal Reserve, CFPB) under this legal name', none: 'Banks and lenders: none found under this exact legal name in the states above',
    countyHas: 'Banks with a main office here, their owners, and federal orders', countyNone: 'Banks: none with a main office here',
    sums: ['banks', 'orders', 'fine', 'complaints', 'late', 'paid'], order: (x) => (x.what === 'T' ? 0 : x.what === 'K' ? 1 : 2),
    by: { bank_assets: ['Money', 'Bank assets', 'assets of banks with a main office there, in dollars', ['fdic'], 0], bank_orders: ['Money', 'Orders against banks', 'federal orders against banks and their owners there, past and present', ['occ', 'fed'], 0] },
    mix: { bank_assets: 'A bank counts where its main office is, even if most of its branches are elsewhere.', bank_orders: 'Leaves out the FDIC’s own orders.' },
    filters: [[1, 'Banks', (x) => x.what === 'K'], [1, 'Orders', (x) => x.what === 'A'], [2, 'With a penalty', (x) => x.fine > 0], [3, 'Still in force', (x) => x.what === 'A' && !x.ended && x.agency !== 'CFPB'], [4, 'Last 10 years', (x) => x.what === 'A' && x.date >= ago(10)]],
  };
  // Companies barred from federal work (HHS inspector general, SAM.gov; collector/banned.py)
  const BL = { H: 'federal health programs', S: 'federal contracts and grants' };
  const banNote = () => (st('ban').sam_as_of ? `Bans in force when the lists were made (health programs ${e(st('ban').as_of || '')}, contracts and grants ${e(st('ban').sam_as_of)}).` : `Only bans from federal health programs so far, in force on ${e(st('ban').as_of || '')}. The list for federal contracts isn’t in yet.`);
  const banFacts = (x) => [`barred from ${BL[x.list]}`, x.why ? e(x.why) : '', `by ${e(x.agency || 'a federal agency')}`, x.until ? `until ${e(x.until)}` : ''].filter(Boolean).join(' · ');
  const ban = {
    sub: 'bn', letter: 'D', label: 'Barred from federal work', caps: 'BARRED COMPANY', word: (v) => pl(v, 'ban') + ' in force', src: ['oig', 'sam'],
    any: (k) => k.ban_total,
    li: (x) => li([x.name, x.city, x.kind, x.why, x.agency, x.date], `<b>${x.name ? (x.page ? H.famLink(x.page, x.name) : e(x.name)) : 'company not named here'}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">since ${e(x.date)} · ${banFacts(x)}</span>${x.kind ? `<br><span class="muted-s">${e(x.kind)}</span>` : ''}`, ''),
    row: (x) => li([x.date, x.why, x.agency, x.city, ...inSt(x)], `<b>Barred since ${e(x.date)}</b><br><span class="muted-s">${x.state ? `${x.city ? e(x.city) + ', ' : ''}${at(x)} · ` : ''}${banFacts(x)}</span>`, ''),
    county: (k) => (k.ban_total ? [`Barred from federal work (${n(k.ban_total)})`, `Companies with an address here: ${[k.ban_health ? `${n(k.ban_health)} barred from federal health programs` : '', k.ban_federal ? `${n(k.ban_federal)} from federal contracts and grants` : ''].filter(Boolean).join(', ')}. A company can be barred because of its owner. ${banNote()}${k.ban_private ? ` ${n(k.ban_private)} of them could be a person’s name or own practice and ${k.ban_private === 1 ? 'isn’t' : 'aren’t'} listed.` : ''}`] : ''),
    company: (r, NAMED) => [`Barred from federal work (${n(r.total)})`, `Bans on a company ${NAMED}: ${H.andList([r.health ? `${n(r.health)} from federal health programs` : '', r.federal ? `${n(r.federal)} from federal contracts and grants` : ''].filter(Boolean))}. Another company can have the same name, so check the listing before relying on this. ${banNote()}`],
    lede: (r, who) => `${r.total === 1 ? 'A ban' : `${n(r.total)} bans`} from federal work or health programs name${r.total === 1 ? 's' : ''} ${who}. `,
    strip: (r) => [[n(r.total), 'bans from federal work in force']],
    top: (r) => [[99, pl(r.total, 'ban'), 'from federal work, in force, on a company with this name. Another company can have the same name', 1]],
    cover: 'bans from federal work', has: 'Bans from federal work or health programs on a company with this legal name', none: 'Bans from federal work or health programs: none in force under this exact legal name in the states above',
    countyHas: 'Companies here barred from federal work or health programs', countyNone: 'Companies barred from federal work or health programs: none here',
    sums: ['health', 'federal'], order: () => 0,
    by: { banned: ['Money', 'Companies barred from federal work', 'companies barred from federal health programs or contracts, bans in force', ['oig', 'sam'], 0] },
    mix: {},
    filters: [[1, 'Health programs', (x) => x.list === 'H'], [1, 'Contracts and grants', (x) => x.list === 'S'], [2, 'Convicted of a crime', (x) => /convicted/.test(x.why || '')], [3, 'Last 5 years', (x) => x.date >= ago(5)]],
  };
  // Nonprofits (IRS; collector/nonprofits.py)
  const NK = { C: 'charity', W: 'social welfare group', U: 'union or farm group', B: 'business league', S: 'social club', F: 'fraternal society', V: 'benefit fund', P: 'utility co-op', R: 'credit union', O: 'other nonprofit' };
  const NF = { A: 'arts', E: 'education', N: 'environment and animals', H: 'health', S: 'human services', I: 'international', C: 'community and research', R: 'religion', M: 'member benefits' };
  const npNote = () => 'From Form 990, the tax return a nonprofit has to make public. Leaders’ pay is one total for all officers, directors and key employees.';
  const npFacts = (x) => [`${usd(x.spent)} spent`, x.assets ? `${usd(x.assets)} in assets` : '', x.leaders ? `${usd(x.leaders)} to its leaders in all` : '', x.top ? `${pl(x.top, 'person', 'people')} paid over $100,000` : '', x.staff ? pl(x.staff, 'employee') : '',
    x.lobby ? `${usd(x.lobby)} to lobbyists` : (x.flags || '').includes('L') ? 'lobbied' : '', (x.flags || '').includes('P') ? 'spent on political campaigns' : '', (x.flags || '').includes('X') ? '<span class="hot">reported an improper benefit to an insider</span>' : ''].filter(Boolean).join(' · ');
  const npLink = (x) => `<a href="https://projects.propublica.org/nonprofits/organizations/${e(+x.id)}" target="_blank" rel="noopener">EIN ${e(x.id.slice(0, 2))}-${e(x.id.slice(2))} ↗</a>`;
  const nonprofit = {
    sub: 'np', letter: 'Y', label: 'Nonprofits', caps: 'NONPROFIT', word: (v) => pl(v, 'nonprofit tax return'), src: ['irs_eo', 'irs_990', 'irs_gone'],
    any: (k) => k.nonprofit_big,
    li: (x) => li([x.name, x.city, NK[x.kind], NF[x.field]], `<b>${x.page ? H.famLink(x.page, x.name) : e(x.name)}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">${NK[x.kind]}${NF[x.field] ? `, ${NF[x.field]}` : ''} · year ending ${e(x.date)} · ${npFacts(x)}</span><br><span class="muted-s">${npLink(x)}</span>`, `${usd(x.revenue)} revenue`),
    row: (x) => li([x.city, NK[x.kind], NF[x.field], ...inSt(x)], `<b>${NK[x.kind][0].toUpperCase() + NK[x.kind].slice(1)}${NF[x.field] ? `, ${NF[x.field]}` : ''}</b> <span class="muted-s">${x.city ? e(x.city) + ', ' : ''}${at(x)}</span><br><span class="muted-s">year ending ${e(x.date)} · ${npFacts(x)}</span><br><span class="muted-s">${npLink(x)}</span>`, `${usd(x.revenue)} revenue`),
    county: (k) => (k.nonprofit_total ? [`Nonprofits (${n(k.nonprofit_total)})`, `${pl(k.nonprofit_total, 'active tax-exempt organization')} here${k.nonprofit_foundations ? `, ${n(k.nonprofit_foundations)} of them private foundations` : ''}. ${k.nonprofit_big ? `${n(k.nonprofit_big)} with $1 million or more in yearly revenue, ${usd(k.nonprofit_revenue)} in all${k.nonprofit_private ? `; ${n(k.nonprofit_private)} of them could be a family’s name and ${k.nonprofit_private === 1 ? 'isn’t' : 'aren’t'} listed` : ''}. ` : ''}${k.nonprofit_revoked ? `${n(k.nonprofit_revoked)} lost their exemption in the last 3 years for not filing. ` : ''}${npNote()}`] : ''),
    company: (r, NAMED) => [`Nonprofit tax returns (${n(r.total)})`, `${r.total === 1 ? 'A nonprofit' : 'Nonprofits'} with $5 million or more in yearly revenue, ${NAMED}: ${usd(r.revenue)} in revenue, ${usd(r.leaders)} to ${r.total === 1 ? 'its' : 'their'} leaders in all${r.lobby ? `, ${usd(r.lobby)} to outside lobbyists` : ''}. ${npNote()}`],
    lede: (r, who) => `IRS records list ${who} as ${r.total === 1 ? 'a nonprofit' : `${n(r.total)} nonprofits`} with ${usd(r.revenue)} in yearly revenue. `,
    strip: (r) => [[usd(r.revenue), 'nonprofit revenue, newest return'], [usd(r.leaders), 'paid to its leaders in all']],
    top: (r) => [[30, H.big(r.revenue), 'in yearly revenue, from its newest nonprofit tax return']],
    cover: 'nonprofit tax returns', has: 'Nonprofits with $5 million or more in yearly revenue and this legal name (IRS)', none: 'Nonprofits with $5 million or more in yearly revenue: none under this exact legal name in the states above',
    countyHas: 'Nonprofits with $1 million or more in yearly revenue (IRS)', countyNone: 'Nonprofits: none with $1 million or more in yearly revenue here',
    sums: ['orgs', 'revenue', 'leaders', 'lobby'], order: () => 0,
    by: { np_revenue: ['Money', 'Nonprofit revenue', 'yearly revenue of nonprofits with $1 million or more, in dollars', ['irs_eo', 'irs_990'], 0], np_revoked: ['Money', 'Nonprofits that lost their exemption', 'organizations that lost their tax exemption in the last 3 years for not filing', ['irs_gone'], 1] },
    mix: { np_revenue: 'A national group’s whole revenue counts where its office is.', np_revoked: 'Many had closed already.' },
    filters: [[1, 'Charities', (x) => x.kind === 'C'], [1, 'Business leagues', (x) => x.kind === 'B'], [1, 'Unions', (x) => x.kind === 'U'], [2, 'Health', (x) => x.field === 'H'], [2, 'Education', (x) => x.field === 'E'], [3, 'Lobbied', (x) => (x.flags || '').includes('L')], [4, 'Political spending', (x) => (x.flags || '').includes('P')],
      [5, 'Leaders paid $1 million or more in all', (x) => x.leaders >= 1e6]],
  };
  // Private fundraising (SEC Form D; home/form_d.py, collector/raises.py)
  const frNote = () => `From Form D, which a company files with the Securities and Exchange Commission (SEC) when it raises money without a public offering, ${e((st('raise').first || '').replace('q', ' quarter '))} on. The SEC doesn’t check the amounts.`;
  const frFacts = (x) => [e(x.fund || x.group || ''), x.offered ? `${usd(x.offered)} sought` : 'no limit set', x.investors ? pl(x.investors, 'investor') : '', x.nonacc ? `${n(x.nonacc)} of them not wealthy enough to count as accredited` : '', x.insiders ? `${usd(x.insiders)} of it for officers, directors or promoters` : ''].filter(Boolean).join(' · ');
  const frLink = (x) => (x.cik ? ` · <a href="https://www.sec.gov/Archives/edgar/data/${e(x.cik)}/${e(x.id.replace(/-/g, ''))}/${e(x.id)}-index.htm" target="_blank" rel="noopener">filing ↗</a>` : '');
  const raise = {
    sub: 'fr', letter: 'V', label: 'Private fundraising', caps: 'PRIVATE FUNDRAISING', word: (v) => pl(v, 'private offering'), src: ['sec_formd'],
    any: (k) => k.raise_total,
    li: (x) => li([x.name, x.city, x.group, x.fund, x.date], `<b>${x.page ? H.famLink(x.page, x.name) : e(x.name)}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">first filed ${e(x.date)} · ${frFacts(x)}</span>`, `${usd(x.sold)} raised`),
    row: (x) => li([x.date, x.group, x.fund, x.city, ...inSt(x)], `<b>${e(x.date)}</b>${x.state ? ` <span class="muted-s">${x.city ? e(x.city) + ', ' : ''}${at(x)}</span>` : ''}<br><span class="muted-s">${frFacts(x)}${frLink(x)}</span>`, `${usd(x.sold)} raised`),
    county: (k) => (k.raise_total ? [`Private fundraising (${n(k.raise_total)})`, `${k.raise_total - k.raise_funds ? `Companies here reported raising ${usd(k.raise_sold)} in ${pl(k.raise_total - k.raise_funds, 'private offering')}. ` : ''}${k.raise_funds ? `${pl(k.raise_funds, 'more is', 'more are')} by investment funds of $25 million or more; those amounts aren’t added up, because many funds report everything they have sold since they began. ` : ''}${k.raise_total - k.raise_private > 500 ? 'The 500 largest are listed. ' : ''}${k.raise_private ? `${pl(k.raise_private, 'has', 'have')} a name that isn’t plainly a company’s, so it isn’t shown. ` : ''}${frNote()}`] : ''),
    company: (r, NAMED) => [`Private fundraising (${n(r.total)})`, `${pl(r.total, 'offering')} by a company ${NAMED}: ${usd(r.sold)} reported as raised${r.insiders ? `, with ${usd(r.insiders)} of it for officers, directors or promoters` : ''}. ${frNote()}`],
    lede: (r, who) => `SEC filings name ${who} for ${pl(r.total, 'private offering')} that reported raising ${usd(r.sold)}. `,
    strip: (r) => [[usd(r.sold), 'reported raised privately']],
    top: (r) => [r.sold && [29, H.big(r.sold), `reported raised in ${pl(r.total, 'private offering')}`]],
    cover: 'private fundraising', has: 'Private offerings by this legal name (SEC Form D)', none: 'Private fundraising (SEC Form D): none found under this exact legal name in the states above',
    countyHas: 'Private fundraising by companies here (SEC Form D)', countyNone: 'Private fundraising: none reported by a company here in the last 3 years',
    sums: ['raises', 'sold', 'insiders'], order: () => 0,
    by: { raised: ['Money', 'Private fundraising', 'dollars companies there reported raising privately, last 3 years', ['sec_formd'], 0] },
    mix: { raised: 'Counted where the company’s office is. Investment funds are left out.' },
    filters: [[1, 'Companies', (x) => x.group !== 'Pooled Investment Fund'], [1, 'Investment funds', (x) => x.group === 'Pooled Investment Fund'], [2, 'Raised $10 million or more', (x) => x.sold >= 1e7], [3, 'Money for insiders', (x) => x.insiders > 0], [4, 'Last 12 months', (x) => x.date >= ago(1)]],
  };
  // Federal lawsuits (Federal Judicial Center; collector/courts.py)
  const CK = { P: 'injury from a product', W: 'workers’ rights', C: 'credit, lending or unwanted calls', A: 'civil rights and disability access', I: 'injury or damage', R: 'prison conditions', E: 'environment', F: 'fraud, antitrust or investors', N: 'insurance', T: 'patents, trademarks and copyright', K: 'contracts and property', O: 'other' };
  const ctNote = () => `From the federal courts’ own case list: suits filed ${e(st('court').since || '')} to ${e(st('court').as_of || '')}. A suit is a claim, not a finding, and most end without a judgment. Only the first company named in each suit is in the list. State courts aren’t included.`;
  const ctFacts = (x) => [x.open ? `${n(x.open)} still open` : '', x.mass ? `${n(x.mass)} in a mass case` : '', x.group ? `${n(x.group)} filed as class actions` : '', x.gov ? `<span class="hot">${n(x.gov)} by the US government</span>` : '', x.won ? `${n(x.won)} with a judgment for the side that sued` : ''].filter(Boolean).join(' · ');
  const court = {
    sub: 'ct', letter: 'S', label: 'Federal lawsuits', caps: 'FEDERAL LAWSUITS', word: (v) => pl(v, 'group') + ' of suits', src: ['fjc'],
    any: (k) => k.court_total,
    li: (x) => li([x.name, CK[x.kind]], `<b>${x.page ? H.famLink(x.page, x.name) : e(x.name)}</b><br><span class="muted-s">mostly ${CK[x.kind]}${ctFacts(x) ? ' · ' + ctFacts(x) : ''} · newest ${e(x.date)}</span>`, pl(x.cases, 'suit')),
    row: (x) => li([CK[x.kind], x.court, H.STATES[x.court]], `<b>${CK[x.kind][0].toUpperCase() + CK[x.kind].slice(1)}</b>${x.court ? ` <span class="muted-s">federal court in ${e(H.STATES[x.court] || x.court)}</span>` : ''}<br><span class="muted-s">${ctFacts(x) ? ctFacts(x) + ' · ' : ''}filed ${e(x.first)}${x.date !== x.first ? ' to ' + e(x.date) : ''}</span>`, pl(x.cases, 'suit')),
    county: (k) => (k.court_total ? [`Federal lawsuits against companies (${n(k.court_total)})`, `Suits brought by people and businesses from this county, wherever the company is: ${[k.court_product ? `${n(k.court_product)} over injury from a product` : '', k.court_work ? `${n(k.court_work)} over workers’ rights` : '', k.court_rights ? `${n(k.court_rights)} over civil rights or disability access` : '', k.court_consumer ? `${n(k.court_consumer)} over credit, lending or unwanted calls` : ''].filter(Boolean).join(', ') || 'none of the most common kinds'}. ${n(k.court_open)} still open. A company is listed only with 3 or more suits from here, so nobody who sued can be picked out. ${k.court_unnamed ? `${n(k.court_unnamed)} more name a company whose name is cut off in the file. ` : ''}${ctNote()}`] : ''),
    company: (r, NAMED) => [`Federal lawsuits (${n(r.cases)})`, `${pl(r.cases, 'suit')} against a company ${NAMED}: ${H.andList([`${n(r.open)} still open`, r.mass ? `${n(r.mass)} in a mass case` : '', r.gov ? `${n(r.gov)} brought by the US government` : '', `${n(r.won)} with a judgment for the side that sued`].filter(Boolean))}. The list doesn’t say where the company is based, so another company with the same name could be in here. ${ctNote()}`],
    lede: (r, who) => `Federal court records name ${who} as the first defendant in ${pl(r.cases, 'suit')} in ten years. `,
    strip: (r) => [[n(r.cases), 'federal suits in 10 years'], [n(r.open), 'still open']],
    top: (r) => [[r.cases >= 1000 ? 61 : r.cases >= 100 ? 53 : 41, pl(r.cases, 'suit'), 'in federal court in 10 years, against a company with this name. A suit is a claim, not a finding']],
    cover: 'federal lawsuits', has: 'Federal lawsuits against a company with this legal name', none: 'Federal lawsuits: the court list doesn’t say where a company is based, so they are only on pages that are a name alone',
    countyHas: 'Federal lawsuits by people and businesses from here against companies', countyNone: 'Federal lawsuits against companies: none from here, or the county isn’t in the court list',
    sums: ['cases', 'open', 'mass', 'group', 'gov', 'won'], order: () => 0,
    by: { sued: ['Money', 'Federal lawsuits against companies', 'federal suits against companies by people and businesses from there, last 10 years', ['fjc'], 0] },
    mix: { sued: 'Counted where the person or business that sued is from, not where the company is. Connecticut is missing: the courts still use its old counties.' },
    filters: [[1, 'Product injury', (x) => x.kind === 'P'], [1, 'Workers’ rights', (x) => x.kind === 'W'], [1, 'Credit and calls', (x) => x.kind === 'C'], [1, 'Civil rights and access', (x) => x.kind === 'A'], [2, 'Still open', (x) => x.open > 0], [3, 'By the US government', (x) => x.gov > 0], [3, 'Class actions', (x) => x.group > 0], [4, 'Judgment against the company', (x) => x.won > 0]],
  };
  // Product and car recalls, product safety penalties (collector/goods.py)
  const GR = { M: 'maker', I: 'importer', D: 'distributor', R: 'seller' }, GT = { V: 'vehicle', E: 'vehicle part', T: 'tire', C: 'child seat' }, GW = { D: 'owners told not to drive it', P: 'owners told to park it outside' };
  const gdNote = () => `Product recalls come from the Consumer Product Safety Commission (CPSC) and car recalls from the National Highway Traffic Safety Administration (NHTSA), since ${e(st('goods').first || '')}. A company starts most recalls itself, and a recall is how a problem gets fixed.`;
  const gdUrl = (x) => (x.url ? `<a href="${e(x.url)}" target="_blank" rel="noopener">${x.kind === 'C' ? 'recall notice' : x.kind === 'N' ? 'recall ' + e(x.id.slice(1)) : 'settlement'} ↗</a>` : '');
  const gdBody = (x) => `${x.why ? `<br><span class="muted-s">why: ${e(x.why)}</span>` : ''}${x.harm ? `<br><span class="muted-s">reported: ${e(x.harm)}</span>` : ''}`;
  const gdFacts = (x) => [x.deadly ? '<span class="hot">notice warns of a risk of death</span>' : '', ...[...(x.warn || '')].map((k) => `<span class="hot">${GW[k]}</span>`), x.kind === 'C' && x.role ? H.andList([...x.role].map((k) => GR[k])) : '', gdUrl(x)].filter(Boolean).join(' · ');
  const gdText = (x) => [x.date, x.name, x.city, x.what, x.why, x.harm, x.kind === 'N' ? GT[x.role] : ''];
  const goods = {
    sub: 'gd', letter: 'I', label: 'Product and car recalls', caps: 'RECALL', word: (v) => pl(v, 'recall record'), src: ['cpsc', 'nhtsa', 'cpsc_fines'],
    any: (k) => k.goods_total,
    li: (x) => li(gdText(x), `<b>${e(x.what || 'product')}</b><br><span class="muted-s">${e(x.date)} · ${x.name ? (x.page ? H.famLink(x.page, x.name) : e(x.name)) : 'company not named here'}${x.city ? ', ' + e(x.city) : ''} · ${gdFacts(x)}</span>${gdBody(x)}`, x.units ? `${n(x.units)} sold` : ''),
    row: (x) => (x.kind === 'P' ? li([x.date, 'civil penalty'], `<b>${e(x.date)}</b> · <span class="hot">civil penalty</span><br><span class="muted-s">settled with the Consumer Product Safety Commission · ${gdUrl(x)}</span>`, usd(x.fine))
      : li([...gdText(x), ...inSt(x)], `<b>${e(x.what || 'product')}</b><br><span class="muted-s">${e(x.date)} · ${x.kind === 'N' ? (GT[x.role] || 'vehicle') + ' recall' : 'product recall'}${x.state ? ` · ${x.city ? e(x.city) + ', ' : ''}${at(x)}` : ''} · ${gdFacts(x)}</span>${gdBody(x)}`, x.units ? `${n(x.units)} ${x.kind === 'N' ? 'affected' : 'sold'}` : '')),
    county: (k) => (k.goods_total ? [`Product recalls (${n(k.goods_total)})`, `Consumer products recalled by companies with an office here. In ${n(k.goods_deadly)}, the notice warns of a risk of death. The product may have been made and sold somewhere else. ${gdNote()} Car recalls give no address, so they show only on company pages.${k.goods_private ? ` ${pl(k.goods_private, 'has', 'have')} no name that is plainly a company’s, so it isn’t shown.` : ''}`] : ''),
    company: (r, NAMED) => [`Product and car recalls (${n(r.recalls + r.cars)})`, `${r.recalls ? `${pl(r.recalls, 'product recall')} naming a company ${NAMED}; in ${n(r.deadly)}, the notice warns of a risk of death. ` : ''}${r.cars ? `${pl(r.cars, 'recall')} of vehicles, parts, tires or child seats by a company with this name: ${n(r.asked)} after the safety agency stepped in, and ${n(r.stop)} that told owners to stop driving or park outside. ` : ''}${r.penalties ? `${pl(r.penalties, 'civil penalty', 'civil penalties')} (${usd(r.fine)}) in settlements with the Consumer Product Safety Commission. ` : ''}${gdNote()}`],
    lede: (r, who) => `Federal recall records name ${who}: ${H.andList([r.recalls ? pl(r.recalls, 'product recall') : '', r.cars ? pl(r.cars, 'vehicle or equipment recall') : '', r.penalties ? pl(r.penalties, 'civil penalty', 'civil penalties') : ''].filter(Boolean))} since ${e(st('goods').first || '')}. `,
    strip: (r) => [...(r.recalls ? [[n(r.recalls), 'product recalls'], [n(r.deadly), 'warn of a risk of death']] : []), ...(r.cars ? [[n(r.cars), 'vehicle and equipment recalls'], [n(r.stop), 'said stop driving or park outside']] : []), ...(r.penalties ? [[usd(r.fine), 'product safety penalties']] : [])],
    top: (r) => [r.stop && [74, pl(r.stop, 'recall'), 'that told owners to stop driving or park outside', 1], r.deadly && [73, pl(r.deadly, 'recall'), 'of products whose notice warns of a risk of death', 1], r.penalties && [66, H.big(r.fine), 'in product safety penalties'], r.recalls + r.cars && [40, pl(r.recalls + r.cars, 'recall'), 'of products, vehicles or parts']],
    cover: 'product and car recalls', has: 'Product recalls by this legal name', none: 'Product recalls: none found under this exact legal name in the states above. Car recalls give no address, so they are only on pages that are a name alone',
    countyHas: 'Product recalls by companies with an office here', countyNone: 'Product recalls: none by a company with an office here',
    sums: ['recalls', 'cars', 'deadly', 'stop', 'asked', 'penalties', 'fine'], order: (x) => (x.viol ? 0 : 1),
    by: { goods: ['Food, products and cars', 'Product recalls', 'consumer product recalls by companies based there, last 10 years', ['cpsc'], 0] },
    mix: { goods: 'Counted where the company’s office is, not where the product was sold. Car recalls aren’t in it.' },
    filters: [[1, 'Products', (x) => x.kind === 'C'], [1, 'Vehicles and parts', (x) => x.kind === 'N'], [1, 'Penalties', (x) => x.kind === 'P'], [2, 'Risk of death', (x) => x.deadly > 0], [3, 'Don’t drive or park outside', (x) => !!x.warn], [4, '100,000 or more', (x) => x.units >= 1e5], [5, 'Last 3 years', (x) => x.date >= ago(3)]],
  };
  // FTC consent orders (collector/trade.py)
  const TK = { A: 'unfair competition', U: 'unfair or misleading to customers' };
  const trNote = () => `From the notices the Federal Trade Commission (FTC) must publish in the Federal Register before an order is final, since ${e(st('trade').first || '')}. A consent order settles the FTC’s claims; the company usually doesn’t admit it broke the law. Cases the FTC took to court aren’t included.`;
  const trade = {
    sub: 'tr', letter: 'Q', label: 'FTC orders', caps: 'FEDERAL TRADE COMMISSION', word: (v) => pl(v, 'FTC order'), src: ['ftc_orders'],
    any: () => 0,
    li: () => '',
    row: (x) => li([x.date, TK[x.kind], x.docket], `<b>${e(x.date)}</b> · consent order over claims of conduct ${x.kind === 'A' ? 'that hurt competition' : 'that was unfair or misleading to customers'}<br><span class="muted-s">${x.url ? `<a href="${e(x.url)}" target="_blank" rel="noopener">read the notice ↗</a>` : ''}</span>`, x.docket ? `file ${e(x.docket)}` : ''),
    county: () => '',
    company: (r) => [`FTC consent orders (${n(r.orders)})`, `${pl(r.orders, 'order')} naming a company with this name: ${H.andList([r.compete ? `${n(r.compete)} over competition, mergers included` : '', r.deceive ? `${n(r.deceive)} over treatment of customers` : ''].filter(Boolean))}. ${trNote()}`],
    lede: (r, who) => `The Federal Trade Commission proposed ${pl(r.orders, 'consent order')} with ${who} since ${e(st('trade').first || '')}. `,
    strip: (r) => [[n(r.orders), 'FTC consent orders']],
    top: (r) => [[62, pl(r.orders, 'FTC order'), 'settling claims by the Federal Trade Commission']],
    cover: 'FTC consent orders', has: 'FTC consent orders with this legal name', none: 'FTC consent orders: the notices give no address, so they are only on pages that are a name alone',
    countyHas: '', countyNone: 'FTC consent orders: the notices give no address, so they show only on company pages',
    sums: ['orders', 'compete', 'deceive'], order: () => 0, by: {}, mix: {},
    filters: [[1, 'Competition and mergers', (x) => x.kind === 'A'], [1, 'Treatment of customers', (x) => x.kind === 'U'], [2, 'Last 3 years', (x) => x.date >= ago(3)]],
  };
  // State environmental orders (collector/stateorders.py)
  const SN = { TX: 'the Texas Commission on Environmental Quality', CT: 'Connecticut’s Department of Energy and Environmental Protection', DE: 'Delaware’s Department of Natural Resources and Environmental Control' };
  const seNote = () => `From the state agencies’ own lists, ${e(st('state').first || '')} to ${e(st('state').as_of || '')}. Only Texas, Connecticut and Delaware are in it so far. Many orders are settlements in which the company doesn’t admit it broke a rule.`;
  const seBody = (x) => `${x.about ? ` · ${e(x.about)}` : ''}${x.url ? ` · <a href="${e(x.url)}" target="_blank" rel="noopener">read the order ↗</a>` : x.docket ? ` · docket ${e(x.docket)}` : ''}`;
  const seFine = (x) => `${x.fine ? usd(x.fine) : x.fine === 0 ? 'no penalty' : 'penalty not in the list'}${x.pay != null && x.pay < x.fine ? `<br>${usd(x.pay)} payable` : ''}`;
  const seWhat = (x) => (x.what === 'J' ? '<span class="hot">court judgment</span>' : 'state order');
  const state = {
    sub: 'se', letter: 'a', label: 'State environmental orders', caps: 'STATE ENVIRONMENTAL', word: (v) => pl(v, 'state order'), src: ['state_tx', 'state_txj', 'state_ct', 'state_ct1', 'state_de'],
    any: (k) => k.state_total,
    li: (x) => li([x.date, x.name, x.city, x.about, x.docket], `<b>${x.page ? H.famLink(x.page, x.name) : e(x.name)}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">${e(x.date)} · ${seWhat(x)}${seBody(x)}</span>`, seFine(x)),
    row: (x) => li([x.date, x.about, x.docket, ...inSt(x)], `<b>${e(x.date)}</b> · ${seWhat(x)}<br><span class="muted-s">${x.city ? e(x.city) + ', ' : ''}${at(x)}${seBody(x)}</span>`, seFine(x)),
    county: (k, c) => (k.state_total ? [`State environmental orders (${n(k.state_total)})`, `Orders by ${SN[c.state] || 'the state’s environmental agency'}${k.state_fines ? `, with ${usd(k.state_fines)} in penalties assessed where the list gives an amount` : ''}${k.state_judgments ? `; ${pl(k.state_judgments, 'is a court judgment', 'are court judgments')}` : ''}.${k.state_private ? ` ${n(k.state_private)} ${k.state_private === 1 ? 'names' : 'name'} what may be a person, so the name isn’t shown.` : ''} An order that covers several counties isn’t counted here. ${seNote()}`] : ''),
    company: (r, NAMED) => [`State environmental orders (${n(r.orders + r.judgments)})`, `${pl(r.orders, 'order')}${r.judgments ? ` and ${pl(r.judgments, 'court judgment')}` : ''} against a company ${NAMED}${r.fine ? `, with ${usd(r.fine)} in penalties assessed where the list gives an amount. Some of it may have been deferred or spent on local projects instead` : '; the list gives no penalty amounts for these'}. ${seNote()}`],
    lede: (r, who) => `State environmental agencies name ${who} in ${pl(r.orders + r.judgments, 'order or judgment', 'orders and judgments')} since ${e(st('state').first || '')}${r.fine ? `, with ${usd(r.fine)} in penalties` : ''}. `,
    strip: (r) => [[n(r.orders + r.judgments), 'state environmental orders'], ...(r.fine ? [[usd(r.fine), 'state penalties assessed']] : [])],
    top: (r) => [[r.fine >= 1e6 ? 69 : r.fine >= 1e5 ? 56 : 44, r.fine ? H.big(r.fine) : pl(r.orders + r.judgments, 'order'), r.fine ? `in state environmental penalties assessed, in ${pl(r.orders + r.judgments, 'order')}` : 'from a state environmental agency']],
    cover: 'state environmental orders', has: 'State environmental orders by this legal name (Texas, Connecticut and Delaware)', none: 'State environmental orders: none found under this exact legal name in Texas, Connecticut or Delaware; other states aren’t collected yet',
    countyHas: 'State environmental orders', countyNone: 'State environmental orders: none here, or this state’s aren’t collected yet (only Texas, Connecticut and Delaware are)',
    sums: ['orders', 'judgments', 'fine'], order: () => 0,
    by: { state_orders: ['Environment', 'State environmental orders', 'environmental orders by the state’s own agency, last 10 years', ['state_tx', 'state_ct', 'state_de'], 0], state_fines: ['Environment', 'State environmental penalties', 'dollars in environmental penalties the state assessed, last 10 years', ['state_tx', 'state_ct', 'state_de'], 0, 1] },
    mix: { state_orders: 'Only Texas, Connecticut and Delaware.', state_fines: 'Only Texas, Connecticut and Delaware.' },
    filters: [[1, 'Court judgments', (x) => x.what === 'J'], [2, '$10,000 or more', (x) => x.fine >= 1e4], [3, 'Last 3 years', (x) => x.date >= ago(3)]],
  };
  // SEC cases (collector/seccases.py)
  const scNote = () => `From the SEC’s own lists of litigation releases and administrative proceedings, ${e(st('seccase').first || '')} to ${e(st('seccase').as_of || '')}. The lists don’t say what the case was about or how it ended; the linked release does. Many cases settle without the company admitting anything, and some are only about missing reports.`;
  const seccase = {
    sub: 'sc', letter: 'c', label: 'SEC cases', caps: 'SEC CASES', word: (v) => pl(v, 'SEC case'), src: ['seccase_l', 'seccase_a'],
    any: () => 0,
    li: () => '',
    row: (x) => li([x.date, x.file], `<b>${e(x.date)}</b> · ${x.kind === 'L' ? 'case in federal court' : 'SEC proceeding'}<br><span class="muted-s">${x.url ? `<a href="${e(x.url)}" target="_blank" rel="noopener">read the ${x.releases > 1 ? 'newest ' : ''}release ↗</a>` : ''}${x.releases > 1 ? ` · ${n(x.releases)} releases` : ''}</span>`, e(x.file || '')),
    county: () => '',
    company: (r) => [`SEC cases (${n(r.cases)})`, `${pl(r.cases, 'case')} naming a company with this name: ${H.andList([r.court ? `${n(r.court)} in federal court` : '', r.admin ? `${n(r.admin)} before the Securities and Exchange Commission (SEC) itself` : ''].filter(Boolean))}. ${scNote()}`],
    lede: (r, who) => `The Securities and Exchange Commission’s case lists name ${who} in ${pl(r.cases, 'case')} since ${e(st('seccase').first || '')}. `,
    strip: (r) => [[n(r.cases), 'SEC cases']],
    top: (r) => [[63, pl(r.cases, 'SEC case'), 'naming a company with this name. The list doesn’t say how it ended']],
    cover: 'SEC cases', has: 'SEC cases with this legal name', none: 'SEC cases: the lists give no address, so they are only on pages that are a name alone',
    countyHas: '', countyNone: 'SEC cases: the lists give no address, so they show only on company pages',
    sums: ['cases', 'court', 'admin'], order: () => 0, by: {}, mix: {},
    filters: [[1, 'In court', (x) => x.kind === 'L'], [1, 'SEC proceedings', (x) => x.kind === 'A'], [2, 'Last 3 years', (x) => x.date >= ago(3)]],
  };
  // Meat, poultry and egg plants (collector/meat.py)
  const MD = { M: 'meat slaughter', P: 'poultry slaughter', m: 'meat processing', p: 'poultry processing', e: 'egg products', f: 'catfish processing' };
  const MS = { L: 'large (500 workers or more)', S: 'small (10 to 499 workers)', V: 'very small (fewer than 10 workers)' };
  const MK = [0, 'under 1,000', '1,000 to 10,000', '10,000 to 100,000', '100,000 to 10 million', '10 million or more'];
  const MM = [0, 'under 10,000', '10,000 to 100,000', '100,000 to 1 million', '1 to 10 million', '10 million or more'];
  const MG = { C: 'whole chickens', P: 'chicken parts', G: 'ground chicken', T: 'whole turkeys', U: 'ground turkey' };
  const mpDoes = (x) => [...(x.does || '')].map((k) => MD[k]).filter(Boolean);
  const mpNote = () => `From USDA’s list of plants under federal inspection, ${e(st('meat').as_of || '')}. Plants inspected only by a state aren’t in it. Salmonella grades cover ${e(st('meat').graded_from || '')} to ${e(st('meat').graded_to || '')}; most plants don’t get one.`;
  const mpGrades = (x) => { const g = (x.grades || '').match(/[A-Z]\d/g) || []; return g.length ? `<br>Salmonella grade: ${g.map((v) => { const t = `${MG[v[0]]} ${v[1]}`; return v[1] === '3' ? `<span class="hot">${t}, over USDA’s limit</span>` : t; }).join(' · ')}` : ''; };
  const mpBody = (x) => `${[MS[x.size], ...mpDoes(x)].filter(Boolean).join(' · ')}${x.kills ? ` · ${MK[x.kills]} animals a year` : ''}${x.makes ? ` · ${MM[x.makes]} pounds of product a month` : ''}${mpGrades(x)}`;
  const meat = {
    sub: 'mp', letter: 'b', label: 'Meat and poultry plants', caps: 'MEAT AND POULTRY PLANTS', word: (v) => pl(v, 'meat or poultry plant'), src: ['fsis_mpi', 'fsis_more'],
    any: (k) => k.meat_total,
    li: (x) => li([x.name, x.city, x.id, ...mpDoes(x)], `<b>${x.page ? H.famLink(x.page, x.name) : e(x.name)}</b>${x.city ? ` <span class="muted-s">${e(x.city)}</span>` : ''}<br><span class="muted-s">${mpBody(x)}</span>`, `plant ${e(x.id)}`),
    row: (x) => li([x.city, x.id, ...mpDoes(x), ...inSt(x)], `<b>${x.city ? e(x.city) + ', ' : ''}${at(x)}</b><br><span class="muted-s">${mpBody(x)}</span>`, `plant ${e(x.id)}`),
    county: (k) => (k.meat_total ? [`Meat and poultry plants (${n(k.meat_total)})`, `Plants that slaughter or process meat, poultry, eggs or catfish under federal inspection: ${n(k.meat_slaughter)} slaughter animals and ${n(k.meat_large)} ${k.meat_large === 1 ? 'has' : 'have'} 500 workers or more.${k.meat_graded ? ` USDA grades ${n(k.meat_graded)} on Salmonella; ${n(k.meat_over)} ${k.meat_over === 1 ? 'is' : 'are'} over its limit for at least one product.` : ''}${k.meat_private ? ` ${pl(k.meat_private, 'has', 'have')} no name that is plainly a company’s, so it isn’t shown.` : ''} ${mpNote()}`] : ''),
    company: (r, NAMED) => [`Meat and poultry plants (${n(r.plants)})`, `Plants under federal inspection ${NAMED}: ${n(r.plants)}, of which ${n(r.slaughter)} slaughter animals.${r.over ? ` ${n(r.over)} ${r.over === 1 ? 'is' : 'are'} over USDA’s Salmonella limit for at least one product.` : ''} ${mpNote()}`],
    lede: (r, who) => `USDA inspects ${pl(r.plants, 'meat, poultry or egg plant')} run by ${who}${r.over ? `, ${n(r.over)} of them over its Salmonella limit` : ''}. `,
    strip: (r) => [[n(r.plants), 'meat and poultry plants'], ...(r.over ? [[n(r.over), 'over the Salmonella limit']] : [])],
    top: (r) => [r.over && [71, pl(r.over, 'plant'), 'over USDA’s Salmonella limit for at least one product', 1], [32, pl(r.plants, 'plant'), 'making meat, poultry or eggs under federal inspection']],
    cover: 'meat and poultry plants', has: 'Meat, poultry and egg plants run by this legal name', none: 'Meat and poultry plants: none found under this exact legal name in the states above',
    countyHas: 'Meat, poultry and egg plants', countyNone: 'Meat and poultry plants: none under federal inspection here',
    sums: ['plants', 'slaughter', 'over'], order: (x) => (x.worst === 3 ? 0 : x.size === 'L' ? 1 : 2),
    by: { meat: ['Food, products and cars', 'Meat and poultry plants', 'meat, poultry and egg plants under federal inspection', ['fsis_mpi'], 0], meat_over: ['Food, products and cars', 'Plants over the Salmonella limit', 'plants over USDA’s Salmonella limit for at least one product', ['fsis_more'], 0] },
    mix: { meat: 'Plants inspected only by a state aren’t in it.', meat_over: 'USDA grades only some poultry plants.' },
    filters: [[1, 'Slaughter', (x) => /[MP]/.test(x.does || '')], [1, 'Over the Salmonella limit', (x) => x.worst === 3], [2, '500 workers or more', (x) => x.size === 'L'], [3, 'Poultry', (x) => /[Pp]/.test(x.does || '')], [3, 'Meat', (x) => /[Mm]/.test(x.does || '')]],
  };
  return { rail, truck, labor, health, recall, goods, trade, state, seccase, meat, bank, ban, nonprofit, raise, court };
};
