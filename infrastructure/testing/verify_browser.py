"""Optional rendering checks with a disposable headless Chromium profile."""

from __future__ import annotations

from itertools import count
import json
from pathlib import Path
import subprocess
import time

import httpx
from websockets.sync.client import connect


def _wait_for(condition, description: str):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for Chrome {description}")


def verify_browser(chrome: Path, origin: str, journey: dict, business_name: str, directory: Path,
                   *, inspect_command=None) -> None:
    profile = directory / "chrome"
    process = subprocess.Popen(
        [
            str(chrome), "--headless=new", "--remote-debugging-port=0", "--no-first-run",
            "--no-default-browser-check", "--disable-background-networking",
            "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
            f"--user-data-dir={profile}", "about:blank",
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        port_file = profile / "DevToolsActivePort"
        _wait_for(port_file.is_file, "DevTools")
        port = port_file.read_text(encoding="utf-8").splitlines()[0]
        with httpx.Client(trust_env=False, timeout=2) as client:
            targets = client.get(f"http://127.0.0.1:{port}/json/list").json()
        target = next(item["webSocketDebuggerUrl"] for item in targets if item["type"] == "page")
        with connect(target, proxy=None) as browser:
            ids = count(1)

            def call(method: str, **params):
                request_id = next(ids)
                browser.send(json.dumps({"id": request_id, "method": method, "params": params}))
                while True:
                    reply = json.loads(browser.recv(timeout=10))
                    if reply.get("id") == request_id:
                        if "error" in reply:
                            raise RuntimeError(f"Chrome rejected {method}")
                        return reply["result"]

            def evaluate(script: str):
                return call("Runtime.evaluate", expression=script, returnByValue=True)["result"].get("value")

            def visible(text: str) -> str:
                return f"Boolean(document.body?.innerText.includes({json.dumps(text)}))"

            call("Page.navigate", url=origin + journey["qr_path"])
            _wait_for(lambda: evaluate(visible(business_name)), "customer venue rendering")
            call("Page.reload", ignoreCache=True)
            _wait_for(
                lambda: evaluate(
                    "performance.getEntriesByType('navigation')[0]?.type === 'reload' && " + visible(business_name)
                ),
                "customer route rendering after reload",
            )

            call("Page.navigate", url=origin + "/")
            _wait_for(lambda: evaluate("location.pathname === '/' && document.readyState === 'complete'"), "admin shell")
            evaluate(f"localStorage.setItem('valetiq_auth', {json.dumps(json.dumps(journey['auth']))})")
            call("Page.reload")
            if journey.get("ticket_code"):
                _wait_for(lambda: evaluate(visible(journey["ticket_code"])), "admin rendering the synthetic ticket")
            if inspect_command is not None:
                inspect_command(evaluate, visible)
        print("Chrome rendered the customer deep link after reload and the requested Command views.", flush=True)
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
