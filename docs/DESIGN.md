# Rebate RAG: Design

This file says how the Rebate RAG page looks, moves and behaves. `SPEC.md` says what the system does. If the two disagree about the interface, follow this file. If they disagree about data, eligibility, retrieval or answers, follow `SPEC.md`.

Save this file as `docs/DESIGN.md` and add this line to `CLAUDE.md`:

```markdown
- Building or changing anything in app/? Read docs/DESIGN.md first.
```

## 1. What to build

One web page with two panels side by side. The dark panel is **Find programs** (eligibility). The light panel is **Ask a question** (RAG, retrieval-augmented generation). Picking a side widens it to show its form. Submitting shows the result in the same place.

One house is drawn across the line between the panels: lit windows on the dark side, a blueprint on the light side. The house stays centered on the line as the line moves.

### Stack

- FastAPI serves one static page and a small JSON API.
- Plain HTML, CSS and JavaScript. No React, no Streamlit, no build step, no CSS framework.
- Python in `app/` calls `service.py` only, as `SPEC.md` requires. JavaScript never decides eligibility.

```
app/
├── main.py            # FastAPI: serves the page, JSON routes, calls service.py only
└── static/
    ├── index.html     # all markup, both house drawings inline
    ├── styles.css     # tokens, layout, motion
    ├── app.js         # state, rendering, API calls
    └── fonts/         # Instrument Sans, self-hosted so the page works offline
```

Run it with `uv run uvicorn app.main:app --reload`.

## 2. States

One number holds the state. Everything on screen is worked out from it.

| Value | Name | Wide panel | Shows |
| --- | --- | --- | --- |
| 0 | `START` | neither, equal split | Both titles and short descriptions |
| 1 | `FIND_FORM` | dark | Household form |
| 2 | `ASK_FORM` | light | Question box |
| 3 | `FIND_RESULTS` | dark | Program cards |
| 4 | `ASK_ANSWER` | light | Cited answer |

```mermaid
stateDiagram-v2
    [*] --> START
    START --> FIND_FORM: pick dark panel
    START --> ASK_FORM: pick light panel
    FIND_FORM --> FIND_RESULTS: Show my programs
    FIND_RESULTS --> FIND_FORM: Edit
    ASK_FORM --> ASK_ANSWER: Get an answer, or a sample question
    ASK_ANSWER --> ASK_FORM: Ask something else
    FIND_FORM --> ASK_FORM: pick light panel
    FIND_RESULTS --> ASK_FORM: pick light panel
    ASK_FORM --> FIND_FORM: pick dark panel
    ASK_ANSWER --> FIND_FORM: pick dark panel
    FIND_FORM --> START: Close
    ASK_FORM --> START: Close
    FIND_RESULTS --> START: Close
    ASK_ANSWER --> START: Close
```

Rules:

- A panel that is not wide is one click target. Cover it with a real `<button>` whose `aria-label` is the panel's title. A wide panel has no such button, so clicks inside a form do nothing unexpected.
- Form entries and the question are kept when the visitor switches sides or closes a panel.
- Close exists in the page only in states 1 to 4.

## 3. Tokens

```css
:root {
  /* dark side */
  --dark-center: #2C2C2C;      /* gradient center, at the split line */
  --dark-edge: #000000;
  --dark-text: #FFFFFF;
  --dark-text-2: #D0D0D0;
  --dark-text-3: #B8B8B8;      /* dates, footer */
  --dark-field: #111111;
  --dark-card: #121212;
  --dark-card-off: #0A0A0A;    /* a program nobody can apply to */
  --dark-line: #5C5C5C;        /* card border */
  --dark-control: #7A7A7A;     /* field, Close ring, dashed card border */
  --amber: #FFB84D;            /* lit windows, main button, links */
  --on-amber: #141414;

  /* light side */
  --light-center: #D7D7D7;
  --light-edge: #FFFFFF;
  --light-text: #141414;
  --light-text-2: #3D3D3D;
  --light-control: #6B6B6B;    /* field, Close ring */
  --light-line: #B5B5B5;
  --light-line-strong: #8A8A8A;
  --blue: #1F47C9;             /* blueprint, main button, links, citations */
  --on-blue: #FFFFFF;

  --focus: #6CA8FF;
  --ease: cubic-bezier(0.065, 0.434, 0.58, 1);
  --move: 250ms;
  --house: min(320px, 22vw, 38vh);   /* width of ONE half of the house */
}
```

