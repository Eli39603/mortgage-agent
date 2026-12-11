"""Streamlit UI for the mortgage-mix agent (assignment section 6: 8 UI requirements).

Run:  streamlit run app.py
"""

import json

import altair as alt
import pandas as pd
import streamlit as st

import agent
import intake
import proposal_pdf
import tools

EXAMPLES = [
    "נתח את דוד רוזן (לקוח 104) והמלץ על תמהיל.",
    "נתח את רועי שפירא (לקוח 143). יש משהו בתוכניות שלו שמשנה את ההמלצה?",
    "רועי אוחיון (לקוח 144) כתב בשאלון על שינוי בעבודה. איזה תמהיל מתאים לו?",
    "רחל גבאי (לקוחה 117) לא רוצה החזר חודשי מעל 5,500 ₪. איזה תמהיל מתאים לה?",
    "מה יקרה לחלופות של דוד רוזן (לקוח 104) אם הריבית תעלה ב-3%?",
]
MARKS = {"ok": "✔", "warn": "⚠", "fail": "✘", None: ""}
ALT_LABEL = tools.ALT_LABELS_HE
CHAT, INTAKE, CLIENTS = "💬 ייעוץ", "📝 לקוח חדש", "👥 לקוחות"
NAV_KEYS = {CHAT: "nav_chat", INTAKE: "nav_intake", CLIENTS: "nav_clients"}

OCCUPATIONS = {row["label_he"]: occ for occ, row in tools._growth().items()}
OUTLOOK_HE = {"down": "ירידה", "stable": "יציבה", "moderate_up": "עלייה מתונה", "strong_up": "עלייה חדה"}
TOLERANCE_HE = {"low": "מפריעות מאוד", "medium": "מפריעות קצת", "high": "לא מפריעות"}
EMPLOYMENT_HE = {"salaried": "שכיר/ה", "self_employed": "עצמאי/ת"}
DWELLING_HE = {"sole": "דירה יחידה", "replacement": "דירה חלופית (משפרי דיור)", "investment": "דירה להשקעה"}

st.set_page_config(page_title="יועץ תמהיל משכנתא", page_icon="🏠", layout="wide")

