#!/usr/bin/env python3
"""One small file of per-county totals for coloring the map (nat/cty.json), from the finished county files.

    python collector/county_index.py NAT_DIR

Runs after families.py and before check_national.py. Nothing is collected or worked out anew: every number is the
"counts" entry the county page already shows (two of them added together for nursing homes). A blank (null) means there
is no data for that county, which is not the same as 0: oil and gas wells come from some states only, and only some of
those mark orphaned wells. meta.json's "county_index" names the columns; the map menu offers only those.
"""
import concurrent.futures as cf, json, os, sys

# column: (count that is in every county file when the source was read, counts added together)
COLS = {
    'pop': ('ej_people', ['ej_people']),
    'epa_over': ('epa_readings_over_limits', ['epa_readings_over_limits']),
    'tri_lbs': ('tri_lbs', ['tri_lbs']),
    'water_health': ('water_health_last5', ['water_health_last5']),
    'epa_cases': ('epa_cases', ['epa_cases']),
    'mine_cites': ('mine_citations', ['mine_citations']),
    'wells': ('well_total', ['well_total']),
    'orphans': ('well_total', ['well_orphan']),
    'nuke': ('nuke_sites', ['nuke_sites']),
    'power_mw': ('plant_sites', ['plant_mw']),
    'power_co2': ('plant_sites', ['plant_co2']),
    'power_new': ('plant_sites', ['plant_new_mw']),
    'spills': ('pipe_total', ['pipe_total']),
    'spill_bbl': ('pipe_total', ['pipe_bbl']),
    'recalls': ('recall_total', ['recall_total']),
    'state_orders': ('state_total', ['state_total']),
    'state_fines': ('state_total', ['state_fines']),
    'meat': ('meat_total', ['meat_total']),
    'meat_over': ('meat_total', ['meat_over']),
    'goods': ('goods_total', ['goods_total']),
    'banned': ('ban_total', ['ban_total']),
    'np_revenue': ('nonprofit_total', ['nonprofit_revenue']),
    'np_revoked': ('nonprofit_total', ['nonprofit_revoked']),
    'sued': ('court_total', ['court_total']),
    'raised': ('raise_total', ['raise_sold']),
    'bank_assets': ('bank_total', ['bank_assets']),
    'bank_orders': ('bank_total', ['bank_orders']),
    'hosp_cut': ('health_total', ['health_cut']),
    'health_pe': ('health_total', ['health_pe']),
    'labor_all': ('labor_total', ['labor_total']),
    'truck_all': ('truck_total', ['truck_total']),
    'truck_dead': ('truck_total', ['truck_dead']),
    'rail_acc': ('rail_total', ['rail_total']),
    'rail_dead': ('rail_total', ['rail_dead']),
    'osha_serious': ('osha_inspections', ['osha_serious']),
    'osha_deaths': ('osha_inspections', ['osha_deaths']),
    'wage_back': ('wage_cases', ['wage_back']),
    'wage_workers': ('wage_cases', ['wage_workers']),
    'care_serious': ('care_homes', ['care_harm', 'care_ij']),
    'care_fined': ('care_homes', ['care_fined']),
}

# Connecticut's railroad deaths and crossing collisions come by its old counties, which the map no longer has (collector/rail.py): no data, not 0
NOT_IN = {'sued': {'CT'}, 'rail_acc': {'CT'}, 'rail_dead': {'CT'}}


def states_with(meta):
    """{column: the only states it covers}. A state whose file marks no orphaned well anywhere doesn't track them."""
    by = ((meta.get('stats') or {}).get('well') or {}).get('by_state') or {}
    return {'wells': {s for s, v in by.items() if v.get('wells')}, 'orphans': {s for s, v in by.items() if v.get('orphan')}, **{k: {'TX', 'CT', 'DE'} for k in ('state_orders', 'state_fines')}}


def values(counts, state, only):
    return {c: None if base not in counts or c in only and state not in only[c] or state in NOT_IN.get(c, ()) else sum(counts.get(k) or 0 for k in parts)
            for c, (base, parts) in COLS.items()}


def build(nat):
    mp = os.path.join(nat, 'meta.json')
    with open(mp, encoding='utf-8') as f:
        meta = json.load(f)
    with open(os.path.join(nat, 'counties.json'), encoding='utf-8') as f:
        ids = [r[0] for r in json.load(f)['rows']]
    only = states_with(meta)

    def one(i):
        with open(os.path.join(nat, 'c', i + '.json'), encoding='utf-8') as f:
            d = json.load(f)
        return i, values(d['counts'], d['state'], only)
    with cf.ThreadPoolExecutor(4) as ex:
        got = list(ex.map(one, ids))
    cols = [c for c in COLS if any(v[c] is not None for _, v in got)]      # a source that wasn't read isn't offered
    with open(os.path.join(nat, 'cty.json'), 'w', encoding='utf-8') as f:
        json.dump({'cols': ['fips'] + cols, 'rows': [[i] + [v[c] for c in cols] for i, v in got]}, f, separators=(',', ':'))
    meta['county_index'] = {'cols': cols, 'states': {c: sorted(only[c]) for c in only if c in cols}}
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, separators=(',', ':'))
    return len(got), cols


def problems(nat, meta):
    """For check_national.py: the file has to agree with the county list and with the county files' own counts."""
    ix, p = meta.get('county_index'), os.path.join(nat, 'cty.json')
    if not ix:
        return ['cty.json is there but meta.json does not name its columns'] if os.path.exists(p) else []
    try:
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        with open(os.path.join(nat, 'counties.json'), encoding='utf-8') as f:
            ids = [r[0] for r in json.load(f)['rows']]
    except Exception as e:  # noqa: BLE001
        return [f'cty.json unreadable: {e!r}']
    out = []
    if d['cols'] != ['fips'] + ix['cols'] or [r[0] for r in d['rows']] != ids:
        out.append('cty.json does not match the county list or meta.json')
    if any(len(r) != len(d['cols']) or any(v is not None and (not isinstance(v, (int, float)) or v < 0) for v in r[1:]) for r in d['rows']):
        out.append('cty.json: a row with a missing, negative or non-number value')
    if not out:
        only = states_with(meta)
        for r in d['rows'][::40]:                    # a spread of counties, read again
            with open(os.path.join(nat, 'c', r[0] + '.json'), encoding='utf-8') as f:
                c = json.load(f)
            v = values(c['counts'], c['state'], only)
            if [v[k] for k in ix['cols']] != r[1:]:
                out.append(f'cty.json: {r[0]} differs from its county file')
    return out


if __name__ == '__main__':
    n, cols = build(sys.argv[1])
    print(f'county index: {n:,} counties, {len(cols)} columns')