Amber belongs to the dark side and blue to the light side. Never swap them, and add no other accent color.

### Type

Instrument Sans, weights 400, 500, 600 and 700, falling back to `"Helvetica Neue", Arial, sans-serif`.

| Use | Size / line height | Weight | Letter spacing |
| --- | --- | --- | --- |
| Start titles | `clamp(40px, 4.2vw, 56px)` / 1.02 | 600 | -0.03em |
| Form titles | 44px / 1.08 | 600 | -0.025em |
| Results title | 40px / 1.08 | 600 | -0.025em |
| Question, on the answer screen | 28px / 1.2 | 600 | -0.015em |
| Title in a narrow panel | 26px / 1.15 | 600 | -0.01em |
| Answer text | 24px / 1.45 | 400 | 0 |
| Program name | 22px / 1.25 | 600 | 0 |
| Product name | 18px / 1.4 | 700 | 0 |
| Body, labels, buttons | 17px / 1.5 | 400, 500, 700 | 0 |
| Details and dates | 15px / 1.5 | 400 | 0 |
| Badges, footer | 14px / 1.5 | 600 or 700, 400 | 0 |

### Shape

- Fields and main buttons: 10px corners. Cards: 14px. Badges: fully round.
- Fields 54px tall. Main buttons at least 56px. Every other control at least 44px.
- No shadows. The only gradients are the panel light and the hover glow.

## 4. Layout

The page fills the window: a row of two panels, then a black footer.

```css
.page  { min-height: 100vh; display: flex; flex-direction: column; background: #000; }
.split { flex: 1 1 auto; display: flex; }
.panel { position: relative; flex: 1 1 0; min-width: 0; overflow: hidden;
         transition: flex-grow var(--move) var(--ease); }
.panel.is-wide { flex-grow: 3.5; }        /* 78% of the width; the other keeps 22% */
.panel-dark  { background: radial-gradient(circle farthest-side at 100% 60%, var(--dark-center), var(--dark-edge)); }
.panel-light { background: radial-gradient(circle farthest-side at 0% 60%, var(--light-center), var(--light-edge)); }
```

The light in each panel is centered on the split line, so it seems to come from where the sides meet.

### Content position on desktop

`--house` is the width of one half of the house, so content always clears the drawing.

| Screen | Left | Width | Top padding |
| --- | --- | --- | --- |
| Start, dark | 64px | `min(300px, 100% - var(--house) - 88px)` | `clamp(96px, 21vh, 190px)` |
| Start, light | `var(--house) + 52px` | `min(300px, 100% - var(--house) - 76px)` | same |
| Household form | 64px | `min(600px, 100% - var(--house) - 144px)` | 112px |
| Program cards | 64px | `min(610px, 100% - var(--house) * 1.2 - 100px)` | 96px |
| Question box | `var(--house) + 72px` | `min(620px, 100% - var(--house) - 144px)` | 112px |
| Answer | `var(--house) * 1.2 + 40px` | `min(600px, 100% - var(--house) * 1.2 - 110px)` | 96px |
| Narrow panel title | 64px dark, 32px light | the rest | 112px |

Wrap each calculation in `calc()`. The product name sits at 64px from the left and 32px from the top of the dark panel in every state.

### House

