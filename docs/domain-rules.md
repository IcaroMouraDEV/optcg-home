# OPTCG Domain Rules Reference — optcg-home

This document captures the One Piece Card Game (OPTCG) rules and mathematical invariants required for deck validation (Stage 0), hypergeometric probability analysis (Stage 1), Monte Carlo goldfish simulation (Stage 2), and matchup analytics (Stage 3+).

Consult this reference before implementing parsers, validators, probability formulas, or simulation engines.

---

## 1. Canonical Card Identification & Multi-Printing Split

- **Canonical format:** `<SET_CODE>-<CARD_NUMBER>` in uppercase with zero-padded 3-digit card numbers matching `^[A-Z]+[0-9]*-[0-9]{3}$` (e.g., `OP05-119`, `ST01-001`, `EB01-012`, `PRB01-001`, `P-001`).
- **Normalization:** Strip surrounding whitespace, normalize to uppercase, strip upstream printing suffixes (`_p1`, `_r1`, etc.) to derive canonical `card_id`, and reject malformed IDs.
- **Mechanical Identity (`Card`) vs. Printings (`CardPrinting`):**
  - Parallel arts, SPs, and reprints of the same mechanical card share one `Card` row (`card_id`) for deckbuilding, 4-copy limits, mechanical `DeckVersion` snapshots, and version diffs.
  - Each distinct artwork/reprint/rarity is stored as a `CardPrinting` row (keyed by upstream `(pack_id, raw_card_id)`) with its own `block_icon` and external `image_url`. Removed upstream printings are soft-deprecated (`is_active = false`) rather than hard-deleted so historical references remain intact.
  - Mixed artwork selections for a deck are stored separately in deck-scoped `DeckPrintingPreference` rows and projected non-mutatingly on read.
  - `CollectionItem` tracking (printing, rarity, language, condition, purchase price) is deferred to Stage 4 and builds directly on `Card` / `CardPrinting`.

---

## 2. Card Categories & Core Fields

| Category | Cost | Power | Printed Counter | Life | Notes |
|---|---|---|---|---|---|
| `Leader` | — | Yes | — | Yes | 1 or 2 colors; typically 5 Life (mono) or 4 Life (dual), with card-specific exceptions. Upstream `punk-records` encodes Leader life in the `cost` JSON field, which ingestion maps to `cards.life` (`cost = NULL`). |
| `Character` | Yes | Yes | Optional (`0`, `1000`, `2000`) | — | May have `trigger` text and multiple `types` / `attributes`. |
| `Event` | Yes | — | — | — | May have `[Counter]` effect text; **do not confuse Event counter effects with Character printed numeric `counter` values**. |
| `Stage` | Yes | — | — | — | May have `trigger` text; no power or printed counter. |

Non-playable `DON!!` entries from upstream datasets are excluded from `cards`.

---

## 3. Three-Tier Dynamic Deck Validation & Permissive Saving

Deck legality is **computed dynamically** on every parse and read against the currently active `FormatRuleset` snapshot (`effective_from <= now(UTC)` ordered by `effective_from DESC, created_at DESC`), rather than frozen at save time.

### Tier 1 — Parse & Catalog Existence (Hard Gate — Blocks Save with HTTP `422`)
1. Input size caps: maximum `65,536` UTF-8 bytes (`INPUT_TOO_LARGE`) and `500` non-empty lines (`LINE_LIMIT_EXCEEDED`).
2. Line syntax and positive quantity bounds (`1..50` per line, and `<= 50` after merging duplicate `card_id`s).
3. Non-empty decklist (`EMPTY_DECKLIST`, suppressed if syntax/quantity errors already exist).
4. Non-empty catalog (`CATALOG_EMPTY`) and every referenced `card_id` exists in `cards` with at least one active printing (`UNKNOWN_CARD_ID`).

### Tier 2 — Structural Invariants (`is_analysis_ready` — Permissive Save)
A deck passes Tier 2 (`is_analysis_ready = true`) when:
1. **Leader count (`INVALID_LEADER_COUNT`):** Exactly **1** `LEADER` card (not counted toward the 50 main-deck cards).
2. **Main deck size (`INVALID_DECK_SIZE`):** Exactly **50** non-Leader cards (`CHARACTER`, `EVENT`, `STAGE`). The 10-card DON!! deck is implicit.
3. **Copy limit (`COPY_LIMIT_EXCEEDED`):** Maximum **4** copies per canonical `card_id` across the main deck, unless `cards.max_copies_override` grants a Bandai Comprehensive Rules 5-1-2-4 exception (e.g., `"you may include as many copies of this card as you like"`, stored as `50`).

### Tier 3 — Regulation Format Legality (`is_legal` — Permissive Save)
Formats (`standard` = **Standard Regulation**, `extra` = **Extra Regulation**) are loaded from git-tracked immutable JSON manifests under `backend/data/formats/<format_code>/<version_label>.json` into append-only `format_rulesets` rows.

