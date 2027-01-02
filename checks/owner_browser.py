"""Exercise a production-mode owner session on an ephemeral loopback TLS server."""
import os
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import bcrypt
import httpx
from playwright.sync_api import sync_playwright, expect


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        key, cert = str(folder/"key.pem"), str(folder/"cert.pem")
        subprocess.run(["openssl", "req", "-new", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=localhost", "-days", "1", "-keyout", key, "-out", cert],
                       check=True, stderr=subprocess.DEVNULL)
        origin = f"https://127.0.0.1:{port}"
        password = secrets.token_urlsafe(24)
        env = dict(os.environ, APP_ENV="production", DEBUG="false", PUBLIC_ORIGIN=origin,
                   DATABASE_URL="sqlite:///" + (folder/"private.db").as_posix(),
                   OWNER_PASSWORD_HASH=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode())
        team = bool(os.getenv("TEST_PG") and os.getenv("TEST_REDIS"))
        worker = None
        if team:
            second = secrets.token_urlsafe(24)
            env.update(DATABASE_URL=os.environ["TEST_PG"], REDIS_URL=os.environ["TEST_REDIS"],
                       QUEUE_NAME="browser_"+secrets.token_hex(6),
                       WORKSPACE_ACCOUNTS=json.dumps({"reader":bcrypt.hashpw(second.encode(),bcrypt.gensalt()).decode()}))
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app",
                                   "--host", "127.0.0.1", "--port", str(port), "--ssl-keyfile", key,
                                   "--ssl-certfile", cert], env=env)
        try:
            with httpx.Client(verify=False, trust_env=False) as c:
                for _ in range(180):
                    if server.poll() is not None:
                        raise RuntimeError("Startup failed")
                    try:
                        if c.get(origin + "/api/health").is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(.25)
                else:
                    raise TimeoutError("Health check failed")
            if team:
                worker = subprocess.Popen([sys.executable, "-m", "operations.worker"], env=env)
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
                page = browser.new_page(ignore_https_errors=True)
                page.set_default_timeout(10000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(origin)
                expect(page.locator("h1")).to_contain_text("keep coming up")
                for width in (375, 1280):
                    page.set_viewport_size({"width": width, "height": 800})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.locator(".cta").click()
                page.wait_for_url("**/signin")
                page.fill("input[name=password]", password)
                page.click("form button")
                page.wait_for_url("**/desk.html")
                page.click("#scan")
                expect(page.locator("#status")).to_contain_text("0 records scanned", timeout=60000)
                if team:
                    csv = b"title,description,url,author,category\nManual invoice matching takes hours,Billing,https://a.example/a,Team,Finance\nInvoice matching is manual and slow,Billing,https://b.example/b,Team,Finance\n"
                    inserted = page.request.post(origin+"/api/v1/tools/import-file", headers={"Origin":origin},
                        multipart={"file":{"name":"cases.csv","mimeType":"text/csv","buffer":csv}})
                    assert inserted.ok, inserted.text()
                    page.select_option("#threshold", "0.22")
                    page.click("#scan")
                    expect(page.locator("#note")).to_be_visible(timeout=60000)
                    page.fill("#note", "Owner-only note")
                    page.get_by_text("Save to workspace",exact=True).click()
                    expect(page.locator("#status")).to_contain_text("Saved in your workspace")
                    page.reload()
                    page.click("#saved")
                    expect(page.locator("#note")).to_have_value("Owner-only note")
                page.click("nav a[href='/overview']")
                page.wait_for_selector("main a[href='/desk.html']")
                page.goto(origin + "/analytics")
                page.wait_for_selector("main h1")
                page.goto(origin + "/desk.html")
                page.click("footer button")
                page.wait_for_url("**/signin")
                assert page.request.get(origin + "/api/v1/records").status == 401
                if team:
                    page.fill("input[name=account]", "reader")
                    page.fill("input[name=password]", second)
                    page.click("form button")
                    page.wait_for_url("**/desk.html")
                    page.click("#saved")
                    expect(page.locator("#status")).to_contain_text("No saved briefs")
                    page.click("#scan")
                    expect(page.locator("#status")).to_contain_text("0 records scanned", timeout=60000)
                    print("Two-user browser and separate RQ process passed")
                assert not errors, errors
                browser.close()
                print("Owner browser checks passed")
        finally:
            if worker:
                worker.terminate()
                worker.wait(timeout=20)
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
