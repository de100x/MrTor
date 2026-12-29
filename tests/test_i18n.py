from pathlib import Path
from string import Formatter
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mrtor.i18n import ENGLISH, LANGUAGES, TRANSLATIONS, localized, system_language
from mrtor.storage import Storage


class LanguageTests(unittest.TestCase):
    def test_all_messages_render_in_each_language(self):
        for code, _ in LANGUAGES:
            for source in ENGLISH:
                with self.subTest(code=code, source=source):
                    template = localized(source, code)
                    self.assertTrue(template.strip())
                    self.assertNotRegex(template, r"9710\d|<unk>|▁|BELG\{")
                    self.assertEqual(template.count("\n"), source.count("\n"))
                    self.assertTrue(template.format(*range(10)))
                    if code != "ru":
                        self.assertNotRegex(template, "[а-яА-ЯёЁ]")

    def test_ui_language_preferences(self):
        with patch("PySide6.QtCore.QLocale.system") as system:
            for tags, expected in [(["es-MX"], "es"), (["tr_TR"], "tr"), (["fr-FR", "de-AT"], "fr"),
                                   (["pt_BR"], "pt-BR"), (["pt-PT"], "pt-BR"), (["pl-PL"], "pl"), (["it-IT"], "it"),
                                   (["ru-RU"], "ru"), (["ja-JP"], "en")]:
                system.return_value.uiLanguages.return_value = tags
                self.assertEqual(system_language(), expected)

    def test_detect_only_once_per_profile(self):
        with TemporaryDirectory() as temp:
            for detected, expected in [("tr", "tr"), ("de", "tr"), ("de", "es")]:
                store = Storage(Path(temp))
                try:
                    with patch("mrtor.storage.system_language", return_value=detected):
                        settings = store.settings()
                        self.assertEqual(settings.language, expected)
                        if detected == "de":
                            settings.language = "es"
                            store.save_settings(settings)
                finally:
                    store.close()

    def test_catalogs_cover_all_templates(self):
        def fields(template):
            return sorted(field for _, field, _, _ in Formatter().parse(template) if field is not None)

        self.assertEqual(set(TRANSLATIONS), set(dict(LANGUAGES)) - {"ru", "en"})
        for code, catalog in TRANSLATIONS.items():
            self.assertEqual(set(catalog), set(ENGLISH.values()))
            for source, english in ENGLISH.items():
                with self.subTest(code=code, source=source):
                    self.assertTrue(catalog[english])
                    self.assertEqual(fields(source), fields(catalog[english]))
