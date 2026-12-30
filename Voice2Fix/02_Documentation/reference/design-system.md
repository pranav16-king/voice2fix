# Voice2Fix design system

This shared design system applies to the Flutter mobile app and React web app. It adapts the supplied HealthOS screen reference: warm paper backgrounds, white cards, a quiet violet accent, generous rounded corners, compact pill controls, and soft shadows. Voice2Fix retains its civic reporting content, features, and real API data.

## Theme presets

Both clients provide Light, Dark, Black, and Grey presets. Theme choice controls the complete palette.

| Preset | Background | Surface | Raised surface | Border | Main text | Accent |
| --- | --- | --- | --- | --- | --- | --- |
| Light | `#F3F0EA` | `#FFFEFC` | `#EFEAE4` | `#E5DFD8` | `#29252D` | `#7A5BB8` |
| Dark | `#17151A` | `#211F25` | `#2C2931` | `#39353D` | `#F2EEF4` | `#B8A1EB` |
| Black | `#000000` | `#0B0B0B` | `#161616` | `#2A2A2A` | `#F5F5F5` | `#D5C5F7` |
| Grey | `#E5E1DE` | `#F5F2EE` | `#E8E3DF` | `#D1CAC6` | `#29252D` | `#71578F` |

The canonical web tokens live in `frontend/src/theme/tokens.css`; Flutter equivalents live in `mobile/lib/core/theme/app_tokens.dart`. Components use semantic tokens so theme changes propagate across the application.

## Screen and component guidance

- Use warm neutral page surfaces and white content cards with a thin neutral border and restrained shadow.
- Use violet for primary actions, selected controls, focus indicators, voice states, and the transparent 3D assistant's halo.
- Keep message roles visually distinct: dark outgoing bubbles with light text, warm white assistant bubbles with dark text.
- Use rounded cards and pill shaped chat controls. Keep cards spacious enough for English, Hindi, and Marathi content.
- Preserve the 3D agent, draft history, recent and new chats, notifications, app settings, AI settings, voice controls, photo and location actions, and every existing flow when refining layouts.
- Agent activity reflects server reported steps. Never display invented analysis, case records, location, or statistics.
- Keep status colors meaningful: green for success, amber for pending or warning, red for errors, and neutral for informational states. Pair color with readable text or an icon.
- Respect reduced motion, keyboard focus, screen reader labels, and minimum touch sizes.

## Settings and persistence

Application settings (appearance, language, and notifications) remain separate from AI and voice settings (reply mode, language behavior, microphone, and playback controls). Each group has a separate entry point and persisted values.

- Web stores the selected palette in `ag-theme`.
- Mobile stores the preset in `voice2fix_theme_preset` and migrates a supported prior `voice2fix_theme_mode` value.
- Voice and AI preferences are stored separately from application appearance.
