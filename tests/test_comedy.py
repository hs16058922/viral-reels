"""The mixed-format pipeline: format choice, fact and answer guards, photos, timing, captions, queue, learning, slots."""
import datetime as dt
import json
import unittest
from unittest import mock

from automation.comedy import build, formats, post

UTC = dt.timezone.utc
PHOTO = lambda n: {"file": f"File:{n}.jpg", "url": f"https://x/{n}.jpg", "w": 1600, "h": 1000, "desc": n,  # noqa: E731
                   "credit": f"{n} (CC BY-SA 4.0)"}


class TestFormats(unittest.TestCase):
    def test_format_is_random_but_never_twice_in_a_row(self):
        recent = [{"series": "mummy_logic"}, {"series": "horror"}, {"series": "dadi_verdict"}]
        with mock.patch("automation.comedy.learn.series_weights", return_value={}):
            picks = {formats.choose(recent) for _ in range(200)}
        self.assertEqual(picks, {"story", "money", "quiz"})

    def test_numbers_must_come_from_the_source(self):
        src = "The company lost $1,200 million in 2019 and had 9 founders."
        beats = [{"text": "2019 में कंपनी ने 1200 मिलियन डॉलर गंवाए", "stat": "$1,200M"}, {"text": "9 लोग, 3 साल", "stat": ""}]
        self.assertEqual(formats.invented_numbers(beats, src), [])
        beats.append({"text": "आज कंपनी 5000 करोड़ की है", "stat": "₹5,000 करोड़"})
        self.assertEqual(formats.invented_numbers(beats, src), ["5000"])

    def test_beats_are_cleaned_and_bounded(self):
        data = {"beats": [{"text": f"यह बीट नंबर {i} है और कहानी आगे बढ़ती है अब 😱", "stat": 5} for i in range(8)] + ["junk"]}
        beats = formats.beats_from(data, 7, 9)
        self.assertEqual(len(beats), 8)
        self.assertNotIn("😱", beats[0]["text"])
        self.assertEqual((beats[0]["stat"], beats[0]["scare"]), ("5", False))
        with self.assertRaises(ValueError):
            formats.beats_from({"beats": data["beats"][:3]}, 7, 9)

    def test_every_beat_gets_a_photo_and_photos_are_not_repeated_while_others_remain(self):
        photos = [PHOTO("a"), PHOTO("b")]
        beats = [{"text": "1", "image": 1}, {"text": "2", "image": 1}, {"text": "3", "image_query": "fort"}, {"text": "4"}]
        with mock.patch.object(formats, "commons", return_value=[PHOTO("c")]):
            formats.illustrate(beats, photos)
        self.assertEqual([b["photo"]["file"][5] for b in beats], ["b", "a", "c", "c"])
        beats = [{"text": "1", "image": 0}, {"text": "2", "image": 0}]  # out of article photos: search the topic
        with mock.patch.object(formats, "commons", return_value=[PHOTO("lake")]) as search:
            formats.illustrate(beats, [PHOTO("a")], "Roopkund")
        self.assertEqual([b["photo"]["file"] for b in beats], ["File:a.jpg", "File:lake.jpg"])
        search.assert_called_once_with("Roopkund", 12)
        with self.assertRaises(ValueError):
            formats.illustrate([{"text": "x"}], [])

    def test_photo_search_keeps_matching_photos_and_shortens_an_empty_search(self):
        bus, passbook = {**PHOTO("Old bus interior"), "desc": "an old bus"}, {**PHOTO("USSR passbook"), "desc": "savings"}
        self.assertTrue(formats.relevant(bus, ["old", "bus", "interior"]))
        self.assertFalse(formats.relevant(passbook, ["banking", "transaction", "ledger"]))
        pages = lambda ps: {"query": {"pages": {str(i): {"title": p["file"], "imageinfo": [{  # noqa: E731
            "mime": "image/jpeg", "width": 1200, "height": 800, "url": p["url"],
            "extmetadata": {"LicenseShortName": {"value": "CC0"}, "ImageDescription": {"value": p["desc"]}}}]}
            for i, p in enumerate(ps)}}}
        with mock.patch.object(formats, "_api", side_effect=[{}, pages([passbook, bus])]) as api:
            got = formats.commons("old bus foggy night")
        self.assertEqual([p["file"] for p in got], ["File:Old bus interior.jpg"])
        self.assertIn("old bus foggy filemime", api.call_args_list[1].kwargs["gsrsearch"])

    def test_quiz_keeps_only_answers_a_second_model_agrees_with(self):
        q = {"q": "2, 4, 8, ?", "options": ["10", "16", "12"], "answer": 1, "why": "हर बार दोगुना"}
        good = json.dumps({"title": "t", "hook_text": "h", "intro": "चलो", "questions": [q, q, q], "caption": "c?"})
        with mock.patch.object(formats.llm, "ask", side_effect=[good, json.dumps({"answers": [1, 0, 1]}),
                                                                good, json.dumps({"answers": [1, 1, 1]})]) as ask:
            s = formats.quiz([], "")
        self.assertEqual(len(s["questions"]), 3)
        self.assertIn("disputed", ask.call_args_list[2].args[0])  # the retry says why


