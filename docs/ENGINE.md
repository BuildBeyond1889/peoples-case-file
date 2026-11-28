# The corporate identity engine (World Tree foundation)

**Goal (Lu, Nov 27 2026):** type any company name and get its whole documented existence: who it is, who owns it, what it owns, where it operates, what it did, and which court cases it's in. One engine for every company (public, private, foreign, subsidiary), not a hand-built profile per company.

**Scope (Lu, Nov 27 2026): US first.** TPC investigates American companies, facilities and communities. Foreign registries are used only to follow the ownership of US companies across borders, never to become a general foreign-company database. The UK index is a lookup table. Foreign companies become TPC entities only when a documented link ties them to a US chain.

**Status:**
- Phase 1 (identity, first sources, dated relationships) is done.
- Phase 2 (national SEC, Companies House bulk + PSC, EDGAR filer names, cross-border crawler, website data contract) is done. See "Phase 2" below.
- The website doesn't use it yet. That's the next phase.

## How it works

```
name → candidates (with reasons) → one TPC ID → every source's records → relationships with dates → tree + coverage
```

1. **Each real company gets one permanent ID**, like `TPC-00000074`. Official IDs hang off it: LEI, SEC CIK, MSHA operator/controller/mine ID, KY Secretary of State number, UK company number, EPA FRS and TRI IDs. Each official ID keeps who issued it, the jurisdiction, its dates, the source and how it was verified.
2. **Every source plugs in the same way** (`engine/sources/`). A source turns its data into standard records. The matcher attaches each record to an entity. A new source therefore helps every company it touches at once, with no per-company code.
3. **Relationships are typed, dated and sourced:** subsidiary of, controlled by, operated by, reported parent, 5%+ owner report, permit held by, and others. Each one keeps its start, end, the date the source said it, evidence link, confidence and verification. Unknown dates stay unknown; they're never filled in.
4. **History comes from those dates.** "Who controlled this mine in 2005?" uses only links valid in 2005, never today's owner.
5. **Coverage per entity, for every source:** found / searched, nothing returned / not searched yet / unavailable / withheld / not disclosed / history unavailable. Finding nothing is never presented as proof that nothing exists.

## Matching rules (`engine/resolve.py`, version `tpc-match-1.0`)

| Class | When | What happens |
|---|---|---|
| verified | Same official ID already in the registry | Attached automatically |
| strong | Same legal name (legal form kept: LLC ≠ Inc, "(UK) Ltd" ≠ "(US) LP"), no contradictions, plus one corroborating fact: same jurisdiction of formation, both tied to the same state (operates / registered there), the registered address is in the formation state, or the name comes from the same registry as the entity's ID (EDGAR) | Attached automatically, but only if it's the only strong candidate |
| probable | Same legal name, nothing corroborating | New entity plus a "possibly the same" pair for review |
| possible | Same name without the legal form, or a very similar name | New entity plus a review pair |
| rejected | A contradiction: a different ID in the same scheme, a different jurisdiction of formation, a different legal form, or a different kind (company vs. person vs. mine) | Kept apart |

- **Why same legal name + same jurisdiction counts as strong:** a registry won't register two live companies with the same name. It can still be wrong across time, because names get reused after dissolution, so it's "strong", not "verified".
- **Never used as evidence of sameness:** a shared registered agent (e.g. C T Corporation System), a shared address, or a shared officer.
- **People** (MSHA individual controllers, UK persons with significant control, SEC insiders) are never matched by name. MSHA individuals are matched only by their MSHA ID. Insiders and persons with significant control are kept as filed, in their corporate role, on the company record. No person profiles get built.
- **Merges never delete anything.** A merge only points one entity at another, and `unmerge` restores it. Both are written to the audit table. A person's decision (`confirm`) is never overridden by a later run.
- **Rebuilds don't duplicate:** a record seen before keeps its entity.

## Sources now

