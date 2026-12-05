---
name: voice2fix-mobile-design
description: Design system and UI rules for the Voice2Fix citizen mobile app (voice-first grievance chat, draft card, tracking). Use for any screen, component or theme work in the mobile app. Covers light and dark themes (warm 5 % yellow tint), colour tokens with verified contrast, borders, layout sizing, typography for English / Hindi / Marathi, components, screens, accessibility and QA.
---

# Voice2Fix — Mobile App Design Skill (Light + Dark)

> **Use this file as the single source of truth for the citizen mobile app.** If a screen, colour, size or component is not described here, derive it from the tokens and rules below. Do not invent new colours, radii or font sizes.
> Companion docs: `intake-agent-details.md` (chat, draft card flows), `solution.md`, `architecture-mermaid.md`.
> The Command Centre (web, admin) can reuse the same tokens, with desktop sizing.

---

## 1. Design Goals

| # | Goal | In practice |
|---|---|---|
| 1 | **Voice first, one thumb** | Mic always reachable at the bottom; all main actions in the lower 60 % of the screen |
| 2 | **Calm and trustworthy** | Warm off-white (light) and warm charcoal (dark); no alarming reds for normal states |
| 3 | **Simple language** | Short words, 3 languages (EN / हिं / मर), no jargon |
| 4 | **Honest AI** | Every AI-made field has a visible "AI draft · please check" label |
| 5 | **Works for everyone** | WCAG AA contrast, 48 dp touch targets, text scales to 200 %, colour never the only signal |
| 6 | **Same brand in both themes** | Light and dark share one hue family (warm neutrals + violet) |

---

## 2. HCI Laws Applied

| Law | Rule in this app |
|---|---|
| **Fitts's law** | Primary actions are large (≥ 48 dp), near the thumb; Confirm / Modify / Cancel sit at the bottom of the draft card |
| **Hick's law** | Max 3 choices per decision (Confirm · Modify · Cancel); modify sheet has 2 options only |
| **Miller's law** | Lists grouped in chunks of ≤ 7; draft card shows 5 fields |
| **Jakob's law** | Chat looks like WhatsApp (bubbles, bottom composer, mic); tabs at the bottom |
| **Doherty threshold** | Any tap shows feedback in < 100 ms; show a skeleton / typing dots after 300 ms |
| **Law of proximity / similarity** | Related fields grouped in one card; same style = same meaning (all chips alike) |
| **Aesthetic-usability** | Consistent spacing grid, soft corners, quiet colours → feels reliable |
| **Von Restorff (isolation)** | One filled primary button per screen; everything else outlined or text |
| **Serial position** | Most important items first and last (summary at top, actions at bottom) |
| **Tesler's law (conservation of complexity)** | AI does the complex work (category, language, location); citizen only checks |
| **Postel's law** | Accept messy voice / mixed language input; show clean, structured output |
| **Zeigarnik effect** | Show progress (timeline steps) so unfinished tickets feel "in progress", not lost |

---

## 3. Colour System

### 3.1 The "5 % yellow" rule

- Light "white" is **never** `#FFFFFF`. It is white mixed with **5 % warm yellow** (`#FACC15`) → **`#FFFCF3`**.
- Dark "black" is **never** `#000000`. It is near-black mixed with **5 % of the same yellow** → **`#1B1810`**.
- Surfaces, borders, dividers and text neutrals all come from this warm family, so light and dark feel like one product.
- Formula: `mix(base, #FACC15, 0.05)` (linear mix per RGB channel).
- Use proportion **60 / 30 / 10**: 60 % background and surfaces, 30 % text and borders, 10 % violet primary and yellow accent.

### 3.2 Light theme tokens (contrast values checked)

