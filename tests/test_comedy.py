"""बंटी का घर pipeline: series and episodes, idea selection, script repair, shots, voices, learning, slots."""
import datetime as dt
import json
import unittest
from unittest import mock

from automation.comedy import build, cast, ideas, post, script, voice

UTC = dt.timezone.utc
PAIR = ["mummy", "bunty"]


def sketch(**kw):
    s = {"title": "गीज़र 😂", "hook_text": "गीज़र का टाइम-टेबल", "place": "moon", "time": "noon",
         "lines": [{"who": "mummy", "text": "बंटी, गीज़र पाँच मिनट से ज़्यादा चला तो बिल तेरे नाम", "emotion": "angry", "action": "walk_in"},
                   {"who": "bunty", "text": "मम्मी, पाँच मिनट में तो पानी गरम भी नहीं होता!", "emotion": "furious", "shot": "zoom"},
                   {"who": "papa", "text": "मैं कौन हूँ", "emotion": "happy"},
                   {"who": "mummy", "text": "तो ठंडे पानी से नहा, सेहत भी बनेगी", "emotion": "smug", "shot": "reaction"},
                   {"who": "bunty", "text": "और आप?", "emotion": "confused"},
                   {"who": "mummy", "text": "मैं तो सुबह चार बजे नहा लेती हूँ... जब तेरे पापा का गीज़र चलता है", "emotion": "smug",
                    "action": "moonwalk", "reactions": {"bunty": "shocked", "papa": "happy"}}]}
    s.update(kw)
    return s


class TestShow(unittest.TestCase):
    def test_cast_and_series_are_consistent(self):
        for cid, c in cast.CAST.items():
            self.assertIn(c["voice"], voice.PROFILES, cid)
            for k, opts in (("body", ("thin", "round", "tall", "short", "kid", "muscular")),
                            ("outfit", ("kurta", "shirt", "tshirt", "saree", "suit", "vest", "hoodie"))):
                self.assertIn(c["look"][k], opts, cid)
        for sid, sr in cast.SERIES.items():
            for pair in sr["pairs"]:
                self.assertTrue(set(pair) <= set(cast.CAST), sid)
                self.assertNotEqual(voice.PROFILES[cast.CAST[pair[0]]["voice"]][0],
                                    voice.PROFILES[cast.CAST[pair[1]]["voice"]][0], f"{sid}: two speakers, one voice")

    def test_topical_hooks_follow_the_date(self):
        self.assertIn("winter", cast.topical(dt.date(2026, 12, 28)))  # a range across New Year
        self.assertIn("winter", cast.topical(dt.date(2027, 1, 5)))
        self.assertIn("board exams", cast.topical(dt.date(2027, 2, 20)))
        self.assertIn("July", cast.topical(dt.date(2027, 7, 1)))  # past the calendar: the month itself

    def test_series_rotate_and_serials_continue(self):
        recent = [{"series": "mummy_logic"}, {"series": "dadi_verdict"}]
        with mock.patch("automation.comedy.learn.series_weights", return_value={}):
            self.assertNotIn(script.choose_series(recent), ("mummy_logic", "dadi_verdict"))
        self.assertEqual(script.episode("mummy_logic", recent + [{"series": "mummy_logic"}])[0], 3)
        rishta = [{"series": "rishta", "summary": f"s{i}"} for i in range(5)]  # parts 1-4, then part 1 of a new arc
        part, serial = script.episode("rishta", rishta)
        self.assertEqual(part, 2)
        self.assertIn("Part 1: s4", serial)
        self.assertNotIn("s3", serial)
        self.assertEqual(script.episode("rishta", [])[0], 1)
        self.assertEqual(script.label("rishta", 2), "रिश्ता आया है • पार्ट 2")
        self.assertEqual(script.label("mummy_logic", 7), "मम्मी लॉजिक #7")


