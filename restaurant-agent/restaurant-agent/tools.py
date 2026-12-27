"""All business rules live here (validation, totals, table choice, CSV storage).

The LLM never writes to the CSV files itself and never calculates money or
checks availability. It only calls these functions, so the rules cannot be
skipped by clever user messages.
"""
import csv
import os
import re
from datetime import datetime, timedelta

from menu_data import (
    BOOKING_MINUTES, BOOK_AHEAD_DAYS, CANCEL_ORDER_MINUTES, CANCEL_RESERVATION_HOURS,
    COMPLAINT_HOURS, DELIVERY, LAST_DELIVERY_ORDER, LAST_RESERVATION_START, MAX_PARTY,
    MAX_QTY, MENU, MIN_ORDER, PKT, TABLES, opening_time,
)

ORDER_FIELDS = ["order_id", "name", "email", "address", "area", "items", "quantity",
                "delivery_fee", "total", "status", "created_at"]
RESERVATION_FIELDS = ["reservation_id", "name", "email", "date", "start_time",
                      "party_size", "table_no", "status", "created_at"]
COMPLAINT_FIELDS = ["complaint_id", "order_id", "description", "status", "created_at"]
FILES = {
    "orders.csv": ORDER_FIELDS,
    "reservations.csv": RESERVATION_FIELDS,
    "complaints.csv": COMPLAINT_FIELDS,
}

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
YES_WORDS = {"yes", "y", "yeah", "yep", "confirm", "confirmed", "ok", "okay", "sure",
             "haan", "han", "ji", "jee", "theek", "thik", "correct", "proceed", "done"}
NO_WORDS = {"no", "not", "nope", "dont", "don't", "cancel", "change", "nahi", "nahin",
            "wait", "stop", "wrong"}


def new_state():
    """Per-chat memory used only for the 'confirm before saving' rule."""
    return {"turn": 0, "pending_order": None, "last_user_message": "", "events": []}


# ---------------------------------------------------------------- helpers
def now():
    """Current Pakistan time. NOW_OVERRIDE='YYYY-MM-DD HH:MM' lets you test other times."""
    override = os.getenv("NOW_OVERRIDE")
    if override:
        return datetime.strptime(override.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=PKT)
    return datetime.now(PKT)


def _naive_now():
    return now().replace(tzinfo=None)


def _data_dir():
    return os.getenv("DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _path(filename):
    folder = _data_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, filename)
    if not os.path.exists(path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=FILES[filename]).writeheader()
    return path