| Token | Hex | Use | Contrast |
|---|---|---|---|
| `bg` | `#FFFCF3` | Screen background (white + 5 % yellow) | — |
| `surface` | `#FFFEF9` | Cards, sheets, app bar (white + 2 % yellow) | — |
| `surface2` | `#F8F2DF` | Input fill, chips, secondary containers | — |
| `text` | `#1F1B13` | Primary text | 16.7 : 1 on `bg` |
| `textSecondary` | `#4F4A3A` | Secondary text | 8.6 : 1 |
| `textTertiary` | `#6B6551` | Captions, placeholders | 5.7 : 1 |
| `textDisabled` | `#A9A38D` | Disabled only (exempt from contrast rule) | — |
| `borderSubtle` | `#E5DCBB` | Dividers, list separators (decorative) | 1.3 : 1 |
| `border` | `#D2C8A2` | Card outlines (decorative) | 1.6 : 1 |
| `borderStrong` | `#8C8467` | **Input fields, outlined buttons, checkboxes** | 3.65 : 1 on `bg`, 3.3 : 1 on `surface2` |
| `primary` | `#5B21B6` | Main buttons, links, active tab, user bubble | 8.8 : 1 on `bg` |
| `onPrimary` | `#FFFFFF` | Text on primary | 9.0 : 1 |
| `primaryContainer` | `#EEE6FF` | Selected chips, soft highlights | text `#2E1065` 12.6 : 1 |
| `accent` | `#F5B700` | Mic ring, highlight stripe, progress dot | text `#3A2A00` 7.7 : 1 |
| `focus` | `#5B21B6` | Focus ring (2 dp + 2 dp offset) | 8.8 : 1 |
| `scrim` | `rgba(31,27,19,0.48)` | Behind sheets and dialogs | — |

**Status colours (text on its container)**

| Status | Text | Container | Contrast |
|---|---|---|---|
| Success | `#166534` | `#E3F4E6` | 6.2 : 1 |
| Warning | `#7A5C00` | `#FFF1C7` | 5.6 : 1 |
| Danger | `#B91C1C` | `#FDE2E1` | 5.3 : 1 |
| Info | `#1D4ED8` | `#E1EAFF` | 5.6 : 1 |
| AI label | `#4C1D95` | `#F3EEFF` | 9.6 : 1 |

### 3.3 Dark theme tokens (contrast values checked)

| Token | Hex | Use | Contrast |
|---|---|---|---|
| `bg` | `#1B1810` | Screen background (near-black + 5 % yellow) | — |
| `surface` | `#25221A` | Cards, sheets, app bar (elevation 1) | — |
| `surface2` | `#2F2B21` | Input fill, chips (elevation 2) | — |
| `surface3` | `#3A3528` | Pressed states, raised sheets (elevation 3) | — |
| `text` | `#F1ECDC` | Primary text (warm off-white, never pure white) | 15.0 : 1 on `bg` |
| `textSecondary` | `#CFC8B2` | Secondary text | 10.6 : 1 |
| `textTertiary` | `#A39C86` | Captions, placeholders | 6.5 : 1 |
| `textDisabled` | `#6E6750` | Disabled only | — |
| `borderSubtle` | `#34301F` | Dividers (decorative) | — |
| `border` | `#4A442F` | Card outlines (decorative) | 1.8 : 1 |
| `borderStrong` | `#8E876D` | **Inputs, outlined buttons, checkboxes** | 4.9 : 1 on `bg`, 3.9 : 1 on `surface2` |
| `primary` | `#C4B5FD` | Main buttons, links, active tab, user bubble | 9.6 : 1 on `bg` |
| `onPrimary` | `#2E1065` | Text on primary | 8.3 : 1 |
| `primaryContainer` | `#3B2A78` | Selected chips | text `#E9E3FF` 9.5 : 1 |
| `accent` | `#F5C842` | Mic ring, highlight stripe | text `#3A2A00` 8.8 : 1 |
| `focus` | `#C4B5FD` | Focus ring | 9.6 : 1 |
| `scrim` | `rgba(0,0,0,0.60)` | Behind sheets and dialogs | — |

**Status colours**

| Status | Text | Container | Contrast |
|---|---|---|---|
| Success | `#86EFAC` | `#17301E` | 10.1 : 1 |
| Warning | `#FCD34D` | `#3A2F0B` | 9.2 : 1 |
| Danger | `#FCA5A5` | `#3A1A1A` | 8.2 : 1 |
| Info | `#93C5FD` | `#172A4A` | 7.9 : 1 |
| AI label | `#DDD2FF` | `#33265F` | 9.3 : 1 |

