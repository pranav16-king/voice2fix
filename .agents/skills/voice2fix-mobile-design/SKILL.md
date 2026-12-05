---
name: voice2fix-mobile-design
description: Design system and UI architecture for the Voice2Fix mobile application (voice-first chat, 3-tab navigation with raised centre mic, Dashboard, Profile, bilingual Marathi and English). Use whenever designing, building, or reviewing mobile screens, theme tokens (cream light and deep violet-black dark), typography, components, accessibility, or lazy-loading performance for low-end Android devices.
---

# Voice2Fix – Design System (design.md)

Complaint-reporting app with voice-first chat. Marathi + English (bilingual). Light and Dark themes. Built for speed (lazy loading) and low-end Android devices.

---

## 1. Design Principles

1. **Voice first** – the centre tab (Voice Chat) is the heart of the app. Everything else supports it.
2. **Warm and trustworthy** – cream surfaces + deep purple brand (same as the current screenshot).
3. **Fast** – lazy-mounted tabs, skeleton loaders, virtualized lists, compressed images.
4. **One-hand use** – primary actions in the bottom 40% of the screen.
5. **Bilingual-safe** – every component must handle long Marathi (Devanagari) text without clipping.

---

## 2. Navigation Architecture

Only **3 tabs**. The centre tab is the hero.

```
┌──────────────────────────────────────────┐
│  [ Dashboard ]   ( 🎤 Voice Chat )  [ Profile ] │
│      Tab 1          Tab 2 – CENTRE      Tab 3   │
└──────────────────────────────────────────┘
```

| # | Tab | Marathi label | Role | Default? |
|---|-----|---------------|------|----------|
| 1 | Dashboard | डॅशबोर्ड | Professional overview of all complaints, stats, status | No |
| 2 | **Voice Chat** (centre, most important) | चॅट / बोला | Record voice → AI drafts complaint → submit | **Yes (app opens here)** |
| 3 | Profile | प्रोफाइल | Basic data, complaint history, updates | No |

### 2.1 Bottom Navigation Bar Spec

| Property | Value |
|----------|-------|
| Bar height | 64 px + bottom safe-area inset |
| Bar radius | 24 px top corners (floating style: 12 px side margin optional) |
| Background (light) | `#FFFFFF` with 1 px top border `#EFE6D2`, elevation shadow `0 -4 16 rgba(91,33,182,0.08)` |
| Background (dark) | `#1C1628` with 1 px top border `#2E2542` |
| Side tabs | Icon 24 px + label 11 sp, touch target min 48 × 48 px |
| Centre tab | Circular button **60 px**, raised **16 px** above bar, gradient purple, white mic icon 28 px, ring 4 px of page background colour (creates a "cut-out" look) |
| Active side tab | Icon + label in Primary, 3 px × 20 px pill indicator above icon |
| Inactive side tab | `Text Secondary` colour |
| Animation | 200 ms ease-out colour + 1.0→1.1 scale on icon; centre button pulses softly (1.0→1.06, 2 s loop) only while recording |
| Haptics | Light haptic on tab change; medium haptic on mic press |
| Badge | 8 px red dot on Profile when a complaint status update is unread |

Layout (360 px wide reference):

```
|<-- 24 -->[Dashboard 72]<--flex-->[ MIC 60 ]<--flex-->[Profile 72]<-- 24 -->|
```

---

## 3. Colour System

Extracted from the current app (purple brand on warm cream). Use tokens, never raw hex in components.

### 3.1 Light Theme

