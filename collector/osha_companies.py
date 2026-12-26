"""Pages and search entries for employers that no other page here covers, from the Labor Department's records (OSHA
inspections, wage and hour cases), Medicare's (nursing homes a company owns, runs or deals with), the Nuclear Regulatory
Commission's (plants, enforcement actions), and the other sections listed in sections.py (nat/wp/, nat/ws/).

Those files give employers no company ID, only a name. So a page is one exact legal name (legal form kept), and says that the same
name in two states can be two companies. Records already on another company's page (families.osha_link) are not repeated;
what is left under the same name gets a page here and a "same name, not joined" link both ways. Names without a legal form,
governments and anything that could be an individual's get none (epa_companies.legal, the rule the EPA name pages use).

  <nat>/wp/<bundle>.json   {'cols': {'osha': [...], 'wage': [...], and the other sections}, 'pages': {key: page}}
  <nat>/ws/<bucket>.json   {'con': [[id, name, inspections, with violations, 'KY OH', wage cases, back wages, nursing homes, nuclear records, wells, power plants, pipeline records, letters (HAS), then one count per section in sections.LATER], ...]}: every name with a word that starts so
  <nat>/ws/index.json      {'con': how many names}, so the browser opens only the smallest list that can answer a search
"""
import hashlib
import json
import os
import re
import shutil
from collections import Counter, defaultdict

import epa_companies as EC
import epa_owners
from sections import LATER, SECT

ROWS_MAX = 500          # the longest list on one page: the page's filters only see what is listed
# The kinds of record a page has, one letter each, so a search can be narrowed to one kind (site/nat.js: HAS).
HAS = {**{k: v[1] for k, v in SECT.items()}, 'facilities': 'T', 'epa_sites': 'E', 'epa_cases': 'C', 'coal': 'K', 'land': 'K'}


def has(d):
    """'MOW': mines, inspections and wage cases. Also A (federal contracts and grants) and B (PAC or lobbying)."""
    m = d.get('money') or {}
    out = {v for k, v in HAS.items() if d.get(k)} | ({'M'} if d.get('kind') in ('controller', 'operator') else set())
    return ''.join(sorted(out | ({'A'} if m.get('usas') else set()) | ({'B'} if m.get('fec') or m.get('lda') else set())))


def gather(osha=(), wage=(), **more):
    """Each section of SECT: [(legal key, name without a store number, row), ...]. -> {page key: {'legal', 'name', 'names', 'states', and the rows of each section}}"""
    by = defaultdict(list)
    for t, rows in dict(more, osha=osha, wage=wage).items():
        for k, nm, r in rows:
            by[k].append((nm, r, t))
    ids = Counter(EC.key_of(k) for k in by)
    out = {}
    for k in sorted(by):
        n = Counter(nm for nm, _, _ in by[k])
        ok = [x for x in n if epa_owners.company_name(x) == x and EC.legal(x, ()) == k]      # a name the publication check accepts
        if not ok:
            continue
        name = min(ok, key=lambda x: (-n[x], x))
        also = {' '.join(words(x)): x for x in sorted(ok, reverse=True)}          # a comma more or less is not another spelling
        also.pop(' '.join(words(name)))
        i = EC.key_of(k)[2:]
        if ids['e-' + i] > 1:                              # two legal names that would share an address
            i += '-' + hashlib.sha256(k.encode()).hexdigest()[:6]
        out['w-' + i] = {'legal': k, 'name': name, 'names': sorted(also.values())[:20], 'states': {s for _, r, _ in by[k] for s in states_of(r)},
                         **{t: [r for _, r, x in by[k] if x == t] for t in SECT}}
    return out


def states_of(r):
    """Where a record is; or, for one that gives no place, the states its operator is in (pipelines)."""
    return (r['state'] or r.get('states') or '').split()


