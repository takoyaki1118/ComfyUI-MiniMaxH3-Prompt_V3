"""シンプル1ショット用コンパイラ（ComfyUI 非依存）。既存の refs.py とは独立。

- キャラクター参照は女性用1枚のみ。<Subject 1> はその女性（セリフ・音声の話者）。
- フレーム参照が ON（先頭/末尾フレーム）の場合、フレーム内の女性は
  キャラクター参照の女性で置き換え（顔・髪型・髪色・肌の色・体型、服装は
  include_clothing に従う）、男性はフレーム側の見た目・女性との位置関係・
  動作を残す。男性のリファレンスは使わない。
- フレーム参照が OFF / 未接続の場合は、男性・フレームの記述は入らない。
- 音声参照は任意。ON の場合だけ音声参照あり用のプロンプトになり、
  OFF / 未接続の場合は音声なしのプロンプトになる。
Picture の採番: character（1枚）→ frame。
"""
from dataclasses import dataclass, field

try:
    from .common import (clean_dialogue_text, clean_prompt, normalize_and_strip_shot,
                         normalize_tags, resolve_music)
    from .refs import AUDIO_DEF, AUDIO_RET, AUDIO_ROLES
except ImportError:
    from common import (clean_dialogue_text, clean_prompt, normalize_and_strip_shot,
                        normalize_tags, resolve_music)
    from refs import AUDIO_DEF, AUDIO_RET, AUDIO_ROLES

RETENTION_LEVELS = ["fully_preserved", "partially_preserved", "attribute_transfer", "weak_reference"]
KEYFRAME = ("fully_preserved", "partially_preserved")   # 先頭/末尾フレームとして使う値
MAX_CHAR_IMAGES = 1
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
    def char_pic(self):
        return 1 if self.char and self.char.images else 0

    @property
    def frame_pic(self):
        return self.char_pic + 1 if self.frame and self.frame.images else 0

    def pins(self):
        """ピン名 -> (メディア, ラベル)。無いピンは含まない。"""
        out = {}
        if self.char_pic:
            out["character_image"] = (self.char.images[0], f"<Picture {self.char_pic}>")
        if self.frame_pic:
            out["frame_image"] = (self.frame.images[0], f"<Picture {self.frame_pic}>")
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
    if audio and audio.role not in AUDIO_ROLES:
        err(f"audio: 不明な role: {audio.role}")
    for r in (char, frame):
        if r and r.retention not in RETENTION_LEVELS:
            err(f"不明な retention: {r.retention}")
    if frame and frame.retention == "attribute_transfer" and not char:
        err("frame の attribute_transfer は移し先の character が必要です")
    if char and char.retention == "attribute_transfer" and not (frame and frame.retention == "partially_preserved"):
        err("character の attribute_transfer は frame が partially_preserved のときだけ使えます")
    if char and frame:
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


