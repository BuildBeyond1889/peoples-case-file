"""UK reference index built from Companies House bulk products (separate SQLite file: uk_index.sqlite).

TPC is US-first. The UK index is a *lookup table*, not part of the canonical graph: millions of UK
companies sit here so the engine can recognise any UK name or number instantly. Only companies tied to a
US investigation are promoted into canonical TPC entities (see discover.py).

Products
  Company data (BasicCompanyDataAsOneFile, monthly CSV): number, name, category, status, country of
  origin, incorporation/dissolution dates, SIC codes, up to 10 previous names with change dates, registered
  office town/postcode/country (company offices, not homes).
  PSC snapshot (daily JSON lines, 33 parts): persons with significant control.
    - corporate entities and other registrable legal persons: kept in full (name, registration number,
      place registered, legal form, natures of control, notified/ceased dates)
    - individuals: NOT stored by name in the index. Only counts and natures of control per company. Names
      of individual PSCs are read from the API only for promoted companies, and only in their control role.
    - statements ("no registrable person", "details not confirmed"...) and exemptions: kept.
Snapshots are compared row by row (hash), so every new, changed and ceased record is logged with the
snapshot date in *_change tables. Nothing is overwritten without a change row.

Licence: Open Government Licence v3.0 (attribution: "Contains public sector information licensed under the
Open Government Licence v3.0", source Companies House).
"""
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sqlite3
import zipfile

from . import normalize as N

SCHEMA = """
CREATE TABLE IF NOT EXISTS import (product TEXT, snapshot TEXT, part TEXT, sha256 TEXT, rows INTEGER, status TEXT, started TEXT, finished TEXT,
  PRIMARY KEY (product, snapshot, part));
CREATE TABLE IF NOT EXISTS uk_company (
  number TEXT PRIMARY KEY, name TEXT, legal TEXT, core TEXT, category TEXT, status TEXT, country_of_origin TEXT,
  incorporated TEXT, dissolved TEXT, sic TEXT, previous TEXT, office_town TEXT, office_postcode TEXT, office_country TEXT,
  first_seen TEXT, last_seen TEXT, hash TEXT);
CREATE INDEX IF NOT EXISTS uk_company_legal ON uk_company(legal);
CREATE INDEX IF NOT EXISTS uk_company_core ON uk_company(core);
CREATE TABLE IF NOT EXISTS uk_prev_name (number TEXT, name TEXT, legal TEXT, changed TEXT, PRIMARY KEY (number, legal, changed));
CREATE INDEX IF NOT EXISTS uk_prev_legal ON uk_prev_name(legal);
CREATE TABLE IF NOT EXISTS uk_company_change (number TEXT, snapshot TEXT, change TEXT, fields TEXT);
CREATE TABLE IF NOT EXISTS psc (
  company TEXT NOT NULL, psc_id TEXT NOT NULL, kind TEXT NOT NULL,
  name TEXT, legal TEXT, reg_number TEXT, place_registered TEXT, country_registered TEXT, legal_form TEXT, legal_authority TEXT,
  natures TEXT, notified_on TEXT, ceased_on TEXT, statement TEXT,
  first_seen TEXT, last_seen TEXT, hash TEXT,
  PRIMARY KEY (company, psc_id));
CREATE INDEX IF NOT EXISTS psc_reg ON psc(reg_number);
CREATE INDEX IF NOT EXISTS psc_legal ON psc(legal);
CREATE TABLE IF NOT EXISTS psc_individuals (       -- counts only; no names
  company TEXT PRIMARY KEY, active INTEGER, ceased INTEGER, natures TEXT, last_seen TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS psc_ind_stage (snapshot TEXT, company TEXT, active INTEGER, ceased INTEGER, natures TEXT, PRIMARY KEY (snapshot, company));
CREATE TABLE IF NOT EXISTS psc_change (company TEXT, psc_id TEXT, snapshot TEXT, change TEXT, old_hash TEXT, new_hash TEXT);
CREATE INDEX IF NOT EXISTS psc_change_company ON psc_change(company);
"""

INDIVIDUAL_KINDS = ('individual-person-with-significant-control', 'individual-beneficial-owner',
                    'super-secure-person-with-significant-control', 'super-secure-beneficial-owner')