class TestIdeas(unittest.TestCase):
    def test_near_repeats_are_dropped(self):
        games = [{"game": "Mummy times every bath with the cooker whistle"},
                 {"game": "Mummy times every bath with the cooker whistles"},
                 {"game": "Dadi reviews Bunty's gym selfies like a film critic"}]
        self.assertEqual(len(ideas.dedupe(games, [])), 2)
        self.assertEqual(len(ideas.dedupe(games, ["Dadi reviews Bunty's gym selfie like a film critic"])), 1)

    def test_pitches_from_both_families_keep_only_valid_pairs(self):
        reply = json.dumps({"games": [{"game": "Mummy rations hot water by the cooker whistle", "pair": PAIR},
                                      {"game": "Mummy bills Papa for the AC", "pair": ["papa", "dadi"]}]})
        with mock.patch.object(ideas.llm, "ask", side_effect=[reply, RuntimeError("down")]) as ask, \
                mock.patch("automation.comedy.learn.playbook_prompt", return_value=""):
            games = ideas.pitch("mummy_logic", [])
        self.assertEqual([g["family"] for g in games], ["gemini"])
        self.assertEqual([c.kwargs["family"] for c in ask.call_args_list], ["gemini", "openrouter"])

    def test_round_robin_follows_both_judges(self):
        games = [{"game": f"g{i}", "pair": PAIR, "family": "gemini"} for i in range(5)]

        def judge(prompt, **_):  # both judges always prefer the higher-numbered game
            pairs = [line for line in prompt.splitlines() if line[:1].isdigit()]
            return json.dumps({"winners": ["A" if int(ln.split("A: g")[1][0]) > int(ln.split("B: g")[1][0]) else "B"
                                           for ln in pairs]})
        with mock.patch.object(ideas.llm, "ask", side_effect=judge) as ask:
            self.assertEqual(ideas.round_robin(games)["game"], "g4")
        self.assertEqual(ask.call_count, 2)  # one call per family for all 10 duels
        with mock.patch.object(ideas.llm, "ask", side_effect=RuntimeError("no judges")):
            self.assertIn(ideas.round_robin(games), games)  # no judge at all: still a winner


