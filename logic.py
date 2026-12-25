import csv
import re
import uuid
from datetime import datetime, date, time, timedelta, timezone
from pathlib import Path

PKT = timezone(timedelta(hours=5))
DATA = Path(__file__).parent / "data"

FILES = {
    "orders": "order_id,name,email,address,items,quantity,total,status,created_at",
    "reservations": "reservation_id,name,email,date,start_time,party_size,table_no,status",
    "complaints": "complaint_id,order_id,description,status,created_at",
}

MENU = {
    "S1": 450, "S2": 550, "S3": 400, "S4": 950,
    "M1": 1400, "M2": 2600, "M3": 550, "M4": 700, "M5": 1250, "M6": 900, "M7": 1100,
    "B1": 500, "B2": 900, "B3": 950,
    "R1": 40, "R2": 180,
    "D1": 350, "D2": 300, "D3": 500,
    "K1": 350, "K2": 300, "K3": 150, "K4": 80,
}

FEES = {
    "clifton": 100,
    "dha": 150,
    "saddar": 200,
    "pechs": 250,
}

TABLES = {
    1: 2, 2: 2, 3: 2,
    4: 4, 5: 4, 6: 4, 7: 4,
    8: 6, 9: 6,
    10: 10,
}

# Areas outside delivery. Road or building names such as "Korangi Road" are allowed.
OUTSIDE = re.compile(
    r"\b(gulshan|gulistan|johar|jauhar|nazimabad|korangi|malir|landhi|orangi|surjani|lyari|"
    r"liaquatabad|federal b|fb area|north karachi|bahria|scheme 33)\b"
    r"(?![\w\s-]*\b(road|rd|apartments?|heights|tower|plaza|arcade|mansion|residency)\b)",
    re.I,
)


def now():
    return datetime.now(PKT).replace(tzinfo=None)


def rows(name):
    path = DATA / f"{name}.csv"
    if not path.exists():
        DATA.mkdir(exist_ok=True)
        path.write_text(FILES[name] + "\n", encoding="utf-8")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(name, row):
    rows(name)
    fieldnames = FILES[name].split(",")
    with (DATA / f"{name}.csv").open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fieldnames).writerow(row)


def new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:6].upper()}"


def check_person(name, email):
    if not name.strip():
        raise ValueError("Name is required.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email.strip()):
        raise ValueError("Invalid email.")


def opening(day):
    return time(14) if day.weekday() == 4 else time(12)


def price_order(name, email, address, area, items):
    check_person(name, email)
    t = now()
    if not (opening(t) <= t.time() <= time(22, 15)):
        raise ValueError("Delivery orders are closed right now.")
    fee = FEES.get(area.strip().lower())
    if fee is None:
        raise ValueError("We deliver only to Clifton, DHA, Saddar, PECHS.")
    if not address.strip() or not items:
        raise ValueError("Address and items are required.")
    if OUTSIDE.search(address):
        raise ValueError("This address looks outside Clifton, DHA, Saddar and PECHS.")
    for code, qty in items.items():
        if code not in MENU:
            raise ValueError(f"Unknown item code {code}.")
        if not (1 <= qty <= 20):
            raise ValueError("Quantity must be 1-20 per item.")
    subtotal = sum(MENU[c] * q for c, q in items.items())
    if subtotal < 800:
        raise ValueError(f"Minimum order is Rs 800 (current Rs {subtotal}).")
    return {
        "name": name.strip(),
        "email": email.strip(),
        "address": f"{address.strip()}, {area.strip()}",
        "items": "; ".join(f"{c} x{q}" for c, q in items.items()),
        "quantity": sum(items.values()),
        "total": subtotal + fee,
    }


def place_order(order):
    row = {
        "order_id": new_id("ORD"),
        **order,
        "status": "confirmed",
        "created_at": now().isoformat(timespec="seconds"),
    }
    save("orders", row)
    return row["order_id"]


def free_table(start, party):
    busy = set()
    for r in rows("reservations"):
        other = datetime.fromisoformat(f"{r['date']}T{r['start_time']}")
        if r["status"] == "confirmed" and abs(start - other) < timedelta(minutes=90):
            busy.add(int(r["table_no"]))
    fits = sorted((seats, no) for no, seats in TABLES.items() if seats >= party and no not in busy)
    return fits[0][1] if fits else None


def valid_slot(start):
    return (
        now() < start
        and start.date() <= now().date() + timedelta(days=30)
        and opening(start) <= start.time() <= time(21, 30)
    )


def reserve(name, email, day, start_time, party):
    check_person(name, email)
    if not (1 <= party <= 10):
        raise ValueError("Party size must be 1-10. Above 10, contact the manager.")
    start = datetime.combine(date.fromisoformat(day), time.fromisoformat(start_time))
    if not valid_slot(start):
        raise ValueError("Time is in the past, outside booking hours, or over 30 days ahead.")
    table = free_table(start, party)
    if table is None:
        options = [start + timedelta(minutes=m) for m in (-90, 90, 180)]
        ok = [s.strftime("%H:%M") for s in options if valid_slot(s) and free_table(s, party)]
        raise ValueError(f"No table free. Other times that day: {ok or 'none, try another date'}")
    rid = new_id("RES")
    save(
        "reservations",
        {
            "reservation_id": rid,
            "name": name.strip(),
            "email": email.strip(),
            "date": day,
            "start_time": start.strftime("%H:%M"),
            "party_size": party,
            "table_no": table,
            "status": "confirmed",
        },
    )
    return rid, table


def complain(order_id, description):
    order = next((r for r in rows("orders") if r["order_id"] == order_id.strip().upper()), None)
    if not order:
        raise ValueError("Order ID not found.")
    if now() - datetime.fromisoformat(order["created_at"]) > timedelta(hours=24):
        raise ValueError("Complaints must be made within 24 hours. Please contact the manager.")
    cid = new_id("CMP")
    save(
        "complaints",
        {
            "complaint_id": cid,
            "order_id": order["order_id"],
            "description": description.strip(),
            "status": "open",
            "created_at": now().isoformat(timespec="seconds"),
        },
    )
    return cid
