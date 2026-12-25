import re
from html import escape

import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

import logic
from agent import KB, Session, build_agent

st.set_page_config(page_title="Saffron Courtyard", page_icon="🍛", layout="centered")

st.markdown(
    """
<style>
.stApp, [data-testid="stHeader"], [data-testid="stBottom"] > div {background: #fff8ea;}
[data-testid="stSidebar"] {background: #fdefd0;}
[data-testid="stChatMessage"] *, [data-testid="stSidebar"] :is(p, li, span, h2, h3), [data-testid="stHeader"] * {color: #3b1f14;}
.stButton button {background: #fffdf8; color: #7a1f1f;}
.stButton button p {color: #7a1f1f;}
[data-testid="stChatInput"] div {background: #fffdf8;}
[data-testid="stChatInput"] textarea {color: #3b1f14; caret-color: #3b1f14;}
[data-testid="stChatInput"] textarea::placeholder {color: #8a6d5a;}
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700&display=swap');
.hero {background: linear-gradient(135deg, #7a1f1f, #b7410e 60%, #e8960c); border-radius: 18px;
       padding: 28px 24px; text-align: center; margin-bottom: 18px; box-shadow: 0 8px 24px #7a1f1f40;}
.hero h1 {font-family: 'Playfair Display', serif; color: #fff8ea; margin: 0; padding: 0; font-size: 2.4rem;}
.hero p {color: #ffe9bd; margin: 6px 0 0;}
[data-testid="stChatMessage"] {background: #fffdf8; border: 1px solid #f0d9a8; border-radius: 14px;}
[data-testid="stSidebar"] {border-right: 3px solid #e8960c;}
.item {display: flex; justify-content: space-between; gap: 8px; padding: 4px 0;
       border-bottom: 1px dashed #d9b36c; font-size: .9rem;}
.item b {white-space: nowrap; color: #000 !important;}
.stButton button {width: 100%; border-radius: 999px; border: 1px solid #b7410e;}
</style>
<div class="hero">
  <h1>🍛 Saffron Courtyard</h1>
  <p>Dum biryani &amp; desi favourites, delivered in Karachi</p>
</div>
""",
    unsafe_allow_html=True,
)


def menu_items():
    """Read item names from the knowledge base lines that contain a menu code."""
    items = {}
    for line in KB.splitlines():
        for code in logic.MENU:
            if code in items or not re.search(rf"\b{code}\b", line):
                continue
            name = re.sub(rf"\b{code}\b", "", line)
            name = re.sub(r"(Rs\.?|PKR)\s*[\d,]+", "", name, flags=re.I)
            name = re.sub(rf"\b{logic.MENU[code]:,}\b|\b{logic.MENU[code]}\b", "", name)
            parts = [p.strip(" -*:.–—") for p in name.split("|")]
            items[code] = next((p for p in parts if p), code)
    return items


with st.sidebar:
    st.header("📜 Menu")
    names = menu_items()
    st.markdown(
        "".join(
            f'<div class="item"><span>{escape(names.get(code, code))}</span><b>Rs {price:,}</b></div>'
            for code, price in logic.MENU.items()
        ),
        unsafe_allow_html=True,
    )
    st.subheader("🛵 Delivery")
    st.markdown("\n".join(
        f"- {a.upper() if a in ('dha', 'pechs') else a.title()}: Rs {f}" for a, f in logic.FEES.items()
    ))
    st.caption("Minimum order Rs 800")
    st.subheader("🕒 Timings")
    st.markdown("Delivery: 12:00 pm – 10:15 pm  \nFriday: from 2:00 pm")

s = st.session_state
if "session" not in s:
    s.session, s.history, s.chat = Session(), [], []

AVATARS = {"user": "🧑", "assistant": "👨‍🍳"}


def show(role, text):
    st.chat_message(role, avatar=AVATARS[role]).markdown(text)


quick = None
actions = {
    "🍛 Menu": "Show me the menu",
    "🛵 Order": "I want to place an order",
    "🪑 Book table": "I want to book a table",
    "📝 Complaint": "I have a complaint",
}
for col, (label, message) in zip(st.columns(len(actions)), actions.items()):
    if col.button(label):
        quick = message

show("assistant", "Assalam o alaikum! What would you like today?")
for role, text in s.chat:
    show(role, text)

typed = st.chat_input("Menu, order, booking ya complaint...")
if prompt := typed or quick:
    show("user", prompt)
    s.session.turn += 1
    s.session.ids = []
    try:
        with st.spinner("Checking with the kitchen..."):
            result = build_agent().run_sync(prompt, deps=s.session, message_history=s.history)
            s.history, reply = result.all_messages(), result.output
    except Exception as e:
        print(e)
        reply = "Sorry, kuch masla hua. Dobara try karein."
    reply += "".join(f"\n\n**{i}**" for i in s.session.ids)
    s.chat += [("user", prompt), ("assistant", reply)]
    show("assistant", reply)
