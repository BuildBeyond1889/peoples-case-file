"""State business registers: where a company was formed, and that it is registered in a state where it operates.

Three registers whose open data is public domain (docs/NATIONWIDE.md, docs/DATA-SOURCES.md):
  Colorado  data.colorado.gov 4ykn-tg5h  (tagged Public Domain)
  Oregon    data.oregon.gov  tckn-sxa6   (public domain by ORS 276A.368(3); active registrations only)
  Connecticut data.ct.gov    n7gp-d28j   (tagged Public Domain; its full table has e-mails, addresses and owner surveys)

Only six facts are ever requested: number, name, type, status, register date, place of formation (Connecticut keeps the
last one in four columns: in-state or not, place, state, country; if they contradict each other the home state is unknown). Never agents,
officers, representatives or addresses, so no person's details reach this machine, the archive or the site.

Rule (the engine's, tpc-match-1.0): same legal name with its legal form (LLC is not Inc) AND the company has a mine that
is not abandoned, or a facility, in the state whose register it is; and exactly one live registration in that register
has the name. A register that disagrees with GLEIF, SEC or another register about the home state is not shown at all.
Dissolved, withdrawn and delinquent registrations are not matched: another company may have taken the name since.
"""
import csv
import gzip
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from engine import normalize as EN  # noqa: E402

REG = {
    'CO': {'title': 'Colorado Department of State: Business Entities in Colorado (current registrations; no agents or addresses requested)',
           'page': 'https://data.colorado.gov/d/4ykn-tg5h', 'api': 'https://data.colorado.gov/resource/4ykn-tg5h',
           'cols': ('entityid', 'entityname', 'entitytype', 'entitystatus', 'entityformdate', 'jurisdictonofformation'),   # sic
           'where': "entitystatus in ('Good Standing','Exists','Noncompliant')", 'count': 'count(*)', 'min': 800000,
           'licence': 'Public Domain'},
    'OR': {'title': 'Oregon Secretary of State: Active Businesses (no representatives or addresses requested)',
           'page': 'https://data.oregon.gov/d/tckn-sxa6', 'api': 'https://data.oregon.gov/resource/tckn-sxa6',
           'cols': ('registry_number', 'business_name', 'entity_type', None, 'registry_date', 'jurisdiction'),
           'where': "entity_type like 'DOMESTIC%' or entity_type like 'FOREIGN%' or entity_type='COOPERATIVE'",
           'count': 'count(distinct registry_number)', 'min': 300000, 'group': True, 'licence': 'Public domain (ORS 276A.368)'},
    'CT': {'title': 'Connecticut Secretary of the State: Business Registry (active registrations; no agents, e-mails or addresses requested)',
           'page': 'https://data.ct.gov/d/n7gp-d28j', 'api': 'https://data.ct.gov/resource/n7gp-d28j',
           'cols': ('accountnumber', 'name', 'business_type', 'status', 'date_registration', 'state_or_territory_formation'),
           'also': ('citizenship', 'formation_place', 'country_formation'),
           'where': "status='Active'", 'count': 'count(*)', 'min': 350000, 'licence': 'Public Domain'},
}


def columns(st):
    """Every column asked for, and no other."""
    return [c for c in REG[st]['cols'] + REG[st].get('also', ()) if c]


def _get(url, params, timeout):
    q = url + '?' + urllib.parse.urlencode(params)
    return urllib.request.urlopen(urllib.request.Request(q, headers={'User-Agent': 'PeoplesCaseFile'}), timeout=timeout)


def download(st, cache, max_age_days=3):
    """The register's few columns (columns()) as registry_<st>.csv.gz. Checked against the portal's own count: a cut-off file is
    refused, never used. Returns (path, source record)."""
    r = REG[st]
    p = os.path.join(cache, f'registry_{st.lower()}.csv.gz')
    if not (os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age_days * 86400):
        cols = ','.join(columns(st))
        want = int(list(json.load(_get(r['api'] + '.json', {'$select': r['count'], '$where': r['where']}, 120))[0].values())[0])
        q = {'$select': cols, '$where': r['where'], '$limit': 9000000}
        if r.get('group'):                       # one row per registration, not one per associated name
            q['$group'] = cols
        with _get(r['api'] + '.csv', q, 600) as src, open(p + '.part', 'wb') as raw, \
                gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as f:
            while b := src.read(1 << 20):
                f.write(b)
        with gzip.open(p + '.part', 'rt', encoding='utf-8', newline='') as f:
            got = len({x[0] for x in csv.reader(f)}) - 1
        if got < r['min'] or abs(got - want) > want * 0.005:
            os.remove(p + '.part')
            raise ValueError(f'{st} register: {got} registrations downloaded, the portal says {want}')
        os.replace(p + '.part', p)
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return p, {'title': r['title'], 'url': r['page'], 'file': os.path.basename(p), 'bytes': os.path.getsize(p), 'sha256': h.hexdigest(),
               'pulled': time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(p))), 'raw_published': False, 'licence': r['licence']}


