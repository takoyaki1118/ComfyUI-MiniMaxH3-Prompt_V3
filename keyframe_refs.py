"""Simple系「女性キャラ1枚 + キーフレーム4枚」用コンパイラ（ComfyUI 非依存）。

想定する使い方:
  - 女性キャラクター参照は1枚だけ。その人物の同一性（顔・髪・体型）は
    キャラ参照で固定する。
  - キーフレームは最大4枚。画面・ポーズ・動作の進行を示すガイドであり、
    1枚目=冒頭、2枚目=約1/3、3枚目=約2/3、4枚目=終端の時刻に置く。
  - 各参照は enable の ON/OFF だけで切り替える。OFF のキーフレームがあっても
    残りのキーフレームの時刻（スロット位置）は動かない。
  - Picture の採番は character -> keyframe_1 -> ... -> keyframe_4 の順で、
    有効な参照だけを詰めて振る。Bundle の出力ピンはスロットごとに固定。

ショット本文は補助程度でよい。キーフレーム列のたどり方（連続した動きとして
補間し、カットや静止画の羅列にしないこと）は自動で文章化する。
"""
from dataclasses import dataclass, field

try:
    from .common import clean_dialogue_text, clean_prompt, normalize_and_strip_shot, normalize_tags, resolve_music
except ImportError:
    from common import clean_dialogue_text, clean_prompt, normalize_and_strip_shot, normalize_tags, resolve_music

KEYFRAME_RETENTIONS = ["partially_preserved", "fully_preserved", "weak_reference"]
MAX_KEYFRAMES = 4
SHOT = "[Shot 1]"
# スロット -> 動画全体に対する位置（0.0=冒頭、1.0=終端）
SLOT_POSITIONS = {1: 0.0, 2: 1.0 / 3.0, 3: 2.0 / 3.0, 4: 1.0}
SLOT_NAMES = {1: "opening", 2: "second phase", 3: "third phase", 4: "final moment"}


@dataclass
class KeyframeCharacterRef:
    images: list = field(default_factory=list)
    desc: str = ""
    include_clothing: bool = True
    enabled: bool = True


@dataclass
class KeyframeRef:
    images: list = field(default_factory=list)
    desc: str = ""
    retention: str = "partially_preserved"
    enabled: bool = True


@dataclass
class KeyframeBundle:
    char: KeyframeCharacterRef = None
    # スロット番号(1..4) -> KeyframeRef。有効なものだけ入る。
    keyframes: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def char_pic(self):
        return 1 if self.char and self.char.images else 0

    def keyframe_pic(self, slot):
        """スロットの <Picture N> 番号。無効・画像なしなら 0。"""
        if slot not in self.keyframes or not self.keyframes[slot].images:
            return 0
        n = 1 if self.char_pic else 0
        for s in sorted(self.keyframes):
            if self.keyframes[s].images:
                n += 1
            if s == slot:
                return n
        return 0

    def pins(self):
        """ピン名 -> (メディア, ラベル)。無いピンは含まない。ピンの並びが接続順。"""
        out = {}
        if self.char_pic:
            out["character_image"] = (self.char.images[0], "<Picture 1>")
        for slot in sorted(self.keyframes):
            pic = self.keyframe_pic(slot)
            if pic:
                out[f"keyframe_{slot}_image"] = (self.keyframes[slot].images[0], f"<Picture {pic}>")
        return out

    def status(self):
        refs = ", ".join(f"{k}→{v[1]}" for k, v in self.pins().items()) or "no refs"
        if self.errors:
            return "ERROR: " + " / ".join(self.errors) + " | " + refs
        if self.warnings:
            return "WARN: " + " / ".join(self.warnings) + " | " + refs
        return "OK " + refs


