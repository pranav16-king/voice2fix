# HackFusion 4 — Idea PPT Content (6 slides)

> Matches the provided template exactly: **6 slides max** (title included), template headings unchanged, points / diagrams instead of paragraphs, simple language, small text.
> Delete the "Important Instructions" slide (slide 7) before submitting. Submit a **public Google Drive link** (not a PDF upload).
> Numbers marked **target / estimate** are goals to be validated in the pilot or backtest, not proven results. Numbers marked **fact** come from the sources on slide 6.

**Slide checklist**

| # | Template slide | Fill with |
|---|---|---|
| 1 | Title page | Team details + problem info |
| 2 | Idea title: Proposed solution | What we build, how it solves the problem, what is new |
| 3 | Technical approach | Tech stack + flow diagram |
| 4 | Feasibility and viability | Can we build it, risks, fixes (with numbers) |
| 5 | Impact and benefits | Who gains, before vs after (with numbers) |
| 6 | Research and references | Real sources and links |

**Design tips:** title 28 pt, body 12–14 pt, max 6 bullets per block, one diagram per slide, template's purple for highlights, use icons (🎤 📱 💬 🖥️ 🛡️), put the diagram on the right and bullets on the left.

---

## SLIDE 1 — TITLE PAGE

- **Problem Statement:** `[Problem Statement No. from portal]`
- **Problem Statement Title:** Agentic AI Grievance Redressal System — from "submit and wait" to a proactive, multi-agent ecosystem
- **Theme:** `[Theme from portal]` (suggested: Agentic AI for Public Services / GovTech)
- **Team ID:** `[Team ID]`
- **Team Name (registered on portal):** `[Team name]`
- *(Optional small line)* Project name: **SamadhanAI** — "Talk. Track. Resolved."

---

## SLIDE 2 — IDEA TITLE

**SamadhanAI — Talk. Track. Resolved.**
*A Mobile App + WhatsApp Agent for citizens, and a Command Centre web app for officers, powered by 6 AI agents.*

### • Proposed Solution (Describe your Idea / Solution / Prototype)

**• Detailed explanation of the proposed solution**

- 📱 **Citizen Mobile App (main):** speak or type a complaint in **Marathi, Hindi or English**; AI makes a draft; citizen taps **Confirm / Modify / Cancel**
- 💬 **WhatsApp Agent (new):** same features inside WhatsApp: file by voice note, send photo, ask "status", confirm or dispute
- 🖥️ **Command Centre Web (main):** officers see AI summary, similar past cases, duplicate groups, SLA alerts; approve, reassign, resolve
- 🤖 **6 AI agents behind it:**
  1. **Intake** — voice/text → draft
  2. **Policy** — follows Category Master; sensitive cases always go to humans
  3. **Memory (RAG)** — finds similar past cases
  4. **Duplicate** — groups same-problem complaints, **everyone keeps own ticket**
  5. **Predictive** — warns **before** a deadline is missed
  6. **Action** — updates database, assigns department, sends webhooks, WhatsApp / email / push

**• How it addresses the problem**

| Problem today | Our fix |
|---|---|
| Forms are rigid, English-first | Voice + 3 languages |
| Complaints wait for manual routing | Auto-route from Category Master |
| 5 people report the same leak → 5 work orders | 1 incident, 1 work order, 5 updates |
| Delay found after deadline | Alert **before** breach |
| Sensitive cases handled like normal | Never auto-closed, identity hidden |
| "Why did AI decide this?" | Confidence + similar cases + exact rule shown |

**• Real-world example**

> **Sunita**, Ward 5, sends a Marathi voice note on WhatsApp: *"आमच्या गल्लीत पाइप फुटला आहे."*
> AI replies with a draft (Water Supply › Leakage, Ward 5, High) → she taps **Confirm** → ticket `GRV-…`.
> Two neighbours report the same leak → all 3 linked to **one incident**, Public Works gets **one work order**, each person gets **own updates**.
> Supervisor gets an alert **before** the deadline. Sunita confirms the fix, or taps **Dispute** and the case reopens.

**• Innovation and uniqueness of the solution**