class TestBuild(unittest.TestCase):
    def test_quiz_becomes_question_answer_pairs_with_thinking_time(self):
        q = {"q": "सवाल?", "options": ["अ", "ब", "स"], "answer": 2, "why": "क्योंकि"}
        beats = build.spoken({"format": "quiz", "intro": "चलो", "questions": [q, q, q]})
        self.assertEqual([b["kind"] for b in beats], ["say", "question", "answer"] * 1 + ["question", "answer"] * 2)
        self.assertEqual(beats[2]["text"], "जवाब है: स. क्योंकि")
        with mock.patch.object(build.voice, "duration", return_value=2.0):
            total = build.timeline(beats[:3], ["a", "b", "c"], "quiz")
        self.assertAlmostEqual(beats[2]["t"], 0.1 + 2.0 + 0.15 + 2.0 + build.THINK)
        self.assertAlmostEqual(total, beats[2]["t"] + 2.0 + build.TAIL)
        p = build.props({"format": "quiz", "label": "L", "hook_text": "H"}, beats[:3], total, "run/x/mix.wav")
        self.assertEqual(p["beats"][1]["end"], p["beats"][2]["start"])
        self.assertEqual(p["beats"][1]["quiz"]["level"], 1)

    def test_caption_credits_photos_and_never_asks_for_engagement(self):
        text = post.caption({"title": "डायटलोव पास", "label": "सच्ची कहानी #2", "caption": "आपको क्या लगता है?",
                             "hashtags": ["#rahasya"], "source": "https://en.wikipedia.org/wiki/X", "credits": ["A (CC BY-SA 4.0)"]})
        self.assertTrue(text.startswith("डायटलोव पास | सच्ची कहानी #2"))
        self.assertIn("Photos: A (CC BY-SA 4.0)", text)
        self.assertIn("wikipedia.org/wiki/X", text)
        for ask in ("भेजो", "फॉलो", "टैग", "कमेंट", "शेयर"):
            self.assertNotIn(ask, text)


class TestQueue(unittest.TestCase):
    def test_old_format_reels_leave_the_stock(self):
        from automation.comedy import queue
        assets = [{"name": n, "createdAt": f"2026-12-1{i}"} for i, n in enumerate(
            ["mummy_logic_3_12190800.json", "mummy_logic_3_12190800_reel.mp4", "story_1_12261300.json",
             "story_1_12261300_reel.mp4", "quiz_2_12262100.json"])]
        with mock.patch.dict("os.environ", {"GITHUB_REPOSITORY": "x/y", "GH_TOKEN": "t"}), \
                mock.patch.object(queue, "_gh", return_value=json.dumps({"assets": assets})), \
                mock.patch.object(queue.subprocess, "run") as run:
            self.assertEqual(queue.ready(), ["story_1_12261300", "quiz_2_12262100"])
        self.assertEqual([c.args[0][4] for c in run.call_args_list], ["mummy_logic_3_12190800.json", "mummy_logic_3_12190800_reel.mp4"])


