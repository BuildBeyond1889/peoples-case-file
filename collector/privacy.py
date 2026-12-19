#!/usr/bin/env python3
"""Privacy rules for everything the site publishes (decisions D2 and D6, 2026-11-28).

D2  Registered agents. A registered agent only receives legal papers for a company. It says nothing about
    ownership, control or who runs the company. Kentucky SOS records have no agent-type field, so:
      * an agent is shown by name only when its name carries a formal legal-entity designator
        (LLC, Inc, Corporation, Company, LP, LLP, PLLC, PSC, Ltd ...), is a known registered-agent firm or acronyms
        only, and has nothing that suggests a person or an address;
        companies named after people ("Jane Example PLLC") are withheld;
      * the Kentucky Secretary of State (an agency) is shown as such;
      * everything else, including every uncertain case, is withheld;
      * agent addresses are never kept.
D6  Takedown / suppression. site/records/suppressions.json lists suppressions, applied to every public
    JSON/GeoJSON file at build time. "field" scope blanks named fields of one record; "record" scope
    removes the whole record from public outputs. Neither deletes source data. See docs/PRIVACY-TAKEDOWN.md.

Standard library only. Used by collect.py (registry.json) and by the build:

    python collector/privacy.py apply site/data site/sec     # apply suppressions + registry rules in place
    python collector/privacy.py check site/data site/sec     # exit 1 if anything that must be withheld is present
"""
import copy
import fnmatch
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_holds  # noqa: E402  (D9 source holds are applied in the same pass)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUPPRESSIONS = os.path.join(ROOT, 'site', 'records', 'suppressions.json')

# ------------------------------------------------------------------ D2: registered agents ----
# Formal legal-entity designators, as whole words. Dotted forms only for initials-like spellings, so that a
# person's initials ("John L P Smith") never count.
STRONG = re.compile(r'(?<![\w.])(LLC|L\.L\.C\.?|INC|INCORPORATED|CORP|CORPORATION|COMPANY|CO|LP|L\.P\.?|LLP|L\.L\.P\.?|PLLC|P\.L\.L\.C\.?|'
                    r'PSC|P\.S\.C\.?|PC|P\.C\.?|LTD|LIMITED|LLLP|NA|N\.A\.?)(?![\w])\.?', re.I)
# A designator alone is not enough: "Jane Example PLLC", "John Smith Services LLC" and "Smith & Jones LLC" are
# legal entities named after people. An agent is shown only when, besides the designator, it is
#   * a known commercial registered-agent / corporate-service firm (list below, compared without designators
#     and punctuation), or
#   * acronyms only, with no vowels (CT, BTH, CSC): no personal name is spelled out.
# Everything else, including industry names ("Smith Coal LLC") and law or accounting firms, is withheld.
KNOWN_AGENT_FIRMS = {   # in _core() form: no punctuation, no leading THE, no trailing LLC/Inc/Company ...
    'CT CORPORATION SYSTEM', 'CT CORP SYSTEM', 'CORPORATION SERVICE', 'CORPORATION TRUST',
    'COGENCY GLOBAL', 'NATIONAL REGISTERED AGENTS', 'REGISTERED AGENTS', 'REGISTERED AGENT SOLUTIONS',
    'NORTHWEST REGISTERED AGENT', 'INCORP SERVICES', 'UNITED AGENT GROUP', 'BUSINESS FILINGS', 'BUSINESS FILINGS INCORPORATED',
    'LEGALINC CORPORATE SERVICES', 'HARBOR COMPLIANCE', 'CAPITOL SERVICES', 'VCORP SERVICES', 'URS AGENTS',
    'CORPORATE CREATIONS NETWORK', 'NATIONAL CORPORATE RESEARCH', 'PARACORP', 'REPUBLIC REGISTERED AGENT',
    'A REGISTERED AGENT',
}
PERSONISH = re.compile(r'\b(C\s*/\s*O|CARE OF|ATTN|ATTENTION|ESQ|ESQUIRE|MR|MRS|MS|DR|JR|SR|II|III|IV|TRUSTEE|ESTATE OF)\b\.?|%', re.I)
ADDRESSISH = re.compile(r'\b\d{5}(-\d{4})?\b|\bP\.?\s?O\.?\s*BOX\b|\b\d+\s+\w+.*\b(ST|STREET|AVE|AVENUE|RD|ROAD|DR|DRIVE|BLVD|HWY|HIGHWAY|'
                        r'LN|LANE|PIKE|WAY|CT|COURT|PL|PLACE|PKWY|SUITE|STE|FLOOR)\b|\d', re.I)