### 3.4 Side-by-side (design representation)

| Role | Light | Dark |
|---|---|---|
| Page | `#FFFCF3` warm white | `#1B1810` warm charcoal |
| Card | `#FFFEF9` + 1 dp `border` | `#25221A` + 1 dp `border` |
| Input | fill `#F8F2DF`, 1.5 dp `#8C8467` | fill `#2F2B21`, 1.5 dp `#8E876D` |
| Text | `#1F1B13` | `#F1ECDC` |
| Primary button | `#5B21B6` bg, white text | `#C4B5FD` bg, `#2E1065` text |
| User bubble | `#5B21B6`, white text | `#C4B5FD`, `#2E1065` text |
| Bot bubble | `#F8F2DF`, text `#1F1B13` | `#2F2B21`, text `#F1ECDC` |
| AI label | `#F3EEFF` / `#4C1D95` | `#33265F` / `#DDD2FF` |
| Accent | `#F5B700` | `#F5C842` |

### 3.5 Border rules

1. **Decorative borders** (card outlines, dividers): `border` / `borderSubtle`, **1 dp**.
2. **Interactive borders** (input fields, outlined buttons, checkboxes, radio): `borderStrong`, **1.5 dp**. They must keep ≥ 3 : 1 contrast (WCAG 1.4.11).
3. **Focus**: 2 dp `focus` ring with 2 dp offset, visible on keyboard, switch-access and screen-reader focus.
4. **Selected / active**: 2 dp `primary` border (or `primaryContainer` fill plus a check icon).
5. **Error**: 1.5 dp `danger` text colour border + icon + message text (never colour only).
6. In dark theme, **prefer surface lightness over shadows** to show depth; keep borders at 1 dp.
7. **Highlight stripe**: 4 dp `accent` bar on the left of the draft card marks "needs your check".

### 3.6 Colour usage rules

- One **filled primary** button per screen; others outlined or text.
- **Sensitive / restricted** notice: calm `info` style with a lock icon, **not red**.
- Status is always **icon + text + colour** (e.g. ✔ Resolved, ⏳ In progress), never colour alone.
- Do not use pure `#000` or `#FFF` anywhere. Do not stack more than 2 container colours.
- Photos in dark theme: apply 90 % opacity or a subtle dim so they do not glare.

---

## 4. Design Tokens (copy into code)

### 4.1 JSON

```json
{
  "light": {
    "bg": "#FFFCF3", "surface": "#FFFEF9", "surface2": "#F8F2DF",
    "text": "#1F1B13", "textSecondary": "#4F4A3A", "textTertiary": "#6B6551", "textDisabled": "#A9A38D",
    "borderSubtle": "#E5DCBB", "border": "#D2C8A2", "borderStrong": "#8C8467",
    "primary": "#5B21B6", "onPrimary": "#FFFFFF", "primaryContainer": "#EEE6FF", "onPrimaryContainer": "#2E1065",
    "accent": "#F5B700", "onAccent": "#3A2A00", "focus": "#5B21B6", "scrim": "rgba(31,27,19,0.48)",
    "success": "#166534", "successBg": "#E3F4E6", "warning": "#7A5C00", "warningBg": "#FFF1C7",
    "danger": "#B91C1C", "dangerBg": "#FDE2E1", "info": "#1D4ED8", "infoBg": "#E1EAFF",
    "aiText": "#4C1D95", "aiBg": "#F3EEFF"
  },
  "dark": {
    "bg": "#1B1810", "surface": "#25221A", "surface2": "#2F2B21", "surface3": "#3A3528",
    "text": "#F1ECDC", "textSecondary": "#CFC8B2", "textTertiary": "#A39C86", "textDisabled": "#6E6750",
    "borderSubtle": "#34301F", "border": "#4A442F", "borderStrong": "#8E876D",
    "primary": "#C4B5FD", "onPrimary": "#2E1065", "primaryContainer": "#3B2A78", "onPrimaryContainer": "#E9E3FF",
    "accent": "#F5C842", "onAccent": "#3A2A00", "focus": "#C4B5FD", "scrim": "rgba(0,0,0,0.60)",
    "success": "#86EFAC", "successBg": "#17301E", "warning": "#FCD34D", "warningBg": "#3A2F0B",
    "danger": "#FCA5A5", "dangerBg": "#3A1A1A", "info": "#93C5FD", "infoBg": "#172A4A",
    "aiText": "#DDD2FF", "aiBg": "#33265F"
  }
}
```

