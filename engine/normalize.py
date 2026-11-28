"""Name and jurisdiction normalization shared by every source.

Two keys per name:
  legal_key  keeps the legal form, canonicalized ("Ltd" == "Limited", "Corp" == "Corporation"), and any
             bracketed qualifier like "(UK)". Two names are the *same legal name* only if this matches.
  core_key   drops legal forms and filler words. Used only to *find* candidates, never to decide.
"""
import re
import unicodedata

FORMS = {
    'incorporated': 'inc', 'inc': 'inc',
    'corporation': 'corp', 'corp': 'corp',
    'company': 'co', 'co': 'co', 'cos': 'co', 'companies': 'cos',
    'limited': 'ltd', 'ltd': 'ltd',
    'llc': 'llc', 'lc': 'llc', 'pllc': 'pllc',
    'lp': 'lp', 'llp': 'llp', 'lllp': 'lllp', 'plc': 'plc',
    'nv': 'nv', 'bv': 'bv', 'sa': 'sa', 'ag': 'ag', 'gmbh': 'gmbh', 'sarl': 'sarl', 'sas': 'sas',
    'spa': 'spa', 'srl': 'srl', 'pty': 'pty', 'pte': 'pte', 'kk': 'kk', 'ab': 'ab', 'as': 'as', 'oy': 'oy',
}
FILLER = {'the', 'of', 'and'}
# Single letters run together: "L.L.C." -> "llc", "U S Coal" -> "us coal", "B S B Coal" -> "bsb coal".


def _ascii(s):
    return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()


def tokens(name):
    s = _ascii(name).lower().replace('&', ' and ').replace("'", '')
    s = re.sub(r'[^a-z0-9()]+', ' ', s)
    s = s.replace('(', ' ( ').replace(')', ' ) ')
    out, run = [], []
    for t in s.split():
        if len(t) == 1 and t.isalpha():
            run.append(t)
            continue
        if run:
            out.append(''.join(run)); run = []
        out.append(t)
    if run:
        out.append(''.join(run))
    # "co" before a lowercase non-form word inside a name ("Co-op") is rare; accept the simplification.
    return out


def legal_key(name):
    toks = [FORMS.get(t, t) for t in tokens(name)]
    if toks and toks[0] == 'the':
        toks = toks[1:]
    s = ' '.join(toks).replace('( ', '(').replace(' )', ')')
    s = re.sub(r'\(\s*\)', '', s)
    return ' '.join(s.split())


def core_key(name):
    toks = [t for t in tokens(name) if t not in ('(', ')') and t not in FORMS and t not in FILLER]
    return ' '.join(toks)


def first_token(name):
    k = core_key(name)
    return k.split(' ', 1)[0] if k else ''


US = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado',
    'CT': 'Connecticut', 'DE': 'Delaware', 'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia',
    'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa', 'KS': 'Kansas',
    'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland', 'MA': 'Massachusetts', 'MI': 'Michigan',
    'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada',
    'NH': 'New Hampshire', 'NJ': 'New Jersey', 'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina',
    'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma', 'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island',
    'SC': 'South Carolina', 'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont',
    'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming', 'PR': 'Puerto Rico',
}
_US_BY_NAME = {v.lower(): k for k, v in US.items()}
COUNTRY = {
    'united kingdom': 'GB', 'uk': 'GB', 'england': 'GB', 'england and wales': 'GB', 'scotland': 'GB', 'wales': 'GB',
    'great britain': 'GB', 'united states': 'US', 'usa': 'US', 'u s': 'US', 'canada': 'CA', 'mexico': 'MX',
    'ireland': 'IE', 'netherlands': 'NL', 'the netherlands': 'NL', 'germany': 'DE', 'france': 'FR',
    'luxembourg': 'LU', 'switzerland': 'CH', 'bermuda': 'BM', 'cayman islands': 'KY', 'singapore': 'SG',
    'hong kong': 'HK', 'china': 'CN', 'japan': 'JP', 'india': 'IN', 'australia': 'AU', 'brazil': 'BR',
    'argentina': 'AR', 'chile': 'CL', 'colombia': 'CO', 'peru': 'PE', 'myanmar': 'MM', 'burma': 'MM',
    'thailand': 'TH', 'indonesia': 'ID', 'nigeria': 'NG', 'angola': 'AO', 'south africa': 'ZA', 'israel': 'IL',
    'belgium': 'BE', 'spain': 'ES', 'italy': 'IT', 'sweden': 'SE', 'norway': 'NO', 'denmark': 'DK',
    'british virgin islands': 'VG', 'kazakhstan': 'KZ', 'south korea': 'KR', 'korea': 'KR', 'taiwan': 'TW',
}
# SEC EDGAR state/country codes for common foreign incorporations.
SEC_CODES = {'X0': 'GB', 'A6': 'CA', 'A1': 'CA', 'A0': 'CA', 'L2': 'IE', 'P7': 'NL', 'D0': 'BM', 'E9': 'KY',
             'U0': 'SG', 'K3': 'HK', 'F4': 'CN', 'M0': 'JP', 'C3': 'AU', 'V8': 'CH', 'N4': 'LU', 'L3': 'IL', 'D5': 'VG'}


def jurisdiction(value, kind='state'):
    """Return 'US-DE', 'GB', ... or None when unknown. Never guesses beyond a direct lookup.
    kind='country' for fields that hold ISO country codes (GLEIF): 'CA' is then Canada, not California."""
    if not value:
        return None
    v = str(value).strip()
    if re.fullmatch(r'[A-Z]{2}-[A-Z0-9]{1,3}', v):            # already ISO 3166-2 (GLEIF style)
        return v
    up = v.upper()
    if kind == 'country' and re.fullmatch(r'[A-Z]{2}', up):
        return up
    if kind == 'sec' and up in SEC_CODES:
        return SEC_CODES[up]
    if up in US:
        return 'US-' + up
    low = re.sub(r'[^a-z ]', ' ', v.lower()).strip()
    low = ' '.join(low.split())
    if low.startswith('state of '):
        low = low[9:]
    if low in _US_BY_NAME:
        return 'US-' + _US_BY_NAME[low]
    if low in COUNTRY:
        return COUNTRY[low]
    for full in sorted(_US_BY_NAME, key=len, reverse=True):     # "Delaware Secretary Of State", "West Virginia, USA"
        if re.search(r'\b' + full.lower() + r'\b', low):
            return 'US-' + _US_BY_NAME[full]
    if re.search(r'\b(england|wales|scotland|northern ireland|united kingdom|companies house)\b', low):
        return 'GB'                                 # "England & Wales", "Companies House Cardiff", "UK (Scotland)"
    for k in sorted(COUNTRY, key=len, reverse=True):            # "Germany (Amtsgericht Duesseldorf)"
        if len(k) > 3 and re.search(r'\b' + k + r'\b', low):
            return COUNTRY[k]
    if re.fullmatch(r'[A-Z]{2}', up) and up not in US:          # bare ISO country code
        return up
    return None


def country_of(jur):
    return jur.split('-')[0] if jur else None
