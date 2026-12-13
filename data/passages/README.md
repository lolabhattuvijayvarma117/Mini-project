# Jyoti Knowledge Passages (`data/passages/`)

Each `.jsonl` file in this directory represents one curated knowledge source (one JSON object per line).

## Schema

Every line must be valid JSON with these fields:

| Field | Type | Description |
|---|---|---|
| `id` | string | Unique ID (`P0001...` for new passages; `R01`–`R100` / `T01`–`T12` for built-in owner rules) |
| `type` | string | `"rule"`, `"classical"`, or `"modern"` |
| `topic` | string | Primary topic (`career`, `relationships`, `home`, `travel`, `money`, `personality`, `education`, `children`, `friends`, `spirituality`, `change`, `communication`, `general`, `transit`) |
| `planet` | string | Primary planet (`Sun`, `Moon`, ..., or `""`) |
| `sign` | string | Zodiac sign (`Aries`..`Pisces`, or `""`) |
| `house` | int \| null | House number `1..12` or `null` |
| `nakshatra` | string | Nakshatra name or `""` |
| `dasha_lord` | string | Vimshottari dasha lord or `""` |
| `condition` | string | Optional chart condition using `rules.csv` syntax (e.g. `house:Sun == 10`) |
| `text_en` | string | Verified English text (required) |
| `text_hi` | string | Devanagari Hindi translation (required when eligible in Hindi) |
| `source_title` | string | Exact book/source title (**required** for `classical` passages; leave `""` if none) |
| `source_author` | string | Author or translator name (or `""`) |
| `source_locator` | string | Chapter / verse locator (**required** for `classical` passages; e.g. `Ch. 24, v. 12`) |
| `source_url` | string | Canonical URL if available (or `""`) |
| `license` | string | One of: `"public-domain"`, `"cc-by"`, `"owner-written"`, `"licensed"` |
| `license_note` | string | Short explanation of provenance / permission |
| `verified` | bool | `true` only after human verification; `false` entries are ignored by retrieval |

*(Optional fields `eligible_hi: false` or `languages: ["en"]` may be used for English-only entries where `text_hi` is empty.)*

## Rules for Adding New Passages

1. **Accepted licences only:** `"public-domain"`, `"cc-by"`, `"owner-written"`, or `"licensed"`. Do **not** copy text from copyrighted books, blogs, or commercial astrology websites.
2. **Never invent citations:** Only enter `source_title`, `source_author`, `source_locator`, and `source_url` from a real edition you inspected yourself.
3. **One file per source:** e.g. `bphs_public_domain_translation.jsonl`, `modern_notes.jsonl`.
4. **Verify and rebuild:**
   ```bash
   python scripts/validate_passages.py
   python scripts/build_index.py
   ```
   Unverified entries (`verified: false`) are never indexed or shown to users.