### 4.2 CSS variables (PWA / web)

```css
:root {
  color-scheme: light dark;
  --bg:#FFFCF3; --surface:#FFFEF9; --surface-2:#F8F2DF;
  --text:#1F1B13; --text-2:#4F4A3A; --text-3:#6B6551;
  --border-subtle:#E5DCBB; --border:#D2C8A2; --border-strong:#8C8467;
  --primary:#5B21B6; --on-primary:#FFFFFF; --primary-container:#EEE6FF;
  --accent:#F5B700; --focus:#5B21B6;
}
:root[data-theme="dark"] {
  --bg:#1B1810; --surface:#25221A; --surface-2:#2F2B21;
  --text:#F1ECDC; --text-2:#CFC8B2; --text-3:#A39C86;
  --border-subtle:#34301F; --border:#4A442F; --border-strong:#8E876D;
  --primary:#C4B5FD; --on-primary:#2E1065; --primary-container:#3B2A78;
  --accent:#F5C842; --focus:#C4B5FD;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { /* same dark values as above */ }
}
```

### 4.3 React Native

```ts
// theme.ts
import { useColorScheme } from "react-native";
import tokens from "./tokens.json";

export const space  = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 };
export const radius = { input: 12, button: 12, card: 16, sheet: 24, bubble: 18, pill: 999 };
export const size   = { touch: 48, appBar: 56, bottomNav: 64, composer: 56, mic: 56, icon: 24, thumb: 72 };

export function useTheme(pref: "system" | "light" | "dark" = "system") {
  const system = useColorScheme();
  const mode = pref === "system" ? (system ?? "light") : pref;
  return { mode, c: tokens[mode] };
}
```

Theme switch: **System (default) / Light / Dark**, saved on the device, applied before first paint (no white flash).

---

## 5. Typography

| Role | Size / line (sp) | Weight | Use |
|---|---|---|---|
| Display | 28 / 36 | 700 | Splash, success screens |
| Title L | 22 / 28 | 700 | Screen titles |
| Title M | 18 / 24 | 600 | Card titles, sheet titles |
| Body | **16 / 24** | 400 | Chat text, descriptions (minimum body size) |
| Body S | 14 / 20 | 400 | Secondary text, list meta |
| Label | 14 / 20 | 600 | Chips, badges |
| Button | 16 / 24 | 600 | Buttons |
| Caption | 12 / 16 | 400 | Timestamps, hints (never below 12) |

- **Fonts:** Inter (Latin) + **Noto Sans Devanagari** (Hindi, Marathi); system fallback.
- **Devanagari needs more height:** use line-height **+2 sp** (Body 16 / 26, Caption 12 / 18) so matras are not clipped.
- Text must scale with system font size **up to 200 %** without cutting off or overlapping; layouts wrap, never truncate key text (ticket ID, status, buttons).
- Max line length about 36–40 characters in chat bubbles; left-aligned text only (no justified).
- Numbers and IDs (`GRV-20261110-0017`) use tabular figures and a monospace-like weight 500; allow copy on long-press.

---

## 6. Layout and Sizing

### 6.1 Screens to design and test

| Device class | Size (dp) | Role |
|---|---|---|
| Small phone | 360 × 640 | Minimum supported |
| **Baseline** | **360 × 800** | Design at this size first |
| iPhone class | 390 × 844 | Check |
| Large phone | 430 × 932 | Check |
| Tablet (optional) | 768 wide | Centre content, max width 560 |

### 6.2 Grid and spacing

- **4 / 8 dp grid.** Spacing scale: 4 · 8 · 12 · 16 · 20 · 24 · 32 · 40 · 48 · 64.
- **Screen margin 16 dp** (20 dp when width ≥ 412). Card inner padding 16. Gap between cards 12. Section gap 24.
- Respect **safe areas** (status bar, notch, gesture bar): add insets to the app bar top and composer / bottom nav bottom.
- Keep key actions out of the top 25 % of the screen (hard to reach).

