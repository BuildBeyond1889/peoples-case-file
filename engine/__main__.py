"""TPC corporate identity engine - command line.

    python -m engine build [--sec-limit N]       ingest SEC + GLEIF + MSHA + EPA + KY registry into the identity store
    python -m engine search "Javelin Global"     ranked candidates with reasons
    python -m engine show TPC-00000042           profile, identifiers, matches, relationships, coverage
    python -m engine when TPC-00000042 2015-06-01  relationships in effect on a date
    python -m engine discover TPC-00000042       live GLEIF (+ Companies House if a key is set) for one entity
    python -m engine confirm TPC-A TPC-B "why"   a person merges two entities (reversible)
    python -m engine unmerge TPC-B "why"
    python -m engine ingest msha-national|echo|epa-cases|frs-affiliations [--limit N]   load one national bulk source into the existing store
    python -m engine state-import [CO NY OR CT TX]   download (paged, resumable) and index free state business registries
    python -m engine audit [--repro]            integrity audit (+ build a sample twice and compare) -> reports/
    python -m engine uk-import [--snapshot 2026-11-27]   import downloaded Companies House PSC parts / company data into uk_index.sqlite
    python -m engine edgar-names                  refresh the list of every SEC filer name
    python -m engine crawl TPC-... | UK:09489516 | LEI:... | CIK:...  [--depth 5] [--api 150] [--refresh]
    python -m engine export TPC-...               website JSON (contract tpc-entity-1) to publish/engine/e/
    python -m engine stats                        store, UK index and queue numbers
Run from the repo folder. The store lives at <data_dir>/engine/tpc.sqlite (data_dir from private/settings.ini).
"""
import configparser
import json
import time


def _load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)
import os
import sys
import urllib.request

from . import normalize as N
from .report import show, when, label
from .resolve import ingest, resolve, search
from .store import Store, parse_tpc, tpc_id
from .sources.epa import EPA
from .sources.gleif import GLEIF
from .sources.msha import MSHA
from .sources.registries import KYSOS, CompaniesHouse
from .sources.sec import SEC

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PC = os.path.dirname(REPO)
LIVE = 'https://buildbeyond1889.github.io/peoples-case-file/data/'


def settings():
    cfg = {}
    p = os.environ.get('PCF_SETTINGS') or os.path.join(PC, 'private', 'settings.ini')
    if os.path.exists(p):
        cp = configparser.ConfigParser()
        with open(p, encoding='utf-8-sig') as fh:
            cp.read_string('[x]\n' + fh.read())
        cfg = {k: v.strip() for k, v in cp['x'].items()}
    return cfg


CFG = settings()
DATA = os.path.join(CFG.get('data_dir') or os.path.join(PC, 'data'), 'engine')


def live_json(name, refresh=False):
    """Site data files (the daily build's output), cached on the data drive."""
    os.makedirs(os.path.join(DATA, 'live'), exist_ok=True)
    p = os.path.join(DATA, 'live', name)
    if refresh or not os.path.exists(p):
        with urllib.request.urlopen(urllib.request.Request(LIVE + name, headers={'User-Agent': 'PeoplesCase engine'}), timeout=120) as r:
            open(p, 'wb').write(r.read())
    return _load(p)


def open_store(path=None):
    os.makedirs(DATA, exist_ok=True)
    # TPC_STORE: optional working copy (e.g. on a fast internal SSD during a long load); the home copy stays in DATA
    return Store(path or os.environ.get('TPC_STORE') or os.path.join(DATA, 'tpc.sqlite'))


def context():
    try:
        par, reg = live_json('parents.json'), live_json('registry.json')
    except Exception:
        par, reg = {}, {}
    return {'gleif_asked': {N.core_key(v.get('name') or k) for k, v in (par.get('by_name') or {}).items()},
            'ky_asked': {N.core_key(v.get('name') or k) for k, v in (reg.get('by_name') or {}).items()},
            'uk_key': bool(CFG.get('companies_house_key'))}


def _edgar_names(store):
    if not CFG.get('contact_email') or not os.path.exists(os.path.join(DATA, 'bulk', 'sec', 'edgar_names.sqlite')):
        return None
    from .sources.edgar import EDGAR
    return EDGAR(store, os.path.join(DATA, 'bulk', 'sec'), CFG['contact_email'])


