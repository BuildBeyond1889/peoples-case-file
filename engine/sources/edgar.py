"""EDGAR beyond listed companies: every SEC filer name, any filer's submissions, and full-text search.

- cik-lookup-data.txt: every name that ever filed with the SEC (~1M), including private companies that filed
  a Form D (private securities offering), funds, and individuals. Used only for company-looking names
  (a legal form like Inc/LLC/LP in the name), so people who file insider reports are never matched by name.
- submissions JSON: a filer's state of incorporation, business address state, former names, filings.
- Full-text search (2001+): filings that *mention* a name. A mention is a lead, never an identity match.
Runs on Lu's PC (SEC blocks GitHub). Needs the contact email in private/settings.ini (never printed).
"""
import json
import os
import sqlite3
import time
import urllib.parse
import urllib.request

from .. import normalize as N
from .base import Ident, Name, Record, Source

LOOKUP = 'https://www.sec.gov/Archives/edgar/cik-lookup-data.txt'


class EDGAR(Source):
    name = 'edgar'
    META = {
        'entities': 'Every SEC filer name since 1990s: listed companies, private companies that filed (e.g. Form D), funds',
        'records': 'CIK, filer names, state of incorporation, business address state, former names, filing list; full-text mentions',
        'jurisdictions': 'US filers (and foreign filers in the US)',
        'freshness': 'Name list: refreshed weekly; submissions and full text: live',
        'bulk': True, 'live': True,
        'restricted': 'SEC fair access: 10 requests/second, declared User-Agent with contact email; blocks cloud servers',
        'redistribution': 'Public domain US government records',
        'completeness': 'Partial: only companies that filed something with the SEC',
    }

    def __init__(self, store, folder, contact_email, pause=0.15):
        self.store, self.folder, self.pause = store, folder, pause
        self.ua = f'PeoplesCase research {contact_email}'
        os.makedirs(folder, exist_ok=True)
        self.idx = sqlite3.connect(os.path.join(folder, 'edgar_names.sqlite'))
        self.idx.execute('CREATE TABLE IF NOT EXISTS name (cik TEXT, name TEXT, legal TEXT)')
        self.idx.execute('CREATE INDEX IF NOT EXISTS name_legal ON name(legal)')
        self.idx.execute('CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)')

    def _get(self, url, max_age=7, raw=False):
        hit = self.store.cache_get(url, max_age) if self.store else None
        if hit:
            return hit[1] if raw else json.loads(hit[1])
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': self.ua, 'Accept-Encoding': 'identity'}), timeout=120) as r:
                    body = r.read()
                time.sleep(self.pause)
                if self.store:
                    self.store.cache_put(url, 200, body)
                return body if raw else json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                time.sleep(5 * (attempt + 1))
        return None

    def build_names(self, max_age_days=7, log=print):
        last = self.idx.execute("SELECT v FROM meta WHERE k='built'").fetchone()
        import datetime as dt
        if last and (dt.date.today() - dt.date.fromisoformat(last[0])).days < max_age_days:
            return
        req = urllib.request.Request(LOOKUP, headers={'User-Agent': self.ua})
        rows = []
        with urllib.request.urlopen(req, timeout=300) as r:
            for line in r:
                s = line.decode('latin-1').rstrip('\n')
                if s.count(':') < 2:
                    continue
                name, cik = s[:-1].rsplit(':', 1)
                rows.append((str(int(cik)), name, N.legal_key(name)))
        with self.idx:
            self.idx.execute('DELETE FROM name')
            self.idx.executemany('INSERT INTO name VALUES (?,?,?)', rows)
            self.idx.execute("INSERT OR REPLACE INTO meta VALUES ('built', ?)", (dt.date.today().isoformat(),))
        log(f'EDGAR names: {len(rows)}')

    def ciks_for(self, name):
        legal = N.legal_key(name)
        toks = legal.replace('(', ' ').replace(')', ' ').split()
        if not any(t in N.FORMS.values() for t in toks):
            return []                                   # no legal form: could be a person; don't match by name
        return sorted({r[0] for r in self.idx.execute('SELECT cik FROM name WHERE legal=?', (legal,))})

    def submissions(self, cik):
        return self._get(f'https://data.sec.gov/submissions/CIK{int(cik):010d}.json', max_age=7)

    def record(self, cik):
        s = self.submissions(cik)
        if not s:
            return None
        biz = (s.get('addresses') or {}).get('business') or {}
        recent = (s.get('filings') or {}).get('recent') or {}
        forms = list(zip(recent.get('form', []), recent.get('filingDate', []), recent.get('accessionNumber', [])))
        st = biz.get('stateOrCountry')
        return Record(source='edgar', key=f'cik:{int(cik)}', kind='org', name=s.get('name'),
                      names=[Name(f['name'], 'former', (f.get('from') or '')[:10] or None, (f.get('to') or '')[:10] or None) for f in s.get('formerNames') or []],
                      ids=[Ident('CIK', str(int(cik)), 'official', 'SEC', 'US')],
                      jurisdiction=N.jurisdiction(s.get('stateOfIncorporation'), 'sec'),
                      state=st if st in N.US else None, city=(biz.get('city') or '').title() or None,
                      country='US' if st in N.US else None,
                      url=f'https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={int(cik)}',
                      raw={k: s.get(k) for k in ('cik', 'entityType', 'sic', 'sicDescription', 'name', 'tickers', 'exchanges', 'stateOfIncorporation', 'category')},
                      facts={'edgar_entity_type': s.get('entityType'), 'edgar_sic': s.get('sicDescription'),
                             'edgar_forms': sorted({f[0] for f in forms}), 'edgar_first_filing': min((f[1] for f in forms), default=None),
                             'edgar_last_filing': max((f[1] for f in forms), default=None),
                             'edgar_form_d': [{'date': f[1], 'accession': f[2]} for f in forms if f[0] in ('D', 'D/A')][:10]})

    def filer_cik(self, name, url=None, date=None):
        """Which SEC filer a 13D/13G 'filed by' name is. Returns (cik, how) or (None, why).
        1. submitter: the accession number starts with the submitting filer's CIK; used when that CIK carries this name.
        2. unique name: only one CIK has ever used this exact legal name.
        3. name on date: several CIKs used the name (e.g. after a restructuring); the one holding it on the filing date.
        4. files 13D/13G: of the CIKs still tied, the only one that files beneficial-ownership reports.
        Anything still ambiguous gets no CIK (left as named)."""
        cands = self.ciks_for(name)
        if not cands:
            return None, 'no exact filer name'
        legal = N.legal_key(name)
        sub = _submitter(url)
        if sub and (sub in cands or legal in {r[0] for r in self.idx.execute('SELECT legal FROM name WHERE cik=?', (sub,))}):
            return sub, 'submitter'
        if len(cands) == 1:
            return cands[0], 'unique exact name'
        if len(cands) > 6:
            return None, 'ambiguous name'
        subs = {}
        for c in cands:
            try:
                subs[c] = self.submissions(c) or {}
            except Exception:
                return None, 'ambiguous name (lookup failed)'
        if date:
            on = [c for c in cands if _name_on(subs[c], legal, date[:10])]
            if len(on) == 1:
                return on[0], 'name held on filing date'
            if on:
                cands = on
        files = [c for c in cands if any(f.startswith(('SC 13', 'SCHEDULE 13')) for f in ((subs[c].get('filings') or {}).get('recent') or {}).get('form', []))]
        if len(files) == 1:
            return files[0], 'only same-name filer of 13D/13G reports'
        return None, 'ambiguous name'

    def mentions(self, name, limit=40):
        """Filings that mention the exact name (EDGAR full-text search, 2001+). Leads only."""
        q = urllib.parse.urlencode({'q': f'"{name}"'})
        d = self._get(f'https://efts.sec.gov/LATEST/search-index?{q}', max_age=14)
        out = []
        for h in ((d or {}).get('hits') or {}).get('hits', [])[:limit]:
            s = h.get('_source') or {}
            adsh, _, fname = (h.get('_id') or '').partition(':')
            cik = (s.get('ciks') or [''])[0]
            out.append({'filer': (s.get('display_names') or [''])[0], 'form': s.get('form') or s.get('root_form'), 'filed': s.get('file_date'),
                        'url': f"https://www.sec.gov/Archives/edgar/data/{int(cik) if cik else ''}/{adsh.replace('-', '')}/{fname}" if cik else None})
        total = ((d or {}).get('hits') or {}).get('total', {}).get('value', 0)
        return total, out


def _submitter(url):
    """CIK of whoever submitted an EDGAR filing: the first 10 digits of its accession number."""
    import re
    m = re.search(r'/(\d{10})(\d{2})(\d{6})/', url or '') or re.search(r'(\d{10})-\d{2}-\d{6}', url or '')
    return str(int(m.group(1))) if m else None


def _name_on(sub, legal, date):
    """Did this filer carry the name (legal key) on the date? Current name counts from its last former name's end."""
    former = sub.get('formerNames') or []
    for f in former:
        if N.legal_key(f.get('name')) == legal and (f.get('from') or '')[:10] <= date <= ((f.get('to') or '')[:10] or '9999'):
            return True
    if N.legal_key(sub.get('name')) == legal:
        since = max(((f.get('to') or '')[:10] for f in former), default='')
        return date >= since
    return False
