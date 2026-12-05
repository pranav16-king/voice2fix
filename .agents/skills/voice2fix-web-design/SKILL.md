---
name: voice2fix-web-design
description: Design system for the Voice2Fix web Command Centre and responsive mobile-to-desktop surfaces covering 4 Light/Dark colour themes (Violet default, Ocean, Forest, Sunset), CSS variables, Inter + Noto Sans Devanagari typography, 4px spacing, breakpoints, layout dimensions, component sizes, motion, assets, lazy loading, and accessibility. Use when designing, building, or reviewing the web Command Centre UI or responsive shared theme tokens.
---

# Voice2Fix – Design System (design.md)

Design rules only: colours, fonts, pixels, layout and responsive behaviour.
One system for both the **Mobile App** and the **Web App (Command Centre)**.
Every colour has a **Light** and a **Dark** version, and there are **4 colour themes** to choose from.

---

## 1. Colour Themes (4 themes × Light + Dark)

The default theme is **Violet** (the current app colour). Switching theme only changes the tokens in this section. Component sizes and layout never change.

### 1.1 Token names (same in every theme)

| Token | Meaning |
|-------|---------|
| `primary` | Main brand colour: buttons, active items |
| `primary-hover` | Hover and pressed state |
| `primary-soft` | Light tint: selected background, chips |
| `primary-text` | Links, active tab, active icon |
| `on-primary` | Text and icons placed on `primary` |
| `bg` | Page background |
| `surface` | Cards, bars, sheets |
| `surface-alt` | Table header, skeleton, secondary panels |
| `border` | Lines and outlines |
| `text` | Main text |
| `text-muted` | Secondary text |
| `text-disabled` | Disabled text |

### 1.2 Theme 1 – Violet (default)

| Token | Light | Dark |
|-------|-------|------|
| `primary` | `#5B21B6` | `#7C3AED` |
| `primary-hover` | `#4C1D95` | `#6D28D9` |
| `primary-soft` | `#EDE4FB` | `#2B2147` |
| `primary-text` | `#5B21B6` | `#A78BFA` |
| `on-primary` | `#FFFFFF` | `#FFFFFF` |
| `bg` | `#FBF6E9` | `#120E1C` |
| `surface` | `#FFFFFF` | `#1C1628` |
| `surface-alt` | `#F4ECD8` | `#262036` |
| `border` | `#EADFC4` | `#2E2542` |
| `text` | `#1F1730` | `#F3EEFF` |
| `text-muted` | `#6B6280` | `#B3A9C9` |
| `text-disabled` | `#A8A1B8` | `#6F6586` |

### 1.3 Theme 2 – Ocean (blue)

| Token | Light | Dark |
|-------|-------|------|
| `primary` | `#0369A1` | `#0369A1` |
| `primary-hover` | `#075985` | `#0284C7` |
| `primary-soft` | `#E0F2FE` | `#12304A` |
| `primary-text` | `#0369A1` | `#38BDF8` |
| `on-primary` | `#FFFFFF` | `#FFFFFF` |
| `bg` | `#F2F8FC` | `#0B1520` |
| `surface` | `#FFFFFF` | `#121F2D` |
| `surface-alt` | `#E6EFF6` | `#1A2B3D` |
| `border` | `#D3E2EE` | `#23384D` |
| `text` | `#0F1F2E` | `#EAF4FB` |
| `text-muted` | `#55697C` | `#9FB5C8` |
| `text-disabled` | `#9DB0C0` | `#5B7083` |

### 1.4 Theme 3 – Forest (green)

| Token | Light | Dark |
|-------|-------|------|
| `primary` | `#166534` | `#15803D` |
| `primary-hover` | `#14532D` | `#166534` |
| `primary-soft` | `#DCFCE7` | `#14301E` |
| `primary-text` | `#166534` | `#4ADE80` |
| `on-primary` | `#FFFFFF` | `#FFFFFF` |
| `bg` | `#F5F8F1` | `#0D1710` |
| `surface` | `#FFFFFF` | `#14211A` |
| `surface-alt` | `#E8EFE0` | `#1D3025` |
| `border` | `#D6E2CB` | `#27402F` |
| `text` | `#14201A` | `#ECF7EF` |
| `text-muted` | `#5B6B60` | `#A3B9AA` |
| `text-disabled` | `#A0AEA4` | `#5F7566` |

### 1.5 Theme 4 – Sunset (orange)