def build(store, sec_limit=None, sec_ciks=None, refresh=False, log=print):
    import time
    t0 = time.time()
    fams = live_json('families.json', refresh)
    sources = [
        MSHA(live_json('mines.geojson', refresh), fams),
        KYSOS(live_json('registry.json', refresh)),
        GLEIF(store, live_json('parents.json', refresh)),
        EPA(live_json('facilities.geojson', refresh), live_json('tri.geojson', refresh)),
        SEC(os.path.join(PC, 'publish', 'sec'), limit=sec_limit, ciks=sec_ciks, edgar_names=_edgar_names(store)),
    ]
    for s in sources:
        k = 0
        for rec in s.records():
            ingest(store, rec)
            k += 1
            if k % 500 == 0:
                store.commit(); log(f'  {s.name}: {k}')
        store.commit()
        log(f'{s.name}: {k} records')
    store.audit('build', {'sec_limit': sec_limit, 'seconds': round(time.time() - t0)})
    store.commit()


def national_sources(name, log=print):
    """National bulk sources, loaded one at a time into the existing store (no full rebuild)."""
    if name == 'msha-national':
        from .sources.msha_national import MSHANational
        return MSHANational(os.path.join(BULK, 'msha'), log=log)
    if name == 'echo':
        from .sources.echo import ECHO
        return ECHO(os.path.join(BULK, 'epa'), log=log)
    if name == 'echo-priority':
        from .sources.echo import ECHO
        from .sources.frs_affiliations import priority_facilities
        return ECHO(os.path.join(BULK, 'epa'), log=log, only=priority_facilities(os.path.join(BULK, 'epa'), os.path.join(BULK, 'epa_cases'), log))
    if name == 'epa-cases':
        from .sources.epa_cases import EPACases
        return EPACases(os.path.join(BULK, 'epa_cases'), log=log)
    if name == 'frs-affiliations':
        from .sources.frs_affiliations import FRSAffiliations
        return FRSAffiliations(os.path.join(BULK, 'epa'), os.path.join(BULK, 'epa_cases'), log=log)
    raise SystemExit(f'unknown source {name}: msha-national | echo | echo-priority | epa-cases | frs-affiliations')


def ingest_source(store, src, log=print, limit=None):
    import time
    t0, k = time.time(), 0
    for rec in src.records():
        ingest(store, rec)
        k += 1
        if k % 2000 == 0:
            store.commit(); log(f'  {src.name}: {k} ({round(k / (time.time() - t0))}/s)')
        if limit and k >= limit:
            break
    store.commit()
    store.audit('ingest', {'source': src.name, 'records': k, 'seconds': round(time.time() - t0)})
    store.commit()
    log(f'{src.name}: {k} records in {round(time.time() - t0)}s')


def discover(store, n, log=print):
    """Live lookups for one entity: GLEIF by LEI (or by exact legal name), then Companies House by UK number."""
    n = store.canonical(n)
    e = store.entity(n)
    g = GLEIF(store)
    leis = [i['value'] for i in e['identifiers'] if i['scheme'] == 'LEI']
    if not leis and e['kind'] == 'org':
        legal = {a['legal'] for a in e['aliases']}
        for r in g.search(e['name']):
            if {N.legal_key(r.name)} & legal:
                leis.append(r.ids[0].value)
        store.set_coverage(n, 'gleif', 'found' if leis else 'searched_none')
    for lei in leis[:3]:
        rec = g.by_lei(lei)
        if rec:
            m = ingest(store, rec)
            log(f'GLEIF {lei}: {store.link_of(rec.source, rec.key)["decision"]} -> {tpc_id(m)}')
    key = CFG.get('companies_house_key')
    if key:
        ch = CompaniesHouse(store, key)
        for i in store.ids_of(n, 'UK_CH'):
            rec = ch.company(i['value'])
            if rec:
                ingest(store, rec)
                log(f"Companies House {i['value']}: {rec.name}")
    store.commit()


BULK = os.path.join(DATA, 'bulk')


def open_uk():
    from .ukindex import UKIndex
    return UKIndex(os.path.join(DATA, 'uk_index.sqlite'))


def uk_import(snapshot=None, log=print):
    import glob
    uk = open_uk()
    for folder in sorted(glob.glob(os.path.join(BULK, 'psc-*'))):
        snap = os.path.basename(folder)[4:]
        if snapshot and snap != snapshot:
            continue
        parts = sorted(glob.glob(os.path.join(folder, '*.zip')), key=lambda p: int(p.rsplit('_', 1)[-1].split('of')[0]))
        for part in parts:
            uk.import_psc_part(part, snap, log)
        expected = int(parts[0].rsplit('of', 1)[-1].split('.')[0]) if parts else 0
        finalized = uk.db.execute("SELECT 1 FROM import WHERE product='psc' AND snapshot=? AND part='*finalized*'", (snap,)).fetchone()
        if parts and len(parts) == expected and not finalized:
            uk.finalize_psc(snap, log)
    for z in sorted(glob.glob(os.path.join(BULK, 'company-*', 'BasicCompanyData*.zip'))):
        uk.import_company_csv(z, os.path.basename(os.path.dirname(z))[8:], log)
    return uk


