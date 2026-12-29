from pathlib import Path
import unittest

from mrtor.organize import LABELS, layout


class MediaTests(unittest.TestCase):
    def test_mix(self):
        names = ["Long.Name.1998.1080p.mkv", "Long.Name.1998.1080p.ru.srt",
                 "Artist/Album/01.Track.flac", "Show.2x04.mp4", "read.me"]
        result = layout(dict(enumerate(map(Path, names))), "ru")
        self.assertEqual(result, {0: "Фильмы/Long Name (1998)/Long Name (1998).mkv",
                                  1: "Фильмы/Long Name (1998)/Long Name (1998).ru.srt",
                                  2: "Музыка/Artist/Album/01 Track.flac",
                                  3: "Сериалы/Show/Сезон 02/Show S02E04.mp4"})

    def test_template_and_locales(self):
        for lang, words in LABELS.items():
            output = layout({0: Path("X.S1E2.mkv")}, lang, "Correct", "{series}-{season}-{episode}{ext}")
            self.assertEqual(output[0], f"{words[1]}/Correct/{words[3]} 01/Correct-01-02.mkv")
        self.assertEqual(len(LABELS), 9)
