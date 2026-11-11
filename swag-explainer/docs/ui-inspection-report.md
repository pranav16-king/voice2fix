# SWAG UI Inspection & Visual Asset Design Report
**Ecosystem:** SWAG (Software & Web Applications Guild) Grievance Redressal Ecosystem  
**Event:** HackFusion 2026 · Host: SGGS IE&T, Vishnupuri, Nanded, Maharashtra  
**Author:** Lead Visual Assets & Brand Designer  
**Status:** Complete & Verified Against All Source Assets  

---

## Executive Summary & Design System Foundations

This document establishes the official visual reference, real UI labels, layout architectures, color schemes, and asset inventory for the SWAG Remotion Explainer Video.

All visual components adhere to a **strict Light Theme Visual System**:
- **Bright White:** `#FFFFFF` (Card surfaces, modal frames, top bars)
- **Soft Off-White:** `#F8FAFC` (Canvas background, sub-panels, table headers)
- **Light Grey / Neutral:** `#F1F5F9` / `#E2E8F0` (Borders, divider lines, disabled tags)
- **Deep Navy / Slate:** `#0F172A` (Primary headings, high-contrast labels, dark code blocks)
- **Primary Violet / Brand:** `#7C3AED` / `#6D28D9` (Brand primary, active buttons, key badges)
- **Accent Indigo / Blue:** `#6366F1` / `#2563EB` (Secondary actions, links, routing indicators)
- **Teal / Cyan:** `#0D9488` / `#06B6D4` (RAG vector memory, knowledge retrieval indicators)
- **Amber / Warning:** `#D97706` / `#F59E0B` (SLA watchlists, at-risk flags, medium risk)
- **Emerald Green / Success:** `#16A34A` / `#10B981` (Resolved tickets, on-time indicators, auto-route OK)
- **Crimson Red / Alert:** `#DC2626` / `#EF4444` (**Strictly reserved** for SLA breaches, sensitive flags, and citizen disputes)

### Typography Stack
1. **Primary UI Typography:** `Plus Jakarta Sans` (weights: 400, 500, 600, 700, 800)
2. **Monospace & Reference Codes:** `JetBrains Mono` (weights: 400, 600, 700) for Ticket IDs, Draft IDs, Traces, Latencies, and JSON payloads.

---

## 1. Inventory & Inspection of Usable PNG Screenshots

Nine master screenshots exist in the repository, representing high-fidelity Figma architectural canvases and Command Center modules. All have been sanitized, renamed into URL-safe formats, and copied to `swag-explainer/public/assets/screenshots/`.