ENTITY_KINDS = ('corporate-entity-person-with-significant-control', 'legal-person-person-with-significant-control',
                'corporate-entity-beneficial-owner', 'legal-person-beneficial-owner')

# How each nature of control is described, without turning a band into an exact percentage.
NATURE_PLAIN = [
    (r'ownership-of-shares-75-to-100-percent', 'holds 75-100% of shares (a band, not an exact figure)'),
    (r'ownership-of-shares-50-to-75-percent', 'holds more than 50% and up to 75% of shares (band)'),
    (r'ownership-of-shares-25-to-50-percent', 'holds more than 25% and up to 50% of shares (band)'),
    (r'voting-rights-75-to-100-percent', 'holds 75-100% of voting rights (band)'),
    (r'voting-rights-50-to-75-percent', 'holds more than 50% and up to 75% of voting rights (band)'),
    (r'voting-rights-25-to-50-percent', 'holds more than 25% and up to 50% of voting rights (band)'),
    (r'right-to-appoint-and-remove-directors', 'can appoint or remove a majority of the board'),
    (r'right-to-appoint-and-remove-members', 'can appoint or remove a majority of members'),
    (r'right-to-share-surplus-assets-75-to-100-percent', 'right to 75-100% of surplus assets on winding up (LLP band)'),
    (r'right-to-share-surplus-assets-50-to-75-percent', 'right to more than 50% and up to 75% of surplus assets (LLP band)'),
    (r'right-to-share-surplus-assets-25-to-50-percent', 'right to more than 25% and up to 50% of surplus assets (LLP band)'),
    (r'significant-influence-or-control', 'has significant influence or control (no share figure)'),
]


def plain_natures(natures):
    out = []
    for n in natures or []:
        txt = next((p for pat, p in NATURE_PLAIN if pat in n), n)
        if '-as-trust' in n:
            txt += ' (as a trustee)'
        elif '-as-firm' in n:
            txt += ' (as a firm member)'
        out.append(txt)
    return out


def control_class(kind, natures):
    """Reported classification, never flattened to 'parent'."""
    ns = ' '.join(natures or [])
    if kind in INDIVIDUAL_KINDS:
        return 'individual_psc'
    if kind.startswith('legal-person'):
        return 'relevant_legal_entity'
    if kind.startswith('corporate-entity'):
        if 'ownership-of-shares-75-to-100' in ns or 'ownership-of-shares-50-to-75' in ns or 'surplus-assets-75-to-100' in ns \
                or 'surplus-assets-50-to-75' in ns or 'voting-rights-75-to-100' in ns or 'voting-rights-50-to-75' in ns:
            return 'majority_corporate_psc'          # majority control band reported; not the same as "parent" in accounts
        if 'ownership-of-shares' in ns or 'surplus-assets' in ns or 'voting-rights' in ns:
            return 'corporate_shareholder_psc'
        if 'significant-influence' in ns or 'right-to-appoint' in ns:
            return 'influence_or_control_psc'
        return 'corporate_psc_unclassified'
    return 'unknown_control'


def uk_number(v):
    """Normalise a UK company number: upper case, no spaces, 8 characters (zero-padded when numeric)."""
    if not v:
        return None
    v = re.sub(r'\s+', '', str(v)).upper()
    if not v:
        return None
    if v.isdigit():
        return v.zfill(8)
    m = re.fullmatch(r'([A-Z]{2})(\d{1,6})', v)
    if m:
        return m.group(1) + m.group(2).zfill(6)
    return v


