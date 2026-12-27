"""Logic tests (no AI, no internet). Run:  python tests/test_tools.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATA_DIR"] = tempfile.mkdtemp()   # never touches your real data/ folder
os.environ["NOW_OVERRIDE"] = "2030-01-07 10:00"  # Monday, 10:00 Pakistan time

import tools  # noqa: E402

passed = failed = 0


def check(label, condition):
    global passed, failed
    if condition:
        passed += 1
        print("PASS  " + label)
    else:
        failed += 1
        print("FAIL  " + label)


def at(text):
    os.environ["NOW_OVERRIDE"] = text


def order_args(**kw):
    base = {"name": "Ali Khan", "email": "ali@example.com",
            "address": "House 12, Street 5, Block 4 Clifton", "area": "Clifton",
            "items": [{"code": "M1", "quantity": 2}]}
    base.update(kw)
    return base


at("2030-01-07 15:00")  # Monday 15:00, open for delivery

# ---- orders
s = tools.new_state(); s["turn"] = 1; s["last_user_message"] = "2 chicken karahi"
r = tools.run_tool("prepare_order", order_args(), s)
check("order summary total = 2x1400 + 100 delivery = 2900", r["ok"] and r["total"] == 2900)
r = tools.run_tool("confirm_order", {}, s)
check("cannot confirm in the same message as the order", not r["ok"])
s["turn"] = 2; s["last_user_message"] = "no, change the address"
r = tools.run_tool("confirm_order", {}, s)
check("'no / change' is not a confirmation", not r["ok"])
s["turn"] = 3; s["last_user_message"] = "yes confirm"
r = tools.run_tool("confirm_order", {}, s)
check("confirmed order gets ORD-1001", r["ok"] and r["order_id"] == "ORD-1001")
check("order saved in CSV", len(tools._read("orders.csv")) == 1)
check("event recorded for the UI", any("ORD-1001" in e for e in s["events"]))

s2 = tools.new_state(); s2["turn"] = 1
check("invalid email rejected", not tools.run_tool("prepare_order", order_args(email="ali@@x"), s2)["ok"])
check("quantity 21 rejected", not tools.run_tool("prepare_order", order_args(items=[{"code": "R1", "quantity": 21}]), s2)["ok"])
check("below Rs 800 minimum rejected", not tools.run_tool("prepare_order", order_args(items=[{"code": "R1", "quantity": 2}]), s2)["ok"])
check("area not served (Gulshan) rejected", not tools.run_tool("prepare_order", order_args(area="Gulshan", address="Flat 3, Gulshan-e-Iqbal Block 7"), s2)["ok"])
check("item not on menu rejected", not tools.run_tool("prepare_order", order_args(items=[{"code": "Pizza", "quantity": 1}]), s2)["ok"])
at("2030-01-07 23:30")
check("order when closed (23:30) rejected", not tools.run_tool("prepare_order", order_args(), s2)["ok"])
at("2030-01-11 13:00")  # Friday
check("Friday 13:00 is closed (opens 14:00)", not tools.run_tool("prepare_order", order_args(), s2)["ok"])
at("2030-01-07 22:30")
check("after last delivery order (22:30) rejected", not tools.run_tool("prepare_order", order_args(), s2)["ok"])

# ---- cancel / status
at("2030-01-07 15:03")
check("order status needs the right email", not tools.run_tool("check_order_status", {"order_id": "ORD-1001", "email": "other@example.com"}, s)["ok"])
check("order status works with right email", tools.run_tool("check_order_status", {"order_id": "ord1001", "email": "ALI@example.com"}, s)["ok"])
at("2030-01-07 15:10")
check("cancel after 5 minutes refused", not tools.run_tool("cancel_order", {"order_id": "ORD-1001", "email": "ali@example.com"}, s)["ok"])
at("2030-01-07 15:00")
s3 = tools.new_state(); s3["turn"] = 1
tools.run_tool("prepare_order", order_args(name="Sara Ahmed", email="sara@example.com"), s3)
s3["turn"] = 2; s3["last_user_message"] = "haan confirm"
r = tools.run_tool("confirm_order", {}, s3)
check("second order gets ORD-1002", r["order_id"] == "ORD-1002")
at("2030-01-07 15:03")
check("cancel within 5 minutes works", tools.run_tool("cancel_order", {"order_id": "ORD-1002", "email": "sara@example.com"}, s3)["ok"])

# ---- complaints
at("2030-01-07 16:00")
check("complaint with wrong Order ID rejected", not tools.run_tool("record_complaint", {"order_id": "ORD-9999", "description": "Food was cold"}, s)["ok"])
r = tools.run_tool("record_complaint", {"order_id": "ORD-1001", "description": "The karahi arrived cold"}, s)
check("complaint with valid Order ID recorded (CMP-1001)", r["ok"] and r["complaint_id"] == "CMP-1001")
at("2030-01-09 16:00")
r = tools.run_tool("record_complaint", {"order_id": "ORD-1001", "description": "Still unhappy about it"}, s)
check("complaint older than 24h flagged late", r["ok"] and r["late_complaint"])

# ---- reservations
at("2030-01-07 10:00")
def res(**kw):
    base = {"name": "Ali Khan", "email": "ali@example.com", "date": "2030-01-08",
            "time": "19:00", "party_size": 3}
    base.update(kw)
    return tools.run_tool("make_reservation", base, tools.new_state())

r = res()
check("party of 3 gets smallest fitting table (4 seats, table 4)", r["ok"] and r["table_no"] == 4 and r["reservation_id"] == "RES-1001")
r = res(party_size=10, name="Big Party")
check("party of 10 gets private room (table 10)", r["ok"] and r["table_no"] == 10)
r = res(party_size=10, name="Double Booker")
check("DOUBLE BOOKING of table 10 refused", not r["ok"])
check("alternative times suggested", len(r.get("suggested_times", [])) > 0)
check("overlap 60 minutes later (20:00) refused", not res(party_size=10, time="20:00")["ok"])
check("90 minutes later (20:30) allowed", res(party_size=10, time="20:30")["ok"])
check("party of 11 sent to manager", not res(party_size=11)["ok"])
check("party of 0 rejected", not res(party_size=0)["ok"])
check("past date rejected", not res(date="2030-01-06")["ok"])
check("today but earlier time rejected", not res(date="2030-01-07", time="09:00")["ok"])
check("before opening (11:00 Monday) rejected", not res(time="11:00")["ok"])
check("Friday 13:00 rejected (opens 14:00)", not res(date="2030-01-11", time="13:00")["ok"])
check("Friday 14:00 accepted", res(date="2030-01-11", time="14:00")["ok"])
check("last start 21:30 accepted", res(time="21:30", party_size=2)["ok"])
check("21:45 rejected", not res(time="21:45")["ok"])
check("31 days ahead rejected", not res(date="2030-02-07")["ok"])
check("bad date format rejected", not res(date="08/01/2030")["ok"])
check("7:30 PM style time accepted", res(time="7:30 PM", date="2030-01-09")["ok"])
check("invalid email rejected for booking", not res(email="nope")["ok"])

# fill every 4-seat-or-bigger table at 18:00 on 2030-01-10 -> party of 4 has no table
for _ in range(7):
    res(date="2030-01-10", time="18:00", party_size=4)  # tables 4,5,6,7,8,9,10
r = res(date="2030-01-10", time="18:00", party_size=4)
check("fully booked slot refused with other times offered", not r["ok"] and len(r.get("suggested_times", [])) > 0)

# ---- cancel reservation
at("2030-01-08 18:00")
check("cancel less than 2 hours ahead refused", not tools.run_tool("cancel_reservation", {"reservation_id": "RES-1001", "email": "ali@example.com"}, {})["ok"])
at("2030-01-08 12:00")
check("cancel wrong email refused", not tools.run_tool("cancel_reservation", {"reservation_id": "RES-1001", "email": "x@example.com"}, {})["ok"])
check("cancel 7 hours ahead works", tools.run_tool("cancel_reservation", {"reservation_id": "RES-1001", "email": "ali@example.com"}, {})["ok"])

# ---- safety
r = tools.run_tool("prepare_order", order_args(name="=HYPERLINK(\"http://x\")"), tools.new_state())
check("spreadsheet formula in name is neutralised", r["ok"] and r["name"].startswith("'"))

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
