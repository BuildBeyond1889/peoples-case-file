"""Cross-border ownership discovery: start from a US company, follow documented control upward across borders.

Queue (store table `discovery`): one row per canonical entity, with why and how it was found, its depth from
the seed, its priority, attempts, and the last attempt / last success. Re-running only revisits an entity
when it is re-seeded with --refresh, so unchanged records aren't fetched again (the HTTP cache also applies).

Per entity, in order:
  UK (Companies House)  bulk company index + bulk PSC (free, offline) -> API profile + PSC for priority entities
                        (fresh, verifies the bulk), then which UK companies this entity itself controls (by
                        UK number or exact legal name) - recorded, not crawled further.
  GLEIF                 by LEI (parents or the stated reason not reported); without an LEI, an exact legal-name
                        search. Foreign entities: their US children (US subsidiaries) are added and crawled.
  EDGAR                 for US / unknown-jurisdiction companies: every SEC filer with the same legal name
                        (identity decided by the matcher), plus full-text mentions as leads.
Upward links (controlled by, significant control, parent, operator, reported parent) and "possibly the same"
candidates are crawled; downward links are crawled only toward US entities. Depth and API budget are limits.
"""
import json

from . import normalize as N
from .resolve import ingest
from .sources.base import Ident, Name, Record, Rel
from .sources.psc import psc_rel
from .store import now, tpc_id
from .ukindex import uk_number

US_SCHEMES = ('CIK', 'KY_SOS', 'MSHA_OPERATOR', 'MSHA_CONTROLLER', 'MSHA_MINE', 'FRS', 'TRI')
UP = ('controlled_by', 'significant_control_by', 'subsidiary_of', 'direct_parent_is', 'ultimate_parent_is',
      'operated_by', 'reported_parent', 'permit_held_by')


def is_us(e):
    j = e.get('jurisdiction') or ''
    return j.startswith('US') or e.get('country') == 'US' or any(
        i['scheme'] in US_SCHEMES or i['scheme'].startswith('REG:US') for i in e['identifiers'])


