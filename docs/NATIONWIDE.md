# Every county in the US: the plan

**Goal (Lu, Nov 16 2026):** the Harlan/Flint level of sophistication for all 3,143 US counties, and still easy to read.

**The idea:** stop pulling data per county. Pull each national dataset once, build everything nationally, then slice it into small per-county files and map tiles that the site loads as you pan. Federal data covers every county the same way. State data (permits, business registries, campaign money, comment periods) is 50 different systems, so it gets added state by state through "adapters". Each county page says exactly what it has and what it's missing.


## Where it stands (Dec 19 2026)
**Phase A is live** for 3,222 counties and county-equivalents (the 50 states, DC and territories), at `#county/<FIPS>`.
- **Built by** `collector/national.py` in `national.yml` (weekly, Mondays). `collector/check_national.py` must pass before publishing.
- **Hosting:** the output (~330 MB) is published as the `nat-data` release asset, never committed to git. `build.yml` pulls it into `site/nat/` on every deploy.
- **Sources in:** MSHA mines, controller/operator history and violations; ECHO Exporter (every EPA site); TRI basic data (with parents); SDWA drinking water; Census Gazetteer.
- **Coverage:**
  - 1.65M EPA sites listed;
  - 91,590 mines (6,651 active);
  - 21,376 TRI facilities;
  - 49,342 water systems (48,199 placed in a county).
  - Rows with no county are counted in `meta.json` stats, not hidden.
- **Silence flags v2.1:** a flag means no enforcement response on record inside the same 3-year window as the violations. "Warning letters only" is a separate, lower flag. High priority needs the violation to still be open. About 20,600 sites are high priority, down from 51,560 under v1. Logged in `site/records/corrections.json`.
- **People:** MSHA operators and controllers who are individuals are labelled as such on their mine and kept out of search.

- **Open EJ Score (national, Dec 19 2026):** all 240,160 block groups with residents (about 338M people), scored within their state. Distances are from the Census 2020 population center of each block group (records within 1 mile count fully, 1–3 miles half), because there are no national block-group shapes yet. All six ingredients (ACS 2020–2024 for vulnerability). Discharges over limits: ECHO's 13-quarter effluent exceedance count per permit holder. Drinking water: health-based violations (5 yrs) of the community systems whose EPA-mapped service area contains the population center: 194,536 block groups matched; the rest (private wells, unmapped) have no water value, never zero. Hawaii: no health-based violations on record, so not available there. Connecticut water systems are now placed by service area (543 systems; its county pages had listed none).

- **Phase B map (Dec 20 2026):** national PMTiles built weekly in national.yml (`collector/tiles.py` + tippecanoe 2.79.0 at a pinned commit): `points.pmtiles` (EPA sites, mines, TRI; most serious first as you zoom in; about 108 MB) and `ej.pmtiles` (Census 2024 block-group shapes coloured by Open EJ Score; about 103 MB), served from GitHub Pages with range requests. Cards read the county files. If tiles fail, the site falls back to loading points county by county. Pilot counties keep their own layers.
- **EPA per-area refusals (HTTP 429):** when EPA's per-area service refuses twice, the pilot takes its sites from the weekly national ECHO Exporter file (same EPA data) and keeps only closed, clean sites from the published copy (`collect.py area_fallback`).

- **Discharge readings over limits (Dec 20 2026):** every water-permit site, from EPA's national ICIS-NPDES effluent-violation file (`npdes_eff_downloads.zip`, 3 GB; E90 rows, last 3 years, once per reported value): 433,818 readings at 31,212 permits, on 30,420 sites. Matches the pilot's per-permit ECHO effluent charts exactly (46 of 46 Harlan/Flint permits, same counts).

- **Phase C, step 1: company family pages (Dec 20 2026):** `collector/families.py` runs after the national build and writes `nat/fam/<key>.json`: `c-<MSHA controller id>` (6,784: every mine now, all states, operating companies, past mines from the controller history), `o-<MSHA operator id>` (11,899 with 2+ mines; 29,267 one-mine operators get no page), `p-<slug>` (4,625 TRI parents: every reporting facility with its ECHO record and discharge readings, joined by FRS ID). Official IDs only; MSHA individuals get no page; privacy suppressions apply (`county.json` and `family.json` rules); `check_national` scans the pages. About 73 MB. Site route `#company/<key>`, linked from search, mine cards and TRI cards.
- **Phase C, step 2: one page per company (Dec 20 2026):** `collector/companies.py` joins controller, operator and TRI-parent pages with the engine's legal-name rule (`engine/normalize.legal_key`, used read-only; tpc-match-1.0): same legal name plus corroboration (an MSHA record ties operator to controller, or both tied to the same state), only when it is the single strong candidate on both sides, never two IDs of one scheme in one company. 606 companies joined from 1,231 pages; 818 pages list "possibly the same, not joined" (same legal name with nothing corroborating, more than one candidate, or same name without the legal form). Pages carry `company` (lead, members, every reason) and `maybe`; search.json rows carry the lead key, so each company shows once.
- **Phase C, step 3: GLEIF and SEC (Dec 20 2026):** `collector/corporate.py`. GLEIF golden copy (lei2, rr, repex; CC0; downloaded weekly into the cache) and the home collector's SEC data (sec-data branch: 7,992 listed companies, Exhibit 21 subsidiaries, Exhibit 95 mine IDs). A page gets an LEI or CIK by same legal name (GLEIF previous/other names and SEC former names count, and say so) plus a shared state, or an Exhibit 95 link, only when one entity qualifies. Exhibit 95 joins a family only with most of the page's active mines and a shared first name word (contractors such as APi Group, and buyers of a few mines, are shown, never joined). Exhibit 21 names need the same legal name plus the parent in a shared state. Families: same GLEIF ultimate parent, or the same SEC filer. First run: 1,250 pages with an LEI, 296 with a CIK, 240 with Exhibit 95 links, 88 named in an Exhibit 21; 105 corporate family pages (`fam/f-<l LEI | s CIK>.json`), searchable. GLEIF parents are shown with their dates and registration status (lapsed = may be out of date).
- **Phase C, step 4: money and influence (Dec 21 2026):** `collector/money.py` and `collector/lda.py`. USAspending award data archive (the three latest fiscal years with a full-year file, contracts and assistance, ~8.5 GB; each file read once into a per-recipient summary kept in the Actions cache; assistance to individuals not read), FEC bulk (committee master for each PAC's connected organization, PAC summaries, committee-to-candidate contributions, candidate master back to 2018), LDA reports from the lda.gov API (quarterly reports with activity; an amendment replaces the report it amends; no lobbyists' names; individual clients dropped; compact copy kept in the `lda-data` release, new filings added weekly). Same rule as step 3: legal name plus a shared state (the page's, or its SEC/GLEIF state), only when the record fits one company; several registrations under one legal name are all shown; SAM.gov parent links list children, never merge them. Award descriptions that carry contact details are dropped. First local run: 774 pages with federal awards, 143 with a company PAC; lobbying turns on once the three-year LDA pull completes (anonymous API limit: 15 requests a minute, about 16 hours).
  - Lobbying totals: a company's own spending report already includes outside firms, so in-house and firm amounts are never added together. Matching is by legal name and state, so totals can be incomplete (American Electric Power's own reports come from its DC office and are not tied to its page); the page says so. Registrants that may be individuals are not named. Clients with no company word in the name are dropped as possible individuals, unless the name is exactly the legal name of a company on the site and not an individual's in the mine records (`lda.site_companies`); `money.match_short` (approved Dec 21 2026, lobbying only) also ties a client whose report leaves off the legal form ("General Dynamics") to the one company in a shared state whose legal name adds it; governments and tribes are left out, names that could be a person's are only compared with TRI parents, an exact match always wins, and the page says the form was left off.
