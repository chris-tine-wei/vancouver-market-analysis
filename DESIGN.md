# DESIGN.md — Vancouver's Storefronts

The creative direction for this piece, extracted from decisions already made and
shipped. Named `DESIGN.md` rather than a dated file because the Design and
Iteration Principles in `README.md` refer to it by that name, and because it is a
living standard rather than a dated artefact.

Everything below is a rule that is already in the build. Where a rule has a cost,
the cost is stated. Nothing here is aspirational.

---

## 1. What the piece is

A report with a map in it, not a map with a report attached.

The deliverable is an argument: commercial zoning predicts where shops open,
household income predicts which ones stay open. The map exists to let a reader
check that argument against a specific place. Every design decision resolves in
favour of the argument being followed and verified, not in favour of the map
being explored for its own sake.

**The audience** is an urban planner or analyst who is interested in the question
but does not know Vancouver's neighbourhoods. This is the single most
consequential assumption in the file. It is why the map carries built-in
annotations, why neighbourhood labels are always on, and why no sentence assumes
the reader can place Commercial Drive or Shaughnessy from the name alone.

---

## 2. Colour

### The rule

**Colour says which question a variable answers, not which variable it is.**

| Family | Hex ramp ends | Answers |
|---|---|---|
| Terracotta | `#f4e5d6` → `#59271d` | where retail **is** — predicted score, actual shops, zoning, density |
| Slate | `#e5edf3` → `#264961` | whether retail **survives** — vacancy, household income |
| Olive | `#f0eee0` → `#464d2e` | neither — transit service |
| Diverging | `#264961` → `#f2efe6` → `#59271d` | where the model is **wrong** — residual |

The diverging ramp is built from the two sequential families rather than from a
stock scheme, so it belongs to the system: cool means fewer shops than predicted,
warm means more, and the neutral middle is the page's own paper colour.

### Why vacancy and income share a family

They are the same question. Income is the only input that predicts survival, and
vacancy is survival measured. Giving them one family is the argument stated in
colour: when a reader switches between those two layers and the hue does not
change, the page is telling them these two maps are about one thing. Giving each
variable its own hue would be decorative — it would encode identity, which the
legend already states, instead of meaning.

### What the ramps must satisfy

Each ramp is monotonic in CIELAB L\*, and stays correctly ordered under
simulated deuteranopia and protanopia. Ordering is the only property the data
depends on; hue discrimination is not required, because **only one ramp is ever
on screen at a time**. That constraint is what makes three families affordable.

### Selection is not a colour

Selected and compared tracts are drawn as a **cased line** — a 5px white casing
under a 1.9px near-black core — never a coloured outline. Both sequential ramps
run from near-white to near-black, so no single hue stays visible across a whole
ramp. A green or orange selection box disappears on exactly the tracts a reader
most wants to select. The cased line reads on every fill in every layer.

Comparison uses the same core stroke, differentiated by a dash pattern rather
than a second colour.

---

## 3. Type

| Role | Face | Notes |
|---|---|---|
| Display, headings, subtitle | Lora (serif), 600 | `letter-spacing: -.015em`; `-.032em` at h1 |
| Body, UI, map labels | Source Sans 3 | 16px base, 1.5 line height |
| Report body | Lora | measured at 60–72 characters |

Two families, no third. The serif carries the editorial register that separates
this from a dashboard; the sans carries everything functional.

### Line breaking is a design decision, not a default

- `text-wrap: balance` on short display lines, so a heading never strands one
  word on its own line.
- `text-wrap: pretty` on body copy, which removes most runts at no cost.
- `hyphens: manual` — no automatic hyphenation in the report. Broken words read
  as a printing accident on screen.
- Non-breaking spaces bind every number to the thing it counts (`8,169 units`,
  `p 0.38`, `49.25°N`). A figure split across a line break makes a reader
  re-read the sentence. These are applied to markup only, never inside `<script>`
  or `<style>`.