| Token | Light | Dark |
|-------|-------|------|
| `primary` | `#C2410C` | `#C2410C` |
| `primary-hover` | `#9A3412` | `#EA580C` |
| `primary-soft` | `#FFEDD5` | `#3A2112` |
| `primary-text` | `#C2410C` | `#FB923C` |
| `on-primary` | `#FFFFFF` | `#FFFFFF` |
| `bg` | `#FFF7ED` | `#1A110B` |
| `surface` | `#FFFFFF` | `#251912` |
| `surface-alt` | `#FBEBD8` | `#33241A` |
| `border` | `#F1DCC3` | `#473425` |
| `text` | `#2A1A10` | `#FFF3E8` |
| `text-muted` | `#7A6252` | `#C9B3A1` |
| `text-disabled` | `#B9A596` | `#7D6A5B` |

### 1.6 Status colours (shared by all themes)

| Status | Light text | Light bg | Dark text | Dark bg |
|--------|-----------|----------|-----------|---------|
| Success | `#15803D` | `#DCFCE7` | `#4ADE80` | `#12301F` |
| Warning | `#B45309` | `#FEF3C7` | `#FBBF24` | `#35280B` |
| Danger | `#B91C1C` | `#FEE2E2` | `#F87171` | `#3A1517` |
| Info | `#1D4ED8` | `#DBEAFE` | `#60A5FA` | `#142A4A` |

### 1.7 Chart colours (same order in all themes)

`#5B21B6` violet · `#0EA5E9` sky · `#F59E0B` amber · `#10B981` green · `#EF4444` red · `#EC4899` pink · `#64748B` slate.
In Dark mode use the same hues, lightened by about 15 %.

### 1.8 Colour rules
- Normal text on its background: contrast **4.5 : 1 or higher**. Large text and icons: **3 : 1 or higher**.
- Use at most **one** accent colour per screen (the theme `primary`). Status colours only for status.
- Never use pure black (`#000`) as the page background in Dark mode. Use `bg`.
- Never show meaning by colour alone. Always add an icon or text.
- Theme follows the device setting by default. The user can choose Light, Dark or System.
- Dark mode uses borders instead of shadows to separate surfaces.
- Map tiles and charts switch to their dark style in Dark mode.

### 1.9 CSS variables (implementation)

```css
:root, [data-theme="violet"][data-mode="light"] {
  --primary:#5B21B6; --primary-hover:#4C1D95; --primary-soft:#EDE4FB;
  --primary-text:#5B21B6; --on-primary:#FFFFFF;
  --bg:#FBF6E9; --surface:#FFFFFF; --surface-alt:#F4ECD8; --border:#EADFC4;
  --text:#1F1730; --text-muted:#6B6280; --text-disabled:#A8A1B8;
}
[data-theme="violet"][data-mode="dark"] {
  --primary:#7C3AED; --primary-hover:#6D28D9; --primary-soft:#2B2147;
  --primary-text:#A78BFA; --on-primary:#FFFFFF;
  --bg:#120E1C; --surface:#1C1628; --surface-alt:#262036; --border:#2E2542;
  --text:#F3EEFF; --text-muted:#B3A9C9; --text-disabled:#6F6586;
}
/* Repeat the same block for ocean, forest, sunset using the tables above. */
html { color-scheme: light dark; }
```

Apply `data-theme` and `data-mode` before the first paint (inline script in `<head>`) so there is no flash of the wrong colours.

---

## 2. Typography

### 2.1 Fonts

| Use | Font | Fallback |
|-----|------|----------|
| English / numbers | **Inter** | `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` |
| Marathi / Hindi (Devanagari) | **Noto Sans Devanagari** | `Mukta, "Nirmala UI", sans-serif` |
| IDs and codes (optional) | **JetBrains Mono** | `ui-monospace, monospace` |

- Weights used: **400** (regular), **600** (semibold), **700** (bold). Nothing else.
- Self-host WOFF2 files, Latin + Devanagari subsets, `font-display: swap`.
- Devanagari gets **+10 % line-height** because of top and bottom marks.
- No ALL CAPS, no letter-spacing and no italic for Marathi text.

### 2.2 Type scale (px)

| Style | Mobile (< 768) | Tablet (768–1023) | Desktop (≥ 1024) | Weight |
|-------|---------------|-------------------|------------------|--------|
| `display` | 28 / 36 | 30 / 38 | 32 / 40 | 700 |
| `h1` | 22 / 30 | 23 / 31 | 24 / 32 | 700 |
| `h2` | 18 / 26 | 18 / 26 | 18 / 28 | 600 |
| `h3` | 16 / 24 | 16 / 24 | 16 / 24 | 600 |
| `body` | 15 / 24 | 15 / 24 | 14 / 22 | 400 |
| `body-strong` | 15 / 24 | 15 / 24 | 14 / 22 | 600 |
| `body-sm` | 13 / 20 | 13 / 20 | 13 / 20 | 400 |
| `caption` | 12 / 18 | 12 / 18 | 12 / 16 | 400 |
| `label` | 11 / 14 | 12 / 16 | 12 / 16 | 600 |
| `button` | 15 / 20 | 15 / 20 | 14 / 20 | 600 |

