"""シンプル1ショット用コンパイラ（ComfyUI 非依存）。既存の refs.py とは独立。

Picture の採番: character（最大2枚）→ frame。
<Subject 1> は常に動画に登場する人物（セリフ・音声の話者）。
"""
from dataclasses import dataclass, field

try:
    from .common import (POSSESSIVE, clean_dialogue_text, clean_prompt, normalize_and_strip_shot,
                         normalize_tags, resolve_music)
    from .refs import AUDIO_DEF, AUDIO_RET
except ImportError:
    from common import (POSSESSIVE, clean_dialogue_text, clean_prompt, normalize_and_strip_shot,
                        normalize_tags, resolve_music)
    from refs import AUDIO_DEF, AUDIO_RET

RETENTION_LEVELS = ["fully_preserved", "partially_preserved", "attribute_transfer", "weak_reference"]
KEYFRAME = ("fully_preserved", "partially_preserved")   # 先頭/末尾フレームとして使う値
MAX_CHAR_IMAGES = 2
SHOT = "[Shot 1]"


@dataclass
class CharRef:
    images: list = field(default_factory=list)
    desc: str = ""
    retention: str = "fully_preserved"
    include_clothing: bool = True
    enabled: bool = True


@dataclass
class FrameRef:
    images: list = field(default_factory=list)
    desc: str = ""
    retention: str = "fully_preserved"
    frame_type: str = "first"
    enabled: bool = True


@dataclass
class AudioRef:
    audios: list = field(default_factory=list)
    desc: str = ""
    role: str = "reference"
    lipsync: bool = True
    enabled: bool = True


@dataclass
class SimpleBundle:
    char: CharRef = None
    frame: FrameRef = None
    audio: AudioRef = None
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def char_pics(self):
        return list(range(1, len(self.char.images[:MAX_CHAR_IMAGES]) + 1)) if self.char else []

    @property
    def frame_pic(self):
        return len(self.char_pics) + 1 if self.frame and self.frame.images else 0

    def pins(self):
        """ピン名 -> (メディア, ラベル)。無いピンは含まない。"""
        out = {}
        for n in self.char_pics:
            out[f"character_{n}"] = (self.char.images[n - 1], f"<Picture {n}>")
        if self.frame_pic:
            out["frame"] = (self.frame.images[0], f"<Picture {self.frame_pic}>")
        if self.audio and self.audio.audios:
            out["audio"] = (self.audio.audios[0], "<Audio 1>")
        return out

    def status(self):
        refs = ", ".join(f"{k}→{v[1]}" for k, v in self.pins().items()) or "no refs"
        if self.errors:
            return "ERROR: " + " / ".join(self.errors) + " | " + refs
        if self.warnings:
            return "WARN: " + " / ".join(self.warnings) + " | " + refs
        return "OK " + refs


def make_bundle(char=None, frame=None, audio=None):
    char, frame, audio = [r if r is not None and r.enabled else None for r in (char, frame, audio)]
    b = SimpleBundle(char, frame, audio)
    err, warn = b.errors.append, b.warnings.append
    if not char and not frame:
        err("character か frame のどちらかが必要です")
    if char and not char.images:
        err("character: 画像がありません")
    if char and len(char.images) > MAX_CHAR_IMAGES:
        err(f"character: 画像は{MAX_CHAR_IMAGES}枚までです")
    if frame and not frame.images:
        err("frame: 画像がありません")
    if audio and not audio.audios:
        err("audio: 音声がありません")
    for r in (char, frame):
        if r and r.retention not in RETENTION_LEVELS:
            err(f"不明な retention: {r.retention}")
    if frame and frame.retention == "attribute_transfer" and not char:
        err("frame の attribute_transfer は移し先の character が必要です")
    if char and char.retention == "attribute_transfer" and not (frame and frame.retention == "partially_preserved"):
        err("character の attribute_transfer は frame が partially_preserved のときだけ使えます")
    if char and frame:
        if char.retention == frame.retention == "fully_preserved":
            warn("character と frame の服装が違う場合は競合します")
        if char.retention == "weak_reference" and frame.retention in KEYFRAME:
            warn("character が weak_reference のため、人物の外見は frame に寄る可能性があります")
    if frame and len(frame.images) > 1:
        warn("frame は先頭の1枚だけ使います")
    return b


