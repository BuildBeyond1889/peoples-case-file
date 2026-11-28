"""UK persons-with-significant-control rows -> standard relationships (shared by the bulk index and the API).

Classification is kept as reported (see ukindex.control_class): a 75-100% share band is recorded as a band,
an LLP surplus-assets right stays an LLP right, "significant influence" stays influence. None of these is
turned into "parent company"; the relationship type is always significant_control_by.
"""
from .. import normalize as N
from ..ukindex import INDIVIDUAL_KINDS, control_class, plain_natures, uk_number
from .base import Ident, Record, Rel


def reg_ident(number, place, country, legal_form=None):
    """Turn a PSC's identification block into an identifier with the right issuing jurisdiction."""
    # Prefer the most specific of the two: "Delaware" + "USA" is US-DE, not US.
    found = [j for j in (N.jurisdiction(country), N.jurisdiction(place)) if j]
    jur = next((j for j in found if '-' in j), found[0] if found else None)
    if not number:
        return jur, None
    num = str(number).strip()
    if jur == 'GB':
        return jur, Ident('UK_CH', uk_number(num), 'cross_reference', 'Companies House PSC register', 'GB')
    if jur == 'US-KY':
        return jur, Ident('KY_SOS', num.lstrip('0') or num, 'cross_reference', place or 'Kentucky', 'US-KY')
    if jur:
        return jur, Ident(f'REG:{jur}', num.upper(), 'cross_reference', place or country, jur)
    return None, None   # number without a known issuer: kept in raw only, never used as an identifier


def psc_rel(company_number, kind, name, ident, natures, notified_on, ceased_on, evidence, source, verified_via):
    """Returns (Rel or None, individual_fact or None)."""
    natures = natures or []
    if kind in INDIVIDUAL_KINDS:
        return None, {'kind': kind, 'name_as_filed': name, 'control': plain_natures(natures), 'notified_on': notified_on, 'ceased_on': ceased_on}
    ident = ident or {}
    jur, idf = reg_ident(ident.get('registration_number'), ident.get('place_registered'), ident.get('country_registered'), ident.get('legal_form'))
    other = Record(source=f'{source}_psc', key=f'{company_number}:{N.legal_key(name or "")}', kind='org', name=name,
                   ids=[idf] if idf else [], jurisdiction=jur, country=N.country_of(jur),
                   raw={'company_number': company_number, 'kind': kind, 'identification': ident})
    cls = control_class(kind, natures)
    rel = Rel('significant_control_by', other, start=notified_on, end=ceased_on, evidence=evidence, confidence='high',
              verification='official_record', control=cls, natures=natures, source_type=kind,
              status='historical' if ceased_on else 'current (latest filing)',
              note=f"UK PSC register ({verified_via}): " + '; '.join(plain_natures(natures)) +
                   ('' if ceased_on else '. Notified ' + (notified_on or 'date unknown') + ', no cessation filed.'))
    return rel, None