### 6.3 Component sizes (dp)

| Element | Size | Notes |
|---|---|---|
| Touch target | **≥ 48 × 48** | Gap between targets ≥ 8 |
| App bar | 56 + status inset | Title Title L; actions 48 × 48 |
| Bottom navigation | 64 + gesture inset | 3 tabs, icon 24 + label 12 |
| Composer | min 56, grows to 120 | Contains 📎, text field, 🎤 / send |
| Mic button | 56 (idle) · 72 (recording) | Filled primary, `accent` ring while listening |
| Button | height 48, radius 12, min width 88 | Full width in sheets and cards |
| Text input | height 56, radius 12, border 1.5 `borderStrong` | Label above, helper below (12 sp) |
| Chip | height 32 visual, 48 touch area, radius 999 | Padding 12 horizontal |
| Badge (status) | height 24, radius 12, padding 8 | Icon 16 + label 12–14 sp |
| Card | radius 16, border 1 `border`, padding 16 | Draft card has 4 dp `accent` stripe on the left |
| Chat bubble | max width 80 %, padding 12 × 16, radius 18 (4 on tail corner) | |
| Bottom sheet | top radius 24, handle 32 × 4, max height 90 % | Scrim from tokens |
| List row (ticket) | min height 72 | Two lines + trailing badge |
| Photo thumbnail | 72 × 72, radius 12 | Remove ✕ button 32 visual / 48 touch |
| Photo in detail | full width, aspect 4:3, radius 12 | |
| Icon | 24 (20 inside chips), stroke 1.75–2 | |
| Avatar / bot icon | 40 | |
| Timeline dot | 12, line 2 dp | Current step dot has 4 dp `accent` ring |
| Divider | 1 dp `borderSubtle` | |

### 6.4 Elevation

| Level | Light | Dark |
|---|---|---|
| 0 Page | `bg` | `bg` |
| 1 Card / app bar | `surface` + 1 dp `border` | `surface` + 1 dp `border` |
| 2 Input / chip | `surface2` | `surface2` |
| 3 Sheet / dialog | `surface` + shadow `0 8 24 rgba(31,27,19,.16)` + scrim | `surface3`, **no shadow**, scrim |

---

## 7. Components

### 7.1 Buttons

| Type | Light | Dark | Use |
|---|---|---|---|
| **Primary** (filled) | bg `primary`, text `onPrimary` | bg `primary`, text `onPrimary` | ✅ Confirm |
| **Secondary** (outlined) | 1.5 dp `borderStrong`, text `text` | same tokens | ✏ Modify |
| **Tertiary** (text) | text `primary`, no border | same | ✖ Cancel, links |
| **Destructive** | text `danger` + `dangerBg` fill | same tokens | Dispute is **not** destructive; use Secondary |
| **Disabled** | `surface2`, text `textDisabled` | same | with reason in helper text |

States: pressed = overlay 12 % `text`; focus = ring; loading = spinner replaces icon, label stays, width fixed.

### 7.2 Draft card (core component)

```
┌─┬──────────────────────────────────────┐  width = screen − 32
│▌│ 📝 DRAFT  DRF-20261110-0042   v2      │  4 dp accent stripe (left)
│▌│ [ AI draft · please check ]  (chip)   │  AI label chip
│▌├──────────────────────────────────────┤
│▌│ Category    Roads › Potholes          │  label 12 sp textTertiary
│▌│ Location    Vishnupuri, near Gate 2   │  value 16 sp
│▌│ Urgency     🔴 High                   │  icon + text
│▌│ Language    मराठी                      │
│▌│ Description                           │
│▌│ Many deep potholes near Gate 2…       │  max 4 lines, "Read more"
│▌│ Missing: [Landmark] [Photo (optional)]│  tappable chips
│▌│ Photos  [🖼][🖼][ ＋ ]                 │  72 dp thumbs
│▌├──────────────────────────────────────┤
│▌│ [ ✅ Confirm ]                         │  full-width primary, 48
│▌│ [ ✏ Modify ]   [ ✖ Cancel ]           │  secondary + text, 48
└─┴──────────────────────────────────────┘
```

