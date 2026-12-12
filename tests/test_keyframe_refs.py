import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import keyframe_refs as K  # noqa: E402


def char(**kw):
    return K.KeyframeCharacterRef(images=["char"], **kw)


def kf(name, **kw):
    return K.KeyframeRef(images=[name], **kw)


def full_bundle(**char_kw):
    return K.make_keyframe_bundle(char(**char_kw), [kf(f"k{i}") for i in range(1, 5)])


class BundleTest(unittest.TestCase):
    def test_numbering_character_then_keyframes(self):
        b = full_bundle()
        self.assertEqual(b.errors, [])
        pins = b.pins()
        self.assertEqual(
            [(k, v[1]) for k, v in pins.items()],
            [("character_image", "<Picture 1>"),
             ("keyframe_1_image", "<Picture 2>"),
             ("keyframe_2_image", "<Picture 3>"),
             ("keyframe_3_image", "<Picture 4>"),
             ("keyframe_4_image", "<Picture 5>")])

    def test_disabled_middle_slot_keeps_positions(self):
        b = K.make_keyframe_bundle(char(), [kf("k1"), kf("k2", enabled=False), kf("k3"), kf("k4")])
        pins = b.pins()
        self.assertNotIn("keyframe_2_image", pins)
        self.assertEqual(pins["keyframe_3_image"][1], "<Picture 3>")
        prompt, status = K.generate_keyframe(b, duration=15.0)
        # スロット3は 2/3 の位置のまま（詰め直されない）
        self.assertIn("Around the 10.0-second mark", prompt)
        self.assertIn("keyframe_3@10.0s", status)
        self.assertNotIn("keyframe 2 of", prompt)

    def test_no_keyframe_is_error(self):
        b = K.make_keyframe_bundle(char(), [None, None, None, None])
        self.assertTrue(b.errors)
        with self.assertRaises(ValueError):
            K.generate_keyframe(b)

    def test_enabled_keyframe_without_image_is_error(self):
        b = K.make_keyframe_bundle(char(), [kf("k1"), K.KeyframeRef(images=[]), None, None])
        self.assertTrue(any("keyframe_2" in e for e in b.errors))

    def test_character_uses_first_image_only(self):
        b = K.make_keyframe_bundle(K.KeyframeCharacterRef(images=["a", "b"]), [kf("k1")])
        self.assertEqual(b.pins()["character_image"][0], "a")
        self.assertTrue(any("先頭の1枚" in w for w in b.warnings))