Format is `font-size / line-height` in px. Use `rem` in code (1 rem = 16 px).

### 2.3 Text colour roles

| Role | Token | Used for |
|------|-------|----------|
| Main text | `text` | Titles, body, values |
| Secondary text | `text-muted` | Captions, timestamps, hints, placeholders |
| Disabled text | `text-disabled` | Disabled controls |
| Link / active | `primary-text` | Links, active tab, active icon |
| On filled button | `on-primary` | Text on `primary` |
| Error text | Danger text | Validation errors |

### 2.4 Text rules
- Minimum text size: **12 px** (captions only). Body never below **14 px**.
- Line length: **45–75 characters** for paragraphs. Max width **680 px**.
- Support OS text scaling up to **130 %** without clipped or overlapping text.
- Align text left. Centre only short titles or empty-state messages.
- Titles can wrap to 2 lines. Sub-text truncates with an ellipsis after 1–2 lines.

---

## 3. Spacing, Radius, Elevation

### 3.1 Spacing (4 px base)
Allowed values only: **4, 8, 12, 16, 20, 24, 32, 40, 48, 64**.

| Use | Mobile | Tablet | Desktop |
|-----|--------|--------|---------|
| Screen side padding | 16 | 24 | 24 (32 at ≥ 1536) |
| Card padding | 16 | 16 | 20 |
| Gap between cards | 12 | 16 | 24 |
| Gap between sections | 24 | 32 | 32 |
| Gap icon ↔ text | 8 | 8 | 8 |
| Form field gap | 16 | 16 | 20 |

### 3.2 Radius

| Token | px | Use |
|-------|----|-----|
| `r-sm` | 6 | Small chips, tags |
| `r-md` | 12 | Inputs, buttons, thumbnails |
| `r-lg` | 16 | Cards, chat bubbles, drawers |
| `r-xl` | 24 | Bottom bar, bottom sheets |
| `r-full` | 999 | Pills, avatars, round buttons |

### 3.3 Elevation (shadows)

| Level | Light | Dark |
|-------|-------|------|
| `e0` | none | none |
| `e1` card | `0 1px 3px rgba(31,23,48,.08)` | none, 1 px `border` only |
| `e2` menu / bar | `0 4px 16px rgba(31,23,48,.10)` | `0 4px 16px rgba(0,0,0,.45)` |
| `e3` modal / drawer | `0 16px 48px rgba(31,23,48,.18)` | `0 16px 48px rgba(0,0,0,.60)` |

---

## 4. Responsive System (all devices)

### 4.1 Breakpoints

| Name | Width (px) | Devices | Columns | Gutter | Side margin |
|------|-----------|---------|---------|--------|-------------|
| `xs` | 320–359 | Small phones | 4 | 12 | 12 |
| `sm` | 360–479 | Normal phones (design base: **360 × 800**) | 4 | 16 | 16 |
| `md` | 480–767 | Large phones, foldables | 8 | 16 | 20 |
| `lg` | 768–1023 | Tablets (portrait) | 8 | 20 | 24 |
| `xl` | 1024–1279 | Tablets (landscape), small laptops | 12 | 24 | 24 |
| `2xl` | 1280–1535 | Laptops, desktops | 12 | 24 | 24 |
| `3xl` | ≥ 1536 | Large monitors | 12 | 24 | 32 |

- Design **mobile first**. Start at 360 px, then add rules upward.
- Test widths: **320, 360, 390, 412, 600, 768, 820, 1024, 1280, 1440, 1920**.
- No horizontal scrolling at any width (except tables and charts inside their own scroll area).
- Max content width: **1600 px**, centred. Reading text: **680 px**.
- Use `rem`, `%`, `flex`, `grid` and `clamp()`. Avoid fixed widths. Use `min-height`, not fixed height.
- Use `100dvh` instead of `100vh` so the mobile browser bar does not hide content.

### 4.2 Layout changes by size

