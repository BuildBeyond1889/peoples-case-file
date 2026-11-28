# US state business registry survey (50 states + DC and territories)

*US state business registry survey for The People's Case (TPC). Research date: November 28, 2026.*

**Bottom line:** no single free source covers every US state. TPC can still build a strong national registry layer, mostly for free, by splitting the states into five routes. **Nine states give their full register away free**, and two of them (Kentucky and Minnesota) do it only for non-commercial users who sign up: CO, CT, NY, FL, IA (active only), OR (active only), MN, KY and probably VT. **Eight more are mixed**, with partial free files, statutory open-data promises or bulk downloads whose price isn't confirmed: OH, IL, VA, WA, CA, TX, MS, TN. **Twenty-one sell bulk files.** Prices run from $40 (Wisconsin) and $125 (Nevada) up to $12,000 (West Virginia, South Carolina). **Twelve are search-only**, including Delaware, Michigan, Massachusetts, Maryland and Louisiana. The single biggest win for TPC is Kentucky. The official Bulk Data Service says "non-commercial users, such as researchers, pay no monthly fee", and it carries monthly company and officer files plus daily changes ([KY SOS](https://www.sos.ky.gov/bus/Pages/Bulk-Data-Service.aspx)). The $2,000/month figure that OpenCorporates cites is the commercial rate. The biggest holes sit where TPC's priorities are: **West Virginia** (rich file, $12,000), **Michigan** (no bulk at all, so Flint has to work entity by entity) and **Delaware** (bans data mining and collects no officers). Beneficial-ownership data won't fill the gaps. FinCEN's August 2026 final rule exempts US companies, and both the federal and New York ownership databases are confidential ([FinCEN](https://www.fincen.gov/boi)). The rest of this report gives the state-by-state evidence, the routes, the legal limits and a ranked to-do list. Lu does every account, signature and payment himself; this report only recommends.

**Evidence labels used throughout:** **VERIFIED** = an official page or document was read. **SNIPPET** = a search-engine summary of an official page that couldn't be fetched. **ESTIMATE** = inference or a third-party source. **UNKNOWN** = not found. Vendor sites (OpenCorporates, globaldatabase, Topograph, Apify, Cobalt, Kyckr) are never treated as equal to the official registry.

**Free access is not permission.** "Free" in this survey describes price only. It does not mean TPC has the right to download, store, republish or redistribute a state's data. Each source's licence, terms of use or subscriber agreement decides that, and many of them haven't been read yet: the KY and MN agreements, and the NY, OR and CT licences, are among them (see "Needs a human check"). Nothing here should be loaded or published until those terms have been read and allow it.

---

## What this changes for TPC's existing index right now

TPC's `states_index.sqlite` already loads five free sources. For four of them the survey found better or extra official data that costs nothing.

| State | What TPC loads today | What the survey found | Action |
|---|---|---|---|
| CO | `4ykn-tg5h` entities (public domain, daily, since 1864) | **`casm-dbbj` transaction history**, about 21.85M rows (entityid, transactionid, historydes, comment, received/effective dates, name), public domain, daily. Also `u7sb-g482` tradenames and `d3m2-b6we` trademarks ([CO metadata](https://data.colorado.gov/api/views/casm-dbbj.json), VERIFIED) | Add `casm-dbbj` to get dated status changes and name history; add tradenames |
| NY | `n9v6-gdp6`, active only | **`63wc-4exh` All Filings, `3gg2-jgnp` Entity Status History**, a Name Status History dataset (ID not captured) and **`dnbf-xifz` merger constituents** ([data.gov](https://catalog.data.gov/dataset/corporations-and-other-entities-all-filings-entity-status-history), SNIPPET) | Rebuild inactive and dissolved NY entities from status history. This fixes the "active only" gap |
| OR | `tckn-sxa6`, active only | No official inactive dataset. Inactive records come by Special Search Request; very old ones from the "Old Stock Entity" archive. There's also a monthly "New Businesses Registered Last Month" dataset ([OR SOS](https://sos.oregon.gov/business/public-Information-data), VERIFIED) | Archive each weekly pull and diff them to see entities drop out; add the new-business dataset |
| CT | `n7gp-d28j` master | Four child datasets that join on the account key: **`qh2m-n44y` Agents, `ka36-64k6` Principals, `ah3s-bes7` Filing History, `enwv-52we` Name History**. The SOTS page says nightly ([CT SOTS](https://portal.ct.gov/sots/business-services/bulk-data-and-images), VERIFIED) | Add Filing History and Name History now. Add Principals only after the officer-handling design change (see section 8) |
| TX | Comptroller `9cir-efmm`, active franchise-tax permit holders. This is **not** the SOS registry | Comptroller **FTOOB.zip** (inactive franchise taxpayers), **FTOFFDIR.zip** (officers and directors), FTACT.zip and weekly new-taxpayer files, all behind a free data-secure account; price not stated ([TX Comptroller](https://comptroller.texas.gov/data/openrec/requests/taxfiles.php), VERIFIED). SOS **Master Unload** costs $1,350 for the entire database in JSON ([TX SOS](https://www.sos.state.tx.us/corp/bulk-order.shtml), VERIFIED) | Lu opens a Comptroller account and adds FTOOB, which gives inactive coverage. Buy an SOS Master later for SOS file numbers and non-taxable entities |
| KY | Per-company SOS web lookups | The free non-commercial Bulk Data Service could replace the lookups entirely | Lu registers on Kentucky.gov as non-commercial and reads the Subscriber Agreement first |

---

## 1. The 50-state comparison matrix

Prices are the official figures unless marked. "Free bulk" means a whole-register file at no charge. "Search-only" means the only official access is one record at a time.

| State | Official registry (source) | Free bulk | API | Search-only? | Paid bulk & price | Historical / dissolved | Key fields (officers?) | Format / update | Restrictions | Automation / commercial suitability | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AL | SOS Business Entities ([downloads](https://www.sos.alabama.gov/business-entities/business-downloads)) | No; the page has PDF forms only | No | Yes | None found | In search; depth UNKNOWN | Search record only | HTML | UNKNOWN | Poor | VERIFIED (absence) |
| AK | DCCED Div. of Corporations ([site](https://www.commerce.alaska.gov/web/cbpl/Corporations)) | None found | No | Yes, with free PDFs | None found | Pre-2004 documents may be on microfilm | Filed docs; officers UNKNOWN | HTML/PDF | Site returned 403 to bots | Poor | SNIPPET |
| AZ | ACC Corporations, Arizona Business Center, live Jan 12 2026 ([records](https://azcc.gov/public-records-request)) | No | No | Yes, plus a discretionary "Database Extraction Request" | Labor $25/hr ($30 commercial); "may be denied" | Legacy archive modernized 2023 | Agent and principals in search (ESTIMATE) | HTML | Commercial-use statement required; user ID verification from Jul 20 2026 | Poor | VERIFIED fees / SNIPPET |
| AR | SOS via Tyler Arkansas ([bulk](https://portal.arkansas.gov/service/ar-corp-bulk-data-download/)) | No | No | No | Full DB via Tyler subscriber FTP, price not shown; list builder about $20 per 200 records | Status filter, so inactive records are selectable | All entity types | CSV/XML | Subscriber account | Medium | VERIFIED + SNIPPET |
| CA | SOS bizfileOnline ([info requests](https://www.sos.ca.gov/business-programs/business-entities/information-requests)) | No | Key-gated portal at calicodev.sos.ca.gov; quotas UNKNOWN | Effectively | "Master Unload" $100 data / $800 images / $900 both per a vendor citing a **UCC** fee schedule, so possibly not entity data. UNVERIFIED | Active, suspended, dissolved and forfeited in search | Officers, directors, members and managers in search; **no GPs or LLPs** | JSON API (per entity), HTML | API terms behind sign-in | Medium, for lookups only | VERIFIED portal / ESTIMATE price |
| CO | CDOS, data.colorado.gov ([marketplace](https://coloradosos.gov/pubs/info_center/COinfoMarket.html)) | **Yes**: `4ykn-tg5h`, `casm-dbbj`, `u7sb-g482` | SODA | No | Paid PDFs (Business Master File, Weekly Reporting) not read | Since 1864, all statuses | Agent, addresses, status, type, formation date; **no officers** | CSV/JSON, daily | Public domain | Excellent | VERIFIED |
| CT | SOTS ([bulk page](https://portal.ct.gov/sots/business-services/bulk-data-and-images)) | **Yes**: master plus agents, principals, filings, name history | SODA | No | Business data free; UCC images $1,000/yr | All statuses (ESTIMATE); depth UNKNOWN | **Principals** (officers, managers) with addresses | CSV/JSON; nightly per SOTS (data.gov metadata says monthly *and* daily) | Licence not re-checked | Excellent | VERIFIED |
| DE | Division of Corporations ICIS ([search](https://icis.corp.delaware.gov/ecorp/entitysearch/NameSearch.aspx)) | No | No | Yes | Per entity only: $10 status, $20 detail (third party) | Paid per entity | Name, file no., formation date, agent; **no officers** | HTML | "Strictly prohibits mining data"; automated tools risk suspension | None for bulk | VERIFIED |
| FL | Division of Corporations, Sunbiz ([downloads](https://dos.fl.gov/sunbiz/other-services/data-downloads/)) | **Yes**: daily plus quarterly full files by public SFTP or browser | No (SFTP works as a feed) | No | Free | **Conflict**: landing page says "all active data", Quarterly page says "all data on record"; the layout has an A/I status field | **Up to 6 officers** with addresses, agent, FEIN, annual-report years | Fixed 1440-char ASCII; daily and quarterly | "As is"; Data Usage Guide not read | Excellent | VERIFIED |
| GA | SOS via GTA ([bulk](https://georgia.gov/bulk-corporations-data)) | No | No | No | **$1,000 one-time**; or $100 + $500/mo FTP | UNKNOWN | UNKNOWN (officers likely) | Tab-delimited text | Signed agreement + W-9; non-refundable | Good value | VERIFIED |
| HI | DCCA BREG, new portal Jul 6 2026 ([FAQ](https://www.cca.hawaii.gov/?p=14749)) | No (Honolulu dataset is stale) | No | Yes | Legacy custom list builder (URL now 404); price UNKNOWN | In search (ESTIMATE) | About 90k active entities | HTML | UNKNOWN | Poor | SNIPPET |
| ID | SOS, SOSBiz ([records](https://sos.idaho.gov/public-records-requests/)) | No | No | Yes | $30 master-list registration covers UCC and liens only | UNKNOWN | Search detail | HTML | UNKNOWN | Poor | SNIPPET |
| IL | SOS Business Services ([805 ILCS 180/50-5](https://ilga.gov/legislation/ilcs/documents/080501800K50-5.htm)) | **Required by statute** (monthly LLC lists under an open licence; corporation compilation), but no file located | No | No | Monthly new-corp list $180/yr; daily list $318/yr; master lists and LLC access by negotiation | UNKNOWN | File no., origin state, dates, name, agent | UNKNOWN | Open licence per statute | Medium if the file is found | VERIFIED statute / SNIPPET rules |
| IN | SOS INBiz ([fee analysis](https://www.in.gov/sos/business/files/Regulatory-Analysis-Business-Entity-Bulk-Data-Fees-LSA-25-155-OMB-2025-01R.pdf)) | No | No | No | **$8,000** one-time; $9,500 with monthly updates; $500/mo updates; $35 monthly new list | "All businesses that have been registered" | Layout UNKNOWN | USB drive; monthly diffs | INBiz account | Unaffordable | VERIFIED |
| IA | SOS, Iowa data portal dataset 554 ([data.gov](https://catalog.data.gov/dataset/active-iowa-business-entities)) | **Yes, active only** | CSV/JSON endpoints | No | UNKNOWN | None | Agent, principal office; no officers | CSV/JSON; modified Nov 8 2026 | **CC BY 4.0** | Good (active) | VERIFIED |
| KS | SOS ([RAR form](https://kssos.org/forms/Elections/RAR.pdf)) | No | No | No | Active lists $150 per type, $200 all for-profit; custom $50/hr + $100; full DB by quote from INK | **Active only** | ID, type, status, name, mailing address, formation date, agent; no officers | List file | **K.S.A. 45-230** certification | Medium | VERIFIED |
| KY | SOS Bulk Data Service ([page](https://www.sos.ky.gov/bus/Pages/Bulk-Data-Service.aspx)) | **Yes, non-commercial subscribers pay no monthly fee** | No | No | Commercial $2,000/mo | Not stated; profiles show inactive firms | All Companies, All Initial Officers, All Officers; daily changes | TSV; monthly full, weekly, daily | Subscriber Agreement (not seen) through Kentucky.gov | Excellent if terms allow | VERIFIED |
| LA | SOS Commercial Division, geauxBIZ ([search](https://www.sos.la.gov/BusinessServices/SearchForLouisianaBusinessFilings/Pages/default.aspx?PF=1)) | No | Paid Commercial API, $500/yr (per entity) | Yes | No bulk found | In search | Search detail | API/HTML | API terms UNKNOWN | Poor | SNIPPET |
| ME | SOS Corporations ([bulk page](https://www.maine.gov/sos/corporations-commissions/bulk-data)) | UNKNOWN | No | No | Bulk program exists; price UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | Site returned 403 to bots | UNKNOWN | SNIPPET (page titles) |
| MD | SDAT ([businesses](https://dat.maryland.gov/businesses/Pages/default.aspx)) | No; open data has an aggregate count only (`ftgf-3uby`) | No | Yes | None found | Forfeiture lists (not opened) | Search | HTML | UNKNOWN | Poor | VERIFIED + SNIPPET |
| MA | Sec. of Commonwealth, CorpWeb ([email service](https://corp.sec.state.ma.us/CorpWeb/EmailService/NewUser.aspx)) | No; the DOR "Corporations Book" is a tax list without LLCs | No | Yes | None found | In search | Officers and directors in search (ESTIMATE) | HTML | UNKNOWN | Poor | SNIPPET |
| MI | LARA, MiBusiness Registry since Jun 23 2025 ([new system](https://www.michigan.gov/lara/bureau-list/cscl/corps/mibrp/new-system)) | No | Legacy SearchApi status UNKNOWN | Yes; free document images; filing-alert emails | None found | Not-in-good-standing entities are searchable | Images, annual reports | HTML/PDF | Returned 403 to bots | Bulk poor, per-entity good | SNIPPET |
| MN | SOS Business Services ([guide](https://sos.mn.gov/media/d3skshdo/business-bulk-order-implementation-guide-and-record-layout.pdf)) | **Yes for news media, journalists, researchers and non-commercial users**, on request | No | No | Commercial fee unlisted; $30 active-business list | **Active and inactive, full filing history** | Agent, organizer, incorporator, President, Manager, CEO; current addresses only | CSV zip over 2.5 GB; monthly file, bought one-time | MBLS account; republication terms not read; Minn. Stat. § 5.31 repealed in 2026 | Excellent | VERIFIED |
| MS | SOS Business Services ([reports](https://corp.sos.ms.gov/corpreporting/Corp/BusinessSearch3)) | Partial: free filtered Excel export | No | Mostly | None found | Status filter (vendor claim) | Entity headers; no officers | Excel | Returned 403 to bots; row caps UNKNOWN | Medium-poor | SNIPPET |
| MO | SOS Corporations ([about](https://www.sos.mo.gov/business/corporations/about.asp)) | No | No | Yes | None; officer lists by paid written request | Previous names available | Agent, formation date, status; officers for a fee | HTML | UNKNOWN | Poor | VERIFIED |
| MT | SOS Business Services ([MCA 2-15-403](https://mca.legmt.gov/bills/mca/title_0020/chapter_0150/part_0040/section_0030/0020-0150-0040-0030.html)) | No | No | No | SIMS Corporate Records Data File; reportedly 2 cents per record (ARM 44.5.121) | UNKNOWN | Tech spec exists | CSV zips | Site returned 403 to bots | Good if the quote is low | VERIFIED statute / SNIPPET price |
| NE | SOS on Nebraska.gov ([§ 33-101](https://nebraskalegislature.gov/laws/statutes.php?statute=33-101)) | No | No | No | Batch $15 per 1,000; full DB $300/wk, $800 or $1,000/mo; images $800/mo | Likely (ESTIMATE) | UNKNOWN | Weekly or monthly | Batch agreement, reported 6-month minimum; new SOS system due end of 2026 | Medium; wait | VERIFIED statute |
| NV | SOS Commercial Recordings ([pricing guide](https://nvsosuat.nv.gov/SOSServices/AnonymousAccess/PricingGuide.aspx)) | No | No | No | **Full dump $125**; $500/mo unlimited; custom $25 + $0.0005 per record, capped at $125 | UNKNOWN | **Separate officers table** joined on CorporationID | Download link valid 7 days | Account required; ORION portal migration under way | Excellent value | SNIPPET |
| NH | SOS Corporation Division ([FAQs](https://www.sos.nh.gov/corporations-0/business-faqs)) | No | No | No | "Purchase Business Data" service; price UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | SNIPPET |
| NJ | DORES ([N.J.A.C. 17:34-4.1](https://regulations.justia.com/states/new-jersey/title-17/chapter-34/subchapter-4/section-17-34-4-1/)) | No | No | The free search is thin | Regulated bulk; **may be granted at direct cost of reproduction**, e.g. for non-profit use; a vendor claims $0.0185 per record | UNKNOWN | Free search: name, ID, city, type, date; vendor says no officers in bulk | UNKNOWN | Fees set by regulation | Medium if direct cost is granted | SNIPPET |
| NM | SOS Business Services ([IPRA](https://www.sos.nm.gov/legislation-and-lobbying/legal-resources/ipra-request-information/)) | No | No | Yes | No entity bulk found (UCC bulk exists) | UNKNOWN | Thin; anonymous LLCs | HTML | IPRA doesn't require creating records | Poor | VERIFIED |
| NY | DOS Corporations, data.ny.gov ([catalog](https://catalog.data.gov/dataset/active-corporations-beginning-1800)) | **Yes**: active snapshot plus filings, status history, name history and mergers | SODA | No | Aggregate sales under 19 NYCRR Part 155; fees UNKNOWN | Since 1800; inactive rebuilt from status history | Process address, agent, CEO for corporations; **no LLC members** | CSV/JSON; monthly snapshot | Licence not named on catalog | Excellent | VERIFIED + SNIPPET |
| NC | SOS Business Registration ([about the data](https://www.sosnc.gov/online_services/data_subscriptions/about_the_data)) | No; the free reports aren't the full register | No | No | **$2,000 per fiscal year + $750 setup** (2024 manual) | Status field; all statuses (ESTIMATE) | **Officers, partners, directors**; filings; stock | Weekly CSV by FTP | Contract terms; scripted searches not permitted | Best paid value | VERIFIED + SNIPPET |
| ND | SOS FirstStop ([data lists](https://www.sos.nd.gov/services/data-list-requests)) | No | No | No | Active list $40 per type; new records $40 per type per month; **all records (active + inactive) $1,440/mo** | Yes, in the all-records tier | Sample files published | Excel by secure transfer; monthly | Ordering by phone or email since payment was retired Nov 17 2026 | Good | VERIFIED |
| OH | SOS Business Services ([reports](https://www.ohiosos.gov/businesses/business-reports/)) | Partial: free monthly reports (new entities, foreign licences, domestic corporations) | No | No | None found | UNKNOWN | **No officers; Ohio doesn't collect them** | Monthly, second Saturday | Returned 403 to bots | Medium | SNIPPET |
| OK | SOS ([bulk orders](https://oklahoma.gov/sos/businesses/business-services/bulk-orders.html)) | No | No | No | **Master $500**; weekly $150; custom $1 per 40 records | "Complete database" | 19 tables; contents UNKNOWN | Tilde-delimited, about 600 MB; monthly and weekly | Licence UNKNOWN | Good | VERIFIED |
| OR | SOS Corporation Division ([`tckn-sxa6`](https://data.oregon.gov/api/views/tckn-sxa6)) | **Yes, active only** | SODA | No | Special search forms for inactive records | Inactive by request; Old Stock archive | Agent, authorized rep, addresses; one row per associated name | CSV/JSON; weekly (Nov 24 2026) | No licence stated | Good (active) | VERIFIED |
| PA | DOS Bureau of Corporations ([record searches](https://www.pa.gov/agencies/dos/programs/business/information-services/record-searches.html)) | Unverified third-party claim of a data.pa.gov set | No | No | "Bulk data and bulk images" offered; price UNKNOWN; $15 per entity history printout | Annual reports required from 2025 | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | SNIPPET |
| RI | Dept. of State ([data subscription](https://sos.ri.gov/divisions/business-services/business-data-hub/data-subscription)) | Partial: free weekly new-entity export | No | No | **One-time $250 active + $50 inactive**; daily feed $3,000/$3,600 a year + setup | Inactive file available | Layout from 2007 | TXT by SFTP; weekly tab-delimited | Data/Image Subscription Agreement | Good value | SNIPPET |
| SC | SOS via Tyler/SCI ([DGS page](https://scdgs.sc.gov/service/secretary-state-bulk-data-images-and-notary-registration)) | No | No | No | **$12,000/yr**; $20,000 with UCC; monthly new filings $3,850/yr (2023 agreement) | UNKNOWN | UNKNOWN; officers likely sparse (ESTIMATE) | Monthly, on the 5th | Subscriber agreement with original signatures | Unaffordable | VERIFIED + SNIPPET |
| SD | SOS ([downloads](https://sdsos.gov/business-services/databasedownloads.aspx)) | No | No | No | **$1,500 setup including the full DB**; updates about $750/mo or $250/wk (price mapping ESTIMATE) | Likely | UNKNOWN | Zip on password-protected site; weekly or monthly | Non-assignable; must comply with law | Good | VERIFIED + ESTIMATE |
| TN | SOS TNBEAR ([wizard](https://tnbear.tn.gov/ECommerce/DBDownloadWizard.aspx)) | A download wizard exists; cost UNKNOWN | No | No | UNKNOWN | UNKNOWN | Entity, mailing address, assumed names, agent, annual-report history | Zip of 4 TSV tables | Site blocks bots | Good if cheap | SNIPPET (contradicts a vendor's "no bulk") |
| TX | SOS ([bulk order](https://www.sos.state.tx.us/corp/bulk-order.shtml)) + Comptroller ([tax files](https://comptroller.texas.gov/data/openrec/requests/taxfiles.php)) | Comptroller FTACT/FTOOB/FTOFFDIR with a free account (price not stated); `9cir-efmm` open | No | No | **SOS Master Unload $1,350** (a vendor says over $1,700); daily $60; weekly $20 | SOS master = entire DB; FTOOB = inactive taxpayers | FTOFFDIR officers and directors; SOS JSON fields UNKNOWN | JSON (SOS); zips (Comptroller); monthly | SOSPortal and data-secure accounts | Good | VERIFIED |
| UT | Div. of Corporations ([data request](https://secure.utah.gov/datarequest/businesses/index.html)) | No | No | No | **Full list $0.01 per record**, current to the prior Tuesday; custom $5 for 200, then $0.05 each | All / Active / Expired / Inactive | **Officers, principals, partners, agents** | Format UNKNOWN; weekly | utah.gov subscriber account; terms UNKNOWN | Good | VERIFIED |
| VT | SOS bizfilings ([2025 testimony](https://legislature.vermont.gov/Documents/2026/Workgroups/House%20Energy%20and%20Digital/Data/W~Lauren%20Hibbert~Transparency%20and%20Accessibility%20of%20SOS%20Data~4-29-2025.pdf)) | **Likely**: weekly "Bulk Database Download" | No | No | UNKNOWN | UNKNOWN | Officers where filed (secondary source) | Weekly | UNKNOWN | Good if confirmed | SNIPPET |
| VA | SCC Clerk's Office, CIS ([DataSales](https://cis.scc.virginia.gov/DataSales/DownloadBEDataSalesFile)) | **Possibly**: a single ZIP behind a cookie-consent page | No | No | A legacy page shows a $1,000/mo licence (a 2014 blog reported $150/mo) | Name history and merger tables (seen in the derived copy) | **Officers and directors**, amendments, name history | ZIP; weekly | Licence agreement (agree.pdf not read) | Good if free | SNIPPET + ESTIMATE |
| WA | SOS Corporations & Charities, CCFS ([data.gov stub](https://catalog.data.gov/dataset/corporations-search-washington-state)) | **Discontinued**; the old extract URL returns 404 | No | Search plus CSV export of results | None found | Status filter; State Archives | Agents and "governors" | CSV export per search | Export caps UNKNOWN | Medium | VERIFIED |
| WV | SOS Business & Licensing ([request form](https://sos.wv.gov/sites/default/files/2026-04/BED_RequestForm.pdf)) | No | No | No | **$12,000 full DB**; $1,750/mo updates. OpenCorporates also cites a list service at a $25 minimum + $0.05 per record | Termination dates, dissolutions, mergers, name changes | **All officers on file** with addresses; amendments, annual reports, DBAs, subsidiaries | 9 tilde-delimited files (2009 spec); daily, weekly, monthly | Resale contract bars resale in bulk format | Rich but unaffordable | VERIFIED |
| WI | DFI Corporations Bureau ([CORP51](https://dfi.wi.gov:443/Documents/BusinessServices/BusinessEntities/Forms/CORP51.pdf)) | No | No | No | **$40 per full file** (one-time, weekly or monthly); new formations $5 | Current status (likely all statuses) | Name, agent, type, date, status, annual-report indicator; **no officers** | TXT by ShareFile | Mailed check | Best cheap buy | VERIFIED |
| WY | SOS Business Division ([form](https://sos.wyo.gov/Forms/Business/General/WYSOS-BusinessDatabaseDownload.pdf)) | No | No | No | **$850 for a single month** (max two a year); $5,100 for 6 months; $10,200/yr | Likely | Filing, party and annual-report info; no members | Monthly zip by Google Drive link, valid 7 days | Link can't be shared; max 2 subscribers; no misleading use | Good as a snapshot | VERIFIED |

---

## 2. Nine free, twenty-one paid, twelve search-only: the classification

The line between "free bulk" and "paid bulk" turns out to depend less on price than on **who you are**. Kentucky and Minnesota are free only for non-commercial users. Florida, Colorado, Connecticut, New York, Iowa and Oregon charge no one. That is a statement about price, not about what reuse their licences allow. TPC appears to fit the conditional tier, since it is free and public-interest, but that is not confirmed: only the actual agreement text settles whether republishing on a public website counts as non-commercial.

| Class | Count | States |
|---|---|---|
| **Free bulk + free API** (open data portals) | 5 | CO, CT, NY, IA (active only), OR (active only) |
| **Free bulk, no API** | 1 (+1 likely) | FL (SFTP); VT likely (unverified) |
| **Free bulk, conditional (non-commercial sign-up)** | 2 | KY, MN |
| **Paid bulk** | 21 | ME, NH, RI, NJ, PA, IN, WI, WV, NC, SC, GA, AR, OK, KS, NE, SD, ND, MT, WY, UT, NV |
| **Search-only** | 12 | MA, MI, DE, MD, AL, LA (plus a paid per-entity API), MO, AZ, NM, ID, AK, HI |
| **Other / mixed** | 8 | OH (free partial monthly reports), IL (statutory open-data duty, file not found, plus paid lists), VA (official ZIP of unclear price), WA (search with CSV export), CA (key-gated lookup API), TX (free Comptroller files + paid SOS master), MS (free filtered Excel export), TN (download exists, price unknown) |

Two caveats matter. First, five "paid" states (ME, NH, PA, NJ, MT) are classified from page titles, regulations or snippets, not from price lists that were read. Second, two "free" states are thinner than they look: Iowa and Oregon publish **active entities only**, so dissolved companies vanish from the feed unless TPC archives every pull.

---

## 3. The strongest official source for each state

| State | Strongest official source |
|---|---|
| AL | SOS Government Records / entity search (no data files) |
| AK | DCCED Corporations entity search with free document PDFs |
| AZ | Arizona Business Center search; ACC Database Extraction Request |
| AR | Tyler Arkansas "AR Corp Bulk Data Download" (CSV/XML) |
| CA | bizfileOnline, plus the calicodev.sos.ca.gov API for lookups |
| CO | data.colorado.gov `4ykn-tg5h` + `casm-dbbj` + `u7sb-g482` |
| CT | data.ct.gov `n7gp-d28j`, `qh2m-n44y`, `ka36-64k6`, `ah3s-bes7`, `enwv-52we` |
| DE | ICIS entity search (no bulk exists) |
| FL | Sunbiz daily and quarterly corporate data files (SFTP) |
| GA | GTA Bulk Corporations Data ($1,000 one-time) |
| HI | New BREG portal (Jul 2026); legacy Business Entity List Builder |
| ID | SOSBiz search |
| IL | Statutory open-data LLC and corporation lists (805 ILCS 180/50-5, 5/1.25), if located; else 14 IAC 150 master lists |
| IN | INBiz Bulk Data Services full file |
| IA | Iowa data portal dataset 554, "Active Iowa Business Entities" |
| KS | SOS Records Access Request active-entity lists; INK for the full DB |
| KY | SOS Bulk Data Service (All Companies, All Officers, daily changes) |
| LA | Commercial Database search; Commercial API ($500/yr) |
| ME | SOS Corporations bulk-data program (details unread) |
| MD | SDAT Maryland Business Express search |
| MA | CorpWeb search |
| MI | MiBusiness Registry entity search with free document images |
| MN | MBLS Business Bulk Data (free non-commercial tier) |
| MS | Business Reports filtered Excel export |
| MO | bsd.sos.mo.gov Business Search |
| MT | SIMS Corporate Records Data File |
| NE | Whole-database subscription under Neb. Rev. Stat. 33-101 |
| NV | SOS Bulk Data Download, full Corporations dump with officers table |
| NH | "Purchase Business Data" service |
| NJ | DORES bulk records under N.J.A.C. 17:34-4 |
| NM | Enterprise Business Services portal |
| NY | data.ny.gov `n9v6-gdp6` + `63wc-4exh` + `3gg2-jgnp` + `dnbf-xifz` + name history |
| NC | Data Subscription Services, Business Registration master files |
| ND | All Business and Trademark Records subscription |
| OH | Free monthly business report downloads |
| OK | SOS Master Download ($500, 19 tables) |
| OR | data.oregon.gov `tckn-sxa6` |
| PA | Bureau of Corporations bulk data |
| RI | Data Subscription one-time active + inactive files; free weekly export |
| SC | Tyler/SCI corporation bulk data |
| SD | Business Filings Database subscription |
| TN | TNBEAR "Download Business Entity Database" |
| TX | SOS Master Unload (registry of record); Comptroller FTACT/FTOOB/FTOFFDIR (free, taxable entities) |
| UT | utah.gov Data Request: Businesses (full list) |
| VT | bizfilings "Bulk Database Download" |
| VA | CIS DataSales business-entity ZIP |
| WA | CCFS Advanced Search with CSV export |
| WV | Bulk Data Service, Business Organizations database |
| WI | DFI Form CORP51 full corporate database |
| WY | Business Database Download subscription |

---

## 4. Coverage and data quality by state

**Grades.** **A** = full register including inactive entities, with officer-level or history fields. **B** = full or near-full register but missing officers, history or affordability. **C** = partial (active only, new filings only, or a thin subset). **D** = per-entity access only. **E** = not enough known to grade. "Free coverage" is the share of the register TPC could get as structured data at zero cost today (ESTIMATE).

| State | Grade | Free coverage | Officers in bulk | Inactive in bulk | Quality notes |
|---|---|---|---|---|---|
| AL | D | ~0% | No | No | Search only |
| AK | D | ~0% | No | No | Free PDFs; pre-2004 on microfilm; Alaska Native (ANCSA) corporations included |
| AZ | D | ~0% unless request granted | No | No | Rich search; new portal; anti-fraud ID checks |
| AR | B (paid) | ~0% | UNKNOWN | Selectable | About 200,000 active entities (SNIPPET) |
| CA | D | ~0% | No | No | Large registry (vendor estimates about 2.5M); GPs and LLPs excluded online |
| CO | A− | ~100% of entities | **No** | Yes | 1.33M rows at first publish; history about 21.85M rows; a dataset warning says recent transformation changes may alter data |
| CT | A | ~100% | Yes (principals) | Yes (ESTIMATE) | Nightly; cadence metadata conflicts |
| DE | D/E | ~0% | Not collected | No | Status costs money; no ownership anywhere |
| FL | A− | ~100% active, inactive unclear | Up to 6 | Unclear | State overwrites the quarterly file, so archive every copy; officer data may lag sunbiz.org |
| GA | B (paid) | ~0% | Likely | UNKNOWN | "No duplicate records" stated |
| HI | D | ~0% | No | No | About 90k active; portal changed Jul 2026 |
| ID | D | ~0% | No | No | Statistics page stale (2015) |
| IL | E | Unknown | Possibly (LLC managers) | UNKNOWN | Statute promises monthly open lists; OpenCorporates said IL opened in 2022 |
| IN | B (paid) | ~0% | Probably (governing persons) | Yes | $8,000 puts it out of reach |
| IA | C | Active only | No | No | CC BY 4.0; history only if TPC archives snapshots |
| KS | C | ~0% | No | No (active lists) | Full DB price unpublished |
| KY | A | ~100% if non-commercial | Yes | Probably | Monthly, weekly, daily; a vendor's "officers refreshed yearly" claim conflicts with the official daily officer files |
| LA | D | ~0% | No | No | Petrochemical-priority state with the weakest access |
| ME | E | Unknown | UNKNOWN | UNKNOWN | Blocked to bots |
| MD | D | ~0% | No | No | Forfeiture lists may help |
| MA | D | ~0% | No | No | Corporations Book excludes LLCs |
| MI | D | ~0% | No | No | LARA's two aggregate counts conflict (153,517 vs 125,072 profit corporations in good standing) |
| MN | A | ~100% (after request) | Yes, by role | Yes | Current addresses only; name history only inferable |
| MS | C/D | Headers via export | No | Filterable | Row caps unknown |
| MO | D | ~0% | Paid written request | No | Previous names available |
| MT | B (paid) | ~0% | UNKNOWN | UNKNOWN | Cheap per record if the rule figure holds |
| NE | B (paid) | ~0% | UNKNOWN | Likely | System changes end of 2026 |
| NV | B+ (paid) | ~0% | Yes, separate table | UNKNOWN | Shell-heavy haven; $125 makes it almost free |
| NH | E | Unknown | UNKNOWN | UNKNOWN | |
| NJ | C/E | ~0% | No (vendor claim) | UNKNOWN | Free search shows little |
| NM | D | ~0% | No | No | Anonymous LLCs mean thin data even in bulk |
| NY | A− | ~100% of entities | CEO only, corporations | Rebuildable | LLC officers and members never filed |
| NC | A (paid) | ~0% | Yes | Probably | Weekly; price may have changed since 2024 |
| ND | B (paid) | ~0% | Owner file covers trade names only | Yes ($1,440 tier) | Ordering manual until Spring 2027 |
| OH | C | Partial lists | **Not collected** | UNKNOWN | Murray/ACNR officers must come from elsewhere |
| OK | B+ (paid) | ~0% | UNKNOWN | Yes ("complete") | 19 relational tables |
| OR | C | Active only | Roles (agent, authorized rep) | No | One row per associated name; dedupe on Registry Number |
| PA | E | Unknown | UNKNOWN | UNKNOWN | Annual reports from 2025 should improve status accuracy |
| RI | B (cheap) | New entities weekly | UNKNOWN | Yes ($50 file) | Old 2007 layout |
| SC | B (paid) | ~0% | Sparse (ESTIMATE) | UNKNOWN | Price dated (2023) |
| SD | B (paid) | ~0% | UNKNOWN | Likely | Haven; liberal terms |
| TN | B? | Unknown | No | UNKNOWN | Annual-report history included |
| TX | B | Taxable entities, active + inactive + officers | Yes (FTOFFDIR) | Yes (FTOOB) | Comptroller files skip non-taxable entities such as many nonprofits |
| UT | A− (cheap paid) | ~0% | Yes | Yes | Cost scales with record count (UNKNOWN) |
| VT | B? | Possibly ~100% | Possibly | UNKNOWN | Unverified |
| VA | A− if free | Possibly ~100% | Yes | Yes | Derived copy: LLC file about 446 MB, corporations about 157 MB |
| WA | C | Segment exports | Agents and governors | Filterable | Was the 2020 "standout"; free extract since withdrawn |
| WV | A (paid) | ~0% | Yes, all on file | Yes | Spec from 2009 may be outdated |
| WI | B | ~0% (but $40) | No | Likely | Thin fields |
| WY | B (paid) | ~0% | Party data (no members) | Likely | Anonymous-LLC haven |

No state registry holds **beneficial owners**. Even the best files (KY, MN, FL, WV, NC, UT, NV) carry only the officers, managers and agents as filed, and registered agents are often agent firms rather than owners.

---

## 5. Recommended acquisition strategy by state

"Lu" means a step only the owner can take: an account, a signature, a payment or a phone call. Cost is the official figure where known.

| State | Strategy | Who | Cost |
|---|---|---|---|
| AL | On-demand lookups for case entities; Alabama Open Records Act request for an extract | Lu (request) | $0–fees |
| AK | Email corporations@alaska.gov or file a public-records request for an export; per-entity lookups meanwhile | Lu | $0–fees |
| AZ | Non-commercial Database Extraction Request for the entity and principal tables; no scraping until the terms are read | Lu | Labor at $25/hr |
| AR | Ask Tyler Arkansas / SOS for the full-download price; FOIA fallback | Lu | UNKNOWN |
| CA | Register a free calicodev API key for per-entity enrichment; call (916) 653-6814 about a business-entity Master Unload | Lu | $0 / UNKNOWN |
| CO | Add `casm-dbbj`, `u7sb-g482`; daily SODA incremental pulls with an app token | Automated | $0 |
| CT | Add Filing History and Name History now; Agents/Principals after the officer design change | Automated | $0 |
| DE | No bulk route and no scraping. Build Delaware entities from SEC EDGAR, GLEIF, and other states' foreign-qualification records that name the Delaware parent | Automated | $0 |
| FL | Quarterly baseline plus daily deltas over public SFTP; archive every file; read the Data Usage Guide | Automated (home collector or Actions) | $0 |
| GA | Read the Sales Agreement; then the $1,000 one-time buy when money allows | Lu | $1,000 |
| HI | Ask BREG (breg@dcca.hawaii.gov) whether list builder or bulk exists on the new portal | Lu | UNKNOWN |
| ID | Ask SOS whether an entity master list exists under Data Requests; else a §74-102 request | Lu | $30+ |
| IL | Written request citing 805 ILCS 180/50-5 and 5/1.25 for the statutory open-data files | Lu | $0 by statute |
| IN | Per-entity search; ask about a public-interest waiver (unlikely); optional $35 new list | Lu | $0–$35 |
| IA | Automate dataset 554 weekly; diff snapshots to infer dissolutions | Automated | $0 |
| KS | Optional $200 for-profit + $150 not-for-profit active lists; ask INK for a full-DB quote; sign the 45-230 certification honestly | Lu | $350 |
| KY | **Register as non-commercial on Kentucky.gov, read the Subscriber Agreement, then load monthly full files plus daily changes**; this replaces the per-company lookups | Lu, then automated | $0 non-commercial |
| LA | Ask the Commercial Division about any bulk extract; Louisiana public-records request; per-entity lookups for petrochemical case entities | Lu | $0–$500/yr API |
| ME | Read the bulk-data page in a browser; email Corporations for price and terms | Lu | UNKNOWN |
| MD | Maryland PIA request for an extract; check the SDAT forfeiture lists | Lu | $0–fees |
| MA | Public-records request (MGL c.66) for an export; CorpWeb email alerts for case entities | Lu | $0–fees |
| MI | **FOIA request to LARA for a database extract; email-notification watch on Flint-linked entities; targeted lookups with free document images** | Lu | $0–labor fees |
| MN | Lu creates an MBLS account and sends the non-paying form as a researcher / non-commercial user; read the form's terms | Lu | $0 |
| MS | Test the Business Reports export split by county or type; check row caps and terms | Lu (test), then home collector | $0 |
| MO | Sunshine Law request for a database extract with a fee estimate | Lu | Fees |
| MT | Phone or email for a full-file quote under ARM 44.5.121 | Lu | ~2¢/record |
| NE | Wait for the new SOS system (end of 2026) and re-check whether bulk becomes cheaper or free | — | Re-check 2027 |
| NV | Lu creates an SOS account; buy the $125 full dump after re-checking post-ORION pricing | Lu | $125 |
| NH | Call the Corporation Division (603-271-3246) for price and terms | Lu | UNKNOWN |
| NJ | Written request citing the direct-cost / non-profit provision in N.J.A.C. 17:34-4 | Lu | Direct cost |
| NM | Ask Business Services whether entity data is sold like UCC data; else IPRA for an existing export | Lu | Fees |
| NY | Add `63wc-4exh`, `3gg2-jgnp`, name history, `dnbf-xifz`; rebuild inactive entities | Automated | $0 |
| NC | Try a G.S. 132 records request first; the $2,750 first-year subscription is the best paid value | Lu | $0 or $2,750 |
| ND | Skip $1,440 unless waived; optional $40 active lists by type | Lu | $40+ |
| OH | Lu opens the download page in a browser and records files and terms; home collector pulls the monthly files | Lu, then home collector | $0 |
| OK | Confirm the licence; buy one $500 master when money allows | Lu | $500 |
| OR | Keep `tckn-sxa6` weekly; add New Businesses; archive and diff; Special Search Request for case-tree inactive entities | Automated | $0 |
| PA | Request the bulk price list; verify the data.pa.gov claim | Lu | UNKNOWN |
| RI | Read the agreement; buy $250 active + $50 inactive once; automate the free weekly export | Lu, then automated | $300 |
| SC | S.C. FOIA request for a one-time extract; low priority | Lu | Fees |
| SD | One-time $1,500 full purchase if money allows; re-buy yearly rather than subscribing | Lu | $1,500 |
| TN | **Open the TNBEAR download wizard in a browser and record price and terms; automate if free** | Lu, then home collector | UNKNOWN |
| TX | **Open the Comptroller data-secure account; add FTOOB and FTOFFDIR**; later buy one SOS Master ($1,350) for full SOS coverage | Lu, then home collector | $0, later $1,350 |
| UT | Confirm format and terms; one full list, then 31-day "recent changes" pulls | Lu | $0.01/record |
| VT | Check the Bulk Database Download page; automate weekly if free | Lu, then automated | Likely $0 |
| VA | **Open the CIS DataSales page in a browser, read the licence; if free, pull weekly.** Use vabusinesses.org only as a labelled secondary cross-check | Lu, then home collector | $0 or licence |
| WA | Check CCFS terms; segmented Advanced Search exports; ask about reinstating the extract under RCW 42.56 | Lu | $0 |
| WV | **Written public-interest fee-waiver request and a W. Va. Code §29B FOIA request; ask about the per-record list service; low-volume lookups of MSHA-linked entities meanwhile** | Lu | $0–$12,000 |
| WI | Lu mails CORP51 with a $40 check for one full file; confirm republication terms | Lu | $40 |
| WY | Get written OK on republication; buy one $850 month as a baseline | Lu | $850 |

---

## 6. Ranked national roadmap: free coal-country data first, havens second

The ranking weighs three things: what it costs, how much of the register it unlocks, and how close it sits to TPC's cases. Those cases are Kentucky and West Virginia/Virginia coal; Ohio and Tennessee for the Murray/ACNR and INMET networks; Michigan for Flint; Delaware, Nevada, Wyoming and South Dakota as incorporation havens; and Texas and Louisiana petrochemicals. Free, high-value, priority states come first. Cheap haven snapshots follow, because shell companies registered there are exactly where corporate trees go dark. Expensive states go to fee-waiver letters rather than purchases.

| Rank | States | Action | Cost | Why this rank |
|---|---|---|---|---|
| 1 | CO, NY, CT | Add the extra free datasets (history, status, names) | $0, no accounts | Instant history and dissolved coverage in states already loaded |
| 2 | **KY** | Non-commercial Bulk Data Service | $0 (Lu signs up) | Core coal pilot; companies plus officers plus daily changes |
| 3 | **TX** | Comptroller FTOOB + FTOFFDIR | $0 (Lu signs up) | Petrochemical priority; adds inactive taxpayers and officers to the current feed |
| 4 | FL | Sunbiz quarterly + daily | $0 | Huge register with officers; no account |
| 5 | **VA** | Check CIS DataSales price and licence | $0 if free | Coal priority; officers, mergers, name history |
| 6 | **TN** | Check the TNBEAR wizard | UNKNOWN | INMET/ACNR network priority |
| 7 | **OH** | Monthly free reports via home collector | $0 | Murray/ACNR home state; no officers, so pair with SEC, MSHA and KY officers |
| 8 | MN, IA, DC | MN non-commercial request; IA and DC open data | $0 | Free, complete or near-complete, low effort |
| 9 | **WV** | Fee-waiver letter + FOIA; per-entity MSHA lookups | $0 target | Highest-value coal file, but $12,000 list price |
| 10 | **MI** | LARA FOIA + email watches on Flint entities | $0–labor | Flint pilot; no bulk exists |
| 11 | IL, VT | Statutory-duty request (IL); download check (VT) | $0 | Possibly free, needs a human |
| 12 | **NV, WY** | $125 dump; $850 single month | $975 | Havens; NV has an officers table |
| 13 | WI, RI, OK, GA | Cheapest full files | $1,840 | Low cost per entity |
| 14 | **SD**, TX SOS, NC, UT | Haven snapshot; SOS master; best paid weekly feed; officers | $5,600 + UT per record | Fills SOS-of-record and officer gaps |
| 15 | **LA** | Records request + per-entity lookups | $0–$500/yr | Petrochemical priority with no bulk |
| 16 | NJ, MA, MD, AZ, MO, AL, NM, ID, AK, HI, CA, WA | Public-records or direct-cost requests | Fees | Search-only states; slow but legal |
| 17 | **DE** | Derive from EDGAR, GLEIF, other states' foreign qualifications | $0 | No legal bulk route |
| 18 | IN, SC, ND (all-records), KS full, ME, NH, PA, AR, MT, NE | Waiver letters and price checks; re-check NE and ND in 2027 | Mostly unaffordable or unknown | Low priority, or blocked until systems change |

If any money ever becomes available, **ranks 12–14 cost about $8,415** in one-time purchases: NV $125 + WY $850 + WI $40 + RI $300 + OK $500 + GA $1,000 + TX SOS $1,350 + SD $1,500 + NC $2,750, with Utah extra at a cent per record. That would put full official snapshots of four incorporation havens and five more states on TPC's disk. Ranks 1–11 cost nothing but Lu's time.

---

## 7. Private-company gaps cluster in havens and search-only states

The worst gaps come in three overlapping kinds. **No bulk at all:** Delaware, Michigan, Massachusetts, Maryland, Missouri, Alabama, Louisiana, Arizona, New Mexico, Idaho, Alaska, Hawaii, and in practice California and (since the extract was withdrawn) Washington. **Bulk without people:** Ohio says outright "We do not maintain ownership/officer lists" ([Ohio SOS FAQ](https://www.ohiosos.gov/preview/en-US/business/ohio-business-roadmap/frequently-asked-questions), SNIPPET). Colorado's open data has no officers. Wisconsin's file excludes owners, members and officers ([DFI](https://dfi.wi.gov/Pages/BusinessServices/BusinessEntities/CorpDataServices.aspx), VERIFIED). New York LLCs never file members. **Bulk without history:** Oregon, Iowa, Kansas and NY's monthly snapshot list active entities only.

| Rank | State | Gap | Why it matters for TPC |
|---|---|---|---|
| 1 | DE | No bulk, mining banned, no officers collected, status paid | Parent shells of coal and chemical groups |
| 2 | MI | No bulk, no API found | Flint pilot depends on per-entity work |
| 3 | WV | Rich data priced at $12,000 | Coal operator shells, name changes and mergers |
| 4 | WY, NM | Anonymous LLCs; WY $10,200/yr | Owners invisible even with bulk |
| 5 | LA | Search-only plus a per-entity API | Petrochemical corridor |
| 6 | CA | Largest economy; lookup API only | National trees break at California subsidiaries |
| 7 | OH | No officers collected | Murray/ACNR people-in-role must come from SEC, MSHA, KY, courts |
| 8 | MA, MD, MO, AZ, AL, ID, AK, HI | Search-only | Smaller TPC priority, but large private sectors |
| 9 | WA | Free extract withdrawn | A former open-data leader went backwards |

**Federal sources partly fill these holes, never fully.** SEC EDGAR, GLEIF, SAM.gov, USAspending, the IRS EO BMF and FFIEC NIC together cover public companies, LEI holders, federal contractors, nonprofits and banks. The IRS EO BMF, for example, was last posted November 10, 2026 ([IRS](https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf), VERIFIED). The residual gap is **small private LLCs with no federal money, no LEI and no SEC footprint**, and only a state registry holds those. Delaware is the clearest case where TPC must reconstruct entities indirectly: other states' foreign-qualification records name the Delaware jurisdiction, and Florida, Kentucky, Virginia and West Virginia files carry the state-of-formation field.

---

## 8. Contracts, not copyright, set TPC's real limits

### Copyright and scraping

US law protects facts weakly. Under *Feist* (1991), bare registry fields aren't copyrightable, and the US has no EU-style database right (ESTIMATE; well established but not fetched this session). The binding limits are **contracts**: subscriber agreements, portal licences and vendor licences. On scraping, OpenCorporates' own 2025 survey notes that scraping public pages likely doesn't violate the federal CFAA after *hiQ v. LinkedIn*, but that terms of use still apply and registries throttle or block bots ([OpenCorporates blog](https://blog.opencorporates.com/2025/09/15/sourcing-data-directly-from-us-state-registries), VERIFIED). TPC's own rule, no scraping behind logins, is stricter than the law and should stay. Three states say no automation in writing. **Delaware** "strictly prohibits mining data" and warns that automated tools may get access suspended ([DE ICIS](https://icis.corp.delaware.gov/ecorp/entitysearch/NameSearch.aspx), VERIFIED). **North Carolina** says automated or scripted searches aren't permitted ([NC SOS](https://www.sosnc.gov/divisions/business_registration/reports_and_listings), SNIPPET). In **Puerto Rico**, a third-party guide reports that bulk harvesting of the RCP portal "is not authorised" (ESTIMATE). Bot-blocking (HTTP 403) was observed at maine.gov, ohiosos.gov, michigan.gov/lara, sos.tn.gov, corp.sos.ms.gov, sosmt.gov and commerce.alaska.gov. That means a human or the home collector, not GitHub Actions.

### Subscriber agreements and statutory restrictions

| Source | Restriction | Implication for TPC |
|---|---|---|
| KY Subscriber Agreement | Free only while non-commercial; "if use becomes commercial, the fee applies" ([KY](https://www.sos.ky.gov/bus/Pages/Bulk-Data-Service.aspx)) | TPC must stay free, take no ads tied to the data, and never sell exports. Read the agreement for redistribution clauses before publishing |
| MN non-paying form | Free for media, researchers, non-commercial users; commercial users sign an agreement. **Minn. Stat. § 5.31 now shows "Repealed, 2026 c 102 s 18"** ([MN Revisor](https://www.revisor.mn.gov/statutes/cite/5.31), VERIFIED); whether that was the bulk-data section is UNKNOWN | Confirm the free tier survived the 2026 change before relying on it |
| WV resale contract | Bars customers reselling data in its original bulk format ([WV](https://sos.wv.gov/sites/default/files/2026-04/BulkDataResaleContract.pdf), SNIPPET) | Show derived records, never re-host the raw file |
| WY subscription | Link can't be shared; max 2 subscribers; no misleading or fraudulent use ([WY](https://sos.wyo.gov/Forms/Business/General/WYSOS-BusinessDatabaseDownload.pdf), VERIFIED) | Keep the raw zip private; get written OK on republishing |
| VA licence (agree.pdf) | SCC won't reformat, support or keep prior versions; redistribution terms unread | Lu must read it in a browser |
| SC, GA, RI, NC, AR, NV, UT agreements | Terms unread | Read before any purchase |
| **Kansas K.S.A. 45-230** | Bans selling, giving or receiving public-record name and address lists to sell property or services to the people listed; civil penalty up to $500 per violation; requester signs a certification ([KS Revisor](https://www.ksrevisor.gov/statutes/chapters/ch45/045_002_0030.html), VERIFIED) | TPC's use is lawful, but it must never offer a downloadable Kansas names-and-addresses dump that third parties could use for marketing |
| Commercial-purpose regimes | Arizona needs a statement of commercial use and charges $30/hr instead of $25 ([ACC](https://azcc.gov/public-records-request), VERIFIED). Kentucky KRS 61.874(4) has a similar regime (ESTIMATE) | State TPC's non-commercial purpose in every request |
| Illinois statute | Lists must be open data, "freely available" under an open licence, "information purposes only" ([805 ILCS 180/50-5](https://codes.findlaw.com/il/chapter-805-business-organizations/il-st-sect-805-180-50-5/), VERIFIED) | Strongest legal right to free data anywhere in the survey |
| Portal licences | CO public domain; IA and DC CC BY 4.0 (attribution needed); NY, OR and CT licences not stated or not re-checked | Credit the source on every record, which guardrail 3 already requires |

### Privacy: home addresses and Daniel's Law

Registry files routinely carry individuals' home addresses. Small LLCs use the owner's house as the principal office, the registered office or the officer address. That's true in Florida's officer fields, Connecticut's principals, Minnesota's "Home Office Address" type, West Virginia's officer address file and Oregon's agent rows. **New Jersey's Daniel's Law** makes this a legal risk, not just an ethical one. The NJ Supreme Court upheld it against a journalist in *Kratovil* (2025) ([NJ Courts](https://www.njcourts.gov/system/files/court-opinions/2025/a_6_24.pdf), SNIPPET). The court separately held that businesses face liability for continued publication after notice without proof of fault ([New Jersey Globe](https://newjerseyglobe.com/judiciary/n-j-supreme-court-says-daniels-law-imposes-liability-without-proof-of-fault/amp/), SNIPPET). The D.N.J. denied a constitutional challenge on April 22, 2026, while West Virginia's copycat law was reportedly enjoined ([Womble Bond Dickinson](https://www.womblebonddickinson.com/us/node/19821), SNIPPET). Address-confidentiality programmes add another layer. Florida lets protected people redact registered-agent addresses ([FL DOS form](https://DOS.MyFlorida.com/media/707063/address-confidentiality-exemption-form-10-11-2023.pdf), SNIPPET), and Missouri's Safe at Home allows substitute addresses on filings ([MO](https://s1.sos.mo.gov/CMSImages/SafeAtHome/SafeatHomebusinessstartuptipsheet.pdf), SNIPPET). Whether any SOS strips those addresses from bulk files is UNKNOWN.

### Beneficial ownership: closed doors at both levels

FinCEN finalized its rule on August 11, 2026, effective August 14, 2026: "U.S. companies are exempt from BOI reporting requirements" ([FinCEN](https://www.fincen.gov/boi), VERIFIED). Only entities formed under foreign law and registered in a US state now report, and BOI is exempt from FOIA ([FinCEN FAQs](https://www.fincen.gov/boi-faqs), VERIFIED). **New York's LLC Transparency Act** took effect January 1, 2026. After Governor Hochul's December 2025 veto of an expansion and a later chapter amendment, it covers only LLCs formed outside the US. Pre-2026 filers have until January 1, 2027, and the database "will not be publicly available" ([Mintz](https://www.mintz.com/insights-center/viewpoints/2911/2026-02-25-update-new-york-llc-transparency-act-nylta), VERIFIED). TPC can't get ownership from either source. It has to keep assembling "linked to" relationships from filed officers, SEC Exhibit 21 and 13D/G, GLEIF parents, MSHA controllers, UCC filings and court records.

### OpenCorporates and other vendors are not the registry

OpenCorporates has claimed all 50 states plus DC since December 2022 ([press release](https://blog.opencorporates.com/2022/12/13/press-release-opencorporates-unifies-official-company-data-from-all-50-us-states/)). Its API plans cost **£2,250/yr (Essentials, 500 calls a month), £6,600/yr (Starter), £12,000/yr (Basic)**, with Enterprise bulk priced on request. It offers "free at-scale access" to investigative journalists, NGOs and researchers on contact, with no published criteria ([OpenCorporates pricing](https://opencorporates.com/pricing), VERIFIED). Its licence page returned 404 this session. Historically the data was ODbL (attribution plus share-alike) unless you bought a commercial licence (ESTIMATE). Copying from OpenCorporates would import those obligations, and it doesn't disclose per-state sourcing.

Vendors also disagreed with official pages repeatedly in this survey:

| Topic | Vendor or secondary claim | Official source | Use |
|---|---|---|---|
| KY price | $2,000/month (OpenCorporates blog) | $2,000 is the **commercial** rate; non-commercial pays no monthly fee | Official |
| TX Master Unload | ">$1,700 per snapshot" (globaldatabase) | $1,350 | Official |
| KY officers | "refreshed once a year" | Monthly full and daily change officer files | Official |
| TN bulk | "no bulk export" (Topograph) | TNBEAR DB Download Wizard exists | Official |
| FL officers | "officer names never delivered" (Apify) | Layout has up to 6 officers | Official |
| IN price | $3,000 (older docs) | $8,000 / $9,500 (2025 analysis) | Newest official |
| WV access | List service, $25 minimum + $0.05 per record (OpenCorporates blog) | Full DB $12,000; a list-builder page exists at apps.wv.gov | Both may be true; check |
| CA Master Unload | $100 / $800 / $900 (Kyckr) | No official business-entity page found; the figure may be UCC | UNVERIFIED |

Vendors lag the registry, overwrite history and drop fields. They also make guardrail 3 (source, dates, archived copy) harder to meet. **Use vendors only to discover entities, then cite and archive the official record.**

### What each recommendation means for TPC's rules

| Recommendation | Guardrail effect |
|---|---|
| Loading officer files (KY, FL, CT principals, MN, TX FTOFFDIR, NV, UT, WV, NC) | **A design change**: today the index keeps no officers, agents or addresses. If officers are added, store each name exactly as filed, tied to the company and role and dated by the record. Never build person pages or person search. Never match people across companies or states by name; same name ≠ same person. Label individual MSHA-style controllers as today |
| Any file with addresses | Drop individuals' addresses at load time. Keep the principal-office address only when it isn't an individual's home. Show registered-agent addresses only for known commercial agent firms (CT Corporation, CSC, Northwest and similar) |
| Non-commercial free tiers (KY, MN) | Keep TPC free and ad-free on that data; don't sell exports; state the non-commercial purpose in sign-ups |
| Buying files with resale clauses (WV, WY, VA) | Publish derived records with source links; keep raw files private in `E:\pcf-data`, never in git or the public site |
| Records requests | Public and lawful by definition; archive the agency's response letter as provenance |
| Kansas data | Show on record pages only; no bulk name/address export |
| Every ingested record | Carry the source URL, the agency's extract date, TPC's pull date, a SHA-256 archived copy (the monthly `archive-YYYY-MM` release pattern) and an evidence/confidence level |

---

## 9. Refresh strategy: mirror each state's own cadence, archive everything

States overwrite their own history. Florida replaces the quarterly file in place, Minnesota's addresses are "only … active at the time", and Iowa and Oregon drop dissolved entities. So **TPC's archive becomes the historical record**. The rule is simple: pull at the state's cadence, save every raw file with a SHA-256 manifest to the monthly release, and diff consecutive snapshots to record dated status changes (dissolution, name change, agent change) as engine relationships.

| Source type | States | Cadence | Runner | Method |
|---|---|---|---|---|
| Socrata open data | CO (daily), CT (nightly), NY (monthly snapshot + filings), OR (weekly) | Daily incremental; full re-pull monthly | GitHub Actions | SODA with a free app token; `$where` on update fields; full monthly reconcile |
| Other open portals | IA dataset 554, DC ArcGIS | Weekly | GitHub Actions | CSV/JSON; diff snapshots |
| Public SFTP | FL | Daily deltas + quarterly baseline | Home collector (more reliable) or Actions | Apply dailies to the baseline; keep every quarterly file |
| Account-gated free | KY (monthly full + daily changes), TX Comptroller (monthly), MN (monthly file on request) | Monthly; KY daily changes | Home collector (Lu's PC, Task Scheduler) | Credentials stay in `private\settings.ini`, never committed; MN can be re-requested quarterly |
| Bot-blocked free | OH monthly reports, TN wizard, VT, VA DataSales | Monthly / weekly | Home collector, after Lu confirms the terms | Polite, low-rate downloads of published files only; no logins scraped |
| One-time paid snapshots | NV, WY, WI, RI, OK, GA, SD, TX SOS, UT | Yearly re-buy | Manual | Load as a dated snapshot; mark records "as of <extract date>" |
| Per-entity watch | MI, MA (email filing alerts), DE, LA, CA API | Event-driven | Manual + home collector | Watchlist of case-tree entities only; archive each page or PDF viewed |
| Re-check calendar | NE (new system end of 2026), ND (portal Spring 2027), NV (ORION), AZ, HI, PR, CNMI | Quarterly | Manual | Re-verify prices, URLs and terms; update this document |

Two operational rules round it out. First, re-verify every official price and term **once a year**, and before any purchase, because several figures here date from 2023–2024 (SC, NC, VA). Second, show freshness on the site: each state's record should display "pulled <date> from <source>". A state that goes stale more than two cycles should trigger an alert, the way the existing overdue badges work for records requests.

---

## Supplement: DC and the territories (not counted as states)

DC is the only one with real open data: the DLCP "Corporate Registration" layer, CC BY 4.0, as CSV, GeoJSON or ArcGIS REST, last modified September 1, 2026 ([data.gov harvest record](https://catalog.data.gov/harvest_record/bd3fbd30-2934-4610-9432-b7807433852c/raw), VERIFIED). It has no agents or officers. Puerto Rico and the US Virgin Islands are search-only. Guam, the Northern Mariana Islands (CNMI) and American Samoa have no online entity search at all.

| Jurisdiction | Registry | Classification | Fields / coverage | Restrictions | Strategy | Evidence |
|---|---|---|---|---|---|---|
| DC | DLCP Corporations Division; CorpOnline (upgraded Dec 8 2025, SNIPPET) | Mixed: free bulk + REST API + search | File no., status, locale, type, name, address, email, dates, report years; **no agents or officers**; inactive inclusion UNKNOWN | CC BY 4.0 | Nightly REST pull; manual CorpOnline lookups for case chains; check the "Beneficial Owners" data.gov listing (publisher unverified) | VERIFIED |
| Puerto Rico | Departamento de Estado, RCP ([rcp.estado.pr.gov](https://rcp.estado.pr.gov/en)) | Search-only; JS app | Agent, officers, purpose, status (third party); register number + class suffix needed | Harvesting "not authorised" (third party); **possible login requirement from May 21 2026** ([Metro PR](https://www.metro.pr/noticias/2026/05/17/nueva-medida-podria-afectar-acceso-y-fiscalizacion-de-informacion-publica-corporativa-alerta-entidad/), SNIPPET, unconfirmed) | Human browser lookups; ask DOS about an extract or a public-records request; OpenCorporates/Topograph only as secondary | VERIFIED (redirect) + ESTIMATE |
| US Virgin Islands | Lt. Governor, Division of Corporations and Trademarks ([registry](https://corporationsandtrademarks.vi.gov/)) | Search-only, no account | Agent, shareholders, principals, status | Terms not shown | Manual lookups; email about bulk | VERIFIED |
| Guam | Dept. of Revenue and Taxation ([guamtax.com](https://www.guamtax.com/)) | None online | Phone (671) 635-1840 (third party) | — | Written requests when a case needs it | VERIFIED (negative) |
| CNMI | Registrar of Corporations, Dept. of Commerce ([registrar.cnmi.gov](https://www.registrar.cnmi.gov/)) | None online yet; Phase 6 "Digital Access to Records" "Launching Soon" | All entities except sole proprietorships | PL 24-07 may require a filing-number search (SNIPPET) | Re-check quarterly; records request | VERIFIED |
| American Samoa | Dept. of Commerce (licences); ASCA Title 30 ([doc.as.gov](https://www.doc.as.gov/applyforbusinesslicense)) | None online; agency for the registry unclear | — | — | Mail or phone only; lowest priority. Don't confuse with independent Samoa | ESTIMATE |

---

## Needs a human check

These items were blocked to automated fetches, sat behind consent or login walls, or are unresolved. Every one is something Lu (or a helper) can settle in a normal browser, by phone or by email, without creating accounts unless noted.

| # | Item | What to check | Where |
|---|---|---|---|
| 1 | KY Subscriber Agreement | Whether a free public website counts as non-commercial; redistribution clauses; whether All Companies includes inactive entities | Kentucky.gov registration; (502) 875-3733; [File Formats](https://sos.ky.gov/bus/Pages/File-Descriptions.aspx) |
| 2 | VA DataSales | Price and licence behind the cookie-consent page; agree.pdf text | [CIS DataSales](https://cis.scc.virginia.gov/DataSales/DownloadBEDataSalesFile); [agree.pdf](https://appspre.scc.virginia.gov/clk/files/agree.pdf) |
| 3 | WV access | Public-interest waiver; FOIA cost; the "$0.05 per record" list service; current file layout vs the 2009 spec | 304-558-8000; [list builder](https://apps.wv.gov/SOS/BusinessEntity) |
| 4 | TN wizard | Price, terms, inactive coverage | [TNBEAR DB Download Wizard](https://tnbear.tn.gov/ECommerce/DBDownloadWizard.aspx) |
| 5 | OH reports | File list, columns, whether LLCs and dissolved entities are included, terms | [Download page](https://www.ohiosos.gov/businesses/business-reports/download-business-report/); [ohiosos.gov/data](https://www.ohiosos.gov/data) |
| 6 | MI | Any bulk or data-sale product; legacy SearchApi status; FOIA route | LARA Corporations, 517-241-6470 |
| 7 | TX Comptroller | Whether data-secure files cost anything; FTOFFDIR fields | [data-secure portal](https://data-secure.comptroller.texas.gov/) |
| 8 | TX SOS | JSON spec fields (officers? name history?) | [bulk order page](https://www.sos.state.tx.us/corp/bulk-order.shtml); corpcert@sos.texas.gov |
| 9 | MN | Non-paying form terms; whether the 2026 repeal of § 5.31 changed the free tier | [non-paying form](https://www.sos.mn.gov/media/5123/bulkrequestcorp_non-paying.pdf); business.services@state.mn.us |
| 10 | FL | Data Usage Guide text; whether the quarterly file holds inactive entities ("active" vs "all on record") | [Data Downloads](https://dos.fl.gov/sunbiz/other-services/data-downloads/) |
| 11 | IL | Where the statutory open-data LLC and corporation lists are published | ilsos.gov / data.illinois.gov; (217) 782-6961 (vendor-listed) |
| 12 | VT | Download URL, format, fields, price | bizfilings.vermont.gov, Online Services > Bulk Database Download |
| 13 | ME, NH, PA, NJ | Price lists and terms; NJ direct-cost eligibility; whether the data.pa.gov dataset exists | [ME bulk page](https://www.maine.gov/sos/corporations-commissions/bulk-data); NH 603-271-3246; [PA DOS](https://pa.gov/en/agencies/dos/programs/business/information-services.html); NJ DORES |
| 14 | NY | Part 155.5 bulk fee schedule; licence on the data.ny.gov datasets; ID of the Name Status History dataset | [19 NYCRR 155](https://regulations.justia.com/states/new-york/title-19/chapter-iv/part-155/section-155-3/) |
| 15 | CT | Dataset licence; history depth; true cadence (nightly vs monthly) | [CT SOTS](https://portal.ct.gov/sots/business-services/bulk-data-and-images) |
| 16 | NV | Post-ORION prices and layout; whether the dump includes revoked or dissolved entities | [NV pricing guide](https://nvsosuat.nv.gov/SOSServices/AnonymousAccess/PricingGuide.aspx) |
| 17 | WY, SD, OK, GA, RI, UT, WI, NC, AR | Republication terms in each agreement; SD price mapping; NC current price; AR full-download price; UT format and record count | Each state's order page in the matrix |
| 18 | CO | Contents and prices of the paid Master File / Weekly Reporting PDFs; whether any CO product has officers | [BusinessMasterFile.pdf](https://coloradosos.gov/pubs/business/PDFFillable/BusinessMasterFile.pdf) |
| 19 | CA | API quotas and terms (needs a free sign-up); whether an entity Master Unload exists | [calicodev](https://calicodev.sos.ca.gov/); (916) 653-6814 |
| 20 | WA | CCFS export row caps and terms; whether the extract can be requested under RCW 42.56 | [CCFS Advanced Search](https://ccfs.sos.wa.gov/#/AdvancedSearch) |
| 21 | MS | Business Reports row caps and terms | [MS Business Reports](https://corp.sos.ms.gov/corpreporting/Corp/BusinessSearch3) |
| 22 | LA, AL, MO, MD, MA, AZ, NM, ID, AK, HI | Whether any unpublished data-sale or extract exists; fee estimates for records requests; HI list builder on the new portal; MD forfeiture lists | Agency contacts in section 5 |
| 23 | KS, MT, NE, ND | INK full-DB quote; MT per-record quote; NE new-system terms (2027); ND ordering after Spring 2027 | INK 1-800-452-6727; MT SOS; [NE SOS](https://sos.nebraska.gov/node/612); [ND](https://www.sos.nd.gov/services/data-list-requests) |
| 24 | DE | Whether bulk is licensed to registered agents; the statutory basis for its restriction | Division of Corporations |
| 25 | DC and territories | DC record count and whether inactive entities are included; the data.gov "Beneficial Owners" listing; PR login requirement; USVI bulk terms; CNMI Phase 6 | [opendata.dc.gov](https://opendata.dc.gov/datasets/DCGIS::corporate-registration); [rcp.estado.pr.gov](https://rcp.estado.pr.gov/en); [registrar.cnmi.gov](https://www.registrar.cnmi.gov/) |
| 26 | OpenCorporates | Current licence text (licence page returned 404); public-benefit access criteria | [pricing page](https://opencorporates.com/pricing); [bulk terms](https://assets.opencorporates.com/legal/bulk_core_legal_entity_data) |
| 27 | Legal watch | NYLTA status after Jan 1 2027; list of Daniel's Law copycat states and rulings; any new state beneficial-ownership law | NY DOS; counsel or legal-aid partner |

---

## Conclusion

The national picture is better than the 2020 OpenCorporates survey suggested, when US states averaged 31/100 on open access ([OpenCorporates 2020](https://blog.opencorporates.com/2020/01/29/unlocking-us-company-data-washington-forges-ahead-where-others-lag-behind)). It is also more fragile. Washington, that survey's standout, has since withdrawn its free extract, while Kentucky and Minnesota quietly offer some of the richest free files in the country to anyone non-commercial who asks. The practical lesson for TPC is that **asking beats buying**. About a dozen sign-ups, browser checks and letters (KY, TX Comptroller, MN, VA, TN, OH, IL, VT, WV, MI) would unlock more priority-state data than the whole $8,415 cheap-purchase tier. Most of that work is the owner's time, not money.

The deeper shift is that TPC's own archive is becoming the historical record. States overwrite their files, and beneficial ownership has been locked away federally and in New York. So the dated, SHA-256-archived snapshot chain TPC already runs is what will let it say, years from now, who controlled a mine-operating LLC on a given date. Adding officer files is the next real design decision. Doing it safely means names as filed, in role, never matched by name, with no home addresses, and that rule should be written into the engine before the first Kentucky officer row is loaded.
