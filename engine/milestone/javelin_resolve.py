"""Javelin identity resolution: record the Companies House accounts evidence, then merge MSHA controller 0178863
into UK company 09489516 (reversible, audited)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # repo root
from engine.__main__ import open_store  # noqa: E402
from engine.resolve import ingest  # noqa: E402
from engine.sources.base import Ident, Record, Rel  # noqa: E402
from engine.store import tpc_id  # noqa: E402

FILINGS = {
    'FY2023': ('2023-12-31', '2024-09-30', None, 'y13W_5aPxqDNNjdV1CmKYHgDY2t_EeGC8Q6fPAY5m5k', 'Note 6, page 28', ['2022-12-31', '2023-12-31']),
    'FY2025': ('2025-12-31', '2026-10-08', None, 'R3ZmlZ1uGbC2W8i0VX67srx7gD3yc_AeieJO4fGNCic', 'Note 6, page 26', ['2024-12-31', '2025-12-31']),
}
DOC = 'https://document-api.company-information.service.gov.uk/document/{}'
st = open_store()

uk = st.find_id('UK_CH', '09489516')
msha_ctl = st.find_id('MSHA_CONTROLLER', '0178863')
blue = st.find_id('MSHA_OPERATOR', '0190634')
print('UK', tpc_id(st.canonical(uk)), 'MSHA controller', tpc_id(st.canonical(msha_ctl)), 'Bluegrass', tpc_id(st.canonical(blue)))
assert st.canonical(st.find_id('LEI', '2138007MMKC4E3PYHT51')) == st.canonical(blue), 'Bluegrass LEI and MSHA operator are not one entity'

# 1. The accounts: Bluegrass Natural Resources LLC listed as a 100% subsidiary of 09489516 (direct or indirect).
for fy, (made_up, filed, _, doc, where, years) in FILINGS.items():
    url = DOC.format(doc)
    for y in years:
        rec = Record(source='uk_accounts', key=f'09489516:{fy}:{y}', kind='org', name='Javelin Global Commodities (UK) Ltd',
                     ids=[Ident('UK_CH', '09489516', 'official', 'Companies House', 'GB')], jurisdiction='GB', country='GB',
                     url=url, pulled='2026-11-28')
        sub = Record(source='uk_accounts', key=f'09489516:{fy}:bluegrass natural resources llc', kind='org',
                     name='Bluegrass Natural Resources LLC', ids=[Ident('LEI', '2138007MMKC4E3PYHT51', 'official', 'GLEIF')],
                     country='US', url=url)
        rec.rels.append(Rel('subsidiary_of', sub, direction='in', observed=y, evidence=url, confidence='high',
                            verification='official_record', source_type='significant investment in subsidiary (Companies Act accounts)',
                            note=f'Javelin Global Commodities (UK) Ltd audited accounts made up to {made_up} (filed {filed}), {where}: '
                                 f'"Bluegrass Natural Resources LLC, Extraction, United States", 100% equity interest at {y}. '
                                 'The note lists direct and indirect subsidiaries; start date not stated.'))
        ingest(st, rec)
st.commit()

# 2. Identity: same legal name + the UK company's own accounts own 100% of the exact company MSHA says this controller controls.
evidence = {
    'msha': 'ControllerOperatorHistory: controller 0178863 "Javelin Global Commodities (UK) Ltd" (COMPANY) controls operator 0190634 '
            '"Bluegrass Natural Resources, LLC" from 2023-08-03 at 14 mines/facilities (KY and VA)',
    'companies_house': 'UK 09489516 "Javelin Global Commodities (UK) Ltd": audited accounts FY2023 (filed 2024-09-30) and FY2025 '
                       '(filed 2026-10-08), Note 6, list "Bluegrass Natural Resources LLC" (Extraction, United States) at 100% equity '
                       'interest, direct or indirect, 2022-2025',
    'documents': [DOC.format(v[3]) for v in FILINGS.values()],
    'bluegrass_identity': 'MSHA operator 0190634 = KY SOS 1296804 = LEI 2138007MMKC4E3PYHT51 (Delaware LLC), already one entity',
    'contradictions': 'none: MSHA carries no registration number or jurisdiction for controllers',
    'not_used': 'name similarity alone; GLEIF parent (NON_CONSOLIDATING for Bluegrass, NON_PUBLIC for Javelin UK)',
}
keep = st.merge(uk, msha_ctl, 'identity established: exact legal name, and the UK company\'s audited accounts list as a 100% '
                'subsidiary the same operator MSHA records this controller as controlling', evidence, by='engine')
st.db.execute("UPDATE candidate SET class='verified' WHERE (entity=? AND other=?) OR (entity=? AND other=?)", (uk, msha_ctl, msha_ctl, uk)) \
    if st.db.execute("SELECT 1 FROM pragma_table_info('candidate') WHERE name='class'").fetchone() else None
st.commit()
print('merged', tpc_id(msha_ctl), 'into', tpc_id(keep))
print(json.dumps(evidence, indent=1))