def _read(filename):
    with open(_path(filename), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _append(filename, row):
    with open(_path(filename), "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=FILES[filename]).writerow(row)


def _rewrite(filename, rows):
    with open(_path(filename), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FILES[filename])
        writer.writeheader()
        writer.writerows(rows)


def _clean(text):
    """One line, trimmed, and safe if someone opens the CSV in Excel (formula injection)."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if text[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    return text


def _next_id(prefix, rows, key):
    numbers = []
    for row in rows:
        match = re.match(r"^%s-(\d+)$" % prefix, row.get(key, ""))
        if match:
            numbers.append(int(match.group(1)))
    return "%s-%d" % (prefix, (max(numbers) if numbers else 1000) + 1)


def _norm_id(value, prefix):
    cleaned = re.sub(r"\s+", "", str(value or "")).upper()
    match = re.match(r"^%s-?(\d+)$" % prefix, cleaned)
    return "%s-%s" % (prefix, match.group(1)) if match else cleaned


def _err(message, **extra):
    result = {"ok": False, "error": message}
    result.update(extra)
    return result


def _is_yes(text):
    words = re.findall(r"[a-z']+", str(text).lower())
    if any(w in NO_WORDS for w in words):
        return False
    return any(w in YES_WORDS for w in words)


def _parse_date(text):
    try:
        return datetime.strptime(str(text).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_time(text):
    text = str(text).strip().upper().replace(".", "")
    for fmt in ("%H:%M", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def _find_code(raw):
    """Accept a menu code (M1) or, as a fallback, a unique menu item name."""
    raw = str(raw or "").strip()
    if raw.upper() in MENU:
        return raw.upper()
    low = raw.lower()
    if not low:
        return None
    exact = [c for c, (n, _p) in MENU.items() if n.lower() == low]
    if len(exact) == 1:
        return exact[0]
    partial = [c for c, (n, _p) in MENU.items() if low in n.lower()]
    return partial[0] if len(partial) == 1 else None


def _order_hours_text(day):
    return "%s to 23:00 (last delivery order 22:15)" % opening_time(day).strftime("%H:%M")


def _verify_order(order_id, email):
    oid = _norm_id(order_id, "ORD")
    mail = str(email or "").strip().lower()
    for row in _read("orders.csv"):
        if row["order_id"] == oid and row["email"].lower() == mail:
            return row
    return None


# ----------------------------------------------------------------- orders
def prepare_order(args, state):
    name = _clean(args.get("name"))
    email = str(args.get("email") or "").strip()
    address = _clean(args.get("address"))
    area_text = str(args.get("area") or "").lower()

    if len(name) < 2:
        return _err("Please ask for the customer's name.")
    if not EMAIL_RE.match(email):
        return _err("That email address is not valid. Ask the customer for a correct email.")
    if len(address) < 8:
        return _err("Please ask for the full delivery address (house/flat, street, area).")

    current = now()
    t = current.time().replace(second=0, microsecond=0)
    if not (opening_time(current.date()) <= t <= LAST_DELIVERY_ORDER):
        return _err("We cannot take delivery orders right now. Hours today: %s."
                    % _order_hours_text(current.date()))

    # delivery area: use the area field, otherwise look in the address
    search = area_text if area_text.strip() else address.lower()
    area_key = next((k for k in DELIVERY if k in search), None)
    if area_key is None:
        return _err("We only deliver to Clifton, DHA, Saddar and PECHS.")
    area_name, fee, eta = DELIVERY[area_key]

    merged = {}
    for item in args.get("items") or []:
        if not isinstance(item, dict):
            return _err("Each item needs a menu code and a quantity.")
        code = _find_code(item.get("code"))
        if code is None:
            return _err("'%s' is not on our menu. Only menu items can be ordered." % item.get("code"))
        try:
            qty = int(float(item.get("quantity", 1)))
        except (TypeError, ValueError):
            return _err("Quantity must be a whole number.")
        if qty < 1:
            return _err("Quantity must be at least 1.")
        merged[code] = merged.get(code, 0) + qty
    if not merged:
        return _err("The order has no items.")
    for code, qty in merged.items():
        if qty > MAX_QTY:
            return _err("Maximum quantity is %d of any one item. Larger orders must be arranged "
                        "with the manager." % MAX_QTY)

    lines = []
    subtotal = 0
    for code, qty in merged.items():
        item_name, price = MENU[code]
        subtotal += price * qty
        lines.append({"code": code, "item": item_name, "quantity": qty,
                      "unit_price": price, "line_total": price * qty})
    if subtotal < MIN_ORDER:
        return _err("Minimum order is Rs %d before the delivery fee. The current subtotal is Rs %d."
                    % (MIN_ORDER, subtotal))

    total = subtotal + fee
    state["pending_order"] = {
        "name": name, "email": email, "address": address, "area": area_name,
        "lines": lines, "subtotal": subtotal, "fee": fee, "total": total,
        "turn": state.get("turn", 0),
    }
    return {
        "ok": True, "status": "awaiting_customer_confirmation",
        "name": name, "email": email, "address": address, "area": area_name,
        "lines": lines, "subtotal": subtotal, "delivery_fee": fee, "total": total,
        "estimated_delivery_time": eta,
        "instruction": "Show this summary to the customer and ask them to confirm. Do NOT call "
                       "confirm_order until the customer replies 'yes' in their NEXT message.",
    }


def confirm_order(args, state):
    pending = state.get("pending_order")
    if not pending:
        return _err("No order is waiting for confirmation. Collect the details and call "
                    "prepare_order first.")
    if state.get("turn", 0) <= pending["turn"]:
        return _err("The customer has not confirmed yet. Show the summary and wait for their reply.")
    if not _is_yes(state.get("last_user_message", "")):
        return _err("The customer's last message is not a clear confirmation. Ask them to reply "
                    "'yes' to confirm, or ask what they want to change.")

    current = now()
    t = current.time().replace(second=0, microsecond=0)
    if not (opening_time(current.date()) <= t <= LAST_DELIVERY_ORDER):
        state["pending_order"] = None
        return _err("Sorry, we stopped taking delivery orders. Hours today: %s."
                    % _order_hours_text(current.date()))

    rows = _read("orders.csv")
    order_id = _next_id("ORD", rows, "order_id")
    items_text = "; ".join("%s %s x%d" % (l["code"], l["item"], l["quantity"])
                           for l in pending["lines"])
    _append("orders.csv", {
        "order_id": order_id, "name": pending["name"], "email": pending["email"],
        "address": pending["address"], "area": pending["area"], "items": items_text,
        "quantity": sum(l["quantity"] for l in pending["lines"]),
        "delivery_fee": pending["fee"], "total": pending["total"],
        "status": "confirmed", "created_at": current.isoformat(timespec="seconds"),
    })
    state["pending_order"] = None
    state.setdefault("events", []).append("Order ID: %s (total Rs %d)" % (order_id, pending["total"]))
    return {"ok": True, "order_id": order_id, "total": pending["total"],
            "payment": "Cash on delivery", "note": "Orders can be cancelled within 5 minutes."}


def check_order_status(args, state):
    row = _verify_order(args.get("order_id"), args.get("email"))
    if row is None:
        return _err("I could not verify that Order ID with that email address.")
    return {"ok": True, "order_id": row["order_id"], "status": row["status"],
            "items": row["items"], "total": row["total"], "placed_at": row["created_at"]}


def cancel_order(args, state):
    row = _verify_order(args.get("order_id"), args.get("email"))
    if row is None:
        return _err("I could not verify that Order ID with that email address.")
    if row["status"] != "confirmed":
        return _err("This order is already %s." % row["status"])
    placed = datetime.fromisoformat(row["created_at"])
    if now() - placed > timedelta(minutes=CANCEL_ORDER_MINUTES):
        return _err("Orders can only be cancelled within %d minutes of confirmation. "
                    "Please contact the manager." % CANCEL_ORDER_MINUTES)
    rows = _read("orders.csv")
    for r in rows:
        if r["order_id"] == row["order_id"]:
            r["status"] = "cancelled"
    _rewrite("orders.csv", rows)
    return {"ok": True, "order_id": row["order_id"], "status": "cancelled"}


# ----------------------------------------------------------- reservations
def _overlaps(a, b):
    span = timedelta(minutes=BOOKING_MINUTES)
    return a < b + span and b < a + span


def _free_table(rows, start, party):
    """Smallest free table that fits the party, or None."""
    date_str = start.strftime("%Y-%m-%d")
    busy = set()
    for r in rows:
        if r["status"] != "confirmed" or r["date"] != date_str:
            continue
        other = datetime.strptime("%s %s" % (r["date"], r["start_time"]), "%Y-%m-%d %H:%M")
        if _overlaps(start, other):
            busy.add(int(r["table_no"]))
    for number, (seats, _loc) in sorted(TABLES.items(), key=lambda kv: (kv[1][0], kv[0])):
        if seats >= party and number not in busy:
            return number
    return None


def _suggest_times(rows, day, party, target):
    cur = datetime.combine(day, opening_time(day))
    last = datetime.combine(day, LAST_RESERVATION_START)
    current = _naive_now()
    found = []
    while cur <= last:
        if cur > current and _free_table(rows, cur, party) is not None:
            found.append(cur)
        cur += timedelta(minutes=30)
    found.sort(key=lambda c: abs((c - target).total_seconds()))
    return [c.strftime("%H:%M") for c in found[:3]]


def make_reservation(args, state):
    name = _clean(args.get("name"))
    email = str(args.get("email") or "").strip()
    if len(name) < 2:
        return _err("Please ask for the customer's name.")
    if not EMAIL_RE.match(email):
        return _err("That email address is not valid. Ask the customer for a correct email.")

    try:
        party = int(float(args.get("party_size")))
    except (TypeError, ValueError):
        return _err("Party size must be a whole number.")
    if party < 1:
        return _err("Party size must be at least 1.")
    if party > MAX_PARTY:
        return _err("Parties above %d must contact the manager. Tables are not joined." % MAX_PARTY)

    day = _parse_date(args.get("date"))
    if day is None:
        return _err("The date must be in YYYY-MM-DD format, for example 2030-01-15.")
    at = _parse_time(args.get("time"))
    if at is None:
        return _err("The time must look like 19:30 (24-hour clock).")

    start = datetime.combine(day, at)
    current = _naive_now()
    if start <= current:
        return _err("That date and time are in the past.")
    if start > current + timedelta(days=BOOK_AHEAD_DAYS):
        return _err("Bookings can be made up to %d days ahead." % BOOK_AHEAD_DAYS)
    opens = opening_time(day)
    if at < opens or at > LAST_RESERVATION_START:
        return _err("Reservations on that day can start between %s and %s (we close at 23:00)."
                    % (opens.strftime("%H:%M"), LAST_RESERVATION_START.strftime("%H:%M")))

    rows = _read("reservations.csv")
    table = _free_table(rows, start, party)
    if table is None:
        options = _suggest_times(rows, day, party, start)
        return _err("No table for %d people is free at %s on %s (each booking holds a table for "
                    "%d minutes)." % (party, at.strftime("%H:%M"), day.isoformat(), BOOKING_MINUTES),
                    suggested_times=options,
                    hint="Offer these times, or another date." if options else
                         "Nothing else is free that day. Offer another date.")

    reservation_id = _next_id("RES", rows, "reservation_id")
    _append("reservations.csv", {
        "reservation_id": reservation_id, "name": name, "email": email,
        "date": day.isoformat(), "start_time": at.strftime("%H:%M"), "party_size": party,
        "table_no": table, "status": "confirmed",
        "created_at": now().isoformat(timespec="seconds"),
    })
    seats, location = TABLES[table]
    end = start + timedelta(minutes=BOOKING_MINUTES)
    state.setdefault("events", []).append("Reservation ID: %s (table %d, %s %s)"
                                          % (reservation_id, table, day.isoformat(), at.strftime("%H:%M")))
    return {"ok": True, "reservation_id": reservation_id, "date": day.isoformat(),
            "start_time": at.strftime("%H:%M"), "end_time": end.strftime("%H:%M"),
            "table_no": table, "table_seats": seats, "location": location, "party_size": party,
            "note": "Table is held for 15 minutes after the start time. Cancel at least 2 hours ahead."}


def cancel_reservation(args, state):
    rid = _norm_id(args.get("reservation_id"), "RES")
    mail = str(args.get("email") or "").strip().lower()
    rows = _read("reservations.csv")
    match = next((r for r in rows if r["reservation_id"] == rid and r["email"].lower() == mail), None)
    if match is None:
        return _err("I could not verify that Reservation ID with that email address.")
    if match["status"] != "confirmed":
        return _err("This reservation is already %s." % match["status"])
    start = datetime.strptime("%s %s" % (match["date"], match["start_time"]), "%Y-%m-%d %H:%M")
    if start - _naive_now() < timedelta(hours=CANCEL_RESERVATION_HOURS):
        return _err("Reservations must be cancelled at least %d hours ahead. Please contact the "
                    "manager." % CANCEL_RESERVATION_HOURS)
    match["status"] = "cancelled"
    _rewrite("reservations.csv", rows)
    return {"ok": True, "reservation_id": rid, "status": "cancelled"}


# -------------------------------------------------------------- complaints
def record_complaint(args, state):
    oid = _norm_id(args.get("order_id"), "ORD")
    description = _clean(args.get("description"))
    order = next((r for r in _read("orders.csv") if r["order_id"] == oid), None)
    if order is None:
        return _err("That Order ID does not exist. Ask the customer to check it.")
    if len(description) < 10:
        return _err("Ask the customer to describe the problem in a little more detail.")

    placed = datetime.fromisoformat(order["created_at"])
    late = now() - placed > timedelta(hours=COMPLAINT_HOURS)
    rows = _read("complaints.csv")
    complaint_id = _next_id("CMP", rows, "complaint_id")
    _append("complaints.csv", {
        "complaint_id": complaint_id, "order_id": oid, "description": description,
        "status": "late - manager review" if late else "open",
        "created_at": now().isoformat(timespec="seconds"),
    })
    state.setdefault("events", []).append("Complaint ID: %s (order %s)" % (complaint_id, oid))
    return {"ok": True, "complaint_id": complaint_id, "order_id": oid,
            "late_complaint": late,
            "note": "A manager reviews complaints within 2 working days. Complaints should be made "
                    "within 24 hours of the order. Do not promise refunds, discounts or free items."}


TOOL_FUNCTIONS = {
    "prepare_order": prepare_order,
    "confirm_order": confirm_order,
    "check_order_status": check_order_status,
    "cancel_order": cancel_order,
    "make_reservation": make_reservation,
    "cancel_reservation": cancel_reservation,
    "record_complaint": record_complaint,
}


def run_tool(name, args, state):
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return _err("Unknown tool '%s'." % name)
    if not isinstance(args, dict):
        return _err("Tool arguments must be an object.")
    try:
        return func(args, state)
    except Exception as exc:  # never crash the chat because of one bad call
        return _err("Something went wrong while processing that request (%s)." % type(exc).__name__)
