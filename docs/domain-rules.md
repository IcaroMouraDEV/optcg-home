# OPTCG Domain Rules Reference — optcg-home

This document captures the One Piece Card Game (OPTCG) rules and mathematical invariants required for deck validation (Stage 0), hypergeometric probability analysis (Stage 1), Monte Carlo goldfish simulation (Stage 2), and matchup analytics (Stage 3+).

Consult this reference before implementing parsers, validators, probability formulas, or simulation engines.

---

## 1. Canonical Card Identification

- **Canonical format:** `<SET_CODE>-<CARD_NUMBER>` in uppercase with zero-padded 3-digit card numbers (e.g., `OP05-119`, `ST01-001`, `EB01-012`, `PRB01-001`, `P-001`).
- **Normalization:** Strip surrounding whitespace, normalize to uppercase, and reject/flag malformed IDs.
- **Reprints & Alternate Arts:** Parallel arts, SPs, and reprints of the same mechanical card share the same canonical `card_id` for deckbuilding and 4-copy limits. Collection items (`CollectionItem`) may track printing/rarity/language/condition separately while referencing the canonical `card_id`.

---

## 2. Card Categories & Core Fields

| Category | Cost | Power | Printed Counter | Life | Notes |
|---|---|---|---|---|---|
| `Leader` | — | Yes | — | Yes | 1 or 2 colors; typically 5 Life (mono) or 4 Life (dual), with card-specific exceptions |
| `Character` | Yes | Yes | Optional (`0`, `1000`, `2000`) | — | May have `trigger` text and multiple `types` / `attributes` |
| `Event` | Yes | — | — | — | May have `[Counter]` effect text; **do not confuse Event counter effects with Character printed numeric `counter` values** |
| `Stage` | Yes | — | — | — | May have `trigger` text; no power or printed counter |

---

## 3. Deck Construction & Legality Invariants

Every valid deck snapshot (`DeckVersion`) must satisfy:

1. **Leader count:** Exactly **1** `Leader` card (not counted toward the 50 main-deck cards).
2. **Main deck size:** Exactly **50** non-Leader cards (`Character`, `Event`, `Stage`). The 10-card DON!! deck is implicit.
3. **Copy limit:** Maximum **4** copies per canonical `card_id` across the 50-card main deck (unless a card's official rules text explicitly grants an exception — default invariant is strictly `<= 4`).
4. **Color compatibility:** Every main-deck card's `colors` must be a subset of the Leader's `colors`.
5. **Banlist legality:** Enforce official banlist/restrictions sourced from `optcg-knowledge` (banned = 0 copies; restricted quantities or banned leader/card pairs respected).

---

## 4. Decklist Text Format (Import / Export)

- **Canonical text format (OPTCGSim / Egman):**
  ```text
  1xOP05-060
  4xOP01-016
  4xOP05-067
  ```
- **Parser tolerance:** Accept common community variations (e.g., `4 OP01-016`, `4x OP01-016`, trailing card name comments such as `4xOP01-016 Nami`, blank lines, or section headers) while reporting clear line-level errors for unrecognized lines or unknown `card_id`s.
- **Round-trip invariant:** Parsing a valid exported decklist must yield the exact same Leader and `(card_id -> quantity)` mapping.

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
