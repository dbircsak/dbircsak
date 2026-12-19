import argparse
import threading
import time
from email.message import Message
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect_recipes as app


class CollectorTests(unittest.TestCase):
    def test_local_recipe_and_review_report(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            base = dict(boards=["Food"], pins=[], page_title="Messy page title",
                        status="collected", source_url="https://example.com/food")
            recipe = dict(name="Rice &amp; Beans", recipeIngredient=["1 cup rice", "Beans"],
                          recipeInstructions=[{"name":"Prep", "itemListElement":[
                              {"text":"Rinse rice."}, {"text":"Drain."}]}])
            for i, data in enumerate(([recipe], [], [dict(recipe, recipeInstructions=[])], [recipe, recipe])):
                app.save_json(root/"pages"/f"{i}.json", dict(base, recipe_id=str(i), recipe_data=data))
            app.export(root, csv_copy=True)
            rows = {r["recipe_id"]:r for r in app.read_csv(root/"recipe_index.csv")}
            self.assertEqual(rows["0"]["title"], "Rice & Beans")
            self.assertEqual(rows["0"]["directions"], "1. Prep — Rinse rice.\n2. Prep — Drain.")
            self.assertEqual(rows["0"]["ingredients"], "1 cup rice\nBeans")
            self.assertEqual(rows["0"]["step_count"], "2")
            self.assertEqual(rows["0"]["status"], "extracted")
            self.assertEqual(rows["1"]["download_status"], "collected")
            self.assertEqual(rows["1"]["status"], "needs_review")
            self.assertEqual(rows["2"]["extraction_status"], "incomplete")
            self.assertEqual({r["recipe_id"] for r in app.read_json(root/"needs_review.json")}, {"1","2","3"})
            review = app.read_json(root/"my_review.json")
            review[0]["title"] = "My custom title"
            app.save_json(root/"my_review.json", review)
            app.export(root)
            self.assertEqual(app.read_json(root/"my_review.json")[0]["title"], "My custom title")

    def test_parallel_limit_resume_and_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = argparse.Namespace(out=root, links=root/"links.json", workers=2,
                                      delay=1, limit=2, retry_failed=False)
            app.save_links(args.links, [{"board":"Food","source_url":"https://" + host + "/cake"}
                                        for host in ("a.example","a.example","b.example","c.example")])
            together = threading.Barrier(2, timeout=4)
            def fetch(url):
                together.wait()
                headers = Message()
                headers["Content-Type"] = "text/html"
                return url, headers, b"<title>Cake</title>"
            with patch.object(app.SiteFetcher, "fetch", side_effect=fetch) as mock:
                app.collect(args)
                self.assertEqual(mock.call_count, 2)
            pages = list((root/"pages").glob("*.json"))
            self.assertEqual(len(pages), 2)
            self.assertTrue(all(app.read_json(p)["status"] == "collected" for p in pages))
            with patch.object(app.SiteFetcher, "fetch", side_effect=ValueError("blocked")) as mock:
                app.collect(args)
                mock.assert_called_once_with("https://c.example/cake")
                app.collect(args)
                self.assertEqual(mock.call_count, 1)
                args.retry_failed = True
                app.collect(args)
                self.assertEqual(mock.call_count, 2)

    def test_redirects_share_host_lock_and_robots(self):
        fetcher = app.SiteFetcher(1)
        together = threading.Barrier(2, timeout=4)
        busy = threading.Lock()
        robots = []
        def request(url, **kwargs):
            if url.endswith("robots.txt"):
                robots.append(url)
                return 404, {}, b""
            if not url.startswith("https://shared.example/"):
                together.wait()
                return 302, {"Location":"https://shared.example/cake"}, b""
            self.assertTrue(busy.acquire(False))
            try:
                time.sleep(0.05)
                return 200, {}, b"ok"
            finally:
                busy.release()
        with patch.object(app, "public_url"), patch.object(fetcher, "paced"), patch.object(app, "request", request):
            with app.ThreadPoolExecutor(2) as pool:
                results = list(pool.map(fetcher.fetch, ["https://a.example/", "https://b.example/"]))
        self.assertEqual(len(results), 2)
        self.assertEqual(robots.count("https://shared.example/robots.txt"), 1)

    def test_retry_temporary_error_only(self):
        fetcher = app.SiteFetcher(1)
        replies = [(503, {}, b""), (200, {}, b"ok"), (403, {}, b"")]
        with patch.object(app, "public_url"), patch.object(fetcher, "allowed", return_value=0), \
                patch.object(fetcher, "paced") as pace, patch.object(app, "request", side_effect=replies):
            self.assertEqual(fetcher.fetch("https://a.example/")[2], b"ok")
            self.assertEqual(pace.call_count, 2)
            with self.assertRaisesRegex(ValueError, "403"):
                fetcher.fetch("https://a.example/")

    def test_json_migration(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            app.write_csv(root/"my_review.csv", app.REVIEW_FIELDS, [{"recipe_id":"x","my_notes":"Keep"}])
            app.export(root)
            self.assertFalse((root/"recipe_index.csv").exists())
            self.assertEqual(app.load_review(root)[0]["my_notes"], "Keep")
            links = root/"links.json"
            app.save_links(links, [{"board":"Food","source_url":"https://example.com/cake"}])
            self.assertEqual(app.read_links(links)[0][0]["boards"], ["Food"])

    def test_recipe_json_ld_and_image(self):
        page = """<html><head><title>Test cake</title>
        <script type="application/ld+json">{"@graph":[
        {"@type":"Recipe","name":"Cake","recipeIngredient":["1 cup flour"],
        "recipeInstructions":[{"@type":"HowToStep","text":"Mix and bake."}],
        "image":[{"contentUrl":"/cake.jpg"}]}]}</script></head>
        <body><main><p>Test recipe.</p></main></body></html>"""
        parsed = app.parse_page(page, "https://example.com/recipe")
        self.assertEqual(parsed["recipe_data"][0]["recipeIngredient"], ["1 cup flour"])
        self.assertEqual(parsed["photo_urls"], ["https://example.com/cake.jpg"])
        self.assertEqual(parsed["page_title"], "Test cake")

    def test_fallback_text(self):
        p = app.parse_page("<html><body><nav>Skip this</nav><article><h1>Rice</h1>"
                           "<p>Ingredients: rice, water.</p></article></body></html>",
                           "https://example.com/rice")
        self.assertIn("Ingredients: rice, water.", p["page_text"])
        self.assertNotIn("Skip this", p["page_text"])
        self.assertFalse(p["recipe_data"])

    def test_dedup_and_rejected_links(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "links.csv"
            app.write_csv(p, app.LINK_FIELDS, [
                {"board":"Food","source_url":"https://example.com/rice?utm_source=pinterest"},
                {"board":"Health Food","source_url":"https://example.com/rice"},
                {"board":"Desserts","source_url":"https://www.pinterest.com/pin/123/"},
            ])
            entries, bad = app.read_links(p)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["boards"], ["Food", "Health Food"])
            self.assertEqual(len(bad), 1)

    def test_ai_json_and_review_export(self):
        import json
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            rid = "0" * 16
            page = {"recipe_id":rid,"boards":["Food"],"source_url":"https://example.com/recipe",
                    "pins":[],"status":"collected","page_title":"Rice","photo_urls":["https://example.com/photo.jpg"],
                    "recipe_data":[{"name":"Rice"}]}
            app.save_json(root/"pages"/(rid+".json"), page)
            sample = {k:"" for k in app.STRING_FIELDS}
            sample.update(kind="recipe",title="Rice",summary="Simple rice",
                          ingredients=["1 cup rice"],directions=["Cook the rice."],review_notes=[])
            response = {"status":"completed","output":[{"type":"message","content":[
                {"type":"output_text","text":json.dumps(sample)}]}]}
            with patch.object(app, "api_json", return_value=response):
                result = app.summarize_page(page, "fake-key", "test-model")
            app.save_json(root/"summaries"/(rid+".json"), {**result,"status":"summarized"})
            app.export(root)
            self.assertIn("1 cup rice", (root/"cookbook_draft.txt").read_text())
            rows = app.read_json(root/"my_review.json")
            rows[0]["my_notes"] = "Family favorite"
            app.save_json(root/"my_review.json", rows)
            app.export(root)
            self.assertEqual(app.read_json(root/"my_review.json")[0]["my_notes"],"Family favorite")
            self.assertEqual(app.read_json(root/"my_review.json")[0]["photo_url"],"https://example.com/photo.jpg")

if __name__ == "__main__":
    unittest.main()
