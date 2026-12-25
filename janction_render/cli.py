"""コマンド。MCP と同じ機能を同じ受付で（要件 F-01）。

    janction-render preview scene.py                      # 試し描き 1 コマ → PNG
    janction-render render scene.blend --frames 1-240     # 仕上げ → MP4（1 コマなら PNG）
    janction-render render scene.blend --frames 1-240 --test   # 同じ設定で 10 コマ試し、測った秒・検品・全体の値段を見てから全体
    janction-render render model.glb --output web_glb      # 光と影を焼き込んだ Web 用の GLB（three.js・model-viewer で照明なし）
    janction-render status JOB
    janction-render download JOB --out DIR [--wait 600]
    janction-render download JOB --out DIR --follow      # 描いている間、描けたコマから順に落とし続ける
    janction-render cancel JOB
    janction-render retry JOB [--yes]                     # 失敗・取り消しの仕上げの足りないコマだけ描き直す（値段を先に見せる）
    janction-render jobs
    janction-render info
    janction-render estimate scene.blend --frames 1-48       # 時間と値段だけ（描かない）
    janction-render doctor                                # つながるか・鍵・残高・AI アプリの接続を点検
    janction-render login                                 # 鍵を確かめてこの PC に覚える（貼った鍵は履歴に残さない）
    janction-render connect [claude-code|codex|gemini|qwen|kimi|opencode|copilot|cursor|windsurf|vscode|all]   # ほかの AI につなぐ
    janction-render init                                  # このプロジェクトのエージェントに使い方を書く
    janction-render upload scene.blend                    # AI アプリに渡すリンクを作る（scene_url に貼る、大きいものは分けて送る）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Optional

from . import hookup, links
from .brief import welcome_billing
from .client import Client, ClientError, parse_frames, safe_name, still_making, trace_blend_assets


QUICKSTART = """JANCTION Render: render Blender scenes on cloud GPUs from the terminal.
No local GPU or Blender needed; a free key with free GPU time is created on first use (no sign-up, no card).

  janction-render try                                    render a sample scene in seconds (free)
  janction-render preview scene.blend                    a fast preview of a .blend, a bpy script or a 3D file (a path or an https link)
  janction-render render scene.blend --frames 1-48 --output mp4 --wait
  janction-render turntable model.glb                    a 360-degree turntable MP4 in one command
  janction-render shots model.glb --transparent          four product shots (PNG) in one command
  janction-render balance                                free GPU time and credit left on this key
  janction-render connect                                let Claude Code, Codex, Grok Build ... call it over MCP
  janction-render init                                   tell the coding agents of this project how to render

