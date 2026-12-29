import json
import unittest
from unittest.mock import patch

from mrtor.automation import parse_feed
from mrtor.config import Rule
from mrtor.rss_assistant import parse, rank, infer, local_models
from mrtor.rss_dialog import WORDS
from mrtor.search import SearchResult


class RSSAssistantTests(unittest.TestCase):
    def test_examples_all_languages(self):
        for lang,w in WORDS.items():
            with self.subTest(lang=lang):
                draft = parse(w[1])
                name = draft.required[0]
                self.assertEqual(draft.required[1:], ("1080p","s2"))
                self.assertEqual(draft.rejected, ("dub",))
                self.assertTrue(draft.matches(name+".S02E12.1080p"))
                self.assertFalse(draft.matches(name+".S02E12.1080p.DUB"))
                self.assertFalse(draft.matches(name+".S20E12.1080p"))
                self.assertFalse(draft.matches(name+".S02E12.720p"))

    def test_real_feed_and_priority(self):
        draft = parse("Скачай сериал «Звёздный путь», 1080p, без дубляжа и трейлеров, категория:Сериалы, лента Новости",
                      ["Сериалы"], [("Новости","https://example.test/rss")])
        self.assertEqual(draft.feed, "https://example.test/rss")
        items = ["Звёздный.путь.S01E03.1080p", "Звёздный путь 1080p Дубляж",
                 "Звёздный путь 1080p Трейлер", "Не тот сериал 1080p", "Звёздный путь 720p"]
        data = "<rss><channel>" + "".join(
            f"<item><title>{s}</title><link>https://example.test/{i}.torrent</link></item>"
            for i,s in enumerate(items)) + "</channel></rss>"
        rules = [Rule(draft.include,draft.exclude,feed=draft.feed,category=draft.category,path="D:/test")]
        hits = parse_feed(data.encode(),draft.feed,rules)
        self.assertEqual([(h.title,h.category,h.path) for h in hits],[(items[0],"Сериалы","D:/test")])
        hits = parse_feed(data.encode(),draft.feed,[Rule("1080p",category="first"),*rules])
        self.assertEqual(hits[0].category,"first")

    def test_constraints_and_escaping(self):
        for phrase in ("Орбита 2 сезон 3 серия", "Орбита сезон 2 серия 3", "Орбита S02E03"):
            draft = parse(phrase)
            self.assertTrue(draft.matches("Орбита S02E03"),draft)
            self.assertFalse(draft.matches("Орбита S02E30"))
        draft = parse("сериал X, 1080p, без дубляжа")
        self.assertTrue(draft.matches("X.1080p"))
        self.assertFalse(draft.matches("XXX.1080p"))
        self.assertFalse(draft.matches("X.1080p.Dubbed"))
        self.assertFalse(parse('«Foo.*(test)»').matches("Foo ABC test"))
        for phrase in ("","без дубляжа","1080p","«Шоу», 1080p 720p","«Шоу», категория Ошибка","a"*513):
            with self.assertRaises(ValueError):
                parse(phrase)

    @patch("mrtor.rss_assistant.request_local")
    def test_only_local_models_and_structured_data(self, request):
        models = {"models":[{"name":name,"details":{"format":"gguf"}} for name in ["tiny:1b","other:cloud"]]}
        request.return_value = models
        self.assertEqual(local_models(),["tiny:1b"])
        with self.assertRaises(ValueError):
            infer("abc","other:cloud")
        payload = {"title":"Foo","include":["1080p"],"exclude":["dub"]}
        def response():
            return {"message":{"content":json.dumps(payload)}}
        request.side_effect = [models,response()]
        draft = infer("«Foo» 1080p without dubbed, feed News, category Video","tiny:1b",
                      ["Video"], [("News","https://example.test/secret")])
        self.assertEqual((draft.category,draft.feed), ("Video","https://example.test/secret"))
        prompt = request.call_args.args[1]["messages"][1]["content"]
        self.assertNotIn("News",prompt)
        self.assertNotIn("secret",prompt)
        self.assertTrue(draft.matches("Foo.1080p"))
        self.assertFalse(draft.matches("Foo.1080p.DUB"))
        payload["path"] = "D:/elsewhere"
        request.side_effect = [models,response()]
        with self.assertRaises(ValueError):
            infer("abc","tiny:1b")

    def test_ranking(self):
        def score(name="Film.1080p", size=2**30, seeds=15):
            return rank(SearchResult(name, "test", "magnet:?", size, seeds))
        self.assertGreater(score(),score(seeds=0))
        self.assertGreater(score(),score("Film.480p"))
        self.assertGreater(score(),score(size=30*2**30))
        self.assertGreater(score(),score("Film.1080p.mp4.scr",seeds=5000))
