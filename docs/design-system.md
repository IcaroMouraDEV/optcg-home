# Design System & UI Guidelines — optcg-home

This document defines the visual language, component conventions, and UX ergonomics for `frontend/`. Follow it for all UI work so pages built across different stages feel cohesive.

---

## 1. Frontend Stack & Foundations

- **Framework:** Next.js (App Router) + TypeScript (strict mode).
- **Styling & Primitives:** Tailwind CSS + `shadcn/ui` (Radix primitives) + `lucide-react` icons.
- **Charts & Visualizations:** Recharts (consistent theming via CSS variables).
- **Theme:** **Dark-first** (optimized for local game stores, tournament halls, and long analytical sessions), with clean light-mode support through semantic CSS variables (`--background`, `--surface`, `--surface-elevated`, `--border`, `--foreground`, `--muted-foreground`).
- **Typography:**
  - Clean sans-serif for UI chrome (`Inter` / `Geist Sans`).
  - Monospace (`JetBrains Mono` / `Geist Mono`) for canonical card IDs (`OP05-119`), decklist text import/export, and simulation seeds.
  - **Tabular numerals (`tabular-nums`) are mandatory** for all card counts, costs, power, counters, percentages, winrates, and currency values so columns and A/B diffs align cleanly.

---

## 2. OPTCG Semantic Color Tokens

Use dedicated tokens for the 6 official One Piece Card Game colors. Never rely on color alone — always pair color indicators with text labels, abbreviations, or icons for accessibility.

| OPTCG Color | Accent Token | Badge / Surface Guidance | Contrast Notes |
|---|---|---|---|
| **Red** | `#EF4444` (`red-500`) | Soft tint `red-500/15` + `red-400` border/text in dark mode | Solid badge uses white text |
| **Green** | `#22C55E` (`green-500`) | Soft tint `green-500/15` + `green-400` border/text in dark mode | Solid badge uses dark text (`#052E16`) |
| **Blue** | `#3B82F6` (`blue-500`) | Soft tint `blue-500/15` + `blue-400` border/text in dark mode | Solid badge uses white text |
| **Purple** | `#A855F7` (`purple-500`) | Soft tint `purple-500/15` + `purple-400` border/text in dark mode | Solid badge uses white text |
| **Black** | `#27272A` (`zinc-800`) | Distinct `zinc-400` border (`1px`) + `zinc-200` text | **Must never vanish against dark backgrounds**; always show a crisp light border |
| **Yellow** | `#EAB308` (`yellow-500`) | Soft tint `yellow-500/15` + `yellow-300` border/text in dark mode | Solid badge uses dark text (`#18181B`) |

- **Dual-Color Leaders:** Render as a crisp 50/50 split pill or paired color dots (never blend two colors into a muddy gradient).
- **Functional Status Tokens:**
  - Positive / Win / Added / Profit: `emerald-500`
  - Negative / Loss / Removed / Over-budget: `rose-500`
  - Warning / Small sample (`n < 10`) / Restricted card: `amber-500`
  - Neutral / Offline queued: `slate-400`

---

## 3. Two Ergonomic Modes

`optcg-home` serves two distinct user contexts. Match component density and interaction patterns to the mode:

### A. Analytical Desktop Mode
Used for: **Deck Analyzer (Stage 1), Goldfish Simulation (Stage 2), Collection & Portfolio (Stage 4), Meta Tracker (Stage 5), HOME Dashboard (Stage 6).**

- **Compact information density:** Favor high signal-to-chrome ratio, scannable tables, sticky headers, and side-by-side comparison panes.
- **Deck diffs:** Show added cards (`+N`, emerald) and removed cards (`-N`, rose) alongside stat deltas (curve shift, counter delta, probability delta).
- **Chart standards:**
  - Always label axes and units (`%`, `DON!!`, `BRL`/`USD`, `Cards`).
  - Display sample size (`n`) on match/meta stats and show an explicit warning badge when `n < 10`.
  - Show confidence intervals on Goldfish A/B comparisons.

### B. Tournament Mobile PWA Mode
Used for: **Match & Event Logging (Stage 3), quick deck reference at tournaments.**

- **One-handed speed:** Logging a round result must take as few taps as possible — prefer large segmented toggles (`1st / 2nd`, `Win / Loss`, `Life 0..5`, Leader quick-picker, loss-reason chips) over typing.
- **Touch targets:** Minimum `44x44px` interactive tap targets with generous spacing to avoid mis-taps between rounds.
- **Thumb-zone primary actions:** Place primary submit/save buttons in the lower viewport on mobile screens.
- **Offline transparency:** Show an explicit, unobtrusive sync status pill (`Synced`, `Offline · N pending`, `Syncing...`) whenever offline persistence is active.

---

## 4. Card Display & Artwork Fallback

Per project IP rules, card artwork is referenced via external `image_url` only and is **never** mirrored or self-hosted.

- Always render card thumbnails with `loading="lazy"` and fixed OPTCG card aspect ratio (`63 / 88`, ~`0.716`).
- Provide a clean skeleton state while loading and a **structured fallback card tile** (showing color accent bar, canonical `card_id`, name, cost, power, and counter) if `image_url` is null, slow, or fails to load.
- Avoid layout shifts (CLS) when card images load in grids or hover popovers.

---

## 5. Accessibility & Quality Baseline

- Maintain WCAG AA contrast across dark and light themes (pay special attention to `Black` and `Yellow` OPTCG tokens).
- Support keyboard navigation for decklist import/editing, modal dialogs, and match logging.
- Keep responsive breakpoints clean from `360px` mobile PWA up to `1440px+` widescreen analytical dashboards.
