"""The contract every data source follows.

A source turns its own data into standard Records. The engine resolves each Record to a TPC entity, so
adding a source makes its records available to every entity it touches, with no per-company code.
Source-specific fields stay untouched in Record.raw next to the normalized ones.
"""
from dataclasses import dataclass, field


@dataclass
class Ident:
    scheme: str                  # LEI, CIK, MSHA_OPERATOR, MSHA_CONTROLLER, MSHA_MINE, KY_SOS, UK_CH, FRS, TRI ...
    value: str
    verification: str = 'official'   # official | cross_reference | source_specific
    issuer: str = None
    jurisdiction: str = None
    valid_from: str = None
    valid_to: str = None


@dataclass
class Name:
    name: str
    kind: str = 'legal'          # legal | former | as_listed | trade
    valid_from: str = None
    valid_to: str = None


@dataclass
class Rel:
    type: str                    # see RELATIONSHIP_TYPES
    other: 'Record'
    direction: str = 'out'       # out: this <type> other ; in: other <type> this
    start: str = None
    end: str = None
    observed: str = None
    evidence: str = None
    confidence: str = 'high'     # high | medium | low
    verification: str = 'as_reported'   # official_record | as_reported | self_reported | inferred
    note: str = None
    control: str = None          # reported control class (e.g. majority_corporate_psc); never an exact percentage
    natures: list = None         # source's own control categories, verbatim
    status: str = None           # current | historical | disputed | unresolved
    source_type: str = None      # the source's own name for the relationship


@dataclass
class Record:
    source: str
    key: str                     # unique within the source
    kind: str                    # org | facility | mine | person | case
    name: str
    names: list = field(default_factory=list)       # extra Name()s (former names, names as listed)
    ids: list = field(default_factory=list)         # Ident()s
    jurisdiction: str = None     # jurisdiction of FORMATION, normalized (US-DE, GB). None if the source doesn't say.
    country: str = None
    state: str = None            # where it operates / is located (US state code); corroboration only
    city: str = None
    region: str = None           # region of the registered/legal address (US-DE); corroboration only
    same_registry: tuple = ()    # id schemes whose registry these names come from (EDGAR names -> ('CIK',))
    status: str = None
    url: str = None
    pulled: str = None
    raw: dict = None
    rels: list = field(default_factory=list)        # Rel()s
    facts: dict = field(default_factory=dict)       # source-specific attributes to keep on the entity
    match_by_name: bool = True   # False: only identifiers may attach it (e.g. people)


RELATIONSHIP_TYPES = {
    'subsidiary_of': 'is a subsidiary of',
    'direct_parent_is': 'has direct parent',
    'ultimate_parent_is': 'has ultimate parent',
    'controlled_by': 'is controlled by',
    'operated_by': 'is operated by',
    'owned_by': 'is owned by',
    'reported_parent': 'reports as its parent company',
    'reported_5pct_owner': 'had a 5%+ ownership report filed by',
    'subject_of_enforcement': 'is covered by enforcement case',
    'formerly_owned_by': 'was formerly owned by',
    'acquired_by': 'was acquired by',
    'merged_into': 'merged into',
    'divested_by': 'was divested by',
    'facility_of': 'is a facility of',
    'mine_disclosed_by': 'is listed in the mine-safety disclosure of',
    'director_of': 'is a director of',
    'beneficially_owned_by': 'is beneficially owned by',
    'joint_venture_with': 'is in a joint venture with',
    'contracted_by': 'is a contractor of',
    'supplied_by': 'is supplied by',
    'financed_by': 'is financed by',
    'party_to': 'is a party to',
    'inferred_same_site': 'is probably the same site as (inferred)',
    'permit_held_by': 'had a state mine permit held by',
    'significant_control_by': 'is registered (UK PSC) as under significant control of',
}


class Source:
    """Subclasses fill META and implement records() (bulk) and/or lookup() (live)."""
    name = 'base'
    META = {
        'entities': '',          # what it covers
        'records': '',           # what it provides
        'jurisdictions': '',
        'freshness': '',
        'bulk': False, 'live': False,
        'restricted': '',        # keys / quotas / blocks
        'redistribution': '',    # what we may republish
        'completeness': '',      # complete | partial, and why
    }

    def records(self):
        return []

    def lookup(self, store, entity_n):
        """Live lookup for one entity. Return list of Records, or None if the source couldn't be reached."""
        return None
