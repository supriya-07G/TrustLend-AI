"""Run against the local Vite server in demo mode."""
from shutil import which
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which("chromium"))
    for width in (375, 1300):
        page = browser.new_page(viewport={"width": width, "height": 850}, has_touch=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(error))
        page.set_default_timeout(8000)
        page.goto("http://127.0.0.1:5173")
        page.locator(".simulation").wait_for()
        for role in ("lender", "borrower", "admin", "auditor"):
            page.get_by_label("Switch demo role").select_option(role)
            page.locator(".visual." + role).wait_for()
            page.locator("canvas").tap(position={"x": 80, "y": 60})
            page.get_by_label("Pause animation").click()
            page.get_by_label("Resume animation").click()
            for tab in ("Applications", "Activity", "Home"):
                page.locator("nav").get_by_text(tab, exact=True).click()
                assert page.evaluate("document.documentElement.scrollWidth") <= width, (role, tab, width)
            print("PASS", width, role)
        assert not errors, errors
        page.close()
    browser.close()
