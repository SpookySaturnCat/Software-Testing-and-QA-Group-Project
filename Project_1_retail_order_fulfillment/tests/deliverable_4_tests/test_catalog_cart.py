"""Catalog, product detail and cart: FR-01 to FR-07, D3 TC-BVA-03/04, D4 TC-01 to TC-03, TC-06."""
import re
import pytest


def names(html):
    return re.findall(r'<h3><a href="/product/\d+">([^<]+)</a></h3>', html)


@pytest.mark.req("FR-01", "D4 TC-01")
def test_search_by_sku_fragment(anon):
    """Searching '200' finds the two products whose SKU contains 200."""
    assert sorted(names(anon.get("/?q=200").get_data(as_text=True))) == ["Clearance Tee", "USB-C Dock"]


@pytest.mark.req("FR-01", "D4 TC-02")
def test_search_by_name(anon):
    """Searching 'hoodie' finds Campus Hoodie only."""
    assert names(anon.get("/?q=hoodie").get_data(as_text=True)) == ["Campus Hoodie"]


@pytest.mark.req("FR-01", "D4 TC-03")
def test_clearing_filter_shows_all_active_products(anon):
    """The unfiltered catalog lists all 5 seeded products."""
    assert len(names(anon.get("/").get_data(as_text=True))) == 5


@pytest.mark.req("FR-01")
def test_category_filter(anon):
    """Category 'apparel' shows only apparel products."""
    assert sorted(names(anon.get("/?category=apparel").get_data(as_text=True))) == ["Campus Hoodie", "Clearance Tee"]


@pytest.mark.req("FR-01")
def test_inactive_products_hidden(anon, db):
    """A product set inactive disappears from the catalog and its page returns 404."""
    db.ex("UPDATE products SET active=0 WHERE sku='SU-100'")
    assert "Notebook Pack" not in names(anon.get("/").get_data(as_text=True))
    assert anon.get("/product/5").status_code == 404


@pytest.mark.req("FR-02")
def test_catalog_paginates_20_per_page(anon, db):
    """With 30 active products the first catalog page shows exactly 20."""
    for i in range(25):
        db.ex("INSERT INTO products(sku,name,category,price,active) VALUES(?,?,?,?,1)", (f"PG-{i:02d}", f"Page Item {i:02d}", "supplies", 1.0))
    assert len(names(anon.get("/").get_data(as_text=True))) == 20


@pytest.mark.req("FR-02")
def test_catalog_order_is_deterministic(anon, db):
    """Two identical requests return products in the same order (name order)."""
    a = names(anon.get("/").get_data(as_text=True)); b = names(anon.get("/").get_data(as_text=True))
    assert a == b == sorted(a)


@pytest.mark.req("FR-03", "BR-04")
def test_product_detail_fields(anon):
    """Product page shows SKU, name, category, description, price, total available and each warehouse."""
    html = anon.get("/product/1").get_data(as_text=True)
    for text in ("EL-100", "Wireless Keyboard", "electronics", "Compact wireless keyboard", "$49.99", "12 total available", "STB", "SAV"):
        assert text in html


@pytest.mark.req("FR-04")
def test_one_cart_per_customer(login, db):
    """Adding two different products uses one cart."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"}); c.post("/cart/add/3", data={"qty": "1"})
    assert db.count("carts", "user_id=1") == 1 and db.count("cart_items") == 2


@pytest.mark.req("FR-05", "TC-BVA-03", "D4 TC-08")
@pytest.mark.parametrize("qty", ["0", "-3"])
def test_cart_rejects_zero_and_negative_quantity(login, db, qty):
    """Updating a cart line to 0 or a negative number is refused; the line keeps quantity 1."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "1"})
    c.post("/cart/item/1", data={"qty": qty})
    assert db.one("SELECT qty FROM cart_items WHERE id=1")["qty"] == 1


@pytest.mark.req("FR-05", "TC-BVA-04", "D4 TC-06")
def test_cart_rejects_more_than_available(login, db):
    """Adding 35 Campus Hoodies when 20 are available is refused or capped at 20."""
    c = login("alex"); c.post("/cart/add/3", data={"qty": "35"})
    row = db.one("SELECT qty FROM cart_items WHERE product_id=3")
    assert row is None or row["qty"] <= 20


@pytest.mark.req("FR-05", "TC-BVA-04")
def test_cart_accepts_exactly_available(login, db):
    """Adding exactly the available quantity (20 hoodies) is allowed."""
    c = login("alex"); c.post("/cart/add/3", data={"qty": "20"})
    assert db.one("SELECT qty FROM cart_items WHERE product_id=3")["qty"] == 20


@pytest.mark.req("FR-05")
def test_cart_rejects_non_integer_quantity(login):
    """A quantity of 'abc' gets a controlled response, not a server error."""
    c = login("alex")
    assert c.post("/cart/add/1", data={"qty": "abc"}).status_code < 500


@pytest.mark.req("FR-05")
def test_cart_rejects_unknown_product(login, db):
    """Adding product 999 (does not exist) stores nothing."""
    login("alex").post("/cart/add/999", data={"qty": "1"})
    assert db.count("cart_items", "product_id=999") == 0


@pytest.mark.req("FR-06", "D4 TC-06")
def test_cart_subtotal(login):
    """2 keyboards ($49.99) + 1 hoodie ($42.00) shows subtotal $141.98."""
    c = login("alex"); c.post("/cart/add/1", data={"qty": "2"}); c.post("/cart/add/3", data={"qty": "1"})
    assert "Subtotal: $141.98" in c.get("/cart").get_data(as_text=True)


@pytest.mark.req("FR-07")
def test_customer_can_select_saved_address(login):
    """Alex's saved Home address is offered at checkout."""
    assert "Home - Statesboro, GA" in login("alex").get("/cart").get_data(as_text=True)


@pytest.mark.req("FR-07", "D4 TC-17")
def test_customer_can_create_address(login, db):
    """A customer can add a delivery address (some route accepts a new address)."""
    c = login("jamie")
    created = False
    for path in ("/addresses", "/address", "/addresses/new", "/account/addresses"):
        c.post(path, data={"label": "Work", "line1": "1 Main St", "city": "Savannah", "state": "GA", "zip": "31401", "tax_rate": "0.07"})
        if db.count("addresses", "user_id=2") > 1:
            created = True; break
    assert created, "no route creates an address"
