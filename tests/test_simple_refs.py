"""simple_refs（シンプル1ショット）の単体テスト。ComfyUI 不要。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import simple_refs as S


def char(**kw):
    return S.CharRef(images=["c1"], **kw)


def frame(**kw):
    return S.FrameRef(images=["f1"], **kw)


class TestSimpleRefs(unittest.TestCase):
    def test_character_single_image_and_bundle_pins(self):
        b = S.make_bundle(char(), frame(), S.AudioRef(audios=["a1"]))
        self.assertEqual(b.errors, [])
        self.assertEqual(list(b.pins()), ["character_image", "frame_image", "audio"])
        self.assertEqual(b.pins()["character_image"][1], "<Picture 1>")
        self.assertEqual(b.pins()["frame_image"][1], "<Picture 2>")
        self.assertIn("character_image→<Picture 1>", b.status())
        b2 = S.make_bundle(S.CharRef(images=["c1", "c2"]))
        self.assertTrue(any("1枚まで" in e for e in b2.errors))

    def test_frame_off_no_man_no_frame_wording(self):
        b = S.make_bundle(char(), frame(enabled=False))
        prompt, _ = S.generate(b, "She smiles at the camera.", dialogue="こんにちは")
        self.assertNotIn("<Subject 2>", prompt)
        self.assertNotIn("the man", prompt)
        self.assertNotIn("<Picture 2>", prompt)
        self.assertNotIn("frame reference", prompt)
        self.assertIn("<Subject 1> is the woman depicted in the character reference image (<Picture 1>)", prompt)

    def test_frame_on_replaces_woman_and_keeps_man(self):
        b = S.make_bundle(char(include_clothing=True), frame(retention="partially_preserved"))
        prompt, _ = S.generate(b, "They embrace.", dialogue="あん…")
        self.assertIn("She replaces the woman shown in the frame reference (<Picture 2>)", prompt)
        self.assertIn("her face, hairstyle, hair color, skin tone, body type, and proportions are taken "
                      "from <Picture 1>, not from <Picture 2>", prompt)
        self.assertIn("She is dressed in the outfit worn in <Picture 1>", prompt)
        self.assertIn("<Subject 2> is the man shown in the frame reference (<Picture 2>)", prompt)
        self.assertIn("his position relative to <Subject 1>", prompt)
        self.assertIn("The woman in this image is replaced by <Subject 1>.", prompt)
        self.assertIn("excluding the woman's identity and clothing mapping", prompt)
        self.assertIn("<Subject 2> does not speak.", prompt)

    def test_frame_on_clothing_off_follows_frame(self):
        b = S.make_bundle(char(include_clothing=False), frame(retention="fully_preserved"))
        prompt, _ = S.generate(b, "They embrace.")
        self.assertIn("Her clothing follows the woman shown in <Picture 2>.", prompt)
        self.assertNotIn("dressed in the outfit", prompt)
        self.assertIn("excluding the woman's identity mapping", prompt)
        self.assertIn("first frame of [Shot 1]", prompt)

    def test_frame_only_woman_and_man_from_frame(self):
        b = S.make_bundle(None, frame(retention="fully_preserved", frame_type="last"))
        prompt, _ = S.generate(b, "They part ways.")
        self.assertIn("<Subject 1> is the woman in <Picture 1>", prompt)
        self.assertIn("<Subject 2> is the man shown in the frame reference (<Picture 1>)", prompt)
        self.assertNotIn("replaces the woman", prompt)

    def test_swap_man_is_subject_3(self):
        b = S.make_bundle(char(retention="attribute_transfer"),
                          frame(retention="partially_preserved"))
        prompt, _ = S.generate(b, "They embrace.", dialogue="ねえ")
        self.assertIn("<Subject 2> is the face and hair", prompt)
        self.assertIn("<Subject 3> is the man shown in the frame reference", prompt)
        self.assertIn("<Subject 3> does not speak.", prompt)

    def test_frame_attribute_transfer_no_man_identity(self):
        b = S.make_bundle(char(), frame(retention="attribute_transfer"))
        prompt, _ = S.generate(b, "She poses.")
        self.assertIn("the identity of anyone in <Picture 2> is not retained", prompt)
        self.assertNotIn("is the man shown", prompt)

    def test_audio_off_or_unconnected_keeps_prompt(self):
        base, _ = S.generate(S.make_bundle(char(), frame()), "They embrace.")
        self.assertNotIn("<Audio", base)
        b_off = S.make_bundle(char(), frame(), S.AudioRef(audios=["a1"], enabled=False))
        prompt_off, _ = S.generate(b_off, "They embrace.")
        self.assertEqual(prompt_off, base)
        self.assertNotIn("audio", b_off.pins())

    def test_audio_on_adds_audio_prompt(self):
        b = S.make_bundle(char(), frame(), S.AudioRef(audios=["a1"]))
        prompt, status = S.generate(b, "They embrace.", dialogue="あん…")
        self.assertIn("<Audio 1> is the voice-timbre reference for <Subject 1> (S1)", prompt)
        self.assertIn("lip movements of <Subject 1> are synchronized", prompt)
        self.assertIn("audio reference", prompt)
        self.assertIn("The voice of <Subject 1> follows <Audio 1>.", prompt)
        self.assertIn("audio→<Audio 1>", status)

    def test_audio_invalid_role_is_error(self):
        b = S.make_bundle(char(), None, S.AudioRef(audios=["a1"], role="bogus"))
        self.assertTrue(any("audio" in e for e in b.errors))
        with self.assertRaises(ValueError):
            S.generate(b, "She smiles.")


if __name__ == "__main__":
    unittest.main()