- ✅ **Confirm gate:** nothing is submitted without citizen approval
- 🔒 **Safety in code:** AI **cannot** close a sensitive case (checked at 3 levels)
- 🔗 **Link, never merge:** zero silent drops, per-person updates
- ⏰ **Proactive:** statistics from past cases + AI explanation, **no custom model training**
- 🧾 **Explainable:** every AI action logged as `AI_SYSTEM`; public Langfuse trace
- 📲 **Any channel, one brain:** app, WhatsApp and web use the same agents

**Diagram for this slide (journey):**

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"18px"},"flowchart":{"nodeSpacing":35,"rankSpacing":45,"curve":"basis","useMaxWidth":false}}}%%
flowchart LR
  A["Citizen<br/>App or WhatsApp<br/>voice · text · photo"] --> B["AI draft<br/>category · place · urgency"]
  B --> C{"Citizen<br/>confirms?"}
  C -->|"Edit"| B
  C -->|"Yes"| D["Ticket GRV<br/>own ID"]
  D --> E["Smart checks<br/>similar cases · duplicates · policy"]
  E --> F{"Safe to<br/>automate?"}
  F -->|"Routine"| G["Auto route<br/>work order + updates"]
  F -->|"Sensitive or unsure"| H["Human review<br/>Command Centre"]
  G --> I["Citizen confirms<br/>or disputes"]
  H --> I
  D --> J["Early alert<br/>before SLA breach"]
  J --> H

  classDef main fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef dec fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef human fill:#FFE4E6,stroke:#E11D48,color:#4C0519
  class A,B,D,E,G,I,J main
  class C,F dec
  class H human
```

**Speaker notes (30 s):** "Today a citizen files and waits. In SamadhanAI they just talk. AI prepares a draft, the citizen confirms, and agents handle checks. Sensitive cases always go to a human. Duplicates are linked, not merged, so nobody is ignored."

---

## SLIDE 3 — TECHNICAL APPROACH

**• Technologies to be used**

| Layer | Tools |
|---|---|
| 📱 Citizen app | React Native / PWA, voice recorder, Marathi / Hindi fonts |
| 💬 WhatsApp agent | Twilio WhatsApp Sandbox (free trial) or Meta Cloud API, webhook → same backend |
| 🖥️ Command Centre | React (web), live updates (SSE / WebSocket) |
| ⚙️ Backend | **FastAPI** (Python), PostgreSQL |
| 🧠 AI (via API keys) | **Groq** (Whisper speech-to-text + Llama) and/or **Gemini**, JSON mode; **no model training** |
| 🔎 Memory | pgvector or Qdrant, multilingual embeddings (bge-m3 or Gemini) |
| 🔔 Actions | Tool gateway, outbox, signed webhooks, n8n, email (Mailtrap / SMTP), push (FCM) |
| 👁️ Trust | **Langfuse** traces (public links), append-only audit log |
| 🐳 Run | Docker Compose |

**• Methodology and process for implementation (Flow Charts / Images / working prototype)**

1. **Load data:** Category Master, Grievance History, Department Directory → mock API
2. **Intake:** voice/text → draft → citizen **Confirm** → ticket
3. **Think:** similar cases (RAG) → duplicate check → policy gate
4. **Act:** assign department, work order webhook, notifications
5. **Watch:** Predictive agent scans open tickets, alerts before breach
6. **Close loop:** citizen confirms or disputes → reopen if disputed
7. **Prove:** every step traced and logged

**Diagram for this slide (architecture):**

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"17px"},"flowchart":{"nodeSpacing":35,"rankSpacing":50,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  subgraph CL["CHANNELS"]
    direction LR
    MOB["📱 Citizen<br/>Mobile App"]
    WA["💬 WhatsApp<br/>Agent"]
    WEB["🖥️ Command Centre<br/>Web (Admin)"]
  end
  API["FastAPI Gateway<br/>Auth · Roles · Realtime"]
  subgraph AG["6 AI AGENTS"]
    direction LR
    A1["1 Intake"]
    A2["2 Policy"]
    A3["3 Memory"]
    A4["4 Duplicate"]
    A5["5 Predictive"]
    A6["6 Action"]
  end
  subgraph DT["DATA"]
    direction LR
    PG[("PostgreSQL<br/>+ vectors")]
    EV[("Photos")]
    AU[("Audit log")]
  end
  subgraph EX["OUTSIDE SERVICES"]
    direction LR
    LLM["Groq / Gemini"]
    CH["WhatsApp · Email · Push"]
    DP["Department<br/>webhook / n8n"]
    LF["Langfuse<br/>traces"]
  end
  CL --> API --> AG
  AG --> DT
  AG --> EX

  classDef c fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef a fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef d fill:#CCFBF1,stroke:#0D9488,color:#042F2E
  classDef e fill:#DCFCE7,stroke:#16A34A,color:#052E16
  class MOB,WA,WEB c
  class API,A1,A2,A3,A4,A5,A6 a
  class PG,EV,AU d
  class LLM,CH,DP,LF e
```