def make_keyframe_bundle(char=None, keyframes=None):
    """keyframes はスロット1..4に対応するリスト（None・OFF は除外される）。"""
    char = char if char is not None and char.enabled else None
    slots = {}
    for slot, ref in enumerate(keyframes or [], 1):
        if slot > MAX_KEYFRAMES:
            break
        if ref is not None and ref.enabled:
            slots[slot] = ref
    b = KeyframeBundle(char, slots)
    err, warn = b.errors.append, b.warnings.append
    if not slots:
        err("keyframe が1枚も有効になっていません")
    if char:
        if not char.images:
            err("character: 画像がありません")
        elif len(char.images) > 1:
            warn("character は先頭の1枚だけ使います")
    else:
        warn("character 参照が無いため、人物の同一性はキーフレーム画像に寄ります")
    for slot, ref in sorted(slots.items()):
        if not ref.images:
            err(f"keyframe_{slot}: 画像がありません")
        elif len(ref.images) > 1:
            warn(f"keyframe_{slot} は先頭の1枚だけ使います")
        if ref.retention not in KEYFRAME_RETENTIONS:
            err(f"keyframe_{slot}: 不明な retention: {ref.retention}")
    return b


def _sentence(text):
    t = normalize_tags((text or "").strip())
    if t and t[-1] not in ".!?。！？":
        t += "."
    return f" {t}" if t else ""


def _time_phrase(slot, duration):
    """スロット位置の時刻表現。duration が 0 以下なら空文字。"""
    if not duration or duration <= 0:
        return ""
    pos = SLOT_POSITIONS[slot]
    if pos == 0.0:
        return "at the very beginning"
    if pos == 1.0:
        return "at the end"
    return f"around the {duration * pos:.1f}-second mark"


def _render(b):
    """(defs, rets, summary) を返す。"""
    c = b.char
    defs, rets = [], []

    # ---- 人物（女性キャラ1枚で同一性を固定）
    if c and c.images:
        clothing = ("clothing, " if c.include_clothing else "")
        lock = f"face, hair, {clothing}skin tone, and body proportions"
        defs.append(
            f"<Subject 1> is the woman depicted in the character reference image (<Picture 1>)."
            f"{_sentence(c.desc)} Maintain the exact {lock} of the reference throughout the video; "
            "only her expression, pose, and movement change."
            + ("" if c.include_clothing else
               " Her clothing follows the keyframe references and the shot description."))
        rets.append(
            f"<Subject 1> (appears in {SHOT}): fully_preserved - the exact {lock} from <Picture 1> "
            "remain consistent in every keyframe and between them"
            + ("." if c.include_clothing else
               ", while her clothing may change as shown in the keyframes."))
        identity = ("The appearance of <Subject 1> is strictly locked to the character reference "
                    "(<Picture 1>), even where a keyframe image shows a different person.")
    else:
        first_pic = b.keyframe_pic(min(b.keyframes)) if b.keyframes else 0
        defs.append(
            f"<Subject 1> is the woman shown in the keyframe reference images, first seen in "
            f"<Picture {first_pic}>, with the same face, hair, skin tone, and body proportions throughout.")
        rets.append(
            f"<Subject 1> (appears in {SHOT}): fully_preserved - her identity stays consistent "
            "across all keyframes and between them.")
        identity = "The identity of <Subject 1> stays consistent across the keyframes."

    # ---- キーフレーム（画面・ポーズ・動作進行のガイド）
    for slot in sorted(b.keyframes):
        ref = b.keyframes[slot]
        pic = f"<Picture {b.keyframe_pic(slot)}>"
        where = SLOT_NAMES[slot]
        if ref.retention == "fully_preserved":
            defs.append(
                f"{pic} is keyframe {slot} of {SHOT}, the {where} of the shot, showing the exact "
                f"composition, pose, framing, scene, and lighting of that moment.{_sentence(ref.desc)}")
            what = (f"the exact composition, pose, framing, scene, and lighting of {pic} are reproduced "
                    f"at the {where} of the shot")
        elif ref.retention == "weak_reference":
            defs.append(
                f"{pic} is keyframe {slot} of {SHOT}, a loose guide for the {where} of the shot, "
                f"suggesting the general action phase, composition, and atmosphere.{_sentence(ref.desc)}")
            what = (f"only the broad action phase, composition, and atmosphere of {pic} are suggested "
                    f"at the {where} of the shot")
        else:  # partially_preserved（既定: ガイドとして使う）
            defs.append(
                f"{pic} is keyframe {slot} of {SHOT}, the guide for the {where} of the shot, defining "
                f"the composition, pose, framing, scene, and stage of the action at that moment; "
                f"minor details may differ.{_sentence(ref.desc)}")
            what = (f"the composition, pose, framing, scene, and stage of the action of {pic} are "
                    f"followed at the {where} of the shot, with minor details allowed to change")
        excl = " (excluding subject identity mapping)" if c and c.images else ""
        rets.append(f"{pic} ({SHOT} keyframe {slot}, {where}): {ref.retention} - {what}{excl}.")

    tasks = "keyframe completion + reference generation" if c and c.images else "keyframe completion"
    summary = (f"[{tasks}] The target video is one continuous shot of <Subject 1> that passes through "
               "the keyframe references in order, moving continuously between them without cuts. "
               + identity)
    return "\n".join(defs), "\n".join(rets), summary


