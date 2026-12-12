"""MiniMax-H3 シンプル1ショット用ノードセット（既存ノードとは別の型・ID）。

    Simple Character Ref（女性キャラ1枚）─┐
    Simple Frame Ref（任意）──────────────┤
    Simple Audio Ref（任意）──────────────┤
                                          ↓
    Simple Bundle ── bundle ──→ Simple One-Shot Prompt → prompt / status
        └ character_image → frame_image（この順で H3 本体の ref_images へ接続。
          OFF のピンは None なので飛ばす） / audio → H3 本体の音声参照へ

フレーム参照が ON の場合、フレーム内の女性はキャラ参照の女性で置き換え、
男性はフレーム側の見た目・位置関係・動作を残す（男性リファレンスは使わない）。
フレーム OFF / 未接続では男性・フレームの記述は入らない。
音声参照も同様に、ON の場合だけ音声参照あり用のプロンプトになる。
"""
from comfy_api.latest import io

try:
    from . import refstore as store
    from .refs import AUDIO_ROLES, SIZE_STEP, fit_size
    from .minimax_h3_refs import _images, _resize_nearest, _join
    from .simple_refs import RETENTION_LEVELS, CharRef, FrameRef, AudioRef, make_bundle, generate
except ImportError:
    import refstore as store
    from refs import AUDIO_ROLES, SIZE_STEP, fit_size
    from minimax_h3_refs import _images, _resize_nearest, _join
    from simple_refs import RETENTION_LEVELS, CharRef, FrameRef, AudioRef, make_bundle, generate

CATEGORY = "MiniMaxH3/simple"
H3S_CHAR = io.Custom("H3S_CHAR")
H3S_FRAME = io.Custom("H3S_FRAME")
H3S_AUDIO = io.Custom("H3S_AUDIO")
H3S_BUNDLE = io.Custom("H3S_BUNDLE")


def _enable():
    return io.Boolean.Input("enable", default=True, tooltip="OFF にするとこの参照は無視される")


class MinimaxH3SimpleCharacterRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        opts = store.list_presets("characters")
        return io.Schema(
            node_id="MinimaxH3SimpleCharacterRef", display_name="MiniMax-H3 Simple Character Ref",
            category=CATEGORY,
            description="女性キャラクター参照（1枚のみ）",
            inputs=[
                _enable(),
                io.Combo.Input("preset", options=opts, default=opts[0]),
                io.Image.Input("image", optional=True, tooltip="接続時はプリセット画像の代わりに使用（女性キャラ1枚のみ。複数枚の場合は先頭の1枚）"),
                io.Combo.Input("retention", options=["auto", *RETENTION_LEVELS], default="auto",
                               tooltip="auto: ref.json の値（無ければ fully_preserved） / attribute_transfer: 顔と髪を "
                                       "frame の人物へ移す（frame が partially_preserved のときのみ）"),
                io.Boolean.Input("include_clothing", default=True, tooltip="ON: キャラ参照の服装を着せる（フレーム内の女性の服装を置き換え） / OFF: フレーム側の服装"),
                io.String.Input("extra", multiline=True, default="", placeholder="キャラクターの補足"),
            ],
            outputs=[H3S_CHAR.Output("character"), io.Boolean.Output("enabled")],
        )

    @classmethod
    def fingerprint_inputs(cls, **kw):
        return store.fingerprint("characters", kw.get("preset"))

    @classmethod
    def execute(cls, enable, preset, retention, include_clothing, extra, image=None):
        if not enable:
            return io.NodeOutput(CharRef(enabled=False), False)
        d = store.load_preset("characters", preset)
        if retention == "auto":
            retention = d["retention"] or "fully_preserved"
        return io.NodeOutput(CharRef(_images(image, d)[:1], _join(d["desc"], extra), retention, include_clothing), True)