| Token | Hex | Usage |
|-------|-----|-------|
| `primary` | `#5B21B6` | Buttons, voice bubble, active nav, links |
| `primaryDark` | `#4C1D95` | Pressed state, gradient end |
| `primaryLight` | `#EDE4FB` | Chips, selected backgrounds, AI tag |
| `onPrimary` | `#FFFFFF` | Text/icons on primary |
| `background` | `#FBF6E9` | App background (cream) |
| `surface` | `#FFFDF7` | Cards, draft card, input bar |
| `surfaceAlt` | `#F4ECD8` | Secondary cards, skeleton base |
| `border` | `#EADFC4` | Dividers, card outlines |
| `textPrimary` | `#1F1730` | Headings, body |
| `textSecondary` | `#6B6280` | Captions, timestamps |
| `textDisabled` | `#A8A1B8` | Disabled |
| `success` | `#15803D` | Resolved |
| `successBg` | `#DCFCE7` | Resolved chip bg |
| `warning` | `#B45309` | In progress / pending |
| `warningBg` | `#FEF3C7` | Pending chip bg |
| `danger` | `#B91C1C` | Severe (गंभीर), errors |
| `dangerBg` | `#FEE2E2` | Severe chip bg |
| `info` | `#1D4ED8` | Info / assigned |
| `infoBg` | `#DBEAFE` | Info chip bg |
| `received bubble` | `#FFFFFF` | Incoming chat bubble |
| `sent bubble` | `#5B21B6` | Voice / user bubble |

### 3.2 Dark Theme (matched to the same brand)

Purple is lightened for contrast; cream becomes a deep violet-black (not pure black, to keep the warm identity and reduce OLED smear).

| Token | Hex | Usage |
|-------|-----|-------|
| `primary` | `#A78BFA` | Active nav, links, outlines |
| `primaryStrong` | `#7C3AED` | Filled buttons, voice bubble, mic button |
| `primaryDark` | `#6D28D9` | Pressed |
| `primaryLight` | `#2B2147` | Chips, selected bg |
| `onPrimary` | `#FFFFFF` | Text on filled purple |
| `background` | `#120E1C` | App background |
| `surface` | `#1C1628` | Cards, nav bar, input bar |
| `surfaceAlt` | `#262036` | Secondary cards, skeleton base |
| `border` | `#2E2542` | Dividers |
| `textPrimary` | `#F3EEFF` | Headings, body |
| `textSecondary` | `#B3A9C9` | Captions |
| `textDisabled` | `#6F6586` | Disabled |
| `success` | `#4ADE80` | Resolved |
| `successBg` | `#12301F` | |
| `warning` | `#FBBF24` | Pending |
| `warningBg` | `#35280B` | |
| `danger` | `#F87171` | Severe |
| `dangerBg` | `#3A1517` | |
| `info` | `#60A5FA` | Info |
| `infoBg` | `#142A4A` | |
| `received bubble` | `#262036` | Incoming bubble |
| `sent bubble` | `#7C3AED` | Voice / user bubble |

### 3.3 Contrast Rules
- Body text vs background ≥ **4.5 : 1** (WCAG AA). Large text ≥ 3 : 1.
- Never rely on colour alone for status – always include icon or label with chip.
- Follow system theme by default; allow manual override (System / Light / Dark) in Profile → Settings.

### 3.4 Gradients
- Brand: `linear-gradient(135deg, #6D28D9 → #4C1D95)` (light) / `#8B5CF6 → #6D28D9` (dark). Use only on centre mic button, submit button, and Dashboard hero.

---

## 4. Typography

| Role | Font | Fallback |
|------|------|----------|
| Latin | **Inter** | system-ui |
| Marathi / Devanagari | **Noto Sans Devanagari** | Mukta, system |

Marathi needs **+10 % line-height** versus English because of matras.

| Style | Size / Line | Weight | Use |
|-------|-------------|--------|-----|
| `display` | 28 / 36 | 700 | Dashboard hero number |
| `h1` | 22 / 30 | 700 | Screen titles |
| `h2` | 18 / 26 | 600 | Card titles, section headers |
| `body` | 15 / 24 | 400 | Chat text, descriptions |
| `bodyStrong` | 15 / 24 | 600 | Field values |
| `caption` | 12 / 18 | 400 | Timestamps, hints |
| `label` | 11 / 14 | 600 | Nav labels, chips |
| `button` | 15 / 20 | 600 | Buttons |

