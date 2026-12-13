"""Hindi cartoon comedy pipeline: script repair, voices, timeline props, posting slots."""
import datetime as dt
import unittest
from unittest import mock

from automation.comedy import build, post, script, voice

UTC = dt.timezone.utc


def sketch(**kw):
    s = {"id": "Pappu Paise!", "title": "t", "hook_text": "देखो 😂 क्या हुआ", "place": "moon", "time": "noon",
         "characters": [{"id": "Papa", "name": "पापा", "voice": "desi_papa", "look": {"body": "round", "skin": "red"}},
                        {"id": "pappu", "name": "पप्पू", "voice": "desi_papa", "look": {"hair": "mohawk"}}],
         "lines": [{"who": "pappu", "text": "पापा, मुझे पाँच सौ रुपये चाहिए अभी के अभी 😂", "emotion": "happy", "action": "jump"},
                   {"who": "papa", "text": "पैसे क्या पेड़ पर उगते हैं बेटा, बता मुझे?", "emotion": "furious", "action": "point"},
                   {"who": "ghost", "text": "मैं कौन हूँ", "emotion": "happy", "action": "none"},
                   {"who": "pappu", "text": "तो फिर अपना बगीचा बेच दो ना पापा जी!", "emotion": "smug", "action": "moonwalk",
                    "reactions": {"papa": "shocked", "nobody": "happy"}}]}
    s.update(kw)
    return s