STATE_AGENT = re.compile(r'SECRETARY OF STATE', re.I)


DESIGNATOR_WORDS = {'LLC', 'INC', 'INCORPORATED', 'CORP', 'CORPORATION', 'COMPANY', 'CO', 'LP', 'LLP', 'PLLC', 'PSC', 'PC',
                    'LTD', 'LIMITED', 'LLLP', 'NA'}


def _core(name):
    """Name words without punctuation, single letters merged ("C T" -> "CT"), no leading THE, no trailing designators."""
    words = re.sub(r'[^A-Z ]', ' ', name.upper().replace('.', ' ')).split()
    out, prev_single = [], False
    for w in words:
        if len(w) == 1 and prev_single:
            out[-1] += w                      # "C T" -> "CT"
        else:
            out.append(w)
        prev_single = len(w) == 1
    out = [w for w in out if w != 'AND']
    if out and out[0] == 'THE':
        out = out[1:]
    while out and out[-1] in DESIGNATOR_WORDS:
        out.pop()
    return out


def _acronym(tok):
    return 2 <= len(tok) <= 5 and not re.search(r'[AEIOU]', tok)


def agent_kind(name):
    """'state', 'entity' or 'withheld' (individual, named after a person, or unclear). None when there is no agent."""
    n = re.sub(r'\s+', ' ', (name or '')).strip()
    if not n:
        return None
    if STATE_AGENT.search(n):
        return 'state'
    if PERSONISH.search(n) or ADDRESSISH.search(n):
        return 'withheld'
    if not STRONG.search(n):
        return 'withheld'
    core = _core(n)
    if not core:
        return 'withheld'
    if ' '.join(core) in KNOWN_AGENT_FIRMS or all(_acronym(w) for w in core):
        return 'entity'
    return 'withheld'


# Only these KY SOS fields may be published. Anything else (a future agent address, officer address ...) is dropped.
REGISTRY_PUBLIC_KEYS = {'org_number', 'legal_name', 'type', 'status', 'standing', 'home_state', 'filed', 'authority',
                        'last_annual_report', 'office_city', 'agent', 'agent_kind', 'agent_is_state', 'url', 'officers',
                        'hidden_admin', 'archived', 'pulled', '_withheld', '_suppression'}


def public_registry_record(r):
    """One KY SOS record as it may be published."""
    out = {k: v for k, v in (r or {}).items() if k in REGISTRY_PUBLIC_KEYS}
    raw = r.get('agent') if isinstance(r.get('agent'), str) else None
    kind = agent_kind(raw.split(' / ')[0] if raw else None)
    if kind is None and r.get('agent_kind') == 'withheld':
        kind = 'withheld'           # already withheld in an earlier build: stays withheld
    if kind is None and r.get('agent_is_state'):
        kind = 'state'
    out['agent_kind'] = kind
    out['agent'] = raw.split(' / ')[0].strip() if kind == 'entity' else ('Kentucky Secretary of State' if kind == 'state' else None)
    out['agent_is_state'] = kind == 'state'
    return out


def public_registry(reg):
    """registry.json as it may be published (by_name -> {name, checked, ky: [records]})."""
    reg = copy.deepcopy(reg or {})
    for entry in (reg.get('by_name') or {}).values():
        entry['ky'] = [public_registry_record(r) for r in (entry.get('ky') or [])]
    reg['agent_rule'] = ('Registered agents are shown by name only when the name is clearly a company or other legal entity. '
                         'Individuals, and any agent we cannot classify with confidence, are not shown. Agent addresses are never kept. '
                         'A registered agent only receives legal papers; it does not own, control or run the company.')
    return reg