Rules: minimum body size 14 sp; respect OS font scaling up to 130 %; no all-caps for Marathi.

---

## 5. Spacing, Grid, Radius, Elevation

**Base unit: 4 px.** Use only: `4, 8, 12, 16, 20, 24, 32, 40, 48`.

| Token | px |
|-------|----|
| Screen horizontal padding | 16 |
| Card padding | 16 |
| Gap between cards | 12 |
| Gap between sections | 24 |
| Chat bubble gap | 8 (same sender) / 16 (different sender) |
| Min touch target | 48 × 48 |

| Radius | px | Use |
|--------|----|-----|
| `sm` | 8 | Chips, small inputs |
| `md` | 12 | Fields, thumbnails |
| `lg` | 16 | Cards, bubbles |
| `xl` | 24 | Nav bar, bottom sheets |
| `full` | 999 | Pills, mic button, avatars |

| Elevation | Light shadow | Dark |
|-----------|--------------|------|
| `e1` card | `0 1 3 rgba(31,23,48,.08)` | border only, no shadow |
| `e2` nav / sheet | `0 -4 16 rgba(91,33,182,.08)` | `surface` + border |
| `e3` mic FAB | `0 8 20 rgba(91,33,182,.35)` | `0 8 20 rgba(124,58,237,.45)` |

Reference device: 360 × 800 dp. Support 320 → 430 dp widths. Tablet: centre content max-width 600 dp.

---

## 6. Screen Layouts

### 6.1 Common App Bar (all tabs)
- Height 56 px + status bar inset.
- Left: logo mark 28 px + "Voice2Fix". Right: language switcher chip (मर / EN) and notification bell (24 px icon, 48 px target).
- Background = `background`; no shadow until content scrolls (then `e1`).

### 6.2 Tab 2 – Voice Chat (CENTRE, default, most important)

Keeps the current design from the screenshot.

```
┌ App bar (56) ───────────────────────┐
│ Chat area (flex, scrollable, reverse)│
│   • Received bubble (white, left)    │
│   • Voice bubble (purple, right)     │
│       ▶ waveform  0:04               │
│       [ Transcript chip ]            │
│   • Draft card (मसुदा DRF-…)         │
│ Input bar (56–64)                    │
│ Bottom nav (64 + inset)              │
└─────────────────────────────────────┘
```

**Chat bubbles**
- Max width 80 % of screen; radius 16 (tail corner 4).
- Timestamp 11 sp inside bubble, bottom-right.

**Voice bubble**
- Height 56; play button 36 px circle; waveform 28 px tall bars (3 px wide, 2 px gap); duration caption; transcript chip below ("मजकूर पहा").

**Draft Card (मसुदा)** – card on `surface`, radius 16, padding 16.
| Row | Content |
|-----|---------|
| Header | Draft icon + `DRF-YYYYMMDD-####` + version chip (v2) |
| AI tag | `primaryLight` chip "AI मदतीने तयार" |
| Category | Roads • Potholes (bodyStrong) + language tag (मराठी) |
| Location | Pin icon + address + severity chip (गंभीर – danger) |
| Description | 3 lines max, "अधिक वाचा" expands |
| Optional field | Ward number (optional) – 48 px input |
| Photos | 3-column thumbnails 72 × 72, radius 12, remove "×", "+ add" tile |
| Actions | Primary full-width "पूर्ण करा" (48 px, gradient) • secondary row "बदल करा" / "रद्द करा" (text/outline buttons) |

**Input bar** (idle)
- 56 px, radius 28, `surface`, border. Left: attach icon (clip). Centre: text field "लिहा किंवा बोला…". Right: mic button 44 px circle (primary).

**Input bar** (recording)
- Left: delete (×). Centre: live waveform + timer `0:01`. Right: send button 44 px (primary). Pull-up-to-lock gesture optional.

States: empty (illustration + "माइक दाबा आणि समस्या सांगा"), uploading (progress ring on bubble), failed (red retry icon), offline (queued badge – saved locally and auto-sent later).

