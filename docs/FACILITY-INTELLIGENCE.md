# Universal Industrial Facility Intelligence: architecture and handoff (design only)

Status: **not started**. This document is the plan. Nothing here is implemented yet. It builds on the corporate
identity engine milestone `engine-v1.0-corporate-identity` (see `docs/ENGINE.md`).

## Goal

There should be one TPC record for every physical industrial site in the US. Examples:
- a mine
- a plant
- a well pad
- a landfill
- a refinery
- a pipeline segment
- a Superfund site

Each record carries everything public agencies say about it:
- permits
- inspections
- violations
- releases
- enforcement cases
- operators and owners over time

Every one of those links is dated and sourced. Each site then connects to the canonical companies the engine already resolves.

## What the engine already gives us

| Piece | Where | Notes |
|---|---|---|
| Canonical companies, cross-border chains | `tpc.sqlite` entity / identifier / relationship | LEI, CIK, UK_CH, REG:*, MSHA, KY_SOS |
| Mines (MSHA_MINE) with operator and controller history | `msha_national` | Dated `operated_by` / `controlled_by`, citation rollups since 2000 |
| EPA facilities (FRS) with ECHO compliance summary | `epa_echo` | One FRS ID can combine several businesses at one address |
| EPA enforcement cases (EPA_CASE) | `epa_cases` | Penalties counted once per case; `subject_of_enforcement` to each covered facility |
| Self-reported owner / operator / parent | `frs_affiliation` | Priority facilities only; `self_reported`, medium confidence |
| Audit and reproducibility | `engine/audit.py` | Run after every phase |

## Proposed design

1. **The site is the unit, not the permit.** A new kind, `site`, holds a location and a site identity. Each program ID becomes an identifier on the site, scheme by scheme:
   - FRS
   - MSHA_MINE
   - TRI
   - RCRA
   - NPDES
   - AIR (ICIS-Air)
   - GHGRP
   - SEMS (Superfund)
   - state permit numbers as `PERMIT:<state>:<program>`
   
   FRS is the backbone because EPA already crosswalks most program IDs to an FRS registry ID (`frs_downloads.zip`, PROGRAM file). Use that crosswalk as `official` identifiers. Never merge sites by name or address alone.
2. **Geography is evidence, not identity.** Treat coordinates and addresses as signals:
   - Two sites within a few hundred metres that share an operator are a *candidate*, never an automatic merge.
   - The MSHA-to-FRS link is especially uncertain and needs a curated crosswalk. No public one exists.
3. **Events are rows, not facts.** Add an `event` table:
   - columns: site, date, type, program, source, source_key, amount, url
   - types: inspection, violation, release, enforcement, permit action

   Rollups such as `msha_enforcement_since_2000` and ECHO 5-year counts stay as facts for speed. The event table lets pages show timelines and lets audits re-derive the rollups.
4. **Money is counted where it is assessed.** Keep the case-level rule from `epa_cases`:
   - Penalties belong to the case. Company totals add up cases, de-duplicated by case number, never facility rows.
   - Apply the same rule to MSHA: assessed amounts are per violation and must not be repeated per controller.
5. **Responsibility is not inferred.** A site's link to a company says only what the source says, for example "MSHA lists X as controller from 2023-08-03". Pages must not imply legal liability from corporate association. This is the same rule as the Javelin trace.
6. **Sources, in order of value and effort:**
   1. FRS program crosswalk: `frs_downloads.zip` is not downloaded yet, about 1 GB.
   2. ICIS-Air, NPDES and RCRAInfo facility, violation and enforcement downloads from ECHO.
   3. TRI basic data, chemical releases by year.
   4. GHGRP facility emissions.
   5. SEMS / Superfund sites with PRP lists. PRPs are companies, so they need careful identity matching.
   6. State oil-and-gas well registries. These are huge and state by state. Start with KY, WV, PA, TX and OK.
   7. OSMRE/AML abandoned mine land inventory, for legacy environmental risk.
   8. PHMSA pipeline operators and incidents.
7. **Storage:** event volume will be tens of millions of rows. Keep it in a separate `events.sqlite`, the way `uk_index` and `states_index` are kept apart. The canonical store holds only sites, identifiers, relationships and rollups. Use the same WAL pragmas and commits every 2,000 records.
8. **Privacy:**
   - Never store individual names, home addresses, phones or emails.
   - Sole proprietors appear as counts, which is the current FRS/MSHA rule.
   - Well-owner lists often name individuals; store those as counts only.

## Handoff checklist for the next phase

- [ ] Download `frs_downloads.zip` and write `sources/frs_programs.py`. It turns the PROGRAM file into official program-ID identifiers on FRS facilities. Test: one FRS ID with 3 program IDs ends up as one facility holding 4 identifiers.
- [ ] Add the `site` kind, or promote `facility` and `mine` to sites, and the `event` table in a new `events.sqlite`. Write a migration plus an audit check that every event's site exists.
- [ ] Build an MSHA↔FRS candidate generator that uses distance, operator identity and SIC/NAICS. Candidates only, with a review queue.
- [ ] Add company-level enforcement totals: sum case penalties over `subject_of_enforcement` for the facilities the company owns or operates within the case dates. The count is de-duplicated by case number. Write a test with a multi-facility case.
- [ ] Extend `engine/audit.py`:
  - events on missing sites
  - money double-counting (the same case counted twice in one company's total)
  - sites whose kinds conflict
- [ ] Re-run `python -m engine audit --repro` and tag the next milestone.