def registry_problems(reg):
    """Agent values that must not be public. Returns a list of (org_number, reason); never the value."""
    bad = []
    for entry in (reg.get('by_name') or {}).values():
        for r in entry.get('ky') or []:
            a = r.get('agent')
            if extra := set(r) - REGISTRY_PUBLIC_KEYS:
                bad.append((r.get('org_number'), 'unlisted fields: ' + ', '.join(sorted(extra))))
            if a and agent_kind(a) not in ('entity', 'state'):
                bad.append((r.get('org_number'), 'agent name that is not clearly a legal entity'))
            if a and r.get('agent_kind') == 'withheld':
                bad.append((r.get('org_number'), 'agent marked withheld but a name is present'))
    return bad


# ------------------------------------------------------------------ D6: suppressions ----
ACTIVE = {'temporary', 'confirmed'}


def load_suppressions(path=None):
    try:
        d = json.load(open(path or SUPPRESSIONS, encoding='utf-8'))
    except FileNotFoundError:
        return []
    return [s for s in d.get('items', []) if s.get('status') in ACTIVE]


def _matches(obj, match):
    v = obj.get(match['key'])
    return v is not None and str(v) == str(match['value'])


def apply_suppressions(data, fname, items):
    """Apply active suppressions for file `fname` to parsed JSON `data` in place. Returns {id: count}."""
    todo = [s for s in items if s.get('status') in ACTIVE and s.get('match', {}).get('file') in (fname, '*')]
    counts = {s['id']: 0 for s in todo}
    if not todo:
        return counts

    def walk(node):
        if isinstance(node, list):
            keep = []
            for x in node:
                tgt = x.get('properties', x) if isinstance(x, dict) else None
                drop = False
                if isinstance(tgt, dict):
                    for s in todo:
                        if _matches(tgt, s['match']):
                            counts[s['id']] += 1
                            if s['scope'] == 'record':
                                drop = True
                            else:
                                for f in s['fields']:
                                    if f in tgt:
                                        tgt[f] = None
                                tgt['_withheld'] = sorted(set(tgt.get('_withheld', [])) | set(s['fields'])) or None
                                tgt['_suppression'] = s['id']
                if not drop:
                    walk(x)
                    keep.append(x)
            node[:] = keep
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)

    walk(data)
    return counts


def validate(items):
    errs = []
    for s in items:
        for k in ('id', 'scope', 'match', 'status', 'received'):
            if k not in s:
                errs.append(f'{s.get("id", "?")}: missing {k}')
        if s.get('scope') not in ('field', 'record'):
            errs.append(f'{s.get("id")}: scope must be field or record')
        if s.get('scope') == 'field' and not s.get('fields'):
            errs.append(f'{s.get("id")}: field scope needs fields')
        for w in s.get('archive_withhold') or []:
            if not w.get('source'):
                errs.append(f'{s.get("id")}: archive_withhold needs a source')
        if not {'file', 'key', 'value'} <= set(s.get('match', {})):
            errs.append(f'{s.get("id")}: match needs file, key, value')
    return errs


# Raw EPA files that carry named contacts for water systems and TRI facilities (administrator names, contact
# e-mails, phone and fax numbers, contact address lines). The site never shows these fields, so the raw files are
# kept out of the public archive (SHA-256 only in manifest.json). EPA contact correction, 2026-11-29.
CONTACT_FILES = (
    ('echo-sdwa', 'SDWA_latest_downloads.zip'),   # SDWA_PUB_WATER_SYSTEMS.csv: ADMIN_NAME, EMAIL_ADDR, PHONE_NUMBER...
    ('envirofacts', 'sdwis-city-*.json'),          # WATER_SYSTEM rows: admin_name, email_addr, phone_number...
    ('envirofacts', 'sdwis-ws-*.json'),
    ('envirofacts', 'tri-*.json'),                 # tri_facility rows: asgn_public_contact, ..._email, ..._phone
)
CONTACT_REASON = 'raw EPA file with named contact details; SHA-256 recorded only (EPA contact correction, 2026-11-29)'


