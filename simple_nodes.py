"""MiniMax-H3 シンプル1ショット用ノードセット（既存ノードとは別の型・ID）。"""
from comfy_api.latest import io

try:
    from . import refstore as store
    from .common import SUBJECT_TYPES
    from .refs import AUDIO_ROLES, SIZE_STEP, fit_size
    from .minimax_h3_refs import _images, _resize_nearest, _join
    from .simple_refs import RETENTION_LEVELS, CharRef, FrameRef, AudioRef, make_bundle, generate
except ImportError:
    import refstore as store
    from common import SUBJECT_TYPES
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
            inputs=[
                _enable(),
                io.Combo.Input("preset", options=opts, default=opts[0]),
                io.Image.Input("image", optional=True, tooltip="接続時はプリセット画像の代わりに使用（2枚まで）"),
                io.Combo.Input("retention", options=["auto", *RETENTION_LEVELS], default="auto",
                               tooltip="auto: ref.json の値（無ければ fully_preserved） / attribute_transfer: 顔と髪を "
                                       "frame の人物へ移す（frame が partially_preserved のときのみ）"),
                io.Boolean.Input("include_clothing", default=True, tooltip="fully_preserved のとき服装も固定"),
                io.String.Input("extra", multiline=True, default="", placeholder="【キャラクターの補足】"),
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
        return io.NodeOutput(CharRef(_images(image, d), _join(d["desc"], extra), retention, include_clothing), True)


class MinimaxH3SimpleFrameRef(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MinimaxH3SimpleFrameRef", display_name="MiniMax-H3 Simple Frame Ref", category=CATEGORY,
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
                io.String.Input("extra", multiline=True, default="", placeholder="【フレームの補足】"),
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
            inputs=[
                _enable(),
                io.Audio.Input("audio", optional=True),
                io.Combo.Input("audio_role", options=AUDIO_ROLES, default="reference"),
                io.Boolean.Input("lipsync", default=True),
                io.String.Input("extra", multiline=True, default="", placeholder="【音声の補足】"),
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
            description="画像は character_1 → character_2 → frame の順に Ref2V の ref_images へ接続",
            inputs=[H3S_CHAR.Input("character", optional=True), H3S_FRAME.Input("frame", optional=True),
                    H3S_AUDIO.Input("audio_ref", optional=True)],
            outputs=[H3S_BUNDLE.Output("bundle"), io.String.Output("status"),
                     io.Image.Output("character_1"), io.Image.Output("character_2"),
                     io.Image.Output("frame_image"), io.Audio.Output("audio")],
        )

    @classmethod
    def execute(cls, character=None, frame=None, audio_ref=None):
        b = make_bundle(character, frame, audio_ref)
        pins = b.pins()
        return io.NodeOutput(b, b.status(),
                             *[pins.get(k, (None, ""))[0] for k in ("character_1", "character_2", "frame", "audio")])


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
                io.Combo.Input("subject_type", options=SUBJECT_TYPES, default="woman"),
                io.Boolean.Input("auto_speech_cue", default=True),
            ],
            outputs=[io.String.Output("prompt"), io.String.Output("status")],
        )

    @classmethod
    def execute(cls, bundle, shot_text, dialogue, camera_style, soundscape, enable_music, music_text,
                subject_type, auto_speech_cue):
        return io.NodeOutput(*generate(bundle, shot_text, dialogue, camera_style, soundscape, enable_music,
                                       music_text, subject_type, auto_speech_cue))


SIMPLE_NODES = [MinimaxH3SimpleCharacterRef, MinimaxH3SimpleFrameRef, MinimaxH3SimpleAudioRef,
                MinimaxH3SimpleBundle, MinimaxH3SimplePrompt]
