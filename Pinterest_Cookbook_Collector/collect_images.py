"""Collect candidate images into per-recipe folders for manual selection."""
import argparse
import hashlib
import json
import mimetypes
import re
import shutil
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event, Lock
import time
from html.parser import HTMLParser
from pathlib import Path
import collect_recipes as app

class Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag.lower() not in ("img", "source"):
            return
        for key in ("src", "data-src", "data-lazy-src", "data-original", "srcset", "data-srcset"):
            for item in (a.get(key) or "").split(","):
                url = item.strip().split(" ")[0]
                if url:
                    self.urls.append(url)

def image_type(data):
    if data.startswith(b"\xff\xd8\xff"): return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"): return ".png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP": return ".webp"
    if data.startswith((b"GIF87a", b"GIF89a")): return ".gif"
    return None

def manual_pages(folder):
    result = {}
    if not folder.is_dir(): return result
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix.lower() not in (".html", ".htm"): continue
        try:
            text = path.read_text(encoding="utf-8-sig")
            parsed = app.parse_page(text, "")
            if parsed["canonical_hint"]:
                result.setdefault(app.manual_key(parsed["canonical_hint"]), []).append((path, text))
        except (OSError, UnicodeError, ValueError):
            print("Could not read saved page", path.name)
    return result

def matching_manual_pages(recipe, pages):
    keys = {app.manual_key(recipe["source_url"]), app.manual_key(recipe.get("final_url") or recipe["source_url"])}
    found = {path: text for key in keys for path, text in pages.get(key, [])}
    # Some saved sites declare a section homepage as canonical, but include
    # the specific article URL in their structured data or metadata.
    final = (recipe.get("final_url") or "").rstrip("/")
    if final and urllib.parse.urlsplit(final).path.strip("/").count("/") >= 1:
        for entries in pages.values():
            for path, text in entries:
                if final in text:
                    found[path] = text
    return sorted(found.items())

def image_family(source):
    u = urllib.parse.urlsplit(source)
    path = urllib.parse.unquote(u.path).lower()
    path = re.sub(r"-\d{2,5}x\d{2,5}(?=\.[a-z0-9]+$)", "", path)
    path = re.sub(r"\.rend\.[^/]+/[^/]+$", "", path)
    return (u.hostname or "local", path)


def select_candidates(recipe, candidates, limit):
    """Prefer publisher recipe images, then page images named for the recipe."""
    words = set(re.findall(r"[a-z0-9]+", recipe["title"].lower()))
    words -= {"the", "and", "with", "recipe", "recipes", "best", "easy", "homemade", "style", "how", "make", "for", "and", "a"}
    ranked = []
    for source, local, priority in candidates:
        u = urllib.parse.urlsplit(source)
        if not local and u.scheme.lower() not in ("http", "https"):
            continue
        name = Path(urllib.parse.unquote(u.path)).name.lower()
        if re.search(r"(?:logo|icon|avatar|headshot|banner|sprite|advert|pixel|badge|social|profile|header)", name):
            continue
        tokens = set(re.findall(r"[a-z0-9]+", name))
        matched = len(words & tokens)
        if priority == 0 and matched < min(2, len(words)):
            continue
        size = re.search(r"-(\d{2,5})x(\d{2,5})(?=\.[a-z0-9]+$)", name)
        # Prefer an unsized original, then the largest advertised variant.
        quality = int(size[1]) * int(size[2]) if size else 10**12
        ranked.append((priority, matched, quality, source, local))
    ranked.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
    seen, chosen = set(), []
    for _, _, _, source, local in ranked:
        family = image_family(source)
        if family in seen: continue
        seen.add(family); chosen.append((source, local))
        if len(chosen) >= limit: break
    return chosen


class Cancelled(Exception):
    pass


class ImageFetcher(app.SiteFetcher):
    def __init__(self, delay, stop):
        super().__init__(delay)
        self.stop = stop

    def paced(self, url, delay=None):
        host = urllib.parse.urlsplit(url).hostname
        wait = max(self.delay, delay or 0) - (time.monotonic() - self.last.get(host, -1e9))
        if self.stop.wait(max(0, wait)):
            raise Cancelled()
        self.last[host] = time.monotonic()

    def fetch(self, url, maximum=app.MAX_PAGE):
        if self.stop.is_set():
            raise Cancelled()
        return super().fetch(url, maximum)