### Minimum sizes

No visible text below 11px. Map labels hold a true 13px (titles) and 11.5px
(values) at every zoom level — they are rescaled in viewBox units on each view
change, so zooming never grows or shrinks the type.

---

## 4. The map

### Projection

Equirectangular with x scaled by cos(49.25°N). At city scale this is
indistinguishable from a conformal projection, and it means the page ships no
projection library. **Every area figure behind the numbers was computed in
EPSG:3347**, not from the drawn geometry. EPSG:3005 (BC Albers) is the
conventional choice for a BC map and was considered; it would change nothing a
reader can see at this extent.

### No basemap

There are no tiles, no token, no network call. The geometry is inline SVG. The
file opens from disk, works offline, and will still work in five years. A
basemap would add streets a reader does not need in order to compare one tract's
zoning share to another's, and would add a dependency that can be revoked.

The cost: a reader cannot orient from street names. That cost is paid for by
§5 below.

### The frame takes the shape of the city

Vancouver is a fixed shape, so the map frame is given the data's own aspect
ratio. No part of the map area is spent on empty background. The frame is
centred in its column rather than left-aligned, so the leftover space is
symmetric.

### Classification

Manual class breaks, chosen for roughly even class counts and round, readable
values — not quantiles, which produce breaks nobody can repeat, and not equal
intervals, which collapse skewed distributions into one class. The model-error
ramp is centred on 1.0 with symmetric breaks, because the midpoint has a real
meaning (the model was exactly right) that an automatic method would not find.

### Missing data is two different things, drawn two different ways

- **Hatched** (`url(#no-records)`) — no storefronts surveyed in this tract.
- **Flat tone** (`#ded7c6`) — storefronts surveyed, too few to rate.

Collapsing these into one grey would let a reader read absence of retail as
absence of data, or the reverse. 22 tracts are the first; 23 are the second.

### Controls sit outside the frame

Zoom and reset are a static row beneath the map, not floating buttons over it.
Overlaying controls on a choropleth hides the data at exactly the corner a
reader is likely to be reading.

---

## 5. Orientation for a reader who does not know Vancouver

This is the load-bearing accommodation for the stated audience.

- **Neighbourhood labels are always on**, with a paper-coloured stroke under
  them (`paint-order: stroke`) so they survive any fill beneath.
- **Two annotations per primary layer**, anchored on a real tract and captioned
  with a figure computed at build time, never typed. They name the extreme at
  each end — Fairview Slopes at 92% zoned, Shaughnessy at 1.0% — so a reader
  learns the range and a place name in one glance.
- An annotation **disappears when its tract leaves the view**. A leader line
  running off-frame to a label nobody can see is worse than no label.
- Annotation positions are **measured after drawing** (`getBBox()`) and slid
  back inside the frame. Estimating from the offset cannot work: the value line
  is longer than the title and set at a different size.

---

## 6. Reading structure

### Three depths, one document

`Findings only` / `Add the evidence` / `Everything` toggle which evidence
sections are open — roughly 800, 2,800 and 3,700 words. The reading-time
estimate is computed from the words actually on screen, not promised.

This is progressive disclosure applied to an argument rather than to a UI: a
reader who wants the conclusion is not made to scroll past the robustness
checks, and a reviewer who wants the robustness checks does not have to be sent
a different file.

### The map follows the text

Above 1100px the map pins to the left while the argument scrolls past it, so the
evidence is still on screen when a sentence refers to it. As a section scrolls
into view the pinned map switches to the layer that section is about. That
coupling is the entire justification for pinning it; without it the sticky map is
just a thing that does not move.

Below 1100px the layout collapses to one column and the map unpins, because
sticky costs more than it gives on a short viewport.

### The contents rail is built from the headings

It cannot drift from the document, because it is generated from the document.
Scroll-spy marks the current section with `aria-current`.

### The walkthrough is a menu, not a corridor

