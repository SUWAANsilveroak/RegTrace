# RegTrace regulatory assumptions and research note

Last updated: 2026-12-29.

This note records which temporal rules in RegTrace come from RBI primary sources and which are assumptions built into the software. It is a working research note, not legal advice.

## Provenance labels

- **VERIFIED-USER**: the project owner read the official RBI page and reported the wording. A web search corroborated it, but the verbatim clause was not independently read.
- **READ-DIRECTLY**: the official RBI page was read directly while preparing this note.
- **UNVERIFIED**: reported or inferred, with no primary text seen.
- **ASSUMPTION**: a rule built into the software with no regulatory source.

## 1. Four concepts that stay separate

| # | Concept | Meaning | Modelled today? |
|---|---|---|---|
| 1 | Instrument commencement | The instrument's own dates: `issued_on`, scheduled `default_start`, and whether early implementation is allowed. | Yes (`InstrumentTerms`) |
| 2 | Bank-specific early implementation | The date a given bank chose to start applying the whole instrument, when the instrument allows it. | Yes (`AdoptionStatus`, `effective_date`, `is_in_force`) |
| 3 | Transaction-level applicability | Whether the instrument governs a specific transaction (arrangement, commitment), which can depend on the transaction's own date. | No |
| 4 | Transitional treatment | Rules saying which regime (old or new) governs transactions made before, between or after the key dates. | No |

Concept 2 only moves the bank's start date. It does not say which transactions are covered (concepts 3 and 4).

## 2. Primary-source findings

| Instrument | Reference / issued | Wording | Status |
|---|---|---|---|
| Investment in AIF Directions, 2025 | RBI/DOR/2025-26/138, 29 Jul 2025 | Paragraph 2: in force from 1 January 2026, or an earlier date decided by a regulated entity under its internal policy. | VERIFIED-USER |
| Co-Lending Arrangements Directions, 2025 | RBI/DOR/2025-26/139, 6 Aug 2025 | Paragraph 2: the same earlier-date provision. | VERIFIED-USER |
| KYC (2nd Amendment) Directions, 2025 | RBI/2025-26/75, 14 Aug 2025 | "These directions shall come into force with immediate effect." No earlier-implementation wording and nothing retroactive. | READ-DIRECTLY |
| Non-Fund Based Credit Facilities | reported as issued 6 Aug 2025, commencement 1 Apr 2026 | Not found. The closest document found is Commercial Banks - Credit Facilities Directions, 2025 (RBI/DOR/2025-26/154, 28 Nov 2025), which defaults to immediate effect. | UNVERIFIED (possibly a different document) |
| KYC amendment of 12 Jun 2025 | RBI/2025-26/51 | The document could not be fetched (CAPTCHA). Web summaries say immediate effect. | UNVERIFIED |

Consequences:

- `early_adoption_allowed` is instrument-specific, which the model already assumes.
- For "immediate effect" instruments (the KYC amendments seen), early implementation is moot.
- In both verified instruments the effective date is the date the regulated entity decides under its internal policy, if earlier than the scheduled date. RegTrace's `AdoptedOn` records the bank's implementation date. Whether "decided under internal policy" means a decision date or an implementation date is unresolved.

## 3. Transitional provisions (concept 4)

### Co-Lending Arrangements Directions, 2025

The Directions distinguish arrangements by when they were entered into, relative to the bank's effective date:

- New arrangements entered into after the bank's effective date must comply with the Directions.
- Existing arrangements (executed before the Directions were issued) and new arrangements entered into before the bank's effective date remain under the extant regulations.

Provenance: the distinction is VERIFIED-USER. The two points above are a reading of a search summary of the RBI text, not a verbatim quotation. Paragraph numbers and exact wording are not yet recorded.

### Investment in AIF Directions, 2025

Transitional provisions exist for commitments made before the effective date. Secondary sources say new commitments after the effective date follow the revised Directions, and earlier commitments follow transition rules. The actual provisions are not recorded and remain unresolved until the verbatim paragraphs are added.

### Common point

For both instruments, the cut-off between old and new treatment moves with the bank's chosen effective date, not only with the instrument's scheduled date.

## 4. Architectural observation (not acted on)

Instrument-level effective dates alone may not decide whether a regulation applies to a specific transaction.

`is_in_force(terms, adoption, as_of)` answers whether the instrument has taken effect for this bank on this date (concepts 1 and 2). That is necessary but not sufficient. A full answer may also need:

- the transaction date (concept 3), and
- the transitional rule connecting it to the bank's effective date (concept 4).

For clause versions, `applicable_version(versions, as_of, adoptions)` may return the new text for an `as_of` after the effective date, while for a transaction entered earlier the old (extant) text may still govern. `as_of` may therefore not be the only temporal key, and a second date axis (transaction date) may be needed.

There is no design or code for this yet.

## 5. What is verified and what is unresolved

### Verified from primary RBI sources

- The AIF and Co-Lending Directions both permit commencement from 1 January 2026 or an earlier date decided by the regulated entity (paragraph 2 of each). Verified by the project owner.
- Co-Lending distinguishes arrangements entered into before and after the bank's effective date. Verified by the project owner.
- The KYC 2nd Amendment 2025 takes effect immediately, with no early-implementation or retroactive wording. Read directly.

### Unresolved

1. **Implementation before the issue date.** No evidence either way. Software assumption (ASSUMPTION): a recorded adoption date earlier than `issued_on` is clamped to `issued_on`.
2. **Retroactive `default_start`** (an instrument whose own commencement precedes its issue date). No evidence found. The software accepts it without validation (ASSUMPTION). This is not a claim of legal validity.
3. **Reject versus clamp for a pre-issuance adoption date.** This is a data-integrity design question, separate from the law. Rejecting with `InvalidAdoptionDate` is the leading option, because a typo in the year currently produces a silently wrong, earlier start. A decision is pending, and no code has changed. Open compliance questions:
   - Q1: can an RBI amendment take effect before its issue date?
   - Q2: is a recorded implementation date before the issue date a data error?
4. **Verbatim transitional text** of the AIF and Co-Lending Directions (section 3).
5. **Unverified items:** the Non-Fund Based Credit Facilities details, the 12 June 2025 KYC text, and the hand-traced "RBI/2026-27/311" wording.
6. **"Decided under internal policy"**: decision date or implementation date.
7. **Transaction-level applicability and transitional treatment** are not modelled. Whether and how to model them is undecided.

## 6. Where the assumptions live in the code

- `services/api/regtrace/temporal.py`: `effective_date` (the `issued_on` clamp is marked as a business assumption in a code comment), `is_in_force`.
- `services/api/regtrace/clauses.py`: clause versions, whose validity is derived per bank from the instruments' effective dates and so inherits assumptions 1 and 2.
