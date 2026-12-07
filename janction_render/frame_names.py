"""連番の名前と置き場所（12/7、受付の旗 JR_FRAME_NAMES。受付・CLI・手元の MCP で同じ決まりを使う）。

アニメの制作会社から「連番のファイル名と保存先のフォルダを指定できるか」と聞かれた（12/7）。描いたコマは frame_0001.png の名前で
残し、受け取るとき（zip・CLI の保存・保存先への送り）にだけ名前を付け直す。描き直しはしない。

名前の型は Blender の出力の欄と同じ書き方: 「Cut_012/BG/C012_BG_####」。

  - '/' で区切った前の部分はフォルダ、最後の部分がファイル名
  - '#' の続き（1 か所）がコマの番号で、'#' の数が桁数（足りなければ桁が増える、Blender と同じ）。'#' が無ければ最後に 4 桁
  - 拡張子は描いたファイルのまま（.png・.exr）。型の最後に .png などを書いてもよいが、描いたファイルと違えば断る
  - start を渡すと、仕事の最初のコマがその番号になる（101 なら 101, 102 …）。渡さなければシーンのコマ番号のまま
  - 付け直すのは frame_NNNN.<画像>（分けた仕上げの part-01_frame_NNNN も）だけ。動画・点検の json などは元の名前で zip の一番上に

このファイルは受付（server/）を読まない（公開の Python クライアントにも入る）。
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Optional

FLAG = "JR_FRAME_NAMES"
MAX_PATTERN = 200
MAX_SEGMENTS = 8
MAX_START = 9_999_999
DEFAULT_DIGITS = 4
MAX_DIGITS = 9
IMAGE_EXTS = (".png", ".exr", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".tga")
# 名前の中で使ってよい記号（文字・数字は Unicode の文字と数字なら何でも。日本語のフォルダ名も使える）
_PUNCT = set("_-.+()[] ")
_FRAME = re.compile(r"^(?:(?P<part>[A-Za-z0-9-]{1,32})_)?frame_(?P<n>\d{1,9})(?P<ext>\.[A-Za-z0-9]{2,5})$")
_WIN_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


class BadFrameNames(ValueError):
    """名前の型・始まりの番号が使えない（利用者に返す 1 文）。"""


@dataclass(frozen=True)
class Spec:
    pattern: str                  # 整えた型（区切りは '/'、拡張子を除く）
    folders: tuple[str, ...]      # フォルダ
    head: str                     # 番号の前
    digits: int                   # 番号の桁数
    tail: str                     # 番号の後
    start: Optional[int]          # 最初のコマの番号（None ならシーンのコマ番号のまま）
    ext: Optional[str]            # 型に書いてあった拡張子（無ければ None）

    def name_for(self, number: int, ext: str) -> str:
        """番号 number・拡張子 ext のファイルの置き場所（'/' 区切りの相対パス）。"""
        base = f"{self.head}{number:0{self.digits}d}{self.tail}{ext.lower()}"
        return "/".join((*self.folders, base))


def _segment_ok(seg: str, last: bool) -> Optional[str]:
    """フォルダ名・ファイル名の 1 つが使えなければ、その理由。"""
    if not seg:
        return "empty folder name (two '/' in a row, or '/' at the start or end)"
    if seg in (".", "..") or seg.startswith("."):
        return f"{seg!r}: a name may not start with '.'"
    if seg != seg.strip() or seg.endswith("."):
        return f"{seg!r}: a name may not start or end with a space, or end with '.'"
    if seg.split(".")[0].lower() in _WIN_RESERVED:
        return f"{seg!r} is a reserved name on Windows"
    for ch in seg:
        if ch == "#" and last:
            continue
        if ch in _PUNCT:
            continue
        if ch.isalnum() and unicodedata.category(ch)[0] in ("L", "N"):
            continue
        return (f"{seg!r}: use letters, digits, spaces and _ - . + ( ) [ ] only" + (" ('#' only in the file name)" if ch == "#" else ""))
    return None


def parse(pattern: object, start: object = None) -> Spec:
    """名前の型と始まりの番号を確かめて Spec にする。使えなければ BadFrameNames（利用者に返す 1 文）。"""
    if not isinstance(pattern, str) or not pattern.strip():
        raise BadFrameNames("frame_names must be a name pattern such as 'Cut_012/BG/C012_BG_####'")
    raw = unicodedata.normalize("NFC", pattern.strip()).replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    if len(raw) > MAX_PATTERN:
        raise BadFrameNames(f"frame_names is at most {MAX_PATTERN} characters")
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raise BadFrameNames("frame_names is a path inside the download (folders and a file name), not an absolute path")
    if any(ord(c) < 32 for c in raw):
        raise BadFrameNames("frame_names may not contain control characters")
    segs = raw.split("/")
    if len(segs) > MAX_SEGMENTS:
        raise BadFrameNames(f"frame_names has at most {MAX_SEGMENTS - 1} folders")
    for i, seg in enumerate(segs):
        why = _segment_ok(seg, i == len(segs) - 1)
        if why:
            raise BadFrameNames(f"frame_names: {why}")
    name = segs[-1]
    ext = None
    low = name.lower()
    for e in IMAGE_EXTS:
        if low.endswith(e) and len(name) > len(e):
            ext, name = (".jpg" if e == ".jpeg" else ".tif" if e == ".tiff" else e), name[: -len(e)]
            break
    runs = re.findall(r"#+", name)
    if len(runs) > 1:
        raise BadFrameNames("frame_names: put the frame number in one place (one run of '#', e.g. C012_BG_####)")
    if runs:
        head, tail = name.split(runs[0], 1)
        digits = len(runs[0])
    else:
        head, tail, digits = name, "", DEFAULT_DIGITS
    if digits > MAX_DIGITS:
        raise BadFrameNames(f"frame_names: at most {MAX_DIGITS} '#' for the frame number")
    num: Optional[int] = None
    if start is not None and start != "":
        if isinstance(start, bool) or not isinstance(start, (int, str)):
            raise BadFrameNames("frame_names_start must be a whole number (the number of the first frame)")
        try:
            num = int(start)
        except ValueError:
            raise BadFrameNames("frame_names_start must be a whole number (the number of the first frame)") from None
        if not 0 <= num <= MAX_START:
            raise BadFrameNames(f"frame_names_start must be between 0 and {MAX_START}")
    folders = tuple(segs[:-1])
    clean = "/".join((*folders, f"{head}{'#' * digits}{tail}"))
    return Spec(pattern=clean, folders=folders, head=head, digits=digits, tail=tail, start=num, ext=ext)


def frame_of(name: str) -> Optional[tuple[int, str]]:
    """frame_0001.png・part-01_frame_0001.png の（コマ番号, 拡張子）。コマの画像でなければ None。"""
    m = _FRAME.match(name or "")
    if not m or m.group("ext").lower() not in IMAGE_EXTS:
        return None
    return int(m.group("n")), m.group("ext").lower()


def number_for(spec: Spec, frame: int, first_frame: int) -> int:
    """シーンのコマ番号 frame の、届ける番号。"""
    if spec.start is None:
        return frame
    return spec.start + (frame - first_frame)


def plan(names: Iterable[str], spec: Spec, first_frame: int) -> dict[str, str]:
    """元の名前 → 届ける置き場所（コマの画像だけ）。同じ置き場所に 2 つが当たる・型の拡張子と違うなら BadFrameNames。
    first_frame は仕事（分けた仕上げは全体）の最初のコマ。番号が負になるコマ（範囲より前）は付け直さない。"""
    out: dict[str, str] = {}
    seen: dict[str, str] = {}
    others: set[str] = set()
    for name in names:
        got = frame_of(name)
        if got is None:
            others.add(name.lower())
            continue
        frame, ext = got
        if spec.ext and spec.ext != (".jpg" if ext == ".jpeg" else ".tif" if ext == ".tiff" else ext):
            raise BadFrameNames(f"frame_names ends in {spec.ext} but the frames are {ext} files (the format is not changed "
                                f"by renaming: leave the extension out, or render with that output)")
        number = number_for(spec, frame, first_frame)
        if number < 0:
            others.add(name.lower())      # 仕事の範囲より前のコマ（ふつうは無い）: 受け取りを止めず、元の名前のまま
            continue
        dest = spec.name_for(number, ext)
        key = dest.lower()        # Windows・macOS は大文字と小文字を区別しない
        if key in seen:
            raise BadFrameNames(f"frame_names gives {seen[key]} and {name} the same name ({dest})")
        seen[key] = name
        out[name] = dest
    clash = next((d for d in out.values() if d.lower() in others), None)
    if clash:
        raise BadFrameNames(f"frame_names gives a frame the name of another file of the job ({clash})")
    return out


def example(spec: Spec, first_frame: int, last_frame: int, ext: str = ".png") -> list[str]:
    """最初の 2 コマと最後のコマの置き場所（答えに見せる見本）。"""
    frames = [first_frame] + ([first_frame + 1] if last_frame > first_frame else [])
    if last_frame > first_frame + 1:
        frames.append(last_frame)
    return [spec.name_for(number_for(spec, f, first_frame), ext) for f in frames]