def _sentence(text):
    t = normalize_tags((text or "").strip())
    if t and t[-1] not in ".!?。！？":
        t += "."
    return f" {t}" if t else ""


def _render(b, subject_type):
    """(defs, rets, summary) を返す。"""
    c, f, a = b.char, b.frame, b.audio
    poss = POSSESSIVE.get(subject_type, "their")
    cp = ", ".join(f"<Picture {n}>" for n in b.char_pics)
    fp = f"<Picture {b.frame_pic}>"
    swap = bool(c and c.retention == "attribute_transfer")
    key = bool(f and f.retention in KEYFRAME)
    exact = bool(f and f.retention == "fully_preserved")
    first = bool(f and f.frame_type == "first")
    defs, rets, extra = [], [], []
    img = "image" if len(b.char_pics) == 1 else "images"

    # ---- 人物
    if swap:
        defs.append(f"<Subject 1> is the {subject_type} in {fp}, providing the body, clothing, and pose.")
        defs.append(f"<Subject 2> is the face and hair of the {subject_type} in the character reference {img} "
                    f"({cp}).{_sentence(c.desc)}")
        rets.append(f"<Subject 1> (appears in {SHOT}): partially_preserved - the body, clothing, and pose from {fp} "
                    "are retained, while the face and hair are replaced.")
        rets.append(f"<Subject 2> (appears in {SHOT}): attribute_transfer - the face and hair from {cp} are "
                    "transferred onto <Subject 1>.")
        extra.append(f"The face and hair of <Subject 2> are transferred onto <Subject 1>.")
    elif c:
        lock = "face, hair, " + ("clothing, " if c.include_clothing else "") + "skin tone, and body proportions"
        rule, ret, summ = {
            "fully_preserved": (
                f"Maintain the exact {lock} of the reference.",
                f"the exact {lock} from {cp} remain consistent; only expression, pose, and movement change as described.",
                f"The appearance of <Subject 1> is strictly locked to the character reference ({cp})."),
            "partially_preserved": (
                "Keep the face, hair, skin tone, and body proportions of the reference; clothing and minor details "
                "may change as described.",
                f"the identity from {cp} is retained, while clothing and minor details may change.",
                f"<Subject 1> keeps the identity of the character reference ({cp}), allowing changes in clothing and details."),
            "weak_reference": (
                "The reference suggests only the broad character type and art style; facial features, hair, and "
                "clothing may differ.",
                f"only broad similarity in character category and style to {cp} is retained.",
                f"<Subject 1> is only loosely based on the character reference ({cp})."),
        }[c.retention]
        defs.append(f"<Subject 1> is the {subject_type} depicted in the character reference {img} ({cp})."
                    f"{_sentence(c.desc)} {rule}")
        rets.append(f"<Subject 1> (appears in {SHOT}): {c.retention} - {ret}")
        extra.append(summ)
    elif f:   # frame だけ: 人物の同一性は retention に関係なく維持
        defs.append(f"<Subject 1> is the {subject_type} in {fp}, with the exact face, hair, clothing, skin tone, "
                    f"and body proportions of {fp}.")
        rets.append(f"<Subject 1> (appears in {SHOT}): fully_preserved - {poss} face, hair, clothing, skin tone, "
                    f"and body from {fp} remain constant.")

    # ---- フレーム
    if key:
        where = "first" if first else "last"
        if exact:
            defs.append(f"{fp} is the {where} frame of {SHOT}, showing <Subject 1> in the exact pose, framing, "
                        f"composition, and lighting of the image.{_sentence(f.desc)}")
            what = f"the exact composition, pose, framing, and lighting of {fp}"
        else:
            face = " with the face and hair of <Subject 2>" if swap else ""
            defs.append(f"{fp} is the {where} frame of {SHOT}, establishing the pose, framing, and composition of "
                        f"<Subject 1>{face}; some details may differ.{_sentence(f.desc)}")
            what = f"the general composition, pose, and framing of {fp}, with some details changed"
        excl = " (excluding subject identity mapping)" if c and not swap else ""
        rets.append(f"{fp} ({SHOT} {where} frame): {f.retention} - the video {'opens on' if first else 'ends on'} "
                    f"{what}{excl}.")
    elif f and f.retention == "attribute_transfer":
        n = 2   # swap は frame=partially_preserved 限定なので番号は衝突しない
        defs.append(f"<Subject {n}> is the pose, framing, and composition shown in {fp}.{_sentence(f.desc)}")
        rets.append(f"<Subject {n}> (appears in {SHOT}): attribute_transfer - the pose, framing, and composition are "
                    f"transferred onto <Subject 1>; the identity of anyone in {fp} is not retained, and {fp} is not "
                    "a first or last frame.")
        extra.append(f"The pose and composition of <Subject {n}> are applied to <Subject 1>.")
    elif f:
        defs.append(f"{fp} is a loose visual reference for {SHOT}; it is not a first or last frame."
                    f"{_sentence(f.desc)}")
        rets.append(f"{fp} (loose visual reference for {SHOT}): weak_reference - only broad similarity in style, "
                    "composition, and atmosphere is retained.")
        extra.append(f"{fp} serves only as a loose guide for style, composition, and atmosphere.")

    # ---- 音声
    if a:
        lip = " The lip movements of <Subject 1> are synchronized to it." if a.lipsync else ""
        defs.append(f"{AUDIO_DEF[a.role].format(a='<Audio 1>')}.{lip}{_sentence(a.desc)}")
        rets.append(f"<Audio 1>: {a.role} - {AUDIO_RET[a.role].format(a='<Audio 1>')}")
        extra.append("The voice of <Subject 1> follows <Audio 1>.")

    # ---- summary
    tasks = []
    if key:
        tasks.append("keyframe completion")
    if c or (f and not key):
        tasks.append("reference generation")
    if a:
        tasks.append("audio reuse" if a.role.endswith("_copy") else "audio reference")
    if key and first:
        body = (f"The target video starts from {'the exact first frame of ' if exact else 'an opening based on '}{fp} "
                "and continues as one continuous shot of <Subject 1>.")
    elif key:
        body = ("The target video is one continuous shot of <Subject 1> that gradually converges so that its final "
                f"moment {'lands exactly on' if exact else 'closely approaches'} {fp}.")
    else:
        body = "The target video is a single continuous shot of <Subject 1>."
    summary = " ".join([f"[{' + '.join(tasks)}]", body] + extra)
    return "\n".join(defs), "\n".join(rets), summary