class Crawler:
    def __init__(self, store, uk=None, ch=None, gleif=None, edgar=None, max_depth=4, api_budget=150,
                 reverse_limit=25, us_children_limit=40, log=print):
        self.st, self.uk, self.ch, self.gleif, self.edgar = store, uk, ch, gleif, edgar
        self.max_depth, self.api_budget = max_depth, api_budget
        self.reverse_limit, self.us_children_limit = reverse_limit, us_children_limit
        self.log = log
        self.stats = {'processed': 0, 'new_entities': 0, 'new_relationships': 0, 'api_calls': 0, 'foreign_entities': set(), 'us_entities': set()}

    # ---------- queue ----------
    def enqueue(self, n, reason, found_via, depth, priority=50, via_rel=None, refresh=False):
        n = self.st.canonical(n)
        e = self.st.light(n)
        ids = self.st.ids_of(n)
        first = ids[0] if ids else {}
        cur = self.st.db.execute('SELECT status, priority FROM discovery WHERE entity=?', (n,)).fetchone()
        if cur:
            if refresh or (cur['status'] == 'done' and False):
                self.st.db.execute("UPDATE discovery SET status='queued', depth=MIN(depth, ?), priority=MIN(priority, ?) WHERE entity=?", (depth, priority, n))
            elif priority < cur['priority']:
                self.st.db.execute('UPDATE discovery SET priority=?, depth=MIN(depth, ?) WHERE entity=?', (priority, depth, n))
            return
        self.st.db.execute('INSERT INTO discovery (entity, scheme, value, jurisdiction, found_via, found_on, reason, via_rel, depth, status, pending, priority) '
                           'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (n, first.get('scheme'), first.get('value'), e.get('jurisdiction'), found_via, now(), reason, via_rel, depth, 'queued',
                            json.dumps(['uk', 'gleif', 'edgar']), priority))

    def run(self, limit=200):
        for _ in range(limit):
            row = self.st.db.execute("SELECT * FROM discovery WHERE status IN ('queued','retry') ORDER BY priority, depth, id LIMIT 1").fetchone()
            if not row:
                break
            self.st.db.execute('UPDATE discovery SET attempts=attempts+1, last_attempt=? WHERE id=?', (now(), row['id']))
            try:
                note = self.process(dict(row))
                self.st.db.execute("UPDATE discovery SET status='done', last_success=?, pending='[]', note=? WHERE id=?", (now(), note, row['id']))
            except PermissionError as e:
                self.st.db.execute("UPDATE discovery SET status='failed', note=? WHERE id=?", (str(e), row['id']))
                raise
            except Exception as e:
                status = 'retry' if row['attempts'] < 2 else 'failed'
                self.st.db.execute('UPDATE discovery SET status=?, note=? WHERE id=?', (status, repr(e)[:300], row['id']))
                self.log(f'  ! {tpc_id(row["entity"])}: {e!r}')
            self.st.commit()
            self.stats['processed'] += 1
        return self.stats

    # ---------- per entity ----------
    def _ingest(self, rec):
        before = self.st.db.execute('SELECT COUNT(*) FROM entity').fetchone()[0]
        rb = self.st.db.execute('SELECT COUNT(*) FROM relationship').fetchone()[0]
        n = ingest(self.st, rec)
        self.stats['new_entities'] += self.st.db.execute('SELECT COUNT(*) FROM entity').fetchone()[0] - before
        self.stats['new_relationships'] += self.st.db.execute('SELECT COUNT(*) FROM relationship').fetchone()[0] - rb
        return n

    def process(self, item):
        n, depth = self.st.canonical(item['entity']), item['depth']
        e = self.st.entity(n)
        us = is_us(e)
        (self.stats['us_entities'] if us else self.stats['foreign_entities']).add(n)
        notes = []
        # Reached by going DOWN from a company (its US subsidiaries, mines): record and look up, but don't climb back up
        # from it, or one mine's other operators pull in every sibling company in the coalfield.
        down = (item.get('reason') or '').startswith('US entity under')
        if e['kind'] != 'org':
            if e['kind'] in ('mine', 'facility') and not down:
                self._follow(n, depth, us=True)
            return 'not a company'
        uk_nums = [i['value'] for i in e['identifiers'] if i['scheme'] == 'UK_CH']
        if self.uk is not None:
            if not uk_nums and (e.get('country') in ('GB', None) or (e.get('jurisdiction') or '') == 'GB'):
                for a in {a['name'] for a in e['aliases']}:
                    found = self.uk.by_name(a)
                    if len(found) == 1 and (e.get('jurisdiction') in (None, 'GB')):
                        uk_nums.append(found[0]); notes.append(f'UK index: exact name -> {found[0]}')
            for num in uk_nums:
                self._uk_bulk(n, num, depth)
            self._uk_reverse(n, e, depth)
            self.st.set_coverage(n, 'uk_ch_bulk', 'found' if uk_nums else 'searched_none')
        if self.ch is not None and uk_nums and self.ch.calls < self.api_budget:
            for num in uk_nums:
                self._uk_api(n, num)
            self.st.set_coverage(n, 'uk_ch', 'found')
        if self.gleif is not None:
            self._gleif(n, depth)
        if self.edgar is not None and (us or not e.get('jurisdiction')):
            self._edgar(n)
        if not down:
            self._follow(n, depth, us)
        return '; '.join(notes) or None

    def _follow(self, n, depth, us):
        if depth >= self.max_depth:
            return
        for r in self.st.rels(n, 'out'):
            if r['type'] in UP:
                o = self.st.light(r['object'])
                pr = 10 if is_us({**o, 'identifiers': o['identifiers'], 'country': o.get('country')}) else 20
                self.enqueue(r['object'], f"{r['type']} of {self.st.light(n)['name']}", r['source'], depth + 1, pr, r['id'])
        for r in self.st.rels(n, 'in'):
            if r['type'] in ('subsidiary_of', 'direct_parent_is', 'significant_control_by', 'controlled_by'):
                s = self.st.entity(r['subject'])
                if is_us(s):
                    self.enqueue(r['subject'], f"US entity under {self.st.light(n)['name']}", r['source'], depth + 1, 15, r['id'])
        for c in self.st.candidates_of(n):
            if c['class'] in ('probable',):
                self.enqueue(c['other'], f"possibly the same company as {self.st.light(n)['name']} (not merged)", 'candidate', depth, 25)

    def _uk_bulk(self, n, num, depth):
        num = uk_number(num)
        co = self.uk.company(num)
        ents, ind = self.uk.controllers(num)
        url = f'https://find-and-update.company-information.service.gov.uk/company/{num}'
        rec = Record(source='uk_bulk', key=f'UK_CH:{num}', kind='org', name=(co or {}).get('name') or self.st.light(n)['name'],
                     ids=[Ident('UK_CH', num, 'official', 'Companies House', 'GB')], jurisdiction='GB', country='GB', url=url,
                     names=[Name(p['name'], 'former', None, p.get('changed')) for p in json.loads((co or {}).get('previous') or '[]')],
                     status=(co or {}).get('status'), raw=co,
                     facts={'uk_bulk_company': {k: (co or {}).get(k) for k in ('category', 'status', 'incorporated', 'dissolved', 'sic', 'country_of_origin', 'last_seen')} if co else None,
                            'uk_bulk_individual_pscs': ({'active': ind['active'], 'ceased': ind['ceased'], 'control': json.loads(ind['natures'])} if ind else None)})
        for p in ents:
            if p['statement'] and not p['name']:
                rec.facts.setdefault('uk_bulk_psc_statements', []).append(p['statement'])
                continue
            ident = {'registration_number': p['reg_number'], 'place_registered': p['place_registered'], 'country_registered': p['country_registered'],
                     'legal_form': p['legal_form'], 'legal_authority': p['legal_authority']}
            rel, _ = psc_rel(num, p['kind'], p['name'], ident, json.loads(p['natures'] or '[]'), p['notified_on'], p['ceased_on'],
                             url + '/persons-with-significant-control', 'uk_bulk', f"bulk snapshot {p['last_seen']}")
            if rel:
                rec.rels.append(rel)
        self._ingest(rec)

    def _uk_api(self, n, num):
        rec = self.ch.company(num)
        if not rec:
            return
        self._ingest(rec)
        self.stats['api_calls'] = self.ch.calls
        # Cross-check the API against the bulk snapshot for this company.
        if self.uk is not None:
            bulk, _ = self.uk.controllers(num)
            b = {(N.legal_key(p['name'] or ''), p['notified_on'], p['ceased_on']) for p in bulk if p['name']}
            a = {(N.legal_key(r.other.name or ''), r.start, r.end) for r in rec.rels}
            if a != b:
                self.st.set_fact(n, 'uk_ch', 'api_vs_bulk_psc_difference',
                                 {'only_in_api': sorted(map(list, a - b)), 'only_in_bulk': sorted(map(list, b - a))}, now()[:10])

    def _uk_reverse(self, n, e, depth):
        """UK companies where this entity is itself a registered corporate PSC: recorded, crawled only if US-linked."""
        rows = []
        for i in e['identifiers']:
            if i['scheme'] == 'UK_CH':
                rows += self.uk.controlled_by(reg_number=i['value'])
        for a in {a['name'] for a in e['aliases'] if a['kind'] in ('legal', 'former', 'as_listed')}:
            for r in self.uk.controlled_by(name=a):
                if r not in rows:
                    rows.append(r)
        if not rows:
            return
        self.st.set_fact(n, 'uk_bulk', 'uk_companies_controlled_count', len({r['company'] for r in rows}), now()[:10])
        for r in rows[: self.reverse_limit]:
            co = self.uk.company(r['company'])
            url = f"https://find-and-update.company-information.service.gov.uk/company/{r['company']}"
            ident = {'registration_number': r['reg_number'], 'place_registered': r['place_registered'], 'country_registered': r['country_registered']}
            rel, _ = psc_rel(r['company'], r['kind'], r['name'], ident, json.loads(r['natures'] or '[]'), r['notified_on'], r['ceased_on'],
                             url + '/persons-with-significant-control', 'uk_bulk', f"bulk snapshot {r['last_seen']}")
            sub = Record(source='uk_bulk', key=f"UK_CH:{r['company']}", kind='org', name=(co or {}).get('name') or f"UK company {r['company']}",
                         ids=[Ident('UK_CH', r['company'], 'official', 'Companies House', 'GB')], jurisdiction='GB', country='GB', url=url,
                         status=(co or {}).get('status'), rels=[rel] if rel else [])
            self._ingest(sub)

    def _gleif(self, n, depth):
        e = self.st.entity(n)
        leis = [i['value'] for i in e['identifiers'] if i['scheme'] == 'LEI']
        if not leis:
            legal = {a['legal'] for a in e['aliases']}
            try:
                for r in self.gleif.search(e['name']):
                    if N.legal_key(r.name) in legal:
                        rj, ej = r.jurisdiction, e.get('jurisdiction')
                        if rj and ej and N.country_of(rj) != N.country_of(ej):
                            continue
                        leis.append(r.ids[0].value)
            except Exception as ex:
                self.st.set_coverage(n, 'gleif', 'unavailable', repr(ex)[:120]); return
        for lei in leis[:3]:
            rec = self.gleif.by_lei(lei)
            if rec:
                self._ingest(rec)
                if not is_us({'jurisdiction': rec.jurisdiction, 'country': rec.country, 'identifiers': []}):
                    kids, total = self.gleif.children(lei)
                    us_kids = [k for k in kids if (k.country == 'US' or (k.jurisdiction or '').startswith('US'))]
                    if total:
                        self.st.set_fact(self.st.canonical(n), 'gleif', 'direct_children', {'total': total, 'us_in_first_page': len(us_kids)}, now()[:10])
                    for k in us_kids[: self.us_children_limit]:
                        k.rels.append(Rel('direct_parent_is', self.gleif._light({'lei': lei, 'legal_name': rec.name}), confidence='high',
                                          verification='as_reported', evidence=k.url, note='GLEIF direct accounting-consolidation parent'))
                        m = self._ingest(k)
                        self.enqueue(m, f'US subsidiary (GLEIF) of {rec.name}', 'gleif', depth + 1, 15)
        self.st.set_coverage(self.st.canonical(n), 'gleif', 'found' if leis else 'searched_none')

    def _edgar(self, n):
        e = self.st.entity(n)
        ciks = set()
        for a in {a['name'] for a in e['aliases']}:
            ciks.update(self.edgar.ciks_for(a))
        for cik in sorted(ciks)[:5]:
            rec = self.edgar.record(cik)
            if rec:
                self._ingest(rec)
        try:
            total, hits = self.edgar.mentions(e['name'])
            self.st.set_fact(self.st.canonical(n), 'edgar', 'fulltext_mentions', {'total': total, 'sample': hits[:15],
                             'note': 'Filings that mention this exact name. Leads, not identity matches.'}, now()[:10])
        except Exception:
            pass
        self.st.set_coverage(self.st.canonical(n), 'edgar', 'found' if ciks else 'searched_none')
