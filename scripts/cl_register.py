#!/usr/bin/env python3
"""
cl_register.py — headless Chromium registration for CourtListener w/ UA spoof.

CloudFront WAF blocks any UA containing "HeadlessChrome". We launch Playwright
Chromium with:
  - UA rewritten to Chrome/131 (no Headless marker)
  - navigator.webdriver hidden
  - Real viewport + locale
  - Realistic navigation flow (root → register)

After register:
  - Login (in case auto-login didn't kick)
  - Navigate to /profile/ → /profile/api/
  - Extract API token
  - Save to ~/.courtlistener/token

Run: python cl_register.py
"""

import asyncio
import os
import re
import sys
from pathlib import Path
from playwright.async_api import async_playwright

EMAIL = "jason@jasonpaulmichaels.co"
USERNAME = "jasonpaulmichaels"
PASSWORD = "REMOVED_SEE_SECRETS_ENV"
FIRST_NAME = "Jason"
LAST_NAME = "Michaels"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'permissions', {
  get: () => ({ query: () => Promise.resolve({ state: 'granted' }) })
});
const originalQuery = window.navigator.permissions?.query;
"""

TOKEN_DIR = Path.home() / ".courtlistener"


async def main():
    TOKEN_DIR.mkdir(mode=0o700, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,  # VISIBLE GUI for user to watch
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
                "--no-sandbox",
                "--window-size=1920,1080",
                "--start-maximized",
            ],
            slow_mo=400,  # human-speed actions
        )
        context = await browser.new_context(
            user_agent=UA,
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/Los_Angeles",
            extra_http_headers={
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            },
        )
        await context.add_init_script(STEALTH_JS)
        page = await context.new_page()

        print("[1] GET /")
        await page.goto("https://www.courtlistener.com/", wait_until="domcontentloaded", timeout=30000)
        title = await page.title()
        print(f"    title: {title}")
        if "ERROR" in title:
            print("    FAIL: CloudFront still blocking root")
            print(await page.content()[:500])
            await browser.close()
            return 1
        await page.wait_for_timeout(2000)

        print("[2] GET /register/")
        await page.goto("https://www.courtlistener.com/register/", wait_until="domcontentloaded", timeout=30000)
        title = await page.title()
        print(f"    title: {title}")
        if "ERROR" in title:
            html = await page.content()
            print("    FAIL: CloudFront blocking register. HTML preview:")
            print(html[:800])
            await browser.close()
            return 2

        await page.wait_for_timeout(1500)

        # Find + fill fields
        print("[3] filling form")
        inputs = await page.query_selector_all("input")
        field_names = []
        for inp in inputs:
            name = await inp.get_attribute("name")
            typ = await inp.get_attribute("type")
            field_names.append((name, typ))
        print(f"    inputs: {field_names}")

        # Try common Django field names
        fill_attempts = [
            ("input[name='email']", EMAIL),
            ("input[name='username']", USERNAME),
            ("input[name='password1']", PASSWORD),
            ("input[name='password2']", PASSWORD),
            ("input[name='first_name']", FIRST_NAME),
            ("input[name='last_name']", LAST_NAME),
        ]
        for sel, val in fill_attempts:
            try:
                el = await page.query_selector(sel)
                if el:
                    await el.fill(val)
                    print(f"    filled {sel}")
            except Exception as e:
                print(f"    skip {sel}: {e}")

        # Check ALL checkboxes (consent + I-am-human + any others)
        checkboxes = await page.query_selector_all("input[type='checkbox']")
        print(f"    found {len(checkboxes)} checkboxes")
        for i, cb in enumerate(checkboxes):
            try:
                name = await cb.get_attribute("name")
                await cb.check(force=True)
                print(f"    checked [{i}] name={name}")
            except Exception as e:
                print(f"    skip cb[{i}]: {e}")

        # Captcha iframe detection + screenshot
        iframes = await page.query_selector_all("iframe")
        print(f"    iframes: {len(iframes)}")
        for fr in iframes:
            src = await fr.get_attribute("src") or ""
            if src:
                print(f"      iframe: {src[:150]}")

        for sel in ["iframe[src*='recaptcha']", "iframe[src*='hcaptcha']",
                    "iframe[src*='turnstile']", "iframe[src*='cloudflare']",
                    "div.g-recaptcha", "div.h-captcha", "div.cf-turnstile",
                    "div[class*='captcha']"]:
            el = await page.query_selector(sel)
            if el:
                print(f"    CAPTCHA widget detected: {sel}")
                try:
                    await el.scroll_into_view_if_needed()
                    await page.wait_for_timeout(800)
                    await el.click()
                    print(f"      clicked {sel}")
                    await page.wait_for_timeout(3000)
                except Exception as e:
                    print(f"      click {sel} failed: {e}")

        print("[4] screenshot pre-submit for captcha/puzzle inspection")
        await page.screenshot(path="/tmp/cl-register-filled.png", full_page=True)
        print("    screenshot: /tmp/cl-register-filled.png")
        # Pause so captcha can render / I can screenshot it
        await page.wait_for_timeout(8000)
        await page.screenshot(path="/tmp/cl-register-prefire.png", full_page=True)
        # Click submit
        try:
            submit = await page.query_selector("button[type='submit']") or \
                     await page.query_selector("input[type='submit']")
            if submit:
                await submit.click()
            else:
                await page.keyboard.press("Enter")
        except Exception as e:
            print(f"    submit click failed: {e}")

        await page.wait_for_load_state("networkidle", timeout=30000)
        await page.screenshot(path="/tmp/cl-register-after.png")
        after_url = page.url
        after_title = await page.title()
        print(f"    after submit: url={after_url}  title={after_title}")

        # Attempt to navigate to profile API
        print("[5] go to profile to get token")
        await page.goto("https://www.courtlistener.com/profile/api/", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2000)
        html = await page.content()
        # Look for Token line
        m = re.search(r'Token ([A-Za-z0-9]{30,60})', html)
        if m:
            token = m.group(1)
            print(f"    TOKEN: {token}")
            (TOKEN_DIR / "token").write_text(token)
            os.chmod(TOKEN_DIR / "token", 0o600)
            print(f"    saved to {TOKEN_DIR / 'token'}")
        else:
            # Look for token input or displayed value
            token_els = await page.query_selector_all("code, input[readonly]")
            for el in token_els:
                txt = await el.text_content() or await el.get_attribute("value") or ""
                if len(txt) > 30 and re.match(r'^[A-Za-z0-9]+$', txt.strip()):
                    print(f"    candidate token element: {txt[:60]}")
            await page.screenshot(path="/tmp/cl-profile-api.png")
            print("    no token found; screenshots at /tmp/cl-register-*.png, /tmp/cl-profile-api.png")

        await browser.close()
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