def generate(b, shot_text, dialogue="", camera_style="", soundscape="", enable_music=False, music_text="",
             subject_type="woman", auto_speech_cue=True):
    """(prompt, status) を返す。Bundle に ERROR があれば ValueError。"""
    if b.errors:
        raise ValueError("H3 simple refs ERROR: " + " / ".join(b.errors))
    warns = list(b.warnings)
    body = normalize_and_strip_shot(shot_text)
    line = clean_dialogue_text(dialogue)
    if not body:
        body = "<Subject 1> appears in the scene."
        warns.append("本文が空のためフォールバック文を使用")
    if line and auto_speech_cue and "speaks" not in body:
        body += " <Subject 1> (S1) speaks a line."
    f = b.frame
    if f and f.retention in KEYFRAME and f.frame_type == "last":
        fp = f"<Picture {b.frame_pic}>"
        if fp not in body:
            how = "exactly on" if f.retention == "fully_preserved" else "close to"
            body += f" The shot ends {how} the composition and pose of {fp}."
    shot = f"{SHOT} {body}"
    if line:
        shot += f"\n  <Subject 1> (S1) says, <d>[Japanese] {line}</d>"

    defs, rets, summary = _render(b, subject_type)
    camera = (camera_style or "").strip()
    camera_line = f"The target video is filmed in {camera}.\n" if camera else ""
    prompt = f"""subject_definitions:
{defs}

summary: {summary}

retention_analysis:
{rets}

detailed_description:
{camera_line}{shot}

overall_soundscape: {(soundscape or '').strip() or 'N/A'}
non_diegetic_music: {resolve_music(enable_music, music_text)}"""
    refs = ", ".join(f"{k}→{v[1]}" for k, v in b.pins().items())
    status = f"WARN [refs] {refs} | " + " / ".join(warns) if warns else f"OK [refs] {refs}"
    return clean_prompt(prompt), status
