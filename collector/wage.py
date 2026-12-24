"""Wage and hour cases: back wages, penalties and child labor (Department of Labor, Wage and Hour Division; one whole file, no key needed).

    python collector/wage.py <nat> --cache <cache> [--drop-raw]

Runs after osha.py and before families.py. Writes
  <nat>/wh/<FIPS>.json          the county's cases of the last YEARS years that found violations
  <nat>/c/<FIPS>.json           adds counts (every case, clean ones too)
  <cache>/wage_rows.json.gz     every case whose employer can be named, for the company pages

What a row is: one concluded federal case. The Department of Labor says the file holds all concluded cases since fiscal year 2005 and that its dates
are the period the findings cover, not when the case opened or closed; the 10 years here go by the end of that period. Back wages are
the amount the employer agreed to pay, not proof it was paid. Penalties are as assessed. Open cases and state labor departments' own cases are not in it.

People: an employer is named only if the legal name is plainly a company or government body (epa_owners.company_name), and a trade name only by the
same rule. Street addresses and ZIP codes are never kept. Workers are only counted.
Place: from the ZIP code, the same way as osha.py.
"""
import gzip, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402
import epa_owners  # noqa: E402
import osha as O  # noqa: E402
import privacy  # noqa: E402

YEARS = 10
COLS = ['case', 'name', 'trade', 'city', 'start', 'end', 'naics', 'viol', 'workers', 'back', 'penalty', 'repeat', 'minors', 'laws']
ALL_COLS = COLS + ['fips', 'state']
LAWS = ['FLSA', 'FLSA_CL', 'FMLA', 'DBRA', 'SCA', 'CWHSSA', 'PCA', 'H2A', 'H2B', 'H1B', 'H1A', 'MSPA', 'OSHA', 'EPPA', 'CCPA', 'FLSA_SMW14', 'FLSA_HMWKR', 'CA', 'CREW', 'EEV', 'SRAW']
COUNTS = ('wage_cases', 'wage_found', 'wage_violations', 'wage_workers', 'wage_back', 'wage_penalty', 'wage_minors')


def build(path, zips, cty, today=None):
    """-> (listed rows by county, every row with a named employer, counts by county, stats)"""
    today = today or N.TODAY
    cut = f'{int(today[:4]) - YEARS}{today[4:]}'
    names, st, got = {}, defaultdict(int), {}

    def named_(v):
        v = N.clean(v) or ''
        if v.lower() == 'nan':
            v = ''
        if v not in names:
            names[v] = epa_owners.company_name(v) if v else None
        return names[v]
    for h, r in O.rows(path):
        end, start = O.day(r[h['findings_end_date']], today), O.day(r[h['findings_start_date']], today)
        if not end:
            st['no_date'] += 1
            continue
        if end < cut:
            continue
        state, city, z = r[h['st_cd']].strip().upper(), re.sub(r'\s+', ' ', r[h['cty_nm']]).strip(), r[h['zip_cd']].strip().split('.')[0]
        f = zips.get(z.zfill(5)[:5]) if re.fullmatch(r'\d{3,9}', z) else None       # the file drops the zeros a ZIP code starts with
        if f and cty[f]['state'] != state:
            f = None
        name, trade, naics = named_(r[h['legal_name']]), named_(r[h['trade_nm']]), r[h['naic_cd']].strip().split('.')[0]
        if name and trade and re.sub(r'\W', '', name.lower()) == re.sub(r'\W', '', trade.lower()):
            trade = None
        n = lambda k: O.amount(r[h[k]])
        flag = r[h['flsa_repeat_violator']].strip()
        got[r[h['case_id']].strip()] = {
            'case': int(r[h['case_id']]), 'name': name, 'trade': trade, 'city': city if O.CITY.fullmatch(city) else None, 'start': start if start and start <= end else None, 'end': end,
            'naics': naics if re.fullmatch(r'[1-9]\d{1,5}', naics) else None, 'viol': n('case_violtn_cnt'), 'workers': n('ee_atp_cnt'), 'back': n('bw_atp_amt'), 'penalty': n('cmp_assd'),
            'repeat': flag if flag in ('R', 'W', 'RW') else None, 'minors': n('flsa_cl_minor_cnt'), 'laws': ' '.join(k for k in LAWS if n(k.lower() + '_violtn_cnt')) or None, 'fips': f, 'state': state}
    listed, named, counts = defaultdict(list), [], {}
    for x in sorted(got.values(), key=lambda x: (x['end'], x['case']), reverse=True):
        add = dict(zip(COUNTS, (1, 1 if x['viol'] else 0, x['viol'], x['workers'], x['back'], x['penalty'], x['minors'])))
        for k, v in add.items():
            st[k[5:]] += v
        st['name_withheld'] += 0 if x['name'] else 1
        if x['name']:
            named.append([x[c] for c in ALL_COLS])
        if not x['fips']:
            st['no_county'] += 1
            continue
        c = counts.setdefault(x['fips'], dict.fromkeys(COUNTS, 0))
        for k, v in add.items():
            c[k] += v
        if x['viol']:
            listed[x['fips']].append([x[c2] for c2 in COLS])
    st['listed'], st['since'] = sum(map(len, listed.values())), cut
    return dict(listed), named, counts, dict(st)


def fresh(cache, age):
    """Download and build. -> (listed, named, counts, stats, sources, raw file paths)"""
    p, src = N.download('whd', N.SOURCES['whd'][1], cache, age)
    zips, cty, zsrc = O.places(cache)
    listed, named, counts, st = build(p, zips, cty)
    if st.get('cases', 0) < 80000 or not st.get('back') or not st.get('workers'):
        raise RuntimeError(f'the wage file looks incomplete: {st}')
    return listed, named, counts, st, {'whd': src, 'gaz_zcta': zsrc}, [p]


def main(argv):
    nat, cache = argv[1], argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'wage', ALL_COLS)
    size = O.publish(nat, cache, 'wage', 'wh', listed, named, counts, COLS, ALL_COLS, {'wage_cases': 0}, src, st,
                     f'Federal wage and hour cases (Wage and Hour Division) whose findings cover a period that ended in the last {YEARS} years, one row per case. Listed if violations were found; the others are '
                     'counted. Concluded cases only. The dates are the period the findings cover, not when the case opened or closed. Back wages are what the employer agreed to pay. Employers are '
                     'named only when the legal name is plainly a company or a government body. County estimated from the ZIP code. State labor departments\' own cases are not in the file.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Wage cases:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
