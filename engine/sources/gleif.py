"""GLEIF: every legal entity with an LEI worldwide, with direct and ultimate parents or the stated reason none is reported.

Two inputs: the site build's parents.json (GLEIF lookups already done for MSHA names), and the live API
(cached in the store). GLEIF also gives each entity's local registry number (registeredAs at registeredAt),
which bridges to state and national registries - e.g. a UK company number for Companies House.
A reporting exception ("parent kept private") is stored as a fact, never as proof of concealment.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import normalize as N
from .base import Ident, Name, Record, Rel, Source

API = 'https://api.gleif.org/api/v1/'
# GLEIF Registration Authority codes we can turn into our own identifier schemes.
RA = {'RA000585': ('UK_CH', 'GB'), 'RA000586': ('UK_CH', 'GB'), 'RA000587': ('UK_CH', 'GB')}


class GLEIF(Source):
    name = 'gleif'
    META = {
        'entities': 'About 2.9 million legal entities worldwide that hold an LEI',
        'records': 'LEI, legal name, other names, legal address, jurisdiction, status, direct and ultimate parent or the reason not reported, local registry number',
        'jurisdictions': 'Worldwide',
        'freshness': 'Live API; golden copy published 3 times a day',
        'bulk': True, 'live': True,
        'restricted': 'None (open API, no key)',
        'redistribution': 'CC0: free to republish',
        'completeness': 'Partial: only entities that registered an LEI (mostly companies that trade financial instruments); '
                        'small private companies and many foreign subsidiaries have none',
    }

    def __init__(self, store=None, parents_json=None, max_age_days=30, pause=0.4):
        self.store, self.parents = store, parents_json or {}
        self.max_age, self.pause = max_age_days, pause

    # ---------- bulk: previous site lookups ----------
    def records(self):
        for asked, entry in (self.parents.get('by_name') or {}).items():
            for g in entry.get('gleif') or []:
                rec = Record(source='gleif', key=f"LEI:{g['lei']}", kind='org', name=g['legal_name'],
                             ids=[Ident('LEI', g['lei'], 'official', 'GLEIF')],
                             country=N.jurisdiction(g.get('country'), 'country'),
                             region=g.get('region') if (g.get('region') or '').startswith('US-') else None,
                             status=g.get('status'), url=g.get('url'), pulled=entry.get('checked'), raw=g,
                             facts={'lei_status': g.get('status'), 'lei_registered': g.get('registered_at'),
                                    'legal_address_region': g.get('region'), 'hq_country': g.get('hq_country')})
                for rel in ('direct', 'ultimate'):
                    exc = g.get(f'{rel}_exception')
                    if exc:
                        rec.facts[f'{rel}_parent_not_reported'] = exc
                    par = g.get(f'{rel}_parent')
                    if par and par.get('lei'):
                        rec.rels.append(Rel(f'{rel}_parent_is', self._light(par), evidence=g.get('url'), confidence='high',
                                            verification='as_reported', observed=entry.get('checked'),
                                            note=f'GLEIF {rel} accounting-consolidation parent, as reported by the entity'))
                yield rec

    def _light(self, p):
        return Record(source='gleif', key=f"LEI:{p['lei']}", kind='org', name=p.get('legal_name') or p.get('name') or p['lei'],
                      ids=[Ident('LEI', p['lei'], 'official', 'GLEIF')], country=N.jurisdiction(p.get('country'), 'country'),
                      url=f"https://search.gleif.org/#/record/{p['lei']}", raw=p)

    # ---------- live ----------
    def _get(self, path, params=None):
        url = API + path + ('?' + urllib.parse.urlencode(params) if params else '')
        if self.store:
            hit = self.store.cache_get(url, self.max_age)
            if hit:
                return json.loads(hit[1]) if hit[0] == 200 else None
        req = urllib.request.Request(url, headers={'Accept': 'application/vnd.api+json', 'User-Agent': 'PeoplesCase engine'})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = r.read()
                time.sleep(self.pause)
                if self.store:
                    self.store.cache_put(url, 200, body)
                return json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    if self.store:
                        self.store.cache_put(url, 404, b'')
                    return None
                if e.code in (429, 500, 502, 503):
                    time.sleep(10 * (attempt + 1)); continue
                raise
        raise RuntimeError('GLEIF unreachable')

    def from_api(self, d):
        a = d['attributes']
        ent = a['entity']
        lei = a['lei']
        la = ent.get('legalAddress') or {}
        jur = N.jurisdiction(ent.get('jurisdiction'), 'country')
        reg = a.get('registration') or {}
        ra = ent.get('registeredAt') or {}
        ids = [Ident('LEI', lei, 'official', 'GLEIF')]
        if ent.get('registeredAs') and ra.get('id') in RA:
            scheme, j = RA[ra['id']]
            num = ent['registeredAs'].strip().upper()
            if scheme == 'UK_CH' and num.isdigit():
                num = num.zfill(8)
            ids.append(Ident(scheme, num, 'cross_reference', f"GLEIF ({ra['id']})", j))
        names = [Name(o['name'], 'trade' if o.get('type') == 'TRADING_OR_OPERATING_NAME' else 'former')
                 for o in ent.get('otherNames') or [] if o.get('name')]
        return Record(source='gleif', key=f'LEI:{lei}', kind='org', name=ent['legalName']['name'], names=names, ids=ids,
                      jurisdiction=jur, country=N.jurisdiction(la.get('country'), 'country'), region=la.get('region'), city=(la.get('city') or '').title() or None,
                      status=ent.get('status'), url=f'https://search.gleif.org/#/record/{lei}', pulled=reg.get('lastUpdateDate', '')[:10],
                      raw=a, facts={'lei_status': ent.get('status'), 'registration_status': reg.get('status'),
                                    'registered_as': ent.get('registeredAs'), 'registered_at': ra.get('id'),
                                    'legal_form': (ent.get('legalForm') or {}).get('id')})

    def by_lei(self, lei, with_parents=True):
        d = self._get(f'lei-records/{lei}')
        if not d:
            return None
        rec = self.from_api(d['data'])
        if with_parents:
            for rel in ('direct', 'ultimate'):
                p = self._get(f'lei-records/{lei}/{rel}-parent')
                if p and p.get('data'):
                    rec.rels.append(Rel(f'{rel}_parent_is', self.from_api(p['data']), evidence=rec.url, confidence='high',
                                        verification='as_reported', observed=rec.pulled,
                                        note=f'GLEIF {rel} accounting-consolidation parent, as reported by the entity'))
                else:
                    x = self._get(f'lei-records/{lei}/{rel}-parent-reporting-exception')
                    if x and x.get('data'):
                        rec.facts[f'{rel}_parent_not_reported'] = {'code': x['data']['attributes'].get('reason'),
                                                                   'category': x['data']['attributes'].get('category')}
        return rec

    def search(self, name, size=15):
        d = self._get('lei-records', {'filter[fulltext]': name, 'page[size]': size})
        return [self.from_api(x) for x in (d or {}).get('data', [])]

    def children(self, lei, size=200, page=1):
        d = self._get(f'lei-records/{lei}/direct-children', {'page[size]': size, 'page[number]': page})
        if not d:
            return [], 0
        return [self.from_api(x) for x in d.get('data', [])], d.get('meta', {}).get('pagination', {}).get('total', 0)