def archive_withheld(source, name, items=None):
    """Reason string if this raw file must not enter the public archive (EPA contact files, or an active
    suppression), else None. Raw files are never edited; a whole file is either published unmodified or withheld
    (SHA-256 only)."""
    if any(source == s and fnmatch.fnmatch(name, f) for s, f in CONTACT_FILES):
        return CONTACT_REASON
    items = load_suppressions() if items is None else items
    for s in items:
        if s.get('status') not in ACTIVE:
            continue
        for w in s.get('archive_withhold') or []:
            if fnmatch.fnmatch(source, w.get('source', '')) and fnmatch.fnmatch(name, w.get('file', '*')):
                return f'withheld by privacy suppression {s["id"]}'
    return None


def _wanted(name, items):
    return name == 'registry.json' or any(s.get('status') in ACTIVE and s.get('match', {}).get('file') in (name, '*') for s in items)


def public_files(dirs):
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for base, _, files in os.walk(d):
            for f in files:
                if f.endswith(('.json', '.geojson')):
                    yield os.path.join(base, f)


def apply_dirs(dirs, items=None, log=print):
    items = load_suppressions() if items is None else items
    if errs := validate(items):
        raise SystemExit('suppressions.json is invalid: ' + '; '.join(errs))
    total = {s['id']: 0 for s in items}
    holds = source_holds.load()
    held = 0
    for p in public_files(dirs):
        name = os.path.basename(p)
        if not holds and not _wanted(name, items):
            continue
        data = json.load(open(p, encoding='utf-8'))
        changed = False
        if holds:
            h = source_holds.scrub_file(data, holds)
            held += h
            changed = changed or h > 0
        if not _wanted(name, items):
            if changed:
                json.dump(data, open(p, 'w', encoding='utf-8'), separators=(',', ':'))
            continue
        if name == 'registry.json':
            data, changed = public_registry(data), True
        c = apply_suppressions(data, name, items)
        for k, v in c.items():
            total[k] += v
        if changed or any(c.values()):
            json.dump(data, open(p, 'w', encoding='utf-8'), separators=(',', ':'))
    for k, v in total.items():
        log(f'suppression {k}: {v} record(s) {"matched" if v else "NOT FOUND (check the match)"}')
    for x in holds:
        log(f'source hold {x["id"]}: active ({held} held-source item(s) removed this pass)')
    return total


def check_dirs(dirs, items=None):
    """Problems left in public files after apply: registry agents, and any active suppression still matching
    with its fields present. Returns a list of strings without record values."""
    items = load_suppressions() if items is None else items
    probs = []
    holds = source_holds.load()
    for p in public_files(dirs):
        name = os.path.basename(p)
        if not holds and not _wanted(name, items):
            continue
        data = json.load(open(p, encoding='utf-8'))
        if holds and (left := source_holds.problems(data, holds)):
            probs.append(f'{name}: {len(left)} item(s) from a source on hold (first at {left[0]})')
        if not _wanted(name, items):
            continue
        if name == 'registry.json':
            probs += [f'{name}: KY org {o}: {why}' for o, why in registry_problems(data)]
        probe = copy.deepcopy(data)
        before = json.dumps(probe, sort_keys=True)
        apply_suppressions(probe, name, items)
        if json.dumps(probe, sort_keys=True) != before:
            probs.append(f'{name}: an active suppression is not applied')
    return probs


def main(argv):
    if len(argv) < 2 or argv[0] not in ('apply', 'check'):
        print(__doc__)
        return 2
    if argv[0] == 'apply':
        apply_dirs(argv[1:])
        return 0
    probs = check_dirs(argv[1:])
    for p in probs:
        print(('' if os.environ.get('TPC_TEST') else '::error ') + f'title=Privacy check::{p}')
    print(f'Privacy check: {len(probs)} problem(s).' if probs else 'Privacy check passed.')
    return 1 if probs else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
