"""Login, logout and role-based navigation: D4 TC-04, TC-05, TC-10/11 (server side), TC-12, TC-15, TC-18, TC-19,
D3 TC-SEC-01/02, NFR-03 route guards."""
import pytest
from conftest import ACCOUNTS


def nav(html):
    start = html.find("<nav>"); return html[start:html.find("</nav>", start)]


@pytest.mark.req("D4 TC-04")
def test_customer_login_nav(login):
    """Alex logs in: redirected to the catalog; nav shows Cart, My Orders, Logout (Alex Customer) and no staff links."""
    n = nav(login("alex").get("/").get_data(as_text=True))
    assert all(x in n for x in ("Cart", "My Orders", "Logout (Alex Customer)"))
    assert not any(x in n for x in ("Operations", "Inventory", "Returns", "Admin"))


@pytest.mark.req("D4 TC-12")
def test_admin_login_nav(login):
    """Admin nav shows Operations, Inventory, Returns, Admin and Logout (Avery Admin)."""
    n = nav(login("admin").get("/").get_data(as_text=True))
    assert all(x in n for x in ("Operations", "Inventory", "Returns", "Admin", "Logout (Avery Admin)"))


@pytest.mark.req("D4 TC-15")
def test_inventory_manager_login_nav(login):
    """Inventory manager nav shows Inventory and Logout (Indigo Inventory), not Operations/Returns/Admin."""
    n = nav(login("inventory").get("/").get_data(as_text=True))
    assert "Inventory" in n and "Logout (Indigo Inventory)" in n
    assert not any(x in n for x in ("Operations", "Returns", "Admin"))


@pytest.mark.req("D4 TC-05")
def test_logout(login):
    """After logout the nav shows Login and the cart redirects to the login page."""
    c = login("alex"); r = c.get("/logout")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert "Login" in nav(c.get("/").get_data(as_text=True))
    assert c.get("/cart").status_code == 302


@pytest.mark.req("D4 TC-10", "D4 TC-11", "TC-SEC-01")
@pytest.mark.parametrize("path", ["/cart", "/orders", "/ops/orders", "/inventory", "/support/returns", "/admin/dashboard"])
def test_protected_pages_redirect_after_logout(login, path):
    """After logout, protected pages redirect to /login (the server-side part of D4 TC-10/11)."""
    c = login("admin"); c.get("/logout")
    r = c.get(path)
    assert r.status_code == 302 and "/login" in r.headers["Location"]


@pytest.mark.req("D4 TC-18")
def test_wrong_password(anon):
    """Right email, wrong password ('studet'): 'Invalid credentials', no session."""
    r = anon.post("/login", data={"email": "alex@example.com", "password": "studet"})
    assert r.status_code == 200 and "Invalid credentials" in r.get_data(as_text=True)
    assert anon.get("/cart").status_code == 302


@pytest.mark.req("D4 TC-19")
def test_unknown_email(anon):
    """Unknown email (alex@yahoo.com): 'Invalid credentials'."""
    r = anon.post("/login", data={"email": "alex@yahoo.com", "password": "student"})
    assert "Invalid credentials" in r.get_data(as_text=True)


@pytest.mark.req("NFR-04")
def test_inactive_account_cannot_log_in(anon, db):
    """Deactivated account with correct password: 'Invalid credentials'."""
    db.ex("UPDATE users SET active=0 WHERE email='jamie@example.com'")
    r = anon.post("/login", data={"email": "jamie@example.com", "password": "student"})
    assert "Invalid credentials" in r.get_data(as_text=True)


@pytest.mark.req("NFR-03", "TC-SEC-02")
@pytest.mark.parametrize("who,path", [("alex", "/admin/dashboard"), ("alex", "/inventory"), ("alex", "/ops/orders"),
                                      ("alex", "/support/returns"), ("inventory", "/ops/orders"), ("fulfill", "/inventory"),
                                      ("support", "/inventory"), ("fulfill", "/admin/dashboard")])
def test_role_guards(login, who, path):
    """Each role gets 403 on pages outside its role."""
    assert login(who).get(path).status_code == 403