class TestScript(unittest.TestCase):
    def test_clean_repairs_what_the_model_gets_wrong(self):
        s = script.clean(sketch(), PAIR, ["kitchen", "living_room"])
        self.assertEqual((s["place"], s["time"]), ("kitchen", "day"))
        self.assertNotIn("😂", s["title"])
        self.assertEqual(len(s["lines"]), 5)  # the stranger's line is dropped
        self.assertEqual(s["lines"][0]["action"], "point")  # nobody walks in on frame 1
        self.assertEqual((s["lines"][1]["emotion"], s["lines"][1]["shot"]), ("neutral", "close"))
        self.assertEqual(s["lines"][2]["shot"], "reaction")
        self.assertEqual(s["lines"][-1]["action"], "none")
        self.assertEqual(s["lines"][-1]["reactions"], {"bunty": "shocked"})

    def test_rejects_unusable_sketches(self):
        with self.assertRaises(ValueError):  # only one character speaks
            script.clean(sketch(lines=[ln for ln in sketch()["lines"] if ln["who"] == "mummy"]), PAIR, ["kitchen"])
        with self.assertRaises(ValueError):  # far too long for 15-20 seconds
            script.clean(sketch(lines=sketch()["lines"] * 2), PAIR, ["kitchen"])

    def test_clarity_check(self):
        s = script.clean(sketch(), PAIR, ["kitchen"])
        with mock.patch.object(script.llm, "ask", return_value='{"joke": "x", "clear": false, "problem": "line 5"}') as ask:
            self.assertEqual(script.unclear(s), "line 5")
        self.assertIn("मम्मी: बंटी, गीज़र", ask.call_args.args[0])  # the stranger sees names, not ids
        self.assertEqual(ask.call_args.kwargs["family"], "openrouter")
        with mock.patch.object(script.llm, "ask", return_value='{"joke": "x", "clear": true, "problem": ""}'):
            self.assertEqual(script.unclear(s), "")
        with mock.patch.object(script.llm, "ask", side_effect=RuntimeError("down")):
            self.assertEqual(script.unclear(s), "")  # a broken check never blocks a reel

    def test_edit_tightens_and_removes_formal_hindi(self):
        tight = [{"who": "mummy", "text": "गीज़र बंद करो"}, {"who": "bunty", "text": "अभी तो चालू किया है"}]
        with mock.patch.object(script.llm, "ask") as ask:
            self.assertEqual(script.edit(tight), tight)  # a draft within the limits is left alone
        ask.assert_not_called()
        lines = [{"who": "mummy", "text": "कृपया गीज़र बंद करो"}, {"who": "bunty", "text": "अभी तो चालू किया"}]
        replies = [json.dumps({"lines": ["अवश्य बंद करो", "अभी तो चालू किया"]}),
                   json.dumps({"lines": ["गीज़र बंद कर!", "अभी तो चालू किया"]})]
        with mock.patch.object(script.llm, "ask", side_effect=replies) as ask:
            out = script.edit(lines)
        self.assertEqual(out[0]["text"], "गीज़र बंद कर!")
        self.assertIn("अवश्य", ask.call_args_list[1].args[0])  # the second pass is told what to fix
        self.assertEqual(script.formal_words(out), [])
        with mock.patch.object(script.llm, "ask", return_value=json.dumps({"lines": ["one"]})):
            self.assertEqual(script.edit(lines), lines)  # a broken edit keeps the draft

    def test_write_builds_an_episode(self):
        game = {"game": "Mummy rations the geyser", "pair": PAIR, "family": "openrouter"}
        with mock.patch.object(script, "choose_series", return_value="mummy_logic"), \
                mock.patch.object(script.ideas, "pick", return_value=game), \
                mock.patch("automation.comedy.learn.playbook_prompt", return_value=""), \
                mock.patch.object(script.llm, "ask", return_value=json.dumps(sketch())) as ask, \
                mock.patch.object(script, "edit", side_effect=lambda ls: ls), \
                mock.patch.object(script, "unclear", side_effect=["the last line needs the backstory", ""]):
            s = script.write([{"series": "mummy_logic"}])
        self.assertIn("could not follow it (the last line needs the backstory)", ask.call_args_list[1].args[0])
        self.assertEqual((s["id"], s["label"], s["episode"]), ("mummy_logic_2", "मम्मी लॉजिक #2", 2))
        self.assertEqual([c["id"] for c in s["characters"]], PAIR)
        self.assertEqual(s["characters"][0]["voice"], "mummy")


class TestVoices(unittest.TestCase):
    def test_profiles_are_complete(self):
        for name, (gv, persona, v, pitch, rate, fx, desc) in voice.PROFILES.items():
            self.assertRegex(pitch, r"^[+-]\d+Hz$", name)
            self.assertRegex(rate, r"^[+-]\d+%$", name)
            self.assertTrue(v.endswith("Neural") and desc and gv and persona, name)
        self.assertEqual(set(voice.TONE), set(script.EMOTIONS))

    def test_phrases_split_for_intonation(self):
        self.assertEqual(voice.phrases("एक घंटा?! चार बजे तक खींचो!"), [("एक घंटा?!", "!"), ("चार बजे तक खींचो!", "!")])
        self.assertEqual([e for _, e in voice.phrases("सच बताइए... कितना टाइम है?")], ["...", "?"])


    def test_dialogue_cuts_follow_the_lines_not_the_longest_pause(self):
        # line 1 has 10 words and a long dramatic "..." pause inside it (at 30%); the real turn changes are short
        gaps = [(80, 300), (20, 640), (15, 780)]  # (length, middle) in 10 ms frames, audio 1000 frames long
        self.assertEqual(voice._best_cuts(gaps, [10, 4, 3], 1000), [640, 780])
        self.assertIsNone(voice._best_cuts(gaps[:1], [10, 4, 3], 1000))


