"""Streamlit UI for the mortgage-mix agent (assignment section 6: 8 UI requirements).

Run:  streamlit run app.py
"""

import json

import altair as alt
import pandas as pd
import streamlit as st

import agent
import intake
import tools

MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "baidu/ernie-5.5-flash-preview:free",
]
EXAMPLES = [
    "נתח את לקוח 104 והמלץ על תמהיל.",
    "נתח את לקוח 143. יש משהו בתוכניות שלו שמשנה את ההמלצה?",
    "לקוח 144 כתב בשאלון על שינוי בעבודה. איזה תמהיל מתאים לו?",
    "לקוחה 117 לא רוצה החזר חודשי מעל 5,500 ₪. איזה תמהיל מתאים לה?",
    "מה יקרה לחלופות של לקוח 104 אם הריבית תעלה ב-3%?",
]
MARKS = {"ok": "✔", "warn": "⚠", "fail": "✘", None: ""}
ALT_LABEL = tools.ALT_LABELS_HE
CHAT, INTAKE = "💬 ייעוץ", "📝 לקוח חדש"

OCCUPATIONS = {row["label_he"]: occ for occ, row in tools._growth().items()}
OUTLOOK_HE = {"down": "ירידה", "stable": "יציבה", "moderate_up": "עלייה מתונה", "strong_up": "עלייה חדה"}
TOLERANCE_HE = {"low": "מפריעות מאוד", "medium": "מפריעות קצת", "high": "לא מפריעות"}
EMPLOYMENT_HE = {"salaried": "שכיר/ה", "self_employed": "עצמאי/ת"}
DWELLING_HE = {"sole": "דירה יחידה", "replacement": "דירה חלופית (משפרי דיור)", "investment": "דירה להשקעה"}

st.set_page_config(page_title="יועץ תמהיל משכנתא", page_icon="🏠", layout="wide")

# Requirement 8: Hebrew, right-to-left. Plus the visual style (font, header, cards, footer).
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Heebo:wght@400;500;700;800&display=swap');
html, body, .stApp, .stMarkdown, button, input, textarea, select, label {font-family: 'Heebo', sans-serif !important;}
.stApp, .stMarkdown, .stChatMessage, .stButton, .stAlert, .stForm, [data-testid="stSidebar"] {direction: rtl; text-align: right;}
[data-testid="stTable"], [data-testid="stDataFrame"], [data-testid="stVegaLiteChart"], pre, code {direction: ltr;}
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stStatusWidget"] {display: none !important;}
.block-container {padding-top: 1.5rem; max-width: 1150px;}

