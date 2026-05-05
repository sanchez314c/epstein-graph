"""Hardened Playwright context for Tor+VPN scraping.

Must be invoked from inside the nord-ns network namespace
(e.g. via `sudo ip netns exec nord-ns sudo -u user python ...`).

Sends everything through Tor SOCKS5 (127.0.0.1:9050) inside the netns,
which itself tunnels through NordVPN WireGuard (wg0). Real IP never
touches the destination.
"""
from contextlib import asynccontextmanager
from playwright.async_api import async_playwright

TOR_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; rv:128.0) Gecko/20100101 Firefox/128.0"
SOCKS = "socks5://127.0.0.1:9050"


@asynccontextmanager
async def tor_browser(js: bool = False):
    """Yield (browser, context). JS off by default — enable per-site after vetting."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            proxy={"server": SOCKS},
            args=[
                "--no-sandbox",
                "--disable-features=WebRtcHideLocalIpsWithMdns",
                "--disable-webrtc-hw-encoding",
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--disable-blink-features=AutomationControlled",
                "--disable-gpu",
            ],
        )
        ctx = await browser.new_context(
            user_agent=TOR_BROWSER_UA,
            viewport={"width": 1000, "height": 1000},
            locale="en-US",
            timezone_id="UTC",
            java_script_enabled=js,
            ignore_https_errors=True,
            permissions=[],
            color_scheme="dark",
            bypass_csp=False,
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            "Object.defineProperty(navigator, 'plugins', {get: () => []});"
        )
        try:
            yield browser, ctx
        finally:
            await ctx.close()
            await browser.close()
