import json
import re
import unittest

from mrtor.i18n import LANGUAGES, TRANSLATIONS
from tools.build_portable import release_documents, write_documents


class ReleaseLanguages(unittest.TestCase):
    def test_portable_documents_fit_105_updater(self):
        from io import BytesIO
        from zipfile import ZipFile
        package = BytesIO()
        with ZipFile(package, "w") as archive:
            write_documents(archive, "MrTor-Portable", release_documents("2.0.0"))
        with ZipFile(package) as archive:
            files = {path.split("/", 1)[1]: archive.read(path).decode("utf8") for path in archive.namelist() if not path.endswith(".gif")}
            self.assertTrue(archive.read("MrTor-Portable/docs/v2/fluid.gif").startswith(b"GIF8"))
        self.assertEqual(len(files), 29 + 18 * len(LANGUAGES))
        self.assertEqual(files["change.log"], files["docs/change.txt"])
        for name, body in files.items():
            self.assertTrue(name.startswith("docs/") or name in ("README.txt", "change.log"))
            if "README" in name:
                for link in re.findall(r"→ ([\w./-]+\.(?:md|txt))", body):
                    self.assertIn(("docs/" if name.startswith("docs/") else "") + link, files)

    def test_document_sets(self):
        documents = release_documents("2.0.0")
        self.assertEqual(len(documents), 1 + (3 + 18) * len(LANGUAGES))
        names = {name for _, name in documents}
        self.assertEqual(len(names), len(documents))
        for code, _ in LANGUAGES:
            prefix = "docs/v2/" + code.upper().replace("-", "_") + "/"
            index = next(path for path, name in documents if name == prefix + "index.md")
            links = set(re.findall(r"\]\(([a-z]+\.md)\)", index.read_text("utf8")))
            self.assertEqual(len(links), 17)
            for link in links:
                self.assertIn(prefix + link, names)
        for source, name in documents:
            body = source.read_text(encoding="utf-8")
            if name.startswith("README"):
                for link in re.findall(r"docs/[\w-]+\.md", body):
                    self.assertIn(link, names)
                self.assertIn("Ctrl+Q", body)
            if "web-api" in name:
                example = body.split("```json\n")[1].split("\n```")[0]
                self.assertEqual(json.loads(example)["method"], "torrent-get")
                self.assertIn("X-Transmission-Session-Id", body)

    def test_file_filters_and_protocols(self):
        for code, catalog in TRANSLATIONS.items():
            for key, value in catalog.items():
                for token in ("*.torrent", "*.mrtor.json", "magnet:", "mrtor://", "MrTor"):
                    if token in key:
                        self.assertIn(token, value, (code, key))
