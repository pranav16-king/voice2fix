---
name: voice2fix-mobile-design
description: Design system and UI architecture for the Voice2Fix mobile application (NyayNet visual language: royal-blue primary #2563EB, orange secondary #F97316, soft blue-white light #F4F7FD and deep navy dark #0B1220, 3-tab navigation with raised 64px centre mic cut-out button, Dashboard with stat row and blue/orange hero cards, Discover & Learn, Voice Report chat, Profile, bilingual Marathi and English, and lazy-loading for low-end Android). Use whenever designing, building, or reviewing mobile screens, theme tokens, typography, components, accessibility, or performance.
---

# Voice2Fix (NyayNet) – Mobile Design System (design.md)

Civic complaint / reporting app with voice-first reporting. Marathi + English (bilingual). Light and Dark themes. Built for speed (lazy loading) and low-end Android devices.

> Visual language follows the **NyayNet reference screen**: clean white cards on a soft blue-tinted background, royal-blue primary, orange secondary action, rounded cards, and a raised circular centre button. Brand strings and launcher/header assets use **Voice2Fix**.

---

## 1. Design Principles

1. **Voice first** – the centre tab (Voice Report) is the most important feature. Everything else supports it.
2. **Clear and trustworthy** – blue = trust and action, orange = tracking and attention, green = resolved.
3. **Glanceable** – the Dashboard answers "what is my status?" in under 3 seconds (stat cards, two big actions).
4. **Fast** – lazy-mounted tabs, skeleton loaders, virtualized lists, compressed media.
5. **One-hand use** – primary actions sit in the bottom 40% of the screen.
6. **Bilingual-safe** – all components handle long Marathi (Devanagari) text without clipping.

---

## 2. Navigation Architecture

Only **3 tabs**. The centre tab is the hero.

```
┌─────────────────────────────────────────────────┐
│  [ Dashboard ]    ( 🎤 Voice Report )    [ Profile ] │
│     Tab 1         Tab 2 – CENTRE           Tab 3     │
└─────────────────────────────────────────────────┘
```

| # | Tab | Marathi label | Role | Default |
|---|-----|---------------|------|---------|
| 1 | Dashboard | डॅशबोर्ड | Professional overview: stats, quick actions, Discover & Learn, recent reports | No |
| 2 | **Voice Report** (centre, most important) | बोला | Record voice → AI drafts report → review → submit | **Yes (app opens here)** |
| 3 | Profile | प्रोफाइल | Basic data, report history, updates | No |

> Any 5-item reference concepts map cleanly into 3 tabs: *My Reports* moves into Dashboard ("Track Existing Reports") and Profile → History; *Support* moves into Profile → Settings → Help.

### 2.1 Bottom Navigation Bar Spec

| Property | Value |
|----------|-------|
| Bar height | 64 px + bottom safe-area inset |
| Bar shape | White bar, 24 px top radius, full width (or floating with 12 px side margin) |
| Background (light) | `#FFFFFF`, shadow `0 -4 20 rgba(37,99,235,0.10)` |
| Background (dark) | `#131C2E`, 1 px top border `#22304A` |
| Side tabs | Icon 24 px + label 11 sp, min touch target 48 × 48 |
| **Centre button** | Circle **64 px**, raised **20 px** above bar, blue gradient (`#3B82F6 → #1D4ED8`), white mic icon 30 px, **5 px ring in page background colour** (cut-out look) |
| Centre label | Under the button, 11 sp, `primary` colour: "बोला" / "Speak" |
| Active side tab | Icon filled + label in `primary`, soft 40 × 28 px pill (`primarySoft`) behind icon |
| Inactive side tab | `textSecondary` |
| Animation | 200 ms ease-out colour; icon scale 1.0 → 1.1; centre button pulses (1.0 → 1.06, 1.5–2 s loop) only while recording |
| Haptics | Light on tab change, medium on mic press |
| Badge | 8 px red dot on Profile when a report-status update is unread |

Layout (360 px reference width):

```
|<-24->[Dashboard 72]<--flex-->[ MIC 64 ]<--flex-->[Profile 72]<-24->|
```

---

## 3. Colour System

Tokens only – never raw hex inside components.

### 3.1 Light Theme

| Token | Hex | Usage |
|-------|-----|-------|
| `primary` | `#2166E8` | Buttons, active nav, links, hero card |
| `primaryDark` | `#1A54C7` | Pressed, gradient end |
| `primaryBright` | `#3B7FF2` | Gradient start, highlights |
| `primarySoft` | `#EAF2FF` | Selected bg, chips, icon tint circles |
| `onPrimary` | `#FFFFFF` | Text/icons on blue/orange |
| `secondary` (orange) | `#FF861F` | "Track Existing Reports" card, attention |
| `secondaryLight` | `#FF9F47` | Orange gradient start |
| `secondarySoft` | `#FFF0E0` | Orange chip / tint |
| `background` | `#F5F7FC` | App background (very light blue-white) |
| `surface` | `#FFFFFF` | Cards, nav bar, input bar |
| `surfaceAlt` | `#EDF2FA` | Secondary blocks, skeleton base |
| `border` | `#E2E8F4` | Dividers, card outlines |
| `textPrimary` | `#0F1B3D` | Headings, body (deep navy) |
| `textSecondary` | `#5B6B8C` | Captions, timestamps |
| `textDisabled` | `#A3AEC6` | Disabled |
| `success` | `#16A34A` | Resolved |
| `successBg` | `#DCFCE7` | Resolved chip bg |
| `warning` | `#D97706` | Under review / pending |
| `warningBg` | `#FEF3C7` | Pending chip bg |
| `danger` | `#DC2626` | Severe, errors |
| `dangerBg` | `#FEE2E2` | Severe chip bg |
| `info` | `#0284C7` | Assigned / info |
| `infoBg` | `#E0F2FE` | Info chip bg |
| `receivedBubble` | `#FFFFFF` | Incoming chat bubble |
| `sentBubble` | `#2563EB` | User voice / message bubble |

### 3.2 Dark Theme (matched to same brand)

Blue is lightened for contrast; background is a deep navy (not pure black) to keep the brand feel and reduce OLED smear.

| Token | Hex | Usage |
|-------|-----|-------|
| `primary` | `#60A5FA` | Active nav, links, outlines |
| `primaryStrong` | `#3B6EF0` | Filled buttons, voice bubble, mic button |
| `primaryDark` | `#2B54C7` | Pressed |
| `primaryBright` | `#5B8DF8` | Gradient start |
| `primarySoft` | `#17264A` | Selected bg, chips, icon circles |
| `onPrimary` | `#FFFFFF` | Text on filled blue/orange |
| `secondary` (orange) | `#FB923C` | Track card, attention |
| `secondaryLight` | `#FDBA74` | Gradient start |
| `secondarySoft` | `#3A2312` | Orange tint |
| `background` | `#0B1220` | App background |
| `surface` | `#131C2E` | Cards, nav bar, input bar |
| `surfaceAlt` | `#1B2640` | Secondary blocks, skeleton base |
| `border` | `#22304A` | Dividers |
| `textPrimary` | `#EAF0FF` | Headings, body |
| `textSecondary` | `#9FB0D1` | Captions |
| `textDisabled` | `#5E6D8E` | Disabled |
| `success` | `#4ADE80` | Resolved |
| `successBg` | `#10301F` | |
| `warning` | `#FBBF24` | Under review |
| `warningBg` | `#36290C` | |
| `danger` | `#F87171` | Severe |
| `dangerBg` | `#3A1517` | |
| `info` | `#38BDF8` | Info |
| `infoBg` | `#0F2D44` | |
| `receivedBubble` | `#1B2640` | Incoming bubble |
| `sentBubble` | `#3B6EF0` | User bubble |

### 3.3 Gradients

| Name | Light | Dark | Use |
|------|-------|------|-----|
| `gradPrimary` | `135° #3B7FF2 → #1A54C7` | `135° #5B8DF8 → #2B54C7` | "File New Report" card, centre mic, submit button |
| `gradSecondary` | `135° #FF9F47 → #FF861F` | `135° #FFB673 → #EA7212` | "Track Existing Reports" card |

Gradients are limited to the hero action cards, centre mic button and primary submit button.

### 3.4 Contrast Rules
- Body text vs background ≥ **4.5 : 1** (WCAG AA); large text ≥ 3 : 1.
- White text on orange gradient must be bold (≥ 16 sp semibold) to pass large-text contrast.
- Status is never colour-only – always icon + label.
- Follow system theme by default; manual override (System / Light / Dark) in Profile → Settings.

---

## 4. Typography

| Role | Font | Fallback |
|------|------|----------|
| Latin | **Inter** | system-ui |
| Marathi / Devanagari | **Noto Sans Devanagari** | Mukta, system |

Marathi needs **+10 % line-height** versus English because of matras.

| Style | Size / Line | Weight | Use |
|-------|-------------|--------|-----|
| `display` | 28 / 36 | 700 | Stat numbers (12, 3, 9) |
| `h1` | 22 / 30 | 700 | Greeting, screen titles |
| `h2` | 18 / 26 | 600 | Hero card titles, section headers ("Discover & Learn") |
| `body` | 15 / 24 | 400 | Chat text, descriptions |
| `bodyStrong` | 15 / 24 | 600 | Field values |
| `caption` | 12 / 18 | 400 | Subtitles, timestamps |
| `label` | 11 / 14 | 600 | Nav labels, chips, stat labels |
| `button` | 15 / 20 | 600 | Buttons |

Rules: min body 14 sp; support OS font scaling up to 130 %; no all-caps for Marathi.

---

## 5. Spacing, Radius, Elevation

**Base unit: 4 px.** Allowed values: `4, 8, 12, 16, 20, 24, 32, 40, 48`.

| Token | px |
|-------|----|
| Screen horizontal padding | 16 |
| Card padding | 16 |
| Gap between cards (row) | 12 |
| Gap between sections | 24 |
| Chat bubble gap | 8 (same sender) / 16 (different) |
| Min touch target | 48 × 48 |

| Radius | px | Use |
|--------|----|-----|
| `sm` | 8 | Small chips |
| `md` | 12 | Fields, thumbnails |
| `lg` | 16 | Stat cards, chat bubbles, learn cards |
| `xl` | 20 | Hero action cards |
| `2xl` | 24 | Nav bar, bottom sheets |
| `full` | 999 | Pills, avatars, mic button |

| Elevation | Light | Dark |
|-----------|-------|------|
| `e1` card | `0 2 8 rgba(15,27,61,.06)` | border only |
| `e2` nav / sheet | `0 -4 20 rgba(37,99,235,.10)` | surface + border |
| `e3` mic button | `0 10 24 rgba(37,99,235,.40)` | `0 10 24 rgba(59,110,240,.50)` |

Reference device: 360 × 800 dp. Support 320 → 430 dp. Tablet: content max-width 600 dp, centred.

---

## 6. Screen Layouts

### 6.1 App Header (all tabs)
- Height 64 px + status-bar inset, background `background`.
- Left: logo mark 36 px in a white rounded-square (radius 12) + app name (h2, `primary` / deep navy + royal blue).
- Right: language switcher chip (`मर` / `EN`) + notification bell 24 px in a 40 px circular `surface` button (with 8 px red dot when unread).
- Dashboard header additionally shows the greeting card row (see 6.3). Shadow `e1` appears only after content scrolls.

### 6.2 Tab 2 – Voice Report (CENTRE, default, most important)

```
┌ Header (64) ─────────────────────────┐
│ Chat area (flex, scrollable)         │
│   • Received bubble (white, left)    │
│   • Voice bubble (blue, right)       │
│       ▶ waveform  0:04               │
│       [ View transcript ]            │
│   • Draft card (DRF-… )              │
│ Input bar (56–64)                    │
│ Bottom nav (64 + inset)              │
└──────────────────────────────────────┘
```

**Chat bubbles** – max width 80 %; radius 16 (tail corner 4); timestamp 11 sp inside bubble, bottom-right.

**Voice bubble** – height 56; play button 36 px circle; waveform bars 3 px wide, 2 px gap, 28 px tall; duration caption; transcript chip below.

**Draft card** – `surface`, radius 16, padding 16, `e1`.

| Row | Content |
|-----|---------|
| Header | Draft icon + `DRF-YYYYMMDD-####` + version chip (v2) |
| AI tag | `primarySoft` chip "AI-assisted" |
| Category | e.g. Roads • Potholes (bodyStrong) + language tag |
| Location | Pin icon + address + severity chip (danger) |
| Description | Max 3 lines, "Read more" expands |
| Optional field | Ward number (optional), 48 px input |
| Photos | 3-column thumbnails 72 × 72, radius 12, remove "×", "+ add" tile |
| Actions | Primary full-width "Submit" (48 px, `gradPrimary`) • secondary row "Edit" / "Cancel" (outline / text) |

**Input bar (idle)** – 56 px, radius 28, `surface`, 1 px border. Left: attach icon. Centre: text field "Type or speak…". Right: mic button 44 px circle (`primary`).

**Input bar (recording)** – Left: delete (×). Centre: live waveform + timer. Right: send button 44 px (`primary`).

States: empty (illustration + "Tap the mic and describe the problem"), uploading (progress ring on bubble), failed (red retry icon), offline (queued badge, auto-send later).

### 6.3 Tab 1 – Dashboard (professional, matches reference)

Scrollable single column, 16 px padding, 24 px between sections.

```
┌ Header: logo · Voice2Fix · MR/EN · 🔔 ───────────┐
│ Greeting card row                                 │
│   Avatar 48 · "Good Morning, <Name>" (h1)         │
│   "Track and manage your reports easily" (caption)│
│                                                   │
│ Stat cards (3 equal columns, 12 gap)              │
│  [ 12 Reports Filed ][ 3 Under Review ][ 9 Resolved ] │
│                                                   │
│ Hero card 1 – gradPrimary (96 px)                 │
│   "File New Report" / "Report instantly"   [icon] │
│ Hero card 2 – gradSecondary (96 px)               │
│   "Track Existing Reports" / "Check status & updates" [icon] │
│                                                   │
│ Section "Discover & Learn"                        │
│   Horizontal cards: Draft Reports, Info Reporting │
│                                                   │
│ Section "Recent Reports"  [View all]              │
│   List item × 5                                   │
└───────────────────────────────────────────────────┘
```

**Greeting** – time-based ("Good Morning / Afternoon / Evening" localized), inside soft rounded surface/tint card. Avatar tappable → Profile.

**Stat card** – `surface`, radius 16, padding 12, min-height 96, `e1`.
- Top: 32–36 px icon circle (tinted: `primarySoft`/`primary` = Filed, `warningBg`/`warning` = Under Review, `successBg`/`success` = Resolved).
- Number: `display`. Label: `label` / `textSecondary`.
- Tap → opens reports list sheet/view pre-filtered by that status.

**Hero action cards** – radius 20, padding 16–20, full width, min-height 96, white title (h2) + white subtitle (caption, 85–90 % opacity), right side 48 px icon in a white 20 %-opacity circle + chevron, soft decorative arc in the corner. Press: scale 0.98. "File New Report" switches to centre Voice Report tab; "Track Existing Reports" opens the full reports list (filter chips: All / Under Review / Resolved).

**Discover & Learn** – horizontal scroll, card min-width 148 × min-height 120, radius 16, `surface`, icon in `primarySoft` circle (40 px), title (bodyStrong, 2 lines max), caption below. Content is lazy-loaded (loads after first paint). Tap → readable guide sheet.

**Report list item** – 72 px min height: left category icon 40 px (tinted circle); title (bodyStrong, 1 line); subtitle `ID • location` (caption); right: status chip + relative time. Tap → Report Detail.

Pull-to-refresh on the whole screen. Stats and recent reports load via skeletons.

### 6.4 Tab 3 – Profile

```
┌ Profile header ──────────────────────┐
│ Avatar 72 · Name (h1) · phone        │
│ [ Edit profile ]                     │
│ Segmented control: Info | History | Updates │
└──────────────────────────────────────┘
```

**Segment 1 – Info (basic data):** Name, mobile, email, ward/area, preferred language, address. Rows 56 px: label (caption) + value (body) + chevron. Below: Settings – Theme (System / Light / Dark), Language, Notifications, Privacy, Help & Support, Logout (danger text).

**Segment 2 – History:** All submitted reports, same list item as Dashboard, grouped by month with sticky headers; search + filter chips; infinite scroll (20 per page).

**Segment 3 – Updates:** Timeline of status changes and official replies. Item = status icon, title ("Report DRF-…0042 – work started"), message (2 lines), time, unread dot. Tap → Report Detail at that update.

### 6.5 Report Detail (pushed screen)
Header with ID + status chip → status stepper (Submitted → Under review → In progress → Resolved) → description → location → photo carousel → voice-note player → activity timeline → actions ("Add comment", "Reopen").

---

## 7. Core Components

| Component | Specs |
|-----------|-------|
| **Primary button** | 48 px high, radius 14, `gradPrimary`, text `onPrimary`; disabled = `surfaceAlt` + `textDisabled`; loading = 20 px spinner |
| **Secondary button** | 48 px, transparent, 1.5 px `primary` border, `primary` text |
| **Text button** | min 40 px, `primary` text |
| **Text field** | 48 px, radius 12, 1 px `border`, focus 2 px `primary`, error 2 px `danger` + helper text 12 sp |
| **Status chip** | 24–28 px high, radius full, 8 px horizontal padding, icon 14 + label 11 sp semibold |
| **Card** | radius 16, padding 16, 1 px `border` (optional), `e1` |
| **Bottom sheet** | radius 24 top, drag handle 4 × 36, max height 90 % |
| **Snackbar** | 48 px, radius 12, floats 16 px above nav bar |
| **Avatar** | 40 / 48 / 72 px circle, initials fallback on `primarySoft` |
| **Skeleton** | `surfaceAlt` blocks, shimmer 1.2 s linear loop |

**Status colour mapping:** Submitted/Assigned → info · Under review → warning · In progress → primary · Resolved → success · Severe/Rejected → danger.

**Icons:** Rounded outline, 24 px, 1.75 px stroke (Lucide / Material Symbols Rounded). Filled variant when active.

---

## 8. Motion

| Interaction | Duration | Easing |
|-------------|----------|--------|
| Tab content switch | 200 ms fade only (no slide, keeps it fast) | ease-out |
| Button / card press | 100 ms scale 0.97–0.98 | ease-in-out |
| Bottom sheet | 280 ms | cubic-bezier(.2,.8,.2,1) |
| Chat message arrive | 180 ms fade + 8 px slide up | ease-out |
| Stat number count-up | 400 ms, first load only | ease-out |
| Mic recording pulse | 1.5 s loop | ease-in-out |

Respect "Reduce motion": disable pulse, count-up and slides.

---

## 9. Performance & Lazy-Loading Strategy

**Goal:** cold start < 2 s on a 3 GB RAM Android; tab switch < 100 ms.

1. **Lazy tabs** – only the default tab (Voice Report) mounts at launch. Dashboard and Profile mount on first visit, then stay alive (keep-alive) so returning is instant.
2. **Code splitting / deferred loading** – heavy viewers, pickers, waveform renderers, and guide readers instantiate on demand.
3. **Virtualized lists** – recycler lists for chat, history, updates. Page size 20; prefetch next page at 70 % scroll.
4. **Dashboard in two stages** – stage 1: greeting + stat cards + hero actions (tiny payload, cached). Stage 2 (after first paint): recent reports, then Discover & Learn.
5. **Images** – 200 px thumbnails in lists, full image only on tap, placeholder fade-in, disk cache; compress uploads on-device (max 1280 px, quality 75–86 %).
6. **Audio** – record AAC/Opus 32 kbps mono; background upload; stream playback.
7. **Skeleton-first** – show skeletons within 100 ms of navigation; no blocking full-screen spinners.
8. **Caching** – stale-while-revalidate for stats and history; drafts stored locally; sync queue when network returns.
9. **Fonts** – bundle/use weights 400 / 600 / 700 with Devanagari support.
10. **Network** – single batched stats endpoint; debounce search 300 ms.
11. **Render budget** – memoize nav bar and stat cards; animate only `transform` / `opacity`; keep widget tree shallow.
12. **Map** – lightweight location card first; interactive details on tap.

---

## 10. Accessibility
- Touch targets ≥ 48 px with ≥ 8 px spacing.
- Screen-reader labels for all icon-only buttons (mic, attach, play, close, bell) in both languages.
- Voice bubbles always have a transcript alternative.
- Dynamic type up to 130 %.
- Focus order follows visual order; status never colour-only.

---

## 11. Localization
- All strings cleanly separated in `app_strings.dart` (`en`, `mr`, `hi`); no hard-coded text inside screens.
- Language switch applies instantly without restart.
- Dates `dd MMM yyyy`; time 12 h with AM/PM.
- Allow ~30 % extra width for Marathi labels; ellipsis only in list subtitles.

---

## 12. Mobile Project Structure (`d:\hackfusion 4\mobile\lib`)

- `core/theme/app_tokens.dart` – Light & Dark NyayNet tokens (`#2563EB`, `#F97316`, `#F4F7FD`, `#0B1220`), gradients, radii, spacing, elevations
- `core/theme/app_theme.dart` – Material 3 `ThemeData` + Inter / Noto Sans Devanagari typography (+10 % height for Devanagari)
- `core/widgets/common_widgets.dart` – Buttons (`gradPrimary` 48 px), TextField, StatusChip, Avatar, Skeleton, Voice2Fix header logo
- `features/shell/main_shell_screen.dart` – 3-tab lazy shell + 64 px raised blue-gradient centre mic cut-out ring
- `features/dashboard/dashboard_screen.dart` – Time greeting card, 3 stat cards, File New Report (`gradPrimary`) + Track Existing Reports (`gradSecondary`) hero cards, lazy Discover & Learn horizontal cards, Recent Reports × 5, Track Reports filterable sheet
- `features/chat/*` – Voice Report default tab, VoiceBubble, DraftCard, ModifyDraft, InputBar (idle & recording pulse)
- `features/profile/profile_screen.dart` – Info / History (with search & monthly grouping) / Updates timeline
- `features/complaint/complaint_detail_screen.dart` – Status stepper, media carousel, voice player, activity timeline, Add Comment / Reopen dispute
- `features/splash/*`, `features/auth/*` – Branded using the same NyayNet royal-blue / soft-blue-white / dark-navy tokens

---

## 13. Implementation Checklist

- [x] Tokens defined once; light/dark switch via theme provider
- [x] 3-tab bottom nav with raised 64 px centre mic cut-out; Voice Report is the initial route
- [x] Dashboard matches reference: greeting, 3 stat cards, blue + orange hero cards, Discover & Learn, Recent Reports
- [x] Dashboard and Profile lazily mounted, keep-alive after first visit
- [x] Draft card, voice bubble, input bar (idle / recording) styled in royal-blue theme
- [x] Skeletons for list / dashboard loads
- [x] AA contrast checked in both themes (white bold on orange & blue gradients, deep navy/off-white text)
- [x] Marathi text overflow prevented at 130 % font scale
