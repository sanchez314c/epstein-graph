#!/usr/bin/env python3
"""Login to CourtListener, navigate to /profile/api/, extract API token."""
import asyncio
import os
import re
from pathlib import Path
from playwright.async_api import async_playwright

EMAIL = os.environ.get("CL_EMAIL", "")
USERNAME = os.environ.get("CL_USERNAME", "")
PASSWORD = os.environ.get("CL_PASSWORD", "")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
window.chrome = { runtime: {} };
"""
TOKEN_DIR = Path.home() / ".courtlistener"


async def main():
    TOKEN_DIR.mkdir(mode=0o700, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox",
                  "--window-size=1600,1000"],
        )
        ctx = await browser.new_context(user_agent=UA, viewport={"width":1600,"height":1000},
                                        locale="en-US", timezone_id="America/Los_Angeles")
        await ctx.add_init_script(STEALTH_JS)
        page = await ctx.new_page()

        print("[1] GET /  (warm WAF)")
        await page.goto("https://www.courtlistener.com/", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)

        print("[2] GET /sign-in/")
        await page.goto("https://www.courtlistener.com/sign-in/", wait_until="domcontentloaded")
        print(f"    title: {await page.title()}")
        await page.wait_for_timeout(1200)

        # Try login — field names typically username + password
        filled = False
        for sel, val in [("input[name='login']", USERNAME),
                          ("input[name='username']", USERNAME),
                          ("input[name='email']", EMAIL),
                          ("input[name='password']", PASSWORD)]:
            el = await page.query_selector(sel)
            if el:
                await el.fill(val)
                print(f"    filled {sel}")
                filled = True
        if not filled:
            print("    no login fields found")
            print(await page.content()[:800])

        await page.screenshot(path="/tmp/cl-signin-filled.png", full_page=True)

        # Any checkboxes (maybe "remember me" or captcha)
        cbs = await page.query_selector_all("input[type='checkbox']")
        for cb in cbs:
            try:
                await cb.check(force=True)
            except Exception:
                pass

        submit = await page.query_selector("button[type='submit']") or \
                 await page.query_selector("input[type='submit']")
        if submit:
            await submit.click()
        else:
            await page.keyboard.press("Enter")
        await page.wait_for_load_state("networkidle", timeout=30000)
        print(f"    after login url={page.url}  title={await page.title()}")
        await page.screenshot(path="/tmp/cl-after-login.png", full_page=True)

        print("[3] GET /profile/api/")
        await page.goto("https://www.courtlistener.com/profile/api/", wait_until="domcontentloaded")
        await page.wait_for_timeout(2000)
        html = await page.content()
        await page.screenshot(path="/tmp/cl-profile-api.png", full_page=True)

        # Extract token
        token = None
        # Pattern 1: "Token XXXX"
        m = re.search(r'\bToken\s+([A-Fa-f0-9]{30,80})\b', html)
        if m:
            token = m.group(1)
        # Pattern 2: inside <code> or readonly input
        if not token:
            for el in await page.query_selector_all("code, input[readonly], input[type='text'][value]"):
                v = await el.text_content() or await el.get_attribute("value") or ""
                v = v.strip()
                if re.fullmatch(r'[A-Fa-f0-9]{30,80}', v):
                    token = v
                    break
        # Pattern 3: copy button's data attr or nearby text
        if not token:
            m = re.search(r'["\']([A-Fa-f0-9]{40})["\']', html)
            if m:
                token = m.group(1)

        if token:
            (TOKEN_DIR / "token").write_text(token)
            os.chmod(TOKEN_DIR / "token", 0o600)
            print(f"    TOKEN: {token}")
            print(f"    saved: {TOKEN_DIR / 'token'}")
        else:
            print("    NO TOKEN FOUND. HTML preview:")
            print(html[:2000])
            print("    screenshot: /tmp/cl-profile-api.png")

        # Keep window open briefly
        await page.wait_for_timeout(3000)
        await browser.close()


asyncio.run(main())
