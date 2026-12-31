"""Builds the made-up store week used by the demo, the tests and the README pictures.

Every name, area and order here is invented. Real orders never belong in this repository.
Run it again after changing the numbers: python sample_data/make_sample.py
"""

from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO_DATE = date(2026, 11, 14)

# name, unit, category, price, usual quantity per order, how today compares with usual
PRODUCTS = [
    ("Lacatan", "kg", "Fruits", 155, 1.6, 2.1),
    ("Mangga hinog", "kg", "Fruits", 150, 1.2, 1.7),
    ("Papaya", "kg", "Fruits", 70, 1.5, 0.9),
    ("Kamatis", "kg", "Vegetables", 85, 0.9, 1.6),
    ("Sibuyas (pula)", "kg", "Vegetables", 120, 0.7, 0.45),
    ("Kang Kong", "tali", "Vegetables", 25, 2, 1.0),
    ("Patatas", "kg", "Vegetables", 110, 1.0, 1.0),
    ("Repolyo", "kg", "Vegetables", 80, 0.9, 0.5),
    ("Itlog (large)", "tray", "Food", 270, 1, 1.0),
]
CUSTOMERS = [
    ("Maria Clara", "Phase 1"),
    ("Juan Dela Cruz", "P2"),
    ("Crispin B.", "3"),
    ("Basilio S.", "Phase 3"),
    ("Aling Nena", "Riverside"),
    ("Walk-in Customer", "Walk-in"),
    ("Walk-in Customer", "Walk-in"),
]


def build() -> tuple[list[dict], list[dict]]:
    rng = random.Random(14)
    products = [
        {"id": f"p{i}", "name": n, "unit": u, "category": c, "price": p}
        for i, (n, u, c, p, _, _) in enumerate(PRODUCTS, start=1)
    ]
    orders: list[dict] = []
    for days_ago in range(7, -1, -1):
        day = DEMO_DATE - timedelta(days=days_ago)
        today = days_ago == 0
        for n in range(12):
            customer, address = CUSTOMERS[n % len(CUSTOMERS)]
            items = []
            for k in range(3):
                name, unit, _, price, usual, trend = PRODUCTS[(n * 2 + k * 4) % len(PRODUCTS)]
                qty = usual * rng.uniform(0.85, 1.15) * (trend if today else 1)
                qty = round(qty, 3) if unit == "kg" else max(1, round(qty))
                items.append({"name": name, "unit": unit, "price": price, "quantity": qty})
            total = sum(round(i["price"] * i["quantity"] + 1e-9, 2) for i in items)
            raw_total = f"{total:.2f}"
            if today and n == 4:
                raw_total = f"{total + 40:.2f}"  # typed wrong at the counter
            if today and n in (2, 8):
                raw_total = f"{total - 0.0000000001:.10f}"  # the rounding dust browsers leave
            hour = 8 + n
            orders.append(
                {
                    "id": f"demo-{day:%m%d}-{n + 1:02d}",
                    "created_at": f"{day.isoformat()}T{hour:02d}:15:00+08:00",
                    "raw_date": day.isoformat(),
                    "display_date": f"{day.month}/{day.day}/{day.year}",
                    "time": f"{(hour - 1) % 12 + 1:02d}:15 {'AM' if hour < 12 else 'PM'}",
                    "customer_name": customer,
                    "address": address,
                    "status": "Pending" if today and n in (9, 10) else "Delivered",
                    "order_type": "pos",
                    "total": raw_total,
                    "items": json.dumps(items, ensure_ascii=False),
                }
            )
    return products, orders


def main() -> None:
    products, orders = build()
    (HERE / "products.json").write_text(
        json.dumps(products, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (HERE / "orders.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(orders[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(orders)


if __name__ == "__main__":
    main()
