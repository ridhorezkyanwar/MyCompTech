"""Static checks for the MyCompTech landing page.

Standard library only, so CI does not need npm or a browser. The tests verify
the HTML shell, internal navigation, committed images, CDN integrity, and the
client-side-only behaviour promised by the README.
"""

from __future__ import annotations

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "my-company"


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.anchors: list[str] = []
        self.assets: list[str] = []
        self.stylesheets: list[dict[str, str]] = []
        self.titles: list[str] = []
        self.scripts: list[str] = []
        self.images: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: (value or "") for key, value in attrs}
        if data.get("id"):
            self.ids.add(data["id"])
        if tag == "a" and data.get("href", "").startswith("#"):
            self.anchors.append(data["href"][1:])
        if tag == "link" and data.get("href"):
            self.assets.append(data["href"])
            self.stylesheets.append(data)
        if tag == "script" and data.get("src"):
            self.assets.append(data["src"])
            self.scripts.append(data["src"])
        if tag == "img" and data.get("src"):
            self.assets.append(data["src"])
            self.images.append(data["src"])
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and data.strip():
            self.titles.append(data.strip())


def parse() -> tuple[str, _Collector]:
    text = (SITE / "index.html").read_text(encoding="utf-8")
    parser = _Collector()
    parser.feed(text)
    return text, parser


class SiteTest(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        for path in (
            SITE / "index.html",
            SITE / "style.css",
            SITE / "script.js",
            SITE / "assets",
            ROOT / "README.md",
            ROOT / "LICENSE",
        ):
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertTrue(path.exists(), f"{path} is missing")
        self.assertTrue(any((SITE / "assets").iterdir()), "assets directory is empty")

    def test_document_metadata(self) -> None:
        text, parser = parse()
        self.assertIn('<html lang="en">', text)
        self.assertIn('<meta charset="UTF-8"', text)
        self.assertIn('name="viewport"', text)
        self.assertEqual(parser.titles, ["MyCompTech"])

    def test_internal_anchors_resolve(self) -> None:
        _text, parser = parse()
        missing = sorted(anchor for anchor in parser.anchors if anchor not in parser.ids)
        self.assertEqual(missing, [], f"anchors without targets: {missing}")

    def test_local_assets_exist(self) -> None:
        _text, parser = parse()
        local = [asset for asset in parser.assets if not re.match(r"^(https?:)?//", asset)]
        self.assertIn("style.css", local)
        self.assertIn("script.js", [Path(asset).name for asset in local])
        for asset in local:
            with self.subTest(asset=asset):
                self.assertTrue((SITE / unquote(asset)).is_file(), f"missing asset: {asset}")

    def test_all_images_are_committed_and_described(self) -> None:
        _text, parser = parse()
        self.assertTrue(parser.images, "expected at least one image")
        for image in parser.images:
            with self.subTest(image=image):
                self.assertTrue((SITE / unquote(image)).is_file(), f"missing image: {image}")

    def test_bootstrap_cdn_is_integrity_pinned(self) -> None:
        _text, parser = parse()
        bootstrap = [sheet for sheet in parser.stylesheets if "bootstrap" in sheet.get("href", "")]
        self.assertEqual(len(bootstrap), 1, "expected one Bootstrap stylesheet")
        sheet = bootstrap[0]
        self.assertTrue(sheet.get("integrity", "").startswith("sha384-"), "Bootstrap needs SRI")
        self.assertEqual(sheet.get("crossorigin"), "anonymous")

    def test_no_mixed_content(self) -> None:
        _text, parser = parse()
        insecure = [asset for asset in parser.assets if asset.startswith("http://")]
        self.assertEqual(insecure, [], f"insecure URLs: {insecure}")

    def test_javascript_is_client_side_only(self) -> None:
        script = (SITE / "script.js").read_text(encoding="utf-8")
        for forbidden in ("fetch(", "XMLHttpRequest", "sendBeacon", "localStorage", "sessionStorage", "http://", "https://"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, script)

    def test_javascript_keeps_its_visual_contract(self) -> None:
        script = (SITE / "script.js").read_text(encoding="utf-8")
        self.assertIn('querySelector(".title")', script)
        self.assertIn("setTimeout", script)
        self.assertIn("colors", script)
        self.assertIn('addEventListener("click"', script)

    def test_readme_documents_the_new_checks(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("tests/test_site.py", readme)
        self.assertNotIn("tidak memiliki script build atau test npm.", readme)


if __name__ == "__main__":
    unittest.main()
