# Agency inquiry drafts: state business registry access (planning appendix)

> **DRAFTS — NOT SENT. Lu reviews, edits, signs and sends each one himself. Nothing here grants TPC any right.**
>
> These are unsent drafts. No agency has been contacted. A draft question is not an answer, and nothing below is legal advice. Every fact in these letters comes from the research notes dated 2026-11-28 and from `docs/STATE-REGISTRY-SURVEY.md`. Check each agency's current page before sending, because contacts, prices and forms change.

Companion to `docs/STATE-REGISTRY-ACQUISITION-PLAN.md` (the tracker lives there).

## How to use these drafts

### Send order

Send in this order. Free, high-value and coal-country states go first, then states where one answer unlocks a whole dataset, then paid states.

1. **KY** Secretary of State Bulk Data Service / Kentucky.gov (Letter 1). This answer decides the whole Kentucky pipeline.
2. **TX Comptroller** (Letter 2)
3. **TX SOS** (Letter 3). This answer decides the $1,350 Master Unload spend.
4. **MN** SOS Business Services (Letter 4)
5. **NY DOS** (Letter 5) and **NY ITS**, about the OPEN-NY automated-access clause (Letter 6)
6. **CT SOTS** (Letter 7)
7. **FL** Division of Corporations (Letter 8)
8. **VA SCC** Clerk's Office (Letter 9)
9. **WV SOS**, fee waiver (Letter 10, plus Template T2)
10. **MI LARA**, FOIA extract (Letter 11, plus Template T1)
11. **IL SOS**, statutory open-data lists (Letter 12)
12. **OH SOS** (Letter 13)
13. **TN SOS** (Letter 14)
14. **DE** Division of Corporations (Letter 15)
15. **CO SOS** (Letter 16)
16. **OR SOS** Corporation Division (Letter 17)
17. **IA SOS** (Letter 18)
18. **DC DLCP** (Letter 19)
19. Then **VT** (Letter 20) and the paid or partial states: NC, NJ, ME, NH, PA, the generic paid-state letter (WY, SD, OK, GA, RI, UT, WI, AR, NV), KS, MT, CA, WA and MS (Letters 21–31).
20. Then send the public-records templates (T3–T6) for the search-only states: MD, MA, MO, AZ, NM, ID, AK, AL, LA and HI.

Don't send everything in one day. A batch of three or four a week leaves time to fold early answers into later letters. For example, if Kentucky answers the "knowingly allows commercial use" question, you can reuse that wording elsewhere.

### Before sending each one

- Replace `[Name]`, `[Email]` and `[Date]`. Use the TPC contact address, not a personal one. Never put a real full name in the repo copy.
- Fill every `[address to confirm]` from the agency's own website. Don't guess an address.
- Delete any question that a newer official page has already answered, and note the page and date in the tracker.
- Keep TPC's description accurate. TPC is **not incorporated and not a registered nonprofit**, so never call it a nonprofit or a 501(c)(3).

### Logging responses

For every letter, record the following in the tracker in `docs/STATE-REGISTRY-ACQUISITION-PLAN.md`:

| Field | What to write |
|---|---|
| Agency / letter no. | e.g. "KY SOS, Letter 1" |
| Date sent | YYYY-MM-DD, and how it was sent (email, web form, post) |
| Date answered | YYYY-MM-DD, or "no reply" with a follow-up date |
| Answer verbatim | Paste the key sentences exactly as written, with quotation marks. Never paraphrase in this column |
| Who answered | The office or title only (e.g. "Business Services staff"), not a private person's details |
| Filed copy | Where the written reply is saved: `E:\peoples-case-file\private\agency-replies\` or the evidence folder, as PDF or .eml, with its SHA-256 |
| Effect | Which dataset status changes (e.g. KY All Companies CONDITIONAL → APPROVED for per-record display), and which engine or site rule must follow |

Rules:
- **Phone answers count only once they're confirmed in writing.** After any call, send the confirmation email below the same day, and log the call as "pending written confirmation" until they reply.
- Never commit agency replies to git if they contain staff personal details. File them under `private\` and record only the dataset decision in the plan.
- If two answers conflict (e.g. a web page against an email), log both and follow the stricter one until it's resolved.
- Never treat silence as permission.

**Phone confirmation email (use after any call):**

> Subject: Confirming our call on [Date] about [dataset]
>
> Thank you for speaking with me today. To make sure I recorded your answer correctly, my understanding is: [answer in one or two sentences]. Could you reply to confirm this is correct, or correct anything I have wrong? We keep written confirmation on file before using any data.
>
> [Name], The People's Case, [Email]

### Standard paragraph about TPC

Each letter below repeats this paragraph so it can be sent on its own. If you edit it, edit it everywhere.

> The People's Case (TPC) is a free public-interest website, published under the handle BuildBeyond1889 (https://buildbeyond1889.github.io/peoples-case-file/). It helps environmental lawyers, investigators, researchers and affected communities trace which companies are connected to a site, and how those companies' names, status and control changed over time. TPC is not incorporated and is not a registered nonprofit. It has no ads, charges no fees and does not sell data.
>
> How we would use your data: we would store the raw files privately and use them to build per-company records, each published with a citation and link to your office as the source. Officer and agent names would appear only as named in the filing, in their corporate role. We never display home or residential addresses, and we never match people across companies by name. Users could search these records, and could download a small file for a single record. We would not resell or redistribute your files in bulk.

### Standard closing

> Could you please answer in writing (email is fine)? If any agreement, addendum, licence, use statement or terms of use applies, please send its current text. If this should go to a different office, I'd be grateful if you could point me to the right one. Thank you for your time.
>
> [Name]
> The People's Case (BuildBeyond1889)
> [Email]
> [Date]

---

## Part A: Letters to agencies

### Letter 1: Kentucky Secretary of State, Bulk Data Service (via Kentucky.gov / Tyler Kentucky)

**To:** Kentucky Secretary of State, Business Filings, Bulk Data Service, [address to confirm]; copy to Kentucky.gov subscriber support, support@kentucky.gov, (502) 875-3733 (contact from the Subscriber Agreement PDF)
**Subject:** Non-commercial classification for the Business Entity bulk data files

Dear Bulk Data Service team,

Your Bulk Data Service page says that non-commercial users, such as people using the information for research, do not pay a monthly subscription fee. The Kentucky.gov Subscriber Agreement (Version 4.4) lists only the $2,000/month Business entity option and has no non-commercial box. Before we register, we want to make sure we classify ourselves correctly and follow KRS 61.870 and 61.874.

[Standard paragraph about TPC]

Our questions:

1. Does a free, no-ads, no-fee public-interest website that publishes individual business records with source links (no sale, no paid tier) qualify as a "non-commercial user" for the Bulk Data Service? What certification or form records that classification, given that the Subscriber Agreement v4.4 lists only the $2,000/month business entity option?
2. Is there an SOS-specific use statement or addendum (agreement §4(e)/(f)) for the Bulk Data Service? Please send its text.
3. May a non-commercial subscriber republish individual company records, current officer names and titles, and change history on a public website with search and per-record download?
4. Would offering bulk downloads of derived data to the public risk being treated as "knowingly allowing" commercial use under KRS 61.874(5)? Would a non-commercial-reuse notice on exports satisfy SOS? (We don't plan bulk exports. We're asking so that we stay on the right side of the line.)
5. Would accepting donations, or grant funding, change the classification?
6. May data already downloaded be kept and displayed after the subscription ends?
7. Does All Companies include dissolved, inactive and deleted entities (Status D/I)? From what year? Are prior names kept (compseq)?
8. What do the fields parpre, parcomno, parcom, parpreno and numofcr mean?
9. Registered agent records carry addresses. If a registered agent is an individual, is there any guidance on not republishing that address? (We plan to suppress it.)

[Standard closing]

---

### Letter 2: Texas Comptroller of Public Accounts (FTACT, FTOOB, FTOFFDIR)

**To:** Texas Comptroller of Public Accounts, Open Records / data requests (the taxfiles page at comptroller.texas.gov/data/openrec/requests/taxfiles.php), [address to confirm]
**Subject:** Terms for the FTACT, FTOOB and FTOFFDIR franchise taxpayer files before creating a data-secure account

Dear Open Records team,

Your taxfiles page lists FTACT.zip (active franchise taxpayers), FTOOB.zip (inactive) and FTOFFDIR.zip (officers and directors), with requests made through data-secure.comptroller.texas.gov. That portal now opens the CPA SIFT application, and we couldn't see its terms without creating an account. We'd like to read the terms before signing up.

[Standard paragraph about TPC]

Our questions:

1. Are FTACT, FTOOB and FTOFFDIR free? What are the SIFT account terms of use? Please send the text before we create an account.
2. Do the terms restrict storage, public republication, search, per-record or bulk redistribution, or retention after the account is closed?
3. What fields does FTOFFDIR contain? Does it include officer addresses? Is it limited to Public Information Report data made public by Tax Code §171.207?
4. What does FTOOB "out of business"/inactive mean (forfeited, ended, merged)? How far back do FTOOB records go? Do they keep the last officers?
5. Can the record layouts be sent before account creation?
6. Does the Comptroller treat republication of these files as consistent with §§171.206 and 171.207?

[Standard closing]

---

### Letter 3: Texas Secretary of State, Business Filings (Master Unload)

**To:** Texas Secretary of State, Business & Public Filings Division, corpcert@sos.texas.gov (bulk orders); copy corpinfo@sos.texas.gov
**Subject:** Terms of sale and contents of the Business Filings Master Unload ($1,350)

Dear Business Filings team,

We're considering one Master Unload purchase ($1,350, through SOSPortal). We've read the public JSON Record Layout Specification v1.2. The bulk order page doesn't state terms of sale or reuse, so we'd like to understand them before buying.

[Standard paragraph about TPC]

Our questions:

1. What terms of sale or licence apply to a Master Unload purchase? May the data be republished on a free public website, searched, exported per record, or redistributed in bulk?
2. Is there a fee waiver or reduced price for nonprofit or public-interest users, or for a one-time historical snapshot? (TPC isn't incorporated; we're asking whether any public-interest pricing exists at all.)
3. Does the Master Unload include inactive, terminated and merged entities with full name history (charterNamesRecord), all filing history and the complete audit log, or only recent entries?
4. Are officer records current only, or historical (inactive_date populated)?
5. Do the letter status codes in older SOS outputs (e.g. A, R, F, Y, C) map to the new masterStatusId 1–24? Please send the legacy-to-new crosswalk.
6. May purchased data be kept indefinitely?
7. Officer and registered-agent personal records carry full addresses. Are address-confidentiality-program participants' real addresses ever in the file, or only a substitute? Are such rows flagged?

[Standard closing]

---

### Letter 4: Minnesota Secretary of State, Business Services (MBLS Business Bulk Data)

**To:** Minnesota Secretary of State, Business Services, business.services@state.mn.us
**Subject:** Questions before submitting the MBLS Business Bulk Data Request at No Charge form

Dear Business Services team,

We plan to submit the MBLS Business Services Bulk Data Request at No Charge form (revised 5/23/2024). Because the form is a certified statement, we want to be sure we qualify and that our planned use fits its terms before we sign it.

[Standard paragraph about TPC]

Our questions:

1. We run a free, no-ads, public-interest website that shows company records with source links for environmental investigations. Does this qualify as a "non-commercial use" or "researcher" under the No Charge form?
2. The form says we will not "sell or publish the entirety of, or any substantial portion of, the database." May we display individual entity records (name, status, filing history, registered agent and officer names as filed) on our website when a user searches for them or when they're linked to an investigation? Is there a threshold for "substantial portion"?
3. May we keep monthly copies indefinitely to build a dated history, and may we request the free file every month?
4. Please send the text of Terms and Conditions paragraphs B.4, B.11, C.3 and Sections F and G, which the form says don't apply to us, and confirm which other terms do apply.
5. If the free tier doesn't cover a public website, what is the current fee for the Electronic Media License Agreement, and would that licence permit per-record display on a free public website?
6. Does the "Party Primary Address" or "Home Office Address" type ever contain an individual's residential address?

[Standard closing]

---

### Letter 5: New York Department of State, Division of Corporations

**To:** New York Department of State, Division of Corporations, Corporations@dos.ny.gov
**Subject:** Reuse and history questions on the Department of State business datasets on data.ny.gov

Dear Division of Corporations,

We'd like to use the Department's datasets on data.ny.gov (63wc-4exh All Filings, 3gg2-jgnp Entity Status History, ekwr-p59j Name Status History, dnbf-xifz Constituent Entities and n9v6-gdp6 Active Corporations) to reconstruct entity histories, including dissolved entities. The datasets carry no licence field, so we understand the OPEN-NY Terms of Use apply. We have a few questions for the Department.

[Standard paragraph about TPC]

Our questions:

1. May we republish entity-level records and histories, with links back to the dataset, on a free public website?
2. Is there a preferred citation for these datasets?
3. Where do pre-database histories (the DOS Card File, `dead_file_flag`) begin, and can they be requested?
4. What are the current 19 NYCRR 155.3 bulk prices?
5. Is the `chairman_name` address in n9v6-gdp6 always a business address, or can it be a residence?

[Standard closing]

---

### Letter 6: New York State Office of Information Technology Services (OPEN-NY)

**To:** NYS ITS, Open Data, opendata@its.ny.gov
**Subject:** OPEN-NY Terms of Use: is scheduled API (SODA) access "authorized means"?

Dear Open Data team,

The OPEN-NY Terms of Use (last modified March 8, 2013) say users must not access the site "through unauthorized means, including ... by using an automated device, script, bot, spider, crawler or scraper." We'd like to retrieve several Department of State datasets on a weekly schedule through the published Socrata (SODA) API, and want to confirm that this is allowed.

[Standard paragraph about TPC]

Our questions:

1. Does scheduled API or SODA access to 63wc-4exh, 3gg2-jgnp, ekwr-p59j, dnbf-xifz and n9v6-gdp6 count as authorized access under the OPEN-NY Terms of Use?
2. Should we use an app token, and are there rate limits we should respect?
3. The licence is described as revocable on written notice. Is there anything in our planned use (per-record display with links back, search, single-record downloads) that ITS would see as inconsistent with the Terms?
4. Is there a preferred attribution line, given that the Terms don't require one?

[Standard closing]

---

### Letter 7: Connecticut Secretary of the State, Business Services

**To:** Connecticut Secretary of the State, Business Services (bulk data and images, portal.ct.gov/sots/business-services/bulk-data-and-images), [address to confirm]; copy to the Office of Policy and Management (open data), [address to confirm]
**Subject:** Licence and contents of the business datasets on data.ct.gov

Dear Business Services team,

We use the Secretary of the State's datasets on data.ct.gov. Business Master (n7gp-d28j), Principals (ka36-64k6) and Name Change History (enwv-52we) are tagged Public Domain. Agents (qh2m-n44y) and Filing History (ah3s-bes7) carry no licence tag.

[Standard paragraph about TPC]

Our questions:

1. ah3s-bes7 and qh2m-n44y carry no licence tag, while their sibling datasets are tagged Public Domain. Are they also public domain?
2. Is there any limit on republishing principal names in their corporate roles?
3. Are residence addresses ever suppressed, for example under an address confidentiality programme? (We won't store or display residence address, phone or email fields in any case.)
4. Are principal start and end dates recorded anywhere?
5. How far back does Filing History go, and is the cadence nightly, or daily with a full replacement on the 1st of each month?

[Standard closing]

---

### Letter 8: Florida Department of State, Division of Corporations (Sunbiz data downloads)

**To:** Florida Division of Corporations, Data Downloads, [address to confirm]
**Subject:** Questions on the free Sunbiz daily and quarterly data downloads

Dear Division of Corporations,

We plan to use the free daily and quarterly data downloads described on the Sunbiz Data Downloads pages and the Data Usage Guide.

[Standard paragraph about TPC]

Our questions:

1. Do the quarterly corporate files contain all records on file (active and inactive) or only active records? The Data Downloads page and the Quarterly Data page say different things.
2. Are there any terms of use or restrictions on republishing data from the public downloads, including officer names?
3. When an address is made confidential under s. 119.071, is it removed from the daily and quarterly downloads?
4. Are historical quarterly files available, or only the current one?
5. Is there a preferred citation or disclaimer you'd like shown next to records drawn from these files?

[Standard closing]

---

### Letter 9: Virginia State Corporation Commission, Clerk's Office (CIS DataSales)

**To:** Virginia State Corporation Commission, Clerk's Office, [address to confirm]
**Subject:** Price and licence for the weekly Business Entity Data File (CIS DataSales)

Dear Clerk's Office,

The CIS site offers a Business Entity Data File under "Download Data." We've also seen a Bulk Sales (Corporation, LLC and LP) License Agreement that refers to fees in Exhibit B and data contents in Exhibit A. We only saw an undated third-party copy of it, so we'd like the current terms from you.

[Standard paragraph about TPC]

Our questions:

1. Is the weekly Business Entity Data File at cis.scc.virginia.gov/DataSales free, or does it require the Bulk Sales License Agreement (agree.pdf) and an Exhibit B fee? What is the current Exhibit B fee?
2. Please send the current agreement with Exhibits A and B.
3. Does Exhibit A include officers/directors, name history and merger tables?
4. May a free, no-fee public-interest website display and search the records?
5. May we keep copies we've already downloaded after the agreement ends?

[Standard closing]

---

### Letter 10: West Virginia Secretary of State, Business & Licensing (fee waiver)

**To:** West Virginia Secretary of State, Business & Licensing Division, [address to confirm]; phone 304-558-8000 (from the BED request form)
**Subject:** Public-interest fee waiver and republication terms for the Business Organizations database

Dear Business & Licensing Division,

Your request form offers the entire Business Organizations database for a one-time $12,000 and monthly updates at $1,750 per month. It has a box for buyers who do NOT intend to resell. That price is beyond TPC's means. West Virginia coal mines are central to the communities we serve, so we're asking whether a public-interest route exists. We're sending a separate request under the West Virginia Freedom of Information Act (W. Va. Code § 29B-1) that asks for a fee waiver.

[Standard paragraph about TPC]

Our questions:

1. Is there a public-interest or non-commercial fee waiver for the Business Organizations database?
2. Is the database available under W. Va. Code § 29B-1-3 at reproduction cost for non-commercial public-interest use, or does § 11-12C-3 / § 59-1-2a override FOIA pricing?
3. Which monthly update price is current, $1,000 or $1,750?
4. If we bought the file and ticked "do NOT intend to resell," may we publish individual entity records (officers as filed, no addresses) on a free public website? Are there terms for non-reseller buyers?
5. Is the per-record list service at apps.wv.gov/SOS/BusinessEntity still offered, at what price, and on what terms?
6. Is the current file layout still the 2009 specification?
7. Are address-confidentiality-program participants' real addresses ever in the file, or only a substitute? Are such rows flagged?

[Standard closing]

---

### Letter 11: Michigan LARA, Corporations Division

**To:** Michigan Department of Licensing and Regulatory Affairs, Corporations Division, 517-241-6470 (from the survey), [address to confirm]; FOIA requests to the LARA FOIA Coordinator, [address to confirm]
**Subject:** Bulk data or database extract for MiBusiness Registry entity records

Dear Corporations Division,

Flint and Genesee County are one of TPC's two pilot areas. We couldn't find a bulk product, data extract or API for business entity records. Our formal request under the Michigan FOIA is in Template T1; this letter asks the practical questions.

[Standard paragraph about TPC]

Our questions:

1. Does the Corporations Division sell or provide any bulk data, database extract or API for MiBusiness Registry entity records?
2. Are there terms of use that restrict automated access to the MiBusiness Registry public search? Is the legacy cofs.lara.state.mi.us search or API still supported? (We won't automate any search unless you confirm it's permitted.)
3. Are dissolved and inactive entities, filing histories and document images available in the public search, and how far back?
4. Does the "CSCL License List and Data" entry on LARA's Reports & Data Sets page include business entities?

[Standard closing]

---

### Letter 12: Illinois Secretary of State, Department of Business Services

**To:** Illinois Secretary of State, Department of Business Services, [address to confirm]; phone (217) 782-6961 (vendor-listed, confirm)
**Subject:** Statutory open-data lists of LLCs and corporations (805 ILCS 180/50-5 and 805 ILCS 5/1.25)

Dear Department of Business Services,

805 ILCS 180/50-5 and 805 ILCS 5/1.25 direct the Secretary of State to publish lists of limited liability companies and corporations as open data. We couldn't find these files on ilsos.gov or data.illinois.gov.

[Standard paragraph about TPC]

Our questions:

1. 805 ILCS 180/50-5 and 805 ILCS 5/1.25 require the Secretary of State to publish LLC lists and corporation lists (annual, daily and monthly compilation) as open data. Where are these files published, and under which open licence?
2. What rule sets the frequency of the LLC list, and which fields does it contain (e.g. managers, members, agent, status, dissolved entities)?
3. If the open-data files aren't yet published, please treat this as a request for them under those sections, at no charge.
4. What are the current prices and terms for the paid lists under 14 Ill. Adm. Code 150.220/150.230 and 178.40, and do they restrict republication?

[Standard closing]

---

### Letter 13: Ohio Secretary of State, Business Services

**To:** Ohio Secretary of State, Business Services, help@ohiosos.gov, 1-877-767-6446
**Subject:** Contents and terms of the free monthly business report downloads

Dear Business Services team,

Your site offers free monthly business report downloads. Ohio is important to our work on coal-company networks. The page sits behind a security check, so we couldn't confirm what the files contain.

[Standard paragraph about TPC]

Our questions:

1. Which business report files are on the monthly download page, and what are their columns?
2. Do they cover LLCs and cancelled/dissolved entities?
3. Is a full current snapshot available, free or paid?
4. Are there any terms of use on republishing these reports on a free, non-commercial public website?
5. Your security check blocks scheduled downloads. Is there an approved automated route? (We won't try to get around the check.)

[Standard closing]

---

### Letter 14: Tennessee Secretary of State, Business Services

**To:** Tennessee Secretary of State, Division of Business Services, [address to confirm]
**Subject:** Business entity database download after the TNCaB launch

Dear Business Services team,

We understood that TNBEAR offered a business entity database download (reportedly $1,000 for the full file and $50 per weekly update). We couldn't reach the TNBEAR wizard page, and we've read that TNBEAR was replaced by TNCaB in February 2025.

[Standard paragraph about TPC]

Our questions:

1. Since the TNCaB launch, is the full business entity database download still sold?
2. What is the price for the full file and the weekly updates?
3. Does it include inactive, dissolved and revoked entities, and officer names?
4. What tables and columns does it contain?
5. Are there any terms limiting public redisplay, search or retention by a free, non-commercial public-interest website?

[Standard closing]

---

### Letter 15: Delaware Department of State, Division of Corporations

**To:** Delaware Division of Corporations, [address to confirm]
**Subject:** Access to entity information for a public-interest website (no data mining)

Dear Division of Corporations,

We've read the notice on the entity search page that the Division "strictly prohibits mining data," and we'll respect it. We don't run automated searches, and we'd look up only individual entities connected to an investigation. We'd like to know whether any lawful, permitted route exists for more than individual lookups.

[Standard paragraph about TPC]

Our questions:

1. Is the "strictly prohibits mining data" rule based on statute or only on the terms of use?
2. Is there any public bulk or subscription product for users who aren't registered agents, and at what fee?
3. Is "remote access" to the database available only to listed registered agents, and on what terms?
4. Are annual franchise-tax reports (which list officers and directors) public records under 29 Del. C. ch. 100?
5. May we display, with a source citation, the free fields (entity name, file number, formation date, registered agent) for individual entities that a person on our team has looked up by hand?

[Standard closing]

---

### Letter 16: Colorado Secretary of State (Colorado Information Marketplace business datasets)

**To:** Colorado Secretary of State, Business Intelligence Center, bic-help@xentity.com (as listed in our research notes; confirm on coloradosos.gov that this is the current official contact)
**Subject:** Questions on the CDOS business datasets (4ykn-tg5h, casm-dbbj, u7sb-g482)

Dear Business Intelligence Center,

We use the Department's public-domain business datasets on data.colorado.gov. We'll include the portal's required notice that the data "has been modified for use from its original source, which is the State of Colorado."

[Standard paragraph about TPC]

Our questions:

1. Does the coloradosos.gov "robots/data mining" prohibition apply to SODA API use of the Colorado Information Marketplace datasets? We assume not, since they're tagged Public Domain.
2. Is the exact app-disclaimer text satisfied by a source footer on each record page?
3. Is there a code list for `historydes` in casm-dbbj?
4. Is the start of delinquency or administrative dissolution recorded as a transaction?
5. What is the `comment` convention for name changes and mergers?

[Standard closing]

---

### Letter 17: Oregon Secretary of State, Corporation Division

**To:** Oregon Secretary of State, Corporation Division, [address to confirm] (contact not verified in our notes)
**Subject:** Reuse of tckn-sxa6 and Special Search Requests for inactive entities

Dear Corporation Division,

We use the Active Businesses dataset (tckn-sxa6) and the New Businesses Registered Last Month dataset on data.oregon.gov. We understand ORS 276A.368(3) places publishable portal data in the public domain for copyright purposes.

[Standard paragraph about TPC]

Our questions:

1. Does the public-domain status in ORS 276A.368 apply to tckn-sxa6, which has no licence tag?
2. For a Special Search Request for inactive entities: what is the current fee, which fields and dates are included (is the dissolution date included?), and what are the reuse terms for the output?
3. Is there any reuse restriction on the "Authorized Representative" names?

[Standard closing]

---

### Letter 18: Iowa Secretary of State, Business Services

**To:** Iowa Secretary of State, Business Services, [address to confirm] (contact not verified in our notes)
**Subject:** Attribution and contents of dataset 554, Active Iowa Business Entities

Dear Business Services team,

We plan to use the Active Iowa Business Entities dataset (554), which is published under CC BY 4.0.

[Standard paragraph about TPC]

Our questions:

1. What attribution wording would you like us to use under CC BY 4.0?
2. What is the update cadence?
3. Please confirm the current column list.
4. Can inactive or dissolved entities be obtained, and how?

[Standard closing]

---

### Letter 19: District of Columbia, Department of Licensing and Consumer Protection

**To:** DC Department of Licensing and Consumer Protection, Corporations Division, [address to confirm] (contact not verified in our notes)
**Subject:** Attribution and coverage of the Corporate Registration dataset (opendata.dc.gov)

Dear Corporations Division,

We plan to use the Corporate Registration dataset on opendata.dc.gov, which is published under CC BY 4.0.

[Standard paragraph about TPC]

Our questions:

1. What attribution wording would you like us to use, and how often is the dataset updated?
2. Does a filing-history or name-history dataset exist, or could one be provided?
3. Does the dataset include inactive entities? Why do "Revoked" records make up most of it (about 313,000)?

[Standard closing]

---

### Letter 20: Vermont Secretary of State, Corporations Division

**To:** Vermont Secretary of State, Business Services, (802) 828-2386 (from our notes), [address to confirm]
**Subject:** Weekly bulk database download on bizfilings.vermont.gov

Dear Business Services team,

Testimony from your office to the legislature in April 2025 said the Secretary of State "offers a full data set through a bulk download that is updated on a weekly basis." We couldn't find its current location.

[Standard paragraph about TPC]

Our questions:

1. What is the current URL of the weekly Bulk Database Download on bizfilings.vermont.gov?
2. What format and fields does it have, including principals/officers and inactive entities?
3. Is it free, and are there any terms of use?

[Standard closing]

---

### Letter 21: North Carolina Secretary of State, Data Subscriptions

**To:** North Carolina Department of the Secretary of State, Data Subscriptions, DataSubscriptions@sosnc.gov
**Subject:** Republication terms for the Business Registration Master Files subscription

Dear Data Subscriptions team,

Your fee page lists the Business Registration Division Master Files subscription at $750 one-time set-up plus $2,000 per state fiscal year. We understand automated searches of the online search aren't permitted, and we won't run any.

[Standard paragraph about TPC]

Our questions:

1. May a subscriber publish individual entity records, including officer names as filed, on a free public website with source links?
2. Is any redistribution of the raw file barred? Please send the subscription agreement.
3. Is there any public-interest pricing, or is a request under G.S. ch. 132 [verify citation] an alternative route to the same data?
4. May data be kept after the subscription ends?

[Standard closing]

---

### Letter 22: New Jersey Division of Revenue and Enterprise Services (direct-cost access)

**To:** NJ Division of Revenue and Enterprise Services (DORES), [address to confirm]
**Subject:** Direct-cost bulk access under N.J.A.C. 17:34-4.1

Dear DORES,

We understand N.J.A.C. 17:34-4.1 lets the filing officer grant bulk access at the direct cost of reproduction when a bona fide non-profit wants records for a one-time use tied to its mission. We want to be upfront that TPC is not incorporated and is not a registered nonprofit.

[Standard paragraph about TPC]

Our questions:

1. Is TPC, as an unincorporated, free, non-commercial project, eligible under 17:34-4.1? If not, would a partner nonprofit (such as a library or law-school clinic) be eligible to request it for this use?
2. Does a recurring monthly refresh qualify, or only a one-time pull?
3. What is the current fee schedule under 17:34-2, and what terms apply to republishing individual records?

[Standard closing]

---

### Letter 23: Maine Secretary of State, Bureau of Corporations

**To:** Maine Secretary of State, Bureau of Corporations, Elections and Commissions, [address to confirm]
**Subject:** Price and subscriber terms for corporate bulk data

Dear Bureau of Corporations,

We've seen that corporate bulk data is offered through InforME, reportedly at $600/month, or $1,200 including inactive entities.

[Standard paragraph about TPC]

Our questions:

1. What are the current prices, and do they include inactive entities and officers?
2. Do the InforME subscriber terms allow per-record display and search on a free public website?
3. May data be kept after the subscription ends?

[Standard closing]

---

### Letter 24: New Hampshire Secretary of State, Corporation Division

**To:** New Hampshire Corporation Division, 603-271-3246 (from the survey), [address to confirm]
**Subject:** Bulk business entity data: price and terms

[Standard paragraph about TPC]

Our questions:

1. Do you offer bulk business entity data, and at what price?
2. Does it include inactive entities and officers?
3. What terms apply to per-record display, search and retention by a free, non-commercial public website?

[Standard closing]

---

### Letter 25: Pennsylvania Department of State, Bureau of Corporations

**To:** Pennsylvania Department of State, Bureau of Corporations and Charitable Organizations, (717) 787-1057 (from our notes), [address to confirm]
**Subject:** Bulk business data: price list and terms

Dear Bureau,

Your Business Guide says the Department offers new business lists, bulk data and bulk images. We couldn't find a price list.

[Standard paragraph about TPC]

Our questions:

1. What bulk business data products are available, and at what prices?
2. Do they include inactive entities, officers and filing history?
3. What terms apply to per-record display, search and retention by a free, non-commercial public website?
4. Is there a business entity dataset on data.pa.gov?

[Standard closing]

---

### Letter 26: Generic letter for paid-bulk states (WY, SD, OK, GA, RI, UT, WI, AR, NV)

Send one copy per state, adjusted with that state's product name and price from the survey matrix. Read each state's agreement first if it's public, and delete any question it already answers.

**To:** [State] Secretary of State, Business Services / bulk data desk, [address to confirm]
**Subject:** Republication terms for the [product name] bulk business data

Dear Business Services team,

We're considering purchasing [product name] ([price from your page]). Before we buy, we'd like to confirm that our use fits the terms.

[Standard paragraph about TPC]

Our questions:

1. Does the bulk data agreement allow a free, non-commercial website to (a) display individual records publicly, (b) offer search, (c) offer per-record or filtered exports, and (d) keep archived copies after the subscription ends?
2. Do the files include officers/principals and inactive entities?
3. Does the agreement bar redistributing the file "in its original bulk format"? (We don't plan to redistribute it.)
4. State-specific: [GA: please send the Bulk Corporate Data Service Agreement, as the georgia.gov download link returned an error / SD: how do prices map to products / AR: full-download price / UT: format and record count / NV: post-ORION prices, layout, and whether revoked or dissolved entities are included / WY: written confirmation that republication is permitted].

[Standard closing]

---

### Letter 27: Kansas (Information Network of Kansas and Secretary of State)

**To:** Information Network of Kansas (INK), 1-800-452-6727 (from the survey); copy to Kansas Secretary of State, Business Services, [address to confirm]
**Subject:** Full business entity database quote, and the K.S.A. 45-220(c)(2) certification

[Standard paragraph about TPC]

Our questions:

1. What would a full business entity database cost, and what does it contain (inactive entities, officers)?
2. Please send the text of the certification required under K.S.A. 45-220(c)(2), so that we can sign it accurately.
3. Do the terms allow per-record display and search on a free, non-commercial public website? (We don't solicit anyone, and we don't publish individuals' addresses.)

[Standard closing]

---

### Letter 28: Montana Secretary of State, Business Services

**To:** Montana Secretary of State, Business Services, [address to confirm]
**Subject:** Quote for a full business entity file under ARM 44.5.121

[Standard paragraph about TPC]

Our questions:

1. What is the quote for a full business entity file under ARM 44.5.121, and in what format?
2. Does it include inactive entities and officers?
3. What terms apply to per-record display, search and retention by a free, non-commercial public website?

[Standard closing]

---

### Letter 29: California Secretary of State, Business Programs

**To:** California Secretary of State, Business Programs Division, (916) 653-6814 (from the survey), [address to confirm]
**Subject:** Business-entity Master Unload, and terms for the public API

[Standard paragraph about TPC]

Our questions:

1. Does the SOS sell a business-entity (not UCC) Master Unload? What are its price and fields?
2. What are the calicodev API rate limits, and what terms govern public redisplay of API results?

[Standard closing]

---

### Letter 30: Washington Secretary of State, Corporations and Charities Division

**To:** Washington Secretary of State, Corporations and Charities Division, public records officer, [address to confirm]
**Subject:** Full CCFS corporations extract (public records request under RCW 42.56)

Dear Public Records Officer,

[Standard paragraph about TPC]

Under the Public Records Act, RCW 42.56, I'd like to ask:

1. Can we request a full CCFS corporations extract, including inactive entities and governors? If so, please treat this letter as that request and send a fee estimate first.
2. What is the row cap on the CCFS Advanced Search CSV export, and what terms apply to it?

[Standard closing]

---

### Letter 31: Mississippi Secretary of State, Business Services

**To:** Mississippi Secretary of State, Business Services, [address to confirm]
**Subject:** Business Reports export limits and terms

[Standard paragraph about TPC]

Our questions:

1. What is the row limit on Business Reports Excel exports?
2. Are there any terms on republication?
3. Is a full extract available, free or paid?

[Standard closing]

---

## Part B: Public-records request templates

Use these where the route is a public-records law rather than a product. Citations are as given in the research notes or survey. Anything marked **[verify citation]** wasn't verified there, so check it against the state's official code before sending. Each request:

- names the law
- describes an existing database extract (states generally don't have to create records)
- asks for a fee estimate before work starts
- says that individuals' residential addresses aren't needed

### Template T1: Michigan FOIA, LARA database extract

**To:** FOIA Coordinator, Michigan Department of Licensing and Regulatory Affairs (Corporations Division records), [address to confirm]
**Subject:** FOIA request: electronic extract of business entity records

Dear FOIA Coordinator,

Under the Michigan Freedom of Information Act, MCL 15.231 et seq., I request a copy of the following public records in electronic form (CSV, or any existing machine-readable export format):

An extract of business entity records from the MiBusiness Registry (or its underlying database), with these fields where they exist: entity ID, name, prior names, entity type, status, formation date, dissolution or inactivation date, resident agent name, and filing history (filing type and date). We don't need individuals' home addresses; you may leave out any residential address fields.

If a full extract isn't possible, please provide whatever existing export or report most closely matches it, and tell me what it contains.

Please provide a fee estimate itemized under MCL 15.234 before incurring costs above $[amount]. If any part of the request is denied, please cite the exemption relied on and explain how to appeal.

[Standard paragraph about TPC]

Thank you.

[Name], The People's Case (BuildBeyond1889), [Email], [Date]

---

### Template T2: West Virginia FOIA, Business Organizations database, with fee-waiver request

**To:** FOIA Custodian, West Virginia Secretary of State, [address to confirm]
**Subject:** FOIA request (W. Va. Code § 29B-1): Business Organizations database, request for fee waiver

Dear Records Custodian,

Under the West Virginia Freedom of Information Act, W. Va. Code § 29B-1-1 et seq. [verify citation for § 29B-1-1; § 29B-1-3 is the section cited in our notes], I request an electronic copy of the Business Organizations database: entity records, name changes, mergers, dissolutions and termination dates, and officers as filed. We don't need individuals' residential addresses; you may leave out any home address fields.

**Fee waiver.** This request is for non-commercial, public-interest use. TPC is a free website with no ads and no sales. It helps communities affected by mining, and the lawyers and researchers who help them, see which companies control nearby sites. I ask that copies be provided at reproduction cost only, or that fees be waived. If you consider that W. Va. Code § 11-12C-3 or § 59-1-2a sets the price for this database instead of § 29B-1-3, please say so and cite the provision.

Please send a fee estimate before incurring any cost above $[amount]. If any part is denied, please cite the exemption relied on.

[Standard paragraph about TPC]

Thank you.

[Name], The People's Case (BuildBeyond1889), [Email], [Date]

---

### Template T3: Maryland Public Information Act, SDAT business entity extract

**To:** PIA Representative, Maryland State Department of Assessments and Taxation (SDAT), Charter Division, [address to confirm]
**Subject:** Public Information Act request: business entity data extract and forfeiture lists

Dear PIA Representative,

Under the Maryland Public Information Act, Md. Code, General Provisions § 4-101 et seq. [verify citation], I request electronic copies of:

1. any existing export or extract of business entity records (entity ID, name, prior names, type, status, formation and forfeiture/dissolution dates, resident agent name);
2. the current and past lists of forfeited entities.

Individuals' residential addresses aren't needed. Please send a fee estimate before incurring costs above $[amount], and tell me if any fee waiver for public-interest requests applies.

[Standard paragraph about TPC]

[Name], The People's Case (BuildBeyond1889), [Email], [Date]

---

### Template T4: Massachusetts Public Records Law, corporations export

**To:** Records Access Officer, Secretary of the Commonwealth, Corporations Division, [address to confirm]
**Subject:** Public records request (G.L. c. 66, § 10): corporations database export

Dear Records Access Officer,

Under the Massachusetts Public Records Law, G.L. c. 66, § 10 [verify section; the survey cites "MGL c.66"], I request an electronic copy of any existing export of the Corporations Division business entity database, including LLCs: entity ID, name, prior names, type, status, formation and dissolution dates, resident agent, and officers or managers as filed. Residential addresses of individuals aren't needed.

Please send a fee estimate before incurring costs above $[amount].

[Standard paragraph about TPC]

[Name], The People's Case (BuildBeyond1889), [Email], [Date]

---

### Template T5: Missouri Sunshine Law, business entity database extract

**To:** Custodian of Records, Missouri Secretary of State, Corporations Division, [address to confirm]
**Subject:** Sunshine Law request: business entity database extract

Dear Custodian of Records,

Under the Missouri Sunshine Law, RSMo Chapter 610 [verify citation], I request an electronic copy of any existing extract of the business entity database: charter number, name, previous names, type, status, formation and dissolution dates, and registered agent name. Please also say whether officer lists can be provided this way, and at what cost (we understand they're available by paid written request). Individuals' residential addresses aren't needed.

Please send a fee estimate before incurring costs above $[amount].

[Standard paragraph about TPC]

[Name], The People's Case (BuildBeyond1889), [Email], [Date]

---

### Template T6: Short generic request, with state variants

**To:** [Records custodian / public records officer], [Agency], [address to confirm]
**Subject:** Public records request: business entity data extract

Dear Records Custodian,

Under [statute], I request an electronic copy of any existing export or extract of your business entity records: entity ID, name, prior names, type, status, formation and dissolution dates, registered agent name, and officers as filed where recorded. Individuals' residential addresses aren't needed. If no export exists, please tell me whether you offer any bulk extract or data-sale product for business entities, including inactive entities and officers, and at what cost and on what terms.

Please send a fee estimate before incurring costs above $[amount]. This request is for non-commercial, public-interest use.

[Standard paragraph about TPC]

[Name], The People's Case (BuildBeyond1889), [Email], [Date]

**State variants** (fill `[statute]` and `[Agency]`, then add the extra line):

| State | Agency (from notes / survey) | Statute | Add this |
|---|---|---|---|
| AZ | Arizona Corporation Commission, Corporations Division (azcc.gov/public-records-request) | A.R.S. § 39-121 et seq. [verify citation] | "This is a non-commercial Database Extraction Request for the entity and principal tables. I understand labor is charged at $25/hr for non-commercial requests, and that a statement of commercial use is required only for commercial requests. Please tell me what user ID verification is required." |
| NM | Secretary of State, Business Services (sos.nm.gov IPRA request page) | Inspection of Public Records Act, NMSA 1978 § 14-2-1 et seq. [verify citation] | "I understand IPRA doesn't require creating a record, so I'm asking for an existing export. Is business entity data sold in bulk the way UCC data is?" |
| ID | Secretary of State (sos.idaho.gov/public-records-requests) | Idaho Code § 74-102 (as cited in the survey) | "Does an entity master list exist under Data Requests? I understand the $30 master-list registration covers UCC and liens only." |
| AK | DCCED, Division of Corporations, Business and Professional Licensing, corporations@alaska.gov | AS 40.25.110 et seq. [verify citation] | "Are pre-2004 documents held only on microfilm, and are Alaska Native (ANCSA) corporations included in any export?" |
| AL | Secretary of State, Business Entities | Alabama Open Records Act, Ala. Code § 36-12-40 [verify citation] | none |
| LA | Secretary of State, Commercial Division | Louisiana Public Records Law, La. R.S. 44:1 et seq. [verify citation] | "Is there a bulk extract apart from the per-entity Commercial API ($500/yr), and what are the API terms on public redisplay?" |
| HI | DCCA, Business Registration Division, breg@dcca.hawaii.gov | Uniform Information Practices Act, HRS ch. 92F [verify citation] | "Is the custom list builder, or any bulk export, available on the new portal launched July 6, 2026?" |

---

## Contacts the notes did not supply

These letters use `[address to confirm]` because the research notes and survey gave no verified official contact. Find each one on the agency's own website before sending:

- **No contact at all in the notes:** FL Division of Corporations; VA SCC Clerk's Office; TN SOS Business Services; DE Division of Corporations; OR SOS Corporation Division; IA SOS; DC DLCP; CT SOTS Business Services and OPM (bulk-data page only); TX Comptroller Open Records (taxfiles page only, no email); NJ DORES; ME Bureau of Corporations (bulk-data page only); MT SOS; MS SOS; WA public records officer; the paid states in Letter 26; the MD, MA, MO, AL and LA records custodians; the MI LARA FOIA Coordinator.
- **Phone only, no address or email:** WV SOS (304-558-8000); MI LARA Corporations (517-241-6470); NH (603-271-3246); PA (717) 787-1057; VT (802) 828-2386; CA (916) 653-6814; KS INK (1-800-452-6727). IL's (217) 782-6961 is vendor-listed and unconfirmed.
- **Needs checking:** the Colorado contact bic-help@xentity.com is on a contractor domain. Confirm on coloradosos.gov that it's the current official channel before sending.