| Element | Mobile (< 768) | Tablet (768–1023) | Desktop (≥ 1024) |
|---------|---------------|-------------------|------------------|
| Main navigation | **Bottom bar, 3 items** | Bottom bar or 72 px side rail | **Left sidebar** 248 px (72 px collapsed) |
| Top bar | 56 px | 56 px | 64 px |
| Page columns | 1 | 1–2 | 2–3 (12-col grid) |
| Card grid | 1 column | 2 columns | 3–4 columns |
| Data tables | Stacked cards | Table with scroll | Full table |
| Filters | Bottom sheet | Side panel / sheet | Inline toolbar |
| Details panel | Full screen | Right drawer 420 px | Right drawer 480 px |
| Dialogs | Bottom sheet (full width) | Centred 520 px | Centred 520 / 720 px |

### 4.3 Safe areas and orientation
- Add device safe-area insets: top (notch), bottom (home bar), left/right (landscape).
  `padding-bottom: env(safe-area-inset-bottom)`.
- Use `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`.
- Landscape phones: hide the bottom label text, reduce bar height to **48 px**.
- Keyboard open: the input stays visible above the keyboard. The bottom bar hides.

### 4.4 Touch, mouse and keyboard

| Input | Minimum size | Notes |
|-------|--------------|-------|
| Touch (mobile, tablet) | **48 × 48 px** target, **8 px** gap | Primary actions in the bottom 40 % of the screen |
| Mouse (desktop) | **32 × 32 px** (40 px preferred) | Show hover state |
| Keyboard | Visible focus ring **2 px** `primary-text`, **2 px** offset | Logical tab order |

---

## 5. Layout Dimensions (px)

### 5.1 Mobile app (reference 360 × 800)

```
┌──────────────────────────────┐
│ Status bar (system inset)    │
│ App bar                  56  │
├──────────────────────────────┤
│ Content area                 │
│ (scrolls, side padding 16)   │
│                              │
├──────────────────────────────┤
│ Bottom bar 64 + safe inset   │
└──────────────────────────────┘
```

| Part | Size |
|------|------|
| App bar | 56 px high, icons 24 px in 48 px targets |
| Bottom bar | 64 px + safe-area bottom, top corners 24 px, 1 px top border |
| Bottom bar items | 3 items: left, **centre (main)**, right |
| Side items | Icon 24 px + label 11 px, target min 72 × 48 px |
| Centre item | Round **60 px** button, raised **16 px** above the bar, ring 4 px in `bg` colour, icon 28 px |
| Active indicator | 3 × 20 px pill above the icon, `primary-text` |
| Content bottom padding | 64 + 16 + safe inset (so nothing hides behind the bar) |
| Floating items above bar | 16 px gap |

Bottom bar position math at 360 px width: side margin 24 · left item 72 · flexible space · centre 60 · flexible space · right item 72 · side margin 24.

### 5.2 Web app

```
┌──────────────────────────────────────────────────────┐
│ Top bar 64                                           │
├──────────┬───────────────────────────────────────────┤
│ Sidebar  │ Page header 56–72                         │
│ 248 / 72 │ Content (12 columns, gutter 24, pad 24)   │
│          │                                           │
└──────────┴───────────────────────────────────────────┘
```

| Part | Size |
|------|------|
| Top bar | 64 px, sticky, `surface`, 1 px bottom border |
| Sidebar | 248 px expanded, 72 px collapsed, sticky, `surface`, 1 px right border |
| Sidebar item | 44 px high, radius 12, icon 20 px, text 14 px semibold, 12 px side padding |
| Active sidebar item | `primary-soft` background + 3 px `primary` bar on the left |
| Page header | 56 px (title only) to 72 px (title + actions) |
| Content padding | 24 px (32 px at ≥ 1536) |
| Right drawer | 480 px (420 px on tablet), full width on mobile |
| Auto-collapse sidebar | Below 1280 px |

---

## 6. Component Sizes (px)