def collect(args):
    root = Path(args.out)
    images = root / "candidate_images"
    manifest_path = root / "image_candidates.json"
    manifest = app.read_json(manifest_path) if manifest_path.exists() else {}
    pages = manual_pages(Path(args.manual))
    stop = Event()
    fetcher = ImageFetcher(args.delay, stop)
    recipes = [r for r in app.read_rows(root / "recipes.json") if r.get("download_status") == "collected" or r.get("status") == "extracted"]
    if args.limit: recipes = recipes[:args.limit]
    manifest_lock = Lock()
    def save_manifest():
        with manifest_lock:
            app.save_json(manifest_path, manifest)

    def process(number, recipe):
        if stop.is_set(): return
        rid = recipe["recipe_id"]
        with manifest_lock:
            dirty = rid not in manifest
            entry = manifest.setdefault(rid, {"title": recipe["title"], "source_url": recipe["source_url"], "items": {}})
        target = images / (re.sub(r"[^A-Za-z0-9]+", "-", recipe["title"]).strip("-")[:60] + "-" + rid)
        target.mkdir(parents=True, exist_ok=True)
        cached = root / "pages" / (rid + ".json")
        page = app.read_json(cached) if cached.exists() else {}
        structured = [u for item in page.get("recipe_data", []) for u in app.image_urls(item.get("image"), recipe.get("final_url") or recipe["source_url"])]
        candidates = [(u, None, 2) for u in structured + recipe.get("photo_urls", [])]
        # Download public publisher HTML again because the page cache contains
        # extracted recipe fields, not the original HTML.
        if not entry.get("page_checked"):
            try:
                final, headers, raw = fetcher.fetch(recipe.get("final_url") or recipe["source_url"])
                if headers.get_content_type() in ("text/html", "application/xhtml+xml"):
                    parser = Images(); parser.feed(raw.decode(headers.get_content_charset() or "utf-8", errors="replace"))
                    with manifest_lock:
                        entry["page_urls"] = list(dict.fromkeys(urllib.parse.urljoin(final, u) for u in parser.urls))
                with manifest_lock:
                    entry["page_checked"] = True
                    dirty = True
            except Cancelled:
                return
            except Exception as e:
                with manifest_lock:
                    entry["page_error"] = str(e)
                    dirty = True
        candidates.extend((u, None, 0) for u in entry.get("page_urls", []))
        for path, text in matching_manual_pages(recipe, pages):
            parser = Images(); parser.feed(text)
            for raw in parser.urls:
                parsed = urllib.parse.urlsplit(raw)
                if not parsed.scheme and not parsed.netloc:
                    local = (path.parent / urllib.parse.unquote(parsed.path)).resolve()
                    if local.is_relative_to(path.parent.resolve()) and local.is_file():
                        candidates.append((str(local), local, 1))
                    else:
                        candidates.append((urllib.parse.urljoin(recipe.get("final_url") or recipe["source_url"], raw), None, 0))
                else:
                    candidates.append((urllib.parse.urljoin(recipe.get("final_url") or recipe["source_url"], raw), None, 0))
        total = len(candidates)
        candidates = select_candidates(recipe, candidates, getattr(args, "max_images", 12))
        print(f"[{number}/{len(recipes)}] {recipe['title']}: {len(candidates)} prioritized of {total} image references", flush=True)
        saved_families = {image_family(source) for source, info in entry["items"].items()
                          if "file" in info or "duplicate_of" in info}
        for source, local in candidates:
            if stop.is_set(): return
            if source in entry["items"]: continue
            family = image_family(source)
            if family in saved_families:
                continue
            try:
                if local:
                    if local.stat().st_size > app.MAX_IMAGE: raise ValueError("Image too large")
                    data = local.read_bytes()
                else:
                    final, headers, data = fetcher.fetch(source, app.MAX_IMAGE)
                ext = image_type(data)
                if not ext: raise ValueError("Unsupported image format")
                digest = hashlib.sha256(data).hexdigest()
                duplicate = next((v for v in entry["items"].values() if v.get("sha256") == digest), None)
                if duplicate:
                    with manifest_lock:
                        entry["items"][source] = {"duplicate_of": duplicate.get("file"), "sha256": digest}
                else:
                    name = digest[:16] + ext
                    (target / name).write_bytes(data)
                    with manifest_lock:
                        entry["items"][source] = {"file": name, "sha256": digest}
                saved_families.add(family)
            except Cancelled:
                return
            except Exception as e:
                with manifest_lock:
                    entry["items"][source] = {"error": str(e)}
            save_manifest()
            dirty = False
        if dirty:
            save_manifest()
        print("  Saved in", target, flush=True)

    workers = getattr(args, "workers", 5)
    if workers < 1: raise ValueError("workers must be positive")
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        tasks = [pool.submit(process, number, recipe) for number, recipe in enumerate(recipes, 1)]
        for task in as_completed(tasks):
            task.result()
    except KeyboardInterrupt:
        stop.set()
        print("Stopping. Waiting for active network requests to finish; rerun to resume.", flush=True)
        raise SystemExit(130)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    print("Delete unwanted images from each folder. Previously seen images are not recreated on rerun.")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default="cookbook_data")
    p.add_argument("--manual", default="manual_imports")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--delay", type=float, default=2)
    p.add_argument("--max-images", type=int, default=12, help="Maximum prioritized candidates per recipe (default 12).")
    app.add_workers(p)
    args = p.parse_args()
    if args.limit < 0: p.error("--limit must be nonnegative")
    if args.max_images < 1: p.error("--max-images must be positive")
    collect(args)

if __name__ == "__main__": main()