**WhatsApp agent flow (small diagram or screenshot):**

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"17px"},"flowchart":{"nodeSpacing":35,"rankSpacing":45,"curve":"basis","useMaxWidth":false}}}%%
flowchart LR
  U["Citizen on WhatsApp<br/>voice · text · photo"] --> T["Twilio / Meta<br/>webhook"]
  T --> R{"Intent router"}
  R -->|"New complaint"| I["Agent 1 Intake<br/>draft + Confirm"]
  R -->|"Status GRV-…"| S["Read ticket<br/>timeline"]
  R -->|"Confirm / Dispute"| D["Resolution<br/>loop"]
  R -->|"Help"| H["Human officer"]
  I --> B["Same backend<br/>and 6 agents"]
  S --> B
  D --> B
  B --> M["Reply on WhatsApp<br/>(simple, short)"]

  classDef n fill:#DCFCE7,stroke:#16A34A,color:#052E16
  classDef a fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef dec fill:#FEF3C7,stroke:#D97706,color:#451A03
  class U,T,M n
  class I,S,D,B,H a
  class R dec
```

**WhatsApp chat example (use as an image on the slide):**

```
Citizen : [voice note, Marathi] गेटजवळ रस्त्यावर खड्डे आहेत
Bot     : Draft ready ✅  Roads › Potholes · Gate 2 · High
          1 Confirm   2 Modify   3 Cancel