| Clean Filename | Source File | Dimensions | Aspect Ratio | Primary Visual Focus |
|---|---|---|---|---|
| `agent1-intake.png` | `agent 1/Agent 1_ Conversational Intake Workflow.png` | 1672 × 941 | ~16:9 | 6 phone screens: Voice/Text chat, Structured Draft v2, Modify Choice, Modify via Chat v3, Manual Edit, Ticket Created (`GRV-20261109-0017`). Lower panels show ID Lifecycle, 6-step Workflow, Data Payload JSON, Technology & Models, Observability, and Key Rules. |
| `agent1-modify-v3.png` | `agent 1/Modify Draft v3_ Image Evidence Workflow.png` | 1024 × 1536 | 2:3 | Single enlarged phone showing Marathi voice patch update ("Gate 2 nahi, Gate 4 ahe"), Photo attachment cards, Image actions (Crop, Enhance, Rotate, Compress, Remove), Modified Fields diff (`Gate 2 → Gate 4`), and Draft Version History (`v1 → v2 → v3`). |
| `agent1-draft-flow.png` | `agent 1/SWAG HackFusion Draft Modification Flow.png` | 1672 × 941 | ~16:9 | 5 phone screens: 1. Modify via Chat, 2. Edit Draft Manually, 3. Add Evidence (Camera live viewfinder with pothole), 4. Manage & Review Evidence (AI Image Analysis: Pothole / major), 5. Confirm Update (`DRF-20261109-0042`). Lower panels show End-to-End Workflow, ID Lifecycle, Tech & Observability. |
| `agent2-policy.png` | `agent 2/Safety & Policy Command Center.png` | 1671 × 941 | ~16:9 | Left: Citizen phone status showing Under Human Review & Identity Hiding Enabled. Center: Command Center Review Queue (`48 In Review`, `12 Sensitive`, `8 Identity-Hiding`, `16 Auto-Route`, `6 Auto-Resolve`). Detail panel for `GRV-20261109-0017` showing Rule R-01, R-02 applied (`HUMAN_REVIEW_RESTRICTED`). Right: Category Master Source of Truth table and Policy Config (v3). Lower panels: Decision Workflow, System Architecture, Decision Record JSON, Rules R-01..R-10, Observability & Governance. |
| `agent3-rag.png` | `agent 3/Case Memory RAG Evidence Command Center.png` | 1672 × 941 | ~16:9 | Left: Pipeline position (Agent 1 → Agent 3 → Agent 2 → Agent 6) and Command Center sidebar. Center: RAG Evidence Query (`GRV-20261109-0017`) with Top-3 historical matches (`H-0412` sim 0.93, `H-0389` sim 0.88, `H-0298` sim 0.84), Evidence Synthesis, and Key Stats (3 cases, 100% resolution, ~6 days avg). Right: Image Evidence RAG with visual embedding & AI Photo Note. Lower panels: Data Sources, RAG Workflow (Ingest → Embed → Vector Store Qdrant → Retrieve → Synthesize), Index Verification (G-08), Rules G-01..G-09. |
| `agent4-duplicate.png` | `agent 4/Duplicate Detection Command Center Dashboard.png` | 1672 × 941 | ~16:9 | Left: Pipeline position & Citizen mobile card showing "Similar Issue Found: Linked to Incident `INC-20261109-0042` (3 related reports) — You will get individual updates". Center: Incident Management Dashboard (`24 Active Incidents`, `67 Grouped Tickets`, `18 New Candidates`, `52% Auto-Linked`, `0 Silent Drops`). Candidate linking table, Location Cluster Map, Incident Group details (`INC-20261109-0042`, Category: Roads > Potholes, PWD, 3 tickets), and Member Tickets table (`GRV-0017`, `GRV-0019`, `GRV-0021`). Right: Multi-Factor Scoring Formula ($0.45S + 0.25G + 0.15T + 0.10C + 0.05I$), Hard Gates, Rules D-01..D-10. Lower panels: Workflow, Data Entities, Example Scoring Breakdown (dup_score = 0.879), Observability & Audit. |
| `agent5-sla.png` | `agent 5/Predictive Intelligence Command Center Dashboard.png` | 1672 × 941 | ~16:9 | Left: Pipeline position. Center: Predictive Dashboard (`12 At Risk (≥ 0.75)`, `28 Watchlist (0.60–0.74)`, `146 On Track`, `9 Recurring Issues (Chronic)`, `4 Bottlenecks`). SLA Risk Monitor table (`GRV-0017`, Risk 0.88, Breach Prob 88%, At Risk), AI Risk Explanation card, Department Bottleneck Bar Chart (Public Works 34, Maintenance 21, Estate 12, IT 8, Others 6), and Alert & Escalation Queue. Right: SLA Statistics Gauge (88% breach probability, 5d/7d elapsed), Recurrence Detection card ("Roads > Potholes, Vishnupuri Gate 4, Recurred 4 times in last 60 days"), and Citizen Mobile SLA alert card. Lower panels: Risk formula ($\text{Risk} = w_1 T + w_2 D_{60} + w_3 H + w_4 S$), Workflow, Data & Config, Rules P-01..P-10. |
| `agent6-action.png` | `agent 6/Agent 6 Action Command Center.png` | 1672 × 941 | ~16:9 | Left: Pipeline position & Citizen timeline showing `Submitted → Assigned to PWD → Work Order Created WO-20261109-017 → In Progress → Confirm / Dispute`. Center: Action Center (`128 Actions Today`, `126 Successful 98.4%`, `2 Retried`, `0 Failed DLQ`, `4 Awaiting Approval High Risk`). Recent Action Executions table, Action Details card, Approval Queue for High Risk (`ticket.close`, `incident.split`, `identity.reveal`), Outbox & Delivery pipeline, and Webhook Integrations (Mock, n8n, Zapier, WhatsApp Twilio). Right: Tool Registry Allowlist (11 tools with tiers LOW, MED, HIGH), Multi-Channel Notification grid. Lower panels: Action Layer Architecture, Mock Backend Specs, Rules T-01..T-11, Observability & Traces. |
| `architecture-diagram.png` | `swag-ui/mermaid-diagram (2).png` | 2550 × 2936 | ~1:1.15 | Complete architectural hierarchy (Black background). Top: Status Notifications, Citizen. Layer 2: Applications (Command Center, Admin Console, Department App, Citizen App). *Note: Per `factual-dossier.md`, Admin Console & Department App are conceptual legacy labels in this diagram; the authoritative architecture has strictly two apps: Citizen Mobile App & Officer Command Center Web App.* Layer 3+: API Gateway, Auth, AI Orchestrator, Agents 1–6. |
| `swag-ui-index.png` | Rendered `swag-ui/index.html` (Splash) | 1440 × 1000 | ~16:11 | Live interactive iPhone 16 Pro vertical scroll-snap studio prototype showing Screen 01 (`SWAG GRIEVANCE ASSISTANT`). |
| `figma-board-canvas.png` | Rendered `swag-ui/generate_ui.py` | 1800 × 1000 | 9:5 | Live rendered Figma-style board showing horizontal 15-screen mobile artboard flow. |
| `figma-board-command.png` | Rendered `swag-ui/generate_ui.py` | 1600 × 1000 | 16:10 | Live rendered Admin Command Center Portal showing Trace `#TRC-892109` Chain of Thought and Dispatch Stream. |
| `ui-citizen-home.png` | Rendered `swag-ui/index.html` (#screen-home) | 1280 × 950 | ~4:3 | Live Citizen Home Dashboard inside iPhone chassis (`Namaskar, Pranav`, `Report a Grievance`, `Recent Grievances`). |
| `ui-citizen-intake.png` | Rendered `swag-ui/index.html` (#screen-intake) | 1280 × 950 | ~4:3 | Live Conversational Intake chat screen with Marathi/Hindi/Sensitive quick chips. |
| `ui-citizen-draft.png` | Rendered `swag-ui/index.html` (#screen-draft) | 1280 × 950 | ~4:3 | Live AI Draft Verification gate (`DRF-20261109-0042`, Policy Gate Conf: 0.94). |
| `ui-citizen-timeline.png` | Rendered `swag-ui/index.html` (#screen-track) | 1280 × 950 | ~4:3 | Live Resolution Timeline (`#GRV-20261109-0017`) and Dispute button. |

---

## 2. In-Depth Inspection of `swag-ui/index.html` & `generate_ui.py`

The codebase contains two distinct UI implementations:
1. **`swag-ui/index.html`**: A live, interactive **iPhone 16 Pro Vertical Scroll-Snap Prototype** featuring 16 mobile screens inside a simulated hardware chassis with dynamic island and sticky iOS status bar.
2. **`swag-ui/generate_ui.py`**: A generator script producing a **4-Tab Desktop Figma Board Canvas & Command Center Portal**, featuring horizontal 15-screen artboards and a 9-module responsive 3x3 desktop command center.

Both implementations have been visually inspected and screenshot via headless Edge rendering into `swag-explainer/public/assets/screenshots/`.

### 2.1 Color Tokens & Component Styling (from CSS `:root`)
```css
--primary: #7C3AED;        /* Violet-600 */
--primary-dark: #6D28D9;   /* Violet-700 */
--primary-light: #8B5CF6;  /* Violet-500 */
--primary-50: #F5F3FF;     /* Violet-50 tint for active cards */
--primary-100: #EDE9FE;    /* Violet-100 for chips and badges */
--primary-200: #DDD6FE;    /* Violet-200 for card borders */
--accent: #6366F1;         /* Indigo-500 */
--surface: #FFFFFF;        /* Pure white */
--bg: #F8FAFC;             /* Slate-50 off-white background */
--canvas: #0F172A;          /* Slate-900 for dark code blocks/chassis */
--text: #0F172A;            /* Slate-900 primary high-contrast text */
--text-muted: #64748B;      /* Slate-500 secondary labels */
--text-light: #94A3B8;      /* Slate-400 placeholder and helper text */
--border: #E2E8F0;          /* Slate-200 card and input border */
--border-light: #F1F5F9;    /* Slate-100 subtle divider */
--success: #10B981;         /* Emerald-500 resolved status */
--success-bg: #ECFDF5;      /* Emerald-50 badge background */
--warning: #F59E0B;         /* Amber-500 in-progress / watchlist */
--warning-bg: #FFFBEB;      /* Amber-50 badge background */
--danger: #EF4444;          /* Red-500 dispute / SLA breach */
--danger-bg: #FEF2F2;       /* Red-50 badge background */
```

### 2.2 Screen-by-Screen DOM & Label Specifications (`index.html`)

#### Screen 01: Flash / Splash Screen (`#screen-splash`)
- **Background:** Violet radial gradient (`#8B5CF6` → `#6D28D9` → `#4C1D95`)
- **Emblem:** Floating rounded square with white lightning bolt glyph
- **Labels:** `SWAG`, `GRIEVANCE ASSISTANT`, badge: `⚡ HackFusion 2026 Core`
- **Tagline:** *"Autonomous, proactive, multi-agent grievance redressal ecosystem with RAG memory & voice intake."*
- **Actions:** White primary button `Get Started →`, skip link `Already have an account? Sign In`

#### Screen 02: Onboarding Flow (`#screen-onboarding`)
- **Top Nav:** `SWAG · Onboarding`, `Skip` button
- **Illustration Card:** Soft purple card with robot avatar and 3 feature chips:
  - `🗣️ Voice Intake (Marathi/Hindi/EN)`
  - `🛡️ Policy & Sensitive Gate`
  - `⚡ Proactive SLA Breach Escalation`
- **Headings:** `Report · Track · Resolve with AI`
- **Body:** *"Speak messy complaints in your colloquial language. Our multi-agent system extracts structured details, checks past precedents, and routes directly to the department."*
- **Action:** `Choose Your Language →`

#### Screen 03: Language Selector (`#screen-language`)
- **Header:** `PREFERENCES`, `Choose Your Language`, `आपली भाषा निवडा · अपनी भाषा चुनें`
- **Language Options:**
  1. `English` — Default System Interface (Badge `A`, selected)
  2. `मराठी (Marathi)` — स्थानिक भाषा व व्हॉइस इनपुट (Badge `म` in amber)
  3. `हिंदी (Hindi)` — राष्ट्रीय भाषा व वॉइस इनपुट (Badge `हिं` in emerald)
- **Preview Box:** *"SWAG will adapt its intake, voice recognition, and draft suggestions to English."*
- **Action:** `Continue to Login →`

#### Screen 04: Login Page (`#screen-login`)
- **Header:** SWAG logo badge, `Welcome Back`, `Sign in to track complaints, view SLA alerts & submit issues.`
- **Form Fields:**
  - `Email Address`: pre-filled `pranav.khaire@gmail.com`
  - `Password`: pre-filled `SecurePass123!` with eye toggle
  - `Remember me` checkbox, `Forgot password?` link
- **Actions:** Primary button `Sign In →`, Divider `or continue with`, Google button `Continue with Google`, Footer `Don't have an account? Register Now`

#### Screen 05: Register Account (`#screen-register`)
- **Fields:** `Full Name` (`Pranav Khaire`), `Email Address` (`pranav.khaire@gmail.com`), `Mobile Number` (`+91 98765 43210`), `Create Password` (`StrongCitizen99!` with 80% green strength fill)
- **Checkbox:** `I agree to HackFusion AI Terms & Identity-Hiding Charter.`
- **Action:** `Register & Continue →`

#### Screen 06: Citizen Home Dashboard (`#screen-home`) — *Key Reference for Remotion Scene 03*
- **User Header:** Avatar circle `PK`, greeting: `Namaskar, Pranav 👋`, location: `Chhatrapati Sambhajinagar · Citizen`, badge: `● 6 Agents Active` (green `#065F46` on `#ECFDF5`)
- **Hero Report Banner:** Violet gradient banner with tag `🎙️ MULTIMODAL INTAKE ACTIVE`
  - Heading: `Report a Grievance`
  - Subtext: *"Speak, type or upload photo in Marathi, Hindi or English. Our AI drafts & routes it with zero manual delay."*
  - Dual Buttons: White pill `Voice Note` (with mic icon), semi-transparent pill `Type Issue`
- **Quick Actions Grid (4 Cards):**
  1. `My Queue` (`📋` in purple `#EDE9FE`)
  2. `Nearby Map` (`🗺️` in blue `#E0F2FE`)
  3. `SLA Alerts` (`🚨` in amber `#FEF3C7`)
  4. `Ask SWAG` (`🤖` in green `#DCFCE7`)
- **Recent Grievances Feed:**
  - Ticket 1: `#GRV-20261109-0017` · Badge `In Progress · 5d SLA` (amber) · Title: `Potholes near main road` · Meta: `🛣️ Public Works · 📍 Station Road, Ward 4`
  - Ticket 2: `#GRV-20261107-0026` · Badge `Resolved` (green) · Title: `Water supply pipeline burst` · Meta: `💧 Jal Nigam · 📍 Ward 12`
- **Persistent Bottom Nav Bar:**
  - `Home` (Active, violet)
  - `Track`
  - Floating Center Purple FAB (microphone icon, `#7C3AED` with shadow)
  - `Alerts`
  - `Profile`

#### Screen 07: Voice & Text Intake Chat (`#screen-intake`) — *Key Reference for Remotion Scene 03*
- **Header:** `← Dashboard`, `SWAG Intake Assistant`, `● Online` (green)
- **Bot Bubble:** `Namaskar! 🙏 Tell me your problem in your own words. You can speak in Marathi, Hindi, or English, or type.`
- **Preset Simulation Chips:**
  - `🛣️ मुख्य रस्त्यावर खड्डे (Marathi)`
  - `💧 पानी की पाइपलाइन टूटी (Hindi)`
  - `🔒 Hostel Ragging (Sensitive)`
- **User Voice Note Bubble (Simulated):**
  - Audio waveform card with duration `0:24`
  - Colloquial text: *"आमच्या मुख्य रस्त्यावर मोठे खड्डे पडले आहेत, पावसाळ्यात खूप पाणी साचते."*
- **Bot Response:** *"Structuring your complaint... Identified: Roads & Infrastructure. Location: Station Road. Generating confirmation draft."*
- **Bottom Composer:**
  - Circular mic button (toggles red pulse when recording with dynamic island banner)
  - Input field: `Type complaint or speak...`
  - Purple send button (paper airplane icon)

#### Screen 08: AI Draft & Confirmation Gate (`#screen-draft`) — *Key Reference for Remotion Scene 03*
- **Header:** `CITIZEN GATE`, `AI Draft Verification`
- **Draft Card Fields:**
  - `Reference ID`: `DRF-20261109-0042` (mono font, violet)
  - `Category (Source of Truth)`: Dropdown showing `Roads & Infrastructure (Public Works)`
  - `Extracted Description`: *"Large potholes on the main road causing severe traffic congestion and water logging during rains."*
  - `Location / Landmark`: `Chhatrapati Sambhajinagar, Station Road`
  - `Policy Gate Badge`: `✓ Policy Gate: Non-Sensitive | Auto-Route OK (Conf: 0.94)` (emerald background `#ECFDF5`)
- **Actions:** Big violet primary button `Confirm & Submit Ticket ✓`, scroll cue to Category Master

#### Screen 09: Category Master Directory (`#screen-category`)
- **Header:** `Category Master Sheet`, `Source of Truth with Department SLAs & Sensitive Flags`
- **List items:**
  1. `Roads & Infrastructure` · SLA: 7 Days · Dept: Public Works · `je.roads@college.edu`
  2. `Harassment & Anti-Ragging` · `🔒 Sensitive · 2d SLA` · Dept: Student Welfare · Identity Hiding Enforced
  3. `Water Supply & Leakage` · SLA: 4 Days · Dept: Jal Nigam Maintenance
  4. `Campus Security & Safety` · `🔒 Sensitive · 1d SLA` · Dept: Proctorial Board & Chief Security

#### Screen 10: Submission Success (`#screen-success`)
- **Circle Icon:** Green checkmark in `#DCFCE7` with glow
- **Headings:** `Grievance Submitted!`, `Recorded with zero silent drop guarantee.`
- **Reference Card:**
  - Label: `Official Ticket Reference`
  - Value: `#GRV-20261109-0042`
  - Routing: `⚡ Autonomous Route: Public Works Dept (SLA: 5 Days)`
- **Action:** `Track My Grievance →`

#### Screen 11: My Grievances Queue (`#screen-tickets`)
- **Header:** `My Grievances`, `3 Total` chip
- **Cards:**
  - `#GRV-20261109-0017` (In Progress · 5d SLA)
  - `#GRV-20261107-0026` (Resolved)
  - `#GRV-20261106-0011` (Action Required · Street light not working)

#### Screen 12: Grievance Details & Resolution Timeline (`#screen-track`)
- **Header:** `← Back`, `#GRV-20261109-0017`, badge `In Progress`
- **Complaint Summary:** `Potholes near main road`
- **Resolution Timeline:**
  - Node 1 (Green): `Submitted & AI Intake` · `09 Nov, 10:24 AM · Audio parsed`
  - Node 2 (Green): `Routed to Public Works` · `09 Nov, 10:25 AM · Auto-routed (0.94)`
  - Node 3 (Amber active): `In Progress (Field Alpha)` · `Expected in 5 days`
- **Dispute Button:** Light red outline button `Not Satisfied? Raise a Dispute`

#### Screen 13: Dispute & Reopen Mechanism (`#screen-dispute`)
- **Header:** `← Back`, `Raise a Dispute` (red)
- **Notice:** `Dispute Loop: Disputing automatically reopens your grievance for supervisor re-inspection.`
- **Fields:** `Reason for Dispute *` dropdown (`Issue not fully resolved`, `Problem has returned`, `Work was not completed`), `Additional Explanation` textarea
- **Action:** Red button `Reopen Grievance & Escalate`

#### Screen 14: Notifications & Proactive SLA Alerts (`#screen-notifications`)
- **Urgent Alert Card (Red border):** `🚨 Proactive SLA Breach Escalation` · `Predicted delay in #GRV-20261109-0017` · *"Historical analysis predicts monsoon delay. Pre-emptive alert sent to department supervisor."*
- **Update Card (Green border):** `✅ Status Update` · `#GRV-20261107-0026 Resolved`

#### Screen 15: Profile & Settings (`#screen-profile`)
- **User Info:** Avatar `PK`, `Pranav Khaire`, `pranav.khaire@gmail.com`, `+91 98765 43210`
- **Menu Items:** `🌐 Interface Language` (`English >`), `💻 Officer Command Center` (`>`), `Log Out` (red)

#### Screen 16: Officer Command Center Mini Summary (`#screen-command`)
- **Dark card `#0F172A`:**
  - `6 AI Agents Live Status`: Agents 1..6 all showing `● Online` (emerald)
  - `Langfuse Trace & CoT`:
    - `1. Intake (1.2s): Marathi audio parsed`
    - `2. Policy (0.4s): Sensitive: NO, Conf: 0.94`
    - `3. RAG (0.8s): 3 past road cases matched`
    - `4. Action (0.6s): Dispatched webhook to PWD`

---

### 2.3 Desktop Command Center Portal (`generate_ui.py`) — *Key Reference for Remotion Scene 06*

When rendered at desktop resolution (1600 × 1000), `generate_ui.py` produces the complete enterprise command center view:
- **Header Bar:**
  - Title: `Admin Command Center Live Portal`
  - Subtitle: *"Real-time agent orchestration, Langfuse traces, and proactive SLA mitigation console."*
  - Status Pill: `● Langfuse Trace Active` (emerald `#166534` on `#DCFCE7`)
  - Action Button: `Trigger Agent Triage` (violet `#7C3AED`)
- **Live Agentic Chain of Thought (Trace `#TRC-892109`):**
  - Enclosed in a deep navy card (`#0F172A`, border `#334155`, text `#FFFFFF`)
  - Meta header: `Duration: 2.4s · Model: gpt-4o / gemini` (emerald `#34D399`)
  - 4 Sequential Agent Boxes (`#1E293B`, border `#334155`):
    1. `1. INTAKE AGENT` (violet `#A78BFA`): *"Parsed Marathi voice memo into JSON payload with category 'Roads'."* · Confidence: 0.96
    2. `2. RAG MEMORY AGENT` (blue `#60A5FA`): *"Retrieved 3 historical precedents for pothole repairs in Sambhajinagar."* · Cosine sim: 0.88
    3. `3. POLICY AGENT` (amber `#FBBF24`): *"Verified Master Sheet. Sensitive=False, Identity-Hiding=False."* · Auto-Route Permitted
    4. `4. ACTION AGENT` (green `#34D399`): *"Dispatched PWD work ticket, fired webhook and sent WhatsApp notification."* · Executed in 0.4s
- **Live Grievance Dispatch Stream Table:**
  - White table on `#F8FAFC` background with header columns:
    `Reference ID | Citizen / Location | Category | Department | SLA Deadline | AI Actor Audit | Actions`
  - Row 1: `#GRV-102934` | Pranav K. · Sambhajinagar | Roads & Infrastructure | Public Works (PWD) | `2 Days (At Risk)` (amber) | `AI_SYSTEM (0.94)` (violet pill) | Button: `Inspect Trace`
  - Row 2: `#GRV-102976` | Rahul S. · SGGS Campus | Water Supply | Water & Drainage | `4 Days` (green) | `AI_SYSTEM (0.91)` | Button: `Inspect Trace`
  - Row 3: `#GRV-102915` | Anonymous · Vishnupuri | Public Safety (Harassment) | Campus Proctor Office | `24 Hours` (red) | `HUMAN REVIEW (SENSITIVE)` (red pill) | Button: `Review Case` (red border)

---

## 3. Real / Implemented vs. Illustrative / Conceptual Classification

To maintain 100% intellectual honesty and transparency in the video, every scene is strictly classified as follows:

| Screen / Component | Real / Implemented vs Illustrative Concept | Exact Technical State & Ground Truth |
|---|---|---|
| **Citizen Mobile App: Splash, Onboarding, Language Selection** | **Real / Implemented** | Fully interactive in `swag-ui/index.html`. Functional language toggle updates system strings to English, Marathi, or Hindi. |
| **Citizen Mobile App: Voice & Text Intake Chat (Scene 03)** | **Real / Implemented (Prototype)** | Fully interactive in `swag-ui/index.html`. Preset buttons trigger colloquial Marathi, Hindi, and sensitive ragging scenarios. Audio waveform simulation and STT parsing to structured JSON implemented. |
| **Citizen Mobile App: AI Draft & Citizen Confirmation Gate (Scene 03)** | **Real / Implemented** | Fully implemented in `swag-ui/index.html` and verified in `agent 1` scripts. Directly enforces the mandatory brief requirement: **Draft ≠ Ticket** until confirmed. |
| **Citizen Mobile App: Resolution Timeline & Dispute Loop (Scene 03)** | **Real / Implemented** | Implemented with live DOM status transitions in `index.html`. Raising dispute triggers ticket reopening and status badge shift. |
| **Officer Command Center: Review Queue & Triage Table (Scene 06)** | **Real / Implemented (UI & Schema)** | Live interactive table in `swag-ui/index.html` (Screen 16) and `generate_ui.py` (Portal view). Maps directly to `category_master.json` and `category_master.csv`. |
| **Officer Command Center: Langfuse Chain of Thought Trace Visualizer (Scene 06)** | **Real / Implemented UI & Backend Spec** | Working UI recreation in `generate_ui.py` with exact trace parameters (`#TRC-892109`, 2.4s latency, 4-step CoT). Backend logging specification defined in `solution.md` under actor `AI_SYSTEM`. |
| **Agent 2: Safety & Policy Gate Rule Engine (Scene 06 & 07)** | **Deterministic Rule Specification (Real Code Logic)** | Rules R-01 through R-10 strictly coded in logic. Category Master is hardcoded source of truth. Sensitive cases strictly locked from auto-close. |
| **Agent 3: Qdrant Vector RAG Evidence Retrieval (Scene 07)** | **Real Data & Schema Implementation** | Vector schemas (`grievances_v1`, `grievance_images_v1`), top-$k$ retrieval logic ($k=3$), and index health checks verified in `agent 3`. |
| **Agent 4: Multi-Factor Duplicate Clustering (Scene 08)** | **Real Mathematical Model & Data Schema** | Formula $0.45S + 0.25G + 0.15T + 0.10C + 0.05I$ and incident linking (`INC-20261109-0042`) implemented in `agent 4/duplicate_agent.py`. Zero silent drops guarantee strictly preserved. |
| **Agent 5: Predictive SLA Risk Formula & Bottleneck Chart (Scene 09)** | **Real Statistical Model & UI Spec** | Risk calculation based on duration percentiles ($p75/p90$), stagnation, and historical department breach rates. UI bar chart reflects real seeded case numbers (PWD: 34, Maintenance: 21, etc.). |
| **Agent 6: Tool Gateway Allowlist & Webhook Integrations (Scene 10)** | **Real Architecture & Schema** | 11 allowlisted tools categorized into LOW, MED, HIGH risk tiers. Mock backend and webhook dispatcher verified in `agent 6`. |
| **Full 15-Phone Horizontal Figma Artboard (`figma-board-canvas.png`)** | **Illustrative Figma Showcase Design** | Produced as an executive UI showcase in `generate_ui.py` for design system review, but derived from the real interactive components. |

---

## 4. Visual Assets & SVG Specifications Built for Remotion

All vector assets have been built and saved into `swag-explainer/public/assets/svg/` using high-precision SVG code and clean light-theme palettes:

1. **`swag-logo.svg`**:
   - Modern civic-tech brand lockup with gradient emblem (violet `#7C3AED` to primary blue `#2563EB`), crisp white internal S-energy bolt, dark navy bold typography (`SWAG`), violet uppercase subtext (`GRIEVANCE ASSISTANT`), and soft lavender tag pill (`HACKFUSION 2026`).
2. **`swag-logo-emblem.svg`**:
   - Square app icon with 16px corner radius, layered lighting bolt, and subtle elevation shadow for app headers and splash animations.
3. **Six Consistent Agent Badges (`80 × 80` viewBox)**:
   - `badge-agent1-intake.svg`: Violet theme (`#7C3AED`), rounded squircle, microphone & soundwave geometry, dark navy pill `1`.
   - `badge-agent2-policy.svg`: Primary blue theme (`#2563EB`), policy shield with checkmark, dark navy pill `2`.
   - `badge-agent3-rag.svg`: Teal theme (`#0D9488`), stacked vector memory layers, dark navy pill `3`.
   - `badge-agent4-duplicate.svg`: Indigo theme (`#6366F1`), multi-node incident cluster hub (Zero Silent Drops), dark navy pill `4`.
   - `badge-agent5-predictive.svg`: Amber theme (`#D97706`), SLA radar gauge with early warning pointer, dark navy pill `5`.
   - `badge-agent6-action.svg`: Emerald green theme (`#16A34A`), tool gateway dispatch ring with action bolt, dark navy pill `6`.
4. **Three Civic Issue Vector Illustrations (`160 × 160` viewBox)**:
   - `issue-leaking-pipeline.svg`: Metallic water main pipe with fracture crack, high-pressure cyan spray, ground puddle, and sky-blue droplet `LEAK` vector pill.
   - `issue-pothole-road.svg`: Perspective asphalt road with yellow lane markings, asphalt cracks, waterlogged crater puddle, orange traffic cone, and crimson triangle `POTHOLE` vector pill.
   - `issue-unlit-streetlight.svg`: Evening sky circular backdrop, steel lamp post, dark broken bulb housing with red spark filament, and amber bolt `UNLIT` vector pill.
5. **Indian City & Campus Map Backdrop (`city-map-backdrop.svg`, `1600 × 900` viewBox)**:
   - Light-theme municipal cartography featuring:
     - Off-white canvas (`#F8FAFC`) with subtle 80px coordinate grid (`#E2E8F0`)
     - Soft green parks & campus quads (`#ECFDF5`, `#D1FAE5`)
     - Gentle river canal curve in sky blue (`#E0F2FE`)
     - Urban sector building parcels (`#F1F5F9`)
     - Bright white arterial highways with slate casings (`Station Road`, `Vishnupuri Main Road`, `Campus Bypass`)
     - Subtle real-world location labels: `SGGS CAMPUS QUAD`, `SECTOR A · WARD 4`, `GATE 2 ZONE`, `VISHNUPURI GATE 4`, `MAIN MARKET`.

---

## 5. Exact Label Reference Guide for Remotion Scenes 03 & 06

When creating the React UI recreations in Remotion, developers **must** use the exact strings, IDs, and statuses below to ensure 100% parity with the codebase:

### Scene 03: Citizen Experience Recreations
- **Citizen Name:** `Pranav Khaire`
- **Location:** `Chhatrapati Sambhajinagar, Station Road, Ward 4`
- **Spoken Complaint (Marathi):** *"आमच्या मुख्य रस्त्यावर मोठे खड्डे पडले आहेत, पावसाळ्यात खूप पाणी साचते."*
- **Spoken Complaint (Hindi alternative):** *"हमारे इलाके में पानी की पाइपलाइन 3 दिन से टूटी हुई है।"*
- **Spoken Complaint (Sensitive alternative):** *"Ragging incident reported in Hostel B by senior students."*
- **Draft Reference Code:** `DRF-20261109-0042`
- **Category Match:** `Roads & Infrastructure (Public Works)`
- **Extracted Description:** `Large potholes on the main road causing severe traffic congestion and water logging during rains.`
- **Policy Gate Note:** `✓ Policy Gate: Non-Sensitive | Auto-Route OK (Conf: 0.94)`
- **Official Ticket ID:** `GRV-20261109-0017` / `#GRV-102934`
- **Assigned Department:** `Public Works Department (PWD)`
- **Target SLA:** `5 Days`
- **Timeline Milestones:**
  1. `Submitted & AI Intake` (09 Nov, 10:24 AM) — Green
  2. `Routed to Public Works` (09 Nov, 10:25 AM) — Green
  3. `In Progress (Field Alpha)` (Expected in 5 days) — Amber

### Scene 06: Officer Command Center Recreations
- **Portal Title:** `Admin Command Center Live Portal`
- **Trace Reference:** `Trace #TRC-892109` · `Duration: 2.4s · Model: gpt-4o / gemini`
- **Chain of Thought Steps:**
  1. `1. INTAKE AGENT` — Conf: 0.96 — *"Parsed Marathi voice memo into JSON payload with category 'Roads'."*
  2. `2. RAG MEMORY AGENT` — Cosine sim: 0.88 — *"Retrieved 3 historical precedents for pothole repairs in Sambhajinagar."*
  3. `3. POLICY AGENT` — Auto-Route Permitted — *"Verified Master Sheet. Sensitive=False, Identity-Hiding=False."*
  4. `4. ACTION AGENT` — Executed in 0.4s — *"Dispatched PWD work ticket, fired webhook and sent WhatsApp notification."*
- **Audit Actor Tag:** `AI_SYSTEM (0.94)` (Strictly adhering to HackFusion Mandatory Rule §7.B)
- **Sensitive Row:** `Public Safety (Harassment)` · Campus Proctor Office · `HUMAN REVIEW (SENSITIVE)` (Crimson tag `#DC2626`)
- **Duplicate Cluster Incident ID:** `INC-20261109-0042` (3 linked tickets: `GRV-0017`, `GRV-0019`, `GRV-0021`)
- **Key Principle Banner:** *"Zero Silent Drops — Every grievance retains its own reference number, timeline, and individual notification."*

---

## 6. Directory File Tree of Prepared Assets

```
D:\hackfusion 4\swag-explainer\
├── docs\
│   └── ui-inspection-report.md                  <-- This comprehensive report
└── public\
    └── assets\
        ├── screenshots\
        │   ├── agent1-draft-flow.png            (1672x941)
        │   ├── agent1-intake.png                (1672x941)
        │   ├── agent1-modify-v3.png             (1024x1536)
        │   ├── agent2-policy.png                (1671x941)
        │   ├── agent3-rag.png                   (1672x941)
        │   ├── agent4-duplicate.png             (1672x941)
        │   ├── agent5-sla.png                   (1672x941)
        │   ├── agent6-action.png                (1672x941)
        │   ├── architecture-diagram.png         (2550x2936)
        │   ├── swag-ui-index.png                (1440x1000 - Real DOM render)
        │   ├── figma-board-canvas.png           (1800x1000 - Generated view)
        │   ├── figma-board-command.png          (1600x1000 - Generated view)
        │   ├── ui-citizen-home.png              (1280x950 - Real DOM render)
        │   ├── ui-citizen-intake.png            (1280x950 - Real DOM render)
        │   ├── ui-citizen-draft.png             (1280x950 - Real DOM render)
        │   └── ui-citizen-timeline.png          (1280x950 - Real DOM render)
        └── svg\
            ├── swag-logo.svg                    (Emblem + Wordmark Lockup)
            ├── swag-logo-emblem.svg             (App Icon Squircle)
            ├── badge-agent1-intake.svg          (Agent 1 Intake Badge)
            ├── badge-agent2-policy.svg          (Agent 2 Policy Badge)
            ├── badge-agent3-rag.svg             (Agent 3 RAG Badge)
            ├── badge-agent4-duplicate.svg       (Agent 4 Duplicate Badge)
            ├── badge-agent5-predictive.svg      (Agent 5 Predictive Badge)
            ├── badge-agent6-action.svg          (Agent 6 Action Badge)
            ├── issue-leaking-pipeline.svg       (Water pipe burst illustration)
            ├── issue-pothole-road.svg           (Damaged road pothole illustration)
            ├── issue-unlit-streetlight.svg      (Dark street lamp illustration)
            └── city-map-backdrop.svg            (Light-theme municipal map backdrop)
```

---
*Report certified by Lead Visual Assets & Brand Designer for SWAG. Ready for immediate Remotion video scene composition.*