- **Water-discharge permits, every state (Dec 23 2026):** `national.py permits()` reads EPA's `npdes_downloads.zip` (ICIS_PERMITS): individual NPDES permits only (type NPD), status EFF, ADC or EXP, with effective and end dates; permit names and addresses are not read. EPA keeps every version of a permit: VERSION_NMBR 0 is the current one, 1, 2, 3 ... are past ones. Joined to sites by the NPDES IDs in ECHO's facility file (fac column `permits`, county counts `permits*`). An end date is an early sign of a renewal and comment period, not a notice. The pilot pages (collect.py) used the highest version until this date, so they could show a permit's previous status; fixed with the same rule.
- **Coal mining permits (Dec 23 2026):** `collector/coal_permits.py`, from OSMRE GeoMine (`geodata.osmre.gov`; the older `geoservices` address is dead). A federal layer built from the state programs, "No limitations on public access", 77,789 mapped areas = 46,678 permits in 23 states. County pages list them; company pages list those with the MSHA ID of a mine the company runs or controls now, or in its exact legal name in a state where it has records (only one company may match). Not used: application type and most acreages (unreliable), and names that may be individuals. Tennessee's map points are wrong in the federal file, so its 2,700 permits have no county. The raw file is not republished; its SHA-256 is in meta.json.
- **EPA owners and enforcement cases (Dec 23 2026):** `collector/epa_owners.py`, straight from EPA's public files (nothing comes from the engine's store; the name rules follow `engine/sources/frs_affiliations.py` and `epa_cases.py`, but are stricter). Owners: only the organization file is read out of the 1.4 GB FRS zip by range requests, and only 5 columns; about 360,000 listed sites (22%) name a company or government body. Cases: 137,469 formal EPA-led cases, $16.42B in federal penalties counted once per case. County pages: owner on each site, `cases` list. Company pages: `epa_sites` and `epa_cases`, by exact legal name and state, when only one company fits (4,774 and 1,769 pages in the trial). Withheld: names that are not plainly a company or government body, family trusts and estates, and every case title. Checked by hand: 34 of the 535 pages where only name and state tie them; no clear mismatch found, some could not be confirmed.
- **Pages for company names only EPA's records have (Dec 23 2026):** `collector/epa_companies.py`, run inside `families.py`. EPA gives no company ID, so a page (`e-<legal name>`, kind `epa`) is one exact legal name, split by state, and says it may be more than one company. A name gets one with 3+ sites, a high-priority flag, a penalty in the last 5 years, or an enforcement case. It only takes records that `epa_link` could not put on a controller, operator or TRI-parent page; an existing page with the same legal name and this one link to each other as "same name, not joined" (`same_name`). No page: names without a legal form, governments, "JEFFERSON CO" where the state has a Jefferson County, anything that could be an individual's name. Trial build: 73,353 pages, 14,711 of them in more than one state, about 45 MB packed. LEI, CIK and Exhibit 21 matches need the name to be the only one of its kind in that source, plus a shared state (`alone` in `corporate.py`). `beside` (all company pages) and the `site` links in links.json (level 2, because EPA gives no dates): two companies named at one site, sites naming more than 6 left out. Files: 1,024 bundles in `nat/eco/` (`bundle()` in Python and `bundleOf` in nat.js must stay the same), `nat/names.json` for search, and `pages` {name: key} in each county file, so owners and case parties link to their page. Not done for these pages: federal awards, PACs, lobbying, state registers.
- **Federal land cases (Dec 23 2026):** `collector/blm_cases.py`, from three public BLM MLRS layers (plans of operations, notices, coal cases; BLM asks to be cited). 4,042 cases in 25 states, 3,073 with a company named, 255 with no county. Company pages list cases in their exact legal name and state, when only one company fits. Withheld: names that may be individuals, families, trusts or estates, and those cases' titles. Counted, not listed: 148 split-estate consents and 2,050 closed cases with no company. The oil and gas lease layer (467,000) names no holder, so it is not used.
- **Paywall notice (Dec 23 2026):** `PAY` in `site/nat.js`, shown on county pages and under How. Only prices read on the state's own page are listed; re-read them and change `PAY_DATE` together.
- **Tested, not added:** SEC Form D (75 quarterly files, 325,773 issuers): 83 pages match, 32 companies would gain a home state, 6 disagree with GLEIF/SEC/registers.
- **One-mine operator pages (Dec 23 2026):** `families.py` now writes a page for every company operator, also those with a single mine, and they take part in the same matching (joins, LEI/SEC, registers, awards). Individuals still get no page. Because the one-mine operators now count as candidates, a same-named pair that used to look unique can turn out not to be, and is then left unjoined.
- **State registers: where a company was formed (Dec 22 2026):** `collector/registry.py`. Colorado (data.colorado.gov `4ykn-tg5h`) and Oregon (data.oregon.gov `tckn-sxa6`), and since the same day Connecticut (data.ct.gov `n7gp-d28j`), all public domain, downloaded weekly by national.yml with six columns only (number, name, type, status, register date, place of formation, which Connecticut spreads over four columns that must not contradict each other; never agents, officers or addresses). A page gets a registration only when the name it shows is the same legal name with the same legal form, the company has a facility or a mine that isn't abandoned in that state, and exactly one current registration has the name. Dissolved, withdrawn and delinquent registrations are not matched (the name may be another company's by now). If the registers, GLEIF, SEC or a joined page disagree on the home state, nothing is shown. Test build: 232 pages (225 companies), 57 formed in Delaware, 183 with no home state before; of the 52 pages where GLEIF or SEC or another page also gave one, 49 agreed. New York and Texas stay out (holds); Connecticut waits on a licence check.
- **Site size (Dec 21 2026):** GitHub Pages allows 1 GB. `collector/pack_nat.py` gzips the county, company and search files at deploy time, after `check_national.py` has read them (449 MB to 96 MB, nothing trimmed); `site/nat.js` unpacks them in the browser (2023 or later). `meta.json` and `counties.json` stay plain, and the `nat-data` release keeps plain files. Each deploy prints the site size and warns above 800 MB.
- **Water service areas on the map (Dec 22 2026):** `nat/water.pmtiles` (tippecanoe, zoom 6–11), one shape per active community system that EPA's service-area map covers (43,574 of 48,443 on county pages in the first local run), colored by health-based violations in 5 years. EPA labels each boundary `System Sourced` or `Modeled` (about 43% modeled); modeled ones get a dashed edge and the card says it is EPA's estimate. County water rows carry `area` ([lon, lat, size, modeled]) so a system on a county page opens its area. Systems with no mapped area say so by not being tappable, and the page counts them.
  - Next: state adapters, and an LDA API key (8x faster) if Lu registers one.

