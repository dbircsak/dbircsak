"""Collect the three cookbook boards in an isolated Firefox session."""
import argparse
import sys
import os
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
import collect_recipes as recipes

BOARDS = {"Food": "food", "Healthy Food": "healthy-food", "Desserts": "desserts"}
BASE = "https://www.pinterest.com"
sys.path.insert(0, str(Path(__file__).resolve().parent / ".browser-packages"))

INITIAL = """path => {
 const script = document.getElementById('__PWS_INITIAL_PROPS__');
 if (!script) return [];
 const state = JSON.parse(script.textContent).initialReduxState;
 const board = Object.values(state?.boards || {}).find(b => b?.url === path);
 if (!board?.id) return [];
 const feed = state.feeds?.['boardfeed:' + board.id] || [];
 return feed.filter(item => item.type === 'pin').map(item => state.pins?.[item.id] || item);
}"""


def board_pin(pin, path, initial=False):
    if not isinstance(pin, dict) or pin.get("type") != "pin" or pin.get("is_promoted"):
        return False
    owner = pin.get("board") or {}
    if not isinstance(owner, dict) or owner.get("url", path if initial else None) != path:
        return False
    return isinstance(pin.get("id"), str) and pin["id"].isdecimal()


DETAIL = """id => {
 const data = document.getElementById('__PWS_INITIAL_PROPS__');
 const pin = data && JSON.parse(data.textContent).initialReduxState?.pins?.[id];
 const link = document.querySelector('a[data-test-id="visit-site-button"],[data-test-id="visit-site-button"] a[href],a[data-test-id="pin-closeup-website-link"],[data-test-id="closeup-body"] a[rel~="nofollow"]');
 return [pin?.link || link?.href, pin?.title || document.querySelector('h1')?.innerText];
}"""


def publisher(value):
    try:
        url = recipes.clean_url(value)
        if not recipes.is_pinterest(url) and not urlsplit(url).hostname.endswith(".pinimg.com"):
            return url
    except (ValueError, AttributeError):
        pass
    return ""


def remember(rows, board, number, title, link):
    if not isinstance(number, str) or not number.isdecimal():
        return
    url = f"{BASE}/pin/{number}/"
    row = rows.setdefault((board, url), dict(board=board, pin_url=url, pin_title="", source_url=""))
    row["pin_title"] = row["pin_title"] or recipes.compact(title)
    row["source_url"] = row["source_url"] or publisher(link)


def scan(page, board, slug, rows, save):
    path = f"/jacbonfert/{slug}/"
    seen = set()

    def accept(pin, initial=False):
        if board_pin(pin, path, initial):
            seen.add(pin["id"])
            remember(rows, board, pin["id"], pin.get("title") or pin.get("grid_title"), pin.get("link"))

    def feed(response):
        if "/resource/BoardFeedResource/" not in response.url or response.status != 200:
            return
        try:
            items = response.json()["resource_response"]["data"]
        except (KeyError, TypeError, ValueError, BrowserError):
            return
        for pin in items or []:
            accept(pin)

    page.on("response", feed)
    page.goto(BASE + path, wait_until="domcontentloaded")
    page.wait_for_timeout(3500)
    for pin in page.evaluate(INITIAL, path):
        accept(pin, initial=True)
    idle = 0
    for _ in range(300):
        if urlsplit(page.url).path.rstrip("/") != path.rstrip("/"):
            print("Board redirected. Check your Pinterest sign-in.")
            break
        before = len(seen)
        save()
        print(f"{board}: {len(seen)} board pins confirmed", flush=True)
        page.evaluate("window.scrollBy(0, innerHeight * 0.8)")
        page.wait_for_timeout(1800)
        idle = idle + 1 if before == len(seen) else 0
        if idle >= 5:
            break
    print(f"{board}: found {len(seen)}. Compare with Pinterest for missing pins.")


PROFILE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PinterestCookbookCollector" / "Firefox"
ACCOUNT = '[data-test-id="header-profile"], [data-test-id="header-accounts-options-button"], [data-test-id="header-profile-button"], [data-test-id="notifications-button"]'


def open_session(playwright, headless):
    if headless:
        return playwright.firefox.launch(headless=True).new_context()
    return playwright.firefox.launch_persistent_context(PROFILE, headless=False, no_viewport=True)


def ensure_login(page):
    from playwright.sync_api import TimeoutError as BrowserTimeout
    page.goto(BASE + "/login/", wait_until="domcontentloaded")
    page.bring_to_front()
    account = page.locator(ACCOUNT).filter(visible=True).first
    print("Sign in in Firefox if prompted. Collection starts when Pinterest shows your account.", flush=True)
    print("If already signed in and still waiting, open https://www.pinterest.com/jacbonfert/food/ in this tab.", flush=True)
    while not page.is_closed():
        try:
            account.wait_for(timeout=1000)
            return
        except BrowserTimeout:
            if page.url.split("?")[0].rstrip("/") == BASE + "/jacbonfert/food":
                return
    raise SystemExit("Firefox closed before sign-in finished.")


def run(args):
    global BrowserError
    from playwright.sync_api import sync_playwright, Error as BrowserError
    path = Path(args.links)
    previous = {(r["board"], r["pin_url"]): r for r in recipes.read_rows(path)} if path.exists() else {}

    rows = {}

    def save():
        for key, row in rows.items():
            old = previous.get(key, {})
            for field in ("source_url", "pin_title"):
                row[field] = row[field] or old.get(field, "")

        if rows:
            recipes.save_links(path, rows.values())

    with sync_playwright() as p, closing(open_session(p, args.headless)) as context:
        if not args.headless:
            ensure_login(context.pages[0] if context.pages else context.new_page())
        for board, slug in BOARDS.items():
            page = context.new_page()
            try:
                scan(page, board, slug, rows, save)
            except BrowserError as e:
                print(board, str(e).splitlines()[0])
            finally:
                save()
                page.close()
        detail = context.new_page()
        pending = {r["pin_url"] for r in rows.values() if not r["source_url"]}
        for i, url in enumerate(sorted(pending), 1):
            if not url.startswith(BASE + "/pin/") or not url[len(BASE + "/pin/"):].strip("/").isdecimal():
                continue
            print(f"Checking pin {i}/{len(pending)}", flush=True)
            try:
                response = detail.goto(url, wait_until="domcontentloaded")
                detail.wait_for_timeout(2500)
                if response.status in (403, 429) or "/login" in detail.url:
                    print("Pinterest restricted access. Stopping pin checks.")
                    break
                if response.status != 200 or urlsplit(detail.url).path != urlsplit(url).path:
                    continue
                number = url.rstrip("/").split("/")[-1]
                link, title = detail.evaluate(DETAIL, number)
                for board in BOARDS:
                    if (board, url) in rows:
                        remember(rows, board, number, title, link)
                save()
            except BrowserError as e:
                print(str(e).splitlines()[0])
    if not rows:
        raise SystemExit("No board pins detected. Run without --headless and sign in to Pinterest.")
    entries, issues = recipes.read_links(path)
    print(f"{len(entries)} unique links, {len(issues)} pins needing review in {path}")
    if not args.links_only:
        recipes.collect(args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--links-only", action="store_true")
    parser.add_argument("--headless", action="store_true", help="Test signed-out access")
    parser.add_argument("--limit", type=int, default=0, help="Limit new publisher downloads")
    parser.set_defaults(links="confirmed_board_links.json", out="cookbook_data", delay=2, retry_failed=False)
    recipes.add_workers(parser)
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("Limit must be nonnegative")
    run(args)