def _sequence_text(b, duration):
    """キーフレーム列をたどる動きの文章。"""
    parts = []
    slots = sorted(b.keyframes)
    for i, slot in enumerate(slots):
        pic = f"<Picture {b.keyframe_pic(slot)}>"
        ref = b.keyframes[slot]
        exact = ref.retention == "fully_preserved"
        in_pose = (f"in the composition and pose of {pic}" if exact
                   else f"close to the composition and pose of {pic}")
        through_pose = (f"through the composition and pose of {pic}" if exact
                        else f"through a composition and pose close to {pic}")
        when = _time_phrase(slot, duration)
        if slot == 1:
            parts.append(f"The shot begins {in_pose}.")
        elif slot == MAX_KEYFRAMES:
            parts.append(f"The shot ends {in_pose}.")
        elif i == 0:
            lead = when.capitalize() if when else "Early in the shot"
            parts.append(f"{lead}, the shot moves {through_pose}.")
        else:
            lead = f"{when.capitalize()}, it" if when else "It then"
            parts.append(f"{lead} moves {through_pose}.")
    if len(slots) >= 2:
        parts.append(
            "Between these keyframes, <Subject 1> moves continuously and naturally from one pose and "
            "composition to the next in a single unbroken shot, without cuts or frozen stills; "
            "the keyframes are moments within the motion, not separate scenes.")
    return " ".join(parts)


def generate_keyframe(b, duration=15.0, shot_text="", dialogue="", style_text="",
                      soundscape="", enable_music=False, music_text="", auto_speech_cue=True):
    """(prompt, status) を返す。Bundle に ERROR があれば ValueError。

    shot_text は補助説明。空でもキーフレーム列だけで本文が成立する。
    style_text は自由文のまま detailed_description の冒頭に入る。
    """
    if b.errors:
        raise ValueError("H3 keyframe refs ERROR: " + " / ".join(b.errors))
    warns = list(b.warnings)
    try:
        duration = float(duration)
    except (TypeError, ValueError):
        duration = 0.0
    if duration > 15.0:
        warns.append(f"duration {duration:.1f} 秒は目安の15秒を超過しています")
        duration = 15.0

    body = normalize_and_strip_shot(shot_text)
    if not body:
        body = "<Subject 1> performs the action shown across the keyframe references."
    line = clean_dialogue_text(dialogue)
    if line and auto_speech_cue and "speaks" not in body:
        body += " <Subject 1> (S1) speaks a line."
    sequence = _sequence_text(b, duration)
    shot = f"{SHOT} {body} {sequence}".strip()
    if line:
        shot += f"\n  <Subject 1> (S1) says, <d>[Japanese] {line}</d>"

    defs, rets, summary = _render(b)
    style = normalize_tags((style_text or "").strip())
    style_line = ""
    if style:
        if style[-1] not in ".!?。！？":
            style += "."
        style_line = style + "\n"
    prompt = f"""subject_definitions:
{defs}

summary: {summary}

retention_analysis:
{rets}

detailed_description:
{style_line}{shot}

overall_soundscape: {(soundscape or '').strip() or 'N/A'}
non_diegetic_music: {resolve_music(enable_music, music_text)}"""
    refs = ", ".join(f"{k}→{v[1]}" for k, v in b.pins().items())
    times = ", ".join(
        f"keyframe_{s}@{duration * SLOT_POSITIONS[s]:.1f}s" for s in sorted(b.keyframes)) if duration > 0 else ""
    status = f"OK [refs] {refs}" + (f" | {times}" if times else "")
    if warns:
        status = f"WARN [refs] {refs}" + (f" | {times}" if times else "") + " | " + " / ".join(warns)
    return clean_prompt(prompt), status
