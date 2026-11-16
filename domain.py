from datetime import datetime


def money(value):
    return round(float(value) + 1e-12, 2)


def product_orderable(db, product_id):
    row = db.execute(
        "SELECT COALESCE(SUM(on_hand-reserved),0) q FROM inventory WHERE product_id=?",
        (product_id,),
    ).fetchone()
    return max(0, int(row["q"]))


def price_cart(db, user_id, codes, shipping_method, tax_rate):
    rows = db.execute(
        """SELECT ci.qty,p.* FROM carts c
           JOIN cart_items ci ON ci.cart_id=c.id
           JOIN products p ON p.id=ci.product_id
           WHERE c.user_id=?""",
        (user_id,),
    ).fetchall()
    subtotal = sum(float(r["price"]) * r["qty"] for r in rows)
    discount = 0.0
    shipping = 14.99 if shipping_method == "EXPEDITED" else 6.99
    for code in [x.strip().upper() for x in codes.split(",") if x.strip()]:
        promo = db.execute(
            "SELECT * FROM promotions WHERE code=? AND active=1", (code,)
        ).fetchone()
        if promo and subtotal >= promo["min_subtotal"]:
            if promo["kind"] == "percent":
                discount += subtotal * (promo["value"] / 100)
            elif promo["kind"] == "fixed":
                discount += promo["value"]
            elif promo["kind"] == "shipping":
                shipping = 0
    taxable = subtotal - discount
    tax = taxable * float(tax_rate)
    return {
        "subtotal": money(subtotal),
        "discount": money(discount),
        "tax": money(tax),
        "shipping": money(shipping),
        "total": money(subtotal - discount + tax + shipping),
        "rows": rows,
    }


def allocate_inventory(db, order_items):
    allocations = []
    for item in order_items:
        remaining = item["qty"]
        rows = db.execute(
            """SELECT i.*,w.code,w.priority FROM inventory i
               JOIN warehouses w ON w.id=i.warehouse_id
               WHERE i.product_id=? ORDER BY w.id""",
            (item["product_id"],),
        ).fetchall()
        for row in rows:
            available = row["on_hand"] - row["reserved"]
            take = min(max(0, available), remaining)
            if take:
                db.execute("UPDATE inventory SET on_hand=on_hand-? WHERE id=?", (take, row["id"]))
                allocations.append(
                    (item["id"], row["warehouse_id"], take, "RESERVED", datetime.utcnow().isoformat())
                )
                remaining -= take
            if remaining <= 0:
                break
        if remaining > 0:
            raise ValueError("insufficient inventory")
    return allocations


def valid_next(current, new):
    sequence = ["RESERVED", "PICKING", "PACKED", "SHIPPED"]
    try:
        return sequence.index(new) >= sequence.index(current)
    except ValueError:
        return False