Rules: card is the **only** place with the `accent` stripe; Confirm is the only filled button; changed fields flash `primaryContainer` for 2 s; after confirm the card turns into a **ticket card** (stripe becomes `success`).

### 7.3 Chat bubbles and composer

- Bot bubble: left, `surface2`, text `text`, small bot icon 24 beside the first bubble of a group.
- User bubble: right, `primary` fill, text `onPrimary`.
- **Voice message bubble:** play button 40, waveform (bars 3 dp wide, 2 dp gap), duration 12 sp, transcript below in Body S, long-press → "Fix transcript".
- Composer: field radius 28, fill `surface2`, 1.5 dp `borderStrong`; 📎 left (48), 🎤 / ➤ right (48). Empty field shows 🎤; typed text shows ➤.
- **Recording state:** composer replaced by waveform + timer + "Slide left to cancel" + stop button 72; haptic on start / stop.

### 7.4 Chips, badges, labels

| Item | Style |
|---|---|
| **AI label** | `aiBg` fill, `aiText`, sparkle icon 16, text "AI draft · please check" |
| **Status badge** | status container + status text + icon (✔ Resolved, ⏳ In progress, 📨 Received, 👤 With officer, ↺ Reopened) |
| **Language chip** | `surface2`, 1 dp `border`, text "मर ▾" |
| **Missing detail chip** | outlined `borderStrong`, `+` icon, taps fill the composer prompt |
| **Restricted notice** | `infoBg`, lock icon, text "Handled by a trained officer. Your identity is protected." |

### 7.5 Bottom sheets and dialogs

- **Modify sheet:** title + 2 big rows (72 dp each): 🎤 "Tell the assistant (voice or text)" and ✏ "Edit manually". Close on scrim tap or swipe down.
- **Confirm dialog:** max width 320, radius 24, title + one sentence + two buttons (Primary right, Text left on one row, stacked if text is long).
- **Polish compare sheet:** two cards "Yours" / "Improved" with diff highlight (`primaryContainer`), buttons **Use improved** (primary) and **Keep mine** (secondary).

### 7.6 Status timeline

- Vertical list: dot 12, line 2 dp `border`, completed dots `primary`, current dot `accent` ring, future dots `borderStrong` outline.
- Each step: title (Body, 600), time (Caption), note (Body S). AI actions show a small 🤖 icon, human actions 👤, citizen actions 🙋 (shown with text labels for screen readers).

### 7.7 Feedback and system states

| State | Design |
|---|---|
| **Loading** | Typing dots in bot bubble (after 300 ms); skeleton cards with 1.2 s shimmer (off when reduced motion) |
| **Empty** | Icon 48 + one sentence + one primary action ("Start a complaint") |
| **Error** | `dangerBg` banner, icon, plain sentence, **Retry** button; keep user's text |
| **Offline** | Top banner `warningBg` "You are offline. We'll send when connected."; drafts stay local |
| **Success** | Snackbar 3 s at the bottom above composer, `successBg` + ✔, with Undo where possible |
| **Permission (mic / camera)** | Sheet explaining why, 2 buttons: Allow · Not now (typing still works) |

---

## 8. Screens and Navigation

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":35,"rankSpacing":45,"curve":"basis","useMaxWidth":false}}}%%
flowchart LR
  SP["Splash and<br/>language"] --> CH["Chat (home)<br/>voice · text · photo"]
  CH --> DC["Draft card<br/>Confirm · Modify · Cancel"]
  DC --> MS["Modify sheet"]
  MS --> ME["Manual edit<br/>+ improve text"]
  DC --> TK["Ticket created<br/>GRV id"]
  TK --> TL["My complaints<br/>list"]
  TL --> TD["Ticket detail<br/>timeline"]
  TD --> RS["Resolution<br/>Confirm or Dispute"]
  CH --> NT["Notifications"]
  CH --> ST["Settings<br/>theme · language · WhatsApp"]

  classDef s fill:#EEE6FF,stroke:#5B21B6,color:#2E1065
  classDef k fill:#F8F2DF,stroke:#8C8467,color:#1F1B13
  class CH,DC,TK,TD,RS s
  class SP,MS,ME,TL,NT,ST k
