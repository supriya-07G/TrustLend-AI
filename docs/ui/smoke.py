import os
from playwright.sync_api import sync_playwright
from reportlab.pdfgen.canvas import Canvas

c = Canvas("sample.pdf")
c.drawString(100, 700, "Demo only - sample income 45000")
c.save()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=__import__("shutil").which("chromium"))
    t = b.new_page(viewport={"width": 1350, "height": 920}, reduced_motion="reduce")
    t.set_default_timeout(15000)
    t.on("pageerror", lambda e: print(e))
    t.on("response", lambda r: print(r.status, r.url) if "/api/" in r.url else None)
    t.goto(os.getenv("TRUSTLEND_URL", "http://localhost:5173"))
    assert not t.locator(".simulation").count(), "Use VITE_API_URL=/api"
    t.wait_for_selector("h1")
    t.screenshot(path="desktop.png")

    def click(s):
        t.get_by_text(s, exact=True).first.click()

    def role(r):
        t.select_option("select", r)
        t.wait_for_selector(".hero")
        t.locator(".row").first.click()

    click("Enter as borrower")
    click("New application")
    click("Submit application")
    t.locator("[type=file]").set_input_files("sample.pdf")
    click("Request assessment")
    role("lender")
    t.get_by_label("Decision reason").fill("Demo review")
    click("Approve")
    role("borrower")
    click("Accept simulated terms")
    role("lender")
    click("Fund escrow")
    click("Release funds")
    role("borrower")
    t.get_by_label("Payment (₹)").fill("5000")
    click("Make payment")
    t.get_by_text("₹45,000 outstanding").wait_for()
    t.get_by_label("Payment (₹)").fill("45000")
    click("Make payment")
    t.get_by_text("CLOSED ·", exact=False).first.wait_for()
    role("auditor")
    click("Verify history")
    t.get_by_text("History verified", exact=False).wait_for()
    click("Test altered copy")
    t.get_by_text("Tampering detected", exact=False).wait_for()
    click("Verify history")
    t.get_by_text("History verified", exact=False).wait_for()
    with t.expect_download() as d:
        click("Download PDF")
    assert d.value.path().read_bytes() == open("sample.pdf", "rb").read()
    t.set_viewport_size({"width": 375, "height": 812})
    assert t.evaluate("document.documentElement.scrollWidth") <= 375
    click("Home")
    t.screenshot(path="phone.png")
    print("PASS")