def _h(obj):
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class UKIndex:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute('PRAGMA journal_mode=WAL')

    # ---------------- PSC ----------------
    def import_psc_part(self, path, snapshot, log=print):
        """Import one PSC part. Re-importing the same part is a no-op; a crashed part is redone in one transaction."""
        part = os.path.basename(path)
        done = self.db.execute("SELECT status FROM import WHERE product='psc' AND snapshot=? AND part=?", (snapshot, part)).fetchone()
        if done and done['status'] == 'done':
            return 0
        from .download import sha256
        started = _now()
        rows = 0
        indiv = {}
        with self.db:                                   # one transaction per part: all or nothing
            with zipfile.ZipFile(path) as z:
                for member in z.namelist():
                    with z.open(member) as raw:
                        for line in io.TextIOWrapper(raw, encoding='utf-8'):
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                rec = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            rows += 1
                            self._psc_row(rec, snapshot, indiv)
            for company, agg in indiv.items():   # staged per snapshot; a company split across parts is summed, compared in finalize_psc
                prev = self.db.execute('SELECT active, ceased, natures FROM psc_ind_stage WHERE snapshot=? AND company=?', (snapshot, company)).fetchone()
                nat = set(x for x in agg['natures'] if x) | set(json.loads(prev['natures']) if prev else [])
                self.db.execute('INSERT OR REPLACE INTO psc_ind_stage VALUES (?,?,?,?,?)',
                                (snapshot, company, agg['active'] + (prev['active'] if prev else 0), agg['ceased'] + (prev['ceased'] if prev else 0),
                                 json.dumps(sorted(nat))))
            self.db.execute('INSERT OR REPLACE INTO import VALUES (?,?,?,?,?,?,?,?)',
                            ('psc', snapshot, part, sha256(path), rows, 'done', started, _now()))
        log(f'PSC {part}: {rows} rows')
        return rows

    def _earlier_psc(self, snapshot):
        if not hasattr(self, '_earlier'):
            self._earlier = {}
        if snapshot not in self._earlier:
            self._earlier[snapshot] = bool(self.db.execute(
                "SELECT 1 FROM import WHERE product='psc' AND status='done' AND snapshot<? LIMIT 1", (snapshot,)).fetchone())
        return self._earlier[snapshot]

    def finalize_psc(self, snapshot, log=print):
        """After every part of a snapshot is in: compare staged individual counts with the previous snapshot, then
        mark ceased any corporate PSC row that vanished from the register without a cessation date."""
        earlier = self._earlier_psc(snapshot)
        n_changed = 0
        with self.db:
            for r in self.db.execute('SELECT * FROM psc_ind_stage WHERE snapshot=?', (snapshot,)).fetchall():
                agg = {'active': r['active'], 'ceased': r['ceased'], 'natures': json.loads(r['natures'])}
                h = _h(agg)
                old = self.db.execute('SELECT hash FROM psc_individuals WHERE company=?', (r['company'],)).fetchone()
                if old and old['hash'] == h:
                    self.db.execute('UPDATE psc_individuals SET last_seen=? WHERE company=?', (snapshot, r['company']))
                    continue
                if old or earlier:
                    self.db.execute('INSERT INTO psc_change VALUES (?,?,?,?,?,?)', (r['company'], '*individuals*', snapshot, 'changed' if old else 'new', old['hash'] if old else None, h))
                    n_changed += 1
                self.db.execute('INSERT OR REPLACE INTO psc_individuals VALUES (?,?,?,?,?,?)',
                                (r['company'], agg['active'], agg['ceased'], json.dumps(agg['natures']), snapshot, h))
            gone = 0
            if earlier:
                for r in self.db.execute('SELECT company, psc_id, hash FROM psc WHERE last_seen<?', (snapshot,)).fetchall():
                    self.db.execute('INSERT INTO psc_change VALUES (?,?,?,?,?,?)', (r['company'], r['psc_id'], snapshot, 'missing_from_snapshot', r['hash'], None))
                    gone += 1
            self.db.execute('DELETE FROM psc_ind_stage WHERE snapshot=?', (snapshot,))
            self.db.execute("INSERT OR REPLACE INTO import VALUES ('psc', ?, '*finalized*', NULL, NULL, 'done', ?, ?)", (snapshot, _now(), _now()))
        log(f'PSC snapshot {snapshot} finalized: {n_changed} companies with changed individual counts, {gone} corporate rows missing from the register')

    def _psc_row(self, rec, snapshot, indiv):
        company = uk_number(rec.get('company_number'))
        d = rec.get('data') or {}
        kind = d.get('kind') or ''
        if not company or kind.startswith('totals#'):
            return
        natures = [x for x in (d.get('natures_of_control') or []) if x]
        if kind in INDIVIDUAL_KINDS:
            a = indiv.setdefault(company, {'active': 0, 'ceased': 0, 'natures': set()})
            a['ceased' if d.get('ceased_on') else 'active'] += 1
            a['natures'].update(natures)
            return
        psc_id = ((d.get('links') or {}).get('self') or '').rstrip('/').rsplit('/', 1)[-1] or _h(d)[:16]
        ident = d.get('identification') or {}
        row = {
            'kind': kind, 'name': d.get('name'), 'legal': N.legal_key(d.get('name')) if d.get('name') else None,
            'reg_number': (ident.get('registration_number') or '').strip() or None,
            'place_registered': ident.get('place_registered'), 'country_registered': ident.get('country_registered'),
            'legal_form': ident.get('legal_form'), 'legal_authority': ident.get('legal_authority'),
            'natures': json.dumps(natures), 'notified_on': d.get('notified_on'), 'ceased_on': d.get('ceased_on'),
            'statement': d.get('statement') or (json.dumps(d.get('exemptions')) if d.get('exemptions') else None),
        }
        if row['reg_number'] and N.jurisdiction(row['country_registered'] or row['place_registered']) == 'GB':
            row['reg_number'] = uk_number(row['reg_number'])
        h = _h(row)
        old = self.db.execute('SELECT hash FROM psc WHERE company=? AND psc_id=?', (company, psc_id)).fetchone()
        if old and old['hash'] == h:
            self.db.execute('UPDATE psc SET last_seen=? WHERE company=? AND psc_id=?', (snapshot, company, psc_id))
            return
        if old:
            self.db.execute('INSERT INTO psc_change VALUES (?,?,?,?,?,?)', (company, psc_id, snapshot, 'changed', old['hash'], h))
            self.db.execute('UPDATE psc SET kind=?, name=?, legal=?, reg_number=?, place_registered=?, country_registered=?, legal_form=?, '
                            'legal_authority=?, natures=?, notified_on=?, ceased_on=?, statement=?, last_seen=?, hash=? WHERE company=? AND psc_id=?',
                            (*row.values(), snapshot, h, company, psc_id))
        else:
            if self._earlier_psc(snapshot):
                self.db.execute('INSERT INTO psc_change VALUES (?,?,?,?,?,?)', (company, psc_id, snapshot, 'new', None, h))
            self.db.execute('INSERT INTO psc VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (company, psc_id, *row.values(), snapshot, snapshot, h))

    # ---------------- company data ----------------
    def import_company_csv(self, path, snapshot, log=print):
        part = os.path.basename(path)
        done = self.db.execute("SELECT status FROM import WHERE product='company' AND snapshot=? AND part=?", (snapshot, part)).fetchone()
        if done and done['status'] == 'done':
            return 0
        from .download import sha256
        started, rows = _now(), 0
        first_import = not self.db.execute("SELECT 1 FROM import WHERE product='company' AND status='done' LIMIT 1").fetchone()
        with self.db:
            with zipfile.ZipFile(path) as z:
                for member in z.namelist():
                    with z.open(member) as raw:
                        rd = csv.reader(io.TextIOWrapper(raw, encoding='utf-8', errors='replace', newline=''))
                        head = [h.strip() for h in next(rd)]
                        for vals in rd:
                            r = dict(zip(head, vals))
                            rows += 1
                            self._company_row(r, snapshot, first_import)
            self.db.execute('INSERT OR REPLACE INTO import VALUES (?,?,?,?,?,?,?,?)',
                            ('company', snapshot, part, sha256(path), rows, 'done', started, _now()))
        log(f'Company data {part}: {rows} rows')
        return rows

    def _company_row(self, r, snapshot, first_import):
        num = uk_number(r.get('CompanyNumber'))
        if not num:
            return
        g = lambda k: (r.get(k) or '').strip() or None
        prev = []
        for i in range(1, 11):
            nm = g(f'PreviousName_{i}.CompanyName')
            if nm:
                prev.append({'name': nm, 'changed': _iso(g(f'PreviousName_{i}.CONDATE'))})
        row = {'name': g('CompanyName'), 'legal': N.legal_key(g('CompanyName') or ''), 'core': N.core_key(g('CompanyName') or ''),
               'category': g('CompanyCategory'), 'status': g('CompanyStatus'), 'country_of_origin': g('CountryOfOrigin'),
               'incorporated': _iso(g('IncorporationDate')), 'dissolved': _iso(g('DissolutionDate')),
               'sic': json.dumps([g(f'SICCode.SicText_{i}') for i in range(1, 5) if g(f'SICCode.SicText_{i}')]),
               'previous': json.dumps(prev), 'office_town': g('RegAddress.PostTown'), 'office_postcode': g('RegAddress.PostCode'),
               'office_country': g('RegAddress.Country')}
        h = _h(row)
        old = self.db.execute('SELECT * FROM uk_company WHERE number=?', (num,)).fetchone()
        if old and old['hash'] == h:
            self.db.execute('UPDATE uk_company SET last_seen=? WHERE number=?', (snapshot, num))
            return
        if old:
            changed = {k: [old[k], v] for k, v in row.items() if old[k] != v and k not in ('legal', 'core')}
            self.db.execute('INSERT INTO uk_company_change VALUES (?,?,?,?)', (num, snapshot, 'changed', json.dumps(changed)))
            self.db.execute(f"UPDATE uk_company SET {', '.join(k + '=?' for k in row)}, last_seen=?, hash=? WHERE number=?",
                            (*row.values(), snapshot, h, num))
        else:
            if not first_import:
                self.db.execute('INSERT INTO uk_company_change VALUES (?,?,?,?)', (num, snapshot, 'new', None))
            self.db.execute('INSERT INTO uk_company VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (num, *row.values(), snapshot, snapshot, h))
        for p in prev:                                     # previous names accumulate; never deleted
            self.db.execute('INSERT OR IGNORE INTO uk_prev_name VALUES (?,?,?,?)', (num, p['name'], N.legal_key(p['name']), p['changed']))

    # ---------------- lookups ----------------
    def company(self, number):
        r = self.db.execute('SELECT * FROM uk_company WHERE number=?', (uk_number(number),)).fetchone()
        return dict(r) if r else None

    def by_name(self, name):
        legal = N.legal_key(name)
        nums = [r[0] for r in self.db.execute('SELECT number FROM uk_company WHERE legal=?', (legal,))]
        nums += [r[0] for r in self.db.execute('SELECT number FROM uk_prev_name WHERE legal=?', (legal,)) if r[0] not in nums]
        return nums

    def controllers(self, number):
        """Registrable non-individual PSCs of a UK company (current and ceased), plus individual counts and statements."""
        num = uk_number(number)
        ents = [dict(r) for r in self.db.execute('SELECT * FROM psc WHERE company=? ORDER BY notified_on', (num,))]
        ind = self.db.execute('SELECT * FROM psc_individuals WHERE company=?', (num,)).fetchone()
        return ents, (dict(ind) if ind else None)

    def controlled_by(self, reg_number=None, name=None):
        """UK companies where an entity is a registered corporate PSC (by UK number, or exact legal name)."""
        rows = []
        if reg_number:
            rows += [dict(r) for r in self.db.execute('SELECT * FROM psc WHERE reg_number=?', (uk_number(reg_number),))]
        if name:
            rows += [dict(r) for r in self.db.execute('SELECT * FROM psc WHERE legal=?', (N.legal_key(name),)) if dict(r) not in rows]
        return rows

    def stats(self):
        q = lambda s: self.db.execute(s).fetchone()[0]
        return {'uk_companies': q('SELECT COUNT(*) FROM uk_company'), 'previous_names': q('SELECT COUNT(*) FROM uk_prev_name'),
                'psc_entities': q("SELECT COUNT(*) FROM psc WHERE kind NOT LIKE '%statement%' AND kind NOT LIKE 'exemptions%'"),
                'psc_statements': q("SELECT COUNT(*) FROM psc WHERE kind LIKE '%statement%' OR kind LIKE 'exemptions%'"),
                'companies_with_individual_pscs': q('SELECT COUNT(*) FROM psc_individuals'),
                'psc_changes': q('SELECT COUNT(*) FROM psc_change'), 'company_changes': q('SELECT COUNT(*) FROM uk_company_change'),
                'imports': [dict(r) for r in self.db.execute("SELECT product, snapshot, COUNT(*) parts, SUM(rows) rows FROM import WHERE status='done' AND part!='*finalized*' GROUP BY 1, 2")],
                'finalized': [r[0] for r in self.db.execute("SELECT snapshot FROM import WHERE part='*finalized*'")]}


def _iso(v):
    if not v:
        return None
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', v)
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else v