def crawler(store, depth=5, api=150, log=print):
    from .discover import Crawler
    from .sources.edgar import EDGAR
    uk = open_uk() if os.path.exists(os.path.join(DATA, 'uk_index.sqlite')) else None
    ch = CompaniesHouse(store, CFG['companies_house_key']) if CFG.get('companies_house_key') else None
    ed = EDGAR(store, os.path.join(BULK, 'sec'), CFG['contact_email']) if CFG.get('contact_email') else None
    return Crawler(store, uk=uk, ch=ch, gleif=GLEIF(store), edgar=ed, max_depth=depth, api_budget=api, log=log)


def resolve_arg(store, a):
    a = a.strip()
    up = a.upper()
    if up.startswith('UK:'):
        from .ukindex import uk_number
        from .sources.base import Ident, Record
        num = uk_number(a[3:])
        n = store.find_id('UK_CH', num)
        if not n:
            n = ingest(store, Record(source='seed', key=f'UK_CH:{num}', kind='org', name=f'UK company {num}', jurisdiction='GB', country='GB',
                                     ids=[Ident('UK_CH', num, 'official', 'Companies House', 'GB')]))
        return n
    if up.startswith('LEI:'):
        return store.find_id('LEI', up[4:])
    if up.startswith('CIK:'):
        return store.find_id('CIK', str(int(a[4:])))
    return parse_tpc(a)