class MinimaxH3SimpleFrameRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleFrameRef", display_name="MiniMax-H3 Simple Frame Ref", category=CATEGORY,
            description="フレーム参照（任意）。ON の場合、フレーム内の女性はキャラ参照で置き換え、"
                        "男性はフレーム側の見た目・位置関係・動作を残す。OFF では記述なし",
            inputs=[
                _enable(),
                io.Image.Input("image", optional=True),
                io.Combo.Input("retention", options=RETENTION_LEVELS, default="fully_preserved",
                               tooltip="fully / partially: 先頭・末尾フレーム / attribute_transfer: ポーズと構図を移す"
                                       "（character 必須） / weak_reference: 大まかな雰囲気のみ"),
                io.Combo.Input("frame_type", options=["first", "last"], default="first",
                               tooltip="attribute_transfer / weak_reference では無視"),
                io.Float.Input("megapixels", default=1.0, min=0.0, max=8.0, step=0.05,
                               tooltip=f"{SIZE_STEP} の倍数にリサイズ。0 でリサイズなし"),
                io.String.Input("extra", multiline=True, default="", placeholder="フレームの補足"),
            ],
            outputs=[H3S_FRAME.Output("frame"), io.Boolean.Output("enabled"), io.Image.Output("image"),
                     io.Int.Output("width"), io.Int.Output("height")],
        )

    @classmethod
    def execute(cls, enable, retention, frame_type, megapixels, extra, image=None):
        w = h = 0
        if image is not None:   # OFF でも image / width / height は出力
            w, h = fit_size(int(image.shape[2]), int(image.shape[1]), megapixels)
            image = _resize_nearest(image, w, h)
        images = [] if image is None else [image[i:i + 1] for i in range(image.shape[0])]
        ref = FrameRef(images, extra, retention, frame_type, enabled=enable)
        return io.NodeOutput(ref, enable, image, w, h)


class MinimaxH3SimpleAudioRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleAudioRef", display_name="MiniMax-H3 Simple Audio Ref", category=CATEGORY,
            description="音声参照（任意）。接続して enable が ON の場合だけ音声参照あり用の"
                        "プロンプトになる。OFF / 未接続なら音声なしのプロンプト",
            inputs=[
                _enable(),
                io.Audio.Input("audio", optional=True),
                io.Combo.Input("audio_role", options=AUDIO_ROLES, default="reference",
                               tooltip="reference: 声質の参照 / fully_copy: 音声そのまま再利用 / "
                                       "partially_copy: 一部再利用 / weak_reference: 緩い参照"),
                io.Boolean.Input("lipsync", default=True),
                io.String.Input("extra", multiline=True, default="", placeholder="音声の補足"),
            ],
            outputs=[H3S_AUDIO.Output("audio_ref"), io.Boolean.Output("enabled")],
        )

    @classmethod
    def execute(cls, enable, audio_role, lipsync, extra, audio=None):
        audios = [] if audio is None else [audio]
        return io.NodeOutput(AudioRef(audios, extra, audio_role, lipsync, enabled=enable), enable)


class MinimaxH3SimpleBundle(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleBundle", display_name="MiniMax-H3 Simple Bundle", category=CATEGORY,
            description="画像は character_image → frame_image の順に H3 本体の ref_images へ接続"
                        "（OFF のピンは None なので飛ばす）。audio は H3 本体の音声参照へ",
            inputs=[H3S_CHAR.Input("character", optional=True), H3S_FRAME.Input("frame", optional=True),
                    H3S_AUDIO.Input("audio_ref", optional=True)],
            outputs=[H3S_BUNDLE.Output("bundle"), io.String.Output("status"),
                     io.Image.Output("character_image"),
                     io.Image.Output("frame_image"), io.Audio.Output("audio")],
        )

    @classmethod
    def execute(cls, character=None, frame=None, audio_ref=None):
        b = make_bundle(character, frame, audio_ref)
        pins = b.pins()
        return io.NodeOutput(b, b.status(),
                             *[pins.get(k, (None, ""))[0]
                               for k in ("character_image", "frame_image", "audio")])


class MinimaxH3SimplePrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimplePrompt", display_name="MiniMax-H3 Simple One-Shot Prompt", category=CATEGORY,
            inputs=[
                H3S_BUNDLE.Input("bundle"),
                io.String.Input("shot_text", multiline=True, default="", placeholder="【本文】"),
                io.String.Input("dialogue", default="", placeholder="【セリフ】"),
                io.String.Input("camera_style", multiline=True, default="", placeholder="【カメラ・画作り】"),
                io.String.Input("soundscape", multiline=True, default="", placeholder="【環境音・効果音】"),
                io.Boolean.Input("enable_music", default=False),
                io.String.Input("music_text", multiline=True, default="", placeholder="【BGM】"),
                io.Boolean.Input("auto_speech_cue", default=True),
            ],
            outputs=[io.String.Output("prompt"), io.String.Output("status")],
        )

    @classmethod
    def execute(cls, bundle, shot_text, dialogue, camera_style, soundscape, enable_music, music_text,
                auto_speech_cue):
        return io.NodeOutput(*generate(bundle, shot_text, dialogue, camera_style, soundscape, enable_music,
                                       music_text, auto_speech_cue))


SIMPLE_NODES = [MinimaxH3SimpleCharacterRef, MinimaxH3SimpleFrameRef, MinimaxH3SimpleAudioRef,
                MinimaxH3SimpleBundle, MinimaxH3SimplePrompt]
