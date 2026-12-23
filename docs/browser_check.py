"""Run against a fresh, seeded lab. Creates a synthetic case and does not delete history."""

import getpass
import os
from pathlib import Path
import time
import secrets
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
password = os.getenv("EC_LAB_PASSWORD") or getpass.getpass("Administrator password: ")
url = os.getenv("EC_WEB", "http://127.0.0.1:5173")
offline = url.startswith("file:")
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
    page = browser.new_page(viewport={"width": 1366, "height": 850})
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def nav(name):
        page.locator("nav").get_by_text(name, exact=True).click()

    def field(name, value):
        page.locator(f'[name="{name}"]').fill(value)

    def login(name, pwd=password):
        if page.locator('[name="username"]').get_attribute("readonly") is None:
            field("username", name)
        field("password", pwd)
        click("Sign in")
        page.locator(".dashboard").wait_for()

    def modal():
        return page.locator("dialog[open]")

    def save_event():
        click("Save event")
        modal().wait_for(state="detached")

    page.goto(url)

    def snapshot(name):
        if os.getenv("EC_SHOTS"):
            page.evaluate("document.fonts.ready")
            page.screenshot(path=os.path.join(os.getenv("EC_SHOTS"), name + ".png"), full_page=True)

    page.locator("input[name=username]").wait_for()
    snapshot("signin")
    login("admin")
    expect(page.locator(".metric strong").first).to_have_text("3")
    snapshot("home")
    page.get_by_label("Activity date range").select_option("14")
    expect(page.locator(".chart-day")).to_have_count(14)
    click("Switch theme")
    expect(page.locator("html")).to_have_class("dark")
    click("Switch theme")
    print("PASS  Login, dashboard date range and theme")
    page.get_by_role("link", name="Add user").click()
    uname = "member" + str(int(time.time()))
    first = secrets.token_urlsafe(18)
    second = secrets.token_urlsafe(18)
    third = secrets.token_urlsafe(18)
    field("full_name", "Lab Reviewer")
    field("username", uname)
    field("email", uname + "@example.test")
    field("password", first)
    page.locator("select[name=role]").select_option("ANALYST")
    click("Create account")
    edit = "Edit " + uname
    page.get_by_role("button", name=edit).wait_for()
    snapshot("users")
    click("Sign out")
    login(uname, first)
    assert not page.get_by_text("New case", exact=True).count()
    click("Change password")
    field("current_password", first)
    field("new_password", second)
    field("confirm", second)
    click("Update password")
    login(uname, second)
    click("Sign out")
    login("admin")
    nav("Users")
    click(edit)
    page.locator("select[name=is_active]").select_option("false")
    click("Save changes")
    page.get_by_text("Disabled", exact=True).first.wait_for()
    click("Sign out")
    field("username", uname)
    field("password", second)
    click("Sign in")
    expect(page.locator("[role=alert]")).to_contain_text("disabled")
    login("admin")
    nav("Users")
    click(edit)
    page.locator("select[name=is_active]").select_option("true")
    page.locator("select[name=role]").select_option("INVESTIGATOR")
    field("new_password", third)
    click("Save changes")
    modal().wait_for(state="detached")
    click("Sign out")
    login(uname, third)
    assert not page.locator("nav").get_by_text("Users", exact=True).count()
    print(
        "PASS  Add user, password change, disabled login, reactivation, password reset and role change"
    )
    page.get_by_role("link", name="New case").click()
    code = f"LAB-{int(time.time())}"
    field("case_number", code)
    field("title", "Controlled handover")
    click("Create case")
    page.get_by_role("heading", name="Controlled handover").wait_for()
    click("Edit case")
    field("title", "Updated handover")
    click("Save changes")
    page.get_by_role("heading", name="Updated handover").wait_for()
    for status in ["ARCHIVED", "OPEN"]:
        page.get_by_label("Update case status").select_option(status)
        click("Save status")
        expect(page.locator("main .badge").first).to_have_text(status.capitalize())
        expect(page.get_by_role("link", name="Register evidence")).to_have_count(
            int(status == "OPEN")
        )
    print("PASS  Edit, archive, block registration and reopen a case")
    page.get_by_role("link", name="Register evidence").click()
    page.locator("input[type=file]").set_input_files(ROOT / "samples" / "original.txt")
    field("source_device", "WS-07")
    field("acquisition_method", "Read-only export")
    field("acquisition_location", "Lab 04")
    field("description", "Synthetic session log for the exhibition")
    click("Register evidence")
    page.get_by_role("heading", name="original.txt").wait_for()
    expect(page.locator(".detail .badge").first).to_have_text("Pending")
    print("PASS  New case, registration, pending status")
    click("Record event")
    target = (
        page.locator("select[name=to_user_id] option")
        .filter(has_text="Hamza")
        .get_attribute("value")
    )
    page.locator("select[name=to_user_id]").select_option(target)
    field("reason", "Assign for review")
    save_event()
    page.get_by_text("#2 · Transferred", exact=True).wait_for()
    click("Record event")
    page.get_by_label("Event type").select_option("ACCESSED")
    field("reason", "Checked lab manifest")
    save_event()
    click("Record event")
    page.get_by_label("Event type").select_option("EXAMINED")
    field("tool_name", "Lab viewer")
    field("findings", "The file names device WS-07.")
    save_event()
    page.get_by_text("#4 · Examined", exact=True).wait_for()
    print("PASS  Transfer, access, examination and ordered timeline")
    click("Verify integrity")
    click("Run verification")
    modal().get_by_text("Hashes match", exact=True).wait_for()
    click("Done")
    for fname, status in [("original.txt", "Hashes match"), ("changed.txt", "Hash mismatch")]:
        click("Verify integrity")
        click("Compare a copy")
        modal().locator("input[type=file]").set_input_files(ROOT / "samples" / fname)
        click("Compare hashes")
        modal().get_by_text(status, exact=True).wait_for()
        click("Done")
        print(f"PASS  {fname} → {status}")
    expect(page.locator(".detail .badge").first).to_have_text("Verified")
    with page.expect_download() as dl:
        click("Download working copy")
    assert dl.value.path().read_bytes() == (ROOT / "samples" / "original.txt").read_bytes()
    print("PASS  Stored verification and byte-for-byte working copy")
    click("Export report")
    with page.expect_download() as dl:
        click("Download PDF")
    assert dl.value.path().read_bytes()[:4] == b"%PDF"
    click("Export report")
    modal().locator("select").select_option("JSON")
    with page.expect_download() as dl:
        click("Download JSON")
    import json

    assert "original.txt" in json.dumps(json.loads(dl.value.path().read_text()))
    nav("Reports")
    page.get_by_text("RPT-", exact=False).first.wait_for()
    nav("Audit trail")
    click("Verify chain")
    page.locator("main small[role=status]").wait_for()
    page.locator(".audit-chain button").last.click()
    expect(modal()).to_contain_text("HMAC-SHA256")
    click("Close")
    with page.expect_download() as dl:
        click("Audit report")
    import json

    assert json.loads(dl.value.path().read_text())["valid"]
    print("PASS  Forensic PDF, export history and verified audit JSON")
    click("Search workspace")
    modal().get_by_role("searchbox").fill(code)
    modal().get_by_text("original.txt", exact=True).click()
    page.get_by_role("heading", name="original.txt").wait_for()
    click("Sign out")
    login("admin")
    nav("Users")
    click(edit)
    page.locator("select[name=role]").select_option("AUDITOR")
    click("Save changes")
    modal().wait_for(state="detached")
    click("Sign out")
    login(uname, third)
    assert not page.get_by_role("link", name="Register evidence").count()
    assert not page.locator("nav").get_by_text("Users", exact=True).count()
    page.locator(".file-link").first.click()
    page.get_by_role("heading", name="Custody timeline").wait_for()
    assert not page.get_by_text("Record event").count()
    print("PASS  Workspace search, sign out and auditor view")
    page.set_viewport_size({"width": 390, "height": 844})
    for route in ["/", "/cases", "/evidence", "/audit", "/reports", "/custody", "/how-it-works"]:
        if offline:
            page.get_by_role("button", name="Menu", exact=True).click()
            page.locator("nav a[href='" + route + "']").click()
        else:
            page.goto(url + route)
        page.locator("main h1").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), route
    print("PASS  Phone viewport on seven pages")
    assert not errors, errors
    print("PASS  No uncaught browser errors")
    browser.close()