Citizen : 1
Bot     : Ticket GRV-0017 created. Assigned: Public Works. Expected 3–7 days.
Citizen : status
Bot     : GRV-0017 — In progress. Work order sent today.
```

**Prototype (working):** 3 demo scenarios — ① routine complaint auto-routed ② sensitive complaint kept with a human ③ 3 duplicate reports grouped / SLA alert before breach.

**Speaker notes (30 s):** "Citizens use the app or WhatsApp. Both talk to one FastAPI backend with six agents. We use Groq or Gemini through API keys, so no model training is needed. Every step is traced in Langfuse."

---

## SLIDE 4 — FEASIBILITY AND VIABILITY

**• Analysis of the feasibility of the idea**

| Area | Status | Number / proof |
|---|---|---|
| **Technical** | All parts exist today | 6 agents, 1 backend, 1 `docker compose up` |
| **Data** | Provided | **3** assets (Master, History, Directory) loaded by a seed script |
| **AI cost** | Free tiers for hackathon | Groq / Gemini API keys, **no training**, ≈ 4–6 AI calls per complaint (estimate) |
| **WhatsApp** | Free trial works | Twilio Sandbox (testers join with a code); trial includes about 100 WhatsApp messages (check console) |
| **Money (hackathon)** | ≈ ₹0 | Free tiers + Docker |
| **Money (small pilot)** | ≈ ₹1,000–2,500 / month (estimate) | 1 small server + pay-per-use AI |
| **Languages** | 3 | Marathi, Hindi, English (+ voice) |
| **Fits real systems** | Yes | Mock API mirrors a real CMS; webhooks work with n8n / department systems |
| **Scope control** | P0 first | **3** mandatory demo scenarios first, bonuses later |

**• Potential challenges and risks**

| Risk | Chance | Impact |
|---|---|---|
| AI API down or slow | Medium | High |
| Marathi / Hindi voice misheard | Medium | Medium |
| Wrong auto-decision on sensitive case | Low | Very high |
| WhatsApp trial limits (join code, templates, message cap) | High | Medium |
| Too many alerts (alert fatigue) | Medium | Medium |
| Privacy leak in public traces | Low | High |
| Real data columns differ from assumptions | Medium | Low |

**• Strategies for overcoming these challenges**

- **Backup AI:** switch Groq ↔ Gemini automatically; fallback to manual form
- **Voice errors:** editable transcript + **citizen confirm gate** before anything is saved
- **Safety:** sensitive = human only, enforced in code + gateway + database; red-team tests (**12** checks) before demo
- **WhatsApp limits:** app + email + simulated WhatsApp as fallback; main flow never depends on WhatsApp
- **Alert fatigue:** one alert per level, digests, acknowledgement tracking
- **Privacy:** demo uses fake data only; personal data masked before logs and public traces
- **Data mismatch:** one mapping file (`assets.yaml`) adapts columns without code changes

**Build plan (6 phases):** 1 Data + API → 2 Intake loop → 3 Memory / Duplicate / Policy → 4 Action + review → 5 Alerts + traces → 6 Demo and submit.

**Speaker notes (30 s):** "Everything runs on free tiers for the hackathon. For a pilot we estimate about one to two and a half thousand rupees a month. Main risks are AI downtime and WhatsApp limits, and we have fallbacks for both."

---

## SLIDE 5 — IMPACT AND BENEFITS

**• Potential impact on the target audience**

**Real problem size (fact):** India's central grievance portal (CPGRAMS) redressed **1,44,503** grievances in **one month** (Oct 2025) with **66,279** still pending; average disposal time fell from **157 days (2014)** to **15 days (2025)** — still slow for local problems like a leaking pipe or a broken light.

**Before → After (targets, to be validated in pilot / backtest)**

| What changes | Before | After (target) |
|---|---|---|
| Time to file a complaint | 8–10 min form | **~1 min** voice or text |
| Languages | Mostly English | **3** + voice |
| Routing / triage | 1–2 working days (manual) | **< 2 min** for routine cases |
| 5 people report the same leak | 5 work orders | **1** work order, 5 individual updates (**80 % fewer** dispatches) |
| Delay noticed | After deadline | **Before** (≥ 25 % of SLA time left) |
| SLA breaches | Baseline | **30 % fewer** (checked by backtest) |
| "Where is my complaint?" calls | Frequent | **~50 % fewer** (live status + WhatsApp "status") |
| Officer time per ticket | Read + search manually | **30–40 % less** (AI summary + similar cases) |
| Sensitive cases auto-closed | Possible | **0** (blocked by design) |
| AI decisions with explanation | — | **100 %** (rule + confidence + cases) |
| AI actions logged | — | **100 %** (`AI_SYSTEM`) |

**Who benefits**

- 👩 **Citizens:** speak in own language, own ticket ID, clear status, can dispute
- 🛡️ **Vulnerable complainants** (e.g. harassment in hostel): identity hidden, human-only handling
- 👨‍💼 **Officers:** less sorting, better context, one work order per issue
- 📊 **Supervisors / admin:** early warnings, bottleneck insights, full audit

**• Benefits of the solution (social, economic, environmental, etc.)**

- **Social:** inclusion for Marathi / Hindi speakers and low-literacy users; trust through transparency; safer reporting
- **Economic:** fewer duplicate dispatches, less manual triage, low running cost (≈ ₹1,000–2,500 / month pilot estimate)
- **Environmental:** paperless process; one site visit per incident instead of many
- **Governance:** explainable AI, full audit trail, human control on risky cases, meets responsible-AI rules (no auto-reject, no liability decisions, no fake "verified" claims)

**Real-world example with numbers:** 5 neighbours report a pipe leak in Ward 5. Old way: 5 tickets, 5 work orders, delay found on day 8 (SLA 7 days). SamadhanAI: 1 incident, 1 work order, 5 updates, alert on day 5 (2 days early), fixed by day 6.

**Speaker notes (30 s):** "Even the national portal needed years to cut disposal from 157 to 15 days. Local issues still need faster, fairer handling. We attack triage, duplicates and late detection, and keep humans in charge of sensitive cases."

---

## SLIDE 6 — RESEARCH AND REFERENCES

**• Details / Links of the reference and research work**

**Problem and data (facts used on slides)**

1. PIB — CPGRAMS: average redressal time down from 28 days (2019) to 15 days (Feb 2025); guidelines cap closure at 21 days: https://pib.gov.in/PressReleasePage.aspx?PRID=2117810
2. PIB — CPGRAMS April 2025 report (monthly received / redressed / pending): https://pib.gov.in/PressReleasePage.aspx?PRID=2129111
3. PIB document — CPGRAMS reforms: average disposal time 157 days (2014) → 15 days (2025): https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/aug/doc202689948801.pdf
4. DARPG CPGRAMS monthly report, October 2025 (1,44,503 redressed; 66,279 pending), covered by The Policy Edge: https://www.policyedge.in/p/cpgrams-report-october-2025-central
5. CPGRAMS portal: https://pgportal.gov.in

**Technology references**

6. Twilio WhatsApp Sandbox (join code, template rules, trial limits): https://www.twilio.com/docs/whatsapp/sandbox
7. Langfuse — share traces by public link: https://langfuse.com/docs/observability/features/url
8. Groq API docs (speech-to-text and LLM): https://console.groq.com/docs
9. Google Gemini API docs: https://ai.google.dev/gemini-api/docs
10. FastAPI: https://fastapi.tiangolo.com · pgvector: https://github.com/pgvector/pgvector · n8n: https://n8n.io

**Policy and ethics**

11. Digital Personal Data Protection Act, 2023 (India) — consent, purpose limitation, data minimisation (we use identity hiding, masking, minimal data)
12. HackFusion problem statement — Responsible AI rules (no auto-reject, no liability decisions, never auto-close sensitive cases, holistic priority, explainability, no fabricated truths)

**Our research and design work (in the GitHub repo `/docs`)**

13. `solution.md`, `architecture-mermaid.md`, 6 agent design files, `data-backend-observability-responsible-ai-spec.md`
14. Public Langfuse trace links for the 3 demo scenarios: `[add links]`
15. GitHub repository: `[add link]` · Demo video: `[add link]`

**Speaker notes (15 s):** "Facts come from government sources; tools come from official docs; our own designs and public traces are linked."

---

## BACKUP: Likely Judge Questions (not a slide)

| Question | Short answer |
|---|---|
| Is the AI deciding everything? | No. Citizen confirms the draft; sensitive, low-confidence and risky cases go to humans |
| Can AI close a sensitive case? | No. Blocked in policy code, tool gateway and database guard; tested |
| Did you train a model? | No. Groq / Gemini via API keys; statistics in code for predictions |
| What if duplicates are wrongly grouped? | Link only; officer can split / unlink; every citizen still gets own updates |
| How does it predict delays? | Past resolution times vs SLA → chance of breach, plus clear rules (no officer action, overload, weekend) |
| Why WhatsApp? | Most citizens already use it; it is a channel on the same backend, not a separate system |
| Is WhatsApp safe for sensitive cases? | Only generic messages; details stay in app / with officer |
| How do we trust AI output? | Every output labelled "AI-generated, unverified"; confidence, cases and rule shown; public traces |
| What if the AI service is down? | Backup provider, then manual form; actions fall back to human review |
| How does it scale to real systems? | Replace mock API with real CMS using the same contracts; real WhatsApp Business API |

---

## BACKUP: One-Page Demo Story (for the video)

1. **Routine (1 min):** Marathi voice note → draft → Confirm → auto-route → work order → WhatsApp / app update → citizen confirms
2. **Sensitive (1 min):** harassment complaint → identity hidden → human review → AI close attempt blocked → officer resolves
3. **Duplicate or alert (1 min):** 3 reports → 1 incident, 3 tickets, 3 updates **or** alert before SLA breach
4. **Proof (1 min):** Audit log (AI vs human) + public Langfuse trace + dispute reopening

---

## Final Submission Checklist (from template instructions)

- [ ] 6 slides maximum, template headings unchanged, instruction slide deleted
- [ ] Points / diagrams, no long paragraphs
- [ ] Google Drive **public link** (not a PDF upload) pasted on the portal
- [ ] Team name, Team ID, problem statement number filled on slide 1
- [ ] Diagrams exported as PNG / SVG (mermaid.live, scale 2×–3×)
- [ ] Numbers labelled as **target / estimate** where not from sources
- [ ] GitHub, demo video and Langfuse public trace links added on slide 6
