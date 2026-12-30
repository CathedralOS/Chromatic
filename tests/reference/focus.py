"""Independent check for the largest positive HTML tab index."""
import unittest

from .firefox import firefox


class FocusOrder(unittest.TestCase):
    def test_last_positive_before_default(self):
        with firefox() as browser:
            page = browser.new_page(java_script_enabled=False, offline=True)
            for raw, reflected in [(2147483646, 2147483646), (2147483647, 2147483647), (2147483648, 0)]:
                with self.subTest(tabindex=raw):
                    page.set_content(f'<input id=a tabindex=2><input id=b tabindex={raw}><input id=c>')
                    self.assertEqual(page.evaluate('document.querySelector("#b").tabIndex'), reflected)
                    for origin, key in [("#a", "Tab"), ("#c", "Shift+Tab")]:
                        with self.subTest(origin=origin, key=key):
                            page.focus(origin)
                            page.keyboard.press(key)
                            self.assertEqual(page.evaluate("document.activeElement.id"), "b")


if __name__ == "__main__":
    unittest.main()
