"""Test authenticated portals against a fresh local API with demo inbox only."""
import os
import re
from shutil import which
from playwright.sync_api import sync_playwright

url = os.getenv("TRUSTLEND_URL", "http://127.0.0.1:5173")
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which("chromium"))
    for role, width in [("borrower", 375), ("lender", 1300), ("admin", 375), ("auditor", 1300)]:
        page = browser.new_page(viewport={"width": width, "height": 860})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda err: errors.append(err))
        page.goto(url + "/#lender")
        page.locator(".portal-grid").wait_for()
        assert not page.locator("select").count()
        page.locator(f'a[href="#/login/{role}"]').first.click()
        page.locator(".demo-acc").first.click()
        with page.expect_response("**/auth/demo-inbox/*") as inbox:
            page.locator('button[type="submit"]').click()
        page.locator("button.mail-row").click()
        body = inbox.value.json()["text"]
        code = re.search(r"\b[0-9]{6}\b", body).group()
        page.get_by_label("Digit 1").fill(code)
        page.locator(".sidebar").wait_for()
        assert not page.locator(".sidebar select").count()
        page.reload()
        page.locator(".sidebar").wait_for()
        assert role in page.locator(".page-head .eyebrow").inner_text().lower()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        if role == "borrower":
            page.goto(url + "/#/admin")
            page.locator(".forbidden").wait_for()
        if width < 820:
            page.get_by_label("Expand sidebar").click()
        page.get_by_label("Sign out").click()
        page.locator(".portal-grid").wait_for()
        assert not errors, errors
        print("PASS", role, width)
        page.close()
    browser.close()