**Not done yet:**
- Phase C (cross-state family pages, GLEIF bulk, USAspending/FEC bulk).
- State adapters beyond KY/MI. **State registries are a background lookup only:** the 9 free bulk states, company names only, no officers, agents or addresses.

**Known gaps:**
- County penalty totals are estimates (shown with "~").
- The pilot counties' live EPA site list depends on EPA's per-area API, which has refused requests (HTTP 429) since Dec 15. Harlan uses the last published copy; see `collector/collect.py` `live_facilities_fallback`.

---

## 1. Data: national bulk files (same depth everywhere)
| Layer | National source | Already used? |
|---|---|---|
| Mines, operators, controllers, citations, inspections, production | MSHA open data `.zip` files (already national) | yes: filter removed |
| Every EPA-regulated site, compliance, enforcement, penalties | **ECHO Exporter** (one national CSV, ~1.5M facilities) | per-area API now → switch to bulk |
| Water-discharge permits, reports over limits, enforcement | ICIS-NPDES national downloads + DMR bulk | per-permit now → bulk |
| Toxic releases **plus parent companies** | TRI Basic Data Files (every year since 1987, includes `PARENT CO NAME` and standardized parent) | yes → national + parent tree |
| Drinking water systems, violations, lead/copper | SDWIS national downloads + EPA water-system service boundaries | per county now → bulk |
| Air permits / emissions | ECHO air (ICIS-Air) bulk; EPA NEI | new |
| Hazardous waste | RCRAInfo bulk | new |
| Superfund / cleanup sites | SEMS / CIMC | new |
| Neighborhoods | Census ACS 5-yr, **all ~240,000 block groups**; TIGER shapes | 2 counties now → all |
| Health estimates | CDC PLACES (tract/county), CDC SVI | new (shown as estimates only) |
| Federal money | USAspending bulk award files | per-name API now → bulk |
| Federal campaign money / lobbying | FEC bulk files; Senate LDA | per-name API now → bulk |
| Courts | CourtListener (API quota: on demand, top families first) | yes |
| Who owns whom (world) | **GLEIF golden copy** (full bulk, ~2.9M entities + relationships) | live API now → bulk + live |

**Free corporate tree everywhere:** TRI's reported parent companies, GLEIF relationships, SEC Exhibit 21 (Lu's laptop script) and MSHA controllers together give a parent tree for most big polluters nationwide, without any state registry.

## 2. Build: a matrix of jobs, $0
- **GitHub Actions** (free and unlimited for public repos, 6 hours per job):
  - Job 1 downloads the national files once and archives them with SHA-256.
  - Then a **matrix of 51 jobs (50 states + DC)** builds each state's counties in parallel.
  - A final job assembles the national files and deploys.
- **Daily vs. weekly:**
  - Fast-moving sources (comment periods, new enforcement) refresh daily.
  - Big bulk files refresh weekly or monthly, on the agency's own release schedule.
- **Quotas** (CourtListener, FEC, OpenCorporates) go through a **priority queue**: biggest families and flagged sites first, the rest over following days. Every record shows its own "pulled" date.

## 3. Serve: small files + tiles
- **Map:** national vector tiles in **PMTiles** format (one file, read in pieces as you pan).
  - Separate layers for mines, EPA sites, TRI, water systems, block-group EJ scores and permit areas.
  - **Hosting:** Cloudflare R2 free tier (10 GB, no bandwidth fees) or GitHub Pages if it fits under 1 GB.
- **County page** `#county/<FIPS>`:
  - one small JSON per county (`data/county/21095.json`) with its summary, top flags, families present, water systems, comment periods and coverage card
  - loads in under a second on a phone
