"""Business registries: Kentucky Secretary of State (from the site's registry.json) and UK Companies House (live API).

A registry's own registration number is the identity key inside its jurisdiction. Officers are kept only
as filed, in their corporate role; a shared registered agent (e.g. C T Corporation System) is never used to
link companies.
"""
import base64
import json
import urllib.error
import urllib.parse
import urllib.request

from .. import normalize as N
from .base import Ident, Name, Record, Rel, Source


class KYSOS(Source):
    name = 'ky_sos'
    META = {
        'entities': 'Companies registered to do business in Kentucky',
        'records': 'KY org number, legal name, home state, status, standing, filing dates, office city, registered agent, officers as filed',
        'jurisdictions': 'Kentucky (and each company\'s home state as KY records it)',
        'freshness': '30-day refresh in the site build',
        'bulk': False, 'live': True,
        'restricted': 'Polite scraping of the public search page; no login',
        'redistribution': 'Public records',
        'completeness': 'Partial: looked up only for MSHA controllers/operators in the pilot so far',
    }

    def __init__(self, registry_json):
        self.reg = registry_json or {}

    def records(self):
        for asked, entry in (self.reg.get('by_name') or {}).items():
            for r in entry.get('ky') or []:
                city, _, rest = (r.get('office_city') or '').partition(', ')
                yield Record(source='ky_sos', key=f"KY_SOS:{r['org_number']}", kind='org', name=r['legal_name'],
                             ids=[Ident('KY_SOS', r['org_number'], 'official', 'Kentucky Secretary of State', 'US-KY')],
                             jurisdiction=N.jurisdiction(r.get('home_state')), state='KY', country='US',
                             city=city.title() or None, status=r.get('status'), url=r.get('url'), pulled=r.get('pulled') or entry.get('checked'),
                             raw=r, facts={'ky_status': r.get('status'), 'ky_standing': r.get('standing'), 'ky_type': r.get('type'),
                                           'ky_filed': r.get('filed'), 'ky_last_annual_report': r.get('last_annual_report'),
                                           'ky_registered_agent': r.get('agent'), 'ky_agent_is_state': r.get('agent_is_state'),
                                           'ky_officers_as_filed': r.get('officers')})


CH_API = 'https://api.company-information.service.gov.uk'


class CompaniesHouse(Source):
    name = 'uk_ch'
    META = {
        'entities': 'Every company registered in the UK (England & Wales, Scotland, Northern Ireland)',
        'records': 'Company number, name history, status, incorporation/dissolution, registered office, officers, persons with significant control, filing history',
        'jurisdictions': 'United Kingdom',
        'freshness': 'Live API',
        'bulk': True, 'live': True,
        'restricted': 'Free API key required (register at developer.company-information.service.gov.uk); 600 requests per 5 minutes',
        'redistribution': 'Open Government Licence (attribution required)',
        'completeness': 'Complete for UK-registered companies. Persons with significant control are individuals: kept only in their control role, no addresses',
    }

    def __init__(self, store, key, max_age_days=14, pause=0.55, opener=None):
        self.store, self.key = store, key
        self.max_age, self.pause = max_age_days, pause      # 0.55 s apart stays under 600 requests / 5 minutes
        self.opener = opener or urllib.request.urlopen
        self.calls = 0

    def _get(self, path, tries=5):
        import time
        url = CH_API + path
        hit = self.store.cache_get(url, self.max_age)
        if hit:
            return json.loads(hit[1]) if hit[0] == 200 else None
        req = urllib.request.Request(url, headers={'Authorization': 'Basic ' + base64.b64encode((self.key + ':').encode()).decode(),
                                                   'User-Agent': 'PeoplesCase engine'})
        for attempt in range(tries):
            try:
                with self.opener(req, timeout=60) as r:
                    body = r.read()
                self.calls += 1
                time.sleep(self.pause)
                self.store.cache_put(url, 200, body)
                return json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    self.store.cache_put(url, 404, b'')
                    return None
                if e.code in (429, 500, 502, 503, 504):
                    wait = int((e.headers or {}).get('Retry-After') or 0) or 30 * (attempt + 1)
                    time.sleep(min(wait, 300))
                    continue
                if e.code in (401, 403):
                    raise PermissionError(f'Companies House refused the key (HTTP {e.code})') from None
                raise
            except OSError:
                time.sleep(10 * (attempt + 1))
        raise RuntimeError(f'Companies House unreachable for {path}')

    def company(self, number):
        number = number.strip().upper()
        c = self._get(f'/company/{urllib.parse.quote(number)}')
        if not c:
            return None
        addr = c.get('registered_office_address') or {}
        rec = Record(source='uk_ch', key=f'UK_CH:{number}', kind='org', name=c.get('company_name'),
                     names=[Name(x['name'], 'former', x.get('effective_from'), x.get('ceased_on')) for x in c.get('previous_company_names') or []],
                     ids=[Ident('UK_CH', number, 'official', 'Companies House', 'GB')], jurisdiction='GB', country='GB',
                     city=addr.get('locality'), status=c.get('company_status'),
                     url=f'https://find-and-update.company-information.service.gov.uk/company/{number}', raw=c,
                     facts={'uk_status': c.get('company_status'), 'uk_type': c.get('type'), 'incorporated': c.get('date_of_creation'),
                            'dissolved': c.get('date_of_cessation'), 'sic': c.get('sic_codes')})
        psc = self._get(f'/company/{urllib.parse.quote(number)}/persons-with-significant-control?items_per_page=100') or {}
        from .psc import psc_rel
        for p in psc.get('items') or []:
            if 'statement' in (p.get('kind') or '') or (p.get('kind') or '').startswith('exemption'):
                rec.facts.setdefault('psc_statements', []).append({'statement': p.get('statement'), 'notified_on': p.get('notified_on'), 'ceased_on': p.get('ceased_on')})
                continue
            rel, indiv = psc_rel(number, p.get('kind') or '', p.get('name'), p.get('identification'), p.get('natures_of_control'),
                                 p.get('notified_on'), p.get('ceased_on'), rec.url, 'uk_ch', 'Companies House API')
            if rel:
                rec.rels.append(rel)
            else:
                rec.facts.setdefault('psc_individuals_as_filed', []).append(indiv)   # role only: no address, no birth date
        st = self._get(f'/company/{urllib.parse.quote(number)}/persons-with-significant-control-statements') or {}
        for p in st.get('items') or []:
            rec.facts.setdefault('psc_statements', []).append({'statement': p.get('statement'), 'notified_on': p.get('notified_on'), 'ceased_on': p.get('ceased_on')})
        return rec
