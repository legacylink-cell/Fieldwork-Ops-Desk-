import re
from pathlib import Path

R = Path("/app")
EDITS = {
    "frontend/src/lib/api.js": [
        ("longer than usual — try again", "longer than usual. Try again"),
        (': "—");', ': "-");'),
    ],
    "frontend/src/lib/content.js": [("2–3 week", "2-3 week"), ("2–4 weeks", "2-4 weeks"), ("40–60%", "40-60%"), ("Weeks 3–6", "Weeks 3-6")],
    "frontend/src/components/app/ChatPanel.jsx": [("Something went wrong — try again.", "Something went wrong. Try again.")],
    "frontend/src/components/site/Layout.jsx": [
        ('"Fieldwork — Operations automation', '"Fieldwork: Operations automation'),
        (" — Fieldwork", " | Fieldwork"),
    ],
    "frontend/src/components/site/RoiCalculator.jsx": [("Inputs — drag to change", "Inputs: drag to change")],
    "frontend/src/components/site/Bits.jsx": [(">— {cite}<", ">{cite}<")],
    "frontend/src/components/report/ReportParts.jsx": [("Days 31–60", "Days 31-60"), ("Days 61–90", "Days 61-90")],
    "frontend/src/components/audit/AuditLoading.jsx": [("15–40 seconds", "15 to 40 seconds")],
    "frontend/src/components/audit/Steps.jsx": [("$30–45", "$30 to $45")],
    "frontend/src/pages/Audit.jsx": [("(questions 05–10)", "(questions 05 to 10)")],
    "frontend/src/pages/About.jsx": [("Fig. 3 — ", "Fig. 3: ")],
    "frontend/src/pages/Home.jsx": [("Fig. 1 — ", "Fig. 1: ")],
    "frontend/src/pages/HowWeWork.jsx": [("Fig. 2 — ", "Fig. 2: ")],
    "frontend/src/pages/Contact.jsx": [("Thanks — a real person", "Thanks, a real person")],
    "frontend/src/pages/Admin.jsx": [('n="—"', 'n="·"'), ('|| "—"', '|| "-"')],
    "frontend/src/pages/Portal.jsx": [
        ('n="—"', 'n="·"'),
        ("No automations running yet — pick one", "No automations running yet. Pick one"),
        ("No projects yet — request an automation", "No projects yet. Request an automation"),
    ],
    "frontend/src/pages/TypeSpecimen.jsx": [('"Type specimen — Fieldwork"', '"Type specimen | Fieldwork"'), (">— Warehouse manager", ">Warehouse manager")],
    "frontend/src/pages/Services.jsx": [('font-mono">—</span>', 'font-mono">·</span>')],
    "frontend/src/pages/Pricing.jsx": [('font-mono">—</span>', 'font-mono">·</span>'), ("$2,500–$12,000", "$2,500 to $12,000")],
    "frontend/src/pages/FollowUps.jsx": [(': "—");', ': "-");'), ('" — retrying once"', '" (retrying once)"')],
    "frontend/src/pages/AuthPages.jsx": [("didn't complete — try again", "didn't complete. Try again")],
    "frontend/src/pages/Tools.jsx": [
        ("didn't go through — try again", "didn't go through. Try again"),
        ('|| "—"', '|| "-"'), (': "—"}', ': "-"}'),
        ("Your draft — edit freely", "Your draft (edit freely)"), ('n="—"', 'n="·"'),
    ],
    "frontend/src/pages/Billing.jsx": [
        ("Checkout cancelled — you haven't", "Checkout cancelled, you haven't"),
        ("Payment confirmed — you're on", "Payment confirmed. You're on"), ('n="—"', 'n="·"'),
    ],
    "frontend/src/pages/Chatbot.jsx": [('className="truncate">— {p.title', 'className="truncate">{p.title'), ('|| "—"', '|| "-"')],
    "frontend/public/index.html": [("Fieldwork — Operations", "Fieldwork: Operations")],
    "backend/auth.py": [("didn't complete — try again", "didn't complete. Try again")],
    "backend/chatbot.py": [
        ("resting for now — please use", "resting for now. Please use"),
        ("read that site — add your FAQs", "read that site. Add your FAQs"),
        ("demo limit — book a call", "demo limit. Book a call"),
        ("10 messages — book a call", "10 messages. Book a call"),
        ("none listed — suggest", "none listed; suggest"),
        ("right now — try again in a moment", "right now. Try again in a moment"),
        ("''} — upgrade to add more", "''}. Upgrade to add more"),
        ("read that site — try another address", "read that site. Try another address"),
        ('.split(" – ")', '.split(" \\u2013 ")'),
        ("has expired — start a new one", "has expired. Start a new one"),
    ],
    "backend/seed.py": [("Northside Dental — family", "Northside Dental | family"), ('"Prices — Northside', '"Prices | Northside'),
                        ("Brightline Bikes — repairs", "Brightline Bikes | repairs"), ("Juniper & Fern — florist", "Juniper & Fern | florist")],
    "backend/sequences.py": [("is busy — try again", "is busy. Try again")],
    "backend/server.py": [("longer than usual — try again", "longer than usual. Try again")],
    "backend/tools.py": [("didn't go through — try again", "didn't go through. Try again")],
    "backend/widget_assets.py": [("unavailable right now — please use", "unavailable right now. Please use"), ("Connection problem — try again.", "Connection problem. Try again.")],
    "backend/tests/test_phase3_chatbot_billing.py": [("read that site — add your FAQs", "read that site. Add your FAQs"), ("1 domain — upgrade to add more", "1 domain. Upgrade to add more")],
}
for f, pairs in EDITS.items():
    p = R / f
    s = p.read_text()
    for a, b in pairs:
        if a not in s:
            print("MISSING", f, a)
        s = s.replace(a, b)
    p.write_text(s)
print("done")