# Requirement 8: Hebrew, right-to-left. Plus the visual style: light landing-page look,
# navy text, green accent, amber call-to-action, large rounded cards.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Hebrew:wght@400;500;700;800;900&display=swap');
:root {--navy: #13294B; --green: #13A36B; --amber: #F5B800; --muted: #5B6B7C; --line: #E3EAE6;}
html, body, .stApp, .stApp p, .stApp div, .stApp li, .stApp label, .stApp button, .stApp input, .stApp textarea,
.stApp h1, .stApp h2, .stApp h3, .stApp span:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded)
{font-family: 'Noto Sans Hebrew', 'Segoe UI', Arial, sans-serif !important;}
.stApp, .stMarkdown, .stChatMessage, .stButton, .stAlert, .stForm, [data-testid="stPopoverBody"] {direction: rtl; text-align: right;}
[data-testid="stTable"], [data-testid="stDataFrame"], [data-testid="stVegaLiteChart"], pre, code {direction: ltr;}
.stApp {background: radial-gradient(1200px 500px at 50% -120px, #E7F6EE 0%, #F8FBF9 55%, #FFFFFF 100%);}
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stStatusWidget"] {display: none !important;}
header[data-testid="stHeader"] {background: transparent;}
.block-container {padding-top: 3.2rem; max-width: 1120px;}
[data-testid="stBottomBlockContainer"] {max-width: 1120px; margin: 0 auto; padding-left: 5rem; padding-right: 5rem;}
.stButton button {border-radius: 14px; font-weight: 600;}

/* top bar */
.brand {font-weight: 900; font-size: 1.6rem; color: var(--navy); letter-spacing: -.5px;}
.brand span {color: var(--green);}
.brand small {display: block; font-weight: 500; font-size: .8rem; color: var(--muted); letter-spacing: 0;}
.topline {border-bottom: 1px solid var(--line); margin: 6px 0 10px 0;}

/* navigation links */
.st-key-nav_chat, .st-key-nav_intake, .st-key-nav_clients {display: flex; align-items: center; justify-content: center;}
.st-key-nav_chat button, .st-key-nav_intake button, .st-key-nav_clients button {
    background: transparent !important; border: none !important; box-shadow: none !important;
    border-bottom: 2px solid transparent !important; border-radius: 0 !important; color: var(--navy) !important;
    font-weight: 600 !important; font-size: 1rem !important; padding: 6px 2px !important; min-height: 0 !important;}
.st-key-nav_chat button:hover, .st-key-nav_intake button:hover, .st-key-nav_clients button:hover {color: var(--green) !important;}
.st-key-back button {color: var(--muted) !important; padding: 0 !important; min-height: 0 !important;}
.st-key-back button:hover {color: var(--green) !important;}

/* hero */
.hero {position: relative; text-align: center; padding: 46px 20px 22px 20px; overflow: hidden;}
.hero .wave {position: absolute; inset: 0; width: 100%; height: 100%; z-index: 0;}
.hero-in {position: relative; z-index: 1;}
.hero .kicker {display: inline-block; background: #fff; border: 1px solid var(--line); color: var(--muted);
               border-radius: 999px; padding: 4px 16px; font-size: .9rem; margin-bottom: 14px;}
.hero .h {font-size: 3rem; font-weight: 900; line-height: 1.15; color: var(--navy); margin: 0; padding: 0;}
.hero .h span {color: var(--green);}
.hero p {font-size: 1.2rem; color: #33475B; max-width: 680px; margin: 16px auto 0 auto; line-height: 1.6;}
.hero.small {padding: 26px 20px 10px 20px;}
.hero.small .h {font-size: 2.2rem;}
.st-key-cta {display: flex; align-items: center; justify-content: center; margin: 8px 0 30px 0;}
.st-key-cta button {background: var(--amber) !important; color: var(--navy) !important; border: none !important;
                    border-radius: 999px !important; font-weight: 800 !important; font-size: 1.15rem !important;
                    padding: .85rem 2.6rem !important; box-shadow: 0 10px 24px rgba(245,184,0,.35);}
.st-key-cta button:hover {filter: brightness(.96); transform: translateY(-1px);}

/* how it works */
.section {font-weight: 800; color: var(--navy); font-size: 1.45rem; margin: 26px 0 12px 0; text-align: center;}
.section span {color: var(--green);}
.steps {display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-bottom: 10px;}
.step {background: #fff; border-radius: 24px; padding: 24px 22px; box-shadow: 0 8px 28px rgba(19,41,75,.07);
       border: 1px solid var(--line); text-align: center;}
.step .num {width: 44px; height: 44px; border-radius: 50%; background: #E7F6EE; color: var(--green);
            font-weight: 900; font-size: 1.2rem; display: flex; align-items: center; justify-content: center; margin: 0 auto 10px auto;}
.step .t {font-size: 1.15rem; font-weight: 800; color: var(--navy); margin: 0 0 6px 0;}
.step p {color: var(--muted); font-size: .95rem; margin: 0 auto; line-height: 1.5; max-width: 260px; text-align: center;}
@media (max-width: 800px) {.steps {grid-template-columns: 1fr;} .hero .h {font-size: 2.1rem;}}

/* alternative cards */
.card {background: #fff; border: 1px solid var(--line); border-radius: 24px; padding: 20px 22px;
       box-shadow: 0 8px 28px rgba(19,41,75,.07); height: 100%;}
.card.rec {border: 2px solid var(--green); box-shadow: 0 12px 30px rgba(19,163,107,.18);}
.card .head {display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;}
.card .name {font-weight: 800; font-size: 1.2rem; color: var(--navy);}
.card .badge {background: var(--green); color: #fff; border-radius: 999px; padding: 2px 12px; font-size: .8rem;}
.card .badge.bad {background: #B42318;}
.card .pay {font-size: 2rem; font-weight: 900; color: var(--navy); margin: 4px 0 0 0;}
.card .pay-sub {color: var(--muted); font-size: .85rem; margin-bottom: 10px;}
.card .row {display: flex; justify-content: space-between; border-top: 1px solid #EEF2EF; padding: 7px 0; font-size: .95rem;}
.card .row .v {font-weight: 700; direction: ltr;}
.ok {color: #12805C;} .warn {color: #B54708;} .fail {color: #B42318;}

/* questionnaire */
.qsection {font-weight: 800; color: var(--navy); font-size: 1.1rem; margin: 18px 0 8px 0;}
div[data-testid="stForm"] {background: #fff; border-radius: 24px; border: 1px solid var(--line);
                           padding: 10px 26px 20px 26px; box-shadow: 0 8px 28px rgba(19,41,75,.06);}

.app-footer {margin-top: 48px; padding: 18px 0 6px 0; border-top: 1px solid var(--line); color: var(--muted);
             font-size: .85rem; text-align: center; line-height: 1.7;}
.app-footer a {color: var(--green); font-weight: 600;}
</style>
""", unsafe_allow_html=True)


def new_conversation() -> None:
    st.session_state.messages = []
    st.session_state.pending = None
    st.session_state.queued = None


if "messages" not in st.session_state:
    new_conversation()
    st.session_state.mode = CHAT
    st.session_state.model = agent.DEFAULT_MODEL if agent.DEFAULT_MODEL in agent.MODELS else next(iter(agent.MODELS))
    st.session_state.new_client = None
    st.session_state.saved_client = None
for _key in ("edit_client", "edit_pending", "rates_pending"):
    st.session_state.setdefault(_key, None)
if "nav_history" not in st.session_state:
    st.session_state.nav_history = []   # screens visited before the current one, for "חזרה"


def go(mode: str) -> None:
    if mode != st.session_state.mode:
        st.session_state.nav_history = (st.session_state.nav_history + [st.session_state.mode])[-20:]
        st.session_state.mode = mode


def back() -> None:
    st.session_state.mode = st.session_state.nav_history.pop() if st.session_state.nav_history else CHAT


if st.session_state.get("switch_to"):
    go(st.session_state.pop("switch_to"))

# Site-style navigation: plain text links, the current screen in green with an underline.
# Settings (requirement 6: model picker; requirement 1: "new conversation") sit in a popover in
# the top bar instead of a sidebar: a popover closes by itself, a sidebar stays open once opened.
active = NAV_KEYS[st.session_state.mode]
top = st.columns([4.4, 1, 1, 1, 1.2], vertical_alignment="center")
with top[4].popover("הגדרות", icon=":material/settings:", type="tertiary"):
    st.selectbox("מודל", list(agent.MODELS), key="model")
    if st.button("🆕 שיחה חדשה", use_container_width=True):
        new_conversation()
        st.session_state.mode = CHAT
        st.session_state.nav_history = []
        st.rerun()
    st.caption("אם המודל שנבחר הגיע למגבלת הבקשות, עונה אוטומטית המודל הבא ברשימה.")
    st.caption("האפליקציה רצה בשכבה חינמית: אחרי זמן ללא שימוש היא נרדמת, "
               "והטעינה הראשונה עשויה לקחת כדקה.")
model = st.session_state.model
top[0].markdown(f"<style>.st-key-{active} button {{color: var(--green) !important; "
                f"border-bottom: 2px solid var(--green) !important;}}</style>"
                '<div class="brand">Mix<span>Advisor</span><small>כלי עזר ליועצי משכנתאות</small></div>',
                unsafe_allow_html=True)
top[1].button("דף הבית", key="nav_chat", on_click=go, args=(CHAT,), type="tertiary")
top[2].button("לקוח חדש", key="nav_intake", on_click=go, args=(INTAKE,), type="tertiary")
top[3].button("לקוחות", key="nav_clients", on_click=go, args=(CLIENTS,), type="tertiary")
st.markdown('<div class="topline"></div>', unsafe_allow_html=True)
if st.session_state.mode != CHAT or st.session_state.nav_history:
    st.button("→ חזרה", key="back", on_click=back, type="tertiary")

WAVE = ('<svg class="wave" viewBox="0 0 1200 300" preserveAspectRatio="none" aria-hidden="true">'
        '<path d="M0,230 C160,90 300,70 430,170 C560,270 700,280 840,150 C960,40 1080,60 1200,110" '
        'fill="none" stroke="#13A36B" stroke-width="2" opacity=".35"/>'
        '<circle cx="330" cy="98" r="7" fill="#F5B800"/><circle cx="905" cy="88" r="7" fill="#F5B800"/></svg>')


def hero(kicker: str, dark: str, accent: str, text: str, small: bool = False) -> None:
    kicker_html = f'<div class="kicker">{kicker}</div>' if kicker else ""
    st.markdown(f'<div class="hero{" small" if small else ""}">{WAVE}<div class="hero-in">'
                f'{kicker_html}<div class="h">{dark}<br><span>{accent}</span></div>'
                f'{f"<p>{text}</p>" if text else ""}</div></div>', unsafe_allow_html=True)


STEPS = [("1", "שאלון", "ממלאים עם הלקוח הכנסה, משפחה, הנכס, מטרות ותוכניות בטקסט חופשי."),
         ("2", "ניתוח", "הסוכן קורא את השאלון, כולל התוכניות, ומחשב פרופיל סיכון וצפי הכנסה."),
         ("3", "3 חלופות והמלצה", "שמרנית, מאוזנת וגמישה, בדיקה מול כללי בנק ישראל והמלצה מנומקת.")]


def how_it_works() -> None:
    cards = "".join(f'<div class="step"><div class="num">{n}</div><div class="t">{t}</div><p>{d}</p></div>' for n, t, d in STEPS)
    st.markdown(f'<div class="section">איך זה <span>עובד?</span></div><div class="steps">{cards}</div>',
                unsafe_allow_html=True)


# ---------- questionnaire for a new client ----------
def _index(options: list, value, default: int = 0) -> int:
    return options.index(value) if value in options else default


def questionnaire_form(form_key: str, d: dict | None = None) -> dict | None:
    """The questionnaire, empty (new client) or filled with a client's answers (edit).
    Returns the answers when they were submitted and are valid, otherwise None."""
    d = d or {}
    occ_labels = list(OCCUPATIONS) + ["אחר"]
    occ_label_now = next((label for label, occ in OCCUPATIONS.items() if occ == d.get("occupation")),
                         "אחר" if d.get("occupation") else occ_labels[0])
    with st.form(form_key):
        st.markdown('<div class="qsection">👤 פרטים אישיים</div>', unsafe_allow_html=True)
        full_name = st.text_input("שם מלא", d.get("full_name", ""), max_chars=60)
        c1, c2, c3 = st.columns(3)
        age = c1.number_input("גיל", 18, 80, d.get("age") or 32)
        earners = c2.selectbox("מספר מפרנסים", [1, 2], index=_index([1, 2], d.get("earners"), 1))
        children = c3.number_input("מספר ילדים", 0, 15, d.get("children") or 0)

        st.markdown('<div class="qsection">💼 תעסוקה והכנסה</div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        occ_label = c1.selectbox("עיסוק או תחום לימוד", occ_labels, index=_index(occ_labels, occ_label_now))
        occ_other = c2.text_input("אם אחר, מה העיסוק?",
                                  d.get("occupation", "") if occ_label_now == "אחר" else "")
        c1, c2, c3 = st.columns(3)
        employment = c1.selectbox("סוג העסקה", list(EMPLOYMENT_HE), format_func=EMPLOYMENT_HE.get,
                                  index=_index(list(EMPLOYMENT_HE), d.get("employment_type")))
        seniority = c2.number_input("ותק בעבודה הנוכחית (שנים)", 0, 50, d.get("seniority_years") or 3)
        income = c3.number_input("הכנסה נטו של משק הבית (₪ לחודש)", 1000, 300_000, d.get("net_income") or 18000,
                                 step=500)
        obligations = st.number_input("החזרים חודשיים על הלוואות קיימות (₪, 0 = אין)", 0, 300_000,
                                      d.get("monthly_obligations") or 0, step=100,
                                      help="הלוואות רכב, הלוואות צרכניות וכו'. נכנסים לחישוב עומס ההחזר.")
        outlook = st.radio("איך ההכנסה תשתנה ב-5 השנים הקרובות?", list(OUTLOOK_HE),
                           format_func=OUTLOOK_HE.get, horizontal=True,
                           index=_index(list(OUTLOOK_HE), d.get("income_outlook"), 1))

        st.markdown('<div class="qsection">🏡 הנכס והמימון</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        price = c1.number_input("מחיר הדירה (₪)", 100_000, 30_000_000, d.get("property_price") or 1_800_000,
                                step=50_000)
        equity = c2.number_input("הון עצמי (₪)", 0, 30_000_000,
                                 d["equity"] if d.get("equity") is not None else 600_000, step=10_000)
        dwelling = c3.selectbox("סוג הדירה", list(DWELLING_HE), format_func=DWELLING_HE.get,
                                index=_index(list(DWELLING_HE), d.get("dwelling_type")))

        st.markdown('<div class="qsection">🎯 מטרות והעדפות</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        years = c1.number_input("תקופה רצויה (שנים)", 1, 30, d.get("goal_years") or 25)
        max_payment = c2.number_input("החזר חודשי מקסימלי (₪, 0 = ללא)", 0, 200_000,
                                      d.get("goal_max_payment") or 0, step=100)
        early = c3.number_input("פירעון מוקדם צפוי בעוד (שנים, 0 = ללא)", 0, 30, d.get("goal_early_repay_year") or 0)
        tolerance = st.radio("כמה מפריעות לך תנודות בהחזר החודשי?", list(TOLERANCE_HE),
                             format_func=TOLERANCE_HE.get, horizontal=True,
                             index=_index(list(TOLERANCE_HE), d.get("volatility_tolerance"), 1))
        low_cpi = st.checkbox("חשש מאינפלציה (הצמדה למדד)", bool(d.get("goal_low_cpi")))
        plans = st.text_area("ספר/י בקצרה על התוכניות שלך ל-5 השנים הקרובות", d.get("plans_text", ""), max_chars=500)
        submitted = st.form_submit_button("המשך לאישור", use_container_width=True)

    if not submitted:
        return None
    answers = dict(
        full_name=full_name.strip(), age=int(age), earners=int(earners), children=int(children),
        occupation=(occ_other.strip() if occ_label == "אחר" else OCCUPATIONS[occ_label]),
        employment_type=employment, seniority_years=int(seniority), net_income=int(income),
        monthly_obligations=int(obligations),
        income_outlook=outlook, property_price=int(price), equity=int(equity),
        dwelling_type=dwelling, goal_years=int(years),
        goal_max_payment=int(max_payment) or None, goal_early_repay_year=int(early) or None,
        volatility_tolerance=tolerance, goal_low_cpi=bool(low_cpi), plans_text=plans)
    problems = intake.validate(answers)
    if problems:
        st.error("יש לתקן: " + " · ".join(problems))
        return None
    return answers


def intake_page() -> None:
    hero("שאלון ללקוח חדש", "ממלאים יחד עם הלקוח,", "והסוכן עושה את השאר.",
         "אחרי האישור הסוכן מנתח את התשובות, כולל התוכניות שהלקוח כתב, וממליץ על תמהיל.", small=True)
    st.warning("זו סימולציה אקדמית ומה שנשמר גלוי לכל המשתמשים באתר. "
               "אין להזין שם אמיתי, תעודת זהות או פרטים פיננסיים אמיתיים.", icon="⚠️")
    answers = questionnaire_form("intake")
    if answers:
        st.session_state.new_client = answers

    # Requirement 5: confirm before writing.
    answers = st.session_state.new_client
    if answers:
        st.info(f'לשמור לקוח חדש: {answers["full_name"]}, גיל {answers["age"]}, הכנסה {answers["net_income"]:,} ₪, '
                f'הלוואה {answers["property_price"] - answers["equity"]:,} ₪?')
        if intake.age_warning(answers):
            st.warning(intake.age_warning(answers))
        c1, c2 = st.columns(2)
        if c1.button("✅ אשר ושמור", use_container_width=True):
            r = intake.add_client(answers)
            st.session_state.new_client = None
            st.session_state.saved_client = r.get("client_id") and (r["client_id"], r["full_name"])
            if "error" in r:
                st.error(r["error"])
            st.rerun()
        if c2.button("❌ בטל", use_container_width=True):
            st.session_state.new_client = None
            st.rerun()

    saved = st.session_state.saved_client
    if saved:
        cid, name = saved
        st.success(f"{name} נשמר/ה עם מספר לקוח {cid}.")
        if st.button(f"🔍 נתח את {name} (לקוח {cid}) עכשיו", use_container_width=True):
            new_conversation()
            st.session_state.queued = f"נתח את {name} (לקוח {cid}) והמלץ על תמהיל."
            st.session_state.saved_client = None
            st.session_state.switch_to = CHAT   # applied before the radio widget is created
            st.rerun()


# ---------- existing clients ----------
def clients_page() -> None:
    clients_list()
    rates_editor()


def clients_list() -> None:
    hero("", "הלקוחות", "הקיימים.", "חיפוש לפי שם או מספר לקוח. בחירת שורה מציגה את כל פרטי השאלון.", small=True)
    try:
        rows = tools._read_csv("clients.csv")
    except OSError:
        st.error("לא ניתן לקרוא את רשימת הלקוחות כרגע.")
        return
    growth = tools._growth()
    query = st.text_input("חיפוש", placeholder="שם או מספר לקוח", label_visibility="collapsed").strip()
    if query:
        rows = ([r for r in rows if r["client_id"] == query] if query.isdigit()
                else tools.find_clients_by_name(rows, query))
    if not rows:
        st.info("לא נמצא לקוח מתאים.")
        return

    def money(v: str) -> str:
        return f"{int(v):,}" if v else "חסר"

    table = pd.DataFrame([{
        "מספר לקוח": int(r["client_id"]), "שם מלא": r["full_name"], "גיל": int(r["age"]) if r["age"] else None,
        "עיסוק": growth.get(r["occupation"], {}).get("label_he") or r["occupation"],
        "הכנסה נטו (₪)": money(r["net_income"]), "סכום הלוואה (₪)": money(r["loan_amount"]),
        "תקופה רצויה": f'{r["goal_years"]} שנים' if r["goal_years"] else "",
        "סוג הדירה": DWELLING_HE.get(r["dwelling_type"], r["dwelling_type"])} for r in rows])
    event = st.dataframe(table, hide_index=True, use_container_width=True, key="clients_table",
                         on_select="rerun", selection_mode="single-row")
    st.caption(f"{len(rows)} לקוחות · בחרו שורה כדי לראות את הפרטים")

    picked = event.selection.rows
    if not picked:
        return
    p = tools.get_client_profile(int(table.iloc[picked[0]]["מספר לקוח"]))
    if "error" in p:
        st.error("לא ניתן לקרוא את פרטי הלקוח.")
        return
    details = [("גיל", p["age"]), ("מפרנסים", p["earners"]), ("ילדים", p["children"]),
               ("עיסוק", p["occupation_he"] or p["occupation"]),
               ("סוג העסקה", EMPLOYMENT_HE.get(p["employment_type"], p["employment_type"])),
               ("ותק (שנים)", p["seniority_years"]),
               ("הכנסה נטו", f'₪{p["net_income"]:,}' if p["net_income"] else "חסר"),
               ("החזרים קיימים", f'₪{p["monthly_obligations"]:,}' if p["monthly_obligations"] else "אין"),
               ("צפי הכנסה", OUTLOOK_HE.get(p["income_outlook"], p["income_outlook"])),
               ("מחיר הדירה", f'₪{p["property_price"]:,}' if p["property_price"] else "חסר"),
               ("הון עצמי", f'₪{p["equity"]:,}' if p["equity"] is not None else "חסר"),
               ("סכום הלוואה", f'₪{p["loan_amount"]:,}' if p["loan_amount"] else "חסר"),
               ("סוג הדירה", DWELLING_HE.get(p["dwelling_type"], p["dwelling_type"])),
               ("תקופה רצויה", f'{p["goal_years"]} שנים' if p["goal_years"] else "לא צוין"),
               ("החזר מקסימלי", f'₪{p["goal_max_payment"]:,}' if p["goal_max_payment"] else "ללא"),
               ("פירעון מוקדם", f'בעוד {p["goal_early_repay_year"]} שנים' if p["goal_early_repay_year"] else "ללא"),
               ("תנודות בהחזר", TOLERANCE_HE.get(p["volatility_tolerance"], p["volatility_tolerance"])),
               ("חשש מהצמדה למדד", "כן" if p["goal_low_cpi"] else "לא")]
    chips = "".join(f'<div style="flex:1 1 150px;padding:6px 10px;border-radius:10px;background:rgba(0,0,0,.04)">'
                    f'<div style="font-size:.8rem;opacity:.7">{k}</div><div style="font-weight:600">{v}</div></div>'
                    for k, v in details)
    with st.container(border=True):
        st.markdown(f'#### 👤 {p["full_name"]} · לקוח {p["client_id"]}')
        st.markdown(f'<div style="display:flex;flex-wrap:wrap;gap:8px">{chips}</div>', unsafe_allow_html=True)
        st.markdown(f'**התוכניות של הלקוח:** {p["plans_text"] or "לא נכתבו"}')
        if p["missing_fields"]:
            st.warning("חסרים בשאלון: " + ", ".join(p["missing_fields"]))
        if intake.age_warning(p):
            st.warning(intake.age_warning(p))
        c1, c2 = st.columns(2)
        if c1.button(f'🔍 נתח את {p["full_name"]} (לקוח {p["client_id"]})', use_container_width=True):
            new_conversation()
            analyze(p["client_id"], p["full_name"])
            st.rerun()
        if c2.button("✏️ עריכת פרטים", key="edit_open", use_container_width=True):
            st.session_state.edit_client = p["client_id"]
            st.session_state.edit_pending = None

        history = intake.proposals_for(p["client_id"])
        st.markdown("**היסטוריית הצעות שנשמרו**")
        if history:
            st.dataframe(pd.DataFrame([{
                "תאריך": h["saved_at"].replace("T", " ")[:16],
                "החלופה שנבחרה": ALT_LABEL.get(h["alternative"], h["alternative"]),
                "המלצת הכלי": ALT_LABEL.get(h["recommended"], h["recommended"] or "אין"),
                "הערת היועץ": h["advisor_note"]} for h in history]), hide_index=True, use_container_width=True)
        else:
            st.caption("עוד לא נשמרה הצעה ללקוח הזה.")

    if st.session_state.edit_client == p["client_id"]:
        edit_client(p)


def edit_client(p: dict) -> None:
    """Edit one client's questionnaire; the change is written only after "אשר"."""
    st.markdown(f'#### ✏️ עריכת הפרטים של {p["full_name"]}')
    answers = questionnaire_form(f'edit_{p["client_id"]}', p)
    if answers:
        st.session_state.edit_pending = answers
    pending = st.session_state.edit_pending
    if not pending:
        if st.button("סגירת העריכה", key="edit_close"):
            st.session_state.edit_client = None
            st.rerun()
        return
    st.info(f'לשמור את השינויים עבור {pending["full_name"]} (לקוח {p["client_id"]})?')
    if intake.age_warning(pending):
        st.warning(intake.age_warning(pending))
    c1, c2 = st.columns(2)
    if c1.button("✅ אשר ושמור", key="edit_save", use_container_width=True):
        r = intake.update_client(p["client_id"], pending)
        st.session_state.edit_pending = None
        if "error" in r:
            st.error(r["error"])
        else:
            st.session_state.edit_client = None
            st.toast("הפרטים עודכנו.")
            st.rerun()
    if c2.button("❌ בטל", key="edit_cancel", use_container_width=True):
        st.session_state.edit_pending = None
        st.session_state.edit_client = None
        st.rerun()


RATE_COLUMNS = {"track": "מסלול", "ltv_max": "שיעור מימון עד", "years_max": "תקופה עד (שנים)",
                "annual_rate": "ריבית שנתית"}


def rates_editor() -> None:
    """The rate table by track, loan-to-value and term. The advisor updates it when bank rates change."""
    with st.expander("📈 טבלת הריביות (לפי מסלול, שיעור מימון ותקופה)"):
        table = tools._rate_table()
        if not table:
            st.info("אין טבלת ריביות: הכלים משתמשים בריבית הבסיס של כל מסלול.")
            return
        labels = {t: info["label_he"] for t, info in tools._tracks().items()}
        df = pd.DataFrame([{"track": labels.get(r["track"], r["track"]), "ltv_max": r["ltv_max"],
                            "years_max": r["years_max"], "annual_rate": r["annual_rate"] * 100} for r in table])
        st.caption("ריבית באחוזים. הנתונים מדומים לצורך הסימולציה. שינוי חל על כל ניתוח חדש.")
        edited = st.data_editor(
            df.rename(columns=RATE_COLUMNS), hide_index=True, use_container_width=True, key="rates_table",
            disabled=[RATE_COLUMNS["track"], RATE_COLUMNS["ltv_max"], RATE_COLUMNS["years_max"]],
            column_config={RATE_COLUMNS["ltv_max"]: st.column_config.NumberColumn(format="percent"),
                           RATE_COLUMNS["annual_rate"]: st.column_config.NumberColumn(
                               min_value=0.0, max_value=20.0, step=0.05, format="%.2f%%")})
        new_rates = [round(float(v) / 100, 4) for v in edited[RATE_COLUMNS["annual_rate"]]]
        changed = [i for i, (r, v) in enumerate(zip(table, new_rates)) if abs(r["annual_rate"] - v) > 1e-9]
        if not changed:
            return
        st.info(f"לשמור {len(changed)} שינויים בטבלת הריביות?")
        c1, c2 = st.columns(2)
        if c1.button("✅ אשר ושמור", key="rates_save", use_container_width=True):
            r = intake.save_rates([{**row, "annual_rate": v} for row, v in zip(table, new_rates)])
            st.session_state.pop("rates_table", None)
            if "error" in r:
                st.error(r["error"])
            else:
                st.toast("טבלת הריביות עודכנה.")
                st.rerun()
        if c2.button("❌ בטל", key="rates_cancel", use_container_width=True):
            st.session_state.pop("rates_table", None)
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


# One fixed color per track, the same in every chart (track order as in tracks.csv).
TRACK_COLORS = {"פריים": "#4C78A8", "קבועה לא צמודה": "#54A24B",
                "קבועה צמודה": "#F58518", "משתנה כל 5 שנים צמודה": "#B279A2"}


def client_card(result: dict) -> None:
    """Who the analysis is for: the build_mix inputs the advisor should check first."""
    rp = result.get("risk_profile") or {}
    items = [("הכנסה נטו", f'₪{result["net_income_now"]:,}'), ("סכום הלוואה", f'₪{result["loan_amount"]:,}'),
             ("תקופה", f'{result["years"]} שנים'),
             ("שיעור מימון", f'{result["ltv"]:.0%} · {DWELLING_HE.get(result.get("dwelling_type"), "")}')]
    if result.get("monthly_obligations"):
        items.append(("החזרים קיימים", f'₪{result["monthly_obligations"]:,}'))
    if result.get("age_at_end"):
        items.append(("גיל בסוף ההלוואה", result["age_at_end"]))
    if rp:
        items.append(("פרופיל סיכון", f'{ALT_LABEL[rp["preferred"]]} ({rp["score"]} נקודות)'))
    chips = "".join(f'<div style="flex:1 1 130px;padding:6px 10px;border-radius:10px;background:rgba(0,0,0,.04)">'
                    f'<div style="font-size:.8rem;opacity:.7">{k}</div><div style="font-weight:600">{v}</div></div>'
                    for k, v in items)
    with st.container(border=True):
        st.markdown(f'#### 👤 {result.get("full_name") or "לקוח"} · לקוח {result["client_id"]}')
        st.markdown(f'<div style="display:flex;flex-wrap:wrap;gap:8px">{chips}</div>', unsafe_allow_html=True)


def mix_chart(alts: list[dict]) -> None:
    """100% stacked bars: the share of each track in each alternative."""
    data = pd.DataFrame([{"חלופה": ALT_LABEL[a["name"]], "מסלול": t["label_he"], "חלק": t["share"],
                          "סכום": t["amount"], "ריבית": t["annual_rate"], "החזר": t["monthly_payment"]}
                         for a in alts for t in a["tracks"]])
    chart = alt.Chart(data).mark_bar().encode(
        y=alt.Y("חלופה:N", sort=[ALT_LABEL[a["name"]] for a in alts], title=None),
        x=alt.X("חלק:Q", stack="normalize", axis=alt.Axis(format="%"), title="חלק מההלוואה"),
        color=alt.Color("מסלול:N", scale=alt.Scale(domain=list(TRACK_COLORS), range=list(TRACK_COLORS.values())),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["חלופה", "מסלול", alt.Tooltip("חלק:Q", format=".0%"), alt.Tooltip("סכום:Q", format=",.0f"),
                 alt.Tooltip("ריבית:Q", format=".2%"), alt.Tooltip("החזר:Q", format=",.0f")],
    ).properties(height=alt.Step(34))
    st.caption("הרכב המסלולים בכל חלופה")
    st.altair_chart(chart, use_container_width=True)


def amortization(result: dict, key: str) -> None:
    """Yearly repayment schedule of one alternative, a chart, and the client PDF."""
    alts = result["alternatives"]
    names = [a["name"] for a in alts]
    with st.expander("📅 לוח סילוקין וסיכום PDF ללקוח"):
        name = st.radio("חלופה", names, format_func=ALT_LABEL.get, horizontal=True, key=f"amort_{key}",
                        index=_index(names, result.get("recommended")))
        a = alts[names.index(name)]
        schedule = tools.amortization_schedule(a, result["years"])
        data = pd.DataFrame([{"שנה": r["year"], "חלק": part, "סכום": r[field]}
                             for r in schedule for part, field in (("קרן", "principal"), ("ריבית", "interest"))])
        chart = alt.Chart(data).mark_bar().encode(
            x=alt.X("שנה:O"), y=alt.Y("סכום:Q", title="תשלום בשנה (₪)", axis=alt.Axis(format=",.0f")),
            color=alt.Color("חלק:N", scale=alt.Scale(domain=["קרן", "ריבית"], range=["#13A36B", "#F5B800"]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["שנה", "חלק", alt.Tooltip("סכום:Q", format=",.0f")])
        st.caption("כמה מהתשלום בכל שנה הולך לקרן וכמה לריבית (לפי הריבית היום, ללא הצמדה למדד)")
        st.altair_chart(chart, use_container_width=True)
        st.dataframe(pd.DataFrame([{"שנה": r["year"], "שולם בשנה (₪)": f'{r["paid"]:,}',
                                    "ריבית (₪)": f'{r["interest"]:,}', "קרן (₪)": f'{r["principal"]:,}',
                                    "יתרה בסוף השנה (₪)": f'{r["balance"]:,}'} for r in schedule]),
                     hide_index=True, use_container_width=True)
        st.download_button("📄 הורדת סיכום PDF ללקוח", proposal_pdf.build_pdf(result, name),
                           file_name=f'mix_{result["client_id"]}_{name}.pdf', mime="application/pdf",
                           key=f"pdf_{key}", use_container_width=True)


def render_mix(result: dict, key: str = "0") -> None:
    alts = result.get("alternatives") or []
    if not alts:
        return
    client_card(result)
    # One card per alternative; the tool's recommendation is highlighted. The full table stays below.
    cols = st.columns(len(alts))
    for col, a in zip(cols, alts):
        col.markdown(alt_card(a, a["name"] == result.get("recommended")), unsafe_allow_html=True)
    mix_chart(alts)

    rows = [{
        "חלופה": ALT_LABEL[a["name"]] + (" ⭐" if a["name"] == result.get("recommended") else ""),
        "החזר חודשי (₪)": f'{a["payment_now"]:,}',
        "עומס היום": f'{MARKS[a["criteria"]["payment_now"]]} {a["pti_now"]:.1%}',
        "בעוד 5 שנים": f'{MARKS[a["criteria"]["payment_in_5_years"]]} {a["pti_in_5_years"]:.1%}',
        "עליית ריבית": f'{MARKS[a["criteria"]["rate_rise"]]} {a["pti_after_shock"]:.1%}',
        "עלות כוללת (₪)": f'{MARKS[a["criteria"]["total_cost"]]} {a["total_interest"]:,}',
        "תקינה": "✔" if a["valid"] else "✘",
    } for a in alts]
    tracks = [{"חלופה": ALT_LABEL[a["name"]], "מסלול": t["label_he"], "חלק": f'{t["share"]:.0%}',
               "סכום (₪)": f'{t["amount"]:,}', "ריבית": f'{t["annual_rate"]:.2%}',
               "החזר חודשי (₪)": f'{t["monthly_payment"]:,}', "תקופה (שנים)": result["years"]}
              for a in alts for t in a["tracks"]]
    with st.expander("טבלה מלאה"):
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        st.caption("פירוט המסלולים")
        st.dataframe(pd.DataFrame(tracks), hide_index=True, use_container_width=True)
        st.caption(f'הריביות מטבלת הריביות, לפי שיעור מימון {result["ltv"]:.0%} ותקופה של {result["years"]} שנים.')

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
        amortization(result, key)
        return
    lines = alt.Chart(data).mark_line(point=True).encode(
        x=alt.X("שנה:Q", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("עומס החזר:Q", axis=alt.Axis(format="%"), scale=alt.Scale(zero=False)),
        color=alt.Color("חלופה:N", legend=alt.Legend(orient="top")))
    limits = pd.DataFrame({"y": [0.40, 0.50], "גבול": ["אזהרה 40%", "תקרה 50%"]})
    # Same axis title on every layer: otherwise Altair merges the field name "y" into the shared title.
    limit_y = alt.Y("y:Q", title="עומס החזר")
    rules = alt.Chart(limits).mark_rule(strokeDash=[6, 4], color="gray").encode(y=limit_y)
    labels = alt.Chart(limits).mark_text(align="left", dy=-6, color="gray").encode(
        y=limit_y, text="גבול:N", x=alt.value(4))
    st.caption("עומס ההחזר (החזר חודשי ÷ הכנסה צפויה) לאורך השנים, לפי צפי ההכנסה של הלקוח"
               + (", כולל החזרים קיימים" if result.get("monthly_obligations") else ""))
    st.altair_chart(lines + rules + labels, use_container_width=True)
    amortization(result, key)


def analysis_key(result: dict) -> str:
    """Identity of a build_mix result: same client and same numbers means the same analysis."""
    return json.dumps({k: result.get(k) for k in ("client_id", "recommended", "alternatives")},
                      ensure_ascii=False, sort_keys=True)


def analyze(cid: int, name: str) -> None:
    """Queue an analysis question for one client and open the chat."""
    st.session_state.queued = f"נתח את {name} (לקוח {cid}) והמלץ על תמהיל."
    go(CHAT)


def candidates_table(candidates: list[dict], msg_index: int, step_index: int) -> None:
    """Several clients match the name: show them as a table, with one button per client."""
    st.caption("נמצאו כמה לקוחות בשם הזה:")
    st.dataframe(pd.DataFrame([{"מספר לקוח": c["client_id"], "שם מלא": c["full_name"], "גיל": c["age"],
                                "הכנסה נטו (₪)": f'{c["net_income"]:,}' if c["net_income"] else "חסר",
                                "סכום הלוואה (₪)": f'{c["loan_amount"]:,}' if c["loan_amount"] else "חסר"}
                               for c in candidates]), hide_index=True)
    cols = st.columns(min(len(candidates), 4))
    for n, c in enumerate(candidates):
        cols[n % len(cols)].button(f'{c["full_name"]} (לקוח {c["client_id"]})', key=f"pick_{msg_index}_{step_index}_{n}",
                                   on_click=analyze, args=(c["client_id"], c["full_name"]),
                                   use_container_width=True)


def render_steps(steps: list[dict], shown: set[str], msg_index: int) -> None:
    """Tool steps of one answer. A build_mix analysis already shown earlier in the conversation
    (a follow-up question about the same client) is not repeated: it stays behind a toggle,
    so the advisor sees only the answer. A changed analysis (e.g. a rate shock) is shown in full."""
    for i, s in enumerate(steps):
        with st.expander(f'🔧 {s["tool"]}'):
            st.write("ארגומנטים:")
            st.code(json.dumps(s["args"], ensure_ascii=False, indent=2), language="json")
            st.write("תוצאה:")
            st.code(json.dumps(s["result"], ensure_ascii=False, indent=2), language="json")
        if s["tool"] == "get_client_profile" and s["result"].get("candidates"):
            candidates_table(s["result"]["candidates"], msg_index, i)
        if s["tool"] == "build_mix" and "error" not in s["result"]:
            key = analysis_key(s["result"])
            if key not in shown:
                shown.add(key)
                render_mix(s["result"], f"{msg_index}_{i}")
            elif st.toggle("הצג ניתוח מלא", key=f"full_{msg_index}_{i}"):
                render_mix(s["result"], f"{msg_index}_{i}")


def render_message(m: dict, shown: set[str], msg_index: int) -> None:
    with st.chat_message(m["role"]):
        if m.get("steps"):
            render_steps(m["steps"], shown, msg_index)
        if m.get("error"):
            st.warning(m["content"])
        else:
            st.markdown(m["content"])
            computed = agent.recommendation_mismatch(m["content"], m.get("steps", []))
            if computed:
                st.warning(f"שימו לב: לפי החישוב של הכלים החלופה המומלצת היא **{computed}**, "
                           "ולא מה שכתוב בתשובה. הכרטיס המודגש למעלה נכון.")
        if m.get("fallback_model"):
            st.caption(f'המודל שנבחר לא היה זמין (מגבלת בקשות או תקלה אצל הספק). ענה: {m["fallback_model"]}')


def chat_page() -> None:
    if not st.session_state.messages and not st.session_state.queued:
        hero("", "תמהיל משכנתא מותאם ללקוח,", "על בסיס אפיון מעמיק.", "")
        with st.container(key="cta"):
            st.button("התחילו שאלון ללקוח חדש ←", on_click=go, args=(INTAKE,))
        how_it_works()
    shown: set[str] = set()
    for n, m in enumerate(st.session_state.messages):
        render_message(m, shown, n)

    # Requirement 2: example questions.
    clicked = None
    if not st.session_state.messages and not st.session_state.queued:
        st.markdown('<div class="section">או שאלו על <span>לקוח קיים</span></div>', unsafe_allow_html=True)
        cols = st.columns(2)
        for i, q in enumerate(EXAMPLES):
            if cols[i % 2].button(q, key=f"ex{i}", use_container_width=True):
                clicked = q

    # Requirement 5: confirm before write.
    pending = st.session_state.pending
    if pending:
        a = pending["args"]
        who = tools.get_client_profile(a.get("client_id")).get("full_name") or "לקוח"
        st.info(f'לשמור עבור {who} (לקוח {a.get("client_id")}) את החלופה '
                f'"{ALT_LABEL.get(a.get("alternative"), a.get("alternative"))}" '
                f'עם ההערה: "{a.get("advisor_note", "")}"?')
        c1, c2 = st.columns(2)
        if c1.button("✅ אשר", use_container_width=True):
            shown = [s for m in st.session_state.messages for s in m.get("steps", [])]
            saved = agent.execute_pending(pending, agent.last_analysis(shown, a.get("client_id")))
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
                earlier = [s for m in st.session_state.messages for s in m.get("steps", [])]
                r = agent.run_agent(history, model=model, fallback=True, earlier_steps=earlier)
            except Exception:  # never show a traceback
                r = {"answer": "אירעה תקלה לא צפויה. נסו שוב או בחרו מודל אחר.", "steps": [],
                     "error": "unexpected", "pending_action": None}
        used = r.get("model")
        st.session_state.messages.append({"role": "assistant", "content": r["answer"],
                                          "steps": r["steps"], "error": r["error"],
                                          "fallback_model": used if used and used != model else None})
        st.session_state.pending = r["pending_action"]
        st.rerun()


if st.session_state.mode == INTAKE:
    intake_page()
elif st.session_state.mode == CLIENTS:
    clients_page()
else:
    chat_page()

st.markdown('<div class="app-footer">סימולציה אקדמית: נתונים סינתטיים וכללים מפושטים לפי הוראה 329 של בנק ישראל. '
            'אינו ייעוץ פיננסי. ההחלטה תמיד של היועץ.<br>'
            'פרויקט בקורס מודלי שפה וסוכנים ממוחשבים, אוניברסיטת אריאל · '
            '<a href="https://github.com/Eli39603/mortgage-agent" target="_blank">קוד ב-GitHub</a></div>',
            unsafe_allow_html=True)