Its seven steps are **named**, not dotted, and each name is a button that jumps
straight to that step. A reader at step 1 can see whether step 5 is worth
reaching. The names match the layer tabs above the map (Zoning, Actual shops,
Vacancy, Model error), so the step and the thing it draws carry one name.

A progress dot asks for a commitment before showing what is being committed to.
A labelled step does not.

### Four layers carry the argument; four more are available

Zoning, actual shops, vacancy and model error are the argument. Density, income,
transit and the composite score are there to be *checked*, not browsed, so they
start folded behind `More layers`. Anything that selects a folded layer — the
walkthrough, a shared link — unfolds the group first, so the pressed button is
never hidden from the person who pressed it.

---

## 6b. Tables state their own denominator

Any table that ranks places must say what it divides by, in the column header,
because the choice of denominator is usually the whole argument. The take-up
table reports businesses **per km² of commercially zoned land**, not per km² of
tract, and the surrounding prose says why the two answer different questions.

A flag on a figure goes on the **cell**, not the row, when it is the figure that
is notable rather than the place. A cell with no reliable value says *not rated*
and the caption says what the threshold was; it never shows a dash, a zero or a
blank, all of which read as data.

## 7. Interaction

Every interaction must do work. The page has no animation, no hover flourish, no
transition that exists to feel responsive.

- **Selecting a tract** shows its figures *and* its 95% Wilson interval, so a
  reader cannot mistake a rate from 38 units for a rate from 400.
- **The scatter is linked both ways** — click a point, select the tract; select
  a tract, highlight the point.
- **Glossary terms are inline buttons**, defined on hover and on focus. Scrolling
  dismisses a hovered tip, but never a focused one: a keyboard user would lose
  the definition the moment the browser scrolled the term into view.
- **URL state** carries layer and tract, so a link opens on a specific claim.
  In a sandboxed or `srcdoc` iframe `replaceState` throws `SecurityError`, so URL
  state degrades to off rather than erroring on every click.
- **The download button writes CSV and GeoJSON from what the page is already
  holding**, so the published figures and the downloadable ones cannot drift.

---

## 8. What this piece deliberately is not

- Not dark-mode. `color-scheme: light` is declared. A warm paper ground is the
  editorial register; a second theme would be two palettes to keep honest for no
  gain to the argument.
- Not a dashboard. No KPI tiles beyond the three headline findings, no filters,
  no cross-highlighting grid.
- Not scrollytelling. The walkthrough is seven explicit steps a reader advances,
  not a scroll-driven sequence that takes the scrollbar away from them.
- Not gradient, glass, purple, cyan, or icon-tile-above-heading. The palette is
  derived from the data's own requirements and the page is otherwise paper,
  rules and type.

---

## 9. Verification is part of the design

Two scripts are a standing condition of any visual change, not a QA step:

- `verify_published_figures.py` — re-derives all 67 figures from
  `data/tracts_v6.gpkg`, plus 17 guards against stale values from
  superseded versions reappearing in prose.
- `check_rendering.cjs` — drives a real browser: every tract renders,
  every layer uses at least four classes, annotations stay inside the frame at
  every zoom on every layer, selection draws a cased line, controls do not cover
  the map, nothing overflows at 390px.

A design decision that cannot survive both is not shipped.

---

## 10. Open questions

- The contents rail is cut to `14vh` of scrollable height so the enlarged map
  fits the sticky column on a 900px-tall screen. It still scrolls and still
  scroll-spies, but shows roughly four entries at once instead of seven. If the
  rail turns out to matter more than the extra map, that trade reverses.
- There is no distribution strip under the legend. A reader can see which class
  a tract is in but not how crowded that class is.
- There is no scale bar. At a fixed city extent it adds little, but zoom makes
  that argument weaker.
- Arrow-key movement between adjacent tracts is unbuilt. Keyboard users can
  reach tracts through the search field, which is slower.