### 6.3 Tab 1 – Dashboard (professional)

Scrollable single column, 16 px padding.

```
┌ App bar ─────────────────────────────┐
│ Greeting: "नमस्कार, <Name>" (h1)      │
│ Hero card (gradient, 140 px)          │
│   Total complaints  [display number]  │
│   mini sparkline (last 7 days)        │
│ Stat grid 2 × 2 (each 88 px tall)     │
│   Pending | In progress               │
│   Resolved | Severe                   │
│ Quick action row: [🎤 New complaint]  │
│ Chart card: Complaints by category    │
│   (donut or horizontal bars)          │
│ Section "Recent complaints" + View all│
│   List item ×5                        │
└──────────────────────────────────────┘
```

- **Stat card:** icon in 36 px tinted circle, number (h1), label (caption), trend arrow (+/- %).
- **List item (complaint):** 72 px; left category icon 40 px; title (bodyStrong, 1 line); subtitle `ID • location` (caption); right status chip + relative time. Tap → Complaint Detail.
- **Filter chips** at top of "All complaints": All / Pending / In progress / Resolved (horizontally scrollable, 36 px).
- Pull-to-refresh. Charts render after first paint (lazy).

### 6.4 Tab 3 – Profile

```
┌ Profile header ──────────────────────┐
│ Avatar 72 px · Name (h1) · phone     │
│ [ Edit profile ]                     │
│ Segmented control: Info | History | Updates │
└──────────────────────────────────────┘
```

**Segment 1 – Info (basic data):** Name, mobile number, email (optional), ward/area, preferred language, address. Rows 56 px with label (caption) + value (body) + chevron. Settings below: Theme (System/Light/Dark), Language, Notifications, Privacy, Logout (danger text).

**Segment 2 – History:** Chronological list of all submitted complaints (same list item as Dashboard), grouped by month sticky headers, filter + search, infinite scroll 20 per page.

**Segment 3 – Updates:** Timeline of status changes and official replies. Item = status icon, title ("तक्रार DRF-…0042 – कामाला सुरुवात"), message (2 lines), time, unread dot. Tap → complaint detail at that update.

### 6.5 Complaint Detail (pushed screen)
Header with ID + status chip → status stepper (Submitted → Assigned → In progress → Resolved) → description → location mini-map (lazy) → photos carousel → voice note player → activity timeline → "Add comment / Reopen" actions.

---

## 7. Core Components

| Component | Specs |
|-----------|-------|
| **Primary button** | 48 px high, radius 14, brand gradient, text `onPrimary`; disabled = `surfaceAlt` + `textDisabled`; loading = 20 px spinner |
| **Secondary button** | 48 px, transparent, 1.5 px `primary` border, `primary` text |
| **Text button** | 40 px min, `primary` text |
| **Text field** | 48 px, radius 12, 1 px `border`, focus 2 px `primary`, error 2 px `danger` + helper text 12 sp |
| **Status chip** | 24–28 px high, radius full, 8 px horizontal padding, icon 14 + label 11 sp semibold, colours per status (see 3.1/3.2) |
| **Card** | radius 16, padding 16, 1 px border, `e1` |
| **Bottom sheet** | radius 24 top, drag handle 4 × 36, max 90 % height |
| **Snackbar** | 48 px, radius 12, above nav bar (+16) |
| **Avatar** | 40 / 72 px circle, initials fallback on `primaryLight` |
| **Skeleton** | `surfaceAlt` blocks, shimmer 1.2 s linear loop |

**Status colour mapping:** Pending → warning · Assigned → info · In progress → primary · Resolved → success · Severe/Rejected → danger.

**Icons:** Outline style, 24 px, 1.75 px stroke (Lucide / Material Symbols Rounded). Filled variant when active.

---

## 8. Motion

