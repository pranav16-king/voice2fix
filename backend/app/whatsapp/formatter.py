"""Structured trilingual (EN / HI / MR) WhatsApp message formatters for Voice2Fix."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.db.models import Ticket, TicketTimeline

_IST = ZoneInfo("Asia/Kolkata")


def _norm_lang(lang: str | None) -> str:
    code = str(lang or "en").strip().lower().split("-", 1)[0]
    return code if code in {"en", "hi", "mr"} else "en"


def _fmt_ist(dt: Any) -> str:
    if not isinstance(dt, datetime):
        return "—"
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(_IST).strftime("%d %b %Y, %I:%M %p IST")


def _mask_email(email: str | None) -> str:
    raw = str(email or "").strip()
    if not raw or "@" not in raw or raw.endswith(".voice2fix.local"):
        return ""
    local, domain = raw.split("@", 1)
    if len(local) <= 2:
        return f"{local[:1]}***@{domain}"
    return f"{local[:2]}***@{domain}"


def _priority_badge(raw: str | None) -> str:
    p = str(raw or "MEDIUM").strip().upper()
    icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🔵"}.get(p, "⚪")
    return f"{icon} *Priority:* {p.title()}"


def _status_badge(raw: str | None) -> str:
    s = str(raw or "RECEIVED").strip().upper()
    label = {
        "RECEIVED": "Received",
        "ASSIGNED": "Assigned to Department",
        "IN_PROGRESS": "Work In Progress",
        "IN_REVIEW": "Under Officer Review",
        "PENDING_REVIEW": "Under Officer Review",
        "PENDING_CITIZEN": "Waiting for Your Reply",
        "RESOLVED_PENDING_CITIZEN": "Resolved · Awaiting Your Confirmation",
        "AUTO_RESOLVED_PENDING_CITIZEN": "Resolution Proposed · Confirm",
        "RESOLVED": "Resolved",
        "CLOSED": "Closed",
        "CLOSED_AUTO": "Closed",
        "REOPENED": "Reopened for Review",
        "CITIZEN_DISPUTED": "Reopened · Disputed",
        "ESCALATED": "Escalated",
    }.get(s, s.replace("_", " ").title())
    icon = {
        "RECEIVED": "📥",
        "ASSIGNED": "🗂️",
        "IN_PROGRESS": "🛠️",
        "IN_REVIEW": "👀",
        "PENDING_REVIEW": "👀",
        "PENDING_CITIZEN": "⏳",
        "RESOLVED_PENDING_CITIZEN": "✅",
        "AUTO_RESOLVED_PENDING_CITIZEN": "✅",
        "RESOLVED": "✅",
        "CLOSED": "🏁",
        "CLOSED_AUTO": "🏁",
        "REOPENED": "🔄",
        "CITIZEN_DISPUTED": "🔄",
        "ESCALATED": "⚠️",
    }.get(s, "📌")
    return f"{icon} {label}"


def format_quick_menu_footer(
    lang: str | None = "en",
    *,
    has_open_draft: bool = False,
) -> str:
    lk = _norm_lang(lang)
    if lk == "mr":
        draft_part = " · *draft* मसुदा" if has_open_draft else ""
        return f"━━━━━━━━━━━━━━\n*new* नवीन तक्रार · *0* इतिहास{draft_part} · *cancel* रद्द · *menu* मुख्य मेनू"
    if lk == "hi":
        draft_part = " · *draft* ड्राफ्ट" if has_open_draft else ""
        return f"━━━━━━━━━━━━━━\n*new* नई शिकायत · *0* इतिहास{draft_part} · *cancel* रद्द · *menu* मुख्य मेनू"
    draft_part = " · *draft* Draft" if has_open_draft else ""
    return f"━━━━━━━━━━━━━━\n*new* File New · *0* History{draft_part} · *cancel* Cancel · *menu* Main Menu"


def _format_duration_display(draft: dict[str, Any]) -> str:
    issue_dur = draft.get("issue_duration")
    if isinstance(issue_dur, dict):
        disp = str(issue_dur.get("display") or "").strip()
        if disp:
            return disp
        val = issue_dur.get("value")
        unit = str(issue_dur.get("unit") or "").strip()
        if val is not None and unit:
            approx = "Approx. " if issue_dur.get("is_approximate") else ""
            return f"{approx}{val} {unit}"
        orig = str(issue_dur.get("original_text") or "").strip()
        if orig:
            return orig
    return str(draft.get("duration_text") or draft.get("duration") or draft.get("issue_duration_label") or "").strip()


def _format_people_display(draft: dict[str, Any]) -> str:
    ap = draft.get("affected_people")
    if isinstance(ap, dict):
        disp = str(ap.get("display") or "").strip()
        if disp:
            return disp
        cnt = ap.get("count")
        if cnt is not None:
            approx = "Approx. " if ap.get("is_approximate") else ""
            return f"{approx}{cnt} people"
        lo, hi = ap.get("minimum"), ap.get("maximum")
        if lo is not None and hi is not None:
            return f"Approx. {lo}–{hi} people"
    raw = str(draft.get("affected_people_display") or draft.get("affected_text") or "").strip()
    if raw:
        return raw
    hh = draft.get("affected_households")
    if hh is not None:
        unit = str(draft.get("affected_households_unit") or "households").strip()
        return f"{hh} {unit}"
    return ""


def _missing_field_guidance(missing: list[str], lang: str) -> list[str]:
    """Human-readable guidance + concrete examples showing HOW to send missing data."""
    lk = _norm_lang(lang)
    guides: list[str] = []
    seen: set[str] = set()
    for field in missing:
        key = str(field or "").strip().lower()
        if not key or key == "photo_optional" or key in seen:
            continue
        seen.add(key)
        if "loc" in key or "taluka" in key or "locality" in key:
            guides.append({
                "mr": "• *ठिकाण:* 📍 Location Pin पाठवा किंवा लिहा/बोला: _\"शिवाजी नगर, नांदेड, सरकारी शाळेजवळ\"_",
                "hi": "• *स्थान:* 📍 Location Pin भेजें या लिखें/बोलें: _\"शिवाजी नगर, नांदेड़, सरकारी स्कूल के पास\"_",
                "en": "• *Location:* Share a 📍 Location Pin, or reply/speak: _\"Shivaji Nagar, Nanded, near Govt School\"_",
            }[lk])
        elif "landmark" in key or "ward" in key:
            guides.append({
                "mr": "• *जवळची खूण / प्रभाग (पर्यायी):* उदा. _\"प्रभाग ५, बस स्टँडजवळ\"_",
                "hi": "• *नज़दीकी पहचान / वार्ड (वैकल्पिक):* जैसे _\"वार्ड 5, बस स्टैंड के पास\"_",
                "en": "• *Landmark / Ward (helpful):* e.g. _\"Ward 5, near Bus Stand\"_ or share a 📍 Location Pin",
            }[lk])
        elif "duration" in key:
            guides.append({
                "mr": "• *समस्या किती दिवसांपासून:* उदा. _\"३ दिवसांपासून\"_ किंवा _\"गेल्या आठवड्यापासून\"_",
                "hi": "• *समस्या कितने समय से:* जैसे _\"3 दिनों से\"_ या _\"पिछले हफ्ते से\"_",
                "en": "• *Issue Duration:* e.g. _\"3 days\"_ or _\"since last Monday\"_",
            }[lk])
        elif "affected" in key or "people" in key or "household" in key:
            guides.append({
                "mr": "• *प्रभावित लोक:* उदा. _\"जवळपास २५ लोक\"_ किंवा _\"संपूर्ण कॉलनी\"_",
                "hi": "• *प्रभावित लोग:* जैसे _\"करीब 25 लोग\"_ या _\"पूरी कॉलोनी\"_",
                "en": "• *People Affected:* e.g. _\"25 people\"_ or _\"entire colony\"_",
            }[lk])
        elif "desc" in key or "more" in key:
            guides.append({
                "mr": "• *तपशील:* समस्येची थोडी अधिक माहिती मजकूर किंवा व्हॉइस नोटमध्ये पाठवा.",
                "hi": "• *विवरण:* समस्या के बारे में थोड़ी और जानकारी टेक्स्ट या वॉइस नोट में भेजें।",
                "en": "• *Details:* Please add a short description of the problem by text or voice note.",
            }[lk])
        else:
            guides.append(f"• *{key.replace('_', ' ').title()}:* Reply by text or voice note.")
    return guides


def format_welcome(
    lang: str | None = "en",
    *,
    profile: dict[str, Any] | None = None,
    open_draft_id: str | None = None,
    open_draft_source: str | None = None,
) -> str:
    lk = _norm_lang(lang)
    prof = profile or {}
    is_linked = bool(prof.get("is_registered_profile"))
    full_name = str(prof.get("full_name") or "").strip()
    phone_display = str(prof.get("phone_display") or "").strip()
    email_masked = _mask_email(prof.get("email"))
    ticket_count = int(prof.get("ticket_count") or 0)
    open_draft_count = int(prof.get("open_draft_count") or 0)

    header = {
        "mr": "🤖 *Voice2Fix WhatsApp तक्रार सहाय्यक*",
        "hi": "🤖 *Voice2Fix WhatsApp शिकायत सहायक*",
        "en": "🤖 *Voice2Fix WhatsApp Grievance Assistant*",
    }[lk]

    lines = [header]
    if is_linked and full_name:
        greet = {
            "mr": f"नमस्कार *{full_name}*! 👋",
            "hi": f"नमस्कार *{full_name}*! 👋",
            "en": f"Namaskar *{full_name}*! 👋",
        }[lk]
        lines.append(greet)
        lines.append("")
        lines.append({
            "mr": "👤 *तुमचे Voice2Fix खाते जोडले गेले आहे*",
            "hi": "👤 *आपका Voice2Fix खाता जुड़ा हुआ है*",
            "en": "👤 *Linked Voice2Fix Profile*",
        }[lk])
        if phone_display:
            lines.append(f"• *Mobile:* `{phone_display}`")
        if email_masked:
            lines.append(f"• *Email:* {email_masked}")
        lines.append(f"• *Grievances:* {ticket_count} | *Open Drafts:* {open_draft_count}")
        lines.append({
            "mr": "🔄 _WhatsApp व मोबाइल अ‍ॅप दोन्हीकडे हाच डेटा सिंक आहे._",
            "hi": "🔄 _WhatsApp और मोबाइल ऐप दोनों जगह यही डेटा सिंक है।_",
            "en": "🔄 _Synced live with your Voice2Fix mobile app._",
        }[lk])
    else:
        greet = {
            "mr": "नमस्कार! थेट WhatsApp वरून नागरी तक्रार नोंदवा, तपासा, सबमिट करा आणि ट्रॅक करा.",
            "hi": "नमस्कार! सीधे WhatsApp से नागरिक शिकायत दर्ज करें, जांचें, सबमिट करें और ट्रैक करें।",
            "en": "Namaskar! Report civic issues, review drafts, submit, and track progress right here.",
        }[lk]
        lines.append(greet)
        if phone_display:
            lines.append("")
            lines.append(f"👤 *WhatsApp Profile:* `{phone_display}`" + (f" ({ticket_count} grievances)" if ticket_count else ""))
            lines.append({
                "mr": "_हा मोबाईल नंबर Voice2Fix अ‍ॅपमध्ये वापरल्यास तुमचे सर्व मसुदे व तक्रारी दोन्हीकडे दिसतील._",
                "hi": "_यही मोबाइल नंबर Voice2Fix ऐप में उपयोग करने पर सभी ड्राफ्ट और शिकायतें दोनों जगह दिखेंगी।_",
                "en": "_Sign in with this mobile number in the Voice2Fix app to see the same drafts & tickets._",
            }[lk])

    lines.append("")
    lines.append({
        "mr": (
            "*मुख्य मेनू:*\n"
            "• *new* — नवीन तक्रार नोंदवा (मजकूर किंवा व्हॉइस नोट पाठवा)\n"
            "• *0* किंवा *history* — तुमचा तक्रार इतिहास पहा\n"
            "• *20261229-0002* किंवा *GRV-...* — तक्रारीचा पूर्ण तपशील पहा\n"
            "• *cancel* — चालू प्रक्रिया / मसुदा रद्द करा\n"
            "• *menu* / *start* — हा मुख्य मेनू पुन्हा पहा\n"
            "• पुरावा *फोटो* किंवा *Location Pin* (📎 → Location) कधीही पाठवा"
        ),
        "hi": (
            "*मुख्य मेनू:*\n"
            "• *new* — नई शिकायत दर्ज करें (टेक्स्ट या वॉइस नोट भेजें)\n"
            "• *0* या *history* — अपनी शिकायतों का इतिहास देखें\n"
            "• *20261229-0002* या *GRV-...* — शिकायत का पूरा विवरण देखें\n"
            "• *cancel* — चालू प्रक्रिया / ड्राफ्ट रद्द करें\n"
            "• *menu* / *start* — यह मुख्य मेनू फिर से देखें\n"
            "• सबूत की *फोटो* या *Location Pin* (📎 → Location) कभी भी भेजें"
        ),
        "en": (
            "*Main Menu:*\n"
            "• *new* — File a new grievance (text or voice note: MR / HI / EN)\n"
            "• *0* or *history* — View numbered grievance history\n"
            "• *20261229-0002* or *GRV-...* — View full ticket details\n"
            "• *cancel* — Cancel active draft or current action\n"
            "• *menu* / *start* — Show this main menu anytime\n"
            "• Attach a *photo* or *Location Pin* (📎 → Location) anytime"
        ),
    }[lk])

    if open_draft_id:
        src_note = " (from mobile app)" if open_draft_source == "mobile" else ""
        draft_line = {
            "mr": f"\n📝 *सक्रिय मसुदा:* `{open_draft_id}`{src_note}\nपर्याय पाहण्यासाठी *draft* लिहा · सबमिट *1* · संपादन *2* · स्थान *3* · पॉलिश *4* · रद्द *5*",
            "hi": f"\n📝 *खुला ड्राफ्ट:* `{open_draft_id}`{src_note}\nड्राफ्ट देखने के लिए *draft* लिखें · सबमिट *1* · संपादन *2* · स्थान *3* · पॉलिश *4* · रद्द *5*",
            "en": f"\n📝 *Active Draft:* `{open_draft_id}`{src_note}\nReply *draft* to view · *1* Submit · *2* Edit · *3* Location · *4* Polish · *5* Cancel",
        }[lk]
        lines.append(draft_line)
    return "\n".join(lines)


def format_draft_card(
    draft: dict[str, Any],
    lang: str | None = "en",
    *,
    source_label: str | None = None,
) -> str:
    lk = _norm_lang(lang or draft.get("language"))
    draft_id = str(draft.get("draft_id") or "")
    version = draft.get("version") or 1
    category = str(draft.get("category") or "Pending classification").strip()
    subcategory = str(draft.get("subcategory") or "").strip()
    cat_line = f"{category} · {subcategory}" if subcategory else category
    conf = draft.get("confidence")
    if isinstance(conf, (int, float)) and conf > 0:
        pct = round(conf * 100) if conf <= 1.0 else round(conf)
        cat_line += f" ({pct}% match)"
    dept = str(draft.get("department") or draft.get("responsible_department") or "Pending routing").strip()
    taluka = str(draft.get("broad_location_taluka") or "").strip()
    locality = str(draft.get("broad_location_locality") or "").strip()
    loc_text = str(draft.get("location") or "").strip() or ", ".join([p for p in (locality, taluka) if p]) or "Not specified"
    has_gps = draft.get("latitude") is not None and draft.get("longitude") is not None
    if has_gps:
        loc_text += " 📍(GPS)"
    desc = str(draft.get("description") or draft.get("description_en") or "Not specified").strip()
    prio = _priority_badge(draft.get("priority_band") or draft.get("urgency"))
    score = draft.get("priority_score")
    if isinstance(score, (int, float)) and score > 0:
        prio += f" ({round(float(score))}/100)"
    duration = _format_duration_display(draft)
    affected = _format_people_display(draft)
    missing = [str(m) for m in (draft.get("missing_details") or []) if m and m != "photo_optional"]
    att_cnt = len(draft.get("attachments") or [])
    can_submit = bool(draft.get("can_submit", False) or draft.get("ready_for_review", False))
    sync_tag = f" · _{source_label}_" if source_label else ""

    header = {
        "mr": f"📋 *तक्रार मसुदा* · `{draft_id}` (v{version}){sync_tag}",
        "hi": f"📋 *शिकायत ड्राफ्ट* · `{draft_id}` (v{version}){sync_tag}",
        "en": f"📋 *Grievance Draft* · `{draft_id}` (v{version}){sync_tag}",
    }[lk]

    lines = [
        header,
        "━━━━━━━━━━━━━━",
        f"• *Category:* {cat_line}",
        f"• *Department:* {dept}",
        f"• *Location:* {loc_text}",
        f"• *Description:* {desc}",
        f"• {prio}",
    ]
    if duration:
        lines.append(f"• *Issue Duration:* {duration}")
    if affected:
        lines.append(f"• *People Affected:* {affected}")
    lines.append(f"• *Photos:* {att_cnt}/3 attached" + (" _(optional — send photo anytime)_" if att_cnt < 3 else ""))

    guides = _missing_field_guidance(missing, lk)
    if guides:
        lines.append("")
        lines.append({
            "mr": "⚠️ *अजून आवश्यक माहिती (कशी पाठवायची):*",
            "hi": "⚠️ *अभी आवश्यक जानकारी (कैसे भेजें):*",
            "en": "⚠️ *Missing details (how to send):*",
        }[lk])
        lines.extend(guides)

    if can_submit:
        footer = {
            "mr": (
                "\n*पुढील पर्याय (नंबर पाठवा):*\n"
                "*1* ✅ Confirm & Submit (सबमिट करा)\n"
                "*2* ✏️ Edit Draft (बदल करा — मजकूर/व्हॉइस)\n"
                "*3* 📍 Change Location (स्थान/Pin बदला)\n"
                "*4* ✨ Polish Description (वर्णन सुधारा)\n"
                "*5* ❌ Cancel Draft (रद्द करा)\n"
                "_📷 पुरावा फोटो थेट पाठवू शकता · *0* इतिहास_"
            ),
            "hi": (
                "\n*अगला विकल्प (नंबर भेजें):*\n"
                "*1* ✅ Confirm & Submit (सबमिट करें)\n"
                "*2* ✏️ Edit Draft (बदलाव करें — टेक्स्ट/वॉइस)\n"
                "*3* 📍 Change Location (स्थान/Pin बदलें)\n"
                "*4* ✨ Polish Description (विवरण सुधारें)\n"
                "*5* ❌ Cancel Draft (रद्द करें)\n"
                "_📷 सबूत की फोटो सीधे भेज सकते हैं · *0* इतिहास_"
            ),
            "en": (
                "\n*Choose an option (reply with number):*\n"
                "*1* ✅ Confirm & Submit\n"
                "*2* ✏️ Edit Draft _(text or voice note)_\n"
                "*3* 📍 Change Location _(text, voice, or Pin)_\n"
                "*4* ✨ Polish Description\n"
                "*5* ❌ Cancel Draft\n"
                "_📷 Send a photo anytime to attach evidence · *0* History_"
            ),
        }[lk]
    else:
        footer = {
            "mr": "\nकृपया वरील माहिती *मजकूर*, *व्हॉइस नोट* किंवा *Location Pin* ने पाठवा · *3* स्थान बदला · *5* रद्द करा.",
            "hi": "\nकृपया ऊपर की जानकारी *टेक्स्ट*, *वॉइस नोट* या *Location Pin* से भेजें · *3* स्थान बदलें · *5* रद्द करें।",
            "en": "\nReply above detail by *text*, *voice note*, or *Location Pin* · *3* Change Location · *5* Cancel.",
        }[lk]

    lines.append(footer)
    return "\n".join(lines)


def format_edit_prompt(draft_id: str, lang: str | None = "en") -> str:
    lk = _norm_lang(lang)
    return {
        "mr": (
            f"✏️ *मसुदा `{draft_id}` संपादित करा*\n"
            "पुढच्या मेसेजमध्ये काय बदलायचे ते *मजकूर* किंवा *व्हॉइस नोट* ने पाठवा:\n"
            "• _\"परिसर सिडको करा\"_\n"
            "• _\"समस्या ५ दिवसांपासून आहे\"_\n"
            "• _\"जवळपास ४० लोक प्रभावित आहेत\"_\n"
            "• _\"वर्णन: पाईप फुटून पाणी रस्त्यावर वाहत आहे\"_\n"
            "_किंवा *3* स्थान बदला · *5* रद्द करा._"
        ),
        "hi": (
            f"✏️ *ड्राफ्ट `{draft_id}` संपादित करें*\n"
            "अगले संदेश में जो बदलना हो वह *टेक्स्ट* या *वॉइस नोट* में भेजें:\n"
            "• _\"स्थान सिडको कर दो\"_\n"
            "• _\"समस्या 5 दिनों से है\"_\n"
            "• _\"करीब 40 लोग प्रभावित हैं\"_\n"
            "• _\"पाइप फटने से पानी सड़क पर बह रहा है\"_\n"
            "_या *3* स्थान बदलें · *5* रद्द करें।_"
        ),
        "en": (
            f"✏️ *Editing Draft `{draft_id}`*\n"
            "Send your change in the next *text* or *voice note*, for example:\n"
            "• _\"Change locality to CIDCO, Nanded\"_\n"
            "• _\"Duration is 5 days\"_\n"
            "• _\"Around 40 people are affected\"_\n"
            "• _\"It is a water pipeline leak near the bus stand\"_\n"
            "_Or attach a 📷 photo · *3* Change Location · *5* Cancel._"
        ),
    }[lk]


def format_location_prompt(draft_id: str, lang: str | None = "en") -> str:
    lk = _norm_lang(lang)
    return {
        "mr": (
            f"📍 *मसुदा `{draft_id}` चे ठिकाण बदला*\n"
            "दोन्हीपैकी एका पद्धतीने नवीन ठिकाण पाठवा:\n"
            "• *पद्धत १:* `📎` → *Location* → चालू लोकेशन Pin पाठवा\n"
            "• *पद्धत २:* मजकूर किंवा *व्हॉइस नोट* ने लिहा/बोला, उदा. _\"सरकारी शाळेजवळ, शिवाजी नगर, नांदेड\"_"
        ),
        "hi": (
            f"📍 *ड्राफ्ट `{draft_id}` का स्थान बदलें*\n"
            "दोनों में से किसी एक तरीके से नया स्थान भेजें:\n"
            "• *तरीका 1:* `📎` → *Location* → अपना Location Pin भेजें\n"
            "• *तरीका 2:* टेक्स्ट या *वॉइस नोट* से भेजें, जैसे _\"सरकारी स्कूल के पास, शिवाजी नगर, नांदेड़\"_"
        ),
        "en": (
            f"📍 *Change Location for `{draft_id}`*\n"
            "Send the new location in either way:\n"
            "• *Option A:* Tap `📎` → *Location* → Send Location Pin\n"
            "• *Option B:* Reply by *text* or *voice note*, e.g. _\"Near Govt School, Shivaji Nagar, Nanded\"_"
        ),
    }[lk]


def format_submission_card(result: dict[str, Any], lang: str | None = "en") -> str:
    lk = _norm_lang(lang)
    ticket_id = str(result.get("ticket_id") or "")
    ticket = result.get("ticket") if isinstance(result.get("ticket"), dict) else {}
    dept = str(result.get("department") or ticket.get("department") or "Assigned Department")
    status = _status_badge(result.get("status") or ticket.get("status") or "ASSIGNED")
    prio = _priority_badge(ticket.get("priority_band") or ticket.get("urgency"))
    sla_deadline = ticket.get("sla_deadline")
    if isinstance(sla_deadline, str):
        try:
            sla_str = _fmt_ist(datetime.fromisoformat(sla_deadline.replace("Z", "+00:00")))
        except ValueError:
            sla_str = sla_deadline
    else:
        sla_str = _fmt_ist(sla_deadline)

    title = {
        "mr": "✅ *तक्रार यशस्वीरित्या नोंदवली!*",
        "hi": "✅ *शिकायत सफलतापूर्वक दर्ज हुई!*",
        "en": "✅ *Grievance Submitted Successfully!*",
    }[lk]
    note = {
        "mr": "संबंधित विभागाला कळवले आहे. ही तक्रार तुमच्या Voice2Fix मोबाइल अ‍ॅपमध्येही दिसेल व प्रत्येक अपडेट येथे मिळेल.",
        "hi": "संबंधित विभाग को सूचित कर दिया गया है। यह शिकायत आपके Voice2Fix मोबाइल ऐप में भी दिखेगी और हर अपडेट यहाँ मिलेगा।",
        "en": "The concerned department has been notified. This ticket is synced with your Voice2Fix mobile app and updates will arrive here.",
    }[lk]
    lines = [
        title,
        "━━━━━━━━━━━━━━",
        f"• *Grievance ID:* `{ticket_id}`",
        f"• *Department:* {dept}",
        f"• *Status:* {status}",
        f"• {prio}",
    ]
    if sla_str != "—":
        lines.append(f"• *SLA Target:* {sla_str}")
    lines.extend([
        "",
        note,
        f"\nReply *{ticket_id}* (or *{ticket_id.removeprefix('GRV-')}*) for details.",
        format_quick_menu_footer(lk),
    ])
    return "\n".join(lines)


def format_history_list(
    tickets: list[Ticket],
    lang: str | None = "en",
    *,
    has_open_draft: bool = False,
) -> str:
    lk = _norm_lang(lang)
    if not tickets:
        empty = {
            "mr": "तुमच्या खात्यात अजून कोणतीही तक्रार नोंदवलेली नाही. नवीन तक्रार नोंदवण्यासाठी समस्या पाठवा किंवा *new* लिहा.",
            "hi": "आपके खाते में अभी तक कोई शिकायत दर्ज नहीं है। नई शिकायत के लिए समस्या भेजें या *new* लिखें।",
            "en": "You have no registered grievances yet. Send your civic issue (text or voice note) or reply *new* to file one.",
        }[lk]
        return f"{empty}\n{format_quick_menu_footer(lk, has_open_draft=has_open_draft)}"
    header = {
        "mr": f"🕘 *तुमचा तक्रार इतिहास* ({len(tickets)})",
        "hi": f"🕘 *आपकी शिकायतों का इतिहास* ({len(tickets)})",
        "en": f"🕘 *Your Grievance History* ({len(tickets)})",
    }[lk]
    lines = [header, "━━━━━━━━━━━━━━"]
    for idx, t in enumerate(tickets[:10], start=1):
        sub = t.subcategory or t.category or "Civic issue"
        loc = t.broad_location_locality or t.broad_location_taluka or ""
        loc_part = f" · {loc}" if loc else ""
        short_no = str(t.ticket_id or "").removeprefix("GRV-")
        lines.append(
            f"*{idx}.* `{t.ticket_id}` (no: *{short_no}*)\n"
            f"    {sub}{loc_part}\n"
            f"    {_status_badge(t.status)} · {_priority_badge(t.priority_band)}"
        )
    if len(tickets) > 10:
        lines.append(f"\n_Showing latest 10 of {len(tickets)} grievances._")
    hint = {
        "mr": "\nतपशील पाहण्यासाठी *1* (क्रम क्रमांक), *20261229-0002* किंवा पूर्ण *GRV-...* पाठवा.",
        "hi": "\nविवरण देखने के लिए *1* (क्रम संख्या), *20261229-0002* या पूरा *GRV-...* भेजें।",
        "en": "\nReply *1* (list number), short number (e.g. *20261229-0002*), or full *GRV-...* ID to view details.",
    }[lk]
    lines.append(hint)
    lines.append(format_quick_menu_footer(lk, has_open_draft=has_open_draft))
    return "\n".join(lines)


def format_ticket_details(
    ticket: Ticket,
    timeline: list[TicketTimeline] | None = None,
    lang: str | None = "en",
    *,
    has_open_draft: bool = False,
) -> str:
    lk = _norm_lang(lang or ticket.language)
    restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
    loc = ", ".join([p for p in (ticket.broad_location_locality, ticket.broad_location_taluka) if p]) or ticket.location or "Not specified"
    desc = (
        "Protected sensitive case — details hidden for citizen safety."
        if restricted
        else (ticket.summary_en or ticket.description_scrubbed or ticket.description or "Not specified")
    )
    short_no = str(ticket.ticket_id or "").removeprefix("GRV-")
    lines = [
        f"📄 *Grievance Details* · `{ticket.ticket_id}`",
        "━━━━━━━━━━━━━━",
        f"• *Category:* {ticket.category}{' · ' + ticket.subcategory if ticket.subcategory else ''}",
        f"• *Department:* {ticket.department or 'Pending'}",
        f"• *Status:* {_status_badge(ticket.status)}",
        f"• {_priority_badge(ticket.priority_band)}",
        f"• *Location:* {'Protected' if restricted else loc}",
        f"• *Description:* {desc}",
        f"• *Submitted:* {_fmt_ist(ticket.created_at)}",
        f"• *SLA Target:* {_fmt_ist(ticket.sla_deadline)}",
    ]
    if timeline:
        latest = timeline[0]
        if not restricted and latest.reasoning:
            lines.append(f"• *Latest Update:* {latest.reasoning[:220]} ({_fmt_ist(latest.created_at)})")
        else:
            lines.append(f"• *Latest Update:* {latest.event_type} ({_fmt_ist(latest.created_at)})")
    if str(ticket.status or "").upper() in {"RESOLVED_PENDING_CITIZEN", "AUTO_RESOLVED_PENDING_CITIZEN"}:
        lines.append("")
        lines.append({
            "mr": (
                "*निराकरण पुष्टी करा:*\n"
                f"• समस्या सुटली असल्यास: *confirm resolution {short_no}*\n"
                f"• अजून समस्या असल्यास: *dispute {short_no} <कारण>*"
            ),
            "hi": (
                "*समाधान की पुष्टि करें:*\n"
                f"• समस्या हल हो गई हो तो: *confirm resolution {short_no}*\n"
                f"• समस्या अभी भी हो तो: *dispute {short_no} <कारण>*"
            ),
            "en": (
                "*Action needed — confirm resolution:*\n"
                f"• Fixed? Reply: *confirm resolution {short_no}*\n"
                f"• Still an issue? Reply: *dispute {short_no} <reason>*"
            ),
        }[lk])
    lines.append(format_quick_menu_footer(lk, has_open_draft=has_open_draft))
    return "\n".join(lines)


def format_status_notification(
    ticket: Ticket,
    *,
    status_to: str,
    message: str,
    restricted: bool,
) -> str:
    if restricted:
        return (
            f"🔔 *Voice2Fix Update* · `{ticket.ticket_id}`\n"
            f"Status: {_status_badge(status_to)}\n"
            "You have a protected update on this grievance. Please log in to the Voice2Fix app to view details."
        )
    return (
        f"🔔 *Voice2Fix Update* · `{ticket.ticket_id}`\n"
        f"• *Status:* {_status_badge(status_to)}\n"
        f"• *Department:* {ticket.department or 'Assigned Department'}\n"
        f"• {message[:500]}\n\n"
        f"Reply *{ticket.ticket_id}* for full details."
    )