def load(st, path, wanted):
    """{legal_key: [registration, ...]} for the wanted legal keys only."""
    r, out = REG[st], defaultdict(list)
    num, name, typ, status, since, home = r['cols']
    seen = set()
    with gzip.open(path, 'rt', encoding='utf-8', newline='') as f:
        for x in csv.DictReader(f):
            k = EN.legal_key(x[name])
            if k not in wanted or x[num] in seen:
                continue
            seen.add(x[num])
            d = (x[since] or '')[:10]
            out[k].append({'state': st, 'number': x[num], 'name': x[name].strip(), 'type': x[typ],
                           'status': x[status] if status else 'Active', 'since': d if re.fullmatch(r'\d{4}-\d{2}-\d{2}', d) else None,
                           'home': ct_home(x) if st == 'CT' else place(x[home]), 'url': record_url(st, x[num])})
    return out


def place(v):
    """'DE' / 'Delaware' -> 'US-DE'; 'Ireland' -> 'IE'. A code or place we can't read for certain -> None."""
    j = EN.jurisdiction(v) if (v or '').strip() else None
    return j if j and (j[:3] == 'US-' and j[3:] in EN.US or j != 'US' and j in EN.COUNTRY.values() and len(v.strip()) > 2) else None


def ct_home(x):
    """Connecticut's home state: 'Domestic' means formed there. Any two readable answers that differ -> None."""
    said = {place(x['state_or_territory_formation']), place(x['formation_place'])} - {None}
    c = place(x['country_formation'])
    if c and c[:3] != 'US-':                     # a country column naming 'Georgia' is not the US state
        said.add(c)
    if x['citizenship'] == 'Domestic':
        said.add('US-CT')
    elif x['citizenship'] != 'Foreign' or 'US-CT' in said:
        return None
    return said.pop() if len(said) == 1 else None


def record_url(st, number):
    """The official record, asking the portal only for the facts we show (its full row also has people's addresses)."""
    r = REG[st]
    return r['api'] + '.json?' + urllib.parse.urlencode({'$select': ','.join(columns(st)), r['cols'][0]: number, '$limit': 1}, safe='$,')


def keys_of(names):
    """Legal keys that carry a legal form (LLC, Inc, Co ...): a bare name is too weak to match on."""
    return {k for k in (EN.legal_key(x) for x in names if x) if k and set(k.split()) & set(EN.FORMS.values())}


def known_home(c):
    """The home state(s) GLEIF and SEC give for a page's company; 'US' without a state says nothing here."""
    js = {EN.jurisdiction((c.get('lei') or {}).get('jur'), 'country'), EN.jurisdiction((c.get('sec') or {}).get('inc'), 'sec')}
    return js - {None, 'US'}


def link(nodes, regs, corp=None, groups=None):
    """nodes: {key: {'names', 'live_states'}}; regs: {'CO': index, ...} from load; corp: corporate.link's result; groups:
    companies.join's (the pages of one joined company must agree about its home state).
    Returns ({key: [registration + why, ...]}, stats)."""
    out, stats = {}, defaultdict(int)
    for key, n in nodes.items():
        hits = []
        for st, idx in regs.items():
            if st not in n['live_states']:
                continue
            cand = {x['number']: (x, k) for k in keys_of(n['names']) for x in idx.get(k, ())}
            if len(cand) > 1:
                stats['more_than_one'] += 1
                continue
            for x, k in cand.values():
                if x['home']:
                    hits.append(dict(x, why=[f'same legal name ({k!r})', f'it has {"records" if n.get("alone") else "mines or facilities"} in {EN.US[st]}, whose register this is']))
        if not hits:
            continue
        out[key] = hits
    same = lambda key: ((groups or {}).get(key) or {}).get('members') or [key]
    drop = set()
    for key, hits in out.items():
        homes = {x['home'] for k in same(key) for x in out.get(k, ())}
        known = {j for k in same(key) for j in known_home((corp or {}).get(k) or {})}
        if len(homes | known) > 1:
            drop.add(key)
        elif known:
            stats['confirmed_by_lei_or_sec'] += 1
    stats['home_state_disagrees'] = len(drop)
    out = {k: v for k, v in out.items() if k not in drop}
    stats['pages'] = len(out)
    stats['home_state_new'] = sum(1 for k in out if not any(known_home((corp or {}).get(m) or {}) for m in same(k)))
    stats['formed_in_delaware'] = sum(1 for v in out.values() if v[0]['home'] == 'US-DE')
    return out, dict(stats)