class GenerateTest(unittest.TestCase):
    def test_full_prompt_sections_and_sequence(self):
        prompt, status = K.generate_keyframe(full_bundle(), duration=15.0)
        sections = ["subject_definitions:", "summary:", "retention_analysis:",
                    "detailed_description:", "overall_soundscape:", "non_diegetic_music:"]
        positions = [prompt.index(s) for s in sections]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("<Subject 1> is the woman from the character reference image (<Picture 1>)", prompt)
        self.assertIn("She replaces the woman shown in each keyframe reference", prompt)
        self.assertIn("face, hairstyle, hair color, skin tone, body type", prompt)
        self.assertIn("dressed in the outfit worn in <Picture 1>", prompt)
        self.assertIn("<Subject 2> is the man shown in the keyframe references", prompt)
        self.assertIn("position relative to <Subject 1>", prompt)
        self.assertIn("<Picture 2> is keyframe 1 of [Shot 1]", prompt)
        self.assertIn("<Picture 5> is keyframe 4 of [Shot 1]", prompt)
        self.assertIn("excluding the woman's identity and clothing mapping", prompt)
        self.assertIn("The shot begins close to the composition and the relative positions of <Subject 1> and <Subject 2> of <Picture 2>.", prompt)
        self.assertIn("Around the 5.0-second mark", prompt)
        self.assertIn("Around the 10.0-second mark", prompt)
        self.assertIn("The shot ends close to the composition and the relative positions of <Subject 1> and <Subject 2> of <Picture 5>.", prompt)
        self.assertIn("without cuts or frozen stills", prompt)
        self.assertTrue(status.startswith("OK"))

    def test_empty_shot_text_is_fine(self):
        prompt, status = K.generate_keyframe(full_bundle(), shot_text="")
        self.assertIn("<Subject 1> and <Subject 2> perform the action shown across the keyframe references", prompt)
        self.assertTrue(status.startswith("OK"))

    def test_auxiliary_shot_text_and_dialogue(self):
        prompt, _ = K.generate_keyframe(
            full_bundle(), shot_text="<Subject 1> slowly turns toward the camera.",
            dialogue="こっちを見て")
        self.assertIn("slowly turns toward the camera", prompt)
        self.assertIn("<Subject 1> (S1) says, <d>[Japanese] こっちを見て</d>", prompt)
        self.assertIn("speaks a line", prompt)
        self.assertIn("<Subject 2> does not speak.", prompt)

    def test_include_clothing_off(self):
        prompt, _ = K.generate_keyframe(full_bundle(include_clothing=False))
        self.assertIn("Her clothing follows the clothing of the woman in the keyframe references", prompt)
        prompt_on, _ = K.generate_keyframe(full_bundle(include_clothing=True))
        self.assertIn("she wears the outfit from <Picture 1> throughout", prompt_on)

    def test_retention_wording(self):
        b = K.make_keyframe_bundle(char(), [
            kf("k1", retention="fully_preserved"), None, None,
            kf("k4", retention="weak_reference")])
        prompt, _ = K.generate_keyframe(b)
        self.assertIn("showing the exact composition, framing, scene, the relative positions of <Subject 1> and <Subject 2>, and the stage of their action, and lighting", prompt)
        self.assertIn("The shot begins in the composition and the relative positions of <Subject 1> and <Subject 2> of <Picture 2>.", prompt)
        self.assertIn("a loose guide for the final moment", prompt)

    def test_no_character_warns_and_renumbers(self):
        b = K.make_keyframe_bundle(None, [kf("k1"), None, None, kf("k4")])
        self.assertEqual(b.pins()["keyframe_1_image"][1], "<Picture 1>")
        prompt, status = K.generate_keyframe(b)
        self.assertIn("<Subject 1> is the woman shown in the keyframe reference images", prompt)
        self.assertTrue(status.startswith("WARN"))

    def test_duration_zero_omits_times(self):
        prompt, status = K.generate_keyframe(full_bundle(), duration=0)
        self.assertNotIn("second mark", prompt)
        self.assertNotIn("@", status)
        self.assertIn("It then moves through", prompt)

    def test_audio_off_or_unconnected_keeps_current_prompt(self):
        base, _ = K.generate_keyframe(full_bundle())
        self.assertNotIn("<Audio", base)
        b_off = K.make_keyframe_bundle(
            char(), [kf(f"k{i}") for i in range(1, 5)],
            K.KeyframeAudioRef(audios=["a1"], enabled=False))
        prompt_off, _ = K.generate_keyframe(b_off)
        self.assertEqual(prompt_off, base)
        self.assertNotIn("audio", b_off.pins())

    def test_audio_on_adds_audio_prompt(self):
        b = K.make_keyframe_bundle(
            char(), [kf(f"k{i}") for i in range(1, 5)],
            K.KeyframeAudioRef(audios=["a1"]))
        self.assertEqual(b.errors, [])
        self.assertEqual(b.pins()["audio"][1], "<Audio 1>")
        prompt, status = K.generate_keyframe(b)
        self.assertIn("<Audio 1> is the voice-timbre reference for <Subject 1> (S1)", prompt)
        self.assertIn("lip movements of <Subject 1> are synchronized", prompt)
        self.assertIn("[keyframe completion + reference generation + audio reference]", prompt)
        self.assertIn("The voice of <Subject 1> follows <Audio 1>.", prompt)
        self.assertIn("audio→<Audio 1>", status)

    def test_audio_copy_role_and_errors(self):
        b = K.make_keyframe_bundle(
            char(), [kf("k1")],
            K.KeyframeAudioRef(audios=["a1"], role="fully_copy", lipsync=False))
        prompt, _ = K.generate_keyframe(b)
        self.assertIn("audio reuse", prompt)
        self.assertNotIn("lip movements", prompt)
        b_err = K.make_keyframe_bundle(char(), [kf("k1")], K.KeyframeAudioRef(audios=[]))
        self.assertTrue(any("audio" in e for e in b_err.errors))
        with self.assertRaises(ValueError):
            K.generate_keyframe(b_err)

    def test_style_text_verbatim(self):
        prompt, _ = K.generate_keyframe(
            full_bundle(), style_text="A fixed wide shot in soft window light")
        self.assertIn("detailed_description:\nA fixed wide shot in soft window light.\n[Shot 1]", prompt)


if __name__ == "__main__":
    unittest.main()