| Plug-in | From | What it adds | Limits (also stored in each plug-in's `META`) |
|---|---|---|---|
| `sec` | `publish/sec` (home collector) | CIK, former names with dates, incorporation state, HQ, Exhibit 21 subsidiaries, 13D/13G filers, insiders as filed, Exhibit 95 mine IDs | Current filers only; Exhibit 21 lists only "significant" subsidiaries |
| `gleif` | the site's `parents.json`, plus live API (cached) | LEI, direct/ultimate parents or the stated reason not reported, UK company number via `registeredAt` RA000585 | Only entities that hold an LEI |
| `msha` | the site's `mines.geojson`, `families.json` | Mine IDs, operator and controller history with dates, KY permit holders with issue dates, inferred EPA site matches (labelled inferred) | Harlan pilot loaded; MSHA files are national |
| `epa` | the site's `facilities.geojson`, `tri.geojson` | FRS facilities, compliance facts, TRI parents (self-reported, medium confidence) | Pilot areas; ECHO doesn't reliably name owners |
| `ky_sos` | the site's `registry.json` | KY number, home state, status, standing, agent, officers as filed | Looked up only for pilot mine companies |
| `uk_ch` | live Companies House API | Company number, name history, status, corporate persons with significant control | **Needs a free API key** in `private/settings.ini` as `COMPANIES_HOUSE_KEY` |

**Public companies get the most:** SEC gives them CIK, history, subsidiaries, owners and officers. Next SEC plug-ins: XBRL company facts, 10-K Item 3 "Legal Proceedings" (lawsuits the company itself discloses, including foreign ones), and 8-K events.

## Running it (Lu's PC, from the `repo` folder)

```
python -m engine build                 # ~all SEC companies + pilot data → E:\pcf-data\engine\tpc.sqlite
python -m engine search Bluegrass Natural Resources
python -m engine show TPC-00000074
python -m engine when TPC-00000074 2015-06-01
python -m engine discover TPC-00000074 # live GLEIF (+ Companies House with a key)
python -m engine confirm TPC-A TPC-B "same company: <why>"
python -m engine unmerge TPC-B "<why>"
python -m unittest discover -s engine/tests          # unit tests
set TPC_BENCH=1 & python -m unittest discover -s engine/tests   # + real-company benchmark
```

The SQLite file is the source of truth for TPC IDs. Keep it on the data drive and back it up. Python standard library only, as with the rest of the project.

## Benchmark (real companies, `engine/tests/test_engine.py`)

- **Bluegrass Natural Resources LLC:** MSHA operator, KY registration and LEI resolve to one entity (formed in US-DE). Bluegrass Natural Resources, **Inc.** stays a different company.
- **Javelin Global Commodities (UK) Ltd:** the LEI and the MSHA controller are a *probable* pair, not merged, because nothing besides the name connects them yet. Ownership shows as **withheld** ("parent kept private"). The UK company number 09489516 comes from GLEIF, ready for Companies House.
- **Industrial Minerals Group / INMET Mining:** MSHA IDs joined to KY registrations showing Inactive, Bad standing.
- **Chevron → Unocal:** Union Oil Company of California and Unocal Corporation are separate entities linked to Chevron by its Exhibit 21, with the filing link and an unknown start date. ChevronTexaco is kept as a former name with dates.
- **Meta:** not listed as its own subsidiary (the exhibit heading is skipped).
- **False positives:** "(UK) Ltd" vs "(US) LP", a shared registered agent, two LEIs with one name, two jurisdictions with one name, and person controllers with one name all stay apart.

## Milestones

| # | What | Status |
|---|---|---|
| 1 | Identity: TPC IDs, ID registry, aliases, matcher, candidates with reasons, merge/unmerge with audit | **Done, tested** |
| 2 | Plug-ins: SEC, GLEIF, EPA, MSHA (bulk from existing data) | **Done**. UK Companies House written but **untested until there's a key**. KY registry added as a bonus |
| 3 | Relationships with dates; who-controlled-when | **Done** for MSHA, KY permits, SEC, GLEIF. Next: acquisitions/mergers from SEC 8-Ks and GLEIF history |
| 4 | Discovery queue, caching, incremental updates, coverage | Store, cache, job table and coverage are built. Next: a `discover --all` runner working through quotas (GLEIF, Companies House, CourtListener) |
| 5 | World Tree on the site: export per-entity JSON shards; `#e/TPC-…` page with Simple and Investigator modes, lazy-loaded branches | Next |
| 6 | Validation at national scale: sample review of strong matches, false-positive rate, coverage numbers | After 5 |

**Next plug-ins after the first five:**
- CourtListener by party name, per entity, through the queue
- OSHA and DOL wage cases (bulk)
- OpenSanctions and World Bank debarments
- Business & Human Rights Resource Centre lawsuits
- OECD Watch complaints
- GLEIF golden copy (bulk, so no live calls are needed)
- national MSHA / ECHO / TRI

---

## Phase 2: US-first, cross-border ownership (Nov 27 2026)

### What was added
| Piece | File | What it does |
|---|---|---|
| Companies House PSC bulk | `engine/ukindex.py` | Imports the daily snapshot (33 parts, resumable per part, one transaction per part, SHA-256 per file) into `uk_index.sqlite`. Corporate and legal-entity controllers kept in full. Individuals: **counts and control types only, no names, no addresses**. Every change between snapshots is logged (`psc_change`) |
| Companies House company bulk | `engine/ukindex.py` | Imports the monthly company file (names, status, dates, SIC, previous names). Every change is logged (`uk_company_change`); previous names are never deleted. **Written and tested on synthetic files. The real file wasn't downloadable on Nov 27** (download page returned "Service Unavailable"). Until it's back, the API covers names |
| Companies House API | `engine/sources/registries.py` | Profile, PSC and PSC statements per company. Paced under 600 requests / 5 min, retries on 429/5xx, stops on a refused key, cached |
| Shared PSC rules | `engine/sources/psc.py` | Bulk and API rows classified the same way (see below) |
| EDGAR filer names | `engine/sources/edgar.py` | All ~1.07M names that ever filed with the SEC, including private companies (e.g. Form D). Company-looking names only (must contain a legal form). Plus any filer's submissions, and full-text mentions as **leads** |
| Cross-border crawler | `engine/discover.py` | Starts at a US company or mine and follows control upward through UK, GLEIF and EDGAR records. Foreign parents bring their US subsidiaries (GLEIF). Persistent queue (`discovery` table) |
| State registry interface | `engine/sources/states.py` | One interface; honest status table of every priority state (only KY is built) |
| Website data contract | `engine/export.py` | `tpc-entity-1` JSON per entity with `simple` and `investigator` sections |
| Downloads | `engine/download.py` | Resume with HTTP Range, zip check, hash, manifest. A finished file is never fetched twice |
| Backups | `Store.backup` | `build` makes a consistent copy first (keeps the newest 3) |

### PSC is not "parent"
The UK register says who has *significant control*, in bands. TPC keeps exactly that:
- relationship type `significant_control_by`, never `subsidiary_of`
- `control` class: `majority_corporate_psc` (a >50% band), `corporate_shareholder_psc` (a 25–50% band), `influence_or_control_psc`, `relevant_legal_entity`, `individual_psc`, `unknown_control`
- `natures`: the register's own categories, verbatim. "75–100%" stays a band, never a number
- `status`: `historical` when a cessation is filed, otherwise `current (latest filing)`
- the controller's registration number gets the right issuer: UK → `UK_CH`, Kentucky → `KY_SOS`, any other state → `REG:US-XX` (e.g. `REG:US-DE`), other countries → `REG:XX`. A number with no known issuer stays in the raw record and is never used to match

### Discovery queue (`discovery` table)
One row per entity, recording:
- entity, first identifier, jurisdiction
- found via, found on, reason, the relationship that led to it, depth from the seed
- status (queued / done / retry / failed), priority (US entities first), attempts, last attempt, last success, note

Re-running only revisits an entity when it's re-seeded with `--refresh`, and HTTP results are cached (GLEIF 30 days, Companies House 14, EDGAR 7), so unchanged records aren't fetched again.

### Coverage states
`found` · `searched_none` · `not_searched` · `unavailable` · `restricted` · `unresolved` · `withheld` · `not_disclosed` · `history_unavailable` · `stale`

### US state registries
- **Kentucky:** in the canonical store (site registry lookups).
- **Free bulk registries in a separate lookup index (not the canonical store)** (`engine/stateindex.py`, `states_index.sqlite`): CO (every entity, public domain), NY (active corporations), OR (active businesses), CT (business master, public domain), TX (**active franchise-tax permit holders from the Comptroller, not a Secretary of State registry**: no inactive or non-taxable entities, no formation documents). Paged, resumable downloads; one entity per registry number; **officers, agents, members, people's names and addresses, and owner-demographic flags are not kept**. A changed column layout stops the import instead of loading blanks.
- **Free but not built yet:** WA (extract page moved), FL (Sunbiz), IA, AK, OH (to verify).
- **Paid or licensed:** DE (detail paid), GA, OK, WI, MN.
- `engine/sources/states.py` keeps the status table.

Next: WV and VA (coal), then OH and TN (the Murray/ACNR and INMET networks).

### National federal sources (loaded Nov 28 2026)
| Source | File | Scope |
|---|---|---|
| MSHA national | `engine/sources/msha_national.py` | 92,143 mines (every state), dated operator and controller history (overlap only), citations, S&S, orders, assessed and paid penalties since 2000 per mine and per controller |
| EPA ECHO | `engine/sources/echo.py` | ~1.5M facilities by FRS ID: location, programs, inspections, formal actions, penalties, noncompliance. **ECHO repeats a multi-facility settlement's penalty at every facility in it: never sum `penalties_5y` across facilities** |
| EPA enforcement cases | `engine/sources/epa_cases.py` | 137,209 formal cases (ICIS): status, outcome, statutes, case-level penalty / SEP / compliance cost, defendants as named (companies only), `subject_of_enforcement` to every covered facility. **Penalties counted once per case** (19,961 cases cover more than one facility; one covers 856) |
| EPA FRS affiliations | `engine/sources/frs_affiliations.py` | `NATIONAL_ORGANIZATION_FILE.CSV`: owner / operator / parent company per facility as reported to EPA programs, for *priority* facilities (an enforcement case, a formal action, a penalty or a significant-violator flag). One FRS ID can lump several businesses at one address, so these stay `self_reported`, medium confidence. Person-like names are counted, not stored |

Load one at a time into the existing store (no rebuild): `python -m engine ingest msha-national`, `ingest echo`, `ingest epa-cases`, `ingest frs-affiliations`. Each backs up the store first.

### Results, Nov 27-28 2026 (national build after the duplicate fixes)
| | First build | Rebuild |
|---|---|---|
| Canonical entities | 272,444 | 239,350 (org 229,187 · person 4,712 · facility 3,060 · mine 2,391) |
| CIK identifiers | 7,992 | 16,984 |
| Verified matches | 1,287 | 24,740 |
| Probable candidates for review | 150,523 | 8,671 |
| Relationships | 269,229 | 259,139 (216,586 subsidiary · 33,706 5% filings · 3,287 controlled_by · 1,624 operated_by) |
| US entities with a foreign controller | 2,269 | 3,392 |
| Build time | 54 min | 128 min (EDGAR filer lookups) |

What changed: 13D/13G filers resolved to their SEC filer (submitter in the accession number, unique name, name held on the filing date, or the only same-name 13D/13G filer); formless filer names are people, per filing; Exhibit 21 junk rows dropped; Exhibit 21 subsidiaries that are SEC filers with the parent's name get their CIK. BlackRock: 1 entity (CIK 2012383, 2,184 filings, 280 subsidiaries) with the pre-2024 BlackRock (CIK 1364742, now BlackRock Finance) linked under it. Vanguard: 1 (2,357 filings). State Street: 1 (610).

UK PSC snapshot 2026-11-27: 16,198,900 rows, 1,126,463 corporate/legal-entity controllers, 937,732 statements, 10,113,797 companies with individual PSCs (counts only; the snapshot appears to include dissolved companies, to confirm against the company file), 0 false changes.

Fixed after the crawl: one authoritative record carrying two entities' identifiers (e.g. a GLEIF record with LEI and UK number) now merges them (reversible, audited) unless a one-per-entity identifier conflicts; nodes reached going *down* (US subsidiaries, mines) are no longer climbed back up; "Delaware" + "USA" is `US-DE`, not `US`; ownership coverage counts UK PSC control.

### Milestone `engine-v1.0-corporate-identity` (Nov 28 2026)
National store after MSHA, ECHO, EPA cases and FRS affiliations (audit `reports/audit-20261128-final.json`: **0 errors**, sample build reproduced byte-for-byte in content):

| | Count |
|---|---|
| Canonical entities | 3,861,939: 3,228,693 EPA facilities · 376,700 organizations · 137,209 enforcement cases · 92,144 mines · 27,193 people (MSHA operators/controllers named as persons; never matched by name) |
| Identifiers | 3,661,983 (FRS 3,228,693 · EPA_CASE 137,209 · MSHA_MINE 92,144 · MSHA_OPERATOR 68,092 · TRI 64,052 · MSHA_CONTROLLER 54,452 · CIK 17,044 · LEI, UK_CH, REG:*) |
| Relationships | 929,185: 275,095 controlled_by · 216,590 subsidiary_of · 166,866 operated_by · 163,666 subject_of_enforcement · 52,646 owned_by · 33,689 5% filings · 16,666 reported_parent · 59 UK PSC · others. 648,767 dated |
| By verification | 578,333 official record · 251,940 as reported · 98,479 self-reported · 433 inferred |
| Review queue | 35,468 probable · 2,040 possible (never auto-merged) |
| Merges | 4, all audited and reversible |
| EPA cases | $16.42B federal + $0.92B state/local penalties, counted once per case; 5,959 cases cover more than one facility |

Audit warnings kept as filed: 71 agency records report an end date before the start date (70 EPA program affiliations, 1 MSHA). Repairs logged in the audit table: 743 empty dates set to unknown, 57 self-edges removed (operators MSHA lists as their own controller), 3 resolved review pairs closed.

**Javelin identity (resolved).** MSHA controller 0178863 "Javelin Global Commodities (UK) Ltd" = UK company 09489516 (LEI 21380062NHBSAE9T8Q58). The evidence is the company's audited accounts, FY2023 (Note 6, p.28) and FY2025 (Note 6, p.26): they list Bluegrass Natural Resources LLC (MSHA operator 0190634 = KY SOS 1296804 = LEI 2138007MMKC4E3PYHT51) as a 100% subsidiary, 2022–2025. That is the same operator MSHA says this controller controls from 2023-08-03. Not used: name similarity alone; GLEIF parents (Bluegrass reports NON_CONSOLIDATING, Javelin UK NON_PUBLIC).

The trace:
- 14 current Bluegrass mines (12 KY, 2 VA)
- → Bluegrass
- → Javelin UK
- → Javelin Global Commodities Services Ltd 09626341, 75–100% shares, 2016-04-06 to present
- → Javelin Global Commodities Holdings LLP OC400202, 75–100%
- → Holdings LLP's PSCs, each 25–50% surplus-assets band:

| PSC | Dates |
|---|---|
| Uniper Global Commodities UK Ltd → Uniper SE (HRB 77425 Düsseldorf, GLEIF-verified) | 2016–2021 |
| Javelin Management Services LLP | 2016–2020 |
| Murray Global Commodities, Inc. (US-DE) | 2016–2020-09-16 |
| ACNR Global Commodities, Inc. (US-DE) | 2020-09-16 – 2020-09-25 |
| JMS II LLP → Dorado Investment Holdings LLC (Puerto Rico 477933) | 2020 to present |
| JMS Intermediate Holdings Ltd | 2020 to present |

The FY2025 accounts give JMS II LLP 49.770% and JMS Intermediate 50.230% of the LLP. They also give these indirect interests:
- Viper UK HoldCo 21.361%
- Dorado 13.870%

These are corporate associations as filed. They say nothing about legal responsibility for any mine.

Unresolved: a third "Uniper SE" record (HRB90094, court not stated) is a probable candidate only; Dorado is not in GLEIF and the Puerto Rico registry was not checked; the accounts name an individual as ultimate controlling party, which is not stored.

**State registries (lookup index, loaded Nov 27–28 2026).** Each file was re-parsed after import and matched row for row against `states_index.sqlite` (integrity ok):

| State | Source rows | Rejected (no number or name) | Repeated registry numbers, kept once | Unique entities |
|---|---|---|---|---|
| CO | 3,142,085 | 1 | 0 | 3,142,084 |
| NY | 4,288,274 | 1 | 0 | 4,288,273 |
| OR | 1,593,752 | 0 | 1,022,405 (one row per associated name) | 571,347 |
| CT | 1,310,261 | 0 | 18 | 1,310,243 |
| TX | 3,553,590 | 0 | 31 | 3,553,559 (franchise-tax permit holders only) |
| **Total** | **13,887,962** | **2** | **1,022,454** | **12,865,506** |

**Release verification (Nov 28 2026).**
- `audit`: 0 errors; 1 warning kept as filed (71 agency records with end before start). Reproducibility: two independent builds hash identically.
- Penalties: 137,209 cases, one fact and one `EPA_CASE` identifier each. Store totals equal the raw `CASE_PENALTIES` file counted once per case: $16,422,577,775.01 federal, $924,627,784.94 state/local. Summing per facility instead would give $35.8B federal (the double count the case rule prevents).
- Tests: 51 passed, 0 skipped, including the real-data benchmark (`TPC_BENCH=1`).
- The state-import run's final summary query was stopped by hand after every state had committed (its exit code in `overnight.log` reflects that); the counts above were re-derived independently.

**Storage architecture and locations (from Nov 28 2026).**
- Working drive `E:` (internal 2 TB SATA SSD, TPC only): project `E:\peoples-case-file\` (repo, private, publish, scripts) and data `E:\pcf-data\` (`data_dir` in `private\settings.ini`).
- `E:\pcf-data\engine\`: `tpc.sqlite` (canonical store), `states_index.sqlite` and `uk_index.sqlite` (separate lookup indexes, never merged into the canonical store), `bulk\` (raw downloads with manifests), `milestones\`, `backups\`, `reports\`.
- Backup drive `D:` (external USB HDD): the previous copies under `D:\peoples-case-file\` and `D:\pcf-data\`, kept as backups; milestone snapshots should always have a copy here.
- Milestone backup: `milestones\engine-v1.0-corporate-identity.sqlite`. Its SHA-256 is in the `.sha256` file next to it; it was restore-checked for integrity and counts.
- Never run long loads against a USB hard drive: once a store passes ~1 GB it is seek-bound (about 20–250 records/s). On the SSD expect ~1,000–2,000 records/s. `TPC_STORE` can point any command at another copy of the store.

### Blockers
- Companies House company-data product unavailable (Nov 27); UK names come from the API and PSC rows.
- Only KY plus five free state registries (12.9M entities); DE detail is paid; TX is franchise-tax data, not a Secretary of State registry.
- CourtListener and foreign litigation are not engine plug-ins yet.
- Website doesn't read the engine yet (`tpc-entity-1` export is ready).

### Licences
| Source | Licence |
|---|---|
| Companies House (bulk + API) | Open Government Licence v3.0. Attribute: "Contains public sector information licensed under the Open Government Licence v3.0" |
| GLEIF | CC0 |
| SEC, EPA, MSHA | US public domain |
| KY Secretary of State | Public records |

### Operations
- Project lives in `E:\peoples-case-file\`; data on `E:\pcf-data\engine\`: `tpc.sqlite` (canonical store), `uk_index.sqlite`, `bulk\` (downloads with manifests), `backups\`, `live\` (site JSON cache).
- Keys stay in `private\settings.ini` (outside the repo) and are never printed.
- Two processes can't write to `tpc.sqlite` at once. Commands wait up to 2 minutes for a lock. `uk-import` doesn't touch it.
- Performance: matching needed indexes on every entity foreign key. The first national build ran 37 minutes for 500 companies; after the fix, 120 companies take 3.4 seconds.

```
python -m engine build                       # national SEC + pilot data (backs up first)
python -m engine ingest msha-national        # one national source into the existing store
python -m engine state-import CO NY OR CT TX # free state registries -> states_index.sqlite
python -m engine uk-import                   # PSC parts (and company file when present) -> uk_index.sqlite
python -m engine edgar-names                 # refresh SEC filer names
python -m engine crawl LEI:2138007MMKC4E3PYHT51 --depth 6 --api 150
python -m engine export TPC-00000074
python -m engine stats
python -m engine audit --repro               # integrity audit + build a sample twice and compare -> reports/
```