class TestProps(unittest.TestCase):
    def lines(self):
        s = script.clean(sketch(), PAIR, ["kitchen"])
        return s, [{**ln, "start": i * 60, "end": i * 60 + (100 if i == 1 else 50), "mouth": [0.5] * 50, "t": i * 2.0, "d": 1.6}
                   for i, ln in enumerate(s["lines"])]

    def test_shots_cut_on_lines_and_never_hold_too_long(self):
        _, lines = self.lines()
        sh = build.shots(lines, PAIR)
        self.assertEqual(sh[0], {"at": 0, "on": "mummy", "shake": False})  # frame 1: the speaker, close
        self.assertIn({"at": 115, "on": "mummy", "shake": False}, sh)  # a 3.3 s line cuts to the listener
        self.assertEqual(sh[3], {"at": 120, "on": "bunty", "shake": True})  # a "reaction" line shows the listener
        self.assertEqual([x["on"] for x in sh[-2:]], ["bunty", "wide"])  # after the button: reaction, then wide
        self.assertEqual(sh, sorted(sh, key=lambda x: x["at"]))
        lines[1]["shot"] = "reaction"  # Bunty's first line: still on Bunty, so viewers see who is talking
        self.assertEqual(build.shots(lines, PAIR)[1]["on"], "bunty")

    def test_props_carry_the_series_and_the_button(self):
        s, lines = self.lines()
        s.update(label="मम्मी लॉजिक #2", characters=[{"id": c, **{k: cast.CAST[c][k] for k in ("name", "voice", "look", "color")}}
                                                    for c in PAIR])
        p = build.props(s, lines, 9.0, "run/x/mix.wav")
        self.assertEqual((p["durationInFrames"], p["series_label"], p["show"]), (270, "मम्मी लॉजिक #2", cast.SHOW))
        self.assertEqual([c["side"] for c in p["characters"]], ["left", "right"])
        self.assertEqual((p["punch"], p["button_at"]), (lines[-1]["start"], lines[-1]["end"] + 3))

    def test_caption_never_asks_for_engagement(self):
        text = post.caption({"title": "गीज़र", "label": "मम्मी लॉजिक #2", "caption": "आपके घर में ये कौन है?",
                             "hashtags": ["#indianmom"]})
        self.assertTrue(text.startswith("गीज़र | मम्मी लॉजिक #2"))
        for ask in ("भेजो", "फॉलो", "टैग", "कमेंट", "शेयर"):
            self.assertNotIn(ask, text)


class TestQueue(unittest.TestCase):
    def test_old_joke_reels_leave_the_stock(self):
        from automation.comedy import queue
        assets = [{"name": n, "createdAt": f"2026-12-1{i}"} for i, n in enumerate(
            ["parking_ka_kalesh_1.json", "parking_ka_kalesh_1_reel.mp4", "mummy_logic_3_12190800.json",
             "mummy_logic_3_12190800_reel.mp4", "rishta_1_12191500.json"])]
        with mock.patch.dict("os.environ", {"GITHUB_REPOSITORY": "x/y", "GH_TOKEN": "t"}), \
                mock.patch.object(queue, "_gh", return_value=json.dumps({"assets": assets})), \
                mock.patch.object(queue.subprocess, "run") as run:
            self.assertEqual(queue.ready(), ["mummy_logic_3_12190800", "rishta_1_12191500"])
        self.assertEqual([c.args[0][4] for c in run.call_args_list], ["parking_ka_kalesh_1.json", "parking_ka_kalesh_1_reel.mp4"])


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
        rows = [row("mummy_logic", 3000, 3)] * 3 + [row("dadi_verdict", 1000)] * 3 + [row("rishta", 9000)] * 2 + \
            [{**row("mummy_logic", 50000), "age_hours": 2}, {"views": 400, "age_hours": 50}]
        stats = learn.by_series(rows)
        self.assertEqual(stats["mummy_logic"]["episodes"], 3)  # the fresh episode waits a day
        self.assertEqual(stats["mummy_logic"]["sends_per_1k"], 1.0)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "stats.json"
            f.write_text(json.dumps(rows))
            with mock.patch.object(learn, "STATS", f):
                w = learn.series_weights()
        self.assertEqual(w, {"mummy_logic": 1.5, "dadi_verdict": 0.5})  # rishta has too few episodes to judge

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
