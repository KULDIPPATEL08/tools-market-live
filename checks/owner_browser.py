"""Exercise a production-mode owner session on an ephemeral loopback TLS server."""
import os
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
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
                page = browser.new_page(ignore_https_errors=True)
                page.set_default_timeout(10000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(origin)
                page.wait_for_url("**/signin")
                page.fill("input", password)
                page.click("form button")
                page.wait_for_url("**/desk.html")
                page.click("#scan")
                expect(page.locator("#status")).to_contain_text("0 records scanned")
                page.click("nav a[href='/overview']")
                page.wait_for_selector("main a[href='/desk.html']")
                page.goto(origin + "/analytics")
                page.wait_for_selector("main h1")
                page.goto(origin + "/desk.html")
                page.click("footer button")
                page.wait_for_url("**/signin")
                assert page.request.get(origin + "/api/v1/records").status == 401
                assert not errors, errors
                browser.close()
                print("Owner browser checks passed")
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
