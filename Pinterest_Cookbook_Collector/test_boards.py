import unittest
from collect_boards import remember, INITIAL, DETAIL, board_pin
from playwright.sync_api import sync_playwright

class BoardTest(unittest.TestCase):
    def test_board_labels(self):
        rows = {}
        for board in ['Food', 'Food', 'Desserts']:
            remember(rows, board, '123', 'Cake', 'https://example.org/cake?utm_source=test')
            remember(rows, board, '123', '', None)
        self.assertEqual(len(rows), 2)
        self.assertEqual({r['source_url'] for r in rows.values()}, {'https://example.org/cake'})

    def test_markup(self):
        with sync_playwright() as p:
            browser = p.firefox.launch()
            page = browser.new_page()
            page.set_content("""
                <base href="https://www.pinterest.com/">
                <div data-test-id="pin"><a href="/pin/123/?x">Cake</a></div>
                <div data-test-id="pin"><a href="/pin/456/">Sponsored</a></div>
                <a data-test-id="visit-site-button" href="https://example.org/cake">Visit</a>
            """)
            self.assertEqual(page.evaluate(INITIAL, "/food/"), [])
            self.assertEqual(page.evaluate(DETAIL, '123')[0], 'https://example.org/cake')
            browser.close()


    def test_recommendations(self):
        pin = dict(type="pin", id="123")
        self.assertFalse(board_pin(pin, "/food/"))
        self.assertTrue(board_pin(pin, "/food/", initial=True))
        pin["board"] = {"url": "/desserts/"}
        self.assertFalse(board_pin(pin, "/food/", initial=True))
        self.assertTrue(board_pin(pin, "/desserts/"))