| Component | Mobile | Desktop | Radius | Notes |
|-----------|--------|---------|--------|-------|
| Primary button | 48 high | 40 high | 12 | Min width 96, side padding 20 |
| Small button | 40 | 32 | 10 | Secondary actions |
| Icon button | 48 × 48 | 40 × 40 | full | Icon 24 / 20 |
| Text input / select | 48 high | 40 high | 12 | Side padding 14, 1 px border, focus 2 px |
| Text area | min 96 | min 96 | 12 | Grows with text |
| Search field | 48 | 40 | full | Icon 20 on left |
| Chip / status tag | 28 | 24 | 6 or full | Side padding 8–10, icon 14, text 11–12 |
| Card | auto | auto | 16 | 1 px `border`, padding 16 / 20 |
| List row | 72 | 52 (40 compact) | 0 or 12 | Left icon 40 |
| Table header | – | 44 | 0 | `surface-alt` |
| Avatar | 40 / 72 | 28 / 36 / 72 | full | Initials on `primary-soft` |
| Thumbnail | 72 × 72 | 72 × 72 | 12 | Photo tiles |
| Chat bubble | max 80 % width | max 520 | 16 | Tail corner 4 |
| Bottom sheet | max 90 % height | – | 24 top | Drag handle 4 × 36 |
| Modal | – | 520 / 720 wide | 16 | Overlay black 40 % |
| Toast | full width − 32 | 360 wide | 12 | 48 high, 16 above bottom bar |
| Tooltip | – | auto, text 12 | 8 | Padding 8 |
| Divider | 1 px | 1 px | – | `border` |
| Skeleton | – | – | match shape | `surface-alt`, shimmer 1.2 s |

### Icons
- Style: outline, **1.75 px** stroke, rounded ends (Lucide or Material Symbols Rounded).
- Sizes: **16** (inside chips), **20** (desktop default), **24** (mobile default), **28** (centre button), **48–120** (empty states).
- Active icon may use the filled style. Colour: `text-muted` normal, `primary-text` active.

### Button states

| State | Look |
|-------|------|
| Default | `primary` background, `on-primary` text |
| Hover (desktop) | `primary-hover` |
| Pressed | `primary-hover` + scale 0.97 |
| Focus | 2 px ring `primary-text`, 2 px offset |
| Disabled | `surface-alt` background, `text-disabled` text |
| Loading | 20 px spinner replaces the label, width stays the same |

---

## 7. Motion

| Item | Duration | Easing |
|------|----------|--------|
| Hover / colour change | 120 ms | ease-out |
| Button press | 100 ms | ease-in-out |
| Tab / page content change | 200 ms fade | ease-out |
| Bottom sheet / drawer / modal | 220–280 ms | cubic-bezier(.2, .8, .2, 1) |
| Sidebar collapse | 200 ms | ease-in-out |
| Skeleton shimmer | 1.2 s loop | linear |

- Animate only `opacity` and `transform` (smooth on low-end devices).
- Respect "Reduce motion": turn off slides, pulses and shimmer.

---

## 8. Images and Assets

| Item | Rule |
|------|------|
| Format | WebP or AVIF for photos, SVG for icons and logos |
| List thumbnails | 200–320 px wide |
| Full images | Max 1280 px, quality 75 % |
| Aspect ratios | 1:1 (thumbnails), 4:3 (photos), 16:9 (banners/maps) |
| Placeholder | Blurred or `surface-alt` block while loading |
| Loading | `loading="lazy"` for everything below the first screen |
| Logo | Mark 28 px (app bar), 32 px (web top bar), 64 px (login/splash) |

---

## 9. Fast and Lazy Loading (design side)

- Show **skeleton** placeholders within 100 ms. Never a full-screen blocking spinner.
- Skeleton shapes match the final layout (same height, radius and spacing) so the page does not jump (layout shift below **0.1**).
- Reserve space for images and charts using fixed aspect ratios.
- Load only the first screen at start. Load other screens, charts, maps and heavy images when they are opened or scroll into view.
- Long lists render only visible rows, **20 items per page**.
- Fonts: only 3 weights, subset files, `font-display: swap`.
- Targets: first content under **2 s** on 4G, tab or page change under **150 ms**.

---

## 10. Accessibility

- Contrast as in section 1.8, checked in all 4 themes, in both Light and Dark.
- Every icon-only button has a text label for screen readers.
- Touch and mouse sizes as in section 4.4.
- Focus ring is always visible.
- Layout works at 200 % browser zoom and 130 % system font size.
- Status is shown by icon + text + colour together.

---

## 11. Quick Reference Card

| Item | Value |
|------|-------|
| Design base width | 360 px |
| Spacing unit | 4 px |
| Mobile side padding | 16 px |
| Card radius | 16 px |
| Input / button radius | 12 px |
| Mobile button / input height | 48 px |
| Desktop button / input height | 40 px |
| Mobile app bar | 56 px |
| Mobile bottom bar | 64 px + safe area |
| Centre button | 60 px (raised 16 px) |
| Web top bar | 64 px |
| Web sidebar | 248 px / 72 px |
| Body text | 15 px mobile / 14 px desktop |
| Min touch target | 48 × 48 px |
| Fonts | Inter + Noto Sans Devanagari |
| Themes | Violet (default), Ocean, Forest, Sunset |
| Modes | Light, Dark, System |
