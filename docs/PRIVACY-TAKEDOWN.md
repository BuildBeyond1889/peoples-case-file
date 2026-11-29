# Privacy and takedown policy (decision D6)

*Adopted 2026-11-28 with decision D2 (registered agents). Builds on the corrections and right-of-reply process. Applies to everything The People's Case publishes.*

> **Contact: placeholder. Public submission is disabled.**
> - There is **no private contact yet**. Do not publish one until a real, monitored inbox exists (not Lu's personal email).
> - GitHub issues are public, and a public request would expose the very detail to be withheld. So the site offers **no** privacy-request form or link until the private contact exists.
> - The suppression log, the build-time filter and this procedure are live. They can be used for exposures TPC finds itself, or that reach it some other way.
> - When the private contact exists, add it to `#how-privacy` in `site/index.html`, the `#corrections` page and this file. Re-enable a record-level link only if it points to that private contact.
> - A draft public issue form was kept out of the repository. It must not be re-added as a public form.

## 1. What counts

| Category (`category` in the log) | Examples | Default action |
|---|---|---|
| `residential-address` | A street address that is or may be a home: a sole proprietor's principal office, an individual registered agent, a home-based facility | **Withhold first**, check afterwards (§3) |
| `personal-contact` | Personal phone, personal email | Withhold first |
| `individual-name` | A private individual named outside a corporate or official role | Withhold first if the person is not acting in a public or corporate role |
| `other-personal` | Health, family, anything about private life | Withhold first |
| `not-personal` | A company says a record is wrong or unfair | Not a privacy request: route it to **corrections** or **right of reply** |

Company officers named in official filings, in their corporate role, and officials in their public role are **not** suppressed just because they ask. Guardrail 2 already limits how they appear. Their own home addresses are never published.

## 2. Timeline

| Step | Target |
|---|---|
| **Acknowledge** (by the private contact once it exists; log entry with status `requested`) | **Within 72 hours** of receipt |
| **Temporary suppression** for a credible residential-address or personal-contact exposure | Same time as the acknowledgement, without waiting for verification |
| **Decision**: `confirmed`, `declined` or `lifted` | Within 30 days (`review_by`) |
| **Archive assets checked** (§5) | Within 7 days for `residential-address`; with the decision for the rest |

"Credible" means the record plausibly shows the kind of detail described. We don't ask the requester to prove who they are before a temporary suppression; withholding a detail costs little, and showing it can do harm.

## 3. Procedure

1. **Triage the request.**
   - If a request reached a public place anyway (a correction or reply issue, a comment), first edit the detail out or hide the comment, and delete the issue if needed.
   - Never copy the detail anywhere: not into the log, a commit message or a chat.
2. **Find the record** by its key (`kysos:<org number>`, `family:<id>`, `mine:<id>`, `facility:<frs>`, `tri:<id>`). Note the public data file and the field that holds the detail.
3. **Add a log entry** to [`site/records/suppressions.json`](../site/records/suppressions.json):
   - status `temporary`;
   - `scope`, `fields`, `match`, `category`, `received`, `acknowledged`, `review_by`;
   - a first `history` line.

   The shape is at the top of that file. Never write the withheld value, the requester's name, or their contact details.
4. **Publish:** run the build (push, or "Run workflow" on *Collect records, archive, deploy site*).
   - `collector/privacy.py apply` withholds the fields in every public JSON file.
   - `collector/privacy.py check` fails the build if anything active is still visible.
   - Evidence packs are built from the same files, so new packs carry the suppression too.
5. **Confirm on the live site** that the field is gone from the page and from the data file. Note it in `history`.
6. **Archive assets:** follow §5.
7. **Decide** by `review_by`: `confirmed`, `declined` (with the reason in `history`, without personal details) or `lifted`. Never delete a log entry; add a `history` line.
8. If it turned out to be an error in our data, also add a **corrections** entry.

## 4. Field suppression vs record suppression

| | Field suppression (`scope: "field"`) | Record suppression (`scope: "record"`) |
|---|---|---|
| What the public sees | The record stays, with the named fields blank and a note "Some details of this record are withheld for privacy" | The record no longer appears in public pages and data files |
| When | **Default.** Almost every privacy request is about one detail | Only when the record itself exposes a private person, for example a home business whose name is the person's name. Needs a written reason in `history` |
| Source data | **Kept.** Nothing is deleted from the agency's record, our private stores, or the engine | **Kept** |
| Log | Lists the field names, never their values | Lists the record key only |

**Deleting data** (from private stores, backups or the engine) is a separate decision. It is not part of a suppression, and needs its own approval and log entry.

## 5. Where a suppression must reach

| Output | How it is covered | Status |
|---|---|---|
| Site pages | Built from the public data files, which are filtered at build time; the page shows a privacy note | Automatic |
| Public data files (`site/data/*.json`, `site/sec/`), the site's "API" | `privacy.py apply` before upload; `privacy.py check` fails the build otherwise | Automatic |
| Evidence packs | Assembled in the browser from the filtered data files; packs downloaded **before** the suppression cannot be recalled | Automatic for new packs |
| Build artifacts `site-data` (kept 30 days) and `github-pages` (kept 1 day) | Filtered before upload from the D2/D6 deploy on. Older ones still hold what was published then. Any signed-in GitHub user can download them. Retire them by deleting each one (`DELETE /repos/BuildBeyond1889/peoples-case-file/actions/artifacts/<id>`, or the run page → Artifacts → delete). Deleting an artifact does not affect the live site or the release archive. Otherwise they expire on their own | Manual for old runs |
| Future raw snapshots (`archive/` → monthly release) | Add `archive_withhold: [{"source": "<folder>", "file": "<glob>"}]` to the entry. `collect.py` then records only the SHA-256 of matching files, and `check_public_archive.py` blocks the upload if one gets in | Automatic once listed |
| Existing release assets | Find the assets that hold the detail. Make a corrected copy with `collector/redact_release_asset.py` (whole raw files are left out, never edited). Upload it as `<name>.corrected-<date>.tar.gz`, delete the original asset, and add a correction note with both SHA-256 values to the release notes (as in the D1 correction). Record the asset IDs in `archive_assets` | Manual |
| Engine store and future Milestone 5 pages (`engine/export.py`) | **Not covered yet. See §8; this is a requirement for Milestone 5** | Open |
| Copies outside our control (downloads, caches, crawlers) | Cannot be recalled. Say so honestly in the reply | Not possible |

## 6. Audit trail

- `site/records/suppressions.json` is public and append-only. Git history shows every change and who committed it.
- Each entry keeps dates (received, acknowledged, decided), status changes in `history`, and the release assets touched.
- The GitHub issue (if any) links to the entry. The `#corrections` page lists every entry: date, ID, status, record key and the field names withheld.
- **Limit:** the log is public, so it shows *that* a record has a withheld field. It never shows the value.

## 7. Registered agents (decision D2)

- A registered agent is only the company's contact for legal papers. We never present it as owning, controlling or running the company.
- Kentucky records have no agent-type field, so `collector/privacy.py` shows an agent's name only when all three hold:
  1. the name carries a formal legal-entity designator (LLC, Inc., Corporation, Company, LP, LLP, PLLC, PSC, Ltd …);
  2. the rest of the name is either a **known commercial registered-agent firm** (`KNOWN_AGENT_FIRMS`, such as CT Corporation System, Corporation Service Company, Cogency Global, National Registered Agents) or **only initials or acronyms with no vowels** (such as "BTH Inc.");
  3. nothing suggests a person or an address ("c/o", "attn", Jr/Sr, "Esq", any digit).
- **Companies named after people are withheld:** "Jane Example PLLC", "John Example Services LLC", "Smith & Jones LLC", law and accounting firms named for partners, and industry names such as "Example Coal LLC".
- The Secretary of State is shown as such. **Everything else is withheld, including every uncertain case.** Add a firm to `KNOWN_AGENT_FIRMS` only when it is a commercial registered-agent business.
- Agent addresses are never kept.
- **Source links:**
  - The company name on a card is no longer itself a link to the state's page.
  - The link to the Kentucky SOS record stays, because guardrail 3 requires a source link. It is set apart and preceded by a warning: it is the state's page, not ours, and may show details we withhold, such as agents' names and addresses.
  - Evidence packs carry the same warning next to that source.

## 8. Requirement for Milestone 5 (engine exports)

Before `engine/export.py` (or anything built from `tpc.sqlite`) publishes a single file:

1. Every KY SOS record and every `ky_*` fact must pass through `collector/privacy.py` (`public_registry_record`, the `REGISTRY_PUBLIC_KEYS` allowlist, `agent_kind`). Today `ky_registered_agent` and the raw record would be exported as stored.
2. `site/records/suppressions.json` must be applied to the exported files: field and record scope, keyed by the same record keys.
3. `privacy.py check` (or an equivalent check) must run on the export and fail the build on any violation.
4. Tests must cover a company agent, an individual agent, a company named after a person, and a field suppression, all on the export path.

The engine stores agent names privately today. The store reads the live `registry.json`, so re-ingesting `ky_sos` after a filtered deploy overwrites those facts with null. Records no longer in the live file keep their old values until removed. This requirement does not change the engine; it gates its publication.