.hero {background: linear-gradient(135deg, #12304F 0%, #1F4E79 60%, #2E6DA4 100%); color: #fff;
       border-radius: 18px; padding: 28px 34px; margin-bottom: 22px; box-shadow: 0 8px 24px rgba(18,48,79,.18);}
.hero h1 {color: #fff; font-size: 2.1rem; font-weight: 800; margin: 0 0 6px 0; padding: 0;}
.hero p {color: #D6E4F2; font-size: 1.05rem; margin: 0 0 14px 0;}
.hero .pill {display: inline-block; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.25);
             border-radius: 999px; padding: 4px 14px; margin: 0 0 0 8px; font-size: .9rem;}

.brand {font-weight: 800; font-size: 1.35rem; color: #12304F; margin-bottom: 2px;}
.brand-sub {color: #5B6B7C; font-size: .85rem; margin-bottom: 10px;}

.card {background: #fff; border: 1px solid #DCE4EE; border-radius: 16px; padding: 18px 20px;
       box-shadow: 0 2px 10px rgba(18,48,79,.06); height: 100%;}
.card.rec {border: 2px solid #1F4E79; box-shadow: 0 6px 18px rgba(31,78,121,.18);}
.card .head {display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;}
.card .name {font-weight: 700; font-size: 1.15rem; color: #12304F;}
.card .badge {background: #1F4E79; color: #fff; border-radius: 999px; padding: 2px 12px; font-size: .8rem;}
.card .badge.bad {background: #B42318;}
.card .pay {font-size: 1.9rem; font-weight: 800; color: #1B2733; margin: 4px 0 0 0;}
.card .pay-sub {color: #5B6B7C; font-size: .85rem; margin-bottom: 10px;}
.card .row {display: flex; justify-content: space-between; border-top: 1px solid #EEF2F7; padding: 7px 0; font-size: .95rem;}
.card .row .v {font-weight: 600; direction: ltr;}
.ok {color: #12805C;} .warn {color: #B54708;} .fail {color: #B42318;}

.section {font-weight: 700; color: #12304F; font-size: 1.1rem; margin: 18px 0 8px 0;}
.app-footer {margin-top: 40px; padding: 16px 0 4px 0; border-top: 1px solid #DCE4EE; color: #5B6B7C;
             font-size: .85rem; text-align: center;}
.app-footer a {color: #1F4E79;}
div[data-testid="stForm"] {background: #fff; border-radius: 16px; border: 1px solid #DCE4EE; padding: 8px 22px 18px 22px;}
</style>
""", unsafe_allow_html=True)


def new_conversation() -> None:
    st.session_state.messages = []
    st.session_state.pending = None
    st.session_state.queued = None


if "messages" not in st.session_state:
    new_conversation()
    st.session_state.mode = CHAT
    st.session_state.new_client = None
    st.session_state.saved_client = None

if st.session_state.get("switch_to"):
    st.session_state.mode = st.session_state.pop("switch_to")

# ---------- sidebar: requirement 6 (model picker) + 1 (new conversation) ----------
with st.sidebar:
    st.markdown('<div class="brand">🏠 MixAdvisor</div>'
                '<div class="brand-sub">כלי עזר ליועצי משכנתאות</div>', unsafe_allow_html=True)
    st.radio("מסך", [CHAT, INTAKE], key="mode")
    model = st.selectbox("מודל", MODELS, index=0)
    if st.button("🆕 שיחה חדשה", use_container_width=True):
        new_conversation()
        st.rerun()
    st.caption("סימולציה אקדמית: נתונים סינתטיים וכללים מפושטים לפי הוראה 329 של בנק ישראל. "
               "אינו ייעוץ פיננסי. ההחלטה תמיד של היועץ.")
    st.caption("האפליקציה רצה בשכבה חינמית: אחרי זמן ללא שימוש היא נרדמת, "
               "והטעינה הראשונה עשויה לקחת כדקה.")

HERO = {
    CHAT: ("יועץ תמהיל משכנתא",
           "שאלו על לקוח אחד ועל המטרה שלו. הסוכן מנתח את השאלון, בונה 3 חלופות, ממליץ על אחת ומסביר."),
    INTAKE: ("שאלון ללקוח חדש",
             "ממלאים את השאלון יחד עם הלקוח. אחרי האישור הסוכן ינתח את התשובות וימליץ על תמהיל."),
}
title, subtitle = HERO[st.session_state.mode]
st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p>'
            '<span class="pill">3 חלופות</span><span class="pill">פרופיל סיכון</span>'
            '<span class="pill">כללי הוראה 329</span><span class="pill">ההחלטה של היועץ</span></div>',
            unsafe_allow_html=True)


# ---------- questionnaire for a new client ----------
def intake_page() -> None:
    with st.form("intake"):
        st.markdown('<div class="section">👤 פרטים אישיים</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        age = c1.number_input("גיל", 18, 80, 32)
        earners = c2.selectbox("מספר מפרנסים", [1, 2], index=1)
        children = c3.number_input("מספר ילדים", 0, 15, 0)

        st.markdown('<div class="section">💼 תעסוקה והכנסה</div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        occ_label = c1.selectbox("עיסוק או תחום לימוד", list(OCCUPATIONS) + ["אחר"])
        occ_other = c2.text_input("אם אחר, מה העיסוק?")
        c1, c2, c3 = st.columns(3)
        employment = c1.selectbox("סוג העסקה", list(EMPLOYMENT_HE), format_func=EMPLOYMENT_HE.get)
        seniority = c2.number_input("ותק בעבודה הנוכחית (שנים)", 0, 50, 3)
        income = c3.number_input("הכנסה נטו של משק הבית (₪ לחודש)", 1000, 300_000, 18000, step=500)
        outlook = st.radio("איך ההכנסה תשתנה ב-5 השנים הקרובות?", list(OUTLOOK_HE),
                           format_func=OUTLOOK_HE.get, horizontal=True, index=1)

        st.markdown('<div class="section">🏡 הנכס והמימון</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        price = c1.number_input("מחיר הדירה (₪)", 100_000, 30_000_000, 1_800_000, step=50_000)
        equity = c2.number_input("הון עצמי (₪)", 0, 30_000_000, 600_000, step=10_000)
        dwelling = c3.selectbox("סוג הדירה", list(DWELLING_HE), format_func=DWELLING_HE.get)

        st.markdown('<div class="section">🎯 מטרות והעדפות</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        years = c1.number_input("תקופה רצויה (שנים)", 1, 30, 25)
        max_payment = c2.number_input("החזר חודשי מקסימלי (₪, 0 = ללא)", 0, 200_000, 0, step=100)
        early = c3.number_input("פירעון מוקדם צפוי בעוד (שנים, 0 = ללא)", 0, 30, 0)
        tolerance = st.radio("כמה מפריעות לך תנודות בהחזר החודשי?", list(TOLERANCE_HE),
                             format_func=TOLERANCE_HE.get, horizontal=True, index=1)
        low_cpi = st.checkbox("חשש מאינפלציה (הצמדה למדד)")
        plans = st.text_area("ספר/י בקצרה על התוכניות שלך ל-5 השנים הקרובות", max_chars=500)
        submitted = st.form_submit_button("המשך לאישור", use_container_width=True)

    if submitted:
        answers = dict(
            age=int(age), earners=int(earners), children=int(children),
            occupation=(occ_other.strip() if occ_label == "אחר" else OCCUPATIONS[occ_label]),
            employment_type=employment, seniority_years=int(seniority), net_income=int(income),
            income_outlook=outlook, property_price=int(price), equity=int(equity),
            dwelling_type=dwelling, goal_years=int(years),
            goal_max_payment=int(max_payment) or None, goal_early_repay_year=int(early) or None,
            volatility_tolerance=tolerance, goal_low_cpi=bool(low_cpi), plans_text=plans)
        problems = intake.validate(answers)
        if problems:
            st.error("יש לתקן: " + " · ".join(problems))
        else:
            st.session_state.new_client = answers

    # Requirement 5: confirm before writing.
    answers = st.session_state.new_client
    if answers:
        st.info(f'לשמור לקוח חדש: גיל {answers["age"]}, הכנסה {answers["net_income"]:,} ₪, '
                f'הלוואה {answers["property_price"] - answers["equity"]:,} ₪?')
        c1, c2 = st.columns(2)
        if c1.button("✅ אשר ושמור", use_container_width=True):
            r = intake.add_client(answers)
            st.session_state.new_client = None
            st.session_state.saved_client = r.get("client_id")
            if "error" in r:
                st.error(r["error"])
            st.rerun()
        if c2.button("❌ בטל", use_container_width=True):
            st.session_state.new_client = None
            st.rerun()

    cid = st.session_state.saved_client
    if cid:
        st.success(f"הלקוח נשמר עם מספר {cid}.")
        if st.button(f"🔍 נתח את לקוח {cid} עכשיו", use_container_width=True):
            new_conversation()
            st.session_state.queued = f"נתח את לקוח {cid} והמלץ על תמהיל."
            st.session_state.saved_client = None
            st.session_state.switch_to = CHAT   # applied before the radio widget is created
            st.rerun()


# ---------- rendering helpers: requirement 3 (tool expander) + 4 (tables/charts) ----------
CARD_ROWS = [("עומס היום", "payment_now", "pti_now"), ("בעוד 5 שנים", "payment_in_5_years", "pti_in_5_years"),
             ("אחרי עליית ריבית", "rate_rise", "pti_after_shock")]


def alt_card(a: dict, recommended: bool) -> str:
    """HTML card for one alternative: monthly payment, the 4 criteria with marks."""
    badge = ('<span class="badge">מומלצת</span>' if recommended
             else '' if a["valid"] else '<span class="badge bad">לא תקינה</span>')
    rows = "".join(
        f'<div class="row"><span>{label}</span>'
        f'<span class="v {a["criteria"][key] or ""}">{a[field]:.1%} {MARKS[a["criteria"][key]]}</span></div>'
        for label, key, field in CARD_ROWS)
    cost = a["criteria"]["total_cost"]
    rows += (f'<div class="row"><span>ריבית כוללת</span>'
             f'<span class="v {cost or ""}">₪{a["total_interest"]:,} {MARKS[cost]}</span></div>')
    return (f'<div class="card{" rec" if recommended else ""}"><div class="head">'
            f'<span class="name">{ALT_LABEL[a["name"]]}</span>{badge}</div>'
            f'<div class="pay">₪{a["payment_now"]:,}</div><div class="pay-sub">החזר חודשי היום</div>'
            f'{rows}</div>')


def render_mix(result: dict) -> None:
    alts = result.get("alternatives") or []
    if not alts:
        return
    # One card per alternative; the tool's recommendation is highlighted. The full table stays below.
    cols = st.columns(len(alts))
    for col, a in zip(cols, alts):
        col.markdown(alt_card(a, a["name"] == result.get("recommended")), unsafe_allow_html=True)

    rows = [{
        "חלופה": ALT_LABEL[a["name"]] + (" ⭐" if a["name"] == result.get("recommended") else ""),
        "החזר חודשי (₪)": f'{a["payment_now"]:,}',
        "עומס היום": f'{MARKS[a["criteria"]["payment_now"]]} {a["pti_now"]:.1%}',
        "בעוד 5 שנים": f'{MARKS[a["criteria"]["payment_in_5_years"]]} {a["pti_in_5_years"]:.1%}',
        "עליית ריבית": f'{MARKS[a["criteria"]["rate_rise"]]} {a["pti_after_shock"]:.1%}',
        "עלות כוללת (₪)": f'{MARKS[a["criteria"]["total_cost"]]} {a["total_interest"]:,}',
        "תקינה": "✔" if a["valid"] else "✘",
    } for a in alts]
    with st.expander("טבלה מלאה"):
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    rp = result.get("risk_profile")
    if rp:
        st.caption(f'פרופיל סיכון: {rp["score"]} נקודות → מועדפת: {ALT_LABEL[rp["preferred"]]}'
                   + (" (הוזזה לכיוון גמישה בגלל פירעון מוקדם)" if rp["early_repay_shift"] else ""))
        st.dataframe(pd.DataFrame([{"גורם": f["label_he"], "נקודות": f["points"]} for f in rp["factors"]]),
                     hide_index=True)

    # Payment-to-income by year, with the 40% warning and 50% cap lines.
    data = pd.DataFrame([{"שנה": p["year"], "עומס החזר": p["pti"], "חלופה": ALT_LABEL[a["name"]]}
                         for a in alts for p in a.get("pti_by_year", [])])
    if data.empty:
        return
    lines = alt.Chart(data).mark_line(point=True).encode(
        x=alt.X("שנה:Q", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("עומס החזר:Q", axis=alt.Axis(format="%"), scale=alt.Scale(zero=False)),
        color=alt.Color("חלופה:N", legend=alt.Legend(orient="top")))
    limits = pd.DataFrame({"y": [0.40, 0.50], "גבול": ["אזהרה 40%", "תקרה 50%"]})
    rules = alt.Chart(limits).mark_rule(strokeDash=[6, 4], color="gray").encode(y="y:Q")
    labels = alt.Chart(limits).mark_text(align="left", dy=-6, color="gray").encode(
        y="y:Q", text="גבול:N", x=alt.value(4))
    st.caption("עומס ההחזר (החזר חודשי ÷ הכנסה צפויה) לאורך השנים, לפי צפי ההכנסה של הלקוח")
    st.altair_chart(lines + rules + labels, use_container_width=True)


def render_steps(steps: list[dict]) -> None:
    for s in steps:
        with st.expander(f'🔧 {s["tool"]}'):
            st.write("ארגומנטים:")
            st.code(json.dumps(s["args"], ensure_ascii=False, indent=2), language="json")
            st.write("תוצאה:")
            st.code(json.dumps(s["result"], ensure_ascii=False, indent=2), language="json")
        if s["tool"] == "build_mix" and "error" not in s["result"]:
            render_mix(s["result"])


def render_message(m: dict) -> None:
    with st.chat_message(m["role"]):
        if m.get("steps"):
            render_steps(m["steps"])
        if m.get("error"):
            st.warning(m["content"])
        else:
            st.markdown(m["content"])


def chat_page() -> None:
    for m in st.session_state.messages:
        render_message(m)

    # Requirement 2: example questions.
    clicked = None
    if not st.session_state.messages and not st.session_state.queued:
        st.markdown('<div class="section">שאלות לדוגמה</div>', unsafe_allow_html=True)
        cols = st.columns(2)
        for i, q in enumerate(EXAMPLES):
            if cols[i % 2].button(q, key=f"ex{i}", use_container_width=True):
                clicked = q

    # Requirement 5: confirm before write.
    pending = st.session_state.pending
    if pending:
        a = pending["args"]
        st.info(f'לשמור עבור לקוח {a.get("client_id")} את החלופה '
                f'"{ALT_LABEL.get(a.get("alternative"), a.get("alternative"))}" '
                f'עם ההערה: "{a.get("advisor_note", "")}"?')
        c1, c2 = st.columns(2)
        if c1.button("✅ אשר", use_container_width=True):
            saved = agent.execute_pending(pending)
            text = ("ההצעה נשמרה." if saved.get("saved")
                    else f'השמירה נכשלה: {saved.get("error", "שגיאה לא ידועה")}')
            st.session_state.messages.append({"role": "assistant", "content": text,
                                              "steps": [{"tool": pending["tool"], "args": a, "result": saved}]})
            st.session_state.pending = None
            st.rerun()
        if c2.button("❌ בטל", use_container_width=True):
            st.session_state.messages.append({"role": "assistant", "content": "השמירה בוטלה. לא נשמר דבר."})
            st.session_state.pending = None
            st.rerun()

    # Requirements 1 + 7: chat, spinner, friendly errors.
    question = st.chat_input("שאלה על לקוח...") or clicked or st.session_state.queued
    if question:
        st.session_state.queued = None
        st.session_state.messages.append({"role": "user", "content": question})
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
        with st.spinner("הסוכן מנתח..."):
            try:
                r = agent.run_agent(history, model=model)
            except Exception:  # never show a traceback
                r = {"answer": "אירעה תקלה לא צפויה. נסו שוב או בחרו מודל אחר.", "steps": [],
                     "error": "unexpected", "pending_action": None}
        st.session_state.messages.append({"role": "assistant", "content": r["answer"],
                                          "steps": r["steps"], "error": r["error"]})
        st.session_state.pending = r["pending_action"]
        st.rerun()


if st.session_state.mode == INTAKE:
    intake_page()
else:
    chat_page()

st.markdown('<div class="app-footer">סימולציה אקדמית · נתונים סינתטיים · אינו ייעוץ פיננסי · '
            'פרויקט בקורס מודלי שפה וסוכנים ממוחשבים, אוניברסיטת אריאל · '
            '<a href="https://github.com/Eli39603/mortgage-agent" target="_blank">קוד ב-GitHub</a></div>',
            unsafe_allow_html=True)