- **Family / company pages:** one JSON per controller or parent (`data/family/<id>.json`), so a company spanning 12 states is one page.
- **Search:** a compact national index (county names, towns, mines, companies) built at deploy time.
- **Raw archive:** monthly GitHub Releases, as now (split into parts under 2 GB).

## 4. State adapters (what makes it deep, added one by one)
Each adapter is one file under `collector/states/<st>.py` that adds what that state publishes:
- mining / oil-and-gas / water permits and their boundaries
- open public-comment notices
- business registry (officers as filed)
- campaign finance and lobbying
- reclamation bonds

Each county's **coverage card** shows which ones are live: "State permits ✓ · Comment alerts ✓ · Business registry ✗ (not connected yet)".

**Suggested order:** coal and extraction first, where the story is strongest.
1. **Done or partial:** KY, MI.
2. **Appalachia:** WV, VA, PA, OH, TN.
3. **Big footprints:** TX, LA, WY, ND, NM.
4. **Population:** CA, NY, IL, FL.
5. **The rest.**

## 5. Readable for anyone (as important as the data)
- **Every county page opens with "What's here, in plain English":** 3–5 sentences generated **from templates filled with record counts**, never free-written by AI.
  - Example: "Harlan County has 743 coal mines on record, 41 still active. The 5 companies that controlled the most mines collected 12,400 safety citations…"
  - Every sentence links to its records.
- **Simple mode by default.** Jargon is translated everywhere (no raw SIC codes or program acronyms). A tap-to-explain glossary covers the terms that remain (S&S, NPDES, MCL).
- **Reading level:** aim for 8th grade in Simple mode, checked automatically on the template text.
- **"Compare me":** this county vs. similar counties, the state and the nation, as plain bars, not tables.
- **Phone first:** every page tested at 390 px, big tap targets, works on slow rural connections (small JSON, tiles load on demand, offline cache of your last county).
- **Spanish next:** templates make translation straightforward.

## 6. Accuracy at national scale
- **Join on official IDs:**
  - MSHA mine ID, FRS registry ID, NPDES permit ID, PWSID, TRI ID, LEI, CIK
  - names only by exact normalized match, and labelled
- **Automated sanity checks on every build, before deploy:**
  - row counts vs. last build (a drop of more than 10% blocks deploy)
  - coordinates inside their county
  - no future dates
  - flags only with evidence
  - no private-person fields (addresses) anywhere in output
- **Per-county freshness and coverage card;** corrections and replies work the same everywhere (`site/records/`).
- **The `#how` page stays the single source of truth for every rule.** Update it with any rule change.

## 7. Phases
| Phase | What ships | Rough effort |
|---|---|---|
| **A. National federal layer** | MSHA + ECHO Exporter + TRI (with parents) + SDWIS + ACS + EJ Score for all 3,143 counties; `#county/<FIPS>` pages; national search | Biggest single step |
| **B. Pan-anywhere map** | PMTiles national tiles; map loads whatever county you're looking at | Medium |
| **C. National families** | Controller and parent pages across states; GLEIF bulk; TRI parents; USAspending/FEC bulk | Medium |
| **D. State adapters** | Appalachia first, then by footprint | Ongoing, one state at a time |
| **E. Readability pass** | Plain-English county summaries, glossary, compare-me, Spanish | Alongside A–D |

**Cost:** $0 on GitHub Actions + Pages (+ Cloudflare R2 free tier if tiles outgrow Pages). The limits to watch are API quotas and Pages' 1 GB site size, and both are handled above.

## Match check (2026-12-23)

450 random matches were judged by hand against facts the matching rule does not use (addresses, site names, what the business does): 3 wrong, 4 unclear. That is about 0.7% wrong (95% range up to about 2%), or 1.6% if every unclear one is wrong. It is a sample of eleven match types, not weighted by size; register matches whose address is in the same county as a site were left out as the easy ones. Nobody was contacted, so "right" means the public records agree.

| Match | Checked | Wrong | Unclear |
| --- | --- | --- | --- |
| Pages joined as one company | 65 | 0 | 1 |
| EPA sites on a company page | 60 | 0 | 0 |
| EPA cases on a company page | 30 | 0 | 0 |
| Global register (LEI) | 105 | 1 | 2 |
| SEC filer | 30 | 0 | 0 |
| Listed as a subsidiary (Exhibit 21) | 45 | 2 | 0 |
| Contracts, PACs, lobbying | 85 | 0 | 1 |
| State registers | 30 | 0 | 0 |

Fixed from it, all stricter: an old or other name no longer matches when another company has that name now; an Exhibit 21 list shared by two filers, or a filer on its own list, names no parent; bare country codes in the global register (IN, CA, KY) are not read as US states; sole proprietors in that register are skipped. Cost: about ten correct links to renamed companies are dropped, some only until the global register catches up with the new name.

## World Tree close calls (2026-12-23)

The engine's review queue held 37,505 unmerged pairs. With the same rule (tpc-match-1.0) and facts already in the store that its first run did not use, 18,619 were settled: 12,389 duplicate entries folded into 9,729 companies. The facts: named at the same mine or EPA site; both with sites in one state; or both names from SEC ownership filings and only one EDGAR filer ever had the name. A shared state is not enough when the name is only common words or initials (Farmers Union Oil Co, D & M Coal Co). Groups with two IDs of one kind, two home jurisdictions or a clashing company of the same name stay apart. In fresh samples of the state-only group, 60 of 60 looked right. Each merge is in the audit table and can be undone; the audit has 0 errors. Script: `scripts/closecalls.py` beside the store. The site does not read this store yet, so no page changed.

**Tie-breaker on the site (approved by Lu, 2026-12-23):** when several MSHA IDs share a legal name, a controller and an operator are joined if MSHA's records tie exactly those two together, both ways, and both go by that name now. The other IDs stay "possibly the same, not joined". This is the only loosening of the rule.

## OSHA workplace inspections (2026-12-24)