- Each half sits at the bottom of its panel, against the split line: `right: 0` on the dark side, `left: 0` on the light side, `width: var(--house); height: auto`.
- In states 3 and 4, scale **both** halves to 1.2 so they stay lined up. Transform origin is `100% 100%` on the dark half and `0 100%` on the light half.
- Both drawings are decoration: `aria-hidden="true"`.
- The full drawings are in section 9.

### Hover glow

A 710px circle centered on the split line at the bottom of each panel, behind the house. Amber on the dark side, blue on the light side, fading to transparent. Opacity 0, rising to 0.16 (dark) or 0.12 (light) while that panel is hovered or its button has keyboard focus.

### Small windows, 960px and under

- The panels stack, dark on top. A panel that is not wide is as tall as its content, at least 112px.
- Hide the house.
- Content uses the full width with 20px side padding.
- Nothing scrolls sideways at 390px.

## 5. Screens and copy

Use this copy as written.

### Start

| Panel | Title | Text |
| --- | --- | --- |
| Dark | Find programs | Enter your ZIP code, household size and income. See what you can get, and why. |
| Light | Ask a question | Get answers from official program documents, with every source shown. |

Footer, in every state: "Not an official PG&E tool" on the left, "Data last refreshed [date]" on the right. The date is the latest finished ingest run.

### Household form

Title: **Tell us about your home**. Four fields in two columns, 24px apart, falling to one column when each would be under 230px.

| Label | Control | Values |
| --- | --- | --- |
| ZIP code | Text, 5 digits, `inputmode="numeric"` | |
| Electric utility | Select | PG&E, Another utility. Filled in from the ZIP code; the visitor can change it |
| People in your household | Select | 1 to 8 |
| Yearly income before taxes | Select | Up to $40,000; $40,001 to $60,000; $60,001 to $80,000; $80,001 to $100,000; Over $100,000 |

Main button, amber: **Show my programs**. The income ranges are a starting point. `SPEC.md` still lists the income format as an open question, so read the ranges from the API or config, not from the HTML.

### Program cards

Title: **Programs for your home**. Under it, a summary such as "3 people, $40,001 to $60,000, ZIP 94110" and an **Edit** link-style button.

Each card, top to bottom:

1. Program name, with the status badge on the right
2. One sentence on what the program gives
3. The verdict, in bold
4. Why: the rule and its number, such as "The income limit for 3 people is $68,300 a year."
5. A link on the left and a date line on the right, such as "Limits valid through May 31, 2027" or "Fully reserved since Feb 24, 2026"

| Verdict from the API | Text |
| --- | --- |
| `qualifies` | You qualify on income |
| `may_qualify` | You may qualify |
| `over_limit` | Your income is over the limit |

`may_qualify` is for an income range that straddles the program's limit.

| Status | Badge | Card |
| --- | --- | --- |
| `open` | Solid amber, dark text: Open | Solid border |
| `waitlist` | Amber outline, white text: Waitlist | Solid border |
| `fully_reserved` | Grey outline, white text: Fully reserved | Dashed border, darker background, no Apply link |
| `closed` | Grey outline, white text: Closed | Dashed border, darker background, no Apply link |

Show open programs first. A card with no Apply link points to the official notice instead: "Read the notice".

For a home outside PG&E territory, show one message and no cards: "Rebate RAG only covers homes with PG&E service for now, so there are no programs to show."

### Question box

Title: **What do you want to know?** A three-line text box labeled "Your question", then the main button, blue: **Get an answer**.

Below, "Try one of these" with sample questions as link-style buttons. Picking one asks it straight away:

- Can I still get a HEEHRA rebate for a heat pump?
- Who can use Energy Savings Assistance?

### Answer

- The visitor's question is the title, with **Ask something else** under it.
- The answer in 24px text. Each citation is a bold blue `[1]` that links to its source below.
- **Sources**: one row each with the number, the title as a link, then publisher and status date.
- Last line: "Confirm with the program before you buy equipment."

