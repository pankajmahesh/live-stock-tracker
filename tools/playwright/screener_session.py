"""Headless screener.in reader with a saved login.

Step 1 (once):  python tools/playwright/screener_session.py --login
    Opens a visible browser at screener.in/login. Log in, then press Enter in this terminal.
    The session is saved in tools/playwright/session/ (keep this folder private; it is git-ignored).
Step 2 (any time): python tools/playwright/screener_session.py RELIANCE TCS
    Runs headless with that session and prints each <ul id="top-ratios"> block.
"""
import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.join(HERE, "session")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def login():
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(SESSION, headless=False, user_agent=UA)
        page = ctx.new_page()
        page.goto("https://www.screener.in/login/", wait_until="domcontentloaded")
        print("Log in to screener.in in the browser window. Then press Enter here.")
        input()
        ctx.close()
    print("session saved in", SESSION)


def read(symbols):
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(SESSION, headless=True, user_agent=UA)
        page = ctx.new_page()
        for sym in symbols:
            url = f"https://www.screener.in/company/{sym}/consolidated/"
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            top = page.locator("ul#top-ratios")
            top.wait_for(timeout=30000)
            print(f"===== {sym}  {url}")
            print(top.evaluate("el => el.outerHTML"))
            print()
        logged_in = page.locator("a[href='/user/logout/'], a[href*='logout']").count() > 0
        print("logged in:", logged_in)
        ctx.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--login":
        login()
    elif len(sys.argv) > 1:
        read(sys.argv[1:])
    else:
        print(__doc__)