- **Source:** Department of Labor open data (data.dol.gov), whole files, no key: inspections (1.5 GB), violations (2.3 GB), accident injuries (26 MB). DOL's About page says its open data can be freely used, reused and redistributed by anyone. osha.gov itself turns automated visits away, so its injury-log and severe-injury files are not collected.
- **Built by** `collector/osha.py`, a step of its own in national.yml (if it fails, the rest still publishes). Last 10 years: 669,288 inspections, 406,584 with violations, 1,301,288 violations, 17,700 deaths recorded. County lists are in `nat/os/<FIPS>.json`, loaded when a county page opens; county files carry counts only.
- **Names:** `epa_owners.company_name`; 148,049 inspections have no name shown (may be a person). Ten state programs write their own file number before the name (`68912 - ACME INC`); it is removed. No street address, ZIP code or accident description is kept, and injured people are only counted. Raw files are not republished: SHA-256 only.
- **County:** the county the ZIP area's Census centre lies in; 96% right on 538,000 EPA sites with a known county. 12,044 have none (company pages only).
- **Company pages** (11,114 with inspections): same legal name in a state where the page has records, one company only. A store number (`INC #3102`) is ignored. Two samples of 25 all had the same legal name.
- **Not done:** well-known names written without a legal form.

**Last good copies:** the first OSHA build lost EPA's owner file to a short outage and published without it (15,000 name pages gone for a few hours). EPA owners and OSHA now fall back to their last good copy, up to 45 days old and shown with its own date.

## Employers from OSHA's records (2026-12-24)

- `collector/osha_companies.py`, run inside families.py: 242,065 employer names (425,769 inspections) that no other page covers get a page, `w-<name>`, in `nat/wp/<bundle>.json`. One exact legal name per page, up to 100 inspections listed, totals for all. 16,462 are in more than one state; the page says the same name can be two companies.
- Same rule as before for who goes where: an inspection joins a mine, TRI-parent or EPA-name page only if the legal name fits in a state where that page has records and fits one company only. The rest get the `w-` page, and the pages point to each other as "same name, not joined" (4,811 names).
- **No page:** government bodies (about 38,000 inspections) and about 11,000 inspections whose name isn't clearly one company.
- **Search:** `nat/ws/`, filed by the first three letters of each word. The browser reads the index, then the smallest list that can answer. Every word typed must start a word of the name.
- County inspection lists link each employer to its page. `w-` pages are not in the relationship graph or path finder, and not yet checked against GLEIF, SEC, state registers or federal money.

## Wage and hour cases (2026-12-24)

- **Source:** Department of Labor open data (data.dol.gov), one file (201 MB, no key): all concluded Wage and Hour Division cases since fiscal 2005. `collector/wage.py`, a step of its own after OSHA in national.yml, with the same 45-day last good copy.
- **Last 10 years**, by the end of the period the findings cover (the file has no opening or closing dates): 118,107 cases, 98,811 with violations, $1.89 billion in back wages agreed for 1.5 million workers, $226 million in penalties, 34,285 minors employed in violation. 1,390 cases have no usable date and are left out.
- **Checked:** totals recounted from the raw file; four Casa Tequila cases (WI) add up to the announced $272,177. For Mt. Fuji Hibachi (CO) the file has $44,497 in penalties and the announcement $22,249 paid, so the site says assessed amounts can end up lower. Of the 13 Packers Sanitation plants in the 2023 announcement, 11 were found.
- **Names:** legal name by `epa_owners.company_name` (16,090 withheld); a trade name only by the same rule, never used for matching. No street address or ZIP code is kept.
- **Pages:** same rule as OSHA. 1,576 existing pages have cases (2,547); the other 92,966 named cases are on employer pages, now 313,318 (`w-`), which hold both kinds of record. County lists are in `nat/wh/<FIPS>.json`.
- We say "wage and hour case", not "wage theft": the file records violations and agreed back pay, not intent.

## Nursing homes (2026-12-24)

- **Source:** Medicare's Provider Data Catalog (data.cms.gov, no key), four files looked up fresh each run because their addresses change monthly: provider information, ownership, penalties, health citations. `collector/homes.py`, a step of its own after wage cases in national.yml, with the same 45-day last good copy.
- **Terms:** the catalogue marks the files "accessRights: public" and gives no licence and no restrictions. CMS's old web-policy pages return 404, so there is no explicit reuse statement on record; we rely on these being federal government records. No Medicare logo is used.
- **What's in it:** 14,681 active homes (2 without a county, left out of the county lists), 1.25 million residents. Fines are everything in the file (three years, $440 million). Citations are the last three years by survey date: 10,777 actual harm (G to I), 7,471 immediate jeopardy (J to L); 217 of those levels still in dispute are left out.
- **Checked:** citations, fines and ratings recounted per home from the raw files with separate code, 0 of 14,679 differ; fines also match Medicare's own total for each home.
- **People:** 181,413 of 253,822 owner rows are individuals (47,035 names). They are counted per home, never named; none is written to any published file. Organizations must pass `epa_owners.company_name`, which also leaves out family trusts. Chain names are left out when they share two words with a listed individual or aren't plainly a business's.
- **Roles:** the file lists far more than owners. L (legal name), D, I, P, M and T are a stake; C (officer or director), S (lender) and A (additional disclosable party: landlords, accountants, suppliers) are not, and a company page never adds up the fines of homes where it has only those.
- **Pages:** same matching rule as OSHA and wage cases. County lists are in `nat/nh/<FIPS>.json`.

## Nuclear plants and enforcement (2026-12-24)

