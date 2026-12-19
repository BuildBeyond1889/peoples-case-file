"""SEC: every US-listed public company, from the home collector's output (home/sec_national.py -> publish/sec).

Public companies carry far more than private ones: CIK, former names with dates, state of incorporation,
HQ, subsidiaries (Exhibit 21 / 20-F Ex 8), 5%+ owner reports (13D/13G), directors and officers as filed,
mine IDs (Exhibit 95). Later plug-ins for this same source: XBRL company facts, 10-K Item 3 "Legal
Proceedings" and 8-K events.
"""
import glob
import json
import re


def _load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)
import os

from .. import normalize as N
from .base import Ident, Name, Record, Rel, Source


JUNK = re.compile(r'^(ex|exh|exhibit)[\s.\-_]*\d|^(document|list|subsidiaries|name|names|table of contents|page \d+)$|\.htm$|^\(?as of\b', re.I)


def junk_name(n):
    t = (n or '').strip()
    return len(t) < 3 or not re.search(r'[A-Za-z]{2}', t) or bool(JUNK.search(t)) or bool(JUNK.search(N.legal_key(t)))


def has_form(n):
    toks = N.legal_key(n).replace('(', ' ').replace(')', ' ').split()
    return any(t in N.FORMS.values() for t in toks) or bool(re.search(r'\b(fund|trust|partners|capital|management|advisors|advisers|holdings|group|bank|plc|associates|investments|lp)\b', n or '', re.I))


