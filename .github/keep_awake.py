"""Open the app like a visitor would, and wake it if Streamlit has put it to sleep.

Streamlit's free hosting puts an app to sleep after 12 hours without visitors. A plain web request doesn't count
as a visit, so this uses a real browser. .github/workflows/keep-awake.yml runs it every few hours.

    pip install playwright && python .github/keep_awake.py https://your-app.streamlit.app
"""
import sys
import time

from playwright.sync_api import Error, sync_playwright

WAKE_BUTTON = "get this app back up"        # Streamlit's button says "Yes, get this app back up!"
APP = '[data-testid="stAppViewContainer"]'  # there once the app itself is on screen
WAIT = 5 * 60                               # seconds. A sleeping app can take a few minutes to start
STAY = 20                                   # seconds to stay once it's open


def visit(browser, url: str) -> str:
    """Open the app and wait until it's on screen. Returns what happened, or raises if it never opened."""
    page = browser.new_page()
    try:
        start, woke = time.time(), False
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        while time.time() - start < WAIT:
            button = page.get_by_role("button", name=WAKE_BUTTON)
            if button.count() and button.first.is_enabled():
                button.first.click()
                woke = True
            # Streamlit shows the app inside a frame of its page, so look in all of them.
            if any(f.locator(APP).count() and f.locator(APP).first.is_visible() for f in page.frames):
                took = time.time() - start
                page.wait_for_timeout(STAY * 1000)
                return f"{'was asleep, woken' if woke else 'already awake'}, on screen after {took:.0f} seconds"
            page.wait_for_timeout(2000)
        raise TimeoutError(f"not on screen after {WAIT} seconds{', even after pressing the wake button' if woke else ''}")
    finally:
        page.close()


def main(urls: list[str]) -> int:
    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")       # GitHub's machines already have Chrome
        for url in urls:
            for attempt in (1, 2):
                try:
                    print(f"{url}: {visit(browser, url)}", flush=True)
                    break
                except (Error, TimeoutError) as e:
                    print(f"{url}: attempt {attempt} failed: {e}", flush=True)
            else:
                failed += 1
        browser.close()
    return 1 if failed else 0       # a failed run makes GitHub email the owner


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("Give the app's address.")
    sys.exit(main(sys.argv[1:]))
