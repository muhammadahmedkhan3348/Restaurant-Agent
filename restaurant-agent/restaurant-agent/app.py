"""Streamlit chat UI for the Saffron Courtyard restaurant agent."""
import os

import streamlit as st
from dotenv import load_dotenv

from agent import LLMRouter, chat, new_state

load_dotenv()
st.set_page_config(page_title="Saffron Courtyard Assistant", page_icon="🍽️")


def get_secret(name):
    value = os.getenv(name)
    if value:
        return value
    try:  # Streamlit Cloud secrets
        return st.secrets[name]
    except Exception:
        return None


groq_key = get_secret("GROQ_API_KEY")
if not groq_key:
    st.error("GROQ_API_KEY is missing. Copy example.env to .env and add your key.")
    st.stop()

if "llm" not in st.session_state:
    st.session_state.llm = LLMRouter(groq_key, get_secret("GEMINI_API_KEY"))
    st.session_state.state = new_state()
    st.session_state.history = []     # what the model sees (text only)
    st.session_state.messages = []    # what the page shows (text + ID badges)
    st.session_state.ids = []         # every ID created in this chat

with st.sidebar:
    st.header("🍽️ Saffron Courtyard")
    st.caption("Block 4, Clifton, Karachi (fictional restaurant)")
    st.markdown("**I can help you:**\n- Ask about the menu, hours and delivery\n"
                "- Place a delivery order\n- Book a table\n- Record a complaint")
    st.subheader("Your IDs")
    if st.session_state.ids:
        for item in st.session_state.ids:
            st.success(item)
    else:
        st.caption("Order, reservation and complaint IDs will appear here.")
    if st.button("🔄 New chat"):
        for k in ("llm", "state", "history", "messages", "ids"):
            st.session_state.pop(k, None)
        st.rerun()

st.title("Saffron Courtyard Assistant")
if not st.session_state.messages:
    st.session_state.messages.append({
        "role": "assistant", "badges": [],
        "content": "Assalam o Alaikum! 👋 I can answer questions about our menu, take delivery "
                   "orders, book tables and record complaints. How can I help?"})

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        for badge in msg.get("badges", []):
            st.success(badge)

prompt = st.chat_input("Type your message...")
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt, "badges": []})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            reply, events = chat(st.session_state.llm, st.session_state.history,
                                 prompt, st.session_state.state)
        st.markdown(reply)
        for badge in events:
            st.success(badge)
        if st.session_state.state.get("last_error"):
            st.caption("Technical detail: " + st.session_state.state["last_error"])
    st.session_state.history.append({"role": "user", "content": prompt})
    st.session_state.history.append({"role": "assistant", "content": reply})
    st.session_state.messages.append({"role": "assistant", "content": reply, "badges": events})
    st.session_state.ids.extend(events)
    if events:
        st.rerun()  # refresh the sidebar so the new ID shows immediately