- **Sources:** Nuclear Regulatory Commission (nrc.gov): reactor list, plants being decommissioned, fuel plants, the quarterly action matrix (JSON behind the NRC's own page) and the escalated enforcement lists since 1996 (reactor, fuel, materials licensees). Energy Information Administration form 860 for owners and shares (yearly zip; never its archive folder, which robots.txt closes). `collector/nuclear.py`, a step of its own after nursing homes, with the 45-day last good copy.
- **Terms:** the NRC's site disclaimer says its material is a US government work with "no restrictions on use"; EIA's is public domain with a credit line.
- **Why not the NRC spreadsheets:** its findings and scram files stop in May 2025 and its plant list is from 2022. The pages and the matrix are current, so green (minor) findings are not shown.
- **What's in it:** 95 reactors at 55 running plants, 12 plants shut for good, 12 fuel plants, 79 sites in all; 1,889 enforcement actions (669 reactor, 69 fuel, 1,151 materials). Two plants are above normal oversight. $21.3 million in fines at the 79 sites.
- **Site or company:** the reactor list names plants, not licensees, so those actions stay with the plant and are never totalled on a company page. Fuel and materials actions name the company. The materials list gives a state at most, so those are on company pages only. 34 reactor-list actions are for university reactors or plants that are gone and are not shown.
- **Fines:** as listed. A fine proposed and then ordered under one case number counts once; cases the NRC withdrew are left out.
- **Names:** the NRC's separate list of actions against individuals is not read. Descriptions, which can mention people, are never copied. 367 actions have a licensee name that isn't plainly a company (many are hospitals and universities) and are left out. `national.UTILITIES` lists utilities checked by hand whose names have no company word.
- **Checked:** row counts and fines recounted with a separate table reader; every reactor's ownership shares add up to 100%.
- **By hand:** `nuclear.POWER`, `SHUT` and `FUELS` tie docket numbers to plants and counties. A plant not in them is counted as unknown in the log and not shown: add it there.

## Matching the pages that are only a name (2026-12-24)

- **Which pages:** `e-` (names in EPA records) and `w-` (names in Labor Department, Medicare and nuclear records), about 406,000. They now go through the same matching as mine and toxic-release companies: GLEIF, SEC, the CO, CT and OR registers, USAspending, FEC and LDA. Nothing in tpc-match-1.0 was loosened.
- **Register, SEC and parents** (`corporate.link`, `registry.link`): only pages whose name no other page here has, and only when the name is the only one of its kind in the whole source (`alone`; for state registers, one registration in that state), in a state the page covers.
- **Awards, PACs, lobbying** (`money.match`, `names=`): same legal name and a shared state. They come second: a record that fits a company page, even one dropped because it fits two, is never offered to them. The approved lobbying step for reports without "Inc" (`match_short`) isn't used for them.
- **What the page says:** a page over several states says a match is for the company of that name in the state shown.
- **Graph and paths:** `w-` pages with a register entry, SEC filing, award, PAC or lobbying record are in `links.json`; ones with no link never get an edge.
- **Fixed on the way:** looking up a page left an empty `corporate` entry behind, so 2,111 pages (1,679 `e-`, 432 mine or parent) claimed a GLEIF or SEC match with nothing to show. `epa_names_with_lei_or_sec` and `pages_with_lei_or_sec` were too high by those.
- **Counts:** `meta.families.name_pages`.

## Oil and gas wells (2026-12-24)

- **No national file**, so `collector/wells.py` reads twelve states' own well files (Colorado, Michigan, Ohio and West Virginia added 2026-12-26), each on its own: one that can't be read keeps its last good count for 45 days (`wells/<ST>_sums.json.gz`), then drops out. A step after nuclear, before the company pages.
- **Terms read 2026-12-24:** Oklahoma (terms of use: no warranty, user responsible), North Dakota (disclaimer), New Mexico (disclaimer, general reference), Kansas (no guarantee; "None" under constraints), Wyoming (through the state geological survey; asks for credit), California (disclaimer; the national catalog lists it as CC BY), Utah (UGRC, CC BY 4.0: credit, link and a note of changes are on the methods page), Kentucky ("the right to use these data to produce maps, charts, and reports"; the file itself may only be passed on unchanged, so we don't).
- **Left out:** Texas (site policy: noncommercial use, content unaltered) and Pennsylvania (not for commercial use): left out by the owner's decision, 2026-12-24. Colorado (`robots.txt` closes `/documents/`, where the files are), Ohio and West Virginia (`robots.txt` closes the map servers), Louisiana (the open layer has operator numbers, no names, and no stated terms). Not looked at yet: Montana, Arkansas, Mississippi, Alabama, Illinois, Indiana, Michigan (hold), New York (hold), Nebraska, South Dakota, Alaska, Tennessee, Virginia.
- **Kansas:** its zip folder is closed in `robots.txt` in lower case; we use the open data hub its page links to.
- **No single well is published.** `nat/we/<FIPS>.json` has one row per company and county. Lease and well names are often a landowner's and are never read. Raw files are not republished (names of individuals); their SHA-256 is in `meta.json`.
- **Status:** `wells.OK`, `ND`, `WY`, ... turn each state's word into active, idle, orphan, plugged, new or other, from the state's own dictionary (Oklahoma), guide (North Dakota), map legend (Wyoming) or plain words. Permits that never became wells and Oklahoma's NE ("did not find a well at the location reported") are dropped.
- **Kentucky:** the file names the operator "when the well was originally drilled". Those counts are kept apart (`first`) and never added to a company's wells.
- **Names:** an operator must pass `epa_owners.company_name`; others are counted per county (`well_private`), as are wells with no operator on record (`well_none`).
- **Checks:** a state's file is refused if it has far fewer rows than in December 2026 (`SRC`), if most rows aren't wells, or if over 2% have no county.
- **Not in the 10% drop check:** one state's file being down would otherwise block the whole weekly build. A lost state shows as a missing-source warning instead.
- **Orphaned** is marked only by Oklahoma, New Mexico, Wyoming, Michigan and Ohio; the other pages say so.
- **Joined companies:** two records of one company can carry the same wells; the page shows them once (`renderCompany` in `site/nat.js`).
- **Recounted 2026-12-24** from the original files with separate code: 1,602,148 wells, 483 counties, 28,363 company names, no differences by state or county (Kentucky, North Dakota and Wyoming by state only).

## Power plants (2026-12-25)

- **`collector/plants.py`**, after nuclear (same EIA-860 file, which this step then deletes) and before the company pages. Writes `nat/pp/<FIPS>.json`, `plant_*` counts and `plant_rows.json.gz`. The file has contact columns, so the raw copy is never published.
- **Sources:** EIA-860 (public domain, credit EIA) and EPA eGRID (newest workbook on EPA's page). Joined by EIA plant code only. EIA answers the collector's own named user agent; it refuses anonymous scripts, so don't test its site by hand.
- **Names:** `epa_owners.company_name`; or EIA's own type says municipal, cooperative, district, state or federal; or 100 MW or more with a power word and no first name (`epa_owners.power_name`); or `plants.BIG`, read by hand. `plants.may_show` is the same rule for `check_national.py`, which is why the operator's and owners' types are published. Under 100 MW a plant's own name goes when its operator's does.
- **Shares** are weighted by unit size. **Pollution** is eGRID's unadjusted plant total (`UNCO2`, `UNSO2`, `UNNOX`). A company's CO2 adds only plants it runs.
- **No page:** names without a legal form (Tennessee Valley Authority, PacifiCorp, Basin Electric Power Coop) are on county pages only, by the matching rule.
- **First build:** 14,327 plants that can run (1,376,742 MW, the same as EIA's sheet), 1,903 only planned, 4 with no county.

## Pipelines (2026-12-26)

- **`collector/pipelines.py`**, after power plants and before the company pages. Writes `nat/pi/<FIPS>.json`, `pipe_*` counts and `pipe_rows.json.gz`.
- **Sources:** PHMSA. Enforcement cases since 2002 are read each run from primis.phmsa.dot.gov (its robots.txt allows it). The accident files and gas annual reports are on www.phmsa.dot.gov, which refuses scripts: a person downloads them. Never fetch them by script.
- **To refresh:** download `PHMSA_Pipeline_Safety_Flagged_Incidents.zip` and `annual_gas_distribution_2010_present.zip` in a browser, then `python collector/pipelines.py trim <incidents.zip> <gas.zip> --cache <cache>`, which rewrites `data/pipelines/incidents.json.gz`. Commit that file only: the raw ones name the people who filed.
- **Trimmed copy:** no contacts, addresses or coordinates; no town for gas lines to homes and businesses. Reports from 2010 on (one form). Older files are used only for which states an operator is in.
- **Matching:** cases have no place. The states an operator number reports from are the shared fact (tpc-match-1.0 otherwise unchanged). A case with no known state joins no existing page.
- **Names:** `company_name`, or a pipeline word and no first name (`epa_owners.pipe_name`; the 2026 list was read by hand). `pipelines.may_show` is the same rule for `check_national.py`.
- **First build:** 9,830 reports (199 killed, 864 hospitalized, 1,391,399 barrels), 354 with no county, mostly offshore; 5,065 cases, 47 withdrawn ones left out; 1,362 gas systems.

## Map choices (state, color counties by)

- `collector/county_index.py` writes `nat/cty.json`: 20 totals per county, copied from each county file's `counts`. It runs after `families.py`; `check_national.py` rereads a spread of counties against it. `null` is no data, `0` is a real zero.
- Wells cover only the states in `meta.stats.well.by_state`; orphaned wells only the states whose files mark any.
- `meta.county_index` names the columns. Without it (an older build) the page offers only the state filter and the usual county dots.
- A new source: add its column to `COLS` in `county_index.py` and one line to `BY` in `site/nat.js`, under its topic.

## Positions (2026-12-25)

- `national.Shapes` judges every position by the county's real outline (the Census file coal permits already use): drawn within 10 km of it, or 30 km when the point is in no county at all (open water). Before, each county was a circle, which hid about 12,000 sites that were inside long or odd-shaped counties and drew about 3,000 that were not.
- Records without a current county code go to the county that contains them, not the one with the nearest centre.
- If the outline file can't be read, the old circle is used and the log says so.

## Railroads (2026-12-26)

- **`collector/rail.py`**, after pipelines and before the company pages. Writes `nat/rr/<FIPS>.json`, `rail_*` counts and `rail_rows.json.gz`. Three queries to data.transportation.gov (FRA forms 54, 57, 55a), last 10 years, only the columns it needs: never narratives, ages, or the road at a private crossing.
- **Counting:** reports are joined by the FRA's `incidentkey` (gives the FRA's own unique count). Crossing accidents come from form 57 only. Casualties are form 55a, the official count, without suicides.
- **Connecticut** is filed by its old counties: train accidents are placed by map point, crossings and casualties are not placed (`county_index.NOT_IN`).
- **Names:** `company_name`, or a railroad word (`epa_owners.rail_name`; the 2026 list was read by hand). Amtrak is shown under its legal name. "CSX Transportation" has no legal form in the file, so no company page.

## Trucks and buses (2026-12-26)

- **`collector/truck.py`**. FMCSA files on data.transportation.gov (public domain): the crash file (5 years), orders to stop, safety ratings, and inspection totals added up by the site itself. Four big requests, one at a time: the site turns away many small ones (429, 503). Never touch www.fmcsa.dot.gov or osha.gov-style pages by script.
- A carrier gets a row with 5 or more crashes, a deadly or spill crash, or a serious order. Matched by the state it is registered in, never the crash's state. A crash report doesn't say who was at fault, and the page says so.
- Many carriers are one person: a name is shown only if it passes `company_name`.

## Labor board charges (2026-12-26)

- **`collector/labor_pull.py`** reads the NLRB's public case report month by month and keeps only charges against employers under section 8(a). People, addresses and phone numbers are dropped before anything is written. Finished months live in `data/labor/`; the weekly run reads only the newest months. `collector/labor.py` builds from both.
- Town to county through the Census place and county-subdivision lists; `labor.BY_HAND` holds the towns they can't place.
- A charge is a claim. `END` says how each ended.

## Hospitals, home health and hospices (2026-12-26)

- **`collector/health.py`**. Medicare's enrollment, owner, star-rating, infection-penalty and price-notice files (data.cms.gov). Same ownership words as nursing homes. Price notices give no ID; they are matched by name, town and state only.

## FDA recalls and warning letters (2026-12-26)

- **`collector/recalls.py`**. openFDA's enforcement reports: products of one event count once, the most serious stands for it. County from the firm's ZIP code. The warning letters export holds 1,000 letters, not all, with no address: those rows have no state, so they join nothing.

## Product and car recalls, FTC orders (2027-01-01)

- **`collector/goods.py`**. CPSC's recall feed (names a company and its town: joined by name and state, county from the town), NHTSA's recall file (no address: name pages only) and CPSC's settlements from the Federal Register's API (name pages only). NHTSA cuts the filer's name at 40 characters, so the full legal name is read from the start of its own summary when it is plainly the same company.
- **`collector/trade.py`**. FTC proposed consent orders from the Federal Register's API. ftc.gov turns programs away, and so does fsis.usda.gov (meat plants): neither is fetched by script.
- Search letters must be unique (`test_sections`). Banks and nonprofits shared letters with lobbying and mines until this date.

## State environmental orders (2027-01-01)

- **`collector/stateorders.py`**. Texas (TCEQ orders and judgments), Connecticut and Delaware, from the states' open-data portals. Terms read 2027-01-01: TCEQ calls its web content public domain and asks for credit; Connecticut's files are marked public domain; Delaware's are public data, as is, with no limit on reuse. The hold on Texas covers only its tax list (9cir-efmm).
- Seen and not used: Texas notices of violation and enforcement (they name the site, not the owner), Maryland air permits and Texas water permits (EPA already covers them).

## Raw archive and the name rule (2027-01-01)

- **`collector/raw_archive.sh`** puts the month's raw files in a public release, only those in `national.PUBLISHED_RAW`. Files over 2 GB go up in parts. It runs after the site update starts, so it can't hold the site back.
- **Tightening `epa_owners.company_name` stops every site update until a national run on the new code has finished:** build.yml checks the published files with today's rule. Push such a change only when a national run can start at once.

## SEC cases and meat plants (2027-01-01)

- **`home/sec_cases.py`** (this PC, weekly with the SEC run; OK'd 2027-01-01) reads the SEC's two case lists and keeps companies only. **`collector/seccases.py`** groups releases by file number; name-only pages. Parties that can't be split with certainty are left out.
- **`collector/meat.py`**. USDA's plant directory and demographic file, downloaded by hand (fsis.usda.gov refuses programs) and reduced with `--pack` to `data/usda/plants.json.gz`. Refresh: download both CSVs again and run the command in the file's header.
- **Names:** `epa_owners.PERSON_AND` now hides 'JANE DOE AND ACME LLC' everywhere (378 names on 2027-01-01).

## Banks and lenders (2026-12-26)

- **`collector/banks.py`**. FDIC (active banks), OCC and Federal Reserve orders against institutions, CFPB actions and complaint totals (never a single complaint). The FDIC's own orders have no file a script may read.
- The CFPB gives no place. Its rows have no state and only go on pages that are a name alone. Joining them to other pages would loosen tpc-match-1.0 and needs an OK.
- Bank names without a legal form ("FirstBank") are allowed by `banks.may_show`; family trusts never.

## Barred companies (2026-12-26)

- **`collector/banned.py`**. The HHS inspector general's list is fetched each run. SAM.gov's terms don't allow automated downloads: a person downloads the public exclusions file, then `python collector/banned.py --pack <zip> data/sam/exclusions.json.gz`. Without it, only health program bans show, and the page says so.
- People are skipped unread. The name rule is stricter than elsewhere (`banned.shown`): anything that reads like a person's name or a doctor's own practice is withheld.

## Nonprofits (2026-12-26)

- **`collector/nonprofits.py`**. IRS list of exempt organizations, the yearly Form 990 extract and the auto-revocation list. Listed from $1 million in yearly revenue, on company pages from $5 million. Private foundations are counted, never listed. Leaders' pay is the return's own total; nobody's own pay is read.

## Private fundraising (2026-12-26)

- **`home/form_d.py`** runs on Lu's PC after `sec_national.py` (the SEC refuses GitHub's servers) and publishes `formd.json.gz` on the sec-data branch. It never opens the tables that name officers, signers or salespeople. **`collector/raises.py`** builds from it. Pooled funds under $25 million are left out; 500 offerings listed per county at most.

## Federal lawsuits (2026-12-26)

- **`collector/courts.py`**. The Federal Judicial Center's civil case file. Its robots.txt keeps scripts out of `/research/idb/`, so a person downloads "Civil Cases 10 Year File" once a year and packs it (command in the file's header). The pack in `data/courts/` holds totals only: never who sued, no docket numbers.
- Codes come from CourtListener's open-source copy of the code book. `test_codes` covers the court list; the state of each court was checked against the home counties in the file.
- A county names a company only with 3 or more suits from there. Company pages need 10.
- The file doesn't say where a company is based. Using the court's state as the shared fact would loosen tpc-match-1.0 and needs an OK, so suits join only pages that are a name alone.

## Adding a kind of record

One line in `collector/sections.py`, a collector like `rail.py`, its line in `families.LABOR` (id, date, sums) and `labor_sort`, map columns in `county_index.py`, name rules in `check_national.py`, a step in `national.yml`, and one block in `site/sect.js`. Search tags, page sections, filters and coverage lines follow from those.

## Filters (2026-12-26)

- **Lists:** `QF` in `site/nat.js` and `filters` in `site/sect.js`: `[group, label, test]`. Same group is "or", different groups are "and". Company lists hold up to 500 rows (`OSHA_MAX`, `ROWS_MAX`).
- **Company page (Jan 2 2027):** a short version (up to 5 lines), then topics that open, most serious first. `companyPart` in `site/nat.js` lists the topics, `brief` writes each one's line and its candidates for the short version (`[weight, big figure, words, 1 if red]`), and a kind in `sect.js` needs `top` for the same; `ORDER` is the order after that. The caveats are the topic's note, behind “What this does and doesn’t mean”. Joined records that list the same inspection, wage case, EPA site or EPA case show it once, with totals recounted from the rows (only when every list is whole).
- **Search:** each page's record kinds are letters (`osha_companies.HAS`) in `search.json`, `names.json` and `ws/`.
