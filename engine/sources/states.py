"""US state business registries: one interface, added state by state.

Each adapter issues identifiers in its own scheme ("KY_SOS" for Kentucky, "REG:US-XX" for others) with the
state as issuing jurisdiction, so a Kentucky number can never be read as another state's.

STATUS is the honest map of what exists. Only "built" states actually run.
"""
from .base import Source

STATUS = {
    # state: (status, how it could be reached, why it matters to TPC)
    'KY': ('built', "SOS business search; the site build already looks up mine companies (collector/collect.py ky_sos_*), engine reads registry.json",
           'Harlan County pilot; coal operators and controllers'),
    'WV': ('not built', 'SOS business search page (no bulk/API found yet)', 'Appalachian coal; next after KY'),
    'VA': ('not built', 'SCC Clerk\'s Information System; SCC publishes bulk business entity data (verify terms)', 'Appalachian coal'),
    'PA': ('not built', 'DOS business search page', 'coal, gas, industrial'),
    'OH': ('not built', 'SOS business search page; Murray Energy and ACNR are Ohio-headquartered', 'coal (Murray / ACNR), industrial'),
    'TN': ('not built', 'SOS business search page', 'Industrial Minerals / INMET (Knoxville)'),
    'DE': ('restricted', 'Division of Corporations search shows name and file number only; details are paid', 'most US holding companies are formed here'),
    'TX': ('not built', 'Comptroller franchise-tax search (public); SOSDirect is paid', 'energy, petrochemical, data centers'),
    'LA': ('not built', 'SOS business search page', 'petrochemical corridor'),
    'NY': ('not built', 'Open data portal: active corporations dataset (bulk, free)', 'holding companies, finance'),
    'CO': ('not built', 'Open data portal: business entities dataset (bulk, free)', 'mining, energy'),
}


class StateRegistry(Source):
    """Interface. Subclasses set state + META, implement by_number() and/or by_name() returning Records."""
    state = None

    def scheme(self):
        return 'KY_SOS' if self.state == 'KY' else f'REG:US-{self.state}'

    def by_number(self, number):
        return None

    def by_name(self, name):
        return []


def coverage_table():
    return [{'state': s, 'status': v[0], 'access': v[1], 'why': v[2]} for s, v in STATUS.items()]