class TestLearn(unittest.TestCase):
    def test_playbook_reaches_the_writer(self):
        import json
        import tempfile
        from pathlib import Path
        from automation.comedy import learn
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "pb.json"
            with mock.patch.object(learn, "PLAYBOOK", f):
                self.assertEqual(learn.playbook_prompt(), "")
                f.write_text(json.dumps({"confidence": "low", "lean_into": ["exam-season jokes"], "avoid": ["puns"],
                                         "hook_advice": "show the game in frame 1"}))
                block = learn.playbook_prompt()
                self.assertIn("exam-season jokes", block)
                self.assertIn("Avoid: puns", block)
                self.assertIn("First 3 seconds: show the game in frame 1", block)

    def test_series_stats_drive_how_often_a_series_comes_up(self):
        import tempfile
        from pathlib import Path
        from automation.comedy import learn
        row = lambda s, v, sh=0: {"series": s, "views": v, "shares": sh, "sends_per_1k": 1000 * sh / v, "comments": 0,  # noqa: E731
                                  "completion": 0.5, "skip_rate": 30.0, "age_hours": 30}
        rows = [row("story", 3000, 3)] * 3 + [row("quiz", 1000)] * 3 + [row("horror", 9000)] * 2 + \
            [{**row("story", 50000), "age_hours": 2}, {"views": 400, "age_hours": 50}]
        stats = learn.by_series(rows)
        self.assertEqual(stats["story"]["episodes"], 3)  # the fresh episode waits a day
        self.assertEqual(stats["story"]["sends_per_1k"], 1.0)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "stats.json"
            f.write_text(json.dumps(rows))
            with mock.patch.object(learn, "STATS", f):
                w = learn.series_weights()
        self.assertEqual(w, {"story": 1.5, "quiz": 0.5})  # horror has too few reels to judge

    def test_every_post_relearns_unless_just_refreshed(self):
        import datetime as dt
        import json
        import tempfile
        from pathlib import Path
        from automation.comedy import learn
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "pb.json"
            with mock.patch.object(learn, "PLAYBOOK", f), mock.patch.object(learn, "main") as relearn:
                learn.refresh()  # no playbook yet
                f.write_text(json.dumps({"updated": dt.datetime.now(dt.timezone.utc).isoformat()}))
                learn.refresh()  # fresh: reuse
                f.write_text(json.dumps({"updated": (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).isoformat()}))
                learn.refresh()  # stale: relearn
                relearn.side_effect = RuntimeError("instagram down")
                learn.refresh()  # failures never block a post
            self.assertEqual(relearn.call_count, 3)


class TestSlots(unittest.TestCase):
    def test_posts_once_per_slot_and_sleeps_otherwise(self):
        with mock.patch.object(post, "SLOTS", "07:30,14:00,16:00"), mock.patch.object(post, "PAUSED") as paused:
            paused.exists.return_value = False
            old = [{"published_at": "2026-12-06T02:00:00"}]
            slot = dt.datetime(2026, 12, 6, 14, 5, tzinfo=UTC)
            self.assertTrue(post.due(slot, old))
            self.assertEqual(post.wait_seconds(slot, old), 0)
            just = old + [{"published_at": "2026-12-06T14:02:00"}]
            self.assertFalse(post.due(slot, just))
            self.assertEqual(post.wait_seconds(slot, just), (dt.datetime(2026, 12, 6, 15, 59, tzinfo=UTC) - slot).total_seconds())
            self.assertFalse(post.due(dt.datetime(2026, 12, 6, 10, 0, tzinfo=UTC), old))
            paused.exists.return_value = True
            self.assertFalse(post.due(slot, old))


if __name__ == "__main__":
    unittest.main()
