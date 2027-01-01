"""Run after building frontend/dist. No mocked HTTP routes or external accounts."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
CSV = b"""title,description,url,author,category
Manual invoice reconciliation takes hours every month,Billing,https://a.example/billing,Test,Finance
Invoice reconciliation is manual and time-consuming,Billing,https://b.example/sales,Test,Finance
"""


def exercise(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda r: errors.append((r.status, r.url))
            if r.url.startswith(url + "/api/") and r.status >= 400 else None)
    page.goto(url)
    page.wait_for_url("**/desk.html")
    page.select_option("#threshold", "0.22")
    with page.expect_response("**/opportunities/discover") as scan:
        page.click("#scan")
    assert scan.value.ok, scan.value.text()
    result = scan.value.json()
    assert result["records_scanned"] >= 2
    page.fill("#search", "invoice reconciliation")
    page.locator("#list button").first.click()
    expect(page.locator("#detail")).to_contain_text("a.example")
    expect(page.locator("#detail")).to_contain_text("b.example")
    page.fill("#note", "Confirm accounting workflow")
    page.get_by_text("Save to browser", exact=True).click()
    page.reload()
    page.click("#saved")
    expect(page.locator("#note")).to_have_value("Confirm accounting workflow")
    with page.expect_download() as download:
        page.get_by_text("Export brief", exact=False).click()
    body = download.value.path().read_text()
    assert all(s in body for s in ("Confirm accounting workflow", "a.example", "b.example"))
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.get_by_text("Remove snapshot", exact=True).click()
    expect(page.locator("#status")).to_contain_text("No saved briefs")
    page.click('nav a[href="/overview"]')
    page.wait_for_selector('a[href="/desk.html"]')
    if width > 800:
        for slug in ("discover search startups ai-radar briefings collection sources research "
                     "tools gaps datasets analytics automation saved settings").split():
            page.goto(url + "/" + slug)
            page.wait_for_selector("main > a[href='/desk.html']")
            page.wait_for_timeout(450)
            assert len(page.locator("main").inner_text().strip()) > 16, slug
    assert not errors, errors
    print(width, result["embedding_backend"], "passed", flush=True)
    page.close()


def main():
    assert (ROOT / "frontend/dist/desk.html").exists(), "Build frontend first"
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        url = f"http://127.0.0.1:{port}"
        env = dict(os.environ, DATABASE_URL="sqlite:///" + (Path(tmp)/"live.db").as_posix())
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app",
                                   "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT, env=env)
        try:
            with httpx.Client(base_url=url, trust_env=False, timeout=15) as client:
                for _ in range(180):
                    if server.poll() is not None:
                        raise RuntimeError("Server stopped")
                    try:
                        if client.get("/api/health").is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(.25)
                else:
                    raise TimeoutError("Startup timed out")
                upload = client.post("/api/v1/tools/import-file",
                                     files={"file": ("case.csv", CSV, "text/csv")})
                upload.raise_for_status()
                assert upload.json()["summary"]["saved_to_db"] == 2, upload.text
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
                for width in (1350, 390):
                    exercise(browser, url, width)
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