| Interaction | Duration | Easing |
|-------------|----------|--------|
| Tab switch (content) | 200 ms fade only (no slide, keeps it fast) | ease-out |
| Button press | 100 ms scale 0.97 | ease-in-out |
| Bottom sheet | 280 ms | cubic-bezier(.2,.8,.2,1) |
| Chat message arrive | 180 ms fade + 8 px slide up | ease-out |
| Mic recording pulse | 1.5 s loop | ease-in-out |

Respect "Reduce motion" – disable pulse and slides.

---

## 9. Performance & Lazy-Loading Strategy

**Goal:** cold start under 2 s on a 3 GB RAM Android; tab switch under 100 ms.

1. **Lazy tabs** – Only the default tab (Voice Chat) is mounted at launch. Dashboard and Profile mount on first visit, then stay alive (keep-alive) so returning is instant.
2. **Code splitting** – Charts, map, image-picker, and audio-waveform modules are loaded on demand.
3. **Virtualized lists** – Use recycler/virtualized lists for chat, history, and updates. Page size 20, prefetch next page at 70 % scroll.
4. **Images** – Thumbnails 200 px WebP for lists, full image only on tap; progressive blur-up placeholder; disk cache; compress uploads client-side (max 1280 px, quality 75 %).
5. **Audio** – Record as Opus/AAC 32 kbps mono; upload in background with resume; stream playback, never preload full file.
6. **Skeleton-first** – Always show skeletons ≤ 100 ms after navigation; never a blocking full-screen spinner.
7. **Caching** – Stale-while-revalidate for Dashboard stats (cache 5 min) and history; offline-first draft storage in local DB; sync queue when network returns.
8. **Fonts** – Bundle only needed weights (400, 600, 700) with `font-display: swap`; Devanagari subset.
9. **Network** – Batch dashboard stats in one API call; gzip/brotli; debounce search 300 ms.
10. **Render budget** – Avoid re-renders of the nav bar (memoize), animate only `transform`/`opacity`, keep widget tree shallow.
11. **Map** – Load static map image first; interactive map only on user tap.

---

## 10. Accessibility
- Touch targets ≥ 48 px; spacing ≥ 8 px between targets.
- Screen-reader labels for every icon-only button (mic, attach, play, close) in both languages.
- Voice bubbles always have a transcript alternative.
- Support dynamic type up to 130 %.
- Focus order follows visual order; status never colour-only.

---

## 11. Localization
- All strings in `mr.json` and `en.json` resource files; no hard-coded text.
- Language switch applies instantly without restart.
- Dates: `dd MMM yyyy`, time 12 h with AM/PM (localized digits optional).
- Allow ~30 % extra width for Marathi labels; truncate with ellipsis only in list subtitles.

---

## 12. Suggested Project Structure

```
/src
  /design
    tokens.light.ts      # colours, radius, spacing
    tokens.dark.ts
    typography.ts
    theme.ts             # ThemeProvider, system/light/dark switch
  /components            # Button, Chip, Card, Field, Avatar, Skeleton, BottomNav
  /features
    /chat                # VoiceChatScreen, DraftCard, InputBar, VoiceBubble
    /dashboard           # DashboardScreen, StatCard, CategoryChart, RecentList
    /profile             # ProfileScreen, InfoTab, HistoryTab, UpdatesTab
    /complaint           # ComplaintDetail, StatusStepper, Timeline
  /navigation            # TabNavigator (lazy), stacks
  /services              # api, audio, upload-queue, cache
  /i18n                  # mr.json, en.json
```

---

## 13. Implementation Checklist

- [ ] Tokens defined once; light/dark switch via theme provider
- [ ] 3-tab bottom nav with raised centre mic, Voice Chat as initial route
- [ ] Dashboard + Profile lazily mounted, keep-alive after first visit
- [ ] Draft card, voice bubble, input bar (idle / recording) match screenshot
- [ ] Skeletons for all list/dashboard loads
- [ ] Offline draft queue and background upload
- [ ] Contrast check on both themes (AA)
- [ ] Marathi text overflow tested at 130 % font scale
- [ ] Performance test on low-end device (cold start < 2 s)
