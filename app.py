"""Streamlit UI for the mortgage-mix agent (assignment section 6: 8 UI requirements).

Run:  streamlit run app.py
"""

import json

import altair as alt
import pandas as pd
import streamlit as st

import agent

MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "baidu/ernie-5.5-flash-preview:free",
]
EXAMPLES = [
    "לקוח 104 רוצה לסיים את המשכנתא תוך 18 שנה. אילו מסלולים כדאי לו?",
    "לקוחה 117 לא רוצה החזר חודשי מעל 5,500 ₪. איזה תמהיל מתאים לה?",
    "לקוח 104 מצפה לסכום גדול בעוד 5 שנים ורוצה לפרוע אז חלק מהמשכנתא. אילו מסלולים מאפשרים זאת בלי עמלה גבוהה?",
    "לקוחה 117 חוששת מאינפלציה. איזה תמהיל יקטין את החשיפה שלה למדד?",
    "מה יקרה לחלופה המומלצת של לקוח 104 אם הריבית תעלה ב-3%?",
]
MARKS = {"ok": "✔", "warn": "⚠", "fail": "✘", None: ""}
ALT_LABEL = {"conservative": "שמרנית", "balanced": "מאוזנת", "flexible": "גמישה"}

st.set_page_config(page_title="יועץ תמהיל משכנתא", page_icon="🏠", layout="wide")

# Requirement 8: Hebrew, right-to-left.
st.markdown("""
<style>
.stApp, .stMarkdown, .stChatMessage, .stButton, .stAlert, [data-testid="stSidebar"] {direction: rtl; text-align: right;}
[data-testid="stTable"], [data-testid="stDataFrame"], [data-testid="stVegaLiteChart"], pre, code {direction: ltr;}
</style>
""", unsafe_allow_html=True)


def new_conversation() -> None:
    st.session_state.messages = []
    st.session_state.pending = None


if "messages" not in st.session_state:
    new_conversation()

# ---------- sidebar: requirement 6 (model picker) + 1 (new conversation) ----------
with st.sidebar:
    st.header("הגדרות")
    model = st.selectbox("מודל", MODELS, index=0)
    if st.button("🆕 שיחה חדשה", use_container_width=True):
        new_conversation()
        st.rerun()
    st.caption("סימולציה אקדמית: נתונים סינתטיים וכללים מפושטים לפי הוראה 329 של בנק ישראל. "
               "אינו ייעוץ פיננסי. ההחלטה תמיד של היועץ.")
    st.caption("האפליקציה רצה בשכבה חינמית: אחרי זמן ללא שימוש היא נרדמת, "
               "והטעינה הראשונה עשויה לקחת כדקה.")

st.title("🏠 יועץ תמהיל משכנתא")
st.write("שאלו על לקוח אחד ועל המטרה שלו. הסוכן יציע 3 חלופות, ימליץ על אחת ויסביר. ההחלטה שלכם.")


# ---------- rendering helpers: requirement 3 (tool expander) + 4 (tables/charts) ----------
def render_mix(result: dict) -> None:
    alts = result.get("alternatives") or []
    if not alts:
        return
    rows = [{
        "חלופה": ALT_LABEL[a["name"]] + (" ⭐" if a["name"] == result.get("recommended") else ""),
        "החזר חודשי (₪)": f'{a["payment_now"]:,}',
        "עומס היום": f'{MARKS[a["criteria"]["payment_now"]]} {a["pti_now"]:.1%}',
        "בעוד 5 שנים": f'{MARKS[a["criteria"]["payment_in_5_years"]]} {a["pti_in_5_years"]:.1%}',
        "עליית ריבית": f'{MARKS[a["criteria"]["rate_rise"]]} {a["pti_after_shock"]:.1%}',
        "עלות כוללת (₪)": f'{MARKS[a["criteria"]["total_cost"]]} {a["total_interest"]:,}',
        "תקינה": "✔" if a["valid"] else "✘",
    } for a in alts]
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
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


for m in st.session_state.messages:
    render_message(m)

# ---------- requirement 2: example questions ----------
clicked = None
if not st.session_state.messages:
    st.write("שאלות לדוגמה:")
    for i, q in enumerate(EXAMPLES):
        if st.button(q, key=f"ex{i}", use_container_width=True):
            clicked = q

# ---------- requirement 5: confirm before write ----------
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

# ---------- requirement 1 + 7: chat, spinner, friendly errors ----------
question = st.chat_input("שאלה על לקוח...") or clicked
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    with st.spinner("הסוכן עובד על זה..."):
        try:
            r = agent.run_agent(history, model=model)
        except Exception:  # never show a traceback
            r = {"answer": "אירעה תקלה לא צפויה. נסו שוב או בחרו מודל אחר.", "steps": [],
                 "error": "unexpected", "pending_action": None}
    st.session_state.messages.append({"role": "assistant", "content": r["answer"],
                                      "steps": r["steps"], "error": r["error"]})
    st.session_state.pending = r["pending_action"]
    st.rerun()