def _render(b):
    """(defs, rets, summary, man_subject) を返す。女性は常に <Subject 1>。"""
    c, f, a = b.char, b.frame, b.audio
    cp = f"<Picture {b.char_pic}>" if b.char_pic else ""
    fp = f"<Picture {b.frame_pic}>" if b.frame_pic else ""
    swap = bool(c and c.retention == "attribute_transfer")
    key = bool(f and f.retention in KEYFRAME)   # 先頭/末尾フレームとして使う場合のみ男性を定義
    exact = bool(f and f.retention == "fully_preserved")
    first = bool(f and f.frame_type == "first")
    # 男性の Subject 番号: 通常は 2、swap（顔・髪が <Subject 2>）のときは 3
    man = 3 if swap else 2
    man_tag = f"<Subject {man}>" if key else ""
    defs, rets, extra = [], [], []

    # ---- 女性（<Subject 1>）
    if swap:
        defs.append(f"<Subject 1> is the woman in {fp}, providing the body, clothing, and pose.")
        defs.append(f"<Subject 2> is the face and hair of the woman in the character reference image "
                    f"({cp}).{_sentence(c.desc)}")
        rets.append(f"<Subject 1> (appears in {SHOT}): partially_preserved - the body, clothing, and pose from {fp} "
                    "are retained, while the face and hair are replaced.")
        rets.append(f"<Subject 2> (appears in {SHOT}): attribute_transfer - the face and hair from {cp} are "
                    "transferred onto <Subject 1>.")
        extra.append("The face and hair of <Subject 2> are transferred onto <Subject 1>.")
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
        replace = ""
        if key and c.retention != "weak_reference":
            # フレーム内の女性をキャラ参照の女性で置き換える
            replace = (f" She replaces the woman shown in the frame reference ({fp}): her face, hairstyle, "
                       f"hair color, skin tone, body type, and proportions are taken from {cp}, "
                       f"not from {fp}.")
            if c.include_clothing:
                replace += (f" She is dressed in the outfit worn in {cp}, replacing the clothing of the woman "
                            f"in {fp}, and she keeps wearing that outfit throughout the video.")
            else:
                replace += f" Her clothing follows the woman shown in {fp}."
        defs.append(f"<Subject 1> is the woman depicted in the character reference image ({cp})."
                    f"{_sentence(c.desc)} {rule}{replace}")
        rets.append(f"<Subject 1> (appears in {SHOT}): {c.retention} - {ret}")
        extra.append(summ)
    elif f:   # frame だけ: 女性の同一性は retention に関係なく維持
        defs.append(f"<Subject 1> is the woman in {fp}, with the exact face, hair, clothing, skin tone, "
                    f"and body proportions of {fp}.")
        rets.append(f"<Subject 1> (appears in {SHOT}): fully_preserved - her face, hair, clothing, skin tone, "
                    f"and body from {fp} remain constant.")

    # ---- 男性（フレーム参照 ON のときだけ。男性リファレンスは使わない）
    if key:
        defs.append(f"{man_tag} is the man shown in the frame reference ({fp}). He is the same man throughout "
                    f"the video; his appearance, his position relative to <Subject 1>, and his action are "
                    f"retained as shown in {fp}.")
        rets.append(f"{man_tag} (appears in {SHOT}): {f.retention} - his appearance, position relative to "
                    f"<Subject 1>, and action from {fp} are retained.")
        extra.append(f"{man_tag} and the relative positions and action of the two follow the frame "
                     f"reference ({fp}).")

    # ---- フレーム
    if key:
        where = "first" if first else "last"
        replaced = ""
        if swap:
            replaced = " The face and hair of the woman in this image are replaced by <Subject 2>."
        elif c and c.retention != "weak_reference":
            replaced = " The woman in this image is replaced by <Subject 1>."
        if exact:
            defs.append(f"{fp} is the {where} frame of {SHOT}, showing <Subject 1> and {man_tag} in the exact "
                        f"pose, framing, composition, and lighting of the image.{replaced}{_sentence(f.desc)}")
            what = f"the exact composition, pose, framing, and lighting of {fp}"
        else:
            face = " with the face and hair of <Subject 2>" if swap else ""
            defs.append(f"{fp} is the {where} frame of {SHOT}, establishing the pose, framing, and composition "
                        f"of <Subject 1>{face} and {man_tag}; some details may differ.{replaced}"
                        f"{_sentence(f.desc)}")
            what = f"the general composition, pose, and framing of {fp}, with some details changed"
        excl = ""
        if c and not swap and c.retention != "weak_reference":
            excl = (" (excluding the woman's identity and clothing mapping)" if c.include_clothing
                    else " (excluding the woman's identity mapping)")
        rets.append(f"{fp} ({SHOT} {where} frame): {f.retention} - the video {'opens on' if first else 'ends on'} "
                    f"{what}{excl}.")
    elif f and f.retention == "attribute_transfer":
        # ポーズ・構図だけを移す。フレーム内の人物（男性含む）の同一性は残さない
        defs.append(f"<Subject 2> is the pose, framing, and composition shown in {fp}.{_sentence(f.desc)}")
        rets.append(f"<Subject 2> (appears in {SHOT}): attribute_transfer - the pose, framing, and composition are "
                    f"transferred onto <Subject 1>; the identity of anyone in {fp} is not retained, and {fp} is not "
                    "a first or last frame.")
        extra.append("The pose and composition of <Subject 2> are applied to <Subject 1>.")
    elif f:
        defs.append(f"{fp} is a loose visual reference for {SHOT}; it is not a first or last frame."
                    f"{_sentence(f.desc)}")
        rets.append(f"{fp} (loose visual reference for {SHOT}): weak_reference - only broad similarity in style, "
                    "composition, and atmosphere is retained.")
        extra.append(f"{fp} serves only as a loose guide for style, composition, and atmosphere.")

    # ---- 音声（任意: ON の場合だけ音声参照あり用の文面になる）
    if a and a.audios:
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
    if a and a.audios:
        tasks.append("audio reuse" if a.role.endswith("_copy") else "audio reference")
    who = f"<Subject 1> and {man_tag}" if key else "<Subject 1>"
    if key and first:
        body = (f"The target video starts from {'the exact first frame of ' if exact else 'an opening based on '}{fp} "
                f"and continues as one continuous shot of {who}.")
    elif key:
        body = (f"The target video is one continuous shot of {who} that gradually converges so that its final "
                f"moment {'lands exactly on' if exact else 'closely approaches'} {fp}.")
    else:
        body = "The target video is a single continuous shot of <Subject 1>."
    summary = " ".join([f"[{' + '.join(tasks)}]", body] + extra)
    return "\n".join(defs), "\n".join(rets), summary, man_tag


def generate(b, shot_text, dialogue="", camera_style="", soundscape="", enable_music=False, music_text="",
             auto_speech_cue=True):
    """(prompt, status) を返す。Bundle に ERROR があれば ValueError。"""
    if b.errors:
        raise ValueError("H3 simple refs ERROR: " + " / ".join(b.errors))
    warns = list(b.warnings)
    defs, rets, summary, man_tag = _render(b)
    body = normalize_and_strip_shot(shot_text)
    line = clean_dialogue_text(dialogue)
    if not body:
        body = "<Subject 1> appears in the scene."
        warns.append("本文が空のためフォールバック文を使用")
    if line and auto_speech_cue and "speaks" not in body:
        body += " <Subject 1> (S1) speaks a line."
        if man_tag:
            body += f" {man_tag} does not speak."
    f = b.frame
    if f and f.retention in KEYFRAME and f.frame_type == "last":
        fp = f"<Picture {b.frame_pic}>"
        if fp not in body:
            how = "exactly on" if f.retention == "fully_preserved" else "close to"
            body += f" The shot ends {how} the composition and pose of {fp}."
    shot = f"{SHOT} {body}"
    if line:
        shot += f"\n  <Subject 1> (S1) says, <d>[Japanese] {line}</d>"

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