class TestScript(unittest.TestCase):
    def test_clean_repairs_what_the_model_gets_wrong(self):
        s = script.clean(sketch(), voice.DESCRIPTIONS)
        self.assertEqual(s["id"], "pappupaise")
        self.assertEqual((s["place"], s["time"]), ("living_room", "day"))
        self.assertNotIn("😂", s["hook_text"])
        self.assertEqual([ln["who"] for ln in s["lines"]], ["pappu", "papa", "pappu"])  # unknown speaker dropped
        self.assertEqual(s["lines"][1]["emotion"], "neutral")
        self.assertEqual(s["lines"][2]["action"], "none")
        self.assertEqual(s["lines"][2]["reactions"], {"papa": "shocked"})
        a, b = s["characters"]
        self.assertNotEqual(a["voice"], b["voice"])  # two characters never share a voice
        self.assertEqual(a["look"]["skin"], "#e0ac69")
        self.assertEqual(b["look"]["hair"], script.LOOK["hair"][0])

    def test_scene_fits_the_jokes_world(self):
        self.assertEqual(script.clean(sketch(place="kirana_shop"), voice.DESCRIPTIONS, "neighbours")["place"], "rooftop")
        self.assertEqual(script.clean(sketch(place="park"), voice.DESCRIPTIONS, "neighbours")["place"], "park")

    def test_rejects_unusable_sketches(self):
        with self.assertRaises(ValueError):
            script.clean(sketch(characters=sketch()["characters"][:1]), voice.DESCRIPTIONS)

    def test_write_stages_the_judged_joke(self):
        joke = {"dialogue": "A / B", "punchline": "P", "engine": "x", "score": 8}
        with mock.patch("automation.comedy.jokes.pick", return_value=joke), \
                mock.patch.object(script.llm, "ask", return_value=__import__("json").dumps(sketch())):
            s = script.write([], voice.DESCRIPTIONS)
        self.assertEqual((s["id"], s["joke"]["punchline"]), ("pappupaise", "P"))

    def test_judge_picks_the_winner(self):
        from automation.comedy import jokes
        pitches = '{"jokes": [{"dialogue": "a / b", "punchline": "b"}, {"dialogue": "c / d", "punchline": "d"}]}'
        punched = '{"jokes": [{"dialogue": "a / b", "punchline": "b"}, {"dialogue": "c / tight d", "punchline": "d"}]}'
        verdict = '{"scores": [4, 8], "best": 1, "sharper_punchline": "D!", "why": "x"}'
        with mock.patch.object(jokes.llm, "ask", side_effect=['{"jokes": [{"dialogue": "a "b"}]}', pitches, punched, verdict]):
            win = jokes.pick([{"punchline": "old"}])
        self.assertEqual((win["punchline"], win["score"], win["sharper_punchline"]), ("d", 8, "D!"))
        self.assertEqual((win["dialogue"], win["original"]), ("c / tight d", "c / d"))  # judged after the punch-up
        self.assertIn(win["engine"], jokes.ENGINES)


    def test_judge_favours_double_meaning(self):
        from automation.comedy import jokes
        pitches = ('{"jokes": [{"dialogue": "a / b", "punchline": "b", "engine": "savage_reply"},'
                   ' {"dialogue": "c / d", "punchline": "d", "engine": "double_meaning"}]}')
        verdict = '{"scores": [8, 6], "best": 0, "sharper_punchline": "B!", "why": "x"}'
        with mock.patch.object(jokes.llm, "ask", side_effect=[pitches, "{}", verdict]):
            win = jokes.pick([])
        self.assertEqual((win["punchline"], win["score"]), ("d", 6))  # 6 + 2 bonus ties 8: double meaning wins
        self.assertNotIn("sharper_punchline", win)  # the judge's sharpening was for the other joke

    def test_worlds_rotate_and_death_is_capped(self):
        from automation.comedy import jokes
        recent = [{"world": w, "punchline": "x"} for w in list(jokes.WORLDS)[:6]]
        with mock.patch("automation.comedy.learn.world_weights", return_value={}):
            picked = jokes.choose_worlds(recent)
        self.assertEqual(len(set(picked)), 3)
        self.assertFalse(set(picked) & set(list(jokes.WORLDS)[:6]))
        self.assertIn("NO death", jokes.death_rule([{"punchline": "दादाजी की तेरहवीं"}]))
        self.assertNotIn("NO death", jokes.death_rule([{"punchline": "बॉस ने छुट्टी नहीं दी"}]))
        self.assertIn("NO money", jokes.money_rule([{"punchline": "₹84 भेज"}, {"punchline": "बिल भर"}, {"punchline": "x"}]))
        self.assertIn("ADULT FLAVOUR", jokes.adult_rule(["kids", "pati_patni"]))
        self.assertNotIn("ADULT FLAVOUR", jokes.adult_rule(["kids", "school"]))
        self.assertNotIn("ADULT FLAVOUR", jokes.adult_rule(["love"], [{"engine": "double_meaning"}]))
        self.assertNotIn(jokes.choose_engines([{"engine": "callback"}])[0], ["callback"])

    def test_bank_parses_amar_ujala_slides(self):
        from automation.comedy import bank
        page = ('<div class="x" id="image_caption_1"><p>intro text here, hansi hai.<span> <br /> डॉक्टर - क्या तकलीफ है?'
                '<br /> मरीज - चाय पीता हूं तो आंख में दर्द। <br /> डॉक्टर - चम्मच निकाल लो!</p></span></div>')
        self.assertEqual(bank.parse(page), [["डॉक्टर - क्या तकलीफ है?", "मरीज - चाय पीता हूं तो आंख में दर्द।",
                                             "डॉक्टर - चम्मच निकाल लो!"]])
        self.assertEqual(bank.world_of("/photo-gallery/humour/funny-saas-bahu-jokes-2026-12-08"), "saas_bahu")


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
    def test_props_place_characters_and_punchline(self):
        s = script.clean(sketch(), voice.DESCRIPTIONS)
        lines = [{**ln, "start": i * 60, "end": i * 60 + 50, "mouth": [0.5] * 50, "t": i * 2.0, "d": 1.6}
                 for i, ln in enumerate(s["lines"])]
        p = build.props(s, lines, 9.0, "run/x/mix.wav")
        self.assertEqual(p["durationInFrames"], 270)
        self.assertEqual([c["side"] for c in p["characters"]], ["left", "right"])
        self.assertEqual(p["punch"], lines[-1]["start"])
        self.assertEqual(p["cta_at"], round((4.0 + 1.6 + build.LAUGH) * 30))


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
                self.assertEqual(learn.advice("hook_advice", "x"), "x")
                f.write_text(json.dumps({"confidence": "low", "lean_into": ["afterlife jokes"], "avoid": ["puns"],
                                         "hook_advice": "stakes first"}))
                block = learn.playbook_prompt()
                self.assertIn("afterlife jokes", block)
                self.assertIn("Avoid: puns", block)
                self.assertEqual(learn.advice("hook_advice"), "stakes first")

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
