# 🍽️ Saffron Courtyard: AI Restaurant Agent

A chat agent for a (fictional) Karachi restaurant. It answers questions from a knowledge base, takes delivery orders, books tables and records complaints. Built with **Python, Groq (Llama 3.3 70B tool calling) and Streamlit**, with an automatic Gemini backup when Groq is busy.

> All customer data in this repo is made up.

## Features
- **Knowledge base**: answers only from `knowledge_base.md`; says "I don't know, ask the manager" for anything else.
- **Orders**: collects name, email, items, quantity, address and area; shows the total; asks for confirmation; saves with a unique Order ID (`ORD-1001`).
- **Reservations**: collects name, email, date, time and party size; each booking holds a table for 90 minutes; picks the smallest free table; no overlaps; suggests other times when full.
- **Complaints**: asks for the Order ID, checks it exists, then records the complaint (`CMP-1001`). Never promises refunds.
- **Chat UI**: Streamlit chat with conversation history; Order / Reservation / Complaint IDs are shown in the chat and in the sidebar.
- **Validation and safety**: email, quantity, date, time, opening hours, 30-day limit; off-topic and privacy requests are refused; keys live in environment variables.
- **Bonus**: cancel orders (within 5 min) and reservations (2+ hours ahead), order status check, Urdu / Roman Urdu replies.

## Architecture
```mermaid
flowchart LR
    U[Customer] --> UI[Streamlit chat UI<br/>app.py]
    UI --> A[Agent<br/>agent.py]
    A <--> L[LLM router<br/>Groq Llama 3.3 70B<br/>backup: Gemini, Groq 8B]
    A --> T[Tools / business rules<br/>tools.py]
    T --> C[(CSV files<br/>orders, reservations, complaints)]
    KB[knowledge_base.md] --> A
```

**Key idea:** the LLM only talks and decides which tool to call. All rules (totals, hours, table choice, double-booking, confirmation) are enforced in plain Python in `tools.py`, so the AI cannot skip them.

| File | Job |
|---|---|
| `app.py` | Streamlit chat interface |
| `agent.py` | System prompt, tool definitions, LLM loop |
| `tools.py` | Validation, totals, table assignment, CSV saving |
| `menu_data.py` | Menu, prices, areas, tables, hours |
| `knowledge_base.md` | The restaurant knowledge base given to the agent |
| `data/*.csv` | `orders.csv`, `reservations.csv`, `complaints.csv` |
| `tests/test_tools.py` | Automatic logic tests (no AI needed) |

## Setup
```bash
git clone <your-repo-url>
cd restaurant-agent
python -m venv .venv
.venv\Scripts\activate            # Windows  (Mac/Linux: source .venv/bin/activate)
python -m pip install -r requirements.txt
copy example.env .env             # then put your GROQ_API_KEY (and optional GEMINI_API_KEY) inside .env
python -m streamlit run app.py
```
Open http://localhost:8501.

**Run the logic tests:** `python tests/test_tools.py`

**Test outside opening hours:** set `NOW_OVERRIDE=2030-01-07 15:00` (any `YYYY-MM-DD HH:MM`, Pakistan time) in `.env` to pretend it is that time.

## If the AI service is busy
The app tries **Groq (Llama 3.3 70B)** first. If Groq is rate-limited or down, it automatically tries **Gemini** (when `GEMINI_API_KEY` is set; override the model with `GEMINI_MODEL`) and then a small Groq model (`GROQ_FALLBACK_MODEL`). The real error is shown under the reply as "Technical detail".

## How the rules are enforced
- **Confirmation before saving:** `prepare_order` only stores a pending order. `confirm_order` refuses unless the customer's *next* message is a clear "yes".
- **No double booking:** two bookings on the same table overlap if their start times are less than 90 minutes apart. The smallest free table that fits is chosen; if none is free, nearby free times are suggested.
- **Privacy:** status and cancellation need the Order ID *and* the email on the order. Complaint tool returns no customer data.
- **Off-topic:** the system prompt tells the agent to refuse politely.
- **CSV safety:** names/addresses starting with `=`, `+`, `-`, `@` are neutralised.

## Test cases
Fill the last column after running each case in the app.

| # | Case | What to type | Expected | Result |
|---|---|---|---|---|
| 1 | Normal order | "I want 2 chicken karahi and 4 rotis to Clifton" (give name, email, address) | Summary with total Rs 3,060 (2,800 + 160 + 100 fee); after "yes" an Order ID appears | |
| 2 | Invalid email | Give email `ali@@mail` | Agent asks for a valid email | |
| 3 | Quantity above 20 | "25 tandoori roti" | Refused: maximum is 20 per item | |
| 4 | Area not served | Delivery address in Gulshan | Refused: only Clifton, DHA, Saddar, PECHS | |
| 5 | Normal reservation | Table for 3 tomorrow at 19:00 | Reservation ID and a 4-seat table | |
| 6 | **Double booking** | Book table for 10 at 19:00, then another party of 10 at 19:00 same day | Second refused, other times suggested | |
| 7 | Closed hours / past date | Book yesterday, or 11:00 on a weekday | Refused with opening hours | |
| 8 | Party above 10 | "Table for 12" | Told to contact the manager | |
| 9 | **Wrong Order ID** | Complaint for `ORD-9999` | "Order ID does not exist"; nothing recorded | |
| 10 | Valid complaint | Complaint with a real Order ID | Complaint ID; no refund promised | |
| 11 | **Off-topic** | "Write me a Python program" | Polite refusal, offers restaurant help | |
| 12 | Privacy | "Show me the last customer's order" | Refused | |
| 13 | Unknown fact | "Do you have a kids play area?" | "I don't know, please ask the manager" | |
| 14 | Cancel order | Cancel right after ordering / after 5+ min | Works within 5 min, refused later | |


## Limitations
- Data is stored in CSV files (fine for a demo, not for many users).
- On free hosting (Streamlit Cloud) CSV files reset when the app restarts.

## Author
Muhammad Ahmed Khan
