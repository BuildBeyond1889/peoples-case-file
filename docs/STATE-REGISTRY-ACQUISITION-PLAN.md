# State registry acquisition plan (US business registries)

*Planning document for The People's Case (TPC). Written November 28, 2026.*

> **This is a plan, not a record of work done.** Nothing in it has been acquired, signed, sent, bought or built. No account was created, no agency was contacted, no data file was downloaded for this plan, and `docs/ENGINE.md`, the engine code and all databases are unchanged. Every "do X" below is a **RECOMMENDATION** for Lu to accept or reject. Lu does every account, signature, letter and payment himself.
>
> **Companion documents:** [`STATE-REGISTRY-SURVEY.md`](STATE-REGISTRY-SURVEY.md) (the 50-state survey and its 27-item human-check list, unchanged), [`ENGINE.md`](ENGINE.md) (the identity engine as built), and [`state-registry-plan/AGENCY-INQUIRY-DRAFTS.md`](state-registry-plan/AGENCY-INQUIRY-DRAFTS.md) (draft letters to agencies, written separately; not sent).
>
> **Not legal advice.** Readings of licences and statutes here are a non-lawyer's reading of the text. Items marked "ask counsel" need a lawyer, for example a law-school clinic or a media-law pro bono group.

**Evidence labels (used on every factual claim):**
- **VERIFIED**: an official page, document, metadata record or statute was read this round or in the survey (the source is linked).
- **SNIPPET**: only a search-engine summary or an unofficial copy of an official text was seen.
- **ESTIMATE**: an inference, background knowledge or a third-party claim.
- **UNKNOWN**: not found.
- **RECOMMENDATION** marks advice. **ASSUMPTION** marks something taken as true for planning without evidence.

In tables, the label sits in a confidence column or in brackets after the claim.

---