def stats(store):
    q = lambda sql: store.db.execute(sql).fetchone()[0]
    d = lambda sql: {str(k): v for k, v in store.db.execute(sql).fetchall()}
    out = {
        'entities_canonical': q('SELECT COUNT(*) FROM entity WHERE merged_into IS NULL'),
        'entities_by_kind': d('SELECT kind, COUNT(*) FROM entity WHERE merged_into IS NULL GROUP BY 1'),
        'merged_rows': q('SELECT COUNT(*) FROM entity WHERE merged_into IS NOT NULL'),
        'identifiers_by_scheme': d('SELECT scheme, COUNT(*) FROM identifier GROUP BY 1'),
        'records_by_source': d('SELECT source, COUNT(*) FROM link GROUP BY 1'),
        'match_decisions': d('SELECT decision, COUNT(*) FROM link GROUP BY 1'),
        'review_candidates': d('SELECT class, COUNT(*) FROM candidate GROUP BY 1'),
        'relationships': q('SELECT COUNT(*) FROM relationship'),
        'relationships_by_type': d('SELECT type, COUNT(*) FROM relationship GROUP BY 1'),
        'relationships_dated_start': q('SELECT COUNT(*) FROM relationship WHERE start IS NOT NULL'),
        'relationships_unknown_dates': q('SELECT COUNT(*) FROM relationship WHERE start IS NULL AND end IS NULL'),
        'records_with_contradictions': q("SELECT COUNT(*) FROM link WHERE contradictions NOT IN ('[]', 'null')"),
        'us_entities_with_foreign_controller': q(
            "SELECT COUNT(DISTINCT r.subject) FROM relationship r JOIN entity s ON s.n=r.subject JOIN entity o ON o.n=r.object "
            "WHERE r.type IN ('significant_control_by','controlled_by','direct_parent_is','ultimate_parent_is','subsidiary_of') "
            "AND (s.jurisdiction LIKE 'US%' OR s.country='US') AND o.country IS NOT NULL AND o.country!='US'"),
        'discovery_queue': d('SELECT status, COUNT(*) FROM discovery GROUP BY 1'),
        'builds': [json.loads(r[0]) for r in store.db.execute("SELECT detail FROM audit WHERE action='build'")],
        'db_mb': round(os.path.getsize(os.path.join(DATA, 'tpc.sqlite')) / 1e6, 1) if os.path.exists(os.path.join(DATA, 'tpc.sqlite')) else None,
    }
    if os.path.exists(os.path.join(DATA, 'uk_index.sqlite')):
        out['uk_index'] = open_uk().stats()
        out['uk_index']['db_mb'] = round(os.path.getsize(os.path.join(DATA, 'uk_index.sqlite')) / 1e6, 1)
    return out


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__); return
    cmd, args = argv[0], argv[1:]
    if cmd == 'state-import':
        from .stateindex import StateIndex, DATASETS, download
        import datetime as dt
        log = lambda *a: print(*a, flush=True)
        si = StateIndex(os.path.join(DATA, 'states_index.sqlite'))
        for st in (args or list(DATASETS)):
            try:
                f = download(st, os.path.join(BULK, 'states', st.lower()), log)
                si.import_csv(st, f, dt.date.today().isoformat(), log)
            except Exception as e:
                log(f'{st}: FAILED {type(e).__name__}: {e}')
        print(json.dumps(si.stats()['by_state'], indent=1))
        return
    if cmd == 'uk-import':
        snap = args[args.index('--snapshot') + 1] if '--snapshot' in args else None
        print(json.dumps(uk_import(snap, log=lambda *a: print(*a, flush=True)).stats(), indent=1))
        return
    store = open_store()
    if cmd == 'build':
        if store.db.execute('SELECT COUNT(*) FROM entity').fetchone()[0]:
            print('backup:', store.backup(os.path.join(DATA, 'backups')), flush=True)
        log = lambda *a: print(*a, flush=True)
        lim = int(args[args.index('--sec-limit') + 1]) if '--sec-limit' in args else None
        build(store, sec_limit=lim, refresh='--refresh' in args, log=log)
    elif cmd == 'ingest':
        log = lambda *a: print(*a, flush=True)
        if '--no-backup' not in args:
            print('backup:', store.backup(os.path.join(DATA, 'backups')), flush=True)
        lim = int(args[args.index('--limit') + 1]) if '--limit' in args else None
        ingest_source(store, national_sources(args[0], log), log, lim)
    elif cmd == 'search':
        q = ' '.join(args)
        res = search(store, q)
        if not res:
            print('No candidates in the store. Try: python -m engine discover-name "<name>"')
        for r in res:
            print(f"{r['class']:9} {label(store, r['entity'])}  {'; '.join(r['signals'])}")
    elif cmd == 'show':
        print(show(store, resolve_arg(store, args[0]), context()))
    elif cmd == 'when':
        for r, how in when(store, resolve_arg(store, args[0]), args[1]):
            print(f"{label(store, r['subject'])} {r['type']} {label(store, r['object'])}  [{r['start'] or '?'} to {r['end'] or '?'}] {how}")
    elif cmd == 'discover':
        discover(store, parse_tpc(args[0]))
    elif cmd == 'confirm':
        a, b, why = parse_tpc(args[0]), parse_tpc(args[1]), ' '.join(args[2:]) or 'confirmed by a person'
        store.merge(a, b, why, {'by': 'user'}, by='user'); store.commit(); print('merged', tpc_id(b), 'into', tpc_id(a))
    elif cmd == 'unmerge':
        ok = store.unmerge(parse_tpc(args[0]), ' '.join(args[1:]) or 'reversed by a person'); store.commit(); print('done' if ok else 'not merged')
    elif cmd == 'uk-import':
        snap = args[args.index('--snapshot') + 1] if '--snapshot' in args else None
        print(json.dumps(uk_import(snap, log=lambda *a: print(*a, flush=True)).stats(), indent=1))
    elif cmd == 'edgar-names':
        from .sources.edgar import EDGAR
        EDGAR(store, os.path.join(BULK, 'sec'), CFG['contact_email']).build_names(max_age_days=0)
    elif cmd == 'crawl':
        depth = int(args[args.index('--depth') + 1]) if '--depth' in args else 5
        api = int(args[args.index('--api') + 1]) if '--api' in args else 150
        cr = crawler(store, depth, api, log=lambda *a: print(*a, flush=True))
        n = resolve_arg(store, args[0])
        cr.enqueue(n, 'seed (command line)', 'user', 0, 0, refresh='--refresh' in args)
        st = cr.run(limit=int(args[args.index('--limit') + 1]) if '--limit' in args else 300)
        print(json.dumps({k: (len(v) if isinstance(v, set) else v) for k, v in st.items()}))
    elif cmd == 'export':
        from .export import entity_json
        n = resolve_arg(store, args[0])
        out = os.path.join(PC, 'publish', 'engine', 'e')
        os.makedirs(out, exist_ok=True)
        p = os.path.join(out, tpc_id(store.canonical(n)) + '.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(entity_json(store, n, context()), fh, indent=1, default=str)
        print(p)
    elif cmd == 'audit':
        from .audit import run, reproducibility
        log = lambda *a: print(*a, flush=True)
        repro = None
        if '--repro' in args:
            repro = reproducibility(build, lambda p: Store(p), os.path.join(DATA, 'reports'), log=log)
        rep = run(store, log=log, repro=repro)
        os.makedirs(os.path.join(DATA, 'reports'), exist_ok=True)
        p = os.path.join(DATA, 'reports', 'audit-' + time.strftime('%Y%m%d-%H%M%S') + '.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(rep, fh, indent=1, default=str)
        print(json.dumps({'errors': rep['errors'], 'repro': repro, 'report': p}, indent=1))
    elif cmd == 'stats':
        print(json.dumps(stats(store), indent=1, default=str))
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