def words(name):
    """The words of a name as the search compares them. site/nat.js does the same: "J. F. O'Shea & Co" -> jf, oshea, co."""
    out, run = [], ''
    for w in re.sub(r'[^a-z0-9]+', ' ', re.sub(r"[.'’]", '', name.lower())).split() + ['']:
        if len(w) == 1 and w.isalpha():
            run += w
            continue
        if run:
            out.append(run)
            run = ''
        if w:
            out.append(w)
    return out


def starts(name):
    """The first three letters of each word, without the legal form unless there is nothing else."""
    w = words(name)
    return {x[:3] for x in ([x for x in w if x not in EC.FORMS] or w)}


def save(nat, pages, cols):
    """Write the page bundles and the search lists. pages: {key: finished page}."""
    for d in ('wp', 'ws'):
        shutil.rmtree(os.path.join(nat, d), ignore_errors=True)
    if not pages:
        return
    by, find = defaultdict(dict), defaultdict(list)
    for k in sorted(pages):
        d = pages[k]
        by[EC.bundle(k)][k] = d
        o, w = d.get('osha') or {}, d.get('wage') or {}
        row = [k[2:], d['name'], o.get('total', 0), o.get('cited', 0), ' '.join(d['totals']['states']), w.get('total', 0), w.get('back', 0), (d.get('care') or {}).get('total', 0), (d.get('nuke') or {}).get('total', 0), (d.get('well') or {}).get('wells', 0) + (d.get('well') or {}).get('first', 0), (d.get('plant') or {}).get('total', 0), (d.get('pipe') or {}).get('total', 0), has(d), *((d.get(t) or {}).get('total', 0) for t in LATER)]
        for s in sorted(starts(d['name'])):
            find[s].append(row)
    box = defaultdict(dict)
    for s in sorted(find):
        box[EC.bundle(s)][s] = find[s]
    out = {'wp': {str(i): {'cols': cols, 'pages': v} for i, v in by.items()},
           'ws': dict({str(i): v for i, v in box.items()}, index={s: len(v) for s, v in sorted(find.items())})}
    for d, files in out.items():
        os.makedirs(os.path.join(nat, d))
        for i, v in files.items():
            with open(os.path.join(nat, d, i + '.json'), 'w', encoding='utf-8') as f:
                json.dump(v, f, separators=(',', ':'), ensure_ascii=False)


def mark(nat, sub, sect, cols, page_of, keys):
    """Give each county's inspection (or wage case, nursing home, nuclear plant, power plant, pipeline accident or oil and gas operator) list the page of every employer it names: 'pages': {name: page key}."""
    n, d, i = 0, os.path.join(nat, sub), cols.index('name') if 'name' in cols else None
    j = cols.index('names') if i is None else None       # a list of [name, state it is registered in] in each row: its page is under 'NAME|ST'
    with open(os.path.join(nat, 'counties.json'), encoding='utf-8') as fh:
        st = {r[0]: r[2] for r in json.load(fh)['rows']}
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        with open(p, encoding='utf-8') as fh:
            c = json.load(fh)
        if j is not None:
            c['pages'] = {f'{x}|{s}': k for x, s in sorted({tuple(o) for r in c[sect] for o in r[j]}) for k in [page_of(x, s)] if k in keys}
            n += len(c['pages'])
            with open(p, 'w', encoding='utf-8') as fh:
                json.dump(c, fh, separators=(',', ':'), ensure_ascii=False)
            continue
        found = {r[i] for r in c[sect] if r[i]} | ({o[0] for r in c[sect] for o in r[cols.index('owners')]} if 'owners' in cols else set()) | ({r[cols.index('parent')] for r in c[sect] if r[cols.index('parent')]} if 'parent' in cols else set())
        c['pages'] = {x: k for x in sorted(found) for k in [page_of(x, st[c['fips']])] if k in keys}
        n += len(c['pages'])
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(c, fh, separators=(',', ':'), ensure_ascii=False)
    return n
