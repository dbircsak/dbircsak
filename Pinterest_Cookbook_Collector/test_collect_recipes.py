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
    def test_atomic_retries_transient_windows_replace_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text("old", encoding="utf-8")
            replace = Path.replace
            error = PermissionError("file is in use")
            error.winerror = 5
            calls = []

            def flaky_replace(source, target):
                calls.append(source)
                if len(calls) == 1:
                    raise error
                return replace(source, target)

            with patch.object(Path, "replace", flaky_replace), patch.object(app.time, "sleep"):
                app.save_json(path, {"saved": True})
            self.assertEqual(app.read_json(path), {"saved": True})
            self.assertEqual(len(calls), 2)

    def test_atomic_does_not_retry_other_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(Path, "replace", side_effect=PermissionError("denied")) as replace:
                with self.assertRaises(PermissionError):
                    app.atomic(Path(tmp) / "manifest.json", "data")
            self.assertEqual(replace.call_count, 1)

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

    def test_retry_skips_missing_and_dns_without_consuming_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = argparse.Namespace(out=root, links=root/"links.json", workers=1,
                                      delay=1, limit=1, retry_failed=True)
            app.save_links(args.links, [{"source_url":f"https://example.org/{code}"}
                                        for code in (404, 410, "dns", "wrapped", 500, 200)])
            entries, _ = app.read_links(args.links)
            for entry, code in zip(entries, (404, 410, "dns", "wrapped", 500, 200)):
                data = dict(entry, status="collected" if code == 200 else "fetch_error",
                            error="" if code == 200 else f"Publisher returned HTTP {code}")
                if code == "dns":
                    data["error"] = "[Errno 11001] getaddrinfo failed"
                elif code == "wrapped":
                    data["error"] = "<urlopen error [Errno 11001] getaddrinfo failed>"
                app.save_json(root/"pages"/(entry["recipe_id"]+".json"), data)
            with patch.object(app, "download_page", return_value=("fetch_error", "test")) as download:
                app.collect(args)
                self.assertEqual(download.call_count, 1)
                self.assertEqual(download.call_args.args[1], entries[4])
                self.assertEqual(len(app.read_json(root/"recipes.json")), 6)
                download.reset_mock()
                args.retry_failed, args.retry_all_failed, args.limit = False, True, 0
                app.collect(args)
                self.assertEqual([call.args[1] for call in download.call_args_list], entries[:5])

    def test_import_saved_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = argparse.Namespace(out=root, folder=root)
            url = "http://www.foodnetwork.com/recipes/chef/cake-recipe.html"
            target = root/"pages"/"a.json"
            app.save_json(target, dict(recipe_id="a", source_url=url, boards=["Food"],
                                       pins=[], status="fetch_error", error="403"))
            file = root/"saved.htm"
            text = """<link rel="canonical" href="https://www.foodnetwork.com/recipes/chef/cake-recipe-1234567">
            <script type="application/ld+json">// <![CDATA[
            {"@type":"Recipe","name":"Cake","recipeIngredient":["Flour"],"recipeInstructions":["Bake"]}// ]]>
            </script><p>Private page content</p>"""
            file.write_text(text.replace("/chef/", "/unrelated/"))
            app.import_saved(args)
            self.assertEqual(app.read_json(target)["status"], "fetch_error")
            file.write_text(text)
            app.import_saved(args)
            saved = app.read_json(target)
            self.assertIn("Private page content", saved["page_text"])
            self.assertEqual(saved["source_url"], url)
            self.assertEqual(app.read_json(root/"recipes.json")[0]["status"], "extracted")
            app.import_saved(args)
            self.assertEqual(saved, app.read_json(target))
            old = dict(saved, page_text="", text_truncated=False)
            app.save_json(target, old)
            args.backfill_text = True
            app.import_saved(args)
            self.assertEqual(saved, app.read_json(target))
            app.save_json(target, old)
            file.write_text(text.replace('"Flour"', '"Sugar"'))
            app.import_saved(args)
            self.assertEqual(old, app.read_json(target))

    def test_ignored_recipe_skips_retry_all_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = argparse.Namespace(out=root, links=root/"links.json", workers=1,
                                      delay=1, limit=0, retry_failed=False, retry_all_failed=True)
            url = "https://example.org/pie"
            app.save_json(root/"ignored_recipes.json", [{"source_url":url}])
            app.save_links(args.links, [{"source_url":"http://example.org/pie"},
                                        {"source_url":url + "?smid=pin-share"}])
            for entry in app.read_links(args.links)[0]:
                app.save_json(root/"pages"/(entry["recipe_id"]+".json"), dict(entry, status="fetch_error"))
            with patch.object(app, "download_page") as fetch:
                app.collect(args)
                fetch.assert_not_called()
            self.assertEqual(app.read_json(root/"recipes.json"), [])
            self.assertEqual(app.read_json(root/"needs_review.json"), [])
            self.assertNotIn(app.exclusion_key(url + "?id=2"), app.excluded_urls(root))

    def test_standard_units(self):
        self.assertEqual(app.format_measurements("1 1/2 tablespoons plus 1/4 tsp salt"),
                         "1\u00bd tbsp plus \u00bc tsp salt")
        self.assertEqual(app.format_measurements("1 C flour, 1/16 teaspoon"), "1 C flour, 1/16 tsp")
        self.assertEqual(app.format_measurements("350 degrees F (175 C)"), "350\u00b0F (175\u00b0C)")
        self.assertEqual(app.format_measurements("Rotate 180 degrees."), "Rotate 180 degrees.")
        self.assertEqual(app.format_measurements("3/4 cup, 1/3-1/2 cup"), "\u00be cup, \u2153-\u00bd cup")

    def test_readable_times(self):
        self.assertEqual(app.readable_time("P0Y0M0DT1H5M0.000S"), "1 hr 5 min")
        self.assertEqual(app.readable_time("140m"), "2 hr 20 min")
        self.assertEqual(app.readable_time("45 minutes plus chilling"), "45 min plus chilling")
        self.assertEqual(app.readable_time("PT"), "")
        self.assertEqual(app.readable_time(""), "")

    def test_offline_recipe_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = dict(recipe_id="abc", status="extracted", title="<b>Salt &amp; Pepper</b>",
                          ingredients=["1/2 tsp salt (affiliate link)", "2 peppers"],
                          directions=["Advertisement", "<script>tracking()</script>Bake at 350 F for 20 minutes."],
                          photo_urls=["unneeded"])
            app.save_json(root/"recipes.json", [source, {"status":"fetch_error"}, {"status":"needs_review"}])
            with patch.object(app, "api_json") as api:
                app.prepare_ai(root)
                api.assert_not_called()
            self.assertEqual(app.read_json(root/"ai_input.json"), [
                dict(recipe_id="abc", title="Salt & Pepper", ingredients=["1/2 tsp salt", "2 peppers"],
                     directions=["Bake at 350 F for 20 minutes."])])
            self.assertEqual(app.read_json(root/"recipes.json")[0], source)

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

    def test_windows_issuer_retry(self):
        error = app.ssl.SSLCertVerificationError("missing issuer")
        error.verify_code = 20
        failure = app.urllib.error.URLError(error)
        url = "https://example.com/robots.txt"
        with patch.object(app, "windows_opener", return_value="native"), patch.object(
                app, "request", side_effect=[failure, (200, {}, b"ok")]) as req:
            self.assertEqual(app.publisher_request(url, headers={}, maximum=42)[2], b"ok")
            req.assert_called_with(url, headers={}, maximum=42, opener="native")
        with patch.object(app, "windows_opener", return_value=None), patch.object(app, "request", side_effect=failure):
            with self.assertRaises(app.urllib.error.URLError):
                app.publisher_request(url, headers={}, maximum=42)

    def test_certificate_errors_stay_blocked(self):
        for code in (62, 10, 18):
            error = app.ssl.SSLCertVerificationError("invalid certificate")
            error.verify_code = code
            with patch.object(app, "windows_opener") as native, patch.object(app, "request", side_effect=error):
                with self.assertRaises(app.ssl.SSLCertVerificationError):
                    app.publisher_request("https://example.com/", headers={}, maximum=42)
                native.assert_not_called()

    def test_redirected_policy_applies_to_original_host(self):
        fetcher = app.SiteFetcher(1)
        replies = [(301, {"Location":"https://other.example/robots.txt"}, b""),
                   (307, {"Location":"/policy"}, b""),
                   (200, {}, b"User-agent: *\nDisallow: /secret\nCrawl-delay: 4")]
        with patch.object(app, "public_url"), patch.object(fetcher, "paced"), patch.object(app, "request", side_effect=replies) as req:
            with self.assertRaisesRegex(ValueError, "disallows"):
                fetcher.fetch("http://a.example/secret")
            self.assertEqual(fetcher.allowed("http://a.example/open"), 4)
            self.assertEqual(req.call_count, 3)
            self.assertEqual(req.call_args.args[0], "https://other.example/policy")
            self.assertNotIn("https://other.example", fetcher.robots)

    def test_policy_redirect_failures(self):
        for response, message in [
            ((302, {}, b""), "missing Location"),
            ((308, {"Location":"/robots.txt"}, b""), "loop"),
            ((303, {"Location":"https://127.0.0.1/robots.txt"}, b""), "Private"),
            ((403, {}, b""), "403"),
            ((200, {}, b"<html>Login</html>"), "markup"),
        ]:
            fetcher = app.SiteFetcher(1)
            with self.subTest(message), patch.object(app, "request", return_value=response) as req:
                with self.assertRaisesRegex(ValueError, message):
                    fetcher.fetch("https://8.8.8.8/recipe")
                req.assert_called_once()

    def test_policy_redirect_limit(self):
        replies = [(302, {"Location":f"/hop{i}"}, b"") for i in range(6)]
        fetcher = app.SiteFetcher(1)
        with patch.object(app, "public_url"), patch.object(fetcher, "paced"), patch.object(app, "request", side_effect=replies):
            with self.assertRaisesRegex(ValueError, "Too many"):
                fetcher.fetch("https://a.example/recipe")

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

    def test_social_tracking_preserves_recipe_identifiers(self):
        base = "https://example.org/recipe"
        tracking = ("client_service_id=31198&Service_User_ID=1.78e+16"
                    "&client_service_name=mag&supported_service_name=instagram_publishing")
        self.assertEqual(app.clean_url(base + "?" + tracking), base)
        query = "?id=123&flavor=lemon&flavor=lime&print="
        self.assertEqual(app.clean_url(base + query + "&" + tracking), base + query)
        with tempfile.TemporaryDirectory() as tmp:
            links = Path(tmp)/"links.json"
            app.save_links(links, [{"board":"Food", "source_url":base + "?" + tracking},
                                   {"board":"Desserts", "source_url":base},
                                   {"board":"Food", "source_url":base + "?id=3"}])
            entries, rejected = app.read_links(links)
            self.assertFalse(rejected)
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0]["boards"], ["Food", "Desserts"])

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
