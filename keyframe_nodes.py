"""MiniMax-H3 Simple系「女性キャラ1枚 + キーフレーム4枚」ノードセット。

構成:
    Simple Keyframe Character Ref（女性キャラ1枚）─┐
    Simple Keyframe Ref ×4（スロット1〜4）────────┤
    Simple Keyframe Audio Ref（任意）─────────────┤
                                                  ↓
    Simple Keyframe Bundle ── bundle ──→ Simple Keyframe Prompt → prompt / status
        └ character_image → keyframe_1_image → ... → keyframe_4_image
          （この順で H3 本体の ref_images へ接続。OFF のピンは None なので飛ばす）
          audio → H3 本体の音声参照へ（音声参照を使う場合のみ）

音声参照は任意。接続して enable が ON の場合だけ音声参照あり用の
プロンプトになり、未接続 / OFF の場合は音声なしの現行プロンプトになる。

各参照は enable の ON/OFF だけで切り替える。ピンの付け替えは不要で、
<Picture N> の採番と status の対応表示は Bundle が面倒を見る。
"""
from comfy_api.latest import io

try:
    from . import refstore as store
    from .refs import AUDIO_ROLES, SIZE_STEP, fit_size
    from .minimax_h3_refs import _images, _resize_nearest, _join
    from .keyframe_refs import (KEYFRAME_RETENTIONS, KeyframeAudioRef, KeyframeCharacterRef,
                                KeyframeRef, generate_keyframe, make_keyframe_bundle)
except ImportError:
    import refstore as store
    from refs import AUDIO_ROLES, SIZE_STEP, fit_size
    from minimax_h3_refs import _images, _resize_nearest, _join
    from keyframe_refs import (KEYFRAME_RETENTIONS, KeyframeAudioRef, KeyframeCharacterRef,
                               KeyframeRef, generate_keyframe, make_keyframe_bundle)

CATEGORY = "MiniMaxH3/simple"
H3S_KF_CHAR = io.Custom("H3S_KF_CHAR")
H3S_KEYFRAME = io.Custom("H3S_KEYFRAME")
H3S_KF_AUDIO = io.Custom("H3S_KF_AUDIO")
H3S_KF_BUNDLE = io.Custom("H3S_KF_BUNDLE")


def _enable():
    return io.Boolean.Input("enable", default=True, tooltip="OFF にするとこの参照は無視される")


class MinimaxH3SimpleKeyframeCharacterRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        opts = store.list_presets("characters")
        return io.Schema(
            node_id="MinimaxH3SimpleKeyframeCharacterRef",
            display_name="MiniMax-H3 Simple Keyframe Character Ref",
            category=CATEGORY,
            description="女性キャラクター参照1枚。顔・髪・体型の同一性を固定する（<Subject 1> = <Picture 1>）",
            inputs=[
                _enable(),
                io.Combo.Input("preset", options=opts, default=opts[0]),
                io.Image.Input("image", optional=True,
                               tooltip="接続時はプリセット画像の代わりに使用（先頭の1枚だけ使う）"),
                io.Boolean.Input("include_clothing", default=True,
                                 tooltip="ON: 服装もキャラ参照で固定 / OFF: 服装はキーフレームと本文に従う"),
                io.String.Input("extra", multiline=True, default="", placeholder="キャラクターの補足"),
            ],
            outputs=[H3S_KF_CHAR.Output("character"), io.Boolean.Output("enabled")],
        )

    @classmethod
    def fingerprint_inputs(cls, **kw):
        return store.fingerprint("characters", kw.get("preset"))

    @classmethod
    def execute(cls, enable, preset, include_clothing, extra, image=None):
        if not enable:
            return io.NodeOutput(KeyframeCharacterRef(enabled=False), False)
        d = store.load_preset("characters", preset)
        return io.NodeOutput(
            KeyframeCharacterRef(_images(image, d), _join(d["desc"], extra), include_clothing), True)


class MinimaxH3SimpleKeyframeRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleKeyframeRef",
            display_name="MiniMax-H3 Simple Keyframe Ref",
            category=CATEGORY,
            description="キーフレーム画像1枚。Bundle の keyframe_1〜4 のどこに繋ぐかで"
                        "冒頭 / 約1/3 / 約2/3 / 終端の位置が決まる",
            inputs=[
                _enable(),
                io.Image.Input("image", optional=True, tooltip="先頭の1枚だけ使う"),
                io.Combo.Input("retention", options=KEYFRAME_RETENTIONS, default="partially_preserved",
                               tooltip="partially_preserved: 構図・ポーズ・動作段階のガイド（既定） / "
                                       "fully_preserved: その瞬間を正確に再現 / "
                                       "weak_reference: 動作段階と雰囲気の緩いガイド"),
                io.Float.Input("megapixels", default=1.0, min=0.0, max=8.0, step=0.05,
                               tooltip=f"{SIZE_STEP} の倍数にリサイズ。0 でリサイズなし"),
                io.String.Input("extra", multiline=True, default="",
                                placeholder="このキーフレームの補足（任意）"),
            ],
            outputs=[H3S_KEYFRAME.Output("keyframe"), io.Boolean.Output("enabled"),
                     io.Image.Output("image"), io.Int.Output("width"), io.Int.Output("height")],
        )

    @classmethod
    def execute(cls, enable, retention, megapixels, extra, image=None):
        w = h = 0
        if image is not None:   # OFF でも image / width / height は出力
            w, h = fit_size(int(image.shape[2]), int(image.shape[1]), megapixels)
            if (w, h) != (int(image.shape[2]), int(image.shape[1])):
                image = _resize_nearest(image, w, h)
        images = [] if image is None else [image[i:i + 1] for i in range(image.shape[0])]
        ref = KeyframeRef(images, extra, retention, enabled=enable)
        return io.NodeOutput(ref, enable, image, w, h)


class MinimaxH3SimpleKeyframeAudioRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleKeyframeAudioRef",
            display_name="MiniMax-H3 Simple Keyframe Audio Ref",
            category=CATEGORY,
            description="音声参照（任意）。接続して enable が ON の場合だけ音声参照あり用の"
                        "プロンプトになる。OFF / 未接続なら音声なしの現行プロンプト",
            inputs=[
                _enable(),
                io.Audio.Input("audio", optional=True),
                io.Combo.Input("audio_role", options=AUDIO_ROLES, default="reference",
                               tooltip="reference: 声質の参照 / fully_copy: 音声そのまま再利用 / "
                                       "partially_copy: 一部再利用 / weak_reference: 緩い参照"),
                io.Boolean.Input("lipsync", default=True),
                io.String.Input("extra", multiline=True, default="", placeholder="音声の補足"),
            ],
            outputs=[H3S_KF_AUDIO.Output("audio_ref"), io.Boolean.Output("enabled")],
        )

    @classmethod
    def execute(cls, enable, audio_role, lipsync, extra, audio=None):
        audios = [] if audio is None else [audio]
        return io.NodeOutput(KeyframeAudioRef(audios, extra, audio_role, lipsync, enabled=enable), enable)


class MinimaxH3SimpleKeyframeBundle(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleKeyframeBundle",
            display_name="MiniMax-H3 Simple Keyframe Bundle",
            category=CATEGORY,
            description="画像は character_image → keyframe_1_image → keyframe_2_image → "
                        "keyframe_3_image → keyframe_4_image の順に H3 本体の ref_images へ接続"
                        "（None のピンは飛ばす）",
            inputs=[H3S_KF_CHAR.Input("character", optional=True)] +
                   [H3S_KEYFRAME.Input(f"keyframe_{n}", optional=True) for n in range(1, 5)] +
                   [H3S_KF_AUDIO.Input("audio_ref", optional=True)],
            outputs=[H3S_KF_BUNDLE.Output("bundle"), io.String.Output("status"),
                     io.Image.Output("character_image")] +
                    [io.Image.Output(f"keyframe_{n}_image") for n in range(1, 5)] +
                    [io.Audio.Output("audio")],
        )

    @classmethod
    def execute(cls, character=None, keyframe_1=None, keyframe_2=None, keyframe_3=None,
                keyframe_4=None, audio_ref=None):
        b = make_keyframe_bundle(character, [keyframe_1, keyframe_2, keyframe_3, keyframe_4],
                                 audio_ref)
        pins = b.pins()
        order = ["character_image"] + [f"keyframe_{n}_image" for n in range(1, 5)] + ["audio"]
        return io.NodeOutput(b, b.status(), *[pins.get(k, (None, ""))[0] for k in order])


class MinimaxH3SimpleKeyframePrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleKeyframePrompt",
            display_name="MiniMax-H3 Simple Keyframe Prompt",
            category=CATEGORY,
            description="キーフレーム列をたどる1ショットのプロンプトを生成。本文は補助程度でよい",
            inputs=[
                H3S_KF_BUNDLE.Input("bundle"),
                io.Float.Input("duration", default=15.0, min=0.0, max=15.0, step=0.5,
                               tooltip="動画の長さ（秒）。キーフレームの時刻は冒頭 / 1/3 / 2/3 / 終端に置く。"
                                       "0 で時刻を書かない"),
                io.String.Input("shot_text", multiline=True, default="",
                                placeholder="補助説明（任意）動作の要点だけ。空でもよい"),
                io.String.Input("dialogue", default="", placeholder="セリフ"),
                io.String.Input("style_text", multiline=True, default="",
                                placeholder="画作り・カメラ（自由文）そのまま冒頭に入る"),
                io.String.Input("soundscape", multiline=True, default="", placeholder="環境音・効果音"),
                io.Boolean.Input("enable_music", default=False),
                io.String.Input("music_text", multiline=True, default="", placeholder="BGM"),
                io.Boolean.Input("auto_speech_cue", default=True),
            ],
            outputs=[io.String.Output("prompt"), io.String.Output("status")],
        )

    @classmethod
    def execute(cls, bundle, duration, shot_text, dialogue, style_text, soundscape,
                enable_music, music_text, auto_speech_cue):
        return io.NodeOutput(*generate_keyframe(
            bundle, duration, shot_text, dialogue, style_text, soundscape,
            enable_music, music_text, auto_speech_cue))


KEYFRAME_NODES = [MinimaxH3SimpleKeyframeCharacterRef, MinimaxH3SimpleKeyframeRef,
                  MinimaxH3SimpleKeyframeAudioRef, MinimaxH3SimpleKeyframeBundle,
                  MinimaxH3SimpleKeyframePrompt]