When the API returns `answerable: false`: "I don't know. The program documents I have don't answer that." followed by a link to the program's official page. Show no Sources list.

### Loading, empty and error

The prototype does not draw these. Build them in the same style.

| Case | What happens |
| --- | --- |
| Waiting | The panel stays on its form, the button is disabled and reads "Checking programs" or "Finding an answer". Announce it with `aria-live="polite"` |
| No matching programs | "No programs in our list match your home right now." with the Edit button |
| Server or model error | Stay on the form, keep the entries, and show above the button: "Something went wrong on our side. Your answers are still here, so please try again." |
| Missing or wrong ZIP code | Under the field: "Enter a 5-digit ZIP code." Move focus to the field |

## 6. API

These shapes are a proposal. Match the names in `models.py` if they differ, and keep eligibility and citation checks on the server.

| Route | Sends | Returns |
| --- | --- | --- |
| `GET /` | | `index.html` |
| `GET /api/meta` | | `last_refreshed`, `income_bands`, `sample_questions` |
| `POST /api/programs` | `zip`, `utility`, `household_size`, `income_band` | `in_territory`, `programs[]` |
| `POST /api/ask` | `question`, `utility` | `answer`, `answerable`, `citations[]`, `official_url` |

```json
{
  "in_territory": true,
  "programs": [{
    "program_id": "pge-esa",
    "name": "Energy Savings Assistance",
    "summary": "Free home upgrades from PG&E, such as insulation or a new refrigerator or water heater.",
    "status": "open",
    "date_text": "Limits valid through May 31, 2027",
    "verdict": "qualifies",
    "reasons": ["The income limit for 3 people is $68,300 a year.", "Your home must also be at least 5 years old."],
    "link": {"label": "Apply at PG&E", "url": "https://www.pge.com/..."}
  }]
}
```

```json
{
  "answerable": true,
  "answer": "No. Single-family rebates have been fully reserved since February 24, 2026 [1], and the waitlist closed on July 17, 2026 [2].",
  "citations": [
    {"n": 1, "title": "Single-Family Incentives", "publisher": "TECH Clean California", "status_as_of": "2026-02-24", "page": null, "url": "https://techcleanca.com/..."},
    {"n": 2, "title": "HEEHRA Single-Family Waitlist Funding Update", "publisher": "TECH Clean California", "status_as_of": "2026-07-17", "page": null, "url": "https://techcleanca.com/..."}
  ],
  "official_url": "https://techcleanca.com/..."
}
```

Put every value from the API on the page with `textContent`, never `innerHTML`. Model answers and fetched titles are untrusted text. Split the answer on `[n]` and create the citation links as elements. Allow only `https` links.

The program facts above are samples to build against. Real cards come from `programs.json`.

## 7. Motion

| Change | Duration | Easing |
| --- | --- | --- |
| Panels, house | 250ms | `var(--ease)` |
| Hover glow in | 100ms | `var(--ease)` |
| Hover glow out | 250ms | `var(--ease)` |

Panels and house move together. Panel content swaps at once, with no fade. Nothing moves on its own: no loops, no autoplay.

With `prefers-reduced-motion: reduce`, turn off every transition.

## 8. Accessibility

- One `<h1>`, the product name. Each panel is a `<section>` with an `aria-label`, and its title is an `<h2>`.
- Every field has a visible `<label>`. Icon-only buttons have an `aria-label`; Close reads "Close and go back".
- When a panel opens or its content changes, move focus to its `<h2>` (`tabindex="-1"`). Close returns focus to the button for the panel that was open.
- Focus ring: 3px solid `var(--focus)`, 3px outside the control, or 8px inside for a whole-panel button.
- Status is always written in words, never shown by color alone.
- Text contrast is at least 4.5 to 1. The tokens above meet this in the pairs shown; check any new pair.

## 9. House drawings

Copy these as they are. Both use a 320 by 560 view box and meet at the split line.

### Dark half