class SEC(Source):
    name = 'sec'
    META = {
        'entities': 'Companies that currently file with the SEC and are listed on a US exchange or OTC (about 8,000)',
        'records': 'CIK, names and former names, incorporation state, HQ, Exhibit 21 subsidiaries, 13D/13G filers, insiders as filed, Exhibit 95 mine IDs',
        'jurisdictions': 'US registrants, including foreign companies listed in the US',
        'freshness': 'Weekly (home collector, Sundays)',
        'bulk': True, 'live': False,
        'restricted': "SEC blocks GitHub's servers, so this runs on Lu's PC; needs a real contact email",
        'redistribution': 'Public domain US government records',
        'completeness': 'Partial: only current filers. Exhibit 21 lists only "significant" subsidiaries, so small foreign subsidiaries are often missing',
    }

    def __init__(self, folder, limit=None, ciks=None, edgar_names=None):
        self.folder = folder
        self.edgar = edgar_names        # optional EDGAR name index: 13D/13G filer name -> CIK when unique
        self.limit = limit
        self.ciks = {str(c) for c in ciks} if ciks else None
        try:
            self.mines = _load(os.path.join(folder, 'mines.json'))
        except Exception:
            self.mines = {}
        self.mines_by_cik = {}
        for mine, rows in self.mines.items():
            for r in rows:
                self.mines_by_cik.setdefault(str(r['cik']), []).append((mine, r))

    def records(self):
        files = sorted(glob.glob(os.path.join(self.folder, 'c', '*.json')))
        if self.ciks:
            files = [f for f in files if os.path.basename(f)[:-5] in self.ciks]
        for f in files[: self.limit] if self.limit else files:
            c = _load(f)
            yield self.company(c)

    def company(self, c):
        cik = str(c['cik'])
        annual = c.get('annual') or {}
        subs_src = c.get('subs_src') or {}
        city, _, st = (c.get('hq') or '').rpartition(', ')
        rec = Record(source='sec', key=f'cik:{cik}', kind='org', name=c['name'],
                     names=[Name(x['name'], 'former', x.get('from'), x.get('to')) for x in c.get('former') or []],
                     ids=[Ident('CIK', cik, 'official', 'SEC', 'US')],
                     jurisdiction=N.jurisdiction(c.get('inc'), 'sec'),
                     state=st if st in N.US else None, city=city.title() or None,
                     country='US' if st in N.US else None,
                     url=c.get('edgar'), pulled=c.get('checked'), raw={k: v for k, v in c.items() if k not in ('subs', 'people', 'owners')},
                     facts={'tickers': c.get('tickers'), 'exchanges': c.get('exchanges'), 'industry': c.get('industry'),
                            'sic': c.get('sic'), 'latest_annual_report': annual, 'proxy': c.get('proxy'),
                            # people only as named in filings, in their corporate role; no person entities are built
                            'insiders_as_filed': [{k: p.get(k) for k in ('name', 'title', 'director', 'officer', 'owner10', 'first', 'last', 'url')}
                                                  for p in c.get('people') or []]})
        observed = subs_src.get('filed') or annual.get('filed')
        own = {N.legal_key(c['name'])} | {N.legal_key(x['name']) for x in c.get('former') or []}
        for s in c.get('subs') or []:
            if N.legal_key(s['n']) in own or junk_name(s['n']):
                continue                 # the exhibit's heading ("Subsidiaries of X", "EX-21.1", "Document"), not a subsidiary
            jur = N.jurisdiction(s.get('j'))
            sub_ids = []
            if self.edgar and N.first_token(s['n']) == N.first_token(c['name']):
                # A subsidiary that is itself an SEC filer (e.g. BlackRock Finance, Inc., the pre-2024 BlackRock, Inc.).
                # Only when its exact legal name belongs to one CIK and it carries the parent's own name: a shared generic
                # name ("Holdings LLC") with some unrelated filer is never enough.
                found = self.edgar.ciks_for(s['n'])
                if len(found) == 1 and found[0] != str(cik):
                    sub_ids = [Ident('CIK', found[0], 'cross_reference', 'SEC EDGAR filer list (unique exact name, parent name family)', 'US')]
            sub = Record(source='sec_ex21', key=f'{cik}:{N.legal_key(s["n"])}:{jur or s.get("j") or ""}', kind='org', name=s['n'], ids=sub_ids,
                         jurisdiction=jur, country=N.country_of(jur), url=subs_src.get('url'), pulled=subs_src.get('pulled'),
                         raw={'listed_by_cik': cik, 'name': s['n'], 'jurisdiction_as_listed': s.get('j')})
            rec.rels.append(Rel('subsidiary_of', sub, direction='in', observed=observed, evidence=subs_src.get('url'),
                                confidence='high', verification='as_reported',
                                note=f"Listed in {c['name']}'s {subs_src.get('exhibit') or 'Exhibit 21'} ({subs_src.get('form') or ''} filed {observed}). "
                                     'Start date unknown; listed as of the report period.'))
        for o in c.get('owners') or []:
            if not has_form(o['name']):
                # No legal form in the name: an individual 5% filer. Kept per filing, as named, never linked across companies.
                filer = Record(source='sec_13dg', key=f'{cik}:{N.legal_key(o["name"])}', kind='person', name=o['name'], url=o.get('url'),
                               raw={'subject_cik': cik, **o}, match_by_name=False,
                               facts={'label': 'individual, as named in an SEC 13D/13G filing'})
            else:
                ids = []
                cik_f, how = self.edgar.filer_cik(o['name'], o.get('url'), o.get('last') or o.get('first')) if self.edgar else (None, None)
                if cik_f:
                    ids = [Ident('CIK', cik_f, 'official' if how == 'submitter' else 'cross_reference', f'SEC EDGAR ({how})', 'US')]
                filer = Record(source='sec_13dg', key=f'{cik}:{N.legal_key(o["name"])}', kind='org', name=o['name'], url=o.get('url'),
                               same_registry=('CIK',), ids=ids, raw={'subject_cik': cik, **o})
            rec.rels.append(Rel('reported_5pct_owner', filer, start=o.get('first'), end=None, observed=o.get('last'),
                                evidence=o.get('url'), confidence='high', verification='as_reported',
                                note=f"{o.get('filings')} {o.get('form')} filing(s), first {o.get('first')}, last {o.get('last')}. "
                                     'A 13G/13D means 5%+ of a share class at filing time; check the filing for the current stake.'))
        for mine, r in self.mines_by_cik.get(cik, []):
            m = Record(source='sec_ex95', key=f'{cik}:{mine}', kind='mine', name=f'MSHA mine {mine}', ids=[Ident('MSHA_MINE', mine, 'official', 'MSHA')],
                       url=r.get('url'), match_by_name=False)
            rec.rels.append(Rel('mine_disclosed_by', m, direction='in', observed=r.get('filed'), evidence=r.get('url'),
                                confidence='high', verification='as_reported',
                                note=f"In {c['name']}'s Exhibit 95 mine-safety disclosure ({r.get('form')} filed {r.get('filed')})."))
        return rec