Without installing: uvx janction-render try    All commands: janction-render --help
Docs for agents: https://render.janction.jp/llms.txt
"""


def _utf8_out() -> bool:
    enc = (getattr(sys.stdout, "encoding", None) or "").lower().replace("-", "").replace("_", "")
    return enc in ("utf8", "utf8sig")


def _j(obj: Any) -> str:
    # 12/6（MCP・CLI・ブラウザの確かめ）: Windows で AI やスクリプトがパイプで受けると標準出力は cp932 になり、UTF-8 で読む AI には
    # 日本語のパスや summary_ja が化けた。出力先が UTF-8 でないときだけ、JSON の ASCII 以外を \u で書く（どの読み手でも同じ文字に戻る）。
    # 端末（Windows の端末も UTF-8）と UTF-8 のパイプは今までどおり読める字で出す
    return json.dumps(obj, ensure_ascii=not _utf8_out(), indent=2)


def _failed(j: dict[str, Any], keys: tuple[str, ...] = ("job_id", "status", "error", "log_tail")) -> str:
    """描けなかった仕事の表示（11/28）。前は job_id・status・warnings だけで、受付が返す失敗の理由と直し方（failure）を出していなかった
    （preview の失敗が "failed" の 1 語になり、理由は status を打ち直さないと見えなかった）。理由と直し方を標準エラーに 2 行、
    JSON に failure を入れる。"""
    f = j.get("failure") if isinstance(j.get("failure"), dict) else {}
    if f:
        print(f"failed: {f.get('reason') or f.get('code') or j.get('status')}", file=sys.stderr)
        if f.get("recommended_action"):
            print(f"what to do: {f['recommended_action']}", file=sys.stderr)
    out = {k: j.get(k) for k in keys if j.get(k) not in (None, "", [])}
    if f:
        out["failure"] = {k: f[k] for k in ("code", "reason", "recommended_action", "retryable", "charged_yen", "error_class") if k in f}
    return _j(out)


def _size(s: str) -> tuple[int, int]:
    try:
        w, h = s.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("size must look like 1920x1080")


def _region(s: str) -> Any:
    if s.strip().lower() == "auto":
        return "auto"       # 11/17 受付の旗 JR_REGION_AUTO: --changed-since の試し描きが決めた四角
    try:
        box = [int(v) for v in s.replace(" ", "").split(",")]
    except ValueError:
        box = []
    if len(box) != 4 or box[0] >= box[2] or box[1] >= box[3] or min(box) < 0:
        raise argparse.ArgumentTypeError("region must look like 200,100,440,260 (x0,y0,x1,y1 with x0<x1 and y0<y1) or auto")
    return box


def _frames(s: str) -> tuple[int, int]:
    try:
        if "-" in s:
            a, b = s.split("-", 1)
            return int(a), int(b)
        return int(s), int(s)
    except ValueError:
        raise argparse.ArgumentTypeError("frames must look like 1-240 or 12")


def _say_err(msg: str) -> None:
    """受け取りの進み具合（10/14: 5 GB の受け取りが 4 分黙っていた）。標準出力は結果の JSON だけにしておく。"""
    print(msg, file=sys.stderr)


def _progress(j: dict[str, Any]) -> None:
    p = j["progress"]
    print(f"  {j['status']}: {p['frames_done']}/{p['frames_total']} frames"
          + (f", {p['queue_ahead']} chunks ahead" if p["queue_ahead"] else ""), file=sys.stderr)


def _upload_progress(done: int, total: int) -> None:
    """One compact, human-readable line per completed upload part."""
    pct = 100 if not total else min(100, int(done * 100 / total))
    print(f"  upload: {pct:3d}% ({done / 1048576:.1f}/{total / 1048576:.1f} MiB)"
          + ("; safe to rerun the same command if interrupted" if done == 0 and total > 100 * 1024 * 1024 else ""),
          file=sys.stderr)


def _asset_root_arg(s: argparse.ArgumentParser) -> None:
    """11/9 夜: .blend のフォルダの外のリンクした .blend とその中の素材を送ってよいフォルダ（何度でも）。既定は .blend のフォルダの
    中だけ（アドオンの Asset folders と同じ安全側。ネットワークの共有は、その共有の中のフォルダを書いたときだけ）。"""
    s.add_argument("--asset-root", action="append", default=None, metavar="FOLDER",
                   help="also send linked .blend libraries (and the files they use) from this folder outside the .blend's "
                        "folder; repeat for more folders. A network share is used only when a folder on it is named here")


def _roots_kw(args: argparse.Namespace) -> dict[str, Any]:
    """--asset-root を書いたときだけ upload に渡す（書かなければ今までと同じ呼び方。既定は .blend のフォルダの中だけ）。
    11/16: --asset（スクリプトが読む素材。スキャンの .spz・.ply も）を書いたときは assets も渡す。"""
    roots = getattr(args, "asset_root", None)
    out: dict[str, Any] = {"asset_roots": list(roots)} if roots else {}
    assets = [a for a in (getattr(args, "asset", None) or []) if not _is_remote_asset(a)]
    if assets:
        out["assets"] = assets
    return out


def _is_remote_asset(a: Any) -> bool:
    """受付が取りに行く素材（Poly Haven の id か https のリンク）。手元のファイルではないので upload には渡さない。"""
    s = str(a).strip().lower()
    return s.startswith(("polyhaven:", "https://"))


def _fetch_remote_assets(c: Client, args: argparse.Namespace, scene_id: str) -> None:
    """11/30: --asset に書いた polyhaven:<id> と https のリンクを受付に取らせてシーンに足す（手元の MCP の assets と同じ）。
    それまでは手元の型の検査が「拡張子の無いファイル」として断り、CLI から Poly Haven の素材を使う道が無かった。"""
    remote = [str(a).strip() for a in (getattr(args, "asset", None) or []) if _is_remote_asset(a)]
    if not remote:
        return
    up = c.fetch_asset_urls(scene_id, remote)
    print(f"assets fetched by the service: {len(up.get('added') or [])} file(s) for {', '.join(remote)}", file=sys.stderr)


def _asset_arg(s: argparse.ArgumentParser) -> None:
    s.add_argument("--asset", action="append", default=None, metavar="FILE",
                   help="a file the scene script reads (a model, texture, or a scan .spz/.ply for jr_assets.import_splat), "
                        "sent with the scene; repeat for more files. Files must be in the script's folder or below. "
                        "Also polyhaven:<id> (a CC0 model, texture or HDRI from Poly Haven) or an https link: the service "
                        "fetches those, nothing is read from this computer")


def _scene(c: Client, args: argparse.Namespace) -> str:
    sid = _scene_upload(c, args)
    _fetch_remote_assets(c, args, sid)
    return sid


def _scene_upload(c: Client, args: argparse.Namespace) -> str:
    if getattr(args, "scene_id", None):
        return args.scene_id
    if not args.scene:
        raise SystemExit("give a scene file (.blend or .py) or --scene-id")
    if links.is_link(args.scene):
        # https のリンク（GitHub・Hugging Face のファイルのページのリンクは生のファイルに直す。10/10）。受付が取りに行く
        url = links.scene_link(args.scene)
        if not url:
            raise SystemExit("the link must be https, end in " + " / ".join(links.SCENE_EXTS)
                             + ", and have no spaces, quotes or any of " + " ".join(sorted(links.SHELL_CHARS)))
        up = c.upload_url(url)
        print(f"fetched {url} -> scene_id {up['scene_id']}", file=sys.stderr)
        return up["scene_id"]
    up = c.upload(args.scene, progress=_upload_progress, **_roots_kw(args))
    args._upload = up
    if up.get("reused_existing"):
        print(f"same file already uploaded; reused scene_id {up['scene_id']} (no bytes sent)", file=sys.stderr)
    else:
        stored = up.get("stored_name") or up.get("name")
        renamed = f" (stored as {stored})" if stored and stored != up.get("original_name") else ""
        print(f"upload complete: {up.get('original_name') or stored}{renamed} -> scene_id {up['scene_id']}", file=sys.stderr)
    return up["scene_id"]


def cmd_upload(c: Client, args: argparse.Namespace) -> int:
    """手元のファイルを、AI アプリ（リモートの MCP、この PC とは別の鍵）が使える形で送る（10/21、docs/90 FR-03）。
    Claude Code・Gemini CLI・Codex のように PC でコマンドを打てる AI は、これを打って出たリンクを scene_url に渡す。"""
    path = Path(args.file)
    if not path.is_file():
        raise FileNotFoundError(f"no such file: {path}")
    if args.keep:
        up = c.upload(path, progress=_upload_progress, **_roots_kw(args))
        print(_j({"scene_id": up["scene_id"], "key": "this machine's key",
                  "next": "use this scene_id with this CLI or the local MCP server (janction-render-mcp); AI apps connected "
                          "through OAuth use another key, so run `janction-render upload <file>` without --keep for them"}))
        return 0
    if path.suffix.lower() == ".blend":
        found, _missing = trace_blend_assets(path)
        if found:
            # 鍵なしのリンクは .blend だけを運ぶ。外の画像は付かないので、詰めてから送るか、この PC の鍵で送る（--keep）
            print(f"note: this .blend uses {len(found)} external file(s) (textures) that the link does not carry; pack them "
                  "in Blender (File > External Data > Pack Resources) and save, or use --keep", file=sys.stderr)
    try:
        out = c.send_for_ai(path, progress=_upload_progress, upload_url=args.link or "")
    except ClientError as exc:
        if not args.link and (exc.status == 429 or exc.error in ("rate_limited", "upload_quota")):
            # 鍵なしの送信は回線ごとの上限がある（1 時間の回数・1 日の量）。自分の鍵で送れば当たらない（10/22）
            print("note: uploads without a key are limited per network. To keep going now, send with this machine's key: "
                  f"`janction-render upload --keep {path.name}` (no network limit; the scene_id works with this CLI and the "
                  "local MCP server), or ask your AI app for an upload link and pass it with --link", file=sys.stderr)
        raise
    if out.get("scene_id"):
        print("upload complete: the file is now a scene of your AI app's connection", file=sys.stderr)
        print(_j({"scene_id": out["scene_id"], "reused": bool(out.get("reused")),
                  "next": "tell your AI app that the upload finished (it reads the scene_id with upload_status)"}))
        return 0
    url = out.get("url") or ""
    print(f"upload complete. Give this link to your AI app: {url}", file=sys.stderr)
    # 分けて送り終えた返事は期限を drop の中に持つ（/v1/drops は上の段）。10/21 本番の試しで null と出ていた
    expires = out.get("expires_at_iso") or (out.get("drop") or {}).get("expires_at_iso")
    print(_j({"scene_url": url, "expires_at_iso": expires,
              "next": "pass scene_url to scene_info / render_preview / render_final of JANCTION Render; the link works for "
                      "12 hours and the file becomes a scene of the connection that uses it first"}))
    return 0


def cmd_verify_package(c: Any, args: argparse.Namespace) -> int:
    """手元に落とした仕上げのフォルダを package.json（受付の旗 JR_DELIVERY_PACKAGE の納品の目録）と照らす（11/13、v2 QAD-08）。
    受付には何も送らない。欠け・中身違い・目録に無い納品物があれば 1 で終わる。"""
    from . import package_check as package     # 11/24: 公開版には server/ が無い（照らす部分だけを分けた）
    folder = Path(args.folder)
    if not (folder / package.NAME).is_file():
        print(_j({"ok": False, "error": f"no {package.NAME} in {folder}"}))
        return 1
    out = package.verify(folder)
    print(_j(out))
    return 0 if out["ok"] else 1


def cmd_bake(c: Client, args: argparse.Namespace) -> int:
    """.blend のシミュレーションを受付の側で焼き、焼いたシーンの scene_id を出す（11/12、受付の旗 JR_FARM_BAKE）。
    焼くのは描かない作業（GPU を付けない）。出た baked_scene_id で render --scene-id を打てば、焼いたシミュレーションで描ける。"""
    sid = _scene(c, args)
    j = c.submit(sid, kind="task", task="bake_simulations")
    print(f"job {j['job_id']} queued (bakes the simulations, no render)", file=sys.stderr)
    j = c.wait(j["job_id"], timeout=args.timeout, on_progress=_progress)
    out = {"job_id": j.get("job_id"), "status": j.get("status"), "scene_id": sid}
    if j.get("status") != "done":
        out.update({k: j.get(k) for k in ("error", "log_tail") if j.get(k)})
        print(_j(out))
        return 1
    folder = Path(args.out) if args.out else Path("render_out") / safe_name(j["job_id"])
    paths = c.download(j["job_id"], folder, only=["verification.json", "scene.blend"])
    ver = {}
    for p in paths:
        if p.name == "verification.json":
            try:
                ver = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                ver = {}
    out.update({k: ver.get(k) for k in ("baked_scene_id", "baked", "not_baked", "bake_errors", "next") if ver.get(k) is not None})
    out["files"] = [str(p) for p in paths]
    if ver.get("baked_scene_id"):
        print(f"baked: render it with  janction-render render --scene-id {ver['baked_scene_id']} ...", file=sys.stderr)
    print(_j(out))
    return 0 if ver.get("baked_scene_id") else 1


def cmd_inspect(c: Client, args: argparse.Namespace) -> int:
    sid = _scene(c, args)
    j = c.submit(sid, kind="info")
    if j["status"] != "done":
        print(f"job {j['job_id']} queued (reads the scene, no render)", file=sys.stderr)
        j = c.wait(j["job_id"], timeout=args.timeout, on_progress=_progress)
    if j["status"] != "done":
        print(_failed(j))
        return 1
    info = dict(j.get("info") or {})
    info["scene_id"] = sid
    if j.get("warnings"):
        info["blender_warnings"] = j["warnings"]
    # Upload success is not render readiness.  Use the same preflight model as
    # the browser and HTTP API so missing assets and setting differences cannot
    # be mistaken for a ready scene.
    try:
        readiness = c.preflight(sid, strict=True)
        info["render_readiness"] = readiness
        status = readiness.get("status", "warning")
        print(f"render readiness: {status}", file=sys.stderr)
        for check in readiness.get("checks") or []:
            if check.get("level") in ("blocked", "warning"):
                print(f"  {check.get('level')}: {check.get('message')}", file=sys.stderr)
                if check.get("action"):
                    print(f"    fix: {check['action']}", file=sys.stderr)
    except ClientError as exc:
        # Backward compatibility with an older/self-hosted server: inspection
        # still succeeds, but it must not claim that readiness passed.
        info["render_readiness"] = {"status": "unknown", "charged": False,
                                    "note": f"preflight unavailable: {exc.error}"}
    print(_j(info))
    return 0


def _frame_range(text: str) -> "tuple[int, int] | None":
    m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", text or "")
    return (int(m.group(1)), int(m.group(2))) if m and int(m.group(2)) >= int(m.group(1)) else None


def _scene_frame_range(c: Client, sid: str, args: argparse.Namespace) -> tuple[int, int]:
    """シーンのコマの範囲（読み取りの仕事。GPU なし・無料）。--draft-video で --frames を渡さなかったとき（11/13）。"""
    print("reading the scene's frame range first (no GPU time, nothing charged)", file=sys.stderr)
    j = c.submit(sid, kind="info")
    if j.get("status") != "done":
        j = c.wait(j["job_id"], timeout=min(float(getattr(args, "timeout", 300) or 300), 600.0), on_progress=_progress)
    if j.get("status") != "done":
        raise SystemExit(f"could not read the scene ({j.get('error') or j.get('status')}); pass --frames START-END")
    info = j.get("info") or {}
    return int(info.get("frame_start") or 1), int(info.get("frame_end") or 1)


def _splat_options(args: argparse.Namespace) -> dict[str, Any]:
    """11/16 スキャン（.spz・3DGS の .ply）の指定（受付の旗 JR_SPLAT_SUBJECT・JR_SPLAT_REDUCE）。付けたときだけ送る。"""
    out: dict[str, Any] = {}
    if getattr(args, "subject_only", False):
        out["subject_only"] = True
    if getattr(args, "reduce_points", False):
        out["reduce_points"] = True
    return out


PRESET_CHOICES = ("product", "turntable", "animation", "scan", "room")
ROOM_CHOICES = ("bedroom", "living", "office")   # 受付の server/room.STYLES と同じ（12/16 旗 JR_ROOM_PRESET）
CAMERA_MOVE_CHOICES = ("arc", "push_in", "pull_back", "rise")


def _move_preset_options(args: argparse.Namespace) -> dict[str, Any]:
    """11/16 カメラの動き（受付の旗 JR_CAMERA_MOVE）と用途のプリセット（scan は旗 JR_SCAN_PRESET）。付けたときだけ送る。"""
    out: dict[str, Any] = {}
    if getattr(args, "preset", None):
        out["preset"] = args.preset
    if getattr(args, "room", None):
        # 12/16 部屋に置いて 3 方向（受付の旗 JR_ROOM_PRESET）: 部屋の種類は preset room と一緒に送る
        if out.get("preset") != "room":
            raise SystemExit("--room goes with --preset room (the model is placed in that room and drawn from three views)")
        out["room"] = args.room
    if getattr(args, "camera_move", None):
        out["camera_move"] = args.camera_move
        if getattr(args, "camera_angle", None) is not None:
            out["camera_angle"] = float(args.camera_angle)
    elif getattr(args, "camera_angle", None) is not None:
        raise SystemExit("--camera-angle goes with --camera-move (the center of the move, in the degrees of a --full-turn sheet)")
    return out


def _move_preset_args(s: argparse.ArgumentParser) -> None:
    s.add_argument("--preset", choices=PRESET_CHOICES, default=None,
                   help="purpose preset: product (4 studio shots), turntable (360 video), animation (the scene's frames), "
                        "scan (a phone scan to a video: subject only, full-turn preview, an arc for the final), "
                        "room (the model placed in a furnished room, three views on frames 1-3; choose the room with --room)")
    s.add_argument("--room", choices=ROOM_CHOICES, default=None,
                   help="with --preset room: the room the model is placed in (default bedroom); the service places its own "
                        "camera, so leave out --camera-move and --camera")
    s.add_argument("--camera-move", choices=CAMERA_MOVE_CHOICES, default=None,
                   help="a camera move made by the service instead of a full turn: arc (80 degrees around the subject), "
                        "push_in, pull_back or rise (48 frames; with --frames the move ends on the last frame given, so --frames 1-24 is a "
                        "whole 24-frame move)")
    s.add_argument("--camera-angle", type=float, default=None,
                   help="with --camera-move: the center of the move in degrees (0 = front; the labels of a --full-turn sheet)")


LOCK_CHOICES = ("camera", "lights", "geometry", "materials", "text", "color", "world")   # 受付の jobs.SCENE_LOCK_CATEGORIES と同じ


def _lock_list(s: str) -> list[str]:
    items = [x.strip().lower() for x in s.split(",") if x.strip()]
    bad = [x for x in items if x not in LOCK_CHOICES]
    if not items or bad:
        raise argparse.ArgumentTypeError("lock must be a comma list of: " + ", ".join(LOCK_CHOICES))
    return list(dict.fromkeys(items))


# 12/16 1 月の束の MCP の引数（texts・team_preset・cameras_from・blend_package・reproduce）の CLI の入口（docs/148 の R4）。
# 受付の旗（JR_TEXT_VARS・JR_TEAM_PRESETS・JR_CAMERA_VIEWS・JR_BLEND_PACKAGE・JR_REPRO_PACKAGE）が OFF の受付は読まない・断る。
# 値は受付の schemas.FLAGGED_RENDER_FIELDS と同じ（tests/test_cli_train_args_1216.py で突き合わせる）
TEXTS_MAX = 16


def _texts_json(s: str) -> dict[str, str]:
    try:
        v = json.loads(s)
    except ValueError:
        v = None
    if (not isinstance(v, dict) or not v or len(v) > TEXTS_MAX
            or not all(isinstance(k, str) and isinstance(x, str) and len(x) <= 500 for k, x in v.items())):
        raise argparse.ArgumentTypeError("texts must be JSON like '{\"Title\": \"Hello\"}' (text object name -> new text, "
                                         f"up to {TEXTS_MAX}, each up to 500 characters)")
    return v


def _team_preset_name(s: str) -> str:
    s = s.strip()
    if not s or len(s) > 40:
        raise argparse.ArgumentTypeError("team-preset is a preset name of your workspace (1-40 characters)")
    return s


def _job_id(s: str) -> str:
    s = s.strip()
    if not s.startswith("j_"):
        raise argparse.ArgumentTypeError("give the job_id of an earlier render (j_...)")
    return s


EXCHANGE_FORMATS = ("usd", "fbx", "abc", "glb")


def _exchange_list(s: str) -> list[str]:
    got = [x.strip().lower() for x in s.split(",") if x.strip()]
    if not got or any(x not in EXCHANGE_FORMATS for x in got):
        raise argparse.ArgumentTypeError("give one or more of " + ", ".join(EXCHANGE_FORMATS) + ", e.g. usd,fbx")
    return [f for f in EXCHANGE_FORMATS if f in got]


TEXTS_HELP = ("text object name -> new text for this render only, e.g. '{\"Title\": \"Hello\"}' (up to 16); the result says "
              "which glyphs the font lacks and which text runs out of its box")
TEAM_PRESET_HELP = "a team preset of your workspace: fills the options you leave out and keeps the preset's fixed ones"


def _train_args(s: argparse.ArgumentParser, final: bool) -> None:
    s.add_argument("--texts", type=_texts_json, default=None, metavar="JSON", help=TEXTS_HELP)
    s.add_argument("--team-preset", type=_team_preset_name, default=None, metavar="NAME", help=TEAM_PRESET_HELP)
    s.add_argument("--cameras-from", type=_job_id, default=None, metavar="JOB_ID",
                   help="an earlier render with cameras: set each camera as recorded there before rendering (without --frames, the "
                        "same frame)")
    s.add_argument("--blend-package", action="store_true",
                   help="also return the scene as it was rendered as scene_package.blend (opens in Blender, images packed in)")
    if not final:
        return
    s.add_argument("--exchange", type=_exchange_list, default=None, metavar="FORMATS",
                   help="with --output blend: also write the scene for other 3D apps, e.g. usd,fbx,abc,glb (textures and animation "
                        "included where the format has them); each file is read back and compared (exchange_report.json)")
    s.add_argument("--reproduce", type=_job_id, default=None, metavar="JOB_ID",
                   help="render an earlier finished render again with the same scene, settings, Blender and noise seed, then "
                        "compare every frame with it")
    s.add_argument("--reproduce-tolerance-db", type=float, default=None, metavar="DB",
                   help="with --reproduce: the lowest PSNR that still counts as the same picture (20-80, default 40)")


def _train_options(args: argparse.Namespace) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in ("texts", "team_preset", "cameras_from", "reproduce"):
        if getattr(args, k, None):
            out[k] = getattr(args, k)
    if getattr(args, "blend_package", False):
        out["blend_package"] = True
    if getattr(args, "exchange", None):
        if (getattr(args, "output", None) or "") != "blend":
            raise SystemExit("--exchange goes with --output blend (the scene is saved, nothing is rendered)")
        out["exchange"] = args.exchange
    tol = getattr(args, "reproduce_tolerance_db", None)
    if tol is not None:
        if not getattr(args, "reproduce", None):
            raise SystemExit("--reproduce-tolerance-db goes with --reproduce")
        if not 20 <= tol <= 80:
            raise SystemExit("--reproduce-tolerance-db must be between 20 and 80")
        out["reproduce_tolerance_db"] = tol
    return out


def _say_not_offered(j: dict[str, Any], args: argparse.Namespace) -> None:
    """12/24 受付がまだ出していない頼みは黙って読まれない。付いてこないことを、待つ前に言う。"""
    if getattr(args, "exchange", None) and not ((j.get("params") or {}).get("task_params") or {}).get("exchange"):
        print("note: this server does not write USD, FBX, Alembic or glTF files yet; only scene.blend comes back", file=sys.stderr)
    if getattr(args, "blend_package", False) and "blend_package" not in j:
        print("note: this server does not return scene_package.blend yet; the render itself is not affected", file=sys.stderr)


def _colors_json(s: str) -> dict[str, Any]:
    try:
        v = json.loads(s)
    except ValueError:
        v = None
    if not isinstance(v, dict) or not v:
        raise argparse.ArgumentTypeError("colors must be JSON like '{\"Bottle\": \"#cc2233\"}' or "
                                         "'{\"Bottle\": {\"Label\": \"#cc2233\"}}' (one material only)")
    return v


# 12/15 MCP の render_final・render_preview・render_estimate にあって CLI に無かった入口（本番では全員に開いている）。
# 値は受付の schemas と同じ（tests/test_cli_mcp_args_1215.py で突き合わせる）
PASS_CHOICES = ("depth", "mist", "normal", "diffuse", "glossy", "emission", "ao", "shadow_catcher", "crypto_object",
                "crypto_material")
COLOR_SPEC_KEYS = ("view_transform", "look", "display_device", "working_space", "file_colorspace", "ocio_config", "exposure",
                   "gamma", "film_transparent", "encoding")
VARIANT_KEYS = ("label", "environment", "environment_strength", "camera", "colors")


def _passes_list(s: str) -> list[str]:
    items = [x.strip().lower() for x in s.split(",") if x.strip()]
    bad = [x for x in items if x not in PASS_CHOICES]
    if not items or bad:
        raise argparse.ArgumentTypeError("passes must be a comma list of: " + ", ".join(PASS_CHOICES))
    return list(dict.fromkeys(items))


def _color_spec_json(s: str) -> dict[str, Any]:
    try:
        v = json.loads(s)
    except ValueError:
        v = None
    if not isinstance(v, dict) or not v or any(k not in COLOR_SPEC_KEYS for k in v):
        raise argparse.ArgumentTypeError("color-spec must be JSON like '{\"view_transform\": \"AgX\", \"look\": \"None\"}' "
                                         "with keys from: " + ", ".join(COLOR_SPEC_KEYS))
    return v


def _variations_json(s: str) -> list[dict[str, Any]]:
    try:
        v = json.loads(s)
    except ValueError:
        v = None
    if (not isinstance(v, list) or not 2 <= len(v) <= 8 or not all(isinstance(x, dict) for x in v)
            or any(k not in VARIANT_KEYS for x in v for k in x)):
        raise argparse.ArgumentTypeError("variations must be a JSON list of 2-8 variants like "
                                         "'[{\"environment\": \"studio\"}, {\"environment\": \"sunset\", \"label\": \"warm\"}]' "
                                         "with keys from: " + ", ".join(VARIANT_KEYS))
    return v


AUTO_SAMPLES_HELP = ("Cycles: pick the samples automatically (--samples is then the maximum); a small test render of one "
                     "frame runs first, billed like a preview")
VARIATIONS_HELP = ("2-8 variants of one frame side by side, each on its own GPU, in one labelled sheet, e.g. "
                   "'[{\"environment\": \"studio\"}, {\"environment\": \"sunset\"}]' (keys: " + ", ".join(VARIANT_KEYS) + "); "
                   "the result lists each variant's render options")


PRIORITY_HELP = ("render ahead of other paid finals on a GPU it does not share, at a higher price per GPU-second "
                 "(the estimate shows it); free credit is not used")


def _scene_args(s: argparse.ArgumentParser, final: bool) -> None:
    """11/25 受付の旗 JR_SCENE_SELECT・JR_SCENE_LOCK（試し描きと仕上げ）と、仕上げの JR_COLOR_SLOTS（colors）・JR_COMPARE_REGIONS
    （compare_to と compare_allow）・JR_FILE_OUTPUTS の入口（MCP にはあった）。付けたときだけ送る。"""
    _train_args(s, final)
    s.add_argument("--scene-name", default=None, metavar="NAME",
                   help="a .blend with several scenes: render this scene ('inspect' lists them)")
    s.add_argument("--lock", type=_lock_list, default=None, metavar="ITEMS",
                   help="with --lock-base: refuse the render (nothing charged) if these differ from that render's scene: "
                        "comma list of " + ", ".join(LOCK_CHOICES))
    s.add_argument("--lock-base", default=None, metavar="JOB_ID", help="with --lock: the earlier render the user approved")
    # 12/4 受付の旗 JR_GLTF_VARIANTS（MCP の gltf_variant と同じ）。付けたときだけ送る
    s.add_argument("--gltf-variant", default=None, metavar="NAME",
                   help="a .glb / .gltf with material variants (KHR_materials_variants): render this colourway; the upload "
                        "lists the names as gltf_variants")
    # 12/15 受付の旗 JR_CUSTOM_OCIO（MCP の ocio_config と同じ）。設定と LUT は --asset でシーンのフォルダから送る
    s.add_argument("--ocio-config", default=None, metavar="NAME",
                   help="your own OCIO config sent with --asset (with its LUT files in the same folders), e.g. "
                        "ocio/config.ocio: render with its view transforms and looks")
    if not final:
        s.add_argument("--variations", type=_variations_json, default=None, metavar="JSON", help=VARIATIONS_HELP)
        return
    s.add_argument("--auto-samples", action="store_true", help=AUTO_SAMPLES_HELP)
    s.add_argument("--probe-frame", type=int, default=None, metavar="N",
                   help="with --auto-samples: the frame to test (default: the middle frame)")
    s.add_argument("--allow-missing", action="store_true",
                   help="render even though files the scene uses were not sent (missing images render pink or black); "
                        "without it such a render is refused before anything is queued or charged")
    s.add_argument("--passes", type=_passes_list, default=None, metavar="LIST",
                   help="Cycles: render passes for compositing, comma list of " + ", ".join(PASS_CHOICES) + ": each frame "
                        "becomes one multilayer OpenEXR (frame_NNNN.exr) with the denoised beauty and these passes")
    s.add_argument("--exr-depth", choices=("half", "float"), default=None,
                   help="with --output exr or --passes: 16-bit half (default) or 32-bit float per channel")
    s.add_argument("--exr-codec", choices=("ZIP", "PIZ", "DWAA"), default=None,
                   help="with --output exr or --passes: ZIP (default, lossless), PIZ (lossless, good for grainy renders) or "
                        "DWAA (lossy, small; not with --passes)")
    s.add_argument("--color-spec", type=_color_spec_json, default=None, metavar="JSON",
                   help="the colour settings the delivery must have, e.g. '{\"view_transform\": \"AgX\"}'; differences "
                        "fail the delivery check")
    s.add_argument("--colors", type=_colors_json, default=None, metavar="JSON",
                   help="object name -> colour for this render only, e.g. '{\"Bottle\": \"#cc2233\"}'; "
                        "'{\"Bottle\": {\"Label\": \"#cc2233\"}}' changes only the material 'Label' of Bottle")
    s.add_argument("--compare-to", default=None, metavar="JOB_ID",
                   help="an earlier final of this key: also return compare.mp4 / compare.png (before / after) and compare.json")
    s.add_argument("--compare-allow", type=_region, action="append", default=None, metavar="X0,Y0,X1,Y1",
                   help="with --compare-to: a box that was meant to change (repeat for up to 8); frames that changed visibly "
                        "outside the boxes are listed and marked in compare_outside.png")
    s.add_argument("--file-outputs", action="store_true",
                   help="also return what the compositor's File Output nodes write for each frame (PNG / OpenEXR; Blender 5.0, 5.2 and 5.3)")
    # 12/11 MCP の deliver・作業台の「縦の動画も」と同じ（受付の旗 JR_SOCIAL_EXPORT）。CLI だけ無かった
    s.add_argument("--deliver", action="append", choices=("vertical", "square", "x"), default=None, metavar="KIND",
                   help="also make a video for posting from the rendered frames, at no extra GPU time: vertical (1080x1920 for "
                        "Reels, Shorts and TikTok), square (1080x1080) or x (fits X); repeat for more. The subject stays whole: "
                        "cropped around it when it fits, otherwise the whole frame on a blurred fill")
    # 12/7 受付の旗 JR_FRAME_NAMES（MCP の frame_names と同じ）。付けたときだけ送る
    s.add_argument("--frame-names", default=None, metavar="PATTERN",
                   help="deliver the frames under these names and folders, like Blender's output path: "
                        "'Cut_012/BG/C012_BG_####' ('#' = the frame number's digits). Only the delivery is renamed")
    s.add_argument("--frame-names-start", type=int, default=None, metavar="N",
                   help="with --frame-names: the number of the first frame (e.g. 101); left out, the scene's numbers")


def _scene_options(args: argparse.Namespace) -> dict[str, Any]:
    out: dict[str, Any] = _train_options(args)
    if getattr(args, "scene_name", None):
        out["scene_name"] = args.scene_name
    lock, base = getattr(args, "lock", None), getattr(args, "lock_base", None)
    if bool(lock) != bool(base):
        raise SystemExit("--lock and --lock-base go together: what to keep, and the earlier render it must match")
    if lock:
        out.update(lock=lock, lock_base=base)
    if getattr(args, "colors", None):
        out["colors"] = args.colors
    if getattr(args, "variations", None):
        out["variations"] = args.variations               # 12/15 試し描きの見比べ（MCP の variations と同じ）
    if getattr(args, "probe_frame", None) is not None and not getattr(args, "auto_samples", False):
        raise SystemExit("--probe-frame goes with --auto-samples (the frame the automatic samples are measured on)")
    if getattr(args, "auto_samples", False):
        out["auto_samples"] = True
        if getattr(args, "probe_frame", None) is not None:
            out["probe_frame"] = args.probe_frame
    if getattr(args, "allow_missing", False):
        out["allow_missing"] = True
    if getattr(args, "passes", None):
        out["passes"] = args.passes
    for k in ("exr_depth", "exr_codec", "color_spec"):
        if getattr(args, k, None):
            out[k] = getattr(args, k)
    if getattr(args, "gltf_variant", None):
        out["gltf_variant"] = args.gltf_variant
    if getattr(args, "ocio_config", None):
        out["ocio_config"] = args.ocio_config
    allow = getattr(args, "compare_allow", None)
    if allow and not getattr(args, "compare_to", None):
        raise SystemExit("--compare-allow goes with --compare-to (the earlier final to compare with)")
    if any(b == "auto" for b in (allow or [])):
        raise SystemExit("--compare-allow takes boxes like 200,100,440,260 (not auto)")
    if getattr(args, "compare_to", None):
        out["compare_to"] = args.compare_to
    if allow:
        out["compare_allow"] = allow[:8]
    if getattr(args, "file_outputs", False):
        out["file_outputs"] = True
    if getattr(args, "deliver", None):
        out["deliver"] = list(dict.fromkeys(args.deliver))     # 12/11 SNS 向けの動画（縦・正方形・X）
    if getattr(args, "frame_names_start", None) is not None and not getattr(args, "frame_names", None):
        raise SystemExit("--frame-names-start goes with --frame-names (the name pattern, e.g. Cut_012/BG/C012_BG_####)")
    if getattr(args, "frame_names", None):
        out["frame_names"] = args.frame_names            # 12/7 連番の名前と置き場所（受付の旗 JR_FRAME_NAMES。OFF の受付は読まない）
        if getattr(args, "frame_names_start", None) is not None:
            out["frame_names_start"] = args.frame_names_start
    if getattr(args, "priority", False):
        out["priority"] = True               # 11/29 優先レーン（受付の旗 JR_PRIORITY。OFF の受付は読まない）
    return out


def _splat_args(s: argparse.ArgumentParser) -> None:
    s.add_argument("--subject-only", action="store_true",
                   help="a scan (.spz or 3DGS .ply): keep the scanned subject and what it stands on, remove the surroundings")
    s.add_argument("--reduce-points", action="store_true",
                   help="a scan over the point limit: render its most visible splats up to the limit (at most half are left "
                        "out; the file is not changed). Use the same value for the preview and the final")


def cmd_preview(c: Client, args: argparse.Namespace) -> int:
    if getattr(args, "full_turn", False) and getattr(args, "draft_video", False):
        raise SystemExit("--full-turn and --draft-video do not go together: one is a turn around the subject, the other the scene's animation")
    sid = _scene(c, args)
    w, h = args.size
    frames = parse_frames(args.frames, default=args.frame)
    extra: dict[str, Any] = {}
    what = f"frames {frames}"
    if getattr(args, "full_turn", False):
        # 11/13 一周を 1 枚で（受付の full_turn）: 回るカメラの 1 周を最大 24 コマ、角度の札つきで 1 枚に並べる
        frames, what = None, "the whole turn (up to 24 frames in one sheet)"
        extra.update(orbit=True, full_turn=True)
    elif getattr(args, "draft_video", False):
        # 11/13 下描き動画（受付の draft_video）: 範囲から最大 24 コマを小さく描き、並べた 1 枚と実際の長さで流れる draft.mp4
        rng = _frame_range(args.frames) or _scene_frame_range(c, sid, args)
        if rng[1] <= rng[0]:
            raise SystemExit("the scene has one frame; --draft-video is for an animation (pass --frames START-END)")
        frames, what = None, f"a draft video of frames {rng[0]}-{rng[1]}"
        extra.update(draft_video=True, frame_start=rng[0], frame_end=rng[1])
    extra.update(_splat_options(args))
    mp = _move_preset_options(args)
    if mp:
        # 11/16 カメラの動き・用途のプリセット: コマは受付が決める（--frames を渡したときだけそのコマ）
        extra.update(mp)
        if not args.frames and frames == [args.frame]:
            frames = None
        what = ", ".join(f"{k}={v}" for k, v in mp.items()) + (f", frames {frames}" if frames else "")
    if getattr(args, "cameras_from", None) and not args.frames and args.frame == 1:
        frames, what = None, f"the cameras of {args.cameras_from}"          # 12/24 コマを渡さなければ、前の仕事と同じコマ（受付が決める）
    if getattr(args, "changed_since", None):
        extra["changed_since"] = args.changed_since       # 11/17 受付の旗 JR_REGION_AUTO: 前の仕上げから変わった所の四角
    if getattr(args, "auto_fix", None):
        extra["auto_fix"] = args.auto_fix                 # 11/18 受付の旗 JR_AUTO_FIX: 点検の直しを当てて自分で描き直す（試し描きだけ）
    extra.update(_scene_options(args))                    # 11/25 シーンの選択・固定
    j = c.submit(sid, kind="preview", frames=frames, camera=args.camera, width=w, height=h,
                 samples=args.samples, engine=args.engine, max_yen=args.max_yen, **extra)
    _say_not_offered(j, args)
    print(f"job {j['job_id']} queued: {what} (estimate ~{j['estimate']['seconds']}s)", file=sys.stderr)
    j = c.wait(j["job_id"], timeout=args.timeout, on_progress=_progress)
    if j["status"] != "done":
        print(_failed(j, ("job_id", "status", "error", "log_tail", "warnings")))
        return 1
    out = Path(args.out) if args.out else Path("render_out") / safe_name(j["job_id"])
    paths = c.download(j["job_id"], out, on_progress=_say_err)
    afu = None
    if getattr(args, "auto_fix", None):
        from .mcp_common import auto_fix_followup
        afu = auto_fix_followup(j, lambda: c.job(j["job_id"]))
    print(_j({"job_id": j["job_id"], "scene_id": sid, "frames": frames, "files": [str(p) for p in paths],
              "warnings": j.get("warnings") or [], "gpu_seconds": j["gpu_seconds"], "device": j["device"],
              "expires_at": j["expires_at"], **({"changed_region": j["changed_region"]} if j.get("changed_region") else {}),
              **({"variations": j["variations"]} if j.get("variations") else {}),     # 12/15 見比べの各枠の設定
              **({"auto_fix": afu} if afu else {})}))
    _say_changed_region(j.get("changed_region"))
    _say_auto_fix(afu)
    _suggest_next(c, j["job_id"])
    return 0


def _say_auto_fix(af: Any) -> None:
    """11/18 --auto-fix の答え: 自分で出した次の試し描きと、それを取りに行く 1 行（標準エラー）。"""
    if not isinstance(af, dict):
        return
    if af.get("next_job"):
        print(f"auto-fix: the next preview {af['next_job']} applies {af.get('applied')} by itself; get it with: "
              f"janction-render download {af['next_job']}", file=sys.stderr)
    elif af.get("stopped"):
        print(f"auto-fix: stopped ({af['stopped']}); no final was started", file=sys.stderr)


def _say_changed_region(cr: Any) -> None:
    """11/17 --changed-since の答え: 変わった所の四角と、その四角だけ描き直す 1 行（標準エラー）。"""
    if not isinstance(cr, dict):
        return
    if cr.get("tell_user"):
        print(cr["tell_user"], file=sys.stderr)
    a = cr.get("render_final_args") or {}
    if a.get("region"):
        print("to render only that box: janction-render render --scene-id {sid} --frames {f} --size {w}x{h} --output png "
              "--region {r} --region-of {of}".format(sid=a.get("scene_id"), f=a.get("frame_start", 1), w=a.get("width"),
                                                      h=a.get("height"), r=",".join(str(v) for v in a["region"]),
                                                      of=a.get("region_of")), file=sys.stderr)


# 仕上げの既定（受付の既定と同じ）。--scene-settings のときは送らず、.blend の値を受付が埋める（11/9）
RENDER_DEFAULTS = {"size": (1920, 1080), "samples": 128, "fps": 24}


def _defaults(args: argparse.Namespace, scene: bool) -> dict[str, Any]:
    """渡されなかった --size / --samples / --fps の値。--scene-settings なら None（送らない）、ほかは今までの既定。"""
    out: dict[str, Any] = {}
    for k, d in RENDER_DEFAULTS.items():
        v = getattr(args, k, None)
        out[k] = v if v is not None else (None if scene else d)
    return out


def _with_scene_read(c: Client, sid: str, args: argparse.Namespace, call: Any) -> dict[str, Any]:
    """--scene-settings（11/9）: 受付がシーンをまだ読んでいないと断ったら（scene_not_read）、読んで（GPU なし・無料）からもう一度。"""
    try:
        return call()
    except ClientError as exc:
        if exc.error != "scene_not_read":
            raise
    print("reading the scene's own settings first (no GPU time, nothing charged)", file=sys.stderr)
    j = c.submit(sid, kind="info")
    if j["status"] != "done":
        j = c.wait(j["job_id"], timeout=min(float(getattr(args, "timeout", 600) or 600), 600.0), on_progress=_progress)
    if j["status"] != "done":
        raise SystemExit(f"could not read the scene ({j.get('error') or j['status']}); pass --size, --samples and --frames instead")
    return call()


def _say_scene_settings(reply: dict[str, Any]) -> None:
    """--scene-settings の結果を標準エラーに（シーンから取った値・サービスが変えたもの）。受付の旗が切なら、効かなかったと言う。"""
    ss = reply.get("scene_settings")
    if not isinstance(ss, dict):
        print("note: this server did not apply --scene-settings (not enabled there); the service defaults were used",
              file=sys.stderr)
        return
    print(ss.get("summary") or "rendering with the scene's own settings", file=sys.stderr)
    for o in ss.get("overrides") or []:
        if o.get("reason") in ("free_tier_cap", "size_limit", "sample_limit", "fps_limit"):
            print(f"  changed: {o.get('setting')} {o.get('scene')} -> {o.get('job')} ({o.get('reason')})", file=sys.stderr)


def _test_mode(args: argparse.Namespace) -> str:
    """--test（続いたコマ）・--test-spread（最初・真ん中・最後）・--test-frames N（続いたコマの数）。どれも無ければ ""。"""
    if getattr(args, "test_spread", False):
        return "spread"
    if getattr(args, "test", False) or getattr(args, "test_frames", None):
        return "contiguous"
    return ""


def _test_body(test: str, args: argparse.Namespace) -> dict[str, Any]:
    out: dict[str, Any] = {"test": test}
    if test == "contiguous" and getattr(args, "test_frames", None):
        out["test_frames"] = int(args.test_frames)
    return out


def _ask_yes(prompt: str) -> bool | None:
    """端末で y/N を聞く。聞けないときは None（呼び手が「--yes で」と言って描かずに終わる）。
    12/6 本番の試験: Windows で標準入力が NUL のとき isatty() は True なのに、読むと EOF で input() が落ちていた。
    問いは標準エラーへ（標準出力は JSON だけに保つ）。"""
    if not sys.stdin.isatty():
        return None
    sys.stderr.write(prompt)
    sys.stderr.flush()
    try:
        answer = sys.stdin.readline()
    except (EOFError, OSError):
        answer = ""
    if not answer:                     # EOF: 端末のふりをした空の入力
        sys.stderr.write("\n")
        return None
    return answer.strip().lower() in ("y", "yes")


def _say_test(ft: dict[str, Any]) -> None:
    """試しの結果を標準エラーに: 測った 1 コマの秒・検品・全体の値段（受付の final_test）。"""
    t = ft.get("timing") or {}
    qa = ft.get("qa") or {}
    full = ft.get("full_render") or {}
    est, cost, reuse = full.get("estimate") or {}, full.get("cost") or {}, full.get("test_reuse") or {}
    if t.get("per_frame_gpu_seconds") is not None:
        line = f"measured: {t['per_frame_gpu_seconds']:g} GPU seconds per frame over {t.get('frames_measured')} frames"
        if t.get("per_frame_render_seconds") is not None:
            line += f" ({t['per_frame_render_seconds']:g} s rendering, {t.get('load_seconds'):g} s loading in total)"
        print(line, file=sys.stderr)
    print(f"frame check: {qa.get('verdict') or 'not run'}" + (f" - {qa['summary']}" if qa.get("summary") else ""), file=sys.stderr)
    for r in (qa.get("reasons") or [])[:4]:
        print(f"  {r.get('level')}: {r.get('text')}", file=sys.stderr)
    for w in qa.get("warnings") or []:
        print(f"  warning: {w.get('text')}", file=sys.stderr)       # 試しで黒コマが出て別の GPU で描き直した（11/9）
    if ft.get("contact_sheet"):
        print(f"contact sheet: {ft['contact_sheet']} (janction-render download JOB --out DIR)", file=sys.stderr)
    if est:
        free = bool(cost.get("free") or cost.get("free_beta"))
        print(f"full range ({(ft.get('of') or {}).get('frames')} frames): {est.get('human') or '?'}, about "
              f"{round(float(est.get('seconds') or 0))} GPU seconds, "
              + ("free" if free else f"about {cost.get('estimated_yen')} JPY (up to {cost.get('reserved_yen')} JPY held)"),
              file=sys.stderr)
        if reuse:
            print(f"  the {reuse.get('frames_reused')} test frames are reused (not rendered or charged again); the price and the "
                  f"hold cover the other {reuse.get('frames_to_render')} frames", file=sys.stderr)
    elif full.get("error"):
        print(f"full range: could not estimate ({(full['error'] or {}).get('detail') or full['error']})", file=sys.stderr)


def _test_then_full(c: Client, sid: str, args: argparse.Namespace, params: dict[str, Any], test: str) -> Any:
    """--test（11/9、受付の旗 JR_FINAL_TEST）: 全体と同じ設定で試しのコマだけ描き（普通の仕上げと同じく使った GPU 秒を引く）、測った
    1 コマの秒・検品・全体の値段を見せてから、全体を描くか聞く（--yes なら聞かない）。返り値は全体の仕事か、終わりのコード。
    受付が試しを知らない（旗が OFF・古い受付）なら、試しも全体も入れずに 2 で終わる（test の欄が無視されて全部を描かないように、
    先に見積もり（無料）で確かめる）。"""
    tb = _test_body(test, args)
    probe = {k: v for k, v in params.items() if k not in ("idempotency_key", "notify_url")}
    est = _with_scene_read(c, sid, args, lambda: c.estimate(sid, kind="final", **probe, **tb))
    t_est = est.get("test")
    if not isinstance(t_est, dict):
        print("this server does not run final-path tests yet (--test needs JR_FINAL_TEST there); nothing was started",
              file=sys.stderr)
        return 2
    te, tc = t_est.get("estimate") or {}, t_est.get("cost") or {}
    print(f"test: {t_est.get('frame_count')} of {(t_est.get('of') or {}).get('frames')} frames "
          f"({', '.join(str(f) for f in (t_est.get('frames') or [])[:3])}{' ...' if len(t_est.get('frames') or []) > 3 else ''}) "
          f"with the settings of the full render, {te.get('human') or '?'}, "
          + ("free" if tc.get("free") or tc.get("free_beta") else f"about {tc.get('estimated_yen')} JPY"), file=sys.stderr)
    tparams = dict(params, **tb)
    if params.get("idempotency_key"):
        tparams["idempotency_key"] = f"{params['idempotency_key']}:test"
    tj = _with_scene_read(c, sid, args, lambda: c.submit(sid, kind="final", **tparams))
    print(f"test job {tj['job_id']} queued", file=sys.stderr)
    if getattr(args, "scene_settings", False):
        _say_scene_settings(tj)              # 12/23 シーンの値は試しの前に見せる（全体は同じ値。下の cmd_render では言わない）
    tj = c.wait(tj["job_id"], timeout=args.timeout, on_progress=_progress)
    ft = tj.get("final_test") or {}
    _say_test(ft)
    summary = {"test_job_id": tj["job_id"], "status": tj["status"], "final_test": {k: ft.get(k) for k in (
        "frames", "timing", "qa", "full_render", "contact_sheet") if ft.get(k) is not None}}
    if tj["status"] != "done" or not ft.get("confirm"):
        why = ((tj.get("failure") or {}).get("reason") or tj.get("error") or tj["status"]) if tj["status"] != "done" else \
            "the frame check failed"
        print(f"the test did not pass ({why}); the full range was not started. Fix the scene and run the test again",
              file=sys.stderr)
        print(_j(summary))
        return 1
    if not args.yes:
        ok = _ask_yes("render the full range now? [y/N] ")
        if ok is None:
            print("the full range was not started; run again with --yes to render it after the test", file=sys.stderr)
            print(_j(summary))
            return 2
        if not ok:
            print("the full range was not started", file=sys.stderr)
            print(_j(summary))
            return 1
    body = dict(ft["confirm"].get("body") or {})
    body.pop("kind", None)
    body.pop("scene_id", None)
    for k in ("max_yen", "idempotency_key"):
        if params.get(k) is not None:
            body[k] = params[k]
    j = c.submit(sid, kind="final", **body)
    print(f"full render: the {ft.get('frame_count')} test frames are reused (no GPU time, not charged again)", file=sys.stderr)
    return j


def cmd_render(c: Client, args: argparse.Namespace) -> int:
    if _test_mode(args) and (args.output or "") in ("blend", "web_glb"):
        print(f"--test is for rendered frames; --output {args.output} renders nothing", file=sys.stderr)
        return 2
    _train_options(args)                    # 12/24 組み合わせの断り（--exchange など）は、大きいシーンを送る前に
    sid = _scene(c, args)
    scene = bool(getattr(args, "scene_settings", False))
    mp = _move_preset_options(args)
    # 11/16 --preset は渡さなかった大きさ・サンプル数・fps をプリセットの既定に任せる（CLI の既定で上書きしない）
    d = _defaults(args, scene or bool(mp.get("preset")))
    w, h = d["size"] or (None, None)
    if args.frames is None and not scene and not mp and not getattr(args, "cameras_from", None):     # 12/24 cameras_from は前と同じコマ
        # --output blend は描かない（シーンを .blend で返すだけ）のでコマは要らない（10/15）
        # 11/16 カメラの動き・プリセットはコマを受付が決める（回るカメラのコマ数）なので、ここに来ない
        # 12/18 --output web_glb（GLB に光を焼き込んだ Web 用の GLB）もコマが要らない
        if (args.output or "") not in ("blend", "web_glb"):
            print("--frames is required (e.g. 1-240 or 12); only --output blend or web_glb works without it", file=sys.stderr)
            return 2
        args.frames = (1, 1)
    fs, fe = args.frames if args.frames is not None else (None, None)    # --scene-settings: 無ければシーンのコマ範囲
    params: dict[str, Any] = dict(frame_start=fs, frame_end=fe, width=w, height=h,
                                  samples=d["samples"], fps=d["fps"], output=args.output, camera=args.camera, engine=args.engine,
                                  transparent=args.transparent or None, notify_url=args.notify_url or None,
                                  max_yen=args.max_yen, idempotency_key=args.idempotency_key or None,
                                  upload_url=getattr(args, "upload_url", None) or None,
                                  estimate_id=getattr(args, "estimate_id", None) or None,
                                  split=getattr(args, "split", None),
                                  region=getattr(args, "region", None),
                                  region_of=getattr(args, "region_of", None) or None)
    if bool(params["region"]) != bool(params["region_of"]):
        print("--region and --region-of go together: the box to render again and the job_id of the earlier still",
              file=sys.stderr)
        return 2
    params.update(_splat_options(args))
    params.update(_scene_options(args))     # 11/25 シーンの選択・固定・材質の色・比べの範囲・File Output
    params.update(mp)
    if mp.get("preset") and (args.output or "auto") == "auto":
        params["output"] = None             # プリセットの形式（scan・turntable は MP4、product は PNG）
    if scene:
        params["settings"] = "scene"
    test = _test_mode(args)
    if test:
        # 11/9 --test / --test-spread（受付の旗 JR_FINAL_TEST）: 全体と同じ設定で数コマだけ描いて測り、全体の値段を見せてから聞く
        got = _test_then_full(c, sid, args, params, test)
        if isinstance(got, int):
            return got
        j = got
    else:
        # 11/9 夜: 古い読み取りのシーンは、受付が仕上げの前に読み直しを頼む（scene_not_read）。読んでからもう一度（本文は同じ）
        j = _with_scene_read(c, sid, args, lambda: c.submit(sid, kind="final", **params))
    if j.get("idempotent_replayed"):
        print(f"job {j['job_id']} was already submitted with this idempotency key (nothing new queued or charged)", file=sys.stderr)
    _say_not_offered(j, args)
    if scene and not test:
        # 12/23 --test の後の全体は、受付が試しで決めた値を 1 つずつ書いて送るので、同じ値なのに「依頼で上書きした」と出ていた
        _say_scene_settings(j)
    if scene or mp or fs is None:            # 11/16 カメラの動き・プリセットはコマを受付が決める（12/24 cameras_from も）
        fs, fe = j.get("frame_start"), j.get("frame_end")
    n = (fe - fs + 1) if isinstance(fs, int) and isinstance(fe, int) else "?"
    print(f"job {j['job_id']} queued: {n} frames in {j['progress']['chunks_total']} chunks, "
          f"estimate ~{(j.get('estimate') or {}).get('seconds', '?')}s", file=sys.stderr)
    if not args.wait:
        print(_j({"job_id": j["job_id"], "scene_id": sid, "estimate": j.get("estimate")}))
        return 0
    j = c.wait(j["job_id"], timeout=args.timeout, on_progress=_progress)
    if j["status"] != "done":
        print(_failed(j))
        return 1
    out = Path(args.out) if args.out else Path("render_out") / safe_name(j["job_id"])
    j = _wait_deliver(c, j)
    paths = c.download(j["job_id"], out, on_progress=_say_err)
    dr = _delivery_check(c, j)
    dl = j.get("deliver") if isinstance(j.get("deliver"), dict) else None
    print(_j({"job_id": j["job_id"], "scene_id": sid, "files": [str(p) for p in paths],
              "warnings": j.get("warnings") or [], "gpu_seconds": j["gpu_seconds"], "device": j["device"],
              "expires_at": j["expires_at"], **({"delivery_report": dr} if dr else {}),
              **({"deliver": dl} if dl else {}),
              # 12/15 --auto-samples・--passes・--color-spec の結果（受付が返したときだけ）
              **{k: j[k] for k in ("auto_samples", "passes", "color_check") if j.get(k)}}))
    if dl and dl.get("tell_user"):
        print(dl["tell_user"], file=sys.stderr)
    _suggest_next(c, j["job_id"])
    return 0


def _wait_deliver(c: Client, j: dict[str, Any], waits: int = 30, pause: float = 2.0) -> dict[str, Any]:
    """12/11 --deliver: 縦・正方形・X 向けの動画は描き終えた後にコマから作る。できるまで少し待ってから受け取る（待たないと取りこぼす）。
    12/15 夜: 描き終えた後に作っている間、受付は preparing を返す（waiting は描き終える前）。前は waiting だけを待ち、受付の
    後処理が混んでいると取りこぼした。前の版との比べ（--compare-to の compare.mp4 など）も同じく描き終えた後に作るので、
    どちらかを作っている間は読み直す。"""
    for _ in range(waits):
        if not still_making(j):           # SNS 向けの動画・比べ・納品の点検（client.MADE_AFTER_DONE）
            return j
        time.sleep(pause)
        j = c.job(j["job_id"])
    return j


_CLI_FLAGS = {"samples": "--samples", "engine": "--engine", "fps": "--fps", "output": "--output", "camera": "--camera"}


_PLAIN_ARG = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.,:/=+@-")


def _arg(v: Any) -> str | None:
    """見せるコマンドに入れる値（11/10 監査）。記号の無い値はそのまま、空白などは引用符で囲む。シェルが読む記号や引用符を
    含む値は None（その指定はコマンドに入れない）。"""
    s = str(v)
    if s and all(c in _PLAIN_ARG for c in s):
        return s
    if s and all(31 < ord(c) < 127 for c in s) and not any(c in links.SHELL_CHARS or c in "\"'%<>&" for c in s):
        return f'"{s}"'
    return None


def _command_for(args: dict[str, Any]) -> str:
    """render_final の引数 → そのまま打てる CLI の 1 行（preset は CLI の shots / turntable。どちらもファイルから描く）。"""
    sid = _arg(args.get("scene_id") or "SCENE_ID") or "SCENE_ID"
    pre = {"product": "shots", "turntable": "turntable"}.get(str(args.get("preset") or ""))
    if str(args.get("preset") or "") == "room":         # 12/16 部屋に置いて 3 方向（PNG 3 枚、コマと大きさは受付が決める）
        room = _arg(args["room"]) if args.get("room") else None
        return (f"janction-render render --scene-id {sid} --preset room" + (f" --room {room}" if room else "")
                + (f" --max-yen {_arg(args['max_yen'])}" if args.get("max_yen") not in (None, "") else "") + " --wait")
    if pre:
        env = _arg(args["environment"]) if args.get("environment") else None
        return f"janction-render {pre} YOUR_MODEL_FILE" + (f" --environment {env}" if env else "")
    fs, fe = args.get("frame_start"), args.get("frame_end")
    parts = ["janction-render render", f"--scene-id {sid}"]
    vals = {k: _arg(args[k]) for k in ("frame_start", "frame_end", "width", "height", "max_yen", *_CLI_FLAGS) if args.get(k) not in (None, "")}
    if fs is not None and vals.get("frame_start"):
        parts.append(f"--frames {vals['frame_start']}-{vals['frame_end']}" if fe not in (None, fs) and vals.get("frame_end")
                     else f"--frames {vals['frame_start']}")
    if vals.get("width") and vals.get("height"):
        parts.append(f"--size {vals['width']}x{vals['height']}")
    parts += [f"{flag} {vals[k].lower() if k == 'engine' else vals[k]}" for k, flag in _CLI_FLAGS.items() if vals.get(k)]
    if args.get("transparent"):
        parts.append("--transparent")
    if vals.get("max_yen"):
        parts.append(f"--max-yen {vals['max_yen']}")
    return " ".join(parts) + " --wait"


def _delivery_check(c: Client, j: dict[str, Any], waits: int = 10, pause: float = 2.0) -> dict[str, Any]:
    """11/12: 仕上げの納品の点検（delivery_report）を CLI でも出す。終わった直後は「点検中」なので、数秒待って読み直す
    （turntable で 5 コマ暗い「要確認」が CLI の結果に出ていなかった、j_94912534086044c2）。要確認・問題ありは標準エラーにも 1 行。"""
    import time
    dr = j.get("delivery_report") or {}
    for _ in range(waits):
        if dr.get("state") != "preparing":
            break
        time.sleep(pause)
        try:
            dr = c.job(j["job_id"]).get("delivery_report") or {}
        except ClientError:
            break
    if not dr:
        return {}
    keep = {k: dr[k] for k in ("state", "verdict", "summary", "summary_ja", "report_file", "sheet_file") if k in dr}
    if dr.get("verdict") in ("check", "problem"):
        print(dr.get("summary") or f"Delivery check: {dr.get('verdict')}", file=sys.stderr)
    return keep


def _suggest_next(c: Client, job_id: str) -> None:
    """終わった後の次のおすすめ（10/21、v2.1 RET-01C）。受付が treat と答えた鍵だけ。標準エラーに出す（標準出力の JSON は変えない）。
    コマンドを見せるだけで、自分では描かない。"""
    d = c.next_actions(job_id)
    n = (d or {}).get("next")
    if not n or d.get("arm") != "treat":
        return
    lines = ["next (suggested):"]
    for a in (n.get("primary"), n.get("secondary")):
        if not a:
            continue
        label = (a.get("label") or {}).get("en") or a.get("id")
        price = ((a.get("pricing") or {}).get("en") or "") if a.get("type") == "render" else ""
        if a.get("type") == "render":
            cmd = _command_for((a.get("render") or {}).get("args") or {})
        elif a.get("type") == "recipe":
            cmd = f"janction-render recipe {_arg(job_id) or 'JOB_ID'} --out recipe.json"
        elif a.get("type") == "upload":
            cmd = "janction-render preview my_scene.blend"
        else:
            cmd = ""
        lines.append(f"  {label}" + (f" ({'paid: ' if a.get('requires_confirmation') else ''}{price})" if price else ""))
        if cmd:
            lines.append(f"    {cmd}")
    print("\n".join(lines), file=sys.stderr)


def cmd_recipe(c: Client, args: argparse.Namespace) -> int:
    """次回用の設定を JSON で（--out でファイルに）。"""
    r = c.recipe(args.job)
    text = _j(r)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"saved to {args.out}; next time: {r.get('cli')}", file=sys.stderr)
    else:
        print(text)
    return 0


def cmd_status(c: Client, args: argparse.Namespace) -> int:
    print(_j(c.job(args.job)))
    return 0


FOLLOW_DONE = ("done", "failed", "canceled", "expired")


def follow_download(c: Client, job_id: str, out: Path, interval: float = 10.0, timeout: float = 0.0,
                    sleep: Any = time.sleep, say: Any = None,
                    name_opts: Optional[dict[str, Any]] = None) -> tuple[dict[str, Any], list[Path]]:
    """描いている間、描けたコマ（成果物に出たもの）から順に落とし続け、終わったら残り（動画・点検の報告）を全部落とす（11/12）。
    競合の同期アプリ（GarageFarm renderBeamer・Ranch RANCHSync など）に当たる。手元にあるファイルは落とし直さない（Client.download）。
    timeout が 0 より大きければ、その秒で待つのをやめる（そこまでに届いた分は手元に残る）。返す: (最後の仕事の状態, 手元のファイル)。"""
    say = say or (lambda _m: None)
    t0 = time.monotonic()
    have: set[str] = set()
    paths: list[Path] = []
    while True:
        j = c.job(job_id)
        names = [a["name"] for a in (j.get("artifacts") or [])]
        new = [n for n in names if n not in have]
        if new:
            got = c.download(job_id, out, only=new, **(name_opts or {}))     # 12/7 --frame-names など
            have.update(new)
            paths = sorted(set(paths) | set(got))
            say(f"{job_id}: {len(have)} file(s) here ({j.get('progress') or j.get('status')})")
        if j.get("status") in FOLLOW_DONE:
            return j, paths
        if timeout and time.monotonic() - t0 > timeout:
            say(f"{job_id}: stopped following after {int(timeout)} s; it is still {j.get('status')}")
            return j, paths
        sleep(max(2.0, float(interval)))


def _download_names(args: argparse.Namespace) -> dict[str, Any]:
    """12/7 download の --frame-names・--frame-names-start・--original-names（付けなければ仕事に付けた型のまま）。"""
    if getattr(args, "original_names", False):
        return {"frame_names": ""}
    if getattr(args, "frame_names_start", None) is not None and not getattr(args, "frame_names", None):
        raise SystemExit("--frame-names-start goes with --frame-names (the name pattern, e.g. Cut_012/BG/C012_BG_####)")
    if getattr(args, "frame_names", None):
        return {"frame_names": args.frame_names, "frame_names_start": getattr(args, "frame_names_start", None)}
    return {}


def cmd_download(c: Client, args: argparse.Namespace) -> int:
    if getattr(args, "follow", False):
        out = Path(args.out) if args.out else Path("render_out") / safe_name(args.job)
        j, paths = follow_download(c, args.job, out, interval=args.interval, timeout=args.wait, say=_say_err,
                                   name_opts=_download_names(args))
        print(_j({"job_id": args.job, "status": j["status"], "files": [str(p) for p in paths]}))
        return 0 if j["status"] == "done" else 1
    j = c.wait(args.job, timeout=args.wait, on_progress=_progress) if args.wait else c.job(args.job)
    out = Path(args.out) if args.out else Path("render_out") / safe_name(args.job)
    paths = c.download(args.job, out, on_progress=_say_err, **_download_names(args))
    print(_j({"job_id": args.job, "status": j["status"], "files": [str(p) for p in paths]}))
    return 0 if j["status"] == "done" else 1


def cmd_cancel(c: Client, args: argparse.Namespace) -> int:
    j = c.cancel(args.job)
    print(_j({"job_id": j["job_id"], "status": j["status"]}))
    return 0


def cmd_retry(c: Client, args: argparse.Namespace) -> int:
    """失敗・取り消しの仕上げの足りないコマだけを描き直す（11/9）。先に足りないコマと値段を見せ、聞いてから（--yes なら聞かずに）始める。
    標準出力は JSON だけ（人への言葉は標準エラー）。聞けない（端末でない）のに --yes が無ければ、描かずに 2 で終わる。"""
    try:
        plan = c.retry(args.job, max_yen=args.max_yen)
    except ClientError as exc:
        if exc.status == 404:
            print(f"error: no such job, or this server does not retry frames yet ({exc.detail or exc.error})", file=sys.stderr)
            return 2
        raise
    if not plan.get("dry_run"):
        # もうやり直した仕事がある（描いている・描き終えた）: その仕事が返る
        print(plan.get("note") or f"job {plan.get('job_id')} is already the retry", file=sys.stderr)
        print(_j({"job_id": plan.get("job_id"), "status": plan.get("status")}))
        return 0
    print(plan.get("tell_user") or plan.get("note") or "nothing to render again", file=sys.stderr)
    cost = plan.get("cost") or {}
    if plan.get("parts") == []:
        print(_j(plan))                  # 分けた仕上げで、失敗・取り消しの部分が無い
        return 1
    if args.max_yen is not None and cost.get("within_max_yen") is False:
        print(f"over budget: rendering the missing frames needs about {cost.get('needed_yen')} JPY, above --max-yen {args.max_yen}",
              file=sys.stderr)
        print(_j(plan))
        return 5
    if not args.yes:
        ok = _ask_yes("render the missing frames now? [y/N] ")
        if ok is None:
            print("nothing was started; run again with --yes to render the missing frames", file=sys.stderr)
            print(_j(plan))
            return 2
        if not ok:
            print("nothing was started", file=sys.stderr)
            return 1
    j = c.retry(args.job, confirm=True, max_yen=args.max_yen, idempotency_key=args.idempotency_key)
    if j.get("idempotent_replayed"):
        print(f"job {j['job_id']} was already started for this retry (nothing new queued or charged)", file=sys.stderr)
    else:
        print(f"job {j['job_id']} queued: only the missing frames are rendered; follow it with: janction-render status {j['job_id']}",
              file=sys.stderr)
    print(_j({"job_id": j["job_id"], "status": j.get("status"), "retry_of": j.get("retry_of") or plan.get("retry_of"),
              "estimate": j.get("estimate")}))
    return 0


def cmd_revoke_key(c: Client, args: argparse.Namespace) -> int:
    if not args.yes:
        print("this revokes your key and disconnects every app that uses it; run again with --yes", file=sys.stderr)
        return 2
    print(_j(c.revoke_key()))
    return 0


def cmd_connections(c: Client, args: argparse.Namespace) -> int:
    print(_j(c.connections()))
    return 0


def cmd_connect_code(c: Client, args: argparse.Namespace) -> int:
    """11/12: 別の AI アプリ・端末・ブラウザで同じアカウントを使うための 1 回きりのコード。コードは端末にだけ出す。"""
    v = c.connect_code()
    if args.json:
        print(_j(v))
        return 0
    print(v["code"])
    print(f"valid once, until {v.get('expires_at', '')} (10 minutes). In the other AI app, connect JANCTION Render and choose "
          f"\"I have a connect code\" on the connection page, or open {v.get('connect_page', '/connect/code')} in another browser. "
          "Do not paste the code into a chat or share it.", file=sys.stderr)
    return 0


def cmd_disconnect(c: Client, args: argparse.Namespace) -> int:
    print(_j(c.disconnect(args.id)))
    return 0


def cmd_comments(c: Client, args: argparse.Namespace) -> int:
    """12/21 コマのコメントとレビューのリンク（受付の旗 JR_FRAME_REVIEW）。標準出力は JSON（--link だけならリンクの URL も標準エラーに）。"""
    out: dict[str, Any] = {}
    if args.add is not None and not args.add.strip():
        print("error: --add needs the text of the note", file=sys.stderr)   # 12/21 評価: 空は黙って一覧だけ返していた
        return 2
    if (args.x is None) != (args.y is None):
        print("error: give both --x and --y (a place on the picture from 0 to 1), or neither", file=sys.stderr)
        return 2
    if args.add:
        f = int(args.frame or 0) or int(c.job(args.job).get("frame_start") or 1)
        out["added"] = c.add_comment(args.job, args.add, f, args.x, args.y).get("comment")
    if args.link:
        out["review_link"] = {k: v for k, v in c.review_link(args.job, int(args.hours), not args.fixed).items() if k != "ok"}
        print(f"review link (anyone with it can see the render and comment, until {out['review_link']['expires_at']}): "
              f"{out['review_link']['review_url']}", file=sys.stderr)
    out.update({k: v for k, v in c.comments(args.job).items() if k != "ok"})
    print(_j(out))
    return 0


def _shots(raw: list[str]) -> list[dict[str, str]]:
    """JOB_ID か JOB_ID=名前 の並び。"""
    out = []
    for s in raw:
        jid, _, name = s.partition("=")
        out.append({"job_id": jid.strip(), **({"name": name.strip()} if name.strip() else {})})
    return out


def _not_offered(exc: ClientError, what: str) -> bool:
    """受付の旗が開いていない鍵には道が無い（404 no such route）。番号の間違いと取り違えないように言い分ける。"""
    if exc.status != 404 or exc.detail != "no such route":
        return False
    print(f"error: this service does not offer {what} for your key yet", file=sys.stderr)
    return True


def cmd_timeline(c: Client, args: argparse.Namespace) -> int:
    """12/22 仕上げを編集ソフトのタイムライン（OpenTimelineIO）と連番の zip に（受付の旗 JR_TIMELINE_EXPORT）。標準出力は JSON。"""
    dest = Path(args.out or "timeline.zip")
    if dest.is_dir():
        dest = dest / "timeline.zip"
    if dest.exists() and not args.force:
        print(f"error: {dest} already exists; give another --out, or --force to replace it", file=sys.stderr)
        return 2
    try:
        man = c.timeline(_shots(args.jobs), dest, args.name or "", args.rate or "", args.handles)
    except ClientError as exc:
        if _not_offered(exc, "editing timelines"):
            return 1
        if isinstance(exc.extra, dict) and exc.extra.get("shots"):
            print(_j({"shots": exc.extra["shots"]}))      # どのショットの何コマ目が無いか
        raise
    print(_j({"file": str(dest.resolve()), "rate": man["rate"], "frames": len(man["files"]), "shots": man["shots"]}))
    print("unzip it and open timeline.otio in an editor that reads OpenTimelineIO; keep the shot folders next to it", file=sys.stderr)
    return 0


def cmd_continuity(c: Client, args: argparse.Namespace) -> int:
    """12/22 同じ商品のショットの組: 形・材質・文字が全部のショットで同じかを見る（受付の旗 JR_CONTINUITY）。標準出力は JSON。
    check は、足せないショットなら 1 で終わる。"""
    what = args.action
    words = [w for v in (getattr(args, "changes", None) or []) for w in v.replace(",", " ").split()]
    extra = {"overrides": words} if words else {}
    try:
        if what == "make":
            keep = [w for v in (args.keep or []) for w in v.replace(",", " ").split()]
            out = c.continuity(body={"name": args.name, "shots": _shots(args.jobs), **({"identity": keep} if keep else {})})
        elif what == "show":
            out = c.continuity(args.set)
        elif what == "check":
            out = c.continuity(args.set, "check", {"job_id": args.job, **extra})
        elif what == "add":
            out = c.continuity(args.set, "shots", {**_shots([args.job])[0], **extra})
        elif what == "remove":
            out = c.continuity_remove(args.set, args.job)
        elif what == "revert":
            out = c.continuity(args.set, "revert", {"revision": args.revision})
        else:
            out = c.continuity(args.set, "impact", {"job_id": args.job})
    except ClientError as exc:
        if _not_offered(exc, "continuity sets"):
            return 1
        more = {k: v for k, v in (exc.extra or {}).items() if k in ("reference", "conflicts", "differs", "new_look")}
        if more:
            print(_j(more))                               # どのショットがどの項目で違うか
        raise
    fits = out.get("ok") is not False
    print(_j(out if what == "check" else {k: v for k, v in out.items() if k != "ok"}))
    return 0 if fits else 1


def cmd_share(c: Client, args: argparse.Namespace) -> int:
    v = c.share(args.job, title=args.title or "", note=args.note or "", include_script=bool(args.script), listed=bool(args.gallery),
                prompt=args.prompt or "", expires_days=int(args.expires_days or 0))
    print(v["url"])
    if args.expires_days and not v.get("expires_at"):
        # 12/15 受付の旗 JR_SHARE_EXPIRY が開いていなければ、期限は読まれずページは閉じるまで残る（黙らずに言う）
        print("note: this service does not close share pages by date yet; the page stays until `janction-render unshare`",
              file=sys.stderr)
    elif v.get("expires_at"):
        # 12/15 夜 期限つきのページは、いつ閉じるかを言う（標準出力は URL だけのまま＝台本で受け取る人のため）
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(v["expires_at"])))
        print(f"the page closes by itself at {when} (this computer's time); `janction-render unshare {args.job}` closes it now",
              file=sys.stderr)
    return 0


def cmd_unshare(c: Client, args: argparse.Namespace) -> int:
    print(_j(c.unshare(args.job)))
    return 0


def cmd_jobs(c: Client, args: argparse.Namespace) -> int:
    rows = c.jobs(args.limit)
    if args.json:
        print(_j(rows))
        return 0
    for j in rows:
        p = j["progress"]
        print(f"{j['job_id']}  {j['kind']:<7} {j['status']:<9} {j['frame_start']}-{j['frame_end']}  "
              f"{p['frames_done']}/{p['frames_total']}  gpu {j['gpu_seconds']}s")
    return 0


def cmd_info(c: Client, args: argparse.Namespace) -> int:
    print(_j({"server": c.server, "health": c.health(), "me": c.me()}))
    return 0


def _credit_summary(me: dict[str, Any]) -> dict[str, Any]:
    """Return the amounts a person can actually spend, not only prepaid cash.

    ``balance_yen`` is intentionally the prepaid/promotional ledger balance in
    the HTTP API.  The welcome credit lives under ``quota.welcome``.  Showing
    only the former made CLI users (and agents reading its JSON) conclude that
    a render needed a top-up even when the welcome credit covered it.
    """
    welcome = ((me.get("quota") or {}).get("welcome") or {})
    free_yen = int(welcome.get("yen_left") or 0)
    prepaid_yen = int(me.get("balance_yen") or 0)
    held_yen = int(me.get("held_yen") or 0)
    return {
        # /v1/me balance_yen is already net of active holds. held_yen is
        # informational (it may return when a render settles), so do not
        # subtract it a second time.
        "available_yen": free_yen + prepaid_yen,
        "free_credit_yen": free_yen,
        "prepaid_balance_yen": prepaid_yen,
        "held_yen": held_yen,
        **({"free_credit_expires_at": welcome.get("expires_at_iso")} if welcome.get("expires_at_iso") else {}),
    }


def _card_line(co: dict[str, Any], starts_by_itself: bool = False) -> str:
    """カード登録（0 円）で無料の GPU 時間が足される道を 1 行で（10/26: 案内を見た CLI の鍵 5 本が 1 本も登録しなかった。
    人と AI が真っ先に読む stderr の行が「払え」だけで、0 円の道は JSON の中にしか無かった）。"""
    link = co.get("link")
    return ("free option: registering a card costs nothing and the card is not charged; it adds "
            f"{int(co.get('bonus_yen') or 0)} JPY of free GPU time for {co.get('days') or 14} days"
            + (f". Open {link}" if link else "")
            + ("; the render then starts by itself" if starts_by_itself else ""))


def cmd_balance(c: Client, args: argparse.Namespace) -> int:
    me = c.me()
    synced = c.billing_sync() if me["billing"]["enabled"] else {}
    me = c.me()
    credit = _credit_summary(me)
    if me.get("card_offer"):
        print(_card_line(me["card_offer"]), file=sys.stderr)
    print(_j({"balance_yen": me["balance_yen"], **credit, "free_previews_left": me["free_previews_left"],
              "billing": me["billing"], "just_credited": synced.get("credited", []),
              **({"card_offer": me["card_offer"]} if me.get("card_offer") else {}),
              "ledger": c.ledger(args.limit)["entries"]}))
    return 0


def cmd_estimate(c: Client, args: argparse.Namespace) -> int:
    """描かずに時間と値段だけ（10/11）。--max-yen を付けると、その額に収まるかも見る（収まらなければ 5 で終わる＝CI で止まる）。"""
    scene = bool(getattr(args, "scene_settings", False))
    if scene and args.preview:
        print("--scene-settings is for final renders (leave out --preview)", file=sys.stderr)
        return 2
    sid = _scene(c, args)
    d = _defaults(args, scene)
    w, h = d["size"] or (None, None)
    body: dict[str, Any] = {"width": w, "height": h, "samples": d["samples"], "engine": args.engine, "max_yen": args.max_yen}
    if args.preview:
        body.update({"kind": "preview", "frames": parse_frames(args.frames or "1")})
    elif scene:
        # 11/9: 渡さなかった欄（大きさ・サンプル数・コマ範囲）は .blend の値で見積もる
        fs, fe = _frames(args.frames) if args.frames else (None, None)
        body.update({"kind": "final", "frame_start": fs, "frame_end": fe, "settings": "scene"})
    else:
        fs, fe = _frames(args.frames or "1")
        body.update({"kind": "final", "frame_start": fs, "frame_end": fe})
    if getattr(args, "probe_frame", None) is not None and not getattr(args, "auto_samples", False):
        raise SystemExit("--probe-frame goes with --auto-samples (the frame the automatic samples are measured on)")
    if getattr(args, "auto_samples", False):
        if args.preview:
            raise SystemExit("--auto-samples is for final renders (leave out --preview)")
        body["auto_samples"] = True
        if getattr(args, "probe_frame", None) is not None:
            body["probe_frame"] = args.probe_frame
    if getattr(args, "variations", None):
        if not args.preview:
            raise SystemExit("--variations is for previews (add --preview)")
        body["variations"] = args.variations
    if getattr(args, "priority", False) and not args.preview:
        body["priority"] = True              # 11/29 優先レーンの値段で見積もる
    if getattr(args, "team_preset", None):
        body["team_preset"] = args.team_preset    # 12/16 チームの型（受付の旗 JR_TEAM_PRESETS）: 型が埋める欄と上限で見積もる
    if getattr(args, "complete_by", None) and not args.preview:
        body["complete_by"] = args.complete_by    # 12/11 受付の旗 JR_DELIVER_BY: 間に合うか（通常と速い方を比べる）。OFF の受付は読まない
    if scene:
        est = _with_scene_read(c, sid, args, lambda: c.estimate(sid, **body))
        _say_scene_settings(est)
    else:
        est = c.estimate(sid, **body)
    cost = est.get("cost") or {}
    free = bool(cost.get("free") or cost.get("free_beta"))
    print(f"{est.get('human') or 'estimate'}: about {round(float(est.get('seconds') or 0))} GPU seconds, "
          + ("free" if free else f"about {cost.get('estimated_yen')} JPY (up to {cost.get('reserved_yen')} JPY held)"),
          file=sys.stderr)
    pv = est.get("pricing") or {}
    if pv.get("mode") in ("card_needed", "topup_needed", "purchase_required") and pv.get("en"):
        print(pv["en"], file=sys.stderr)      # 10/26: カードで足りる（0 円）か、いくら払うか、を払う前に
    if est.get("estimate_id") and not getattr(args, "preview", False):
        # 11/16 見積もりの ID（受付の旗 JR_ESTIMATE_ID）: 同じ設定の仕上げに渡すと、この額を超えるなら描かずに断る
        print(f"to render at this estimate: janction-render render ... --estimate-id {est['estimate_id']} "
              "(same settings; valid for 1 hour)",
              file=sys.stderr)
    dl = est.get("deliver_by") or {}
    if dl.get("ask_user"):
        # 12/11 受付の旗 JR_DELIVER_BY: 速い方が本当に短くなるときだけ（同じ画質・遅れたら追加の分は戻る）
        print(dl["ask_user"] + " (faster: add --priority)", file=sys.stderr)
    elif dl.get("complete_by"):
        print(f"by {dl['complete_by']}: " + ("the normal render is expected to make it" if dl.get("recommended_tier") == "standard"
                                            and dl.get("deadline_feasible") else
                                            "neither option is expected to make it" if not dl.get("deadline_feasible") else
                                            "only the faster render (--priority) is expected to make it"), file=sys.stderr)
    print(_j({"scene_id": sid, **est}))
    if args.max_yen is not None and cost.get("within_max_yen") is False:
        print(f"over budget: this job may hold {cost.get('reserved_yen')} JPY, above --max-yen {args.max_yen}", file=sys.stderr)
        return 5
    return 0


def _ver(v: str) -> tuple[int, ...]:
    """'0.4.102' → (0, 4, 102)。数字でない部分は 0。"""
    out = []
    for part in str(v or "").split(".")[:4]:
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


def cmd_doctor(c: Client, args: argparse.Namespace) -> int:
    """つながるか・鍵が効くか・残高・GPU・この PC の AI アプリを点検する（10/11）。鍵の中身は出さない（頭の数文字だけ）。"""
    from . import __version__
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, fix: str = "") -> None:
        checks.append({"check": name, "ok": ok, "detail": detail, **({"fix": fix} if fix and not ok else {})})

    # 10/14（docs/70 IF-07）: 本番の版（/version.json）と比べる。古いだけなら点検は通し、更新の方法を言う。受付が
    # min_client_version を出していて、それより古ければ NG（その版では動かない）
    latest, minimum = None, None
    try:
        vj = c.s.get(f"{c.server}/version.json", timeout=15).json()
        latest, minimum = vj.get("current_version"), vj.get("min_client_version")
    except Exception:  # noqa: BLE001 — 版が読めなくても点検は続ける
        pass
    upgrade = "pip install -U janction-render (uvx janction-render picks the latest by itself)"
    if minimum and _ver(__version__) < _ver(minimum):
        add("version", False, f"janction-render {__version__} is older than {minimum}, the oldest this service supports", upgrade)
    elif latest and _ver(__version__) < _ver(latest):
        add("version", True, f"janction-render {__version__} ({latest} is out: {upgrade})")
    else:
        add("version", True, f"janction-render {__version__}" + (" (the latest)" if latest else ""))
    try:
        health = c.health()
        ws = [w for w in health.get("workers") or [] if isinstance(w, dict)]
        ready = sum(1 for w in ws if w.get("online") and not w.get("gated"))
        add("service", True, f"{c.server} reachable, {ready} of {len(ws)} GPU worker(s) ready")
    except ClientError as exc:
        add("service", False, str(exc), "check your network and https://render.janction.jp/status")
    if os.environ.get("JANCTION_RENDER_API_KEY"):
        src = "JANCTION_RENDER_API_KEY"
    elif args.key:
        src = "--key"
    elif Client._read_cache().get(c.server):
        src = "the key saved in ~/.janction-render.json"
    else:
        src = ""
    if not src:
        add("key", True, "no key yet: one is created on the first render (free credit, no sign-up)")
    else:
        try:
            me = c.me()
            add("key", True, f"{src} works (prefix {me.get('prefix') or '?'})")
            credit = _credit_summary(me)
            add("credit", True, f"available {credit['available_yen']} JPY "
                f"(free {credit['free_credit_yen']} + prepaid {credit['prepaid_balance_yen']}"
                + (f", held {credit['held_yen']}" if credit["held_yen"] else "") + ")")
        except ClientError as exc:
            add("key", False, str(exc), "run `janction-render login` with a working key, or unset JANCTION_RENDER_API_KEY")
    found = [x["label"] for x in hookup.clients(server=args.server) if x.get("found")]
    add("ai_apps", True, ("found " + ", ".join(found) + "; `janction-render connect` adds JANCTION Render to them") if found
        else "no AI coding apps found on this machine")
    ok = all(x["ok"] for x in checks)
    if args.json:
        print(_j({"ok": ok, "checks": checks}))
    else:
        for x in checks:
            print(f"  [{'ok' if x['ok'] else 'NG'}] {x['check']}: {x['detail']}")
            if x.get("fix"):
                print(f"        fix: {x['fix']}")
        print("all good" if ok else "some checks failed")
    return 0 if ok else 1


def cmd_login(c: Client, args: argparse.Namespace) -> int:
    """鍵を確かめてこの PC に覚える（10/11）。鍵は引数に書かせない（シェルの履歴に残る）: 標準入力か、表示しない入力欄。
    何も入れなければ、覚えている鍵を確かめる（無ければ新しい鍵＝無料の分つきを作って覚える）。"""
    import getpass
    raw = ""
    if args.with_key_stdin:
        raw = sys.stdin.readline().strip()
    elif not args.new and sys.stdin.isatty():
        raw = getpass.getpass("API key (jr_...; leave empty to use or create a free key): ").strip()
    if raw:
        c2 = Client(server=args.server, api_key=raw, client="cli")
        try:
            me = c2.me()
        except ClientError as exc:
            print(f"error: that key does not work ({exc})", file=sys.stderr)
            return 2
        cache = Client._read_cache()
        cache[c2.server] = raw
        Client._write_cache(cache)
        print(f"saved key {me.get('prefix') or ''} for {c2.server} in ~/.janction-render.json")
        return 0
    if os.environ.get("JANCTION_RENDER_API_KEY"):
        print("JANCTION_RENDER_API_KEY is set: that key is used and nothing is saved", file=sys.stderr)
    me = c.me()       # 覚えている鍵か、無ければ新しい鍵を作って覚える
    print(f"using key {me.get('prefix') or ''} for {c.server}; `janction-render doctor` checks the connection")
    return 0


def cmd_topup(c: Client, args: argparse.Namespace) -> int:
    co = c.checkout(args.yen)
    print(f"open this page in a browser and pay: {co['checkout_url']}", file=sys.stderr)
    print(_j(co))
    return 0


def cmd_limits(c: Client, args: argparse.Namespace) -> int:
    """支出の上限を見る・変える（有料モードで効く。1 仕事と 1 日、円）。"""
    print(_j(c.limits(args.job, args.day)))
    return 0


def cmd_outcomes(c: Client, args: argparse.Namespace) -> int:
    print(_j(c.outcomes()))
    return 0


def cmd_connect(c: Client, args: argparse.Namespace) -> int:
    """ほかの AI クライアントにつなぐ（10/10）。名前なしは一覧と方法を出すだけ。"""
    return hookup.connect(args.client or "", yes=args.yes, server=args.server)


def cmd_init(c: Client, args: argparse.Namespace) -> int:
    """このプロジェクトのエージェント（AGENTS.md・CLAUDE.md・.mcp.json ほか）に JANCTION Render の使い方を書く（10/10）。"""
    flag = lambda on, off: True if on else (False if off else None)  # noqa: E731
    try:
        done = hookup.init(Path(args.dir), server=args.server, cursor=flag(args.cursor, args.no_cursor),
                           vscode=flag(args.vscode, args.no_vscode), claude=flag(args.claude, args.no_claude),
                           dry_run=args.dry_run)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for path, action in done:
        print(f"  {action:9} {path}")
    if args.dry_run:
        print("(dry run: nothing was written)")
    else:
        print("Coding agents in this project (Claude Code, Codex, Grok Build, Copilot, Gemini CLI ...) now know when and how to "
              "render with JANCTION Render. Claude Code asks once to trust the server in .mcp.json.")
    return 0


def _outcome(c: Client, args: argparse.Namespace, name: str, options: dict[str, Any], only: str) -> int:
    """定額の成果（turntable / product-shot）を 1 コマンドで: 値段の天井を先に出し、描いて、取ってくる（10/10）。"""
    sid = _scene(c, args)
    j = c.outcome(name, sid, **options)
    price = (j.get("outcome") or {}).get("price_yen")
    print(f"job {j['job_id']}: {name}" + (f", up to {price} JPY (0 while your free GPU time covers it)" if price is not None else ""),
          file=sys.stderr)
    j = c.wait(j["job_id"], timeout=args.timeout, on_progress=_progress)
    if j["status"] != "done":
        print(_failed(j))
        return 1
    out = Path(args.out) if args.out else Path("render_out") / safe_name(j["job_id"])
    paths = c.download(j["job_id"], out, only=only, on_progress=_say_err)
    dr = _delivery_check(c, j)
    print(_j({"job_id": j["job_id"], "scene_id": sid, "files": [str(p) for p in paths], "gpu_seconds": j["gpu_seconds"],
              "expires_at": j["expires_at"], **({"delivery_report": dr} if dr else {})}))
    return 0


def cmd_turntable(c: Client, args: argparse.Namespace) -> int:
    return _outcome(c, args, "turntable", {"size": args.size, "frames": args.frames, "environment": args.environment}, "mp4")


def cmd_shots(c: Client, args: argparse.Namespace) -> int:
    return _outcome(c, args, "product-shot", {"size": args.size, "environment": args.environment,
                                              "transparent": True if args.transparent else None}, "frames")


def cmd_try(c: Client, args: argparse.Namespace) -> int:
    """見本のシーンを 1 枚描き、この鍵の無料分と次の一手を出す（10/10。ターミナルから初めて試す人向け、数秒・ほぼ無料）。"""
    print("rendering a sample scene on a cloud GPU (four lighting presets in one image)...", file=sys.stderr)
    up = c.upload_url(f"{c.server}/samples/cube_scene.py")
    j = c.submit(up["scene_id"], kind="preview", frames=[1], environment="compare")
    j = c.wait(j["job_id"], timeout=args.timeout, on_progress=_progress)
    if j["status"] != "done":
        print(_failed(j))
        return 1
    out = Path(args.out) if args.out else Path("render_out") / safe_name(j["job_id"])
    paths = c.download(j["job_id"], out, on_progress=_say_err)
    print(f"done: {j['gpu_seconds']} GPU seconds on {j.get('device') or 'GPU'} -> " + ", ".join(str(p) for p in paths))
    try:
        me = c.me()
        q = me.get("quota") or {}
        if q.get("welcome"):
            print("this key: " + welcome_billing(q["welcome"], me)["summary"])
        elif q.get("gpu_seconds_per_day"):
            left = max(0, int(q["gpu_seconds_per_day"] - q.get("gpu_seconds_used_today", 0)))
            print(f"this key: {left} free GPU seconds left today")
    except ClientError:
        pass
    print("next:\n"
          "  janction-render preview my_scene.blend                 (a .blend, a bpy script, or a .glb / .fbx / .usd / .obj file)\n"
          "  janction-render render my_scene.blend --frames 1-48 --output mp4 --wait\n"
          "  janction-render connect                                (let Claude Code, Codex, Grok Build ... render for you)")
    return 0


def _ae_local():
    """ae_local.py（と encode/aep.py）は Encode の一般公開まで内部のリポだけにある（公開リポ・PyPI には写さない）。
    公開版の cli.py が取り込みで落ちないよう、使うときにだけ読み、無ければ None。公開するときは export_public.ps1 に足して、ここを素の import に戻す"""
    import importlib
    try:
        return importlib.import_module("janction_render.ae_local")
    except ImportError:
        return None


def _ae_fail(exc: Any) -> int:
    print(f"error: {exc.detail}", file=sys.stderr)
    if exc.hint:
        print(exc.hint, file=sys.stderr)
    print(_j(exc.as_dict()))
    return 2


def _ae_say_warnings(warnings: list[dict[str, Any]]) -> None:
    for w in warnings or []:
        print(f"note ({w.get('code')}): {w.get('detail')}", file=sys.stderr)


def cmd_ae_preview(c: Client, args: argparse.Namespace) -> int:
    """12/10 要件 15 節の ae_preview: 数コマ（既定は最初・真ん中・最後）だけ、この PC の After Effects で描いて、縮めた画像の場所と
    検査の注意を出す。フォント・素材が足りなければ描かずに断る。何も送らない・請求しない（docs/132 の 28 節）。"""
    ae_local = _ae_local()
    if ae_local is None:
        print("error: ae-preview is not in this build of janction-render", file=sys.stderr)
        return 2
    try:
        res = ae_local.preview(args.project, args.comp or "", frames=args.frames, max_side=args.max_side, work=args.out,
                               om_template=args.om_template, rs_template=args.rs_template, fonts_confirmed=args.fonts_confirmed,
                               say=lambda s: print(s, file=sys.stderr))
    except ae_local.AeLocalError as exc:
        return _ae_fail(exc)
    _ae_say_warnings(res["warnings"])
    print(f"{len(res['images'])} preview frame(s) of {res['comp']['name']} rendered on this computer; nothing was sent or charged", file=sys.stderr)
    print(_j(res))
    return 0


def cmd_encode_ae(c: Client, args: argparse.Namespace) -> int:
    """12/10 After Effects のコンポを、この PC の After Effects（aerender）で描いて Encode に送る（ae_local.py）。ae-render は同じ物の別名
    （要件 15 節の名前）。値段を出したら止まる: --max-yen を超えれば 5 で終わる。端末なら y/N を聞き、--yes ならそのまま、その値段の
    上限で始めて受け取る（retry と同じ承認の形）。"""
    ae_local = _ae_local()
    if ae_local is None:
        print(f"error: {args.cmd} is not in this build of janction-render", file=sys.stderr)
        return 2
    try:
        res = ae_local.prepare(c, args.project, args.comp or "", fmt=args.format, background=args.background or "", scale=args.scale or "",
                               quality=args.quality or "", start=args.start, end=args.end, om_template=args.om_template,
                               fonts_confirmed=args.fonts_confirmed, say=lambda s: print(s, file=sys.stderr))
    except ae_local.AeLocalError as exc:
        return _ae_fail(exc)
    _ae_say_warnings(res.get("project_warnings") or [])
    est = res["estimate"]
    print(f"{res['frames']} frames of {res['comp']['name']} sent; up to {est.get('max_charge_yen')} JPY "
          f"(about {est.get('estimated_yen')} JPY, {est.get('estimated_seconds')} s)", file=sys.stderr)
    summary = {k: res[k] for k in ("input_id", "frames", "outputs")} | {"estimate_id": est.get("estimate_id"), "max_charge_yen": est.get("max_charge_yen")}
    if args.max_yen is not None and est.get("max_charge_yen") is not None and float(est["max_charge_yen"]) > args.max_yen:
        print(f"over budget: this conversion may charge up to {est.get('max_charge_yen')} JPY, above --max-yen {args.max_yen}; nothing was started",
              file=sys.stderr)
        print(_j(summary))
        return 5
    if not args.yes:
        ok = _ask_yes(f"convert it for up to {est.get('max_charge_yen')} JPY? [y/N] ")
        if ok is None:
            print(_j(summary))
            print("nothing is charged yet; run the same command with --yes to convert it (After Effects renders the frames again; "
                  "the same frames are not uploaded twice)", file=sys.stderr)
            return 0
        if not ok:
            print("nothing was started", file=sys.stderr)
            print(_j(summary))
            return 1
    job = ae_local.start_job(c, res["input_id"], res["outputs"], est["estimate_id"])
    out = args.out or str(Path(res["work"]) / "out")
    done = ae_local.wait_and_download(c, job["job_id"], out, say=lambda s: print(s, file=sys.stderr))
    print(_j({k: done.get(k) for k in ("job_id", "status", "charged_yen", "saved", "error")}))
    return 0 if done.get("status") == "done" else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="janction-render", formatter_class=argparse.RawDescriptionHelpFormatter,
                                description="Render Blender scenes on JANCTION GPUs from the terminal (free GPU time for new keys).",
                                epilog=QUICKSTART)
    p.add_argument("--server", default=None, help="server URL (default: JANCTION_RENDER_SERVER or https://render.janction.jp; a local server is http://127.0.0.1:8340)")
    p.add_argument("--key", default=None, help="API key (default: JANCTION_RENDER_API_KEY, the key saved by `login`, or an "
                                               "auto-issued free key; a key typed here stays in the shell history)")
    p.add_argument("--json", action="store_true", help="machine-readable output for commands that print text (jobs, doctor)")
    from . import __version__     # 12/6: --version が無く、引数の誤りで終わっていた（版は doctor にだけ出ていた）
    p.add_argument("--version", action="version", version=f"janction-render {__version__}")
    sub = p.add_subparsers(dest="cmd")   # 名前なしは始め方を出す（10/10。エラーで終わらせない）

    s = sub.add_parser("try", help="render a sample scene in seconds to see it work (free)")
    s.add_argument("--out", default=None, help="folder for the image (default: render_out/<job_id>)")
    s.add_argument("--timeout", type=float, default=180)
    s.set_defaults(fn=cmd_try)

    s = sub.add_parser("upload", help="send a local file for an AI app (Claude, ChatGPT, Gemini ...): prints a link to pass as "
                                      "scene_url (large files go in parts and resume)")
    s.add_argument("file", help=".blend, 3D file (glb, fbx, usd, obj ...) or bpy script on this computer")
    s.add_argument("--link", default=None, help="the /upload?t=... link your AI app gave (upload_link); the file then becomes "
                                                "a scene of that connection")
    s.add_argument("--keep", action="store_true", help="store it under this machine's key instead and print the scene_id "
                                                       "(for this CLI and the local MCP server)")
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_upload)

    from . import free_cli       # 12/22 Free Render（別のサーバー・別のアカウント。docs/157）
    free_cli.add_parser(sub)

    s = sub.add_parser("verify-package", help="check a downloaded render folder against its package.json (nothing is sent)")
    s.add_argument("folder", help="the folder with package.json and the files")
    s.set_defaults(fn=cmd_verify_package, offline=True)

    s = sub.add_parser("bake", help="bake the simulations of a .blend on the service (no render); prints the baked scene_id")
    s.add_argument("scene", nargs="?", help=".blend file")
    s.add_argument("--scene-id", default=None, help="reuse an uploaded scene")
    s.add_argument("--timeout", type=float, default=1200)
    s.add_argument("--out", default=None, help="folder for scene.blend and verification.json")
    _asset_arg(s)   # 12/11: 受付の bad_asset は「同じコマンドに --asset を付けて」と言うのに、この 3 つには無かった
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_bake)

    s = sub.add_parser("inspect", help="read the scene without rendering (cameras, frame range, missing files)")
    s.add_argument("scene", nargs="?", help=".blend file or bpy Python script")
    s.add_argument("--scene-id", default=None, help="reuse an uploaded scene")
    s.add_argument("--timeout", type=float, default=180)
    _asset_arg(s)   # 12/11: 受付の bad_asset は「同じコマンドに --asset を付けて」と言うのに、この 3 つには無かった
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_inspect)

    s = sub.add_parser("preview", help="render 1-4 preview frames (fast, up to 720p; several frames are tiled)")
    s.add_argument("scene", nargs="?", help=".blend file or bpy Python script")
    s.add_argument("--scene-id", default=None, help="reuse an uploaded scene")
    s.add_argument("--frame", type=int, default=1)
    s.add_argument("--frames", default="", help="e.g. 1,8,16,24 or 1-24 (4 evenly spaced) -> one tiled image")
    s.add_argument("--changed-since", default=None, metavar="JOB_ID",
                   help="an earlier single-image PNG final: say which part of it this preview changed, and print the "
                        "render line that re-renders only that box")
    s.add_argument("--auto-fix", type=int, choices=[1, 2, 3], default=None, metavar="N",
                   help="if the preview check suggests settings (light, framing), apply them and preview again by itself, "
                        "up to N times (never starts a final)")
    s.add_argument("--camera", default=None)
    s.add_argument("--size", type=_size, default=(1280, 720))
    s.add_argument("--samples", type=int, default=16)
    s.add_argument("--engine", choices=["cycles", "eevee"], default=None, help="cycles (default) or eevee (cheaper drafts)")
    s.add_argument("--out", default=None)
    s.add_argument("--timeout", type=float, default=300)
    s.add_argument("--max-yen", type=int, default=None, help="refuse the preview if it could cost more than this (JPY)")
    s.add_argument("--full-turn", action="store_true",
                   help="the whole turn around the subject: up to 24 small frames in one sheet, labelled in degrees")
    s.add_argument("--draft-video", action="store_true",
                   help="a long animation as a draft: up to 24 small frames across --frames START-END (default: the scene's range), "
                        "one sheet plus draft.mp4 at the real length, with the estimate for every frame")
    _splat_args(s)
    _move_preset_args(s)
    _scene_args(s, final=False)
    _asset_arg(s)
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_preview)

    s = sub.add_parser("render", help="render final frames (MP4 or PNG)")
    s.add_argument("scene", nargs="?")
    s.add_argument("--scene-id", default=None)
    s.add_argument("--frames", type=_frames, default=None,
                   help="e.g. 1-240 or 12 (not needed with --output blend or --scene-settings)")
    # 11/9: 既定は渡さなかったときに cmd_render が入れる（RENDER_DEFAULTS。--scene-settings なら送らずシーンの値）
    s.add_argument("--size", type=_size, default=None, help="WIDTHxHEIGHT (default 1920x1080)")
    s.add_argument("--samples", type=int, default=None, help="default 128")
    s.add_argument("--engine", choices=["cycles", "eevee"], default=None, help="cycles (default) or eevee (cheaper drafts)")
    s.add_argument("--fps", type=int, default=None, help="default 24")
    s.add_argument("--scene-settings", action="store_true",
                   help=".blend: use the scene's own resolution, samples, fps, engine and frame range for every option not "
                        "given here (the server lists anything it still changes)")
    s.add_argument("--output", choices=["auto", "png", "exr", "mp4", "webm", "prores", "gif", "webp", "blend", "web_glb"], default="auto",
                   help="png/exr = frames, mp4/webm/prores/gif/webp = video (auto: mp4 for a range, png for one frame); "
                        "blend = the scene as one .blend; web_glb = a .glb model back as a web GLB with the light baked in")
    s.add_argument("--transparent", action="store_true", help="transparent background (png/exr/webm/gif/webp)")
    s.add_argument("--notify-url", default=None, help="https URL that receives one JSON POST when the job finishes "
                   "(a Discord or Slack webhook gets a chat message with the result)")
    # 11/16 受付の旗 JR_DELIVER_URL・JR_ESTIMATE_ID の入口（MCP と作業台にはあった）
    s.add_argument("--upload-url", default=None, metavar="URL",
                   help="a signed URL that takes one PUT (S3, R2, GCS, Azure SAS): the finished video, image or zip of frames "
                        "is sent there when the render is done")
    s.add_argument("--estimate-id", default=None, metavar="ID",
                   help="the estimate_id from 'janction-render estimate' with the same settings: the render is refused, "
                        "with nothing charged, if it would cost more than that estimate or the estimate expired")
    # 11/17 受付の旗 JR_SPLIT_STILL・JR_REGION_RENDER の入口（MCP にはあった）
    s.add_argument("--split", type=int, choices=[2, 4, 9], default=None,
                   help="one PNG still on several GPUs at once: 2 strips, 4 (2x2) or 9 (3x3), joined into one image; "
                        "about the same GPU time, a shorter wait")
    s.add_argument("--region", type=_region, default=None, metavar="X0,Y0,X1,Y1",
                   help="with --region-of: render only this box (pixels, top-left origin) of the scene you send and put it "
                        "into the earlier image; GPU time is about that area's share of a frame. 'auto' uses the box from "
                        "the newest 'preview --changed-since' of the same scene")
    s.add_argument("--region-of", default=None, metavar="JOB_ID",
                   help="with --region: the earlier single-image PNG render to patch (same key, same size)")
    s.add_argument("--camera", default=None)
    s.add_argument("--out", default=None)
    s.add_argument("--wait", action="store_true", help="wait until done and download")
    s.add_argument("--timeout", type=float, default=7200)
    s.add_argument("--max-yen", type=int, default=None, help="refuse the job before it starts if it could cost more than this (JPY)")
    s.add_argument("--idempotency-key", default=None, help="same key = same job: a retry never renders or charges twice")
    # 11/9 最終の経路での試し描き（受付の旗 JR_FINAL_TEST）
    s.add_argument("--test", action="store_true",
                   help="first render 10 contiguous frames with exactly these settings (billed like any final), show the measured "
                        "time per frame, the frame check and the full price, then ask before rendering the full range")
    s.add_argument("--test-frames", type=int, default=None, help="with --test: how many contiguous frames to test (1-24)")
    s.add_argument("--test-spread", action="store_true", help="like --test, but test the first, middle and last frame")
    s.add_argument("--yes", action="store_true", help="with --test: render the full range without asking if the test passes")
    _splat_args(s)
    _move_preset_args(s)
    _scene_args(s, final=True)
    s.add_argument("--priority", action="store_true", help=PRIORITY_HELP)
    _asset_arg(s)
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_render)

    s = sub.add_parser("estimate", help="time and price of a render before running it (no GPU used)")
    s.add_argument("scene", nargs="?", help="a .blend, a bpy script or a 3D file: a path or an https link")
    s.add_argument("--scene-id", default=None, help="reuse an uploaded scene")
    s.add_argument("--frames", default="", help="e.g. 1-240 (final) or 1,8,16 (with --preview)")
    s.add_argument("--preview", action="store_true", help="estimate a preview instead of a final render")
    s.add_argument("--size", type=_size, default=None, help="WIDTHxHEIGHT (default 1920x1080)")
    s.add_argument("--samples", type=int, default=None, help="default 128")
    s.add_argument("--engine", choices=["cycles", "eevee"], default=None)
    s.add_argument("--scene-settings", action="store_true",
                   help=".blend: estimate with the scene's own resolution, samples, engine and frame range for every option "
                        "not given here")
    s.add_argument("--max-yen", type=int, default=None, help="exit with code 5 when the job could cost more than this (JPY)")
    s.add_argument("--priority", action="store_true", help=PRIORITY_HELP)
    s.add_argument("--auto-samples", action="store_true", help=AUTO_SAMPLES_HELP + "; the estimate shows its cost and the saving")
    s.add_argument("--probe-frame", type=int, default=None, metavar="N",
                   help="with --auto-samples: the frame to test (default: the middle frame)")
    s.add_argument("--variations", type=_variations_json, default=None, metavar="JSON", help="with --preview: " + VARIATIONS_HELP)
    s.add_argument("--team-preset", type=_team_preset_name, default=None, metavar="NAME", help=TEAM_PRESET_HELP)
    s.add_argument("--complete-by", default=None, metavar="TIME",
                   help="when you need it, e.g. 2026-12-11T11:00:00+09:00: compares the normal and the faster render against it")
    _asset_arg(s)   # 12/11: 受付の bad_asset は「同じコマンドに --asset を付けて」と言うのに、この 3 つには無かった
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_estimate)

    s = sub.add_parser("doctor", help="check the connection, the key, the credit and the AI apps on this machine")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("login", help="check a key and save it on this machine (it asks; never put a key in the command line)")
    s.add_argument("--with-key-stdin", action="store_true", help="read the key from standard input")
    s.add_argument("--new", action="store_true", help="do not ask; use the saved key or create a new free key")
    s.set_defaults(fn=cmd_login)

    # 12/10 一覧に出さない（Encode の一般公開まで）。docs/132 の 18 節。ae-render は要件 15 節の名前の別名（28 節）
    s = sub.add_parser("encode-ae", aliases=["ae-render"])
    s.add_argument("project", help="the .aep file")
    s.add_argument("--comp", default=None, help="composition name (default: the only one in the render queue)")
    s.add_argument("--format", default="mp4_h264")
    s.add_argument("--background", default=None, help="black, white or #rrggbb, for a transparent comp in a format without transparency")
    s.add_argument("--scale", default=None)
    s.add_argument("--quality", default=None)
    s.add_argument("--start", type=int, default=None, help="first frame to render")
    s.add_argument("--end", type=int, default=None, help="last frame to render")
    s.add_argument("--om-template", default="PNG Sequence", help="After Effects output module template that writes PNG")
    s.add_argument("--out", default=None)
    s.add_argument("--yes", action="store_true", help="start the conversion at the price shown, then download it")
    s.add_argument("--max-yen", type=int, default=None, help="exit with code 5, without starting, when it could cost more than this (JPY)")
    s.add_argument("--fonts-confirmed", action="store_true",
                   help="only after checking in After Effects: render although some fonts were not found in this computer's font folders")
    s.set_defaults(fn=cmd_encode_ae)

    # 12/10 一覧に出さない。要件 15 節の ae_preview（docs/132 の 28 節）: 数コマだけ、この PC で描く。何も送らない
    s = sub.add_parser("ae-preview")
    s.add_argument("project", help="the .aep file")
    s.add_argument("--comp", default=None, help="composition name (default: the only one in the render queue)")
    s.add_argument("--frames", default=None, help="frame numbers, e.g. 0,45,89 (default: first, middle and last of the work area)")
    s.add_argument("--max-side", type=int, default=960, help="longest side of the images to look at (rendered at full size, then shrunk)")
    s.add_argument("--om-template", default="PNG Sequence", help="After Effects output module template that writes PNG")
    s.add_argument("--rs-template", default="Best Settings", help="After Effects render settings template")
    s.add_argument("--fonts-confirmed", action="store_true",
                   help="only after checking in After Effects: render although some fonts were not found in this computer's font folders")
    s.add_argument("--out", default=None, help="folder for the images")
    s.set_defaults(fn=cmd_ae_preview)

    s = sub.add_parser("status")
    s.add_argument("job")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("recipe", help="save the settings of a finished render for next time (JSON, no key or links inside)")
    s.add_argument("job")
    s.add_argument("--out", default=None, help="write the JSON to this file")
    s.set_defaults(fn=cmd_recipe)

    s = sub.add_parser("download")
    s.add_argument("job")
    s.add_argument("--out", default=None)
    s.add_argument("--wait", type=float, default=0, help="seconds to wait for the job first (with --follow: stop following after)")
    s.add_argument("--follow", action="store_true",
                   help="keep downloading frames as they finish until the job ends, then fetch the rest (video, reports)")
    s.add_argument("--interval", type=float, default=10.0, help="--follow: seconds between checks (at least 2)")
    # 12/7 連番の名前と置き場所: 描き直さずに、受け取るときの名前だけを決める（仕事に付けた型より優先）
    s.add_argument("--frame-names", default=None, metavar="PATTERN",
                   help="save the frames under these names and folders: 'Cut_012/BG/C012_BG_####' ('#' = digits). "
                        "Overrides the pattern the render was given; nothing is rendered again")
    s.add_argument("--frame-names-start", type=int, default=None, metavar="N",
                   help="with --frame-names: the number of the job's first frame (e.g. 101)")
    s.add_argument("--original-names", action="store_true", help="keep frame_NNNN names even if the render was given a pattern")
    s.set_defaults(fn=cmd_download)

    s = sub.add_parser("revoke-key", help="revoke your key (use when it leaked); every connected app stops working")
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_revoke_key)
    s = sub.add_parser("connections", help="apps connected with your key (Claude, ChatGPT, Codex ...)")
    s.set_defaults(fn=cmd_connections)
    s = sub.add_parser("connect-code", help="a one-time code (10 minutes) to use this same account from another AI app, device "
                                            "or browser, without signing up")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_connect_code)
    s = sub.add_parser("disconnect", help="disconnect one app (id from 'connections')")
    s.add_argument("id")
    s.set_defaults(fn=cmd_disconnect)
    s = sub.add_parser("comments", help="read and add comments on a finished render's frames; --link makes a review link")
    s.add_argument("job")
    s.add_argument("--add", default=None, metavar="TEXT", help="pin a note to a frame")
    s.add_argument("--frame", type=int, default=0, help="the frame of the note (default: the first)")
    s.add_argument("--x", type=float, default=None, help="where on the picture, 0 (left) to 1 (right); give --y too")
    s.add_argument("--y", type=float, default=None, help="where on the picture, 0 (top) to 1 (bottom)")
    s.add_argument("--link", action="store_true", help="also make a review link anyone can open in a browser to comment")
    s.add_argument("--hours", type=int, default=72, help="hours the review link works (1 to 168, default 72)")
    s.add_argument("--fixed", action="store_true", help="the link keeps showing this version (default: it shows newer "
                   "versions rendered with compare_to)")
    s.set_defaults(fn=cmd_comments)
    s = sub.add_parser("timeline", help="put finished shots in order on one editing timeline (OpenTimelineIO) with their frames, in a zip")
    s.add_argument("jobs", nargs="+", metavar="JOB_ID[=NAME]", help="finished finals in cut order; add =NAME to name the clip")
    s.add_argument("--out", default=None, metavar="FILE", help="the zip to write (default: timeline.zip here)")
    s.add_argument("--force", action="store_true", help="replace the zip if it is already there")
    s.add_argument("--name", default=None, help="name of the timeline")
    s.add_argument("--rate", default=None, help="frame rate of the timeline, such as 24 or 24000/1001 (default: the shots' own)")
    s.add_argument("--handles", type=int, default=0, help="frames to keep outside each cut, before and after (0 to 48)")
    s.set_defaults(fn=cmd_timeline)
    s = sub.add_parser("continuity", help="group the shots of one product and check that its shape, materials and text stay the same")
    acts = s.add_subparsers(dest="action", required=True)
    for act, text in (("make", "make a set from approved renders"), ("show", "the shots and versions of a set"),
                      ("check", "would this render fit? changes nothing; exit code 1 when it does not"),
                      ("add", "add a render when it fits"), ("remove", "take a render out"),
                      ("revert", "go back to an earlier version of the set"),
                      ("impact", "which shots would no longer fit if this render became the reference; changes nothing")):
        a = acts.add_parser(act, help=text)
        if act == "make":
            a.add_argument("name", help="name of the set")
            a.add_argument("jobs", nargs="+", metavar="JOB_ID[=NAME]", help="approved renders; the first one is the reference")
            a.add_argument("--keep", action="append", default=None, metavar="ITEMS",
                           help="what no shot may change (default: geometry,materials,text)")
        else:
            a.add_argument("set", metavar="SET_ID", help="ct_... from make")
        if act == "revert":
            a.add_argument("revision", type=int)
        elif act not in ("make", "show"):
            a.add_argument("job", metavar="JOB_ID[=NAME]" if act == "add" else "JOB_ID")
        if act in ("check", "add"):
            a.add_argument("--changes", action="append", default=None, metavar="ITEMS",
                           help="what this shot changes on purpose: camera, lights, world, color")
        a.set_defaults(fn=cmd_continuity)
    s = sub.add_parser("share", help="publish a finished job as a public page (/r/<id>)")
    s.add_argument("job")
    s.add_argument("--title", default=None)
    s.add_argument("--note", default=None)
    s.add_argument("--prompt", default=None, help="what you asked the agent (shown on the page)")
    s.add_argument("--script", action="store_true", help="include the bpy script on the page")
    s.add_argument("--gallery", action="store_true", help="ask for the page to appear in the public gallery (after review)")
    s.add_argument("--expires-days", type=int, default=None, metavar="N",
                   help="close the page by itself after N days (1 to 90), the same as unshare then")
    s.set_defaults(fn=cmd_share)
    s = sub.add_parser("unshare", help="remove the public page of a job")
    s.add_argument("job")
    s.set_defaults(fn=cmd_unshare)
    s = sub.add_parser("cancel")
    s.add_argument("job")
    s.set_defaults(fn=cmd_cancel)
    s = sub.add_parser("retry", help="render only the frames a failed or canceled final is missing (shows the price first)")
    s.add_argument("job")
    s.add_argument("--yes", action="store_true", help="start without asking (needed when not run in a terminal)")
    s.add_argument("--max-yen", type=int, default=None, help="refuse if rendering the missing frames could cost more than this (JPY)")
    s.add_argument("--idempotency-key", default=None, help="same key = same retry: sending it again never renders or charges twice")
    s.set_defaults(fn=cmd_retry)

    s = sub.add_parser("jobs")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_jobs)

    s = sub.add_parser("info")
    s.set_defaults(fn=cmd_info)

    s = sub.add_parser("balance", aliases=["billing"], help="credit balance, price, and recent ledger (also confirms payments)")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_balance)

    s = sub.add_parser("topup", help="get a Stripe checkout link to add credit")
    s.add_argument("--yen", type=int, default=None, help="amount (default: the minimum)")
    s.set_defaults(fn=cmd_topup)

    s = sub.add_parser("limits", help="show or change the spending caps of this key (yen per job / per day; paid mode)")
    s.add_argument("--job", type=int, default=None, help="cap per job in yen")
    s.add_argument("--day", type=int, default=None, help="cap per day in yen")
    s.set_defaults(fn=cmd_limits)

    s = sub.add_parser("outcomes", help="list the fixed-price outcomes (turntable, product-shot) and their prices")
    s.set_defaults(fn=cmd_outcomes)

    s = sub.add_parser("turntable", help="a 360-degree turntable MP4 of a model or scene in one command (fixed price ceiling)")
    s.add_argument("scene", help="a 3D file (.glb .fbx .obj .usd ...), a .blend or a bpy script: a path or an https link")
    s.add_argument("--size", choices=["720p", "1080p"], default="720p")
    s.add_argument("--frames", type=int, choices=[24, 48, 96], default=48, help="frames for one turn at 24 fps (default 48 = 2 s)")
    s.add_argument("--environment", default="studio", help="studio, sunset, overcast or night")
    s.add_argument("--out", default=None, help="folder for the MP4 (default: render_out/<job_id>)")
    s.add_argument("--timeout", type=float, default=1800)
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_turntable, scene_id=None)

    s = sub.add_parser("shots", help="four product shots (0/90/180/270 degrees, PNG) of a model in one command (fixed price ceiling)")
    s.add_argument("scene", help="a 3D file (.glb .fbx .obj .usd ...), a .blend or a bpy script: a path or an https link")
    s.add_argument("--size", choices=["1080p", "square"], default="1080p")
    s.add_argument("--transparent", action="store_true", help="transparent background (PNG with alpha)")
    s.add_argument("--environment", default="studio", help="studio, sunset, overcast or night")
    s.add_argument("--out", default=None, help="folder for the PNGs (default: render_out/<job_id>)")
    s.add_argument("--timeout", type=float, default=1800)
    _asset_root_arg(s)
    s.set_defaults(fn=cmd_shots, scene_id=None)

    s = sub.add_parser("connect", help="connect your AI apps (Claude Code, Codex, Gemini CLI, Grok Build (Cursor), Windsurf, VS Code) to JANCTION Render")
    s.add_argument("client", nargs="?", default="", help="claude-code, codex, gemini, qwen, kimi, opencode, copilot, cursor, windsurf, vscode or all (empty: list only)")
    s.add_argument("--yes", action="store_true", help="needed with 'all'")
    s.set_defaults(fn=cmd_connect)

    s = sub.add_parser("init", help="tell the coding agents of this project when and how to render (AGENTS.md, .mcp.json, ...)")
    s.add_argument("--dir", default=".", help="project folder (default: here)")
    for name, what in (("cursor", ".cursor/mcp.json and a Grok Build (Cursor) rule"), ("vscode", ".vscode/mcp.json"), ("claude", "CLAUDE.md")):
        s.add_argument(f"--{name}", action="store_true", help=f"also write {what} (default: only when it already exists)")
        s.add_argument(f"--no-{name}", action="store_true", help=f"never write {what}")
    s.add_argument("--dry-run", action="store_true", help="show what would change without writing")
    s.set_defaults(fn=cmd_init)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not getattr(args, "cmd", None):
        print(QUICKSTART)
        return 0
    c = Client(server=args.server, api_key=args.key, client="cli")
    try:
        rc = int(args.fn(c, args))
        news = getattr(c, "last_news", None)
        if isinstance(news, dict) and news.get("text"):   # 11/13: 結果の後に 1 行（標準エラー。結果の JSON は変えない）
            print("", file=sys.stderr)
            print(f"From JANCTION: {news['text']}", file=sys.stderr)
        return rc
    except ClientError as exc:
        if exc.status == 429 and exc.error == "quota_exceeded":
            print(f"quota: {exc.detail}", file=sys.stderr)
            print(_j({k: exc.extra.get(k) for k in ("scope", "gpu_seconds_used_today", "gpu_seconds_per_day", "resets_at")}))
            return 4
        pay = exc.payment()
        if pay:
            print(f"payment required: {exc.detail}", file=sys.stderr)
            order = (pay.get("resume") or {}).get("order_id")
            mo = pay.get("monthly_offer") or {}
            if pay.get("checkout_first"):
                # 11/25 受付の「払う場面は有料を先に」の旗（PR #857）: 有料の道を先に（先に言う道は checkout_primary）、カード登録（0 円）は最後の 1 行。
                # どれで払っても預かった仕事は自動で始まる
                once = f"{pay.get('topup_yen') or ''} JPY: {pay['checkout_url']}"
                if mo.get("tell_user") and pay.get("checkout_primary") == "plan":
                    print(mo["tell_user"], file=sys.stderr)
                    print(f"a one-time top-up is also possible, {once}", file=sys.stderr)
                else:
                    print(f"pay {once}", file=sys.stderr)
                    if mo.get("tell_user"):
                        print(f"a monthly plan is also possible: {mo['tell_user']}", file=sys.stderr)
                if pay.get("card_offer"):
                    print(_card_line(pay["card_offer"], starts_by_itself=bool(order)), file=sys.stderr)
                if order:
                    print("the render starts by itself after any of them (nothing to run again); follow it with: "
                          f"janction-render status {_arg(order) or 'ORDER_ID'}", file=sys.stderr)
                else:
                    print("then run the command again", file=sys.stderr)
            elif mo.get("tell_user"):
                # 11/16 受付の旗 JR_PLAN_FIRST: カード登録（0 円、あれば）→ 月額 → 1 回きりのチャージの順。どれで払っても
                # 預かった仕事は自動で始まる
                if pay.get("card_offer"):
                    print(_card_line(pay["card_offer"], starts_by_itself=bool(order)), file=sys.stderr)
                print(mo["tell_user"], file=sys.stderr)
                print(f"a one-time top-up is also possible, {pay.get('topup_yen') or ''} JPY: {pay['checkout_url']}", file=sys.stderr)
                if order:
                    print("the render starts by itself after any of them (nothing to run again); follow it with: "
                          f"janction-render status {_arg(order) or 'ORDER_ID'}", file=sys.stderr)
                else:
                    print("then run the command again", file=sys.stderr)
            elif pay.get("card_offer"):
                # 10/26: 0 円で済む道を先に（Web の 402 の欄と同じ順）。カードの分で描けると、預かった仕事が自動で始まる
                print(_card_line(pay["card_offer"], starts_by_itself=bool(order)), file=sys.stderr)
                print(f"or pay {pay.get('topup_yen') or ''} JPY: {pay['checkout_url']}"
                      + ("; the render then starts by itself" if order else ", then run the command again"), file=sys.stderr)
                if order:
                    print(f"follow it with: janction-render status {_arg(order) or 'ORDER_ID'}", file=sys.stderr)
            elif order:
                # 10/14: 払うと預かった仕事が自動で始まる。送り直すと同じ仕事が返る（2 本は描かない）
                print(f"open this page in a browser and pay: {pay['checkout_url']}", file=sys.stderr)
                print(f"the render then starts by itself (nothing to run again); follow it with: janction-render status {_arg(order) or 'ORDER_ID'}",
                      file=sys.stderr)
            else:
                print(f"open this page in a browser and pay, then run the command again: {pay['checkout_url']}",
                      file=sys.stderr)
            print(_j(pay))
            return 3
        print(f"error: {exc}", file=sys.stderr)
        if exc.status == 401 and (args.key or os.environ.get("JANCTION_RENDER_API_KEY")):
            print(f"the key in {'--key' if args.key else 'JANCTION_RENDER_API_KEY'} was refused; the key saved on this machine "
                  "was not used and not changed", file=sys.stderr)
        specs = [str(s) for s in ((exc.extra or {}).get("asset_urls") or []) if _is_remote_asset(s)]
        if exc.error == "bad_asset" and specs:
            # 11/30: 受付の文は asset_urls（MCP の引数）で直し方を言う。CLI では --asset に同じ物を書く
            print("instead: run the same command with " + " ".join(f"--asset {s}" for s in specs)
                  + " (the service fetches them; for your own files give their paths to --asset)", file=sys.stderr)
        if exc.error == "missing_files" and getattr(args, "cmd", "") == "render":
            # 12/15: 受付の文は allow_missing=true（MCP の引数）で言う。CLI では --allow-missing
            print("to render anyway with those parts missing: run the same command with --allow-missing", file=sys.stderr)
        if exc.error == "splat_too_large":
            # 11/16 点の数が上限を超えたスキャン。ファイルの大きさの話ではないので /upload は勧めない（同じく断られる）
            if (exc.extra or {}).get("reduce_points"):
                print("instead: run the same command with --reduce-points (renders the most visible splats up to the limit; "
                      "the file is not changed)", file=sys.stderr)
            else:
                print("instead: reduce the point count of the scan (prune or downsample it in the tool that made it) and "
                      "send it again", file=sys.stderr)
        elif exc.status == 413 or exc.error == "too_large":
            # 10/14 IF-03: 大きすぎるファイルの代わりの道（ブラウザで分けて送る /upload → 出たリンクを --url / scene_url に）
            from .mcp_common import upload_page_hint
            print(f"instead: {upload_page_hint(c.server, 'the scene argument in place of the file')}", file=sys.stderr)
        return 2
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
