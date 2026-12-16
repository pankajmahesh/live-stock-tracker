"""Open a screener.in consolidated company page in your installed Chrome (profile 'Default'),
select the <ul id="top-ratios"> block and print its HTML to paste back.

Requires Chrome to be fully closed first (Chrome locks its profile while running).
Usage: python tools/playwright/top_ratios.py RELIANCE [TCS ...]
"""
import os
import subprocess
import sys

from playwright.sync_api import sync_playwright

CHROME_DIR = os.path.expanduser("~/Library/Application Support/Google/Chrome")
PROFILE = "Default"   # pankaj.mahesh@gmail.com


def chrome_running():
    return subprocess.run(["pgrep", "-x", "Google Chrome"], capture_output=True).returncode == 0


def main():
    symbols = sys.argv[1:]
    if not symbols:
        print("usage: python tools/playwright/top_ratios.py SYMBOL [SYMBOL ...]")
        return 1
    if chrome_running():
        print("Close Google Chrome completely (Cmd+Q), then run this again.")
        return 1
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=CHROME_DIR,
            channel="chrome",
            headless=False,
            args=[f"--profile-directory={PROFILE}"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for sym in symbols:
            url = f"https://www.screener.in/company/{sym}/consolidated/"
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            top = page.locator("ul#top-ratios")
            top.wait_for(timeout=30000)
            print(f"===== {sym}  {url}")
            print(top.evaluate("el => el.outerHTML"))
            print()
        ctx.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