```html
<svg class="house house-dark" aria-hidden="true" viewBox="0 0 320 560">
<path d="M84 560V252L320 72V560Z" fill="#1B1B1B"></path>
<path d="M84 300H320M84 330H320M84 390H320M84 450H320M84 480H320M84 530H320" stroke="#262626" stroke-width="2"></path>
<path d="M46 258 320 44V84L68 278Z" fill="#4A4A4A"></path>
<path d="M84 400H320" stroke="#4A4A4A" stroke-width="6"></path>
<path d="M320 150A42 42 0 0 0 278 192H320Z" fill="#FFB84D"></path>
<path d="M134 272h88v100h-88zM270 272h50v100h-50z" fill="#FFB84D"></path>
<path d="M178 272v100M134 316h88M270 316h50M134 466h88M178 424v88" stroke="#1B1B1B" stroke-width="5"></path>
<path d="M134 424h88v88h-88z" fill="#D98F24"></path>
<path d="M178 424v88M134 466h88" stroke="#1B1B1B" stroke-width="5"></path>
<path d="M272 560V424h48v136" fill="#2E2E2E" stroke="#5C5C5C" stroke-width="4"></path>
<path d="M282 436h38v44h-38z" fill="#FFB84D"></path>
<rect x="6" y="492" width="62" height="66" rx="6" fill="#262626" stroke="#7A7A7A" stroke-width="3"></rect>
<circle cx="37" cy="525" r="20" fill="none" stroke="#7A7A7A" stroke-width="3"></circle>
<path d="M37 509v32M21 525h32" stroke="#7A7A7A" stroke-width="3"></path>
</svg>
```

### Light half

```html
<svg class="house house-light" aria-hidden="true" viewBox="0 0 320 560">
<path d="M0 72 236 252V560H0Z" fill="#FFFFFF" fill-opacity=".72"></path>
<g fill="none" stroke="#1F47C9" stroke-width="2.5" stroke-linejoin="round">
<path d="M236 262V558H0M0 44 274 258 252 278 0 84M0 400H236"></path>
<path d="M0 112 18 104 24 128 44 124 48 146 68 142 72 164 92 160 96 182 116 178 120 200 140 196 144 218 164 214 168 236 188 232 194 252 216 254" stroke-width="2"></path>
<path d="M0 192H42A42 42 0 0 0 0 150M0 272H50V372H0M98 272H186V372H98ZM142 272V372M98 316H186M0 316H50M0 424H48V558"></path>
<path d="M112 436Q142 418 172 436V540H112ZM112 456H172M126 426V404M158 426V404M126 540V558M158 540V558"></path>
<rect x="254" y="492" width="62" height="66" rx="6"></rect><circle cx="285" cy="525" r="20"></circle><path d="M285 509V541M269 525H301"></path>
</g>
</svg>
```

## 10. Do not

- Bring in the reference screen's canvas or WebGL drawing code, its mercenary artwork, or its breathing loops.
- Make the whole wide panel clickable.
- Keep a hidden Close button in the page.
- Put eligibility rules, income limits or program facts in JavaScript.
- Use an iframe, a component library or a CSS framework.

## 11. Done when

- [ ] All five states can be reached and left with only the keyboard, and focus moves as section 8 says
- [ ] Entries survive switching sides, closing and server errors
- [ ] An income exactly at the limit, a range below it, a range across it and a range above it each show the right verdict
- [ ] Every program card and every source shows a date
- [ ] An unanswerable question shows "I don't know" and an official link
- [ ] The page matches the prototype at 1440 × 900 and works at 1200 × 550, 1000 × 700 and 390 × 844 with nothing cut off or scrolling sideways
- [ ] The two halves of the house line up in every state, including during the move
- [ ] With reduced motion on, nothing animates
- [ ] An answer containing `<script>` shows as plain text
- [ ] API tests use a fake `service.py`, with no network and no model calls