```

**Bottom navigation (3 tabs):** 💬 Chat · 📋 My complaints · ⚙ Settings. Notifications bell sits in the app bar of Chat and My complaints.

### 8.1 Chat (home), 360 × 800

```
┌──────────────────────────────────┐
│ (status bar inset)               │
│ Voice2Fix        [मर ▾]  🔔      │  56 app bar
├──────────────────────────────────┤
│ 16                               │
│ (🤖) ┌───────────────────────┐   │
│      │ Namaste! Tell me your │   │  bot bubble ≤ 80 %
│      │ problem in any        │   │
│      │ language.             │   │
│      └───────────────────────┘   │
│                ┌───────────────┐ │
│                │ 🔊 ▂▃▅▃▂ 0:07 │ │  user voice bubble
│                │ रस्त्यावर खड्डे │ │  transcript
│                └───────────────┘ │
│ [ Draft card — see 7.2 ]         │
├──────────────────────────────────┤
│ [📎] [ Type or speak…      ] [🎤]│  composer 56
│ (gesture inset)                  │
└──────────────────────────────────┘
```

### 8.2 My complaints

```
│ My complaints                 🔔 │
│ [ All ] [ Open ] [ Resolved ]    │  filter chips (3)
│ ┌──────────────────────────────┐ │
│ │ GRV-0017   [⏳ In progress]  │ │  row 72+, card radius 16
│ │ Roads › Potholes · Gate 2    │ │
│ │ Expected 3–7 days (estimate) │ │
│ └──────────────────────────────┘ │
```

### 8.3 Ticket detail

```
│ ← GRV-0017              [⋮]      │
│ [⏳ In progress]  Public Works    │
│ Linked to an existing issue —    │
│ you still get your own updates.  │  info note
│ Timeline ●─ Received  10:15     │
│          ●─ Assigned  10:21     │
│          ◉─ In progress          │  accent ring
│          ○─ Resolved             │
│ Photos [🖼][🖼]                   │
│ [ Add photo ]  [ Ask for update ]│
```

### 8.4 Resolution

```
│ Proposed fix                     │
│ "Potholes will be filled…"       │
│ [ AI-assisted summary · check ]  │
│ [ ✅ Yes, it's fixed ]  primary  │
│ [ ✖ Not fixed — reopen ] outlined│  reopens automatically
```

### 8.5 Settings

Theme (System · Light · Dark segmented 48 dp) · Language · Notifications (Push, WhatsApp, Email toggles, 48 dp rows) · **Connect WhatsApp** (opens join link) · Quiet hours · Help / Talk to officer · Privacy (identity-hiding info).

---

## 9. Motion and Feedback

| Item | Spec |
|---|---|
| Micro feedback (press, toggle) | 100–150 ms |
| Sheets, cards, page changes | 200–250 ms, easing `cubic-bezier(0.2, 0, 0, 1)` |
| Bubble appear | 150 ms fade + 8 dp slide |
| Changed field flash | `primaryContainer` for 2 s, fade out 300 ms |
| Mic listening | Ring pulse 1.2 s loop (static ring when reduced motion) |
| Skeleton shimmer | 1.2 s; disabled with reduced motion |
| Haptics | Light on mic start / stop, confirm success; error buzz once |

If the OS has **Reduce Motion** on: use fades only, no slides or pulses.

---

## 10. Accessibility Checklist

- [ ] Text contrast ≥ 4.5 : 1 (large text ≥ 3 : 1), UI borders / icons ≥ 3 : 1 (all tokens above pass)
- [ ] Touch targets ≥ 48 × 48 dp with ≥ 8 dp spacing
- [ ] Font scale 100 / 130 / 200 % tested in EN, HI, MR; no clipped Devanagari
- [ ] Every icon button has a label: "Record voice message", "Attach photo", "Remove photo 1"
- [ ] Recording state announced ("Listening", "Stopped, 7 seconds"); transcript available as text
- [ ] Status never by colour alone (icon + text)
- [ ] Focus order follows reading order; visible focus ring in both themes
- [ ] Error messages say what happened and how to fix it; input kept
- [ ] No time limits on typing; draft saved locally
- [ ] AI-generated content always labelled for screen readers ("AI draft, please check")
- [ ] Works with TalkBack and VoiceOver; voice not the only input (typing always possible)

---

## 11. UX Writing

**Rules:** simple words (reading level about grade 6), sentences ≤ 12 words, verbs first on buttons, no blame, no jargon ("ticket" is OK, "SLA" is not shown to citizens).

| Element | English | हिंदी | मराठी |
|---|---|---|---|
| Confirm | Confirm | पुष्टि करें | पुष्टी करा |
| Modify | Modify | बदलें | बदल करा |
| Cancel | Cancel | रद्द करें | रद्द करा |
| AI label | AI draft · please check | AI ड्राफ्ट · कृपया जांचें | AI मसुदा · कृपया तपासा |
| Greeting | Tell me your problem in any language. | अपनी समस्या किसी भी भाषा में बताइए। | तुमची समस्या कोणत्याही भाषेत सांगा. |
| Received | Your complaint {id} is received. | आपकी शिकायत {id} दर्ज हो गई है। | तुमची तक्रार {id} नोंदवली आहे. |
| Fixed? | Is it fixed? | क्या समस्या सुलझ गई? | समस्या सुटली का? |
| Restricted | Handled by a trained officer. Your identity is protected. | प्रशिक्षित अधिकारी इसे देखेंगे। आपकी पहचान सुरक्षित है। | प्रशिक्षित अधिकारी हे पाहतील. तुमची ओळख सुरक्षित आहे. |

Have a native speaker review Hindi and Marathi strings before the demo. Keep all strings in language files (`en.json`, `hi.json`, `mr.json`), never in the UI code.

---

## 12. Do and Don't

| Do | Don't |
|---|---|
| Use tokens for every colour, size and radius | Hard-code hex values or random paddings |
| Use `#FFFCF3` / `#1B1810` as page colours | Use pure white or pure black |
| Use `borderStrong` for inputs and outlined buttons | Use `border` (light, decorative) for inputs |
| Show one filled button per screen | Make Confirm, Modify and Cancel all filled |
| Pair status colour with icon and text | Rely on red / green alone |
| Label AI output as unverified | Present AI findings as facts |
| Keep dark theme depth through lighter surfaces | Add heavy shadows in dark theme |
| Test Marathi and Hindi at 200 % font size | Test only in English |
| Keep sensitive notices calm (info style) | Use red alerts for sensitive complaints |
| Keep typing available beside voice | Make voice the only way in |

---

## 13. QA and Test Matrix

| Check | Light | Dark |
|---|---|---|
| Screens: Chat, Draft card, Modify sheet, Manual edit, Tickets, Detail, Resolution, Settings | ☐ | ☐ |
| Sizes: 360×640, 360×800, 390×844, 430×932 | ☐ | ☐ |
| Languages: EN, हिं, मर | ☐ | ☐ |
| Font scale: 100 %, 130 %, 200 % | ☐ | ☐ |
| States: loading, empty, error, offline, recording | ☐ | ☐ |
| Contrast spot-check with an accessibility checker | ☐ | ☐ |
| Theme switch: System / Light / Dark, no flash on launch | ☐ | ☐ |
| Screen reader pass (TalkBack / VoiceOver) | ☐ | ☐ |
| Reduced-motion on | ☐ | ☐ |

---

## 14. Quick-Start Prompt for AI Tools (Antigravity, Cursor, etc.)

Paste this before any UI task:

```text
Follow design.md (Voice2Fix mobile design skill). Use only its tokens (light and dark),
spacing grid (4/8 dp), radii, component sizes, typography and copy rules.
Build for 360x800 first, test 360x640 and 430x932. Support light, dark and system theme.
Page colours: #FFFCF3 (light), #1B1810 (dark). Inputs use borderStrong 1.5 dp.
One filled primary button per screen. Touch targets >= 48 dp. Body text 16 sp,
Devanagari line-height +2. AI-generated fields carry the "AI draft · please check" label.
Status = icon + text + colour. Strings come from en/hi/mr language files.
```