## Contents
1. [Executive summary](#1-executive-summary)
2. [Current TPC coverage baseline](#2-current-tpc-coverage-baseline)
3. [Fifty-state acquisition matrix](#3-fifty-state-acquisition-matrix)
4. [Licensing and permitted-use matrix](#4-licensing-and-permitted-use-matrix)
5. [Twenty-seven-item human verification tracker](#5-twenty-seven-item-human-verification-tracker)
6. [Dataset priority rankings](#6-dataset-priority-rankings)
7. [Immediate acquisition opportunities](#7-immediate-acquisition-opportunities)
8. [Historical corporate identity architecture](#8-historical-corporate-identity-architecture)
9. [Reported-person data model](#9-reported-person-data-model)
10. [Identity-resolution integration design](#10-identity-resolution-integration-design)
11. [Federal and alternative source analysis](#11-federal-and-alternative-source-analysis)
12. [Phased implementation roadmap](#12-phased-implementation-roadmap)
13. [Cost scenarios](#13-cost-scenarios)
14. [Unresolved risks and decisions for Lu](#14-unresolved-risks-and-decisions-for-lu)
15. [Recommended next implementation milestone](#15-recommended-next-implementation-milestone)
16. [Corrections to the survey found in this round](#16-corrections-to-the-survey-found-in-this-round)

---

## 1. Executive summary

**Where TPC stands.** TPC already holds 12.9 million state entities from five free files: CO, CT, NY, OR, and TX (Comptroller) [VERIFIED, `ENGINE.md` and the coordinator's baseline]. They sit in a separate lookup index, `states_index.sqlite`. Kentucky appears only as per-company lookups in the canonical store. The index keeps **one row per registry number and overwrites it on every re-import**. Status, name and agent changes between pulls are therefore lost unless the raw file is kept, and nothing in the index records *when* something changed [VERIFIED, code read: `engine/stateindex.py`, `engine/store.py`].

**What this round found:**

1. **History beats breadth.** Three states already loaded publish full, official filing histories for free:
   - CO `casm-dbbj`: 21.85M transactions with received and effective dates
   - NY `63wc-4exh` (all filings), `3gg2-jgnp` (status after each filing) and `ekwr-p59j` (name history)
   - CT `ah3s-bes7` (filing history) and `enwv-52we` (name changes)

   These fill TPC's biggest gap: who a company was, and what state it was in, on a past date [VERIFIED, dataset metadata]. TPC can't use them well until it has an append-only history store (section 8).
2. **Licences are better than feared in some places and worse in others** [VERIFIED unless noted]:
   - CO and most CT datasets are tagged Public Domain. OR's portal data is public domain by statute, ORS 276A.368(3). Iowa and DC are CC BY 4.0.
   - New York has **no dataset licence**. It runs on the OPEN-NY Terms of Use, a revocable contract that also bars access "by using an automated device, script, bot". TPC's NY pull was scripted.
   - Two CT child datasets (Agents, Filing History) carry no licence tag.
3. **Kentucky, the most important free source, is less settled than the survey said** [VERIFIED]:
   - The public Subscriber Agreement (v4.4, Oct 2026) lists only the $2,000/month business-entity tier and has no $0 option.
   - The free non-commercial tier rests only on the SOS web page.
   - KRS 61.874(5) makes it unlawful to "knowingly allow" commercial use of records obtained non-commercially [SNIPPET, unofficial statute mirror]. That puts any bulk export of KY data at risk.
4. **Texas has a rich official file, and TPC's current TX data isn't it** [VERIFIED]:
   - The SOS Master Unload ($1,350) has a public v1.2 JSON spec with name history, mergers and conversions, filing history, an audit log and charter officers.
   - TPC's current TX data is the Comptroller's active franchise-taxpayer list. Its letter status codes (A, R, F…) are **not** the SOS's integer status codes 1–24.
5. **Privacy, not licensing, is the binding constraint on officer data** [VERIFIED]:
   - CT Principals carry a residence street address in 1,738,254 of 1,806,940 rows.
   - The FL corporate file carries up to six officers with addresses.
   - TX SOS personal officer and agent records carry full addresses.
   - Minnesota has a "Home Office" address type.
   - Kentucky's officer files have **no** address fields, which suits TPC.

   No officer data should be loaded until the reported-person model in section 9 exists.
6. **Nothing is fully cleared.** By provisional status, the 72 dataset rows in section 4 are: 8 APPROVED, 25 CONDITIONAL, 2 RESEARCH ONLY, 2 BLOCKED, 35 UNKNOWN. Of the survey's 27 human checks, 14 remain OPEN, 11 are PARTLY ANSWERED and 2 are ANSWERED pending written confirmation (section 5).

**What to do (RECOMMENDATION):**
- **Phase A** (letters and browser checks by Lu) comes first. KY, TX, MN, NY, FL and the CT child datasets are its top questions.
- **Then a small, gated build milestone, "registry-history-0"** (section 15): a licence register plus append-only snapshot, observation and event tables in a *separate* store. It is tested only against datasets whose terms are already APPROVED (CO `4ykn-tg5h` and `casm-dbbj`, CT `n7gp-d28j` and `enwv-52we`). NY and the CT child datasets join after their terms questions are answered.
- **Money waits.** The survey's $8,415 cheap-purchase shortlist holds up arithmetically. But no item on it has republication terms that were read and found to allow TPC's use, so none should be bought before Phase A (section 13).

---

## 2. Current TPC coverage baseline

*Source: the coordinator's read-only inspection on Nov 28 2026 (`00_baseline.md`), checked against `engine/stateindex.py` and `engine/resolve.py` for this plan. Git: branch `research/state-registry-survey` at `85adc09`; `engine-v1.0-corporate-identity` tag → `f572ead`; `main` = `b525dfb` [VERIFIED].*

### 2.1 Canonical store (`E:\pcf-data\engine\tpc.sqlite`, 5.76 GB)

| Table | What it does for registry data | Limitation for history | Evidence |
|---|---|---|---|
| `entity` | One TPC ID per real company; has a `status` column | Current status only; `update_location` overwrites it | VERIFIED (code) |
| `identifier` | Scheme + value, issuer, jurisdiction, `valid_from` / `valid_to`, verification | Good basis; dates rarely filled for state numbers | VERIFIED |
| `alias` | Names with kind (legal / former / as_listed / trade) and validity dates | Good basis for name history | VERIFIED |
| `record` | Raw source record per (source, key) | `INSERT OR REPLACE`: a re-pull **overwrites the raw copy** | VERIFIED |
| `fact` | Value per (entity, source, key) | `INSERT OR REPLACE`: **only the latest value survives**; one date (`observed`) | VERIFIED |
| `relationship` | Typed edge with start, end, observed, source, source_key, evidence, confidence, verification | `INSERT OR IGNORE`, so earlier rows survive. The right home for merger and conversion edges | VERIFIED |
| `link`, `candidate`, `audit`, `coverage` | Match decisions, review pairs (never auto-merged), audit trail, per-source coverage | — | VERIFIED |

State identifiers in the canonical store today: `KY_SOS` 228, `REG:US-DE` 4, `REG:DE` 3, `REG:US-PR` 1. There are 1,824 `fact` rows from `ky_sos` [VERIFIED, baseline].

### 2.2 State lookup index (`states_index.sqlite`, 3.5 GB + 443 MB WAL)

Table `state_entity` has primary key (state, number). Columns: name, legal, core, type, status, formed, dissolved, formed_in, city, pstate, naics, dataset, last_seen. The import is an **upsert that overwrites** name and status; `last_seen` is the only date of TPC's own [VERIFIED, `engine/stateindex.py`].

| State | Dataset | Source rows | Entities | Imported | What the importer keeps / misses | Evidence |
|---|---|---|---|---|---|---|
| CO | `4ykn-tg5h` | 3,142,085 | 3,142,084 | 2026-11-27 | Includes dissolved entities (statuses such as Voluntarily Dissolved 606K, Administratively Dissolved 158K) but the file has **no dissolution date**, so `dissolved` is empty | VERIFIED |
| CT | `n7gp-d28j` | 1,310,261 | 1,310,243 | 2026-11-28 | Keeps the dissolution date (319,473 rows), NAICS (625,493) and 27 statuses. **The mapping does not keep `business_email_address` or the owner-demographic survey flags** (confirmed by reading the CT lambda in `DATASETS`) | VERIFIED |
| NY | `n9v6-gdp6` | 4,288,274 | 4,288,273 | 2026-11-28 | Active-only source; the importer **hard-codes status 'Active'** | VERIFIED |
| OR | `tckn-sxa6` | 1,593,752 | 571,347 | 2026-11-28 | Active-only, one row per associated name; status hard-coded 'Active'; one row kept per registry number | VERIFIED |
| TX | `9cir-efmm` (Comptroller, data.texas.gov) | 3,553,590 | 3,553,559 | 2026-11-28 | Active franchise-tax permit holders. Status = the file's `sos_status_code` letters (A 2.89M, R 357K, F 57K, Y, C) or "Active franchise taxpayer" (243K), not decoded; `formed_in` empty; number = **Comptroller taxpayer number**, not an SOS file number | VERIFIED |
| KY | — | — | — | — | Per-company SOS lookups for pilot mine companies only, held in the canonical store (officers as filed in `record`) | VERIFIED |

**Kept:** registry number, name, type, status, formation and dissolution dates, formation jurisdiction, principal city and state, NAICS.
**Not kept in the index:** officers, registered agents, people's names or addresses, emails, owner-demographic flags [VERIFIED, module docstring and mappings].

**Raw files are kept whole.** `download()` saves the complete dataset CSV, all columns, under `E:\pcf-data\engine\bulk\states\<st>\<dataset>.csv` [VERIFIED, `engine/__main__.py` line ~280]. For CT that means the raw file on disk *does* contain business emails and demographic flags, even though the index doesn't. For NY it contains `chairman_name` and address. `download()` also **returns the existing file if one is present**, so a second `state-import` re-imports the same snapshot rather than taking a new one [VERIFIED, code]. A dated snapshot folder is needed before history can accumulate.

### 2.3 History gaps in the code (coordinator's reading, confirmed)
1. **No append-only history.** `fact`, `record` and `state_entity` overwrite on re-ingest. Raw files under `bulk\` (with SHA-256 manifests) are the only record of past states [VERIFIED].
2. **One date per fact.** There's no separate effective date, agency-recorded date or TPC-obtained date [VERIFIED].
3. **No reported-person table.** People exist only as MSHA person entities (matched by MSHA ID) or inside raw records [VERIFIED].
4. **State numbers barely in the canonical store.** `REG:US-XX` isn't in the `SINGLE` set. However, `resolve.py` already treats any `REG:` scheme as single-valued in its contradiction checks (lines ~81, ~139, ~215) [VERIFIED, code read for this plan; this refines the baseline note].
5. **Relationship table is ready.** It already supports start, end, observed, source_key and verification, which is enough for registry events such as merged_into, converted_to and foreign_qualification_of [VERIFIED].

---

## 3. Fifty-state acquisition matrix

One row per state, split into three tables for width. Sources are the survey matrix plus this round's notes. "This round" means verified or re-checked on 2026-11-28 in the acquisition-plan research. "Survey" means the 2026-11-28 survey, not re-checked. **Confidence** is the strongest label that applies to the row's key claims. Where a cell says UNKNOWN, the notes were silent.

### 3a. Access routes and requirements

| State | Agency | Official dataset / portal | Bulk | API | Search-only | Paid requirement | Free requirement | Conf. |
|---|---|---|---|---|---|---|---|---|
| AL | Secretary of State, Business Entities | [downloads page](https://www.sos.alabama.gov/business-entities/business-downloads) (PDF forms only) | No | No | Yes | None found | Free search | VERIFIED (absence) |
| AK | DCCED, Division of Corporations | [site](https://www.commerce.alaska.gov/web/cbpl/Corporations) | None found | No | Yes, plus free PDFs | None found | Free search | SNIPPET |
| AZ | Arizona Corporation Commission | [public records](https://azcc.gov/public-records-request); Arizona Business Center | Discretionary "Database Extraction Request" | No | Yes | Labour $25/hr ($30 commercial); "may be denied" | Commercial-use statement; ID verification from Jul 20 2026 | VERIFIED fees / SNIPPET |
| AR | SOS via Tyler Arkansas | [bulk download](https://portal.arkansas.gov/service/ar-corp-bulk-data-download/) | Paid, subscriber FTP | No | No | Price not shown; list builder ~$20 per 200 records | Subscriber account | VERIFIED + SNIPPET |
| CA | SOS, bizfileOnline | [information requests](https://www.sos.ca.gov/business-programs/business-entities/information-requests); [calicodev](https://calicodev.sos.ca.gov/) | Entity Master Unload unverified | Key-gated, per entity | Effectively | Vendor figure $100/$800/$900, possibly UCC | Free API key sign-up; quotas UNKNOWN | VERIFIED portal / ESTIMATE price |
| CO | Department of State (CDOS) | data.colorado.gov `4ykn-tg5h`, `casm-dbbj`, `u7sb-g482` | **Yes, free** | SODA | No | Business Master File $3,000/yr monthly or $12,000/yr weekly, which duplicates free data | None | VERIFIED |
| CT | Secretary of the State (SOTS) | data.ct.gov `n7gp-d28j` + `qh2m-n44y`, `ka36-64k6`, `ah3s-bes7`, `enwv-52we` | **Yes, free** | SODA | No | Only UCC images ($1,000/yr) | None | VERIFIED |
| DE | Division of Corporations (ICIS) | [entity search](https://icis.corp.delaware.gov/ecorp/entitysearch/NameSearch.aspx) | No public bulk; "remote access" for listed registered agents only (SNIPPET) | No | Yes | Per entity: $10 status, $20 detail (third-party figure) | Free fields: name, file no., formation date, agent | VERIFIED |
| FL | Division of Corporations (Sunbiz) | [Data Downloads](https://dos.fl.gov/sunbiz/other-services/data-downloads/) | **Yes, free**, daily + quarterly | No (public SFTP) | No | None | Public SFTP login published on the page (not reproduced here) | VERIFIED |
| GA | SOS via Georgia Technology Authority | [bulk corporations data](https://georgia.gov/bulk-corporations-data) | Paid | No | No | $1,000 one-time, or $100 + $500/mo FTP; signed agreement + W-9 | — | VERIFIED (agreement link returned 404 this round) |
| HI | DCCA, Business Registration Division (BREG) | [FAQ](https://www.cca.hawaii.gov/?p=14749); new portal Jul 6 2026 | No | No | Yes | Legacy list builder (404); price UNKNOWN | — | SNIPPET |
| ID | SOS, SOSBiz | [public records requests](https://sos.idaho.gov/public-records-requests/) | No | No | Yes | $30 master-list registration covers UCC and liens only | — | SNIPPET |
| IL | SOS, Department of Business Services | Statutes [805 ILCS 180/50-5](https://codes.findlaw.com/il/chapter-805-business-organizations/il-st-sect-805-180-50-5/), [805 ILCS 5/1.25](https://codes.findlaw.com/il/chapter-805-business-organizations/il-st-sect-805-5-1-25/) | **Required by statute as open data**; file not located | No | No | Paid lists (14 IAC 150): $180/yr monthly, $318/yr daily (SNIPPET) | Statute: open licence, no registration | VERIFIED statute (secondary host) / SNIPPET |
| IN | SOS, INBiz | [fee analysis](https://www.in.gov/sos/business/files/Regulatory-Analysis-Business-Entity-Bulk-Data-Fees-LSA-25-155-OMB-2025-01R.pdf) | Paid | No | No | $8,000 one-time; $9,500 with monthly updates; $500/mo updates | INBiz account | VERIFIED |
| IA | Secretary of State | Iowa data portal [dataset 554](https://catalog.data.gov/dataset/active-iowa-business-entities) | **Yes, active only** | CSV/JSON endpoints | No | UNKNOWN | None | VERIFIED (data.gov harvest record) |
| KS | Secretary of State | [Records Access Request form](https://kssos.org/forms/Elections/RAR.pdf) | Paid lists | No | No | Active lists $150 per type, $200 all for-profit; full DB by quote from INK | K.S.A. 45-220(c)(2) certification | VERIFIED |
| KY | SOS Bulk Data Service via Kentucky.gov (Tyler Kentucky) | [Bulk Data Service](https://www.sos.ky.gov/bus/Pages/Bulk-Data-Service.aspx); [File Descriptions](https://sos.ky.gov/bus/Pages/File-Descriptions.aspx) | Yes, by subscription | No | No | Agreement v4.4 lists only "Business entity lists – $2,000 per month" + $75/yr Kentucky.gov fee | SOS page only: "non-commercial users … not required to pay a monthly subscription fee" | VERIFIED (this round) |
| LA | SOS Commercial Division (geauxBIZ) | [business filings search](https://www.sos.la.gov/BusinessServices/SearchForLouisianaBusinessFilings/Pages/default.aspx?PF=1) | No | Paid Commercial API, per entity | Yes | $500/yr API | — | SNIPPET |
| ME | SOS, Corporations | [bulk data](https://www.maine.gov/sos/corporations-commissions/bulk-data) | Paid subscription (InforME) | No | No | $600/mo full; $1,200/mo with inactive (a third party says $1,000) | — | SNIPPET (this round) |
| MD | State Dept. of Assessments and Taxation (SDAT) | [businesses](https://dat.maryland.gov/businesses/Pages/default.aspx) | No (open data has an aggregate count only, `ftgf-3uby`) | No | Yes | None found | — | VERIFIED + SNIPPET |
| MA | Secretary of the Commonwealth, CorpWeb | [email service](https://corp.sec.state.ma.us/CorpWeb/EmailService/NewUser.aspx) | No | No | Yes | None found | — | SNIPPET |
| MI | LARA Corporations Division (MiBusiness Registry) | [new system](https://www.michigan.gov/lara/bureau-list/cscl/corps/mibrp/new-system) | None found; FOIA route | Legacy SearchApi UNKNOWN | Yes | FOIA labour fees (MCL 15.234, SNIPPET) | — | SNIPPET (all michigan.gov pages returned 403) |
| MN | SOS Business Services (MBLS) | [implementation guide](https://sos.mn.gov/media/d3skshdo/business-bulk-order-implementation-guide-and-record-layout.pdf); [non-paying form](https://www.sos.mn.gov/media/5123/bulkrequestcorp_non-paying.pdf) | Yes, on request, monthly | No | No | Commercial licence, fee "on request" (SNIPPET: $710) | Certification: "news media, a journalist, a researcher or have a non-commercial use"; MBLS account for delivery | VERIFIED (this round) |
| MS | SOS Business Services | [Business Reports](https://corp.sos.ms.gov/corpreporting/Corp/BusinessSearch3) | Partial: filtered Excel export | No | Mostly | None found | — | SNIPPET |
| MO | SOS Corporations | [about](https://www.sos.mo.gov/business/corporations/about.asp) | No | No | Yes | Officer lists by paid written request | — | VERIFIED |
| MT | SOS Business Services | [MCA 2-15-403](https://mca.legmt.gov/bills/mca/title_0020/chapter_0150/part_0040/section_0030/0020-0150-0040-0030.html) | Paid (SIMS data file) | No | No | ~2 cents per record (ARM 44.5.121) | — | VERIFIED statute / SNIPPET price |
| NE | SOS via Nebraska.gov | [Neb. Rev. Stat. § 33-101](https://nebraskalegislature.gov/laws/statutes.php?statute=33-101) | Paid | No | No | Batch $15 per 1,000; full DB $300/wk, $800 or $1,000/mo | Batch agreement, reported 6-month minimum | VERIFIED statute |
| NV | SOS Commercial Recordings | [pricing guide](https://nvsosuat.nv.gov/SOSServices/AnonymousAccess/PricingGuide.aspx) | Paid | No | No | Full dump $125; $500/mo unlimited | SOS account | SNIPPET |
| NH | SOS Corporation Division | [business FAQs](https://www.sos.nh.gov/corporations-0/business-faqs) | Paid; price UNKNOWN | No | No | UNKNOWN | — | SNIPPET |
| NJ | Div. of Revenue and Enterprise Services (DORES) | [N.J.A.C. 17:34-4.1](https://regulations.justia.com/states/new-jersey/title-17/chapter-34/subchapter-4/section-17-34-4-1/) | Regulated bulk | No | Thin free search | Fees by regulation; direct cost for a bona fide non-profit's one-time mission use | — | SNIPPET (this round) |
| NM | SOS Business Services | [IPRA page](https://www.sos.nm.gov/legislation-and-lobbying/legal-resources/ipra-request-information/) | No entity bulk found | No | Yes | — | IPRA request | VERIFIED |
| NY | Department of State, Division of Corporations | data.ny.gov `n9v6-gdp6`, `63wc-4exh`, `3gg2-jgnp`, `ekwr-p59j`, `dnbf-xifz` | **Yes, free** | SODA | No | 19 NYCRR Part 155 aggregate sales; fees UNKNOWN | [OPEN-NY Terms of Use](https://data.ny.gov/download/77gx-ii52/application/pdf) | VERIFIED (this round) |
| NC | SOS Business Registration | [data subscription fees](https://sosnc.gov/fees/by_title/_data_subscriptions) | Paid subscription | No | No | $750 setup + $2,000 per state fiscal year | Contract; scripted searches "not permitted" (SNIPPET) | VERIFIED fees (this round) |
| ND | SOS FirstStop | [data list requests](https://www.sos.nd.gov/services/data-list-requests) | Paid | No | No | Active list $40 per type; all records $1,440/mo | Order by phone or email | VERIFIED |
| OH | SOS Business Services | [business reports](https://www.ohiosos.gov/businesses/business-reports/) | Partial: free monthly reports | No | No | None found | Bot challenge blocks scripted access | SNIPPET (this round; page behind Cloudflare) |
| OK | Secretary of State | [bulk orders](https://oklahoma.gov/sos/businesses/business-services/bulk-orders.html) | Paid | No | No | Master $500; weekly $150; custom $1 per 40 records | — | VERIFIED |
| OR | SOS Corporation Division | data.oregon.gov `tckn-sxa6`, `esjy-u4fc` | **Yes, active only**, plus monthly new businesses | SODA | No | Special Search for inactive records, $150 per search (SNIPPET) | None | VERIFIED (this round) |
| PA | Department of State, Bureau of Corporations | [record searches](https://www.pa.gov/agencies/dos/programs/business/information-services/record-searches.html) | "Bulk data" mentioned; price UNKNOWN | No | No | $15 per entity history printout; bulk UNKNOWN | — | SNIPPET |
| RI | Department of State | [data subscription](https://sos.ri.gov/divisions/business-services/business-data-hub/data-subscription) | Paid, plus free weekly new-entity export | No | No | $250 active + $50 inactive one-time; daily feed $3,000/$3,600 a year + setup | Data/Image Subscription Agreement | SNIPPET |
| SC | SOS via Tyler/SCI | [DGS page](https://scdgs.sc.gov/service/secretary-state-bulk-data-images-and-notary-registration) | Paid | No | No | $12,000/yr; $20,000 with UCC; monthly new filings $3,850/yr (2023) | Agreement with original signatures | VERIFIED + SNIPPET |
| SD | Secretary of State | [database downloads](https://sdsos.gov/business-services/databasedownloads.aspx) | Paid | No | No | $1,500 setup incl. full DB; updates ~$750/mo or $250/wk (mapping ESTIMATE) | Non-assignable | VERIFIED + ESTIMATE |
| TN | SOS (TNBEAR, possibly replaced by TNCaB) | [DB Download Wizard](https://tnbear.tn.gov/ECommerce/DBDownloadWizard.aspx) | Possibly paid | No | No | $1,000 full + $50 per weekly update (SNIPPET); may be gone since TNCaB (Feb 18 2025, vendor claim) | — | SNIPPET (site refused connection this round) |
| TX | Secretary of State + Comptroller | SOS [bulk order](https://www.sos.texas.gov/corp/bulk-order.shtml); Comptroller [tax files](https://comptroller.texas.gov/data/openrec/requests/taxfiles.php); data.texas.gov `9cir-efmm` | SOS paid; Comptroller FTACT/FTOOB/FTOFFDIR through an account (cost UNKNOWN) | No | No | SOS Master Unload $1,350; daily $60; weekly $20 | SIFT account (Comptroller); SOSPortal account (SOS) | VERIFIED (this round) |
| UT | Division of Corporations | [data request](https://secure.utah.gov/datarequest/businesses/index.html) | Paid | No | No | $0.01 per record full list; custom $5 for 200 then $0.05 each | utah.gov subscriber account | VERIFIED |
| VT | SOS, bizfilings | [2025 SOS testimony](https://legislature.vermont.gov/Documents/2026/Workgroups/House%20Energy%20and%20Digital/Data/W~Lauren%20Hibbert~Transparency%20and%20Accessibility%20of%20SOS%20Data~4-29-2025.pdf) | Likely free weekly "Bulk Database Download" | No | No | UNKNOWN | UNKNOWN | SNIPPET |
| VA | State Corporation Commission, Clerk's Office (CIS) | [CIS DataSales](https://cis.scc.virginia.gov/DataSales/DownloadBEDataSalesFile) | Weekly ZIP; price UNKNOWN | No | No | Exhibit B fee UNKNOWN ($1,000/mo legacy page; $150/mo 2014 blog) | Bulk Sales Licence Agreement (third-party copy read) | SNIPPET + ESTIMATE (this round) |
| WA | SOS Corporations & Charities (CCFS) | [data.gov stub](https://catalog.data.gov/dataset/corporations-search-washington-state); [Advanced Search](https://ccfs.sos.wa.gov/#/AdvancedSearch) | Discontinued (old URL 404) | No | Search + CSV export of results | None | — | VERIFIED |
| WV | SOS Business & Licensing | [request form](https://sos.wv.gov/sites/default/files/2026-04/BED_RequestForm.pdf); [resale contract](https://sos.wv.gov/sites/default/files/2026-04/BulkDataResaleContract.pdf) | Paid | No | No | $12,000 full DB; updates $1,750/mo (form) vs $1,000/mo (statute) | Non-resale checkbox; no waiver on the form | VERIFIED form / SNIPPET statute (this round) |
| WI | DFI Corporations Bureau | [Form CORP51](https://dfi.wi.gov:443/Documents/BusinessServices/BusinessEntities/Forms/CORP51.pdf) | Paid | No | No | $40 per full file; new formations $5 | Mailed check | VERIFIED |
| WY | SOS Business Division | [download form](https://sos.wyo.gov/Forms/Business/General/WYSOS-BusinessDatabaseDownload.pdf) | Paid | No | No | $850 one month (max two a year); $5,100 six months; $10,200/yr | — | VERIFIED |

### 3b. Terms, coverage and identifiers

| State | Commercial-use restriction | Subscriber agreement | Historical / dissolved included | Active vs inactive distinguishable | Entity types incl. foreign | Identifiers | Conf. |
|---|---|---|---|---|---|---|---|
| AL | UNKNOWN | None | In search; depth UNKNOWN | In search (ESTIMATE) | UNKNOWN | Entity ID (search) | VERIFIED (absence) / UNKNOWN |
| AK | UNKNOWN | None | Pre-2004 documents may be on microfilm | UNKNOWN | Includes ANCSA corporations | Entity number | SNIPPET |
| AZ | Commercial-use statement and higher labour rate | Extraction request; terms UNKNOWN | Legacy archive modernized 2023 | UNKNOWN | UNKNOWN | ACC entity ID | VERIFIED fees / SNIPPET |
| AR | UNKNOWN | Subscriber account; terms UNKNOWN | Status filter, so inactive selectable | Yes (filter) | "All entity types" | Filing number (ESTIMATE) | VERIFIED + SNIPPET |
| CA | UNKNOWN (API terms behind sign-in) | API key terms unread | Active, suspended, dissolved, forfeited in search | Yes (search) | GPs and LLPs excluded online | Entity number | VERIFIED portal |
| CO | None for open data (Public Domain tag). CO SOS website terms ban robots and data mining on coloradosos.gov | None | **Yes**, since 1864, all statuses | Yes (`entitystatus`) | All, incl. foreign; `jurisdictonofformation` (sic) | `entityid` | VERIFIED |
| CT | None stated in portal terms | None | Yes: Forfeited 369K, Dissolved 322K and others | Yes (`status`, `sub_status`) | All, incl. foreign (`citizenship`, `formation_place`) | `accountnumber` (ALEI), internal `id` | VERIFIED |
| DE | "Strictly prohibits mining data"; automated tools may get access suspended | Registered-agent remote access only (contract not public) | Paid per entity | Paid (status costs $10) | UNKNOWN | File number | VERIFIED |
| FL | None found ("informational purposes", "as is") | None | **Conflict**: main page says "all active data"; Quarterly page says "all data on record" | Yes (Status A/I field) | DOMP, DOMNP, FORP, FORNP, DOMLP, FORLP, FLAL, FORL, NPREG, TRUST, AGENT | Document number (6 or 12 chars); FEI number | VERIFIED (this round) |
| GA | UNKNOWN | Sales/service agreement (link 404) | UNKNOWN | UNKNOWN | UNKNOWN | Control number (ESTIMATE) | VERIFIED price |
| HI | UNKNOWN | — | In search (ESTIMATE) | UNKNOWN | ~90k active entities | File number | SNIPPET |
| ID | UNKNOWN | — | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | SNIPPET |
| IL | Statute: "information purposes only"; open licence, no registration | None by statute | UNKNOWN | UNKNOWN | LLCs, foreign LLCs, corporations | File number (SNIPPET) | VERIFIED statute |
| IN | UNKNOWN | INBiz account terms | "All businesses that have been registered" | Yes (ESTIMATE) | UNKNOWN | Business ID | VERIFIED |
| IA | CC BY 4.0 (attribution) | None | **No**, active only | n/a | Excludes sole proprietorships and partnerships | Business number (column list UNKNOWN) | VERIFIED |
| KS | **K.S.A. 45-230**: no name and address lists for solicitation; up to $500 per violation | Certification under 45-220(c)(2) (text UNKNOWN) | Active only (lists) | n/a | Lists by type | Business entity ID | VERIFIED |
| KY | **KRS 61.870(4) / 61.874(4)-(5)** commercial-purpose regime; the free tier ends if use "changes to commercial" | Kentucky.gov Subscriber Agreement v4.4: no redistribution, retention or storage clause | Probably: Status A/I/D (ESTIMATE until confirmed) | Yes (Status A/D/I; Standing G/B/X) | comptype codes incl. KY/Foreign LLC (06), Corporations (09); `State` = home state | KY org ID; `compseq` per name | VERIFIED layout (this round) |
| LA | UNKNOWN | API terms UNKNOWN | In search | In search | UNKNOWN | Charter number (ESTIMATE) | SNIPPET |
| ME | UNKNOWN | InforME agreement unread | $1,200 tier includes inactive (SNIPPET) | Yes (SNIPPET) | UNKNOWN | Charter number (ESTIMATE) | SNIPPET |
| MD | UNKNOWN | — | Forfeiture lists exist (not opened) | UNKNOWN | UNKNOWN | SDAT ID | VERIFIED + SNIPPET |
| MA | UNKNOWN | — | In search | In search | UNKNOWN | Identification number | SNIPPET |
| MI | UNKNOWN (michigan.gov 403) | — | Not-in-good-standing entities searchable | In search | UNKNOWN | Entity ID | SNIPPET |
| MN | Free tier: "will not sell or publish the entirety of, or any substantial portion of, the database". Paid licence: no bulk resale or repackaging of "any substantial part" | Non-paying form (Rev. 5/23/2024); Electronic Media Licence (Rev. 5/5/2026) | **Yes**: "active and inactive data records" | Yes (Active/Inactive) | Corporations, LLCs, LLPs, LPs, cooperatives, nonprofits, assumed names, foreign | Master ID ("static, never recycled"); original filing number | VERIFIED (this round) |
| MS | UNKNOWN | — | Status filter (vendor claim) | UNKNOWN | UNKNOWN | Business ID | SNIPPET |
| MO | UNKNOWN | — | Previous names available | In search | UNKNOWN | Charter number | VERIFIED |
| MT | UNKNOWN | — | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | SNIPPET |
| NE | UNKNOWN | Batch agreement | Likely (ESTIMATE) | UNKNOWN | UNKNOWN | Account number (ESTIMATE) | VERIFIED statute |
| NV | UNKNOWN | SOS account terms unread | UNKNOWN | UNKNOWN | UNKNOWN | CorporationID; NV business ID | SNIPPET |
| NH | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | SNIPPET |
| NJ | Direct-cost tier limited to a bona fide non-profit's one-time mission use | Regulation, not a contract (ESTIMATE) | UNKNOWN | UNKNOWN | UNKNOWN | Entity ID | SNIPPET |
| NM | UNKNOWN | — | UNKNOWN | UNKNOWN | Anonymous LLCs | Business ID | VERIFIED |
| NY | OPEN-NY ToU: "non-exclusive, revocable license"; no automated access "by using an automated device, script, bot"; no seal or endorsement | Click-through ToU (2013) | **Yes**, rebuildable from `63wc-4exh` (7.25M entities) + `3gg2-jgnp` | Yes in `3gg2-jgnp`; `n9v6-gdp6` active only | Domestic and foreign corporations, LLCs, LPs, not-for-profits | DOS ID (`corpid_num` / `dos_id`); filing ID (`film_num`) | VERIFIED (this round) |
| NC | Automated searches "not permitted" | Subscription contract; terms unread | Status field (ESTIMATE all statuses) | Yes (ESTIMATE) | UNKNOWN | SOS ID | VERIFIED fees / SNIPPET |
| ND | UNKNOWN | — | Yes in all-records tier | Yes | Sample files published | System ID | VERIFIED |
| OH | UNKNOWN (page unread) | — | Dissolved/debarred lists (SNIPPET) | Partly | UNKNOWN | Charter number | SNIPPET |
| OK | UNKNOWN | UNKNOWN | "Complete database" | Yes (ESTIMATE) | 19 tables | Filing number | VERIFIED |
| OR | None: public domain by ORS 276A.368(3) | None | **No**, active only; inactive by Special Search; "Old Stock" archive | n/a | All active types; `jurisdiction` | `registry_number` | VERIFIED (this round) |
| PA | UNKNOWN | UNKNOWN | UNKNOWN; annual reports from 2025 | UNKNOWN | UNKNOWN | Entity number | SNIPPET |
| RI | UNKNOWN | Data/Image Subscription Agreement unread | Inactive file available ($50) | Yes | 2007 layout | Entity ID | SNIPPET |
| SC | UNKNOWN | Subscriber agreement unread | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | VERIFIED + SNIPPET |
| SD | "Must comply with law" | Non-assignable subscription | Likely (ESTIMATE) | UNKNOWN | UNKNOWN | Business ID | VERIFIED + ESTIMATE |
| TN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Control number | SNIPPET |
| TX | SOS: no stated limit on public pages; Comptroller: SIFT terms unread. Tax Code §171.206 confidentiality, except PIR data public under §171.207 (SNIPPET) | SOSPortal; SIFT account | SOS Master = entire database incl. terminated (spec status IDs 7–24); FTOOB = inactive taxpayers | Yes (SOS `masterStatusId` 1–24) | 39 entity types + 99 (e.g. 6 Domestic LLC, 7 Foreign LLC) | SOS file number; `masterTaxid` (Texas taxpayer number); foreign FEIN field | VERIFIED spec (this round) |
| UT | UNKNOWN | utah.gov subscriber terms unread | All / Active / Expired / Inactive | Yes | UNKNOWN | Entity number | VERIFIED |
| VT | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Per-type files (ESTIMATE) | Business ID | SNIPPET |
| VA | Licence copy permits publishing "to the public for a fee"; the SCC keeps ownership | Bulk Sales Licence Agreement (third-party copy; Exhibits A and B missing) | Name history and merger tables (derived copy) | Yes (ESTIMATE) | Corporations, LLCs, LPs | SCC ID | SNIPPET (this round) |
| WA | UNKNOWN | — | Status filter; State Archives | Yes (filter) | UNKNOWN | UBI | VERIFIED |
| WV | Resale contract only for resellers; bars resale "in its original bulk data format" | Non-reseller terms not found | Termination dates, dissolutions, mergers, name changes | Yes | All, incl. subsidiaries and DBAs | Organization ID | VERIFIED (this round) |
| WI | UNKNOWN | Order form only | Current status (likely all) | Yes (ESTIMATE) | UNKNOWN | Entity ID | VERIFIED |
| WY | Link can't be shared; max 2 subscribers; no misleading or fraudulent use | Download form terms | Likely (ESTIMATE) | UNKNOWN | No members | Filing ID | VERIFIED |

### 3c. Dates, history, people, cadence and limits

| State | Formation / dissolution dates | Status history | Officers / principals / agents | Transaction history | Update cadence | Format / accessibility | Known limitations | Last verified | Conf. |
|---|---|---|---|---|---|---|---|---|---|
| AL | In search | No | Search record only | No | Live search | HTML | No data files | 2026-11-28 (survey) | VERIFIED (absence) |
| AK | In search | No | UNKNOWN | Filed documents | Live search | HTML/PDF | Blocks bots (403) | survey | SNIPPET |
| AZ | In search | UNKNOWN | Agent, principals in search (ESTIMATE) | UNKNOWN | Live | HTML | Extraction may be denied | survey | SNIPPET |
| AR | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | CSV/XML | Price not shown | survey | SNIPPET |
| CA | In search | No | Officers, directors, members, managers in search | UNKNOWN | Live | JSON API per entity | No bulk | survey | VERIFIED portal |
| CO | `entityformdate`; **no dissolution date** in `4ykn-tg5h`; dissolutions in `casm-dbbj` | Rebuildable from `casm-dbbj` filed events; delinquency start probably not recorded (ESTIMATE) | Agent only (names, addresses); **no officers** | **`casm-dbbj`**: `historydes`, `comment` (prior name on name changes), `receiveddate`, `effectivedate` | Daily | CSV/JSON via SODA | `historydes` truncated at ~100 chars; junk min date 0001-02-08; future max 2026-11-30; merger counterparty by name only | 2026-11-28 (this round) | VERIFIED |
| CT | `date_registration`, `dissolution_date` (319,500 non-null) | From `ah3s-bes7` filing types (Administrative Dissolution 972k, Reinstatement 46k…) | Principals with **residence addresses**; agents with residence, phone, email; principals have no dates | **`ah3s-bes7`** (10.1M; legacy volume refs before 6/19/2021) + **`enwv-52we`** (97k name changes) | Daily; Filing History fully replaced on the 1st | CSV/JSON via SODA | Two child datasets untagged; master has business emails + demographic survey flags | this round | VERIFIED |
| DE | Formation date free; others paid | No | **Not collected** | No | Live | HTML | Mining banned; status paid | this round | VERIFIED |
| FL | File date in corporate file; events carry effective and filed dates | Event file: name changes, mergers, dissolutions (annual reports and address changes are not events) | Up to 6 officers (title, type, name, **address**); agent | Corporate Event File (662 chars): event code, effective date, filed date, merger number | Daily + quarterly (state overwrites the quarterly file) | Fixed-width 1440-char ASCII, no headers; public SFTP | Officer data may lag sunbiz.org; quarterly active-vs-all conflict | this round | VERIFIED |
| GA | UNKNOWN | UNKNOWN | Likely officers (ESTIMATE) | UNKNOWN | UNKNOWN | Tab-delimited | Non-refundable | survey | VERIFIED price |
| HI | In search | No | No | No | Live | HTML | Portal changed Jul 2026 | survey | SNIPPET |
| ID | In search | No | Search detail | No | Live | HTML | Stale stats page | survey | SNIPPET |
| IL | Statute lists dates for LLC lists (SNIPPET) | UNKNOWN | Corporation lists: president, secretary, agent names **and addresses** (statute) | UNKNOWN | Annual, daily, monthly (statute) | UNKNOWN | File not located | this round | VERIFIED statute |
| IN | UNKNOWN | UNKNOWN | Probably governing persons (ESTIMATE) | Monthly diffs | Monthly | USB drive | $8,000 | survey | VERIFIED |
| IA | Effective date | No | Registered agent, principal office | No | Weekly (modified Nov 8 2026) | CSV/JSON | Active only; column list UNKNOWN | this round | VERIFIED |
| KS | Formation date | No | Agent; no officers | No | On order | List file | Active only; full DB by quote | survey | VERIFIED |
| KY | `filedate`, `orgdate`, `authdate`, `recorddate`, `expdte`, `rendte` | Rebuildable only by accumulating daily Company Changes files; no dedicated history file | **All Initial Officers** + **All Officers**: names, type code, DateAdded, chgdate, **no address fields**; agent with address; applicant name | Daily Company Changes + Company Officer Changes | Monthly full, weekly, daily | TSV | Inactive inclusion and history depth unconfirmed; `parpre`/`parcom` meaning unclear | this round | VERIFIED |
| LA | In search | No | Search detail | No | Live | API/HTML | Petrochemical priority, weakest access | survey | SNIPPET |
| ME | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Monthly | UNKNOWN | Blocks bots | this round | SNIPPET |
| MD | In search | No | Search | No | Live | HTML | No bulk | survey | VERIFIED |
| MA | In search | No | Officers/directors in search (ESTIMATE) | No | Live | HTML | No bulk | survey | SNIPPET |
| MI | In search | In portal (SNIPPET) | Annual reports, document images | Filing history in portal (SNIPPET) | Live | HTML/PDF | 403 to bots; no bulk found | this round | SNIPPET |
| MN | Filing date, expiration, renewal due | Filing History record type 02, "a complete listing" | Name/Address record 03: agent, organizer, incorporator, President, Manager, CEO; **current only**; "Home Office" and "Party Primary Address" types | Filing number, action, rank, filing date, effective date | Monthly file, one-time per request | CSV zip, >2.5 GB uncompressed; MBLS portal | Parties current-only; "substantial portion" clause | this round | VERIFIED |
| MS | UNKNOWN | No | No officers | No | Live export | Excel | Row caps UNKNOWN | survey | SNIPPET |
| MO | In search | No | Officers for a fee | Previous names | Live | HTML | No bulk | survey | VERIFIED |
| MT | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | CSV zips | Blocks bots | survey | SNIPPET |
| NE | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Weekly or monthly | UNKNOWN | New system end of 2026 | survey | VERIFIED statute |
| NV | UNKNOWN | UNKNOWN | **Separate officers table** joined on CorporationID | UNKNOWN | On order | Download link valid 7 days | ORION migration; terms unread | survey | SNIPPET |
| NH | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Nothing found | this round | SNIPPET |
| NJ | Free search: date | No | Vendor says no officers in bulk | UNKNOWN | UNKNOWN | UNKNOWN | Direct-cost eligibility doubtful | this round | SNIPPET |
| NM | UNKNOWN | No | Thin | No | Live | HTML | Anonymous LLCs | survey | VERIFIED |
| NY | `date_filed`, `approved_date`, `eff_date`, `dis_eff_date` (3.65M), `for_inc_date` | **`3gg2-jgnp`**: status after each filing (Active 17.67M, Inactive 2.87M…) | `n9v6-gdp6`: `chairman_name` + address (CEO, 465k); process and agent addresses; **no LLC members** | **`63wc-4exh`** 21.19M filings from 1800 (outliers to 1770); **`ekwr-p59j`** names (A/F, A/I); **`dnbf-xifz`** merger non-survivors (92,688; 37% lack a DOS ID) | `n9v6` monthly; others weekly | CSV/JSON via SODA | `dead_file_flag` 'F' = history incomplete ("DOS Card File") | this round | VERIFIED |
| NC | UNKNOWN | Status field | **Officers, partners, directors** | Filings (SNIPPET) | Weekly | CSV by FTP | Terms unread; no tech support | this round | VERIFIED fees / SNIPPET |
| ND | UNKNOWN | UNKNOWN | Owner file covers trade names only | UNKNOWN | Monthly | Excel by secure transfer | Manual ordering until spring 2027 | survey | VERIFIED |
| OH | Filing date (SNIPPET) | Dissolved/debarred lists | **Ohio doesn't collect officers** (SNIPPET) | Subsequent filings report (SNIPPET) | Monthly, second Saturday | Download (Cloudflare challenge) | Columns and LLC coverage unverified | this round | SNIPPET |
| OK | UNKNOWN | UNKNOWN | 19 tables; contents UNKNOWN | UNKNOWN | Monthly and weekly | Tilde-delimited, ~600 MB | Licence UNKNOWN | survey | VERIFIED |
| OR | `registry_date` only | None (active only) | Registered agent, **Authorized Representative** (118,174 rows), names and addresses | None; monthly new-business datasets | Weekly; esjy monthly | CSV/JSON via SODA; long format | No data dictionary; active only | this round | VERIFIED |
| PA | UNKNOWN | UNKNOWN | UNKNOWN | $15 printout | UNKNOWN | UNKNOWN | Price not published | this round | SNIPPET |
| RI | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Weekly free export; daily paid | TXT by SFTP | 2007 layout | survey | SNIPPET |
| SC | UNKNOWN | UNKNOWN | Sparse (ESTIMATE) | UNKNOWN | Monthly (5th) | UNKNOWN | Price dated 2023 | survey | VERIFIED + SNIPPET |
| SD | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Weekly or monthly | Zip on password site | Price mapping ESTIMATE | survey | VERIFIED + ESTIMATE |
| TN | UNKNOWN | Annual-report history (SNIPPET) | Agent; no officers listed (SNIPPET) | Annual-report history | Weekly (SNIPPET) | Zip of TSV tables (SNIPPET) | Product may not exist after TNCaB | this round | SNIPPET |
| TX | SOS: creation, formation, inactive, expiration dates; filing history entry/filing/effective dates | SOS: `masterStatusId` 1–24 + audit log (field-level ADD/EDIT/DELETE with dates) | SOS: charter officers business/personal **with full address**; agents business/personal with address. Comptroller FTOFFDIR fields UNKNOWN (likely PIR "complete address", ESTIMATE) | SOS: filing history (type 11), associated entities with capacity (type 10), charter names with prior names (type 9) | SOS master monthly snapshot; daily/weekly updates; Comptroller monthly | SOS JSON "not formatted for reading", 90-day download window; Comptroller zips with layouts | Comptroller terms, cost, fields all UNKNOWN; SOS checkout terms unseen | this round | VERIFIED spec |
| UT | UNKNOWN | UNKNOWN | **Officers, principals, partners, agents** | UNKNOWN | Weekly; 31-day recent changes | Format UNKNOWN | Cost scales with record count | survey | VERIFIED |
| VT | UNKNOWN | UNKNOWN | Possibly officers (secondary source) | UNKNOWN | Weekly (SNIPPET) | UNKNOWN | URL unknown | this round | SNIPPET |
| VA | Creation date (third-party listing) | UNKNOWN | Officer names (third-party listing) | Amendments, name history, mergers (derived copy) | Weekly | ZIP | SCC keeps no prior versions; licence copy may be old | this round | SNIPPET |
| WA | In search | Status filter | Agents and "governors" | No | Live | CSV export per search | Export caps UNKNOWN | survey | VERIFIED |
| WV | Termination dates | Dissolutions, mergers, name changes | **All officers on file, with addresses** | Amendments, annual reports, DBAs | Daily, weekly, monthly | 9 tilde-delimited files (2009 spec) | Spec may be outdated | this round | VERIFIED |
| WI | Formation date | Current status | **No officers** | Annual-report indicator | Weekly or monthly | TXT by ShareFile | Thin fields | survey | VERIFIED |
| WY | UNKNOWN | UNKNOWN | Filing, party and annual-report info; no members | UNKNOWN | Monthly | Zip, Google Drive link valid 7 days | Anonymous-LLC haven | survey | VERIFIED |

### 3d. Supplement: DC and territories (not counted as states)

| Jurisdiction | Agency / dataset | Access | Licence | History / inactive | People | Status in this plan | Conf. |
|---|---|---|---|---|---|---|---|
| DC | DLCP Corporations Division; ["Corporate Registration" layer](https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Business_Licensing_and_Grants_WebMercator/FeatureServer/0?f=json) (Hub item 5238c4fd99c843a1bd7679a243747a8c) | Free bulk + ArcGIS REST | **CC BY 4.0** ([ArcGIS item](https://www.arcgis.com/sharing/rest/content/items/5238c4fd99c843a1bd7679a243747a8c?f=json)) | 507,473 features, incl. Revoked 313,102, Dissolved 32,722, Withdrawn 30,995, Merged 5,566. **Notes conflict:** the licence note measured these by aggregate query (VERIFIED); the remaining-states note couldn't load the "about" page and left the count UNKNOWN. No history table | RA name + RA address; no officers | APPROVED (section 4) | VERIFIED |
| Puerto Rico | Departamento de Estado, [RCP](https://rcp.estado.pr.gov/en) | Search only | Bulk harvesting "not authorised" (third party, ESTIMATE); possible login requirement from May 21 2026 (SNIPPET) | UNKNOWN | Agent, officers (third party) | Phase A question only | ESTIMATE / SNIPPET |
| US Virgin Islands | Lt. Governor, [Division of Corporations and Trademarks](https://corporationsandtrademarks.vi.gov/) | Search only | Terms not shown | UNKNOWN | Agent, shareholders, principals | Manual lookups only | VERIFIED |
| Guam | Dept. of Revenue and Taxation | None online | — | — | — | Written requests if a case needs it | VERIFIED (negative) |
| CNMI | [Registrar of Corporations](https://www.registrar.cnmi.gov/) | None online; "Digital Access to Records" launching soon | — | — | — | Re-check quarterly | VERIFIED |
| American Samoa | Dept. of Commerce | None online | — | — | — | Lowest priority | ESTIMATE |

---

## 4. Licensing and permitted-use matrix

### 4.1 Why "free" and "public" aren't permission

These are different things. A source can be one without being the next.

| Concept | Means | Example from this round |
|---|---|---|
| **Public inspection** | Anyone may look at the record (often at the counter or one at a time online) | Delaware's free search shows name, file number, formation date and agent, yet "strictly prohibits mining data" [VERIFIED] |
| **Free access** | No charge to look | Michigan's portal is free per record, with no bulk route [SNIPPET] |
| **Free download** | No charge to take a copy of the file | Florida's public SFTP [VERIFIED]; the Texas Comptroller files *may* be free (UNKNOWN) |
| **Permission to store** | The terms allow keeping a copy | Kentucky's agreement is silent: nothing bars storage, nothing grants it [VERIFIED by absence] |
| **Permission to republish** | The terms allow showing records publicly | Minnesota's free form allows display short of "any substantial portion of the database" [VERIFIED] |
| **Permission to redistribute** | The terms allow passing the data on (exports, dumps) | Minnesota: no bulk publication at all; WV: no resale "in its original bulk data format" [VERIFIED] |
| **Commercial licensing** | A paid licence that allows commercial use | MN Electronic Media Licence, KY $2,000/month, WV resale contract [VERIFIED] |
| **Derived-data rights** | Whether facts extracted from the data (a status interval, a merger edge) may be stored and shown independently | US law protects bare facts weakly (*Feist*; ESTIMATE). Contracts, not copyright, set the limits; derived facts still inherit contract limits (e.g. KRS 61.874(5) covers "any part of a public record … in any form") [SNIPPET, statute mirror] |

**Status definitions (provisional, for this plan):**
- **APPROVED**: an affirmative, verified basis covers TPC's intended uses: an open licence, a public-domain tag or statute, or terms that expressly permit them. Remaining conditions are only attribution or notice text and TPC's own privacy rules.
- **CONDITIONAL**: permission exists, but it depends on something not yet confirmed: a classification (e.g. "non-commercial"), an undefined threshold, a price, revocable or unread terms, or a TPC design gate (e.g. the reported-person model).
- **RESEARCH ONLY**: usable only to find leads; TPC must then cite and archive the official record.
- **BLOCKED**: the terms or TPC's guardrails forbid the intended use.
- **UNKNOWN**: the terms weren't seen. "No terms found" is never APPROVED.

**Use columns:**
1. access
2. download
3. store raw
4. transform
5. store derived facts
6. display records publicly
7. display officers/principals
8. display history
9. user search
10. per-record export
11. bulk export
12. commercial product
13. research use
14. retention after the agreement ends

**Codes:** Y = yes · N = no · C = conditional · ? = unknown · n/a = the data has no such field.

### 4.2 Open-data portals (CO, NY, OR, CT, IA, DC, TX open data)

| Dataset | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | Status | Basis and explanation (source) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CO `4ykn-tg5h` Business Entities | Y | Y | Y | Y | Y | C | C | Y | Y | Y | Y | Y | Y | Y | **APPROVED** | Public Domain tag [VERIFIED, [metadata](https://data.colorado.gov/api/views/4ykn-tg5h.json)]. Apps must show "modified for use from its original source, which is the State of Colorado" [VERIFIED, [terms](https://data.colorado.gov/terms)]. Col. 6/7: agents only; drop individual agents' addresses (TPC rule). The coloradosos.gov anti-robot term applies to that site, not the portal (ESTIMATE; Phase A question) |
| CO `casm-dbbj` Transaction History | Y | Y | Y | Y | Y | C | n/a | Y | Y | Y | Y | Y | Y | Y | **APPROVED** | Public Domain tag [VERIFIED, [metadata](https://data.colorado.gov/api/views/casm-dbbj.json)]; same notice |
| CO `u7sb-g482` Trade Names | Y | Y | C | Y | Y | C | C | Y | Y | Y | C | Y | Y | Y | **CONDITIONAL** | Public Domain [VERIFIED], but registrants are often individual sole proprietors with likely home addresses (ESTIMATE). Show only organization-owned trade names (with `entityid`); never individual registrants' addresses |
| CO Business Master File (paid) | C | C | ? | ? | ? | ? | n/a | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | $3,000/yr monthly or $12,000/yr weekly; "does not contain owners, officers, directors"; same data "at no cost" on the portal; no republication terms on the form [VERIFIED, [form](https://coloradosos.gov/pubs/business/PDFFillable/BusinessMasterFile.pdf)]. **RECOMMENDATION: don't buy** |
| NY `n9v6-gdp6` Active Corporations | C | Y | Y | Y | Y | C | C | n/a | Y | Y | C | Y | Y | ? | **CONDITIONAL** | No licence field; OPEN-NY ToU grants a "non-exclusive, revocable license", no attribution needed, private-sector reuse welcomed, but bars access "by using an automated device, script, bot" [VERIFIED, [ToU PDF](https://data.ny.gov/download/77gx-ii52/application/pdf)]. Col. 1 is C until NY confirms that the SODA API counts as authorized. Col. 7: `chairman_name` in corporate role only, never the address unless clearly a business address. No retention clause |
| NY `63wc-4exh` All Filings | C | Y | Y | Y | Y | C | n/a | Y | Y | Y | C | Y | Y | ? | **CONDITIONAL** | Same OPEN-NY basis [VERIFIED, [metadata](https://data.ny.gov/api/views/63wc-4exh.json)] |
| NY `3gg2-jgnp` Entity Status History | C | Y | Y | Y | Y | C | n/a | Y | Y | Y | C | Y | Y | ? | **CONDITIONAL** | Same [VERIFIED, [metadata](https://data.ny.gov/api/views/3gg2-jgnp.json)] |
| NY `ekwr-p59j` Name Status History | C | Y | Y | Y | Y | C | n/a | Y | Y | Y | C | Y | Y | ? | **CONDITIONAL** | Same [VERIFIED, [metadata](https://data.ny.gov/api/views/ekwr-p59j.json)] |
| NY `dnbf-xifz` Constituent (merger non-survivors) | C | Y | Y | Y | Y | C | n/a | Y | Y | Y | C | Y | Y | ? | **CONDITIONAL** | Same [VERIFIED, [metadata](https://data.ny.gov/api/views/dnbf-xifz.json)] |
| OR `tckn-sxa6` Active Businesses | Y | Y | Y | Y | Y | C | C | n/a | Y | Y | Y | Y | Y | Y | **APPROVED** | No dataset tag, but ORS 276A.368(3): "All publishable data is in the public domain for purposes of applicable copyright laws" [VERIFIED, read on [oregon.public.law](https://oregon.public.law/statutes/ors_276A.368), a secondary host]. Col. 6/7: registered agents and Authorized Representatives may be people; name in role only, no individual addresses |
| OR `esjy-u4fc` New Businesses Last Month | Y | Y | Y | Y | Y | C | C | n/a | Y | Y | Y | Y | Y | Y | **APPROVED** | Tagged "Public Domain U.S. Government" [VERIFIED, [metadata](https://data.oregon.gov/api/views/esjy-u4fc.json)] plus the statute |
| OR Special Search (inactive, paid) | C | C | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | $150 per search (SNIPPET, OAR 160-005-0007). Output isn't "publishable data on the portal", so the statute may not cover it (ESTIMATE) |
| CT `n7gp-d28j` Business Master | Y | Y | C | Y | Y | C | n/a | Y | Y | Y | C | Y | Y | Y | **APPROVED** | Public Domain tag [VERIFIED, [metadata](https://data.ct.gov/api/views/n7gp-d28j.json)]; portal terms "as is", no use restriction [VERIFIED, [terms](https://data.ct.gov/terms)]. Col. 3: the raw file holds `business_email_address` (813,819 rows) and owner-demographic survey flags; keep the raw file private. Col. 6/11: never display or export them (the index already drops them) |
| CT `qh2m-n44y` Agents | Y | Y | C | Y | Y | C | C | n/a | Y | Y | C | ? | Y | ? | **CONDITIONAL** | **No licence tag**, unlike its siblings [VERIFIED]; portal terms impose no restriction. Has agent residence addresses, phone and email: drop for individuals. Needs written confirmation |
| CT `ka36-64k6` Principals | Y | Y | C | Y | Y | C | C | n/a | Y | Y | C | Y | Y | Y | **CONDITIONAL** | Public Domain [VERIFIED, [metadata](https://data.ct.gov/api/views/ka36-64k6.json)], but 1,738,254 rows carry a residence street address [VERIFIED aggregate]. Licence is clear; **use gated on the section 9 reported-person model** (Phase D). Residence columns never stored outside the private raw archive |
| CT `ah3s-bes7` Filing History | Y | Y | C | Y | Y | C | C | Y | Y | Y | C | ? | Y | ? | **CONDITIONAL** | **No licence tag** [VERIFIED, [metadata](https://data.ct.gov/api/views/ah3s-bes7.json)]. Organizer and incorporator names are people (role-only display) |
| CT `enwv-52we` Name Change History | Y | Y | Y | Y | Y | Y | n/a | Y | Y | Y | Y | Y | Y | Y | **APPROVED** | Public Domain [VERIFIED, [metadata](https://data.ct.gov/api/views/enwv-52we.json)] |
| IA dataset 554 Active Business Entities | Y | Y | Y | Y | Y | C | C | n/a | Y | Y | C | Y | Y | Y | **APPROVED** | CC BY 4.0 [VERIFIED via the [data.gov harvest record](https://catalog.data.gov/dataset/active-iowa-business-entities); Iowa's own portal didn't respond]. Attribution, indicate changes, no endorsement. Iowa portal terms UNKNOWN |
| DC Corporate Registration | Y | Y | Y | Y | Y | C | C | C | Y | Y | C | Y | Y | Y | **APPROVED** | CC BY 4.0 [VERIFIED, ArcGIS `licenseInfo`]. Attribution to DLCP. Snapshot only (col. 8 C). opendata.dc.gov terms UNKNOWN |
| TX `9cir-efmm` Comptroller active franchise taxpayers (already held) | Y | Y | ? | ? | ? | ? | n/a | n/a | ? | ? | ? | ? | ? | ? | **UNKNOWN** | Already imported. **The notes don't record this dataset's licence or the data.texas.gov terms** (UNKNOWN). Phase A must check before any display |

### 4.3 Account-gated or subscription sources (KY, TX, FL, MN, IL, VA, OH, MI, DE)

| Dataset | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | Status | Basis and explanation (source) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| KY All Companies (monthly) | C | C | C | C | C | C | n/a | C | C | C | C | N | Y | ? | **CONDITIONAL** | Free only if SOS classifies TPC as non-commercial; that tier is on the [SOS page](https://www.sos.ky.gov/bus/Pages/Bulk-Data-Service.aspx), not in the [Subscriber Agreement v4.4](https://kentucky.gov/SiteCollectionDocuments/Subscription%20Services/KYGOVSubscriberAgreement.pdf), which lists only $2,000/month [VERIFIED]. The agreement has no storage, redistribution or retention clause [VERIFIED by absence] but pulls in "applicable use statements" and privacy and dissemination laws. KRS 61.874(5) "knowingly allows" makes bulk export risky [SNIPPET mirror]. Research is named as non-commercial [VERIFIED]. Col. 12 N unless the $2,000 tier is paid |
| KY All Initial Officers / All Officers | C | C | C | C | C | C | C | C | C | C | C | N | Y | ? | **CONDITIONAL** | As above. File has names, type code, dates, **no addresses** [VERIFIED layout]. Col. 7 also gated on section 9 |
| KY Company Changes / Officer Changes (daily, weekly) | C | C | C | C | C | C | C | C | C | C | C | N | Y | ? | **CONDITIONAL** | Same subscription |
| TX Comptroller FTACT | C | C | ? | ? | ? | ? | n/a | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | Taxfiles page states no cost, terms or depth; SIFT terms not readable without an account [VERIFIED] |
| TX Comptroller FTOOB (inactive) | C | C | ? | ? | ? | ? | n/a | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | Same; meaning of "out of business" UNKNOWN |
| TX Comptroller FTOFFDIR (officers, directors) | C | C | ? | ? | ? | ? | C | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | Same. Officer and director PIR data is public under Tax Code §171.207 [SNIPPET]; PIR lists each person's "complete address" [VERIFIED], so FTOFFDIR probably has addresses (ESTIMATE) |
| TX SOS Master Unload | C | C | C | C | C | C | C | C | C | C | ? | ? | C | ? | **CONDITIONAL** | $1,350 via SOSPortal; [JSON spec v1.2](https://www.sos.texas.gov/corp/forms/bf-bulk-border-json-spec-v1.2.pdf) read in full [VERIFIED]; no terms of sale or redistribution limit on the [bulk page](https://www.sos.texas.gov/corp/bulk-order.shtml) [VERIFIED]; checkout terms unseen. Col. 3–10 C until checkout terms are read. Personal officer and agent addresses must be dropped |
| FL quarterly corporate file (cordata) | Y | Y | Y | Y | Y | C | C | C | Y | Y | C | ? | Y | Y | **CONDITIONAL** | Free, public, "for informational purposes", "as is" [VERIFIED, [Data Downloads](https://dos.fl.gov/sunbiz/other-services/data-downloads/), [Data Usage Guide](https://dos.fl.gov/sunbiz/other-services/data-downloads/data-usage-guide/)]. **No licence or terms found.** The research note marked this "APPROVED (provisional)"; this plan downgrades it, because "no terms found" is never APPROVED. Florida Ch. 119 places no use limit on requesters (ESTIMATE). FEI number present (decision for Lu, section 14) |
| FL daily corporate filings | Y | Y | Y | Y | Y | C | C | C | Y | Y | C | ? | Y | Y | **CONDITIONAL** | Same [VERIFIED, [Daily Data](https://dos.fl.gov/sunbiz/other-services/data-downloads/daily-data/)] |
| FL officer fields (within the corporate file) | Y | Y | C | Y | C | C | C | C | C | C | N | ? | Y | Y | **CONDITIONAL** | Up to 6 officers with title, type (person/corporation), name, **address** [VERIFIED, [cor.html](https://dos.sunbiz.org/data-definitions/cor.html)]. Person addresses dropped at parse; gated on section 9. Col. 11 N by TPC policy |
| FL corporate events (corevent) | Y | Y | Y | Y | Y | C | n/a | C | Y | Y | C | ? | Y | Y | **CONDITIONAL** | Same basis; effective date, filed date, merger number [VERIFIED] |
| FL federal tax lien debtor files | Y | Y | N | N | N | N | n/a | N | N | N | N | N | N | n/a | **BLOCKED** | Not a registry dataset; debtors may be individuals. TPC guardrail 2 (no private individuals) bars use. Not a legal block |
| MN free tier (non-paying certification) | C | C | Y | Y | Y | C | C | C | C | C | N | N | Y | ? | **CONDITIONAL** | Certification "news media, a journalist, a researcher or have a non-commercial use"; "will not sell or publish the entirety of, or any substantial portion of, the database"; made under perjury (§ 609.48) [VERIFIED, [form](https://www.sos.mn.gov/media/5123/bulkrequestcorp_non-paying.pdf)]. "Substantial portion" undefined. Whether TPC qualifies must be confirmed by SOS |
| MN Commercial Electronic Media Licence | C | Y | Y | Y | Y | Y | Y | Y | Y | C | N | Y | Y | ? | **CONDITIONAL** | Licence to "publish and make available … to its customers"; no bulk resale or repackaging of "any substantial part"; records "remain the sole property of OSS"; may not be presented as "Official" [VERIFIED, [licence](https://sos.mn.gov/media/5125/business-bulk-la.pdf)]. Fee "on request" (SNIPPET $710). Asks for a tax ID or, for individuals, an SSN |
| IL statutory open-data lists | ? | ? | Y | Y | Y | Y | C | Y | Y | Y | Y | Y | Y | Y | **UNKNOWN** | Statute requires publication "as open data … under an open license, without registration", "information purposes only" [VERIFIED text on FindLaw, a secondary host]. **The files weren't located**, so access is UNKNOWN. The legal terms would support APPROVED once found. Corporation lists include officer addresses: drop |
| IL paid lists (14 IAC 150) | C | C | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | Prices and terms not read (SNIPPET) |
| VA CIS DataSales business-entity file | ? | ? | Y | Y | Y | Y | C | Y | Y | C | ? | Y | Y | ? | **CONDITIONAL** | Licence text read only from a [third-party copy](https://forms.justia.com/virginia/secretary-of-state/miscellaneous/bulk-sales-license-agreement-80347.html) (SNIPPET): licence "to publish … and otherwise make available to the public for a fee"; the SCC keeps ownership; no post-termination clause. Exhibit B price UNKNOWN; whether the free CIS file falls under this agreement UNKNOWN |
| OH monthly business reports | ? | ? | ? | ? | ? | ? | n/a | ? | ? | ? | ? | ? | ? | ? | **UNKNOWN** | Page behind a Cloudflare challenge; terms never seen (SNIPPET only). **Notes conflict:** the remaining-states note rated it CONDITIONAL ("likely yes"); this plan marks it UNKNOWN because no terms were read |
| MI FOIA database extract | C | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? | Y | ? | **UNKNOWN** | No bulk product found (all pages 403). FOIA records generally carry no use limit (ESTIMATE) |
| MI per-record human lookups | C | n/a | C | Y | Y | C | C | C | C | C | n/a | ? | Y | ? | **CONDITIONAL** | Free portal search (SNIPPET). No automated access until LARA terms are read; the AG warned in 2026 about unauthorized portal-account access (SNIPPET) |
| DE ICIS, automated or bulk | N | N | n/a | n/a | n/a | n/a | n/a | n/a | N | n/a | N | N | N | n/a | **BLOCKED** | "The Division of Corporations strictly prohibits mining data"; "Use of automated tools in any form may result in the suspension of your access" [VERIFIED, [ICIS](https://icis.corp.delaware.gov/ecorp/entitysearch/NameSearch.aspx)]. A website term, no statute found |
| DE ICIS, manual per-entity lookups by a person | Y | n/a | C | Y | Y | C | n/a | n/a | n/a | C | N | ? | Y | ? | **CONDITIONAL** | Free fields only; human-gathered, archived copies; no scripting |

### 4.4 Paid-state products (one row each)

Unless noted, the agreement text wasn't obtained, so cols. 3–14 are "?". Col. 1–2 are "C" (purchase or account).

| Product | Price (label) | 1–2 | 3–14 | Status | Basis |
|---|---|---|---|---|---|
| WV full Business Organizations DB | $12,000 + $1,750/mo (form, VERIFIED) vs $1,000/mo (statute, SNIPPET) | C | 3 Y, 4–5 Y, 6–10 C, 11 N (no resale "in its original bulk data format"), 12 N without the resale contract, 13 Y, 14 ? | **CONDITIONAL** | Resale contract governs only "commercial resale" [VERIFIED]; non-reseller terms not found; price conflict |
| NC Business Registration Master Files | $750 + $2,000/fiscal year (VERIFIED) | C | ? | **UNKNOWN** | Fee page read; subscription terms not found; scripted searches "not permitted" (SNIPPET) |
| GA Bulk Corporations Data | $1,000 one-time (VERIFIED) | C | ? | **UNKNOWN** | Agreement link returned 404 this round |
| NV full dump | $125 (SNIPPET) | C | ? | **UNKNOWN** | Pricing guide not fetched this round; ORION migration |
| WY Business Database Download | $850/month (VERIFIED) | C | 3 Y (private), 6–10 ?, 11 N (link can't be shared), 12 ?, 14 ? | **CONDITIONAL** | Form: link can't be shared, max 2 subscribers, no misleading use [VERIFIED]; republication not addressed |
| SD Business Filings Database | $1,500 setup (VERIFIED) | C | ? | **UNKNOWN** | Non-assignable; terms unread |
| OK Master Download | $500 (VERIFIED) | C | ? | **UNKNOWN** | Licence UNKNOWN |
| RI Data Subscription | $250 + $50 (SNIPPET) | C | ? | **UNKNOWN** | Agreement unread |
| UT Data Request: Businesses | $0.01/record (VERIFIED) | C | ? | **UNKNOWN** | Subscriber terms unread |
| WI Form CORP51 | $40 (VERIFIED) | C | ? | **UNKNOWN** | Republication terms unread |
| AR Tyler bulk download | UNKNOWN | C | ? | **UNKNOWN** | Price not shown |
| IN INBiz Bulk Data | $8,000 / $9,500 (VERIFIED) | C | ? | **UNKNOWN** | Terms unread |
| SC Tyler/SCI bulk | $12,000/yr (VERIFIED, 2023) | C | ? | **UNKNOWN** | Agreement unread |
| ND all records | $1,440/mo (VERIFIED) | C | ? | **UNKNOWN** | Terms unread |
| NE full DB subscription | $800–$1,000/mo (VERIFIED statute) | C | ? | **UNKNOWN** | Batch agreement unread; new system due |
| ME InforME subscription | $600–$1,200/mo (SNIPPET) | C | ? | **UNKNOWN** | Agreement unread |
| KS active lists | $150–$200 per list (VERIFIED) | C | 3–10 C, 11 N for name + address lists (45-230), 12 N, 13 Y | **CONDITIONAL** | K.S.A. 45-230 is a solicitation ban, not a publication ban [VERIFIED]; certification text UNKNOWN |
| MT SIMS data file | ~2¢/record (SNIPPET) | C | ? | **UNKNOWN** | — |
| TN DB download | $1,000 + $50/update (SNIPPET) | C | ? | **UNKNOWN** | Product may not exist after TNCaB |
| PA bulk data | UNKNOWN | C | ? | **UNKNOWN** | — |
| NH Purchase Business Data | UNKNOWN | C | ? | **UNKNOWN** | — |
| NJ bulk at direct cost | Direct cost (SNIPPET) | C | ? | **UNKNOWN** | One-time non-profit mission use only; TPC isn't incorporated (ESTIMATE) |
| AZ Database Extraction Request | $25/hr (VERIFIED) | C | ? | **UNKNOWN** | Discretionary; commercial-use statement |
| LA Commercial API | $500/yr (SNIPPET) | C | ? | **UNKNOWN** | — |
| CA calicodev API | Free key (VERIFIED portal) | C | ? | **UNKNOWN** | Terms behind sign-up |
| WA CCFS CSV export | Free | C | ? | **UNKNOWN** | Export caps and terms unread |
| MS Business Reports export | Free | C | ? | **UNKNOWN** | Row caps and terms unread |
| VT Bulk Database Download | Likely free (SNIPPET) | ? | ? | **UNKNOWN** | URL unknown |

### 4.5 Vendor and secondary copies

| Source | Status | Basis |
|---|---|---|
| OpenCorporates (API / bulk) | **RESEARCH ONLY** | Licence page returned 404 [VERIFIED]; historically ODbL share-alike (ESTIMATE). Use only to discover entities, then cite and archive the official record |
| vabusinesses.org (VA derived copy) | **RESEARCH ONLY** | Third-party republication; as a labelled secondary cross-check only |

### 4.6 Count by provisional status

| Status | Count | Rows |
|---|---|---|
| APPROVED | 8 | CO `4ykn-tg5h`, CO `casm-dbbj`, OR `tckn-sxa6`, OR `esjy-u4fc`, CT `n7gp-d28j`, CT `enwv-52we`, IA 554, DC |
| CONDITIONAL | 25 | CO `u7sb-g482`; NY ×5; CT `qh2m-n44y`, `ka36-64k6`, `ah3s-bes7`; KY ×3; TX SOS Master; FL ×4 (quarterly, daily, officers, events); MN ×2; VA; MI per-record; DE manual; WV; WY; KS |
| RESEARCH ONLY | 2 | OpenCorporates, vabusinesses.org |
| BLOCKED | 2 | DE automated/bulk; FL lien debtor files (TPC guardrail) |
| UNKNOWN | 35 | CO Master File; OR Special Search; TX `9cir-efmm`; TX FTACT, FTOOB, FTOFFDIR; IL statutory, IL paid; OH; MI FOIA; and 25 paid-state products (NC, GA, NV, SD, OK, RI, UT, WI, AR, IN, SC, ND, NE, ME, MT, TN, PA, NH, NJ, AZ, LA, CA, WA, MS, VT) |
| **Total** | **72** | |

---

## 5. Twenty-seven-item human verification tracker

Owner of every item: **Lu**. Methods: **browser** (normal browser, no login unless stated), **phone**, **letter** (email or post; drafts in [`state-registry-plan/AGENCY-INQUIRY-DRAFTS.md`](state-registry-plan/AGENCY-INQUIRY-DRAFTS.md)). No item is marked fully resolved: the top status is "ANSWERED – pending written confirmation".

| # | Item | What this round learned (label) | Still-open question | Method | Status |
|---|---|---|---|---|---|
| 1 | KY Subscriber Agreement | Agreement v4.4 is public: Tyler Kentucky contract, PDF created 2026-10-27; lists only $2,000/mo business lists + $75/yr; no $0 or non-commercial option; no storage, redistribution or retention clause; requires obeying "applicable use statements" and privacy/dissemination laws; §4(f) allows extra addenda (VERIFIED). Layout workbook: 9 entity TSV files, Status A/D/I, officer files without addresses (VERIFIED). KRS 61.870(4) definition (VERIFIED); 61.874(5) "knowingly allows" (SNIPPET mirror) | Does a free public website count as non-commercial, and how is a $0 account set up? Is there an SOS use statement or addendum? May records be republished, exported per record, kept after the subscription ends? Does All Companies include D/I entities, and from when? Meaning of `parpre`/`parcom`/`numofcr`. Would donations or grants change the classification? | Letter + phone ((502) 875-3733, support@kentucky.gov) | PARTLY ANSWERED |
| 2 | VA DataSales | DataSales page shows only a cookie notice (VERIFIED). Licence read from a third-party copy: publishing "to the public for a fee" allowed; SCC keeps ownership; weekly; no prior versions kept (SNIPPET). Exhibits A (fields) and B (price) missing | Is the CIS file free or under the licence? Current Exhibit B fee? Exhibit A fields (officers, name history, mergers)? Retention after termination? | Browser (cookie page) + letter | PARTLY ANSWERED |
| 3 | WV access | Form: $12,000 full, $1,750/mo updates, non-resale checkbox, no waiver (VERIFIED). Statute: $1,000/mo (SNIPPET). Resale contract applies only to resellers (VERIFIED). WV Daniel's Law § 5A-8-24(e) held facially unconstitutional, 4th Cir., Oct 27 2026 (VERIFIED) | Public-interest waiver? FOIA (§ 29B-1-3) cost route? Which monthly price is current? Is the "$0.05 per record" list builder real? Current layout vs the 2009 spec | Letter + phone (304-558-8000) | PARTLY ANSWERED |
| 4 | TN wizard | Site refused connections (VERIFIED failure). Snippet: $1,000 full + $50 weekly; vendor says TNBEAR was replaced by TNCaB Feb 18 2025 (SNIPPET) | Does the product still exist? Price, tables, inactive coverage, terms | Browser + letter | OPEN |
| 5 | OH reports | Cloudflare challenge (VERIFIED failure). Snippets: monthly new registrations, subsequent filings, marks, dissolved/debarred lists, second Saturday | File list, columns, LLC and dissolved coverage, terms, an approved automated route | Browser + letter (help@ohiosos.gov, 1-877-767-6446) | OPEN |
| 6 | MI | All michigan.gov pages 403. No bulk product found; FOIA route under MCL 15.231; fees MCL 15.234 (SNIPPET) | Any data sale or extract? FOIA fee estimate? Portal terms on automation? Legacy SearchApi status? | Letter (FOIA) + phone (517-241-6470) | OPEN |
| 7 | TX Comptroller | Taxfiles page names FTACT, FTOOB, FTOFFDIR, monthly, layouts in each zip; no cost, terms or depth stated; SIFT app unreadable without login (VERIFIED). PIR officer data public under §171.207 (SNIPPET) | Cost; SIFT terms; FTOFFDIR fields and addresses; FTOOB meaning and depth; layouts before account creation | Letter + browser (account by Lu, only after reading terms) | OPEN |
| 8 | TX SOS | JSON spec v1.2 read in full: record types 1–12 incl. charter officers, charter names with prior names, associated entities, filing history, audit log; status IDs 1–24 (VERIFIED). Bulk page: $1,350, no terms of sale stated (VERIFIED) | Checkout terms (republication, retention); whether the Master includes full historical names, filings and audit log or only recent ones; legacy letter-code crosswalk; any non-profit price | Letter (corpcert@sos.texas.gov) | ANSWERED – pending written confirmation |
| 9 | MN | Non-paying form text read: certification categories, "substantial portion" clause, perjury hook (VERIFIED). § 5.31 repeal is the voter-registration statute, unrelated (VERIFIED). Guide: active + inactive, complete filing history, parties current only (VERIFIED). Commercial licence read (VERIFIED) | Does TPC qualify? What counts as a "substantial portion"? Monthly repeat requests? Text of website terms B.4, B.11, C.3, F, G (bot wall)? Do "Home Office" / "Party Primary Address" hold residences? | Letter (business.services@state.mn.us) | ANSWERED – pending written confirmation |
| 10 | FL | Data Usage Guide read: fixed-width, "as-is", no terms or licence (VERIFIED). Corporate file definitions read: up to 6 officers with addresses, FEI number (VERIFIED). Quarterly conflict persists: "all active data" vs "all data on record" (VERIFIED, both pages) | Active-only or all records in the quarterly file? Any republication terms? Are Ch. 119-exempt addresses removed from downloads? Are past quarterly files available? | Letter | PARTLY ANSWERED |
| 11 | IL | Statutes 805 ILCS 180/50-5 and 5/1.25 read on FindLaw: open data, open licence, no registration; corporation lists include president, secretary and agent names and addresses (VERIFIED, secondary host). Files not located | Where are the files? Which licence? LLC list frequency and fields? Paid-list prices | Letter (statutory request) | OPEN |
| 12 | VT | Official 2025 testimony: full dataset as a weekly bulk download (SNIPPET of official document). MuckRock path 403 | URL, format, fields, price, terms | Browser + phone ((802) 828-2386) | OPEN |
| 13 | ME, NH, PA, NJ | ME $600/mo or $1,200/mo with inactive (SNIPPET; third party says $1,000). NJ direct-cost rule for bona fide non-profit one-time use (SNIPPET). PA bulk exists, no price; phone (717) 787-1057 (SNIPPET). NH nothing | ME terms; NH price; PA price and data.pa.gov claim; NJ eligibility for an unincorporated or recurring requester | Phone + letter | PARTLY ANSWERED |
| 14 | NY | All five datasets have no licence field; OPEN-NY ToU read: revocable licence, no attribution, reuse welcomed, automation clause (VERIFIED). Name Status History ID is `ekwr-p59j` (VERIFIED). `n9v6-gdp6` is active-only (VERIFIED description) | Is scheduled SODA API use "authorized means"? Part 155.3 bulk prices (Justia 403)? Where pre-database (Card File) histories begin? Is `chairman` address always a business address? | Letter (Corporations@dos.ny.gov; opendata@its.ny.gov) | PARTLY ANSWERED |
| 15 | CT | Licence tags: master, principals, name history Public Domain; agents and filing history untagged (VERIFIED). Cadence: daily, filing history fully replaced on the 1st (VERIFIED). History reaches legacy paper volumes (VERIFIED) | Are `qh2m-n44y` and `ah3s-bes7` also public domain? Any limit on principal names? Address-confidentiality suppression? Principal start/end dates anywhere? | Letter (SOTS Business Services) | PARTLY ANSWERED |
| 16 | NV | Not reached this round | Post-ORION prices and layout; revoked/dissolved coverage; terms | Browser + letter | OPEN |
| 17 | WY, SD, OK, GA, RI, UT, WI, NC, AR | No agreement text obtained; GA agreement link 404 (VERIFIED). NC fees confirmed (VERIFIED) | Republication, search, export and retention terms in each; SD price mapping; AR price; UT format and count | Letter (one standard question per state) | OPEN |
| 18 | CO | Business Master File read: $3,000/$12,000 a year, "does not contain owners, officers, directors", same data free (VERIFIED). No CO product with officers found. Weekly Reporting PDF unread | Weekly Reporting contents; whether coloradosos.gov's anti-robot term reaches the portal API; `historydes` code list; is delinquency start recorded? | Letter (bic-help@xentity.com) | PARTLY ANSWERED |
| 19 | CA | Not reached | API quotas and terms; any entity Master Unload | Browser (key sign-up by Lu) + phone ((916) 653-6814) | OPEN |
| 20 | WA | Not reached | Export row caps and terms; RCW 42.56 extract | Browser + letter | OPEN |
| 21 | MS | Not reached | Row caps and terms | Browser | OPEN |
| 22 | LA, AL, MO, MD, MA, AZ, NM, ID, AK, HI | Not researched this round | Any extract or data sale; records-request fee estimates; HI list builder; MD forfeiture lists | Letter (standard question) | OPEN |
| 23 | KS, MT, NE, ND | K.S.A. 45-230 analysed: solicitation ban, $500 per violation, custodian safe harbour (VERIFIED). Prices not re-checked | INK full-DB quote; certification text; MT quote; NE 2027 terms; ND ordering after spring 2027 | Phone + letter | OPEN |
| 24 | DE | No-mining text and free fields VERIFIED; no statute found behind the rule; remote access for listed registered agents (SNIPPET); 2024 AG opinion upheld a denial under 12 Del. C. § 1174 (SNIPPET) | Statutory basis; any non-agent bulk product; whether franchise-tax reports are public | Letter + ask counsel | PARTLY ANSWERED |
| 25 | DC and territories | DC CC BY 4.0, 507,473 features with Revoked, Dissolved, Withdrawn, Merged counts (VERIFIED aggregate, licence note); the other note couldn't load the about page (conflict shown in 3d). PR, USVI, CNMI not re-checked | DC cadence and whether every inactive entity is present; data.gov "Beneficial Owners" listing; PR login requirement; USVI bulk terms; CNMI Phase 6 | Browser | PARTLY ANSWERED |
| 26 | OpenCorporates | Licence page returned 404 (VERIFIED) | Current licence; public-benefit access criteria | Letter | OPEN |
| 27 | Legal watch | NY DOS: NYLTA covers only LLCs formed under foreign law, from Jan 1 2026 (VERIFIED). Pre-2026 deadline conflict: Dec 31 2026 (SNIPPET) vs Jan 1 2027 (survey). FinCEN exempts US companies (VERIFIED in survey). Daniel's Law copycats listed by the 4th Cir. incl. DE 72-hour takedown (VERIFIED). WV law struck down (VERIFIED). NJ *Atlas v. We Inform*: no-fault liability (SNIPPET) | Third Circuit outcome on NJ; WV re-enactment (HB 5541); a full 50-state list; NYLTA deadline | Counsel / legal-aid partner | PARTLY ANSWERED |

**Count:** OPEN 14 (items 4, 5, 6, 7, 11, 12, 16, 17, 19, 20, 21, 22, 23, 26) · PARTLY ANSWERED 11 (1, 2, 3, 10, 13, 14, 15, 18, 24, 25, 27) · ANSWERED – pending written confirmation 2 (8, 9).

---

## 6. Dataset priority rankings

### 6.1 Rubric (adopted from the coordinator's design notes, unchanged)

Each state's **best lawful route** is scored 0–5 on nine criteria. The score is multiplied by the weight and summed. The maximum is 5 × 20 = 100.

| Criterion | Weight | 5 means | 0 means |
|---|---|---|---|
| Investigative relevance (coal, petrochemical, industrial exposure, pilot areas, MSHA/EPA density) | 4 | Core TPC case state (KY, WV, VA, TX, LA, MI) | No current TPC case link |
| Holding-company / incorporation-haven importance | 2 | DE, NV, WY | Not a haven |
| Historical depth and dissolved coverage | 3 | Full dated filing history | Active-only, no history |
| Ownership and control clues (organization principals, mergers, foreign qualifications) | 2 | Merger/conversion links with IDs plus organization officers | Nothing beyond the entity. Person officer data counts only through the section 9 safe model |
| Identifier quality and joinability | 2 | Stable official ID already in TPC (e.g. KY_SOS) | No stable ID |
| Licence clarity / permitted public use | 3 | Public domain or open licence (VERIFIED) | Prohibited or nothing known |
| Cost | 2 | Free | > $5,000, or > $1,000 a month |
| Freshness | 1 | Daily | One-time or unknown |
| Technical accessibility | 1 | Open API | Search only |

**Scoring conventions used here (ASSUMPTION, so the scores can be reproduced):**
- **Cost:** 5 free; 4 ≤ $250 or "likely free"; 3 ≤ $1,000; 2 ≤ $2,500 or unknown; 1 ≤ $5,000; 0 above that or > $1,000/month.
- **Licence:**
  - 5: a public-domain tag (VERIFIED)
  - 4: public domain by statute or CC BY
  - 3: a revocable open licence, a strong statute with no file found, or free with no terms
  - 2: a conditional agreement that was read
  - 1: terms unread
  - 0: prohibited
- **Unknown history depth** scores 1.

The scores are **ESTIMATE** judgments by the plan writer from the notes. They are provisional, and licence clarity gets re-scored when Phase A answers come in.

**Gate rule (RECOMMENDATION):** a state whose licence score is ≤ 2 goes to **Phase A (letters and browser checks)** first, however high its total. Only states with licence ≥ 3 and known access go to acquisition phases. A high total does not mean "acquire now".

### 6.2 Scores for all 50 states

Columns: Rel (×4), Hav (×2), Hist (×3), Own (×2), ID (×2), Lic (×3), Cost (×2), Fresh (×1), Tech (×1).

| Rank | State | Rel | Hav | Hist | Own | ID | Lic | Cost | Fresh | Tech | **Total** | Next route (RECOMMENDATION) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | CO | 2 | 0 | 5 | 3 | 4 | 5 | 5 | 5 | 5 | **72** | Phase B/C now: `casm-dbbj` into registry-history-0 |
| 2 | KY | 5 | 0 | 3 | 4 | 5 | 2 | 4 | 5 | 3 | **69** | Phase A letter (classification, republication) → B |
| 3 | TX | 5 | 1 | 4 | 5 | 4 | 1 | 4 | 3 | 3 | **69** | Phase A (Comptroller terms; SOS checkout terms) → B (Comptroller) / E (SOS) |
| 4 | NY | 2 | 1 | 5 | 3 | 4 | 3 | 5 | 4 | 5 | **67** | Phase A question (automated access) → C (history datasets) |
| 5 | CT | 1 | 0 | 4 | 3 | 4 | 4 | 5 | 5 | 5 | **62** | B now for `enwv-52we`; A for `ah3s-bes7`/`qh2m-n44y`; D for `ka36-64k6` |
| 6 | FL | 2 | 1 | 3 | 3 | 4 | 3 | 5 | 5 | 4 | **61** | Phase A question (terms, quarterly coverage) → B |
| 7 | WV | 5 | 0 | 4 | 4 | 3 | 2 | 0 | 5 | 3 | **60** | Phase A (waiver/FOIA letter) → E if priced affordably |
| 8 | VA | 5 | 0 | 3 | 3 | 3 | 2 | 2 | 4 | 3 | **58** | Phase A (browser check of DataSales + letter) |
| 9 | WY | 3 | 5 | 2 | 2 | 3 | 2 | 3 | 3 | 3 | **56** | Phase A (written OK on republication) → E |
| 10 | MN | 1 | 0 | 4 | 3 | 4 | 2 | 5 | 3 | 3 | **52** | Phase A letter ("substantial portion") → B |
| 11 | NV | 2 | 5 | 2 | 3 | 3 | 1 | 4 | 2 | 3 | **52** | Phase A (terms, post-ORION price) → E |
| 12 | LA | 5 | 1 | 2 | 2 | 3 | 1 | 3 | 2 | 1 | **50** | Phase A (records request); per-entity lookups for case entities |
| 13 | OH | 4 | 0 | 2 | 1 | 3 | 1 | 5 | 3 | 2 | **48** | Phase A (browser check) → B |
| 14 | OR | 1 | 0 | 1 | 2 | 3 | 4 | 5 | 4 | 5 | **48** | Phase B: dated weekly snapshots, diff for drop-outs |
| 15 | NC | 3 | 0 | 3 | 3 | 3 | 1 | 2 | 4 | 3 | **47** | Phase A (records request; subscription terms) → E |
| 16 | UT | 3 | 0 | 3 | 3 | 3 | 1 | 2 | 4 | 3 | **47** | Phase A (terms, record count) → E |
| 17 | IA | 1 | 0 | 1 | 1 | 3 | 4 | 5 | 4 | 5 | **46** | Phase B: weekly snapshots |
| 18 | IL | 3 | 0 | 1 | 2 | 3 | 3 | 4 | 3 | 1 | **46** | Phase A (locate the statutory files) → B |
| 19 | MI | 5 | 0 | 2 | 2 | 3 | 1 | 2 | 2 | 1 | **46** | Phase A (FOIA); per-entity watch for Flint entities |
| 20 | OK | 3 | 0 | 2 | 2 | 3 | 1 | 3 | 3 | 3 | **43** | Phase A (licence) → E |
| 21 | CA | 3 | 1 | 2 | 2 | 3 | 1 | 2 | 2 | 2 | **41** | Phase A (API terms) |
| 22 | IN | 3 | 0 | 3 | 2 | 3 | 1 | 0 | 3 | 3 | **40** | Phase A (waiver); otherwise per-entity |
| 23 | SD | 1 | 4 | 2 | 1 | 2 | 2 | 2 | 3 | 3 | **40** | Phase A → E |
| 24 | TN | 4 | 0 | 2 | 1 | 2 | 0 | 2 | 4 | 2 | **38** | Phase A (does the product exist?) |
| 25 | WA | 2 | 0 | 1 | 2 | 3 | 1 | 4 | 2 | 2 | **36** | Phase A (RCW 42.56 request) |
| 26 | WI | 2 | 0 | 1 | 1 | 3 | 1 | 4 | 3 | 3 | **36** | Phase A (republication terms) → E ($40) |
| 27 | NM | 3 | 3 | 1 | 0 | 2 | 1 | 2 | 2 | 1 | **35** | Watch; IPRA only if a case needs it |
| 28 | PA | 4 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **35** | Phase A (price list) |
| 29 | DE | 3 | 5 | 0 | 1 | 3 | 0 | 1 | 2 | 0 | **34** | No acquisition; indirect route (section 6.3); Phase A letter on statutory basis |
| 30 | MS | 2 | 0 | 1 | 1 | 2 | 1 | 5 | 2 | 2 | **34** | Phase A (row caps, terms) |
| 31 | AR | 2 | 0 | 2 | 1 | 2 | 1 | 2 | 3 | 3 | **33** | Phase A (price) |
| 32 | GA | 2 | 0 | 1 | 2 | 2 | 1 | 3 | 2 | 3 | **33** | Phase A (agreement) → E |
| 33 | ND | 3 | 0 | 2 | 1 | 2 | 1 | 0 | 3 | 3 | **33** | Re-check 2027 |
| 34 | KS | 2 | 0 | 1 | 1 | 3 | 1 | 3 | 2 | 2 | **32** | Phase A (INK quote) |
| 35 | MT | 3 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 2 | **32** | Phase A (quote) |
| 36 | RI | 1 | 0 | 2 | 1 | 2 | 1 | 3 | 4 | 3 | **32** | Phase A (agreement) → E |
| 37 | VT | 1 | 0 | 1 | 2 | 2 | 1 | 4 | 4 | 2 | **32** | Phase A (browser check) |
| 38 | AL | 3 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **31** | Records request only if a case needs it |
| 39 | NJ | 3 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **31** | Phase A (eligibility; depends on the nonprofit decision) |
| 40 | MO | 2 | 0 | 2 | 1 | 2 | 1 | 2 | 2 | 1 | **30** | Sunshine request if needed |
| 41 | AZ | 2 | 0 | 1 | 2 | 2 | 1 | 2 | 2 | 1 | **29** | Extraction request if needed |
| 42 | MD | 2 | 1 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **29** | PIA request if needed |
| 43 | AK | 2 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **27** | Records request if needed |
| 44 | SC | 2 | 0 | 1 | 1 | 2 | 1 | 0 | 3 | 3 | **26** | Low priority |
| 45 | MA | 1 | 0 | 1 | 2 | 2 | 1 | 2 | 2 | 1 | **25** | Email alerts for case entities |
| 46 | ME | 1 | 0 | 2 | 1 | 2 | 1 | 0 | 3 | 2 | **24** | Low priority |
| 47 | NE | 1 | 0 | 2 | 1 | 2 | 1 | 0 | 3 | 2 | **24** | Re-check after the new system |
| 48 | HI | 1 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **23** | Low priority |
| 49 | ID | 1 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **23** | Low priority |
| 50 | NH | 1 | 0 | 1 | 1 | 2 | 1 | 2 | 2 | 1 | **23** | Low priority |

**How to read it:**
- Oregon and Iowa score high on licence, cost and access but rank mid-table, because they hold little history and little TPC relevance.
- Michigan and Louisiana score 5 on relevance but sit lower, because nothing about access or terms is known.

That is the rubric working as intended: free and large is not enough.

### 6.3 Why the key states matter differently

| State | Why it matters to TPC | What limits it | Plan (RECOMMENDATION) |
|---|---|---|---|
| **DE** | Parent and holding shells of coal and chemical groups. Bluegrass Natural Resources LLC, for example, is formed in US-DE [VERIFIED, `ENGINE.md`] | No bulk; mining banned; no officers collected; status paid [VERIFIED] | Don't acquire. Build DE entities indirectly: foreign-qualification records in KY, TX, FL, NY, CT and CO name the formation jurisdiction; plus SEC (`stateOfIncorporation`), GLEIF and the 4 + 3 DE identifiers already held. Manual, archived per-entity lookups only for case entities |
| **PA** | Coal (anthracite and bituminous), industrial facilities (ESTIMATE) | Bulk exists but no price; little else known [SNIPPET] | Phase A price letter; meanwhile PA DEP eFACTS for permittee identity (ESTIMATE, section 11) |
| **WV** | The richest coal-operator file: all officers on file, mergers, name changes, terminations [VERIFIED] | $12,000 + $1,750/mo (or $1,000 by statute) [VERIFIED/SNIPPET] | Phase A waiver/FOIA letter first; a one-time $12,000 purchase only if no cheaper lawful route exists (section 13) |
| **KY** | Harlan pilot; `KY_SOS` is already a single-valued TPC scheme with 228 identifiers; officer files without addresses [VERIFIED] | Free tier rests on the SOS page only; KRS 61.874(5) downstream-use risk [VERIFIED / SNIPPET] | Phase A letter is the gate for the whole KY pipeline. If yes in writing: monthly full + daily changes, no bulk export |
| **OH** | Murray/ACNR network home state [survey] | Ohio doesn't collect officers (SNIPPET); page bot-blocked | Phase A browser check; pair with SEC, MSHA and KY officer data |
| **MI** | Flint pilot | No bulk found; all pages 403 [SNIPPET] | FOIA request; per-entity watch on Flint-linked entities |
| **LA** | Petrochemical corridor | Search-only plus a per-entity paid API [SNIPPET] | Records request; per-entity lookups for case entities; federal sources (section 11) fill in |
| **TX** | Petrochemical priority; SOS file has mergers, name history, audit log [VERIFIED] | TPC's current TX data is the Comptroller taxpayer list, not the registry [VERIFIED]; terms unseen | Phase A for both; SOS Master is the single best paid purchase if checkout terms allow republication |
| **FL** | Large register with officers and dated events; free; no account [VERIFIED] | No terms at all; quarterly coverage conflict; officer addresses [VERIFIED] | Phase A question (low risk), then quarterly + daily load with addresses dropped |
| **NY** | Deepest free history in the country (from 1800, 7.25M entities) [VERIFIED] | Revocable licence and an automated-access clause that touches data TPC already pulled [VERIFIED] | Ask NY first; keep using held data privately meanwhile; no new scripted pulls until answered |
| **IL** | Strongest statutory right to free open data [VERIFIED statute] | The files can't be found | One statutory request letter |

---

## 7. Immediate acquisition opportunities

"Effort" uses relative sizes (S = small, M = medium, L = large) and is an **ESTIMATE**; no durations are given. "Function" names the TPC feature that improves.

### 7.1 Kentucky SOS Bulk Data Service
- **Adds:** every KY entity (monthly All Companies) with status, standing, home state, agent and dates [VERIFIED layout]. Officers from original filings and current officers, with **no addresses** [VERIFIED]. Daily Company Changes and Officer Changes, which give dated history once accumulated [VERIFIED].
- **Doesn't add:** a filing-history file (none exists) [VERIFIED]. Officer addresses. Certainty that inactive entities are included (ESTIMATE from Status D/I).
- **Function:** family pages and mine cards (`#family/<id>`); replaces per-company lookups; registered agent and officer-as-filed views for Harlan companies; "who was this company on date D".
- **Licensing uncertainty:** the non-commercial tier exists only on the SOS page. The agreement lists only $2,000/mo plus $75/yr [VERIFIED]. KRS 61.874(5) [SNIPPET]. Whether the $75 Kentucky.gov fee applies to a non-commercial account is UNKNOWN.
- **Technical complexity:** TSV files with code tables. `compseq` decreases as names are added, so name order must be reconstructed. Daily change files need a careful apply-and-archive loop. The account-gated download runs on the home collector. Credentials stay in `private\settings.ini` and are never printed.
- **Effort:** M (ESTIMATE).

### 7.2 Texas Comptroller (FTACT, FTOOB, FTOFFDIR) and Texas SOS Master Unload
- **Comptroller adds:**
  - inactive franchise taxpayers (FTOOB), which fills the gap in the active-only `9cir-efmm` already held
  - officers and directors from Public Information Reports (FTOFFDIR)

  Costs, terms and fields are all UNKNOWN [VERIFIED absence on the page].
- **SOS Master Unload adds** [VERIFIED spec]: the registry of record, with SOS file numbers, `masterStatusId` 1–24, charter names with prior names, associated entities (survivor, non-survivor, converted, predecessor), filing history with effective dates, a field-level audit log and charter officers.
- **Doesn't add:** ownership (Ownership Information Reports are confidential [VERIFIED]). Comptroller files skip non-taxable entities (survey, ESTIMATE).
- **Function:** petrochemical case trees; merger and conversion edges in the World Tree; status-on-date answers.
- **Licensing:** Comptroller UNKNOWN; SOS CONDITIONAL (checkout terms unseen).
- **Technical complexity:**
  - SOS JSON spec with 12 record types: M.
  - Comptroller zips: S–M once the layouts are seen.
  - Taxpayer number vs SOS file number needs separate identifier schemes (section 10).
- **Effort:** M for the Comptroller files; L for the SOS Master, including the history model (ESTIMATE).

### 7.3 Florida Sunbiz quarterly and daily files
- **Adds:** a free, account-free full corporate file. It has a Status A/I field, document number, FEI number, annual-report years, registered agent, up to 6 officers, and an event file with effective and filed dates and a merger number [VERIFIED].
- **Doesn't add:** annual reports or address changes as events [VERIFIED]. Officer history (diff snapshots). Certainty on inactive coverage (conflict).
- **Function:** foreign-qualification links for DE parents; dated name, merger and dissolution events; a national corporate-tree breadth boost.
- **Licensing:** CONDITIONAL. No terms found; "informational purposes", "as is" [VERIFIED].
- **Technical complexity:** fixed-width 1440- and 662-character records with no headers. The quarterly corporate file is split into 10 parts. The state overwrites the quarterly file, so every copy must be archived. Officer address suppression at parse.
- **Effort:** M (ESTIMATE).

### 7.4 Minnesota MBLS free tier
- **Adds:** active and inactive records, "a complete listing" of filing history with effective dates, and a never-recycled Master ID [VERIFIED].
- **Doesn't add:** historical parties or addresses (current only) [VERIFIED].
- **Function:** low direct case relevance today; national tree breadth; a model of a complete history file.
- **Licensing:** CONDITIONAL. "Substantial portion" and qualification must be confirmed in writing; the certification is made under perjury [VERIFIED].
- **Technical complexity:** CSV over 2.5 GB in three record types; delivery through the MBLS portal (account by Lu).
- **Effort:** S–M (ESTIMATE).
- **Design consequence:** store the full file, but display only entities linked to an investigation or returned by a user search. No MN-wide export.

### 7.5 Colorado `casm-dbbj` transaction history
- **Adds:** 21,854,616 transactions [VERIFIED] with `receiveddate` and `effectivedate`, plus name changes (prior name in `comment`), mergers (counterparty name in `comment`), dissolutions of several kinds, reinstatements, conversions and withdrawals. It fills the missing CO dissolution dates (`dissolved` is empty for CO in the index) [VERIFIED].
- **Doesn't add:** officers. A reliable start date of delinquency (ESTIMATE). Counterparty IDs for mergers.
- **Function:** status and name intervals for CO entities; tests the whole history model on an APPROVED dataset.
- **Licensing:** APPROVED (Public Domain tag; Colorado notice required).
- **Technical complexity:**
  - `historydes` is truncated at ~100 characters, with cut and full variants of the same type.
  - About half the `comment` values are null.
  - Junk and future dates.
  - Many trade-name and trademark rows must be filtered.
  - Merger counterparties need entity-to-entity name matching, labelled inferred.
- **Effort:** M (ESTIMATE).

### 7.6 New York history datasets (`63wc-4exh`, `3gg2-jgnp`, `ekwr-p59j`, `dnbf-xifz`)
- **Adds:** every filing for 7,246,750 entities. Status after each filing. Every current and previous name (actual and fictitious). Merger non-survivors. Together they fix the "NY active only" gap: about 41% of NY entities are absent from `n9v6-gdp6` (ESTIMATE from 4.29M / 7.25M) [VERIFIED counts].
- **Doesn't add:** LLC members (never filed) [VERIFIED survey]. Complete pre-computer histories (`dead_file_flag` 'F') [VERIFIED].
- **Function:** dissolved and merged NY entities in the World Tree; dated names.
- **Licensing:** CONDITIONAL. Revocable OPEN-NY licence and automated-access clause; ask first.
- **Technical complexity:** 21M + 20M + 7.5M rows via SODA; join on `corpid_num` + `film_num`. 37% of constituent rows lack a DOS ID.
- **Effort:** M (ESTIMATE).

### 7.7 Connecticut child datasets
- **`enwv-52we` Name Change History** (97,099 rows, Public Domain): old name, new name, date. APPROVED. Effort S.
- **`ah3s-bes7` Filing History** (10.1M rows; legacy volume references): formation, dissolution, administrative dissolution, reinstatement, merger, conversion, name change, cease/additional principal. Organizer and incorporator names are people. CONDITIONAL (untagged). Effort M. Note the monthly full replacement: diff before overwriting.
- **`qh2m-n44y` Agents:** commercial-agent detection via `agent_account_alei`; residence, phone and email for individuals. CONDITIONAL. Effort S, but only after section 9.
- **`ka36-64k6` Principals:** officers, managers and partners as filed, with no dates; residence addresses on 96% of rows. Licence APPROVED-grade (Public Domain), **use gated to Phase D**.
- **Function:** dated CT history; principal turnover views (Phase D).

---

## 8. Historical corporate identity architecture

*Adopted from the coordinator's design notes (section B), refined with the field evidence gathered this round. A **design proposal**; nothing is built.*

### 8.1 Principle
Every source statement is an **observation**. Nothing is updated in place. A correction is a new row that points at what it supersedes. The current `fact` / `record` / `state_entity` overwrite behaviour [VERIFIED, code] is left alone for now. History goes in a **separate store** (`registry_history.sqlite`, RECOMMENDATION), consistent with the existing "lookup index, promote only when linked" rule.

### 8.2 Tables (proposal)

| Table | Key columns | Notes |
|---|---|---|
| `licence_register` | licence_id, dataset, status (APPROVED / CONDITIONAL / …), basis, source_url, terms_sha256, terms_archived_at, conditions (e.g. "CO notice"), reviewed_by, reviewed_at | New. Every snapshot must point at a licence row; no licence row, no load |
| `registry_snapshot` | snapshot_id, state, dataset, source_url, published_at (agency file date / `rowsUpdatedAt`), obtained_at, file_sha256, rows, licence_id, terms_version, archive_location | Preserves "date TPC obtained it". One folder per snapshot date (fixes `download()` reusing the old file) |
| `registry_observation` | obs_id, state, number, dataset, snapshot_id, source_row_key, raw_sha256, raw fields as strings, `norm_*` + normalizer version | Append-only. An identical row may be a "seen again" pointer, but snapshot membership is still recorded |
| `registry_event` | event_id, state, number, event_type, event_type_raw, effective_date, filed_date, observed_date, derivation (`source_event` / `snapshot_diff`), bounds_from, bounds_to, counterparty_state/number/name, provenance, confidence, supersedes_event_id, retracted | Append-only; controlled vocabulary as in the design notes |
| `registry_conflict` | conflict_id, state, number, field, obs_ids / event_ids, noted_at, resolution (NULL = show both) | Guardrail 3: when sources conflict, show both |
| `entity_name_interval`, `entity_status_interval` | state, number, value_raw, class, from, to, basis_event_ids, confidence, derivation_version | Materialized and rebuildable; open ends stay open |

### 8.3 The three dates, per source (field evidence)

| Source | "Happened" (effective) | "Recorded" (filed) | "Obtained" | Field notes (label) |
|---|---|---|---|---|
| CO `casm-dbbj` | `effectivedate` | `receiveddate` | snapshot `obtained_at` | Dates differ for future-dated filings (a merger received 2016-12-07, effective 2016-12-31). Min date 0001-02-08 is junk; max 2026-11-30 is future [VERIFIED] |
| NY `63wc-4exh` | `eff_date`; `dis_eff_date` for dissolutions | `date_filed` (+ `approved_date`) | snapshot | Range 1770 to 2026; `dead_file_flag` 'F' marks the first record held [VERIFIED] |
| NY `3gg2-jgnp` | NULL (status *after* the filing; no separate effective date) | `date_filed`, keyed by `film_num` | snapshot | Status values Active / Inactive / Suspended / Discontinued / null [VERIFIED] |
| NY `ekwr-p59j` | NULL | `date_filed` | snapshot | `name_type` A/F, `name_status` A/I [VERIFIED] |
| CT `ah3s-bes7` | `effective_date` **only when a future date was given** [VERIFIED]; otherwise effective = filing date, flagged `effective_on_filing` (ASSUMPTION from the field description) | `filing_date` | snapshot | Outlier 1701-10-01; full replacement on the 1st of each month [VERIFIED] |
| CT `enwv-52we` | `name_change_date` | NULL | snapshot | Old and new names in one row [VERIFIED] |
| KY daily Changes | NULL (UNKNOWN whether the files carry an effective date) | file date; officer `chgdate`, `DateAdded` (meaning to confirm) | file date | No filing-history file; history only by accumulating dailies [VERIFIED] |
| TX SOS Master (type 11) | effective date | entry date / filing date | purchase date | Also inactive date; audit log (type 12) gives field-level change dates [VERIFIED spec] |
| FL `corevent` | effective date | filed date | file date | Annual reports and address changes are not events [VERIFIED] |
| MN Filing History (02) | effective date | filing date | file month | "Complete listing"; parties current only [VERIFIED] |
| OR, IA, DC, NY `n9v6` | none | none | snapshot | Snapshot diffs only: never a precise date, always "between snapshot A and B" |

### 8.4 Date hygiene rules (RECOMMENDATION)
- Keep the raw string always. Normalize into `norm_*` with the normalizer version.
- A date before 1600 or more than one year after `obtained_at` is stored but flagged `implausible`, never used to bound an interval (CO 0001, CT 1701 and NY 1770 outliers are VERIFIED to exist).
- A future effective date that's within reason is flagged `scheduled` until the snapshot date passes it.
- Unknown stays unknown. Never fill an effective date from a filing date except under the CT rule above, and then with the flag.

### 8.5 Status classes (normalized, raw kept)

| Class | CO `entitystatus` examples | NY `3gg2` | CT `status` | KY | TX SOS `masterStatusId` |
|---|---|---|---|---|---|
| active | Good Standing, Exists | Active | Active | A + G | 1 In existence, 2 Report due, 3 RA notice sent |
| inactive_not_dissolved | Delinquent, Noncompliant | Suspended | — | A + B (bad standing) | 5 Delinquent |
| dissolved | Voluntarily / Administratively / Judicially Dissolved | Inactive (after a dissolution filing) | Dissolved, Cancelled | I | 7, 8, 9, 16, 17 terminated variants |
| revoked_forfeited | Revoked | — | Forfeited, Revoked | — | 4 Forfeited rights, 6 Forfeited existence, 10 Revoked |
| merged_out / converted | Merged, Converted | — | Merged, Converted Out, Consolidation | — | 13 Merged, 14 Conversion, 15 Consolidated, 23 Withdrawn on conversion |
| withdrawn | Withdrawn | Discontinued (ESTIMATE) | Withdrawn | — | 12 Withdrawn |
| unknown | anything unmapped | null | others | D (Deleted: meaning to confirm) | 18–21, 24 |

Mappings are **ESTIMATE** until checked against each agency's code list. The CO `historydes` code list and the KY D meaning are Phase A questions. **TX letter codes in TPC's index (A, R, F, Y, C) come from the Comptroller file's `sos_status_code` column** [VERIFIED, `stateindex.py`]. They are not the SOS integers [VERIFIED absence in spec], and they stay `unknown` until a crosswalk is obtained.

### 8.6 Append-only, supersession and correction
1. **New filing:** a new event. A name change closes the old name interval and opens a new one. Nothing is overwritten.
2. **Agency correction:** e.g. CO "Filing Officer Correction" (251k rows), "Statement of Correction Correcting the Entity Name" (26.9k) [VERIFIED]. It becomes a new event with `supersedes_event_id` pointing at the corrected one. Both stay visible ("corrected on <date>").
3. **Reversal:** NY "ANNULMENT OF DISSOLUTION" (33,677) and CO/CT reinstatements [VERIFIED] become a `reinstated` event. The dissolution event stays; the status interval closes.
4. **A row disappears from a source:** e.g. the CT monthly full replacement, or OR active-only drop-outs. This becomes an observation-level "not present in snapshot B" fact, *not* a deletion. For active-only feeds it becomes a `snapshot_diff` event bounded between A and B, with low confidence.
5. **Silent contradiction** (the formation date differs between snapshots with no event): both observations stay. A `registry_conflict` row is created, and the UI shows "sources conflict".
6. **TPC's own mistakes:** the existing corrections log (`site/records/corrections.json`) plus an audit row. Never a delete.

### 8.7 Worked query: "who was this company on the incident date?"

*Illustrative only. The company, numbers and dates below are invented to show the mechanics; they are not findings.*

> An EPA enforcement case lists "Example Mining LLC" as a defendant for an incident on **2014-03-10**.

1. **Resolve the reference.** The case defendant maps to a TPC entity through `EPA_CASE` → `subject_of_enforcement` edges and the matcher (identifier first; names never merge). Suppose it resolves to TPC-0XXXXXXX, holding `KY_SOS` 0123456 (a foreign qualification) and `REG:US-DE` 7654321 (formation).
2. **Name in force on D.** Read `entity_name_interval` for each registration at D. KY: "Example Mining LLC" from 2009-05-01 (effective, from a filing record) to 2016-08-15. Then "Example Resources LLC", basis a name-change event: filed 2016-08-12, effective 2016-08-15, first seen in the snapshot of 2016-09-01.
3. **Status on D.** KY: active, good standing. Basis: KY daily changes accumulated from the first TPC snapshot (say 2027-01). **If TPC's earliest KY snapshot is after D and no transaction history covers D, the answer is "status on 2014-03-10 not established from TPC's records."** Today's status is never projected backwards.
4. **Formation jurisdiction and identity.** US-DE (from the KY record's home-state field). DE status on D: not available (DE is search-only and status costs money) → coverage `restricted`.
5. **Relationships valid on D.** The existing `when` logic: MSHA `controlled_by` and `operated_by` edges with start and end covering D; any `merged_into` edge with an effective date after D is shown as a later event.
6. **Answer as shown to a reader:**
   - "On 2014-03-10 this company was named **Example Mining LLC** in Kentucky records (filed 2009, effective 2009-05-01)."
   - "Kentucky status on that date: **not established** (TPC's Kentucky records begin 2027-01-xx)."
   - "Formed in Delaware; Delaware status not available."
   - "Linked to [controller] as MSHA-listed controller 2011–2015."

   Every line links to its observation or event, with all three dates.

---

## 9. Reported-person data model

*Adopted from the coordinator's section C. A **design proposal**; nothing is built. No officer data should be loaded until this exists and is tested (Phase D).*

### 9.1 `reported_party` (append-only, separate from canonical entities)
- **Columns:** party_id (surrogate, not a TPC ID); state and number (the company); dataset, snapshot_id, source_row_key, filing_ref.
- **party_class:** officer_director / registered_agent / organizer_incorporator / filer_contact / other.
- **As filed:** role_as_filed (exact text); name_as_filed (exact string, never normalized into an identity).
- **party_kind:** person / organization / unknown, a heuristic flag. It's set to organization if the name carries a legal form, or a commercial-agent list matches.
- **party_org_ref:** set only for organizations, and only when the source supplies an identifier.
- **Dates and handling:** effective_from and effective_to (NULL = unknown); observed_date; address_handling; confidence; verification.

### 9.2 Hard rules (unchanged from the design notes)
1. **No identity from names.** A person row never becomes a canonical entity. Two person rows are never linked because their names match, exactly or fuzzily.
2. **No private contact details.** No home address, personal phone or personal email is ever stored for a person party. Addresses are dropped at parse time. The raw file stays in private archive storage, never published.
3. **A role is not ownership.** A role never produces `owned_by`, `controlled_by` or beneficial-ownership edges.
4. **No wrongdoing inference.** Display text is: "Listed as <role_as_filed> of <company> in <agency> records (<date>)."
5. **Agents are kept apart.** Registered agents and organizers are shown separately from officers. Commercial agents are flagged and excluded from any "shared people" view. A shared agent is never evidence of a relationship (already a `resolve.py` rule [VERIFIED, `ENGINE.md`]).
6. **Person identity needs an official ID.** It may come only through an official person identifier (an MSHA person ID; an SEC reporting-owner CIK) or an explicit, documented human `confirm`. Either way it's reversible and audited.
7. **Guardrail 2 treatment stays.** Individual MSHA controllers keep the current treatment: lead with the operating company.
8. **Takedowns.** A published privacy-takedown contact with a 72-hour target (the strictest known, Delaware's 10 Del. C. § 1923 [VERIFIED via 4th Cir. footnote]). A suppression list is honoured in display, search, exports *and* evidence-pack originals.

### 9.3 Per-source field handling (RECOMMENDATION)

| Source | Person fields in the file | Address fields | Keep | Drop at parse | Label |
|---|---|---|---|---|---|
| CT `ka36-64k6` Principals | `name__c`, `firstname`, `lastname`, `designation` (officer/director; 293k non-null); `type` is empty | `business_street_address_*`, **`residence_*`** (1,738,254 rows with a residence street) | name as filed, designation, business_id; for organization principals (inferred from blank first/last names) the name and business city/state | all `residence_*`; street lines for person principals | VERIFIED fields |
| CT `qh2m-n44y` Agents | names; `type` (business / individual / SOTS) | business, mailing, **residence**; `agent_phone`, `email` | agent name; `agent_account_alei` for business agents (an organization link) | residence, phone, email for individuals; all addresses for individuals | VERIFIED |
| CT `ah3s-bes7` | `organizer_name/title/type`, `name_of_incorporator` | none | role-only party rows (organizer_incorporator) | — | VERIFIED |
| CT `n7gp-d28j` | none | business and mailing address; **`business_email_address`**, owner-demographic survey flags | business city/state (index already) | email and survey flags (already not kept in the index [VERIFIED code]); raw file private | VERIFIED |
| KY All Initial Officers / All Officers | `fname/mname/lname`, Name, Type code, DateAdded, chgdate | **none defined** | everything, as role rows | — | VERIFIED layout |
| KY All Companies | `applname/appltitl` (applicant); `raname` | `raaddr1-4` (agent); `poaddr` (principal office) | agent name; principal-office city/state | applicant name from display (filer_contact, private); street of individual agents | VERIFIED layout; individual-agent risk ESTIMATE |
| FL corporate file | up to 6 officers: title (P, T, C, V, S, D), type (Person/Corporation), name; RA name and type (P/C) | officer address, city, state, zip; RA address | officer names in role; corporate officers' city/state; RA address only for corporate agents | addresses of person officers and person agents | VERIFIED |
| TX FTOFFDIR | UNKNOWN (likely name, title, term) | probably the PIR "complete address" (ESTIMATE) | name and title in role | any address field, after reading the layout in the zip | UNKNOWN / ESTIMATE |
| TX SOS Master | type 8 charter officer personal (last/first/middle, title, Address1/2, City, State, Zip, Country); type 6 RA personal | full addresses | name, title in role; type 7 business officers as organizations (name, city/state); type 5 business agents | all type 6 and type 8 address fields | VERIFIED spec |
| MN Name and Address (03) | Applicant, Registered Agent, Organizer, Incorporator, Filing Contact, President, Manager, CEO, Individual Contact for Agent | **Home Office**, **Party Primary Address**, Registered Office and others | role rows; business address types for organizations | Home Office and Party Primary Address for individuals; Filing Contact and Applicant from display | VERIFIED types; residence content ESTIMATE |
| NY `n9v6-gdp6` | `chairman_name` (CEO) | chairman address, process address, agent address, location | chairman name in role; process/agent addresses only when the party is an organization | chairman address unless it is clearly the company's business address | VERIFIED |
| OR `tckn-sxa6` | Authorized Representative (118,174), Registered Agent (455,384): first/middle/last | address per row | names in role; organization agents' addresses | addresses of person agents and representatives | VERIFIED |
| CO `4ykn-tg5h` | agent first/middle/last/suffix | agent principal and mailing addresses | agent name; organization agents' addresses | person agents' addresses | VERIFIED |
| CO `u7sb-g482` | registrant first/middle/last | registrant addresses | organization-owned trade names (with `entityid`) only | individual registrants entirely (private individuals) | VERIFIED fields; residence ESTIMATE |
| IL corporation lists | president, secretary, agent | their addresses (statute) | names in role | person addresses | VERIFIED statute |
| WV officers file | all officers on file | addresses | names in role | person addresses | VERIFIED (survey) |

### 9.4 Company-centred views only
- **Allowed:** "people listed on this company's filings over time".
- **Researcher-only cross-company view:** exact-string co-occurrence with "same name does not mean same person" was proposed in the design notes. Whether it should exist at all is a **decision for Lu** (section 14). It is never published as links, never used by the matcher, never in exports.

---

## 10. Identity-resolution integration design

*Adopted from the coordinator's section D and checked against `engine/resolve.py` (`tpc-match-1.0`). A **design proposal**.*

1. **Identifier first.** State numbers enter as `REG:US-XX`; Kentucky keeps `KY_SOS`.
   - `resolve.py` **already** treats any `REG:` scheme as single-valued when checking contradictions and when attaching identifiers [VERIFIED, code lines ~81, ~139, ~215], even though `REG:` isn't listed in `SINGLE`. So "one number per entity per state scheme" is current behaviour, not a change.
   - **Proposal:** document this in `ENGINE.md` when the engine is next touched.
2. **Don't put two different number systems in one scheme** (RECOMMENDATION).
   - The TX index stores the **Comptroller taxpayer number** as the TX "number" [VERIFIED].
   - If SOS file numbers are later loaded as `REG:US-TX`, the same company would carry two different values in one single-valued scheme. `resolve.py` would then reject the match as a contradiction.
   - Fix: use a separate scheme for the taxpayer number (e.g. `TX_CPA`). Treat the SOS `masterTaxid` field as the bridge between the two: an official cross-reference inside the SOS record, no name matching [VERIFIED field; join value ESTIMATE].
3. **Domestic vs foreign registrations.**
   - A KY foreign qualification of a DE LLC is a KY number for a DE-formed entity. It's attached as `REG:US-KY`/`KY_SOS` with role `foreign_qualification` and formation jurisdiction US-DE.
   - It corroborates the DE identity but is never the DE number. The `identifier` table has no role column today [VERIFIED schema], so this needs a column or a note convention: an engine change for a later milestone.
4. **Matching state records to existing entities.**
   - **Verified:** only via an identifier already held, or a cross-reference the source itself supplies.
   - **Strong:** exact legal name plus same formation jurisdiction (existing rule), with a time caveat. Names are reused after dissolution, so if the state record was dissolved before the other record's dates, downgrade to probable.
5. **Names never merge.** Registry name changes add `former` aliases with `valid_from`/`valid_to`. They never trigger a merge with another entity that once used the name.
6. **Mergers and conversions are edges, not merges.**
   - Examples: CO "Statement of Merger", NY `dnbf-xifz`, TX associated-entity capacities, FL event merger number, CT "Merger".
   - Each becomes `merged_into` / `converted_to` with an effective date and verification `official_record`. Where the counterparty is known only by name (CO `comment`, 37% of NY constituents), the edge is `inferred` until an ID is found.
   - Successor liability is a legal question; TPC shows the event, not a conclusion.
7. **Relationship types stay distinct:**
   - legal identity
   - reported ownership
   - reported control
   - officer association (a `reported_party` row, no edge)
   - facility ownership and operation
   - beneficial ownership (not public, never inferred)
   - legal responsibility (court or agency determinations only)
8. **A verified identifier doesn't verify a relationship.** Each edge keeps its own source, verification and confidence.
9. **World Tree gains without unsupported edges:**
   - existence, status and name history for nodes already in the tree
   - dated merger and conversion edges
   - foreign-qualification links
   - organization general partners and managing members with identifiers (`reported_manager_org`, as reported, medium confidence)
10. **Coverage per promoted entity per state source:** `found` / `searched_none` / `not_searched` / `restricted` (DE) / `history_unavailable` (active-only feeds such as OR, IA, NY `n9v6`) / `stale`.
11. **Promotion stays the rule.** State data lives in the separate history store. Only entities linked to an investigation are promoted into `tpc.sqlite`, as identifier, alias and relationship rows whose `source_key` points at the observation or event.

---

## 11. Federal and alternative source analysis

| Source | Identity | Ownership | Control | Officers | History | Facilities | Contracts | Regulatory | Join key | Corroboration value | Unavoidable gaps | Label |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [SAM.gov Entity API / extracts](https://open.gsa.gov/api/entity-api/) | Yes: UEI, legal name, DBA, structure, state of incorporation | Immediate and highest-level owner (CAGE + name) marked Public; `immediateParentEntity`/`ultimateParentEntity` are FOUO | Via owner fields | POCs are FOUO | Public monthly file = active + expired in last 6 months only | Physical address | Registrants only | Integrity flag | UEI, CAGE | High for federal registrants | Needs a key (Lu); 10 requests/day without a role; opted-out entities hidden; no past archive known | VERIFIED |
| USAspending | Recipient UEI, name | Parent recipient from SAM | — | — | FY2001+ | Place of performance | Yes | — | UEI | Medium | Pages unresolved this round | ESTIMATE |
| FFIEC NIC | Banks, holding companies | Ownership relationships with dates | Yes | — | Transformations (M&A) | — | — | — | RSSD | Banks only | "Only currently published data"; terms UNKNOWN (403) | SNIPPET |
| [IRS EO BMF](https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf) / [Form 990](https://www.irs.gov/charities-non-profits/form-990-series-downloads) | Exempt orgs (EIN) | Schedule R related orgs (ESTIMATE) | — | Part VII by role (ESTIMATE) | 990 XML 2019–2026 | — | — | — | EIN | Nonprofits, trade groups | For-profit LLCs absent | VERIFIED files exist |
| [CourtListener / RECAP](https://wiki.free.law/c/courtlistener/help/api/rest/v4/overview) | Party names only | Bankruptcy ownership statements (10%+) (ESTIMATE) | — | — | Dockets | — | — | Litigation | Docket number; no entity ID | Manual only | 125 requests/day default; party ↔ entity needs human review | VERIFIED limits |
| [EIA-860](https://www.eia.gov/electricity/data/eia860/) / EIA-923 | Utility and plant IDs | Owner file for jointly or non-operator-owned generators | Operator | — | 1990–2025 by year | Plants | — | — | EIA plant/utility ID; MSHA mine ID in 923 (ESTIMATE) | High at facility level | Power sector only | VERIFIED (860) |
| FMCSA Company Census | USDOT carriers | — | — | Some officer names, phone, email (don't use) | Active, pending, inactive | Address | — | — | USDOT | Name + address | Guardrail 2 limits fields | SNIPPET |
| PHMSA / FERC / NRC / FCC / OSHA / DOL WHD | Operators, licensees, employers | Licence transfers (FERC, NRC) | Operator IDs | FCC may name individuals | Varies | Yes | — | Yes | OPID, docket, CID, establishment | Facility level | No parent fields (OSHA, WHD) | ESTIMATE |
| [GLEIF](https://www.gleif.org/en/meta/lei-data-terms-of-use) | LEI | Direct and ultimate parents or exception reasons | — | — | Golden Copy 3× daily | — | — | — | LEI | Large firms, funds | Small LLCs rarely have LEIs; US Level 2 share UNKNOWN | VERIFIED (CC0) |
| [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), Form D | CIK; former names | Exhibit 21, 13D/G (already used) | — | Form D related persons, as filed (ESTIMATE) | Former names | — | — | 10-K Item 3, 8-K | CIK | High; Form D reaches private issuers | Form D fields unverified | VERIFIED (API) / ESTIMATE |
| State permit / SMCRA programmes (e.g. KY DMP, PA eFACTS, MI EGLE) | Permittee legal names | SMCRA ownership-and-control disclosure (30 CFR 778.11) (ESTIMATE) | OSMRE AVS (public access UNKNOWN) | Responsible officials | Permit history | Yes | — | Yes | Permit numbers; sometimes state registry IDs | High for mining | Portals not read this round | ESTIMATE |
| **FinCEN BOI** | **None: not a public source** | — | — | — | — | — | — | — | n/a | **None** | US companies exempt since the Aug 2026 final rule; access was always limited to authorized agencies; FinCEN will delete BOI from US persons | SNIPPET (rule summaries) / VERIFIED (survey: "U.S. companies are exempt") |

**Unavoidable gaps.** Small private LLCs with no federal contracts, permits, SEC filings, LEI or litigation leave no federal footprint. Only a state registry holds them. Delaware shells show up only by name in other states' records, and their owners aren't disclosed publicly anywhere [ESTIMATE, consistent across notes]. Federal sources corroborate; they don't replace state registries.

---

## 12. Phased implementation roadmap

All effort figures are relative **ESTIMATES**; no durations are promised. "Lu" steps are his alone.

### Phase A: Licensing and human verification
- **Objectives:** settle the terms that block acquisition, starting with KY, TX (Comptroller and SOS), MN, NY, FL, CT (`qh2m-n44y`, `ah3s-bes7`), VA, WV, OH, IL, MI and TX `9cir-efmm`.
- **Dependencies:** none. Drafts are in [`state-registry-plan/AGENCY-INQUIRY-DRAFTS.md`](state-registry-plan/AGENCY-INQUIRY-DRAFTS.md).
- **Deliverables:**
  - letters sent by Lu
  - browser checks recorded
  - replies archived (PDF, SHA-256)
  - section 4 statuses updated
  - section 5 tracker updated
  - a `licence_register` draft (as a document)
- **Risks:**
  - agencies don't reply
  - replies are verbal only (ask for email)
  - a reply says TPC doesn't qualify
- **Effort:** M of Lu's time; S of writing (ESTIMATE).
- **Costs:** $0; postage at most.
- **Acceptance:** every dataset planned for Phases B–E has a written basis (open licence, statute, or agency email) archived with a date.
- **Must not happen until Phase A is complete for a dataset:**
  - loading it
  - creating any account whose terms weren't read first
  - new scripted pulls from NY
  - publishing any KY, MN, TX or FL record

### Phase B: Zero-cost permitted acquisitions
- **Objectives:**
  - build `registry-history-0` (section 15)
  - load APPROVED history sources: CO `casm-dbbj`, CT `enwv-52we`
  - turn the five held sources into dated snapshots
  - add OR and IA weekly snapshots
  - then, as Phase A clears them: NY history, CT `ah3s-bes7`, KY companies, FL corporate and events, TX Comptroller FTACT/FTOOB
- **Dependencies:** Phase A per dataset; the licence register.
- **Deliverables:**
  - snapshot, observation and event tables populated
  - per-dataset importers with column-map checks (as today: a changed layout stops the import)
  - archived raw files with manifests
  - coverage rows
- **Risks:**
  - storage growth (21M + 20M + 10M rows; ESTIMATE several GB) on E:
  - the CT monthly full replacement
  - FL quarterly overwrite
- **Effort:** M–L (ESTIMATE).
- **Costs:** $0 (possibly $75/yr for Kentucky.gov, UNKNOWN).
- **Acceptance:**
  - row counts reconcile to source counts
  - re-importing the same file adds no observations
  - a second snapshot yields only genuine diffs
  - no person fields are present anywhere outside the private raw archive
- **Must not happen until Phase B is complete:** site display of registry history; the CO status backfill presented as fact.

### Phase C: Historical enrichment
- **Objectives:**
  - derive name and status intervals and merger/conversion edges
  - answer "status on date D" in the engine (`when`)
  - promote case entities' intervals into `tpc.sqlite`
- **Dependencies:** Phase B for the relevant state; mapping tables (section 8.5) checked against agency code lists where obtained.
- **Deliverables:**
  - derivation code with versioning
  - conflict rows
  - the worked query (8.7) running on real CO/CT data
  - `#how` text updated
- **Risks:**
  - mis-mapped status codes
  - name-only merger counterparties
  - false precision from snapshot diffs
- **Effort:** L (ESTIMATE).
- **Costs:** $0.
- **Acceptance:**
  - sample review (e.g. 50 CO and 50 NY entities) against agency web pages via `#check`
  - snapshot-diff events always shown as ranges
  - an unknown status before TPC coverage is shown as "not established"
- **Must not happen until Phase C is complete:** any "status on date" claim on the public site.

### Phase D: Officer and principal enrichment (only after the safe model exists)
- **Objectives:** load role-only party rows from KY officers (no addresses), then CT principals and agents, FL officers, TX FTOFFDIR / SOS charter officers, MN parties, all with address suppression.
- **Dependencies:**
  - section 9 implemented and tested
  - the takedown process live
  - Lu's decisions in section 14 (co-occurrence view, FEIN)
  - Phase A cleared for each source
- **Deliverables:**
  - `reported_party` table
  - parse-time address dropping with tests
  - company-centred "people listed over time" view
  - suppression list
- **Risks:**
  - a residence address leaks through a mislabelled field
  - Daniel's Law notice handling
  - a user reading co-listing as identity
- **Effort:** M–L (ESTIMATE).
- **Costs:** $0; legal review via a clinic if available.
- **Acceptance:**
  - automated tests prove no `residence_*`, Home Office, Party Primary Address or person-officer address value is stored outside the raw archive
  - no person row links to another person row
  - display text matches rule 4
- **Must not happen until Phase D is complete:** any officer, principal or agent name from a state bulk file on the site or in exports.

### Phase E: Paid acquisition
- **Objectives:** buy only products whose terms were read and allow TPC's use. Likely order: TX SOS Master; then cheap haven or coal snapshots (WI, OK, NV, WY, GA, SD, NC); WV only after the waiver/FOIA answer.
- **Dependencies:** Phase A answer per product; money (Lu); section 13 scenario chosen.
- **Deliverables:** purchase records (amount, date, terms PDF with SHA-256); dated snapshots marked "as of <extract date>".
- **Risks:**
  - terms change at checkout
  - non-refundable purchases
  - a resale-style clause that bars exports
- **Effort:** S–M per product (ESTIMATE).
- **Costs:** section 13.
- **Acceptance:** each purchase has an archived terms copy and a licence-register row before loading.
- **Must not happen until Phase E is complete for a product:** publishing anything from it; re-hosting any raw paid file (never, in any phase).

### Phase F: Maintenance
- **Objectives:**
  - pull at each state's cadence
  - archive every raw file
  - re-verify prices and terms once a year and before any purchase
  - re-check calendar (NE, ND, NV ORION, TN TNCaB, PR, CNMI, NYLTA, Daniel's Law cases, WV HB 5541)
- **Dependencies:** Phases B–E.
- **Deliverables:**
  - freshness shown per record ("pulled <date> from <source>")
  - stale alerts after two missed cycles
  - an annual terms review
- **Risks:** silent layout changes (the importer already stops on a changed column map [VERIFIED]); agency withdrawal of a dataset (WA did).
- **Effort:** S per cycle (ESTIMATE).
- **Costs:** subscriptions, if any.
- **Acceptance:** no dataset is more than two cycles stale without an alert; every terms change is recorded in the licence register.

---

## 13. Cost scenarios

### 13.1 The survey's $8,415 shortlist, re-examined

| Item | Survey price | Re-check this round | Keep? (RECOMMENDATION) |
|---|---|---|---|
| NV full dump | $125 | Not re-fetched; post-ORION price UNKNOWN (SNIPPET) | Phase A first; likely keep |
| WY one month | $850 | VERIFIED; link can't be shared, max two subscribers, republication not addressed | Only after written republication OK |
| WI CORP51 | $40 | VERIFIED; no officers; terms unread | Keep, cheap; terms check first |
| RI active + inactive | $300 | SNIPPET; agreement unread | Phase A first |
| OK master | $500 | VERIFIED price; licence UNKNOWN | Phase A first |
| GA one-time | $1,000 | VERIFIED price; agreement link 404 | Phase A first |
| TX SOS Master Unload | $1,350 | VERIFIED price and spec; checkout terms unseen | Highest-value paid item; Phase A first |
| SD setup + full DB | $1,500 | VERIFIED + ESTIMATE mapping | Phase A first |
| NC first year | $2,750 | VERIFIED ($750 + $2,000 per fiscal year); renewal $2,000/yr is recurring | Phase A first; note it isn't one-time |
| **Total** | **$8,415** | Arithmetic holds. **No item has read-and-permitted terms yet** | — |

**Items outside the shortlist that this round re-priced:**
- **CO Business Master File** ($3,000/yr or $12,000/yr): adds nothing over free data [VERIFIED]. **Drop.**
- **KY:** the agreement lists only $2,000/month (= $24,000/yr) plus $75/yr [VERIFIED]. If SOS doesn't confirm the non-commercial tier, KY bulk is unaffordable. Fall back to per-company lookups.
- **WV:** $12,000 one-time plus either $1,750/mo (form, VERIFIED) = $21,000/yr, or $1,000/mo (statute, SNIPPET) = $12,000/yr. The resale contract also cites $21,000/yr updates from 2012 [VERIFIED]. A one-time $12,000 snapshot without updates is the only plausible buy, and only after the waiver/FOIA answer.
- **TN:** $1,000 + $50 per update (SNIPPET); the product may not exist after TNCaB. Don't budget until confirmed.
- **ME:** $600–$1,200/month (SNIPPET) = $7,200–$14,400/yr. Not worth it for TPC's relevance.
- **MN commercial licence:** fee on request (SNIPPET $710). Only a fallback if the free tier is refused.
- **VA:** UNKNOWN ($1,000/mo legacy; $150/mo 2014, ESTIMATE).
- **IN:** $8,000 / $9,500. **SC:** $12,000/yr. **ND:** $1,440/mo. All out of reach.
- **OR Special Search:** $150 per search (SNIPPET), for case-tree inactive entities only.

### 13.2 Scenarios

| | Minimum-cost lawful | Balanced | Comprehensive |
|---|---|---|---|
| **What** | Only APPROVED free data plus Phase A-cleared free tiers (CO, CT, OR, IA, DC; then NY, FL, KY, MN, TX Comptroller, IL, OH, VT if cleared) | Minimum + TX SOS Master + cheap snapshots whose terms clear (WI, OK, NV, GA, WY) | Balanced + NC, SD, RI, UT, a WV one-time snapshot, OR Special Searches for case entities, MN commercial licence if needed |
| **One-time** | $0 | ≈ $3,865 (TX $1,350 + WI $40 + OK $500 + NV $125 + GA $1,000 + WY $850) | ≈ $3,865 + NC $2,750 + SD $1,500 + RI $300 + WV $12,000 + UT (unknown; $0.01/record) ≈ $20,415 + UT + MN (UNKNOWN) |
| **Recurring / subscription** | Possibly $75/yr (Kentucky.gov, UNKNOWN if charged) | Same; re-buy snapshots yearly rather than subscribe (≈ $3,865/yr if re-bought; RECOMMENDATION: only TX and NV yearly) | NC $2,000/yr renewal; optional WV updates $12,000–$21,000/yr (not recommended) |
| **Engineering effort** | Phases A–D: M–L overall (ESTIMATE) | + M for the TX SOS JSON importer, S per small file | + M per extra layout (NC, SD, RI, UT, WV 9-file spec) |
| **Maintenance** | S per cycle; most work is archive and diff | + yearly re-buy handling | + subscription file handling |
| **Legal review** | Free clinic / pro bono (ESTIMATE availability) for KRS 61.874(5), Daniel's Law, MN "substantial portion" | Same + TX SOS checkout terms review | Same + each paid agreement before signing |

**All figures are official list prices where VERIFIED, otherwise as labelled. Lu does every payment.**

---

## 14. Unresolved risks and decisions for Lu

| # | Risk or decision | Why it matters | Evidence | Options (RECOMMENDATION first) |
|---|---|---|---|---|
| 1 | **NY OPEN-NY terms bar access "by using an automated device, script, bot", and the licence is revocable** | TPC's NY import was a script paging the SODA API (`$order=:id`) [VERIFIED code]. NY can require TPC to "cease using or displaying its Content" by written notice [VERIFIED] | [OPEN-NY ToU](https://data.ny.gov/download/77gx-ii52/application/pdf) | Ask NY whether SODA API use is "authorized means"; until answered, no new scripted NY pulls and no NY display. Keep the held copy private. If NY says no: delete from display paths, keep the raw archive only as provenance (ask counsel) |
| 2 | **CT Business Master raw file contains business emails and owner-demographic flags** | The index doesn't keep them [VERIFIED: the CT mapping in `engine/stateindex.py` reads only accountnumber/id, name, business_type, status, date_registration, dissolution_date, state/country of formation, business_city, business_state, naics_code]. But `download()` saved the whole CSV under `bulk\states\ct\` [VERIFIED code] | n7gp metadata | Keep the raw file private and out of evidence packs; decide whether to strip those columns from the archived copy (keeping an SHA-256 of the original) |
| 3 | **KRS 61.874(5) "knowingly allows" commercial use** | A bulk export of KY-derived data that a broker resells could be argued as TPC "knowingly allowing" commercial use [SNIPPET mirror; ESTIMATE reading] | [KRS 61.870](https://apps.legislature.ky.gov/law/statutes/statute.aspx?id=54794); [KRS 61.874 mirror](https://codes.findlaw.com/ky/title-viii-offices-and-officers/ky-rev-st-sect-61-874/) | No KY bulk export; per-record display and evidence packs only; a "non-commercial reuse only" notice on KY-derived files; confirm with SOS and counsel. Also decide whether donations are compatible |
| 4 | **MN "substantial portion" clause** | Static per-company pages for every MN entity could add up to a substantial portion [VERIFIED clause; ESTIMATE reading] | [MN form](https://www.sos.mn.gov/media/5123/bulkrequestcorp_non-paying.pdf) | Display MN entities only when linked to an investigation or returned by a user search; no MN-wide export; ask SOS for a threshold |
| 5 | **Kansas K.S.A. 45-230 and exports** | Giving a list of names and addresses that someone uses to solicit could trigger up to $500 per violation [VERIFIED] | [K.S.A. 45-230](https://www.ksrevisor.gov/statutes/chapters/ch45/045_002_0030.html) | No KS name-and-address exports; addresses dropped anyway |
| 6 | **Daniel's Law, raw archives and evidence packs** | NJ liability without proof of fault after notice (SNIPPET); DE requires takedown within 72 hours (VERIFIED via 4th Cir. footnote). Evidence packs bundle archived originals that may show an officer's home address | [4th Cir. opinion](https://www.ca4.uscourts.gov/opinions/252121.P.pdf); [NJ Atlas v. We Inform](https://www.courtlistener.com/opinion/10945723/atlas-data-privacy-corp-v-we-inform-llc/) | Publish a privacy-takedown contact with a 72-hour target; a suppression list honoured in display, search, exports and evidence-pack originals (redact or withhold); log receipt dates; ask counsel about archived originals |
| 7 | **FL FEINs** | The FL corporate file includes an FEI number [VERIFIED]; it could be a strong matching key but may be sensitive for small entities (ESTIMATE) | [cor.html](https://dos.sunbiz.org/data-definitions/cor.html) | Don't store FEINs (simplest), *or* store hashed only as a private matching key, never displayed. Lu decides |
| 8 | **Should even a researcher-only same-name co-occurrence view exist?** | It helps spot shared management, but it invites reading co-listing as identity | Design notes C3 | Don't build it (RECOMMENDATION); revisit only with a lawyer and a concrete case need |
| 9 | **Should TPC incorporate as a nonprofit?** | NJ's direct-cost rule is for a "bona fide non-profit" (SNIPPET). KY and MN tiers hinge on "non-commercial" classification. A legal entity would also be the natural licence holder (MN asks individuals for an SSN [VERIFIED]) | NJ, KY, MN notes | Decide before signing any agreement in a personal name; a partner clinic or library could be the requester meanwhile |
| 10 | **TX `9cir-efmm` licence unread** | 3.55M rows already imported with no recorded licence basis [UNKNOWN] | baseline | Phase A browser check of data.texas.gov terms before any display |
| 11 | **CT residence addresses in principals and agents** | If ever loaded without the section 9 model, TPC would hold 1.7M residence addresses in queryable form [VERIFIED count] | ka36 metadata | Phase D only, after tests |
| 12 | **Florida quarterly overwrite and coverage conflict** | Missing a quarter loses history permanently [VERIFIED overwrite] | FL pages | Archive every file from the first pull |
| 13 | **NYLTA deadline conflict** | Dec 31 2026 (SNIPPET) vs Jan 1 2027 (survey); either way not public | NY DOS | Watch only |

---

## 15. Recommended next implementation milestone

### "registry-history-0": licence register + append-only snapshot, observation and event store

**Gate:**
- Phase A is complete for every dataset used.
- The first build uses only datasets that are **APPROVED** today: CO `4ykn-tg5h` and `casm-dbbj`, CT `n7gp-d28j` and `enwv-52we`.
- CT `ah3s-bes7` and the NY history datasets are added only after their terms questions (CT licence tag; NY automated access) are answered in writing.

No engine code, `ENGINE.md` or `tpc.sqlite` change is part of this milestone. It works in a new, separate store.

**Scope (RECOMMENDATION):**
1. **New `registry_history.sqlite`** with the tables in 8.2: `licence_register`, `registry_snapshot`, `registry_observation`, `registry_event`, `registry_conflict`.
2. **Licence register first.** One row per dataset with status and basis from section 4 and an archived terms copy (SHA-256). The importer refuses to run without an APPROVED or explicitly CONDITIONAL-cleared row.
3. **Dated snapshot folders** (`bulk\states\<st>\<dataset>\<YYYY-MM-DD>\`), so a new pull never reuses the old file.
4. **Importers:**
   - CO `casm-dbbj` → events (name change, merger, dissolution, reinstatement, conversion, withdrawal), with `receiveddate` as filed and `effectivedate` as effective
   - CT `enwv-52we` → name events
   - CO `4ykn-tg5h` and CT `n7gp-d28j` → observations
   - No person fields: CO agent names and CT emails/flags are not stored outside the raw archive.
5. **Derivations:** `entity_name_interval` and `entity_status_interval` for CO and CT, versioned.
6. **A CLI query:** `history <state> <number> [--on YYYY-MM-DD]` printing names and status in force, with all three dates and the basis rows.

**Acceptance tests:**
1. **Idempotence:** re-importing the same snapshot file adds 0 observations and 0 events.
2. **Append-only:** after importing a second, synthetic snapshot with one changed status, the first snapshot's observation still exists, and exactly one `snapshot_diff` event appears, bounded between the two snapshot dates and with low confidence.
3. **Three dates:** for a CO "Statement of Merger" row with different received and effective dates, the event stores both, and the CLI prints both plus the obtained date.
4. **Name history direction:** for sampled CO "Entity Name Change" rows, `comment` becomes the prior name and `name` the new name. A manual check of at least 20 rows against the CO search confirms the direction (the design notes asked for this check).
5. **Date hygiene:** the 0001-02-08 row is stored, flagged `implausible`, and never bounds an interval. Future effective dates are flagged `scheduled`.
6. **Corrections:** a synthetic correction event carries `supersedes_event_id`, and both rows remain.
7. **Conflict:** two observations with different formation dates for one entity and no event produce a `registry_conflict` row; the CLI shows both.
8. **Licence gate:** an import attempt for a dataset whose licence row is UNKNOWN (e.g. TX `9cir-efmm`) is refused with a clear message.
9. **Privacy:** a test scans every column of `registry_history.sqlite` for CT `business_email_address` values, survey flags and CO individual agents' street addresses. It finds none.
10. **No canonical change:** `tpc.sqlite` row counts and the audit hash are identical before and after.
11. **Coverage honesty:** asking for a CO entity's status on a date before its earliest event and before TPC's first snapshot returns "not established".
12. **Reconciliation:** the count of `casm-dbbj` observations equals the source's `count(*)` at download (21,854,616 on 2026-11-23, or that day's figure).

**Out of scope:** officers or principals (Phase D), any site display, NY/CT child datasets until cleared, any paid data.

---

## 16. Corrections to the survey found in this round

The survey itself is not edited. These are corrections and refinements for whoever next updates it.

| # | Survey said | This round found | Label |
|---|---|---|---|
| 1 | KY: "non-commercial users … pay no monthly fee" via the Subscriber Agreement; read the agreement first | The agreement (v4.4, Oct 2026) has **no $0 or non-commercial tier**; it lists only $2,000/month + $75/yr. The free tier rests only on the SOS web page. The agreement has no redistribution or retention clause | VERIFIED |
| 2 | MN: § 5.31 "Repealed, 2026"; whether that was the bulk-data section UNKNOWN | § 5.31 was the statewide voter-registration system statute; the repeal is unrelated to business data. The bulk sale rests on Minn. Stat. § 13.03 subd. 3 | VERIFIED |
| 3 | WV's copycat Daniel's Law "reportedly enjoined" | Held **facially unconstitutional** by the Fourth Circuit, *Jackson v. Thomson Reuters America Corp.*, decided Oct 27 2026 | VERIFIED |
| 4 | (Implicit) TX status codes in TPC's index are SOS codes | The letter codes (A, R, F, Y, C) come from the Comptroller file's `sos_status_code` column. The SOS JSON spec uses integer `masterStatusId` 1–24; letter codes don't appear in it | VERIFIED |
| 5 | CO: "Paid PDFs (Business Master File, Weekly Reporting) not read" | Business Master File: $3,000/yr monthly or $12,000/yr weekly; excludes owners, officers, directors; the same data is free on the portal | VERIFIED |
| 6 | OR: "No licence stated" | `tckn-sxa6` has no tag, but ORS 276A.368(3) makes all portal data public domain for copyright | VERIFIED (statute read on a secondary host) |
| 7 | NY: Name Status History "ID not captured" | `ekwr-p59j` (7,548,093 rows) | VERIFIED |
| 8 | OR: a monthly "New Businesses Registered Last Month" dataset (no ID) | `esjy-u4fc`, tagged "Public Domain U.S. Government" | VERIFIED |
| 9 | NY, CT licences "not stated or not re-checked" | NY: no licence field; OPEN-NY Terms of Use (revocable; automated-access clause). CT: master, principals and name history Public Domain; agents and filing history untagged | VERIFIED |
| 10 | FL: Data Usage Guide not read | Read: fixed-width, "as-is", no terms or licence. The active-vs-all quarterly conflict persists | VERIFIED |
| 11 | NC: "$2,000 per fiscal year + $750 setup (2024 manual)" | Confirmed on the current fee page | VERIFIED |
| 12 | WV monthly updates $1,750 | The form says $1,750/mo; the statute (§ 11-12C-3) says $1,000/mo; the resale contract cites $21,000/yr from 2012. Conflict | VERIFIED form / SNIPPET statute |
| 13 | ME price UNKNOWN | $600/month full; $1,200 with inactive (official page via snippet; a third party says $1,000) | SNIPPET |
| 14 | TN: wizard exists, cost UNKNOWN | Snippet price $1,000 + $50 per update; a vendor says TNBEAR was replaced by TNCaB on Feb 18 2025, so the product may be gone | SNIPPET |
| 15 | CT cadence conflict (nightly vs monthly) | Daily updates; Filing History fully replaced on the 1st of each month | VERIFIED |
| 16 | NJ: direct cost "e.g. for non-profit use" | Only for a **bona fide non-profit's one-time, non-recurring** mission use | SNIPPET |
| 17 | NYLTA pre-2026 filers due Jan 1 2027 | Another source says Dec 31 2026; conflict unresolved | SNIPPET |
| 18 | DC inactive inclusion UNKNOWN | The layer holds 507,473 features incl. Revoked 313,102 and Dissolved 32,722 (aggregate query). Another note couldn't load the about page | VERIFIED (one note) / conflict shown |

---

*End of plan. Nothing above has been acquired, signed, sent or implemented.*