A deck passes Tier 3 (`is_legal = true`) iff `is_analysis_ready` is true, an active `FormatRuleset` exists (otherwise emits `FORMAT_RULESET_MISSING`), and all rules below pass across **both Leaders and main-deck cards**:
1. **Color compatibility (`COLOR_MISMATCH`):** When `leader_count == 1`, every main-deck card's `colors` must be a subset of the Leader's `colors`.
2. **Block rotation (`BLOCK_ROTATED`):** When `allowed_block_icons` is non-null (e.g., `Standard Regulation`), a card is legal if it is listed in `rotation_exempt_card_ids`, OR its distinct active printing `block_icons` set intersects `allowed_block_icons` (so future-block reprints keep older cards legal), OR its `block_icons` list is empty (fail-open for unmapped Promos; non-Promo cards missing `block_number` emit an ingestion warning). In `Extra Regulation`, `allowed_block_icons` is `null` (non-rotating).
3. **Bans & Restrictions (`CARD_BANNED`, `CARD_RESTRICTED`):** Respect per-card `max_copies` (`0` = banned, `1..3` = restricted).
4. **Pair bans (`PAIR_BANNED`):** Reject forbidden `(card_a_id, card_b_id)` combinations present together in the same deck (including Leader + main-deck card pairs).

Rule-breaking drafts (Tier 2 or Tier 3 violations) **can always be saved** as immutable `DeckVersion` snapshots and are flagged `is_legal: false` dynamically with every violation reason.

---

## 4. Decklist Text Format (Import / Export)

- **Canonical text format (OPTCGSim / Egman):**
  ```text
  1xOP05-060
  4xOP01-016
  4xOP05-067
  ```
- **Parser tolerance:** Strips UTF-8 BOM, handles CRLF/LF, accepts common community variations (`4xOP01-016`, `4 OP01-016`, `4x OP01-016`, `OP01-016 x4`, trailing card name comments such as `4xOP01-016 Nami`, blank lines, `#`/`//` comments, and `Leader:`/`Main Deck:` section headers), merges duplicate `card_id`s, and reports all 1-based line errors in one pass.
- **Canonical export & round-trip invariant:** Export outputs `Leader` entries first (sorted ascending by `card_id`), then non-Leader entries (sorted ascending by `card_id`), separated by `\n` with no trailing newline. Parsing a valid exported decklist yields the exact same `(card_id -> quantity)` mapping.

---

## 5. Opening Hand, Mulligan, Draw & DON!! Progression

These rules govern Stage 1 (hypergeometric probabilities) and Stage 2 (goldfish simulation):

- **Opening hand size:** **5** cards drawn without replacement from the 50-card main deck.
- **Mulligan rule:** Full-hand mulligan, at most **once**, before setting Life cards:
  - Shuffle all 5 cards back into the 50-card deck and draw 5 fresh cards (no partial mulligan, no card penalty).
  - Analytical impact: if a player mulligans whenever an independent opening-hand condition $E$ fails, the probability of achieving $E$ with mulligan is:
    $$P(E_{\text{mulligan}}) = 1 - (1 - P(E))^2$$
- **Life placement:** Placed face-down from the top of the deck equal to the Leader's `life` *after* the mulligan decision. (In Stage 2 goldfish simulation, deal `leader.life` cards out of the remaining 45-card library into the Life zone before Turn 1 draws so the simulated library accurately reflects cards locked in Life.)
- **Turn-by-Turn Draw & DON!! Rules (Going 1st vs Going 2nd):**

| Turn $T$ | Going 1st: Draw | Going 1st: Cards Seen | Going 1st: DON!! | Going 2nd: Draw | Going 2nd: Cards Seen | Going 2nd: DON!! |
|---|---|---|---|---|---|---|
| **T1** | **0 (skip draw)** | 5 | **1** | **+1** | 6 | **2** |
| **T2** | +1 | 6 | **3** | +1 | 7 | **4** |
| **T3** | +1 | 7 | **5** | +1 | 8 | **6** |
| **T4** | +1 | 8 | **7** | +1 | 9 | **8** |
| **T5** | +1 | 9 | **9** | +1 | 10 | **10** |
| **T6** | +1 | 10 | **10** (cap) | +1 | 11 | **10** (cap) |

- **Closed-form formulas ($T \ge 1$):**
  - Going 1st: $\text{cards\_seen}(T) = 5 + (T - 1)$, $\text{don}(T) = \min(10, 2T - 1)$
  - Going 2nd: $\text{cards\_seen}(T) = 5 + T$, $\text{don}(T) = \min(10, 2T)$

---

## 6. Statistical & Simulation Guardrails

- **Hypergeometric distribution (Stage 1):** Use `scipy.stats.hypergeom(M=50, n=target_copies, N=cards_seen)`. Support card groups (e.g., "any searcher") by summing distinct copies in the group without double-counting overlapping IDs.
- **Monte Carlo Goldfish (Stage 2):**
  - Use vectorized `numpy` operations with explicit `numpy.random.default_rng(seed)` for deterministic, reproducible tests.
  - Default to `>= 10,000` iterations; report confidence intervals (e.g., Wilson interval for proportions, t/bootstrap interval for means) on A/B deck comparisons.
  - Scope boundary: measure draw/curve consistency only — do not build a full game rules engine.
- **Matchup Sample Size (Stage 3+):** Flag matchup winrates with `< 10` recorded matches as low-sample warnings.
