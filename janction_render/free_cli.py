"""Free Render（https://freerender.janction.jp）をターミナルから使う: `janction-render free …`（12/22、docs/157）。

有料の側（`janction-render preview` / `render`）とは別のサーバー・別のアカウント:
- つなぐのはブラウザ（OAuth、PKCE）。API キーは無い。有料の側の鍵（~/.janction-render.json）は作らない・読まない・送らない
- できることは画面と同じ「静止画 1 枚」。無料の GPU 秒・上限・列も画面と同じで、ここから増やす道は無い
- 札は ~/.janction-free-render.json に、持ち主だけが読める形で置く（30 日で切れる）。`free logout` で受付の側も使えなくする

受付がまだ開けていない間（設定 agents_on が 0）は、そう言って画面の場所を出す。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.server
import importlib.util
import json
import os
import secrets
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import requests

from . import __version__
from .client import ClientError, network_blocked, trace_blend_assets, write_private

NAME = "Free Render"
DEFAULT_SERVER = "https://freerender.janction.jp"
ENV = "JANCTION_FREE_RENDER_SERVER"
TOKEN_FILE = Path.home() / ".janction-free-render.json"
LOGIN_WAIT_S = 600.0
POLL_S = 2.0
LOST_MAX = 10               # 状態が続けて読めないのを、何回まで待つか（回線の切れ・受付の入れ替え。描画は受付の側で続いている）
ACTIVE = ("queued", "running", "finalizing")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
PICTURES = (".png", ".jpg", ".jpeg")


def _put(text: str, stream: Any) -> None:
    """1 行出す。出力先の文字の表に無い字（西欧の設定のパイプに日本語の名前、など）があっても、描けた後で止まらない。"""
    try:
        print(text, file=stream, flush=True)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        print(text.encode(enc, "backslashreplace").decode(enc), file=stream, flush=True)


def _say(text: str) -> None:
    _put(text, sys.stderr)


# ------------------------------------------------------------------ 受付とのやりとり

def server() -> str:
    """向き先。札を平文で流さないよう、https か手元（ループバック）だけ。"""
    s = (os.environ.get(ENV) or DEFAULT_SERVER).strip().rstrip("/")
    if _safe(s):
        return s
    raise ClientError(0, "bad_server_url", f"{ENV} must be an https address, got {s!r}")


def _safe(srv: str) -> bool:
    u = urlsplit(srv)
    return bool((u.scheme == "https" and u.hostname) or (u.scheme == "http" and u.hostname in LOOPBACK))


class Http:
    """受付への口。転送は追わない（札を別の場所へ連れて行かない）。"""

    def __init__(self, srv: str, token: str = "") -> None:
        self.server, self.token = srv, token
        self.s = requests.Session()
        self.s.headers.update({"X-PG": "1", "User-Agent": f"janction-render/{__version__} free"})
        self.s.auth = self._auth        # 自分で付ける（付けないと、~/.netrc の内容が Authorization を上書きする）

    def _auth(self, r: requests.PreparedRequest) -> requests.PreparedRequest:
        if self.token:
            r.headers["Authorization"] = f"Bearer {self.token}"
        return r

    def call(self, method: str, path: str, timeout: Any = (10, 60), **kw: Any) -> requests.Response:
        try:
            r = self.s.request(method, self.server + path, timeout=timeout, allow_redirects=False, **kw)
        except requests.RequestException as exc:
            host = urlsplit(self.server).hostname or self.server
            if network_blocked(exc):
                raise ClientError(0, "network_blocked", f"this environment does not allow connections to {host}; allow that host, or use {self.server}/app") from None
            raise ClientError(0, "server_unreachable", f"could not reach {host} ({type(exc).__name__}); check your network and {self.server}/status") from None
        if r.status_code < 300:
            return r
        try:
            j = r.json()
        except ValueError:
            j = {}
        j = j if isinstance(j, dict) else {}
        if r.status_code >= 500 and not j.get("error"):
            raise ClientError(r.status_code, "server_unreachable", f"{NAME} is not answering right now (HTTP {r.status_code}); try again in a minute, or see {self.server}/status")
        raise ClientError(r.status_code, str(j.get("error") or r.status_code), str(j.get("detail") or j.get("error_description") or r.reason or ""), extra=j)


# ------------------------------------------------------------------ 札

def _read() -> dict[str, Any]:
    try:
        d = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _load(srv: str) -> dict[str, Any]:
    d = _read()
    try:
        ok = d["server"] == srv and str(d["token"]).startswith("jrt_") and float(d["expires_at"]) > time.time()
    except (KeyError, TypeError, ValueError):
        ok = False
    return d if ok else {}


def _signed_in() -> Http:
    srv = server()
    d = _load(srv)
    if not d:
        raise ClientError(401, "sign_in_required", "connect this terminal first: janction-render free login")
    return Http(srv, d["token"])


def _forget() -> bool:
    try:
        TOKEN_FILE.unlink()
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ つなぐ（OAuth、ループバックか貼り付け）

class _Loopback(http.server.ThreadingHTTPServer):
    """ブラウザの戻り先。1 接続 1 スレッド＝何も送ってこない先回りの接続があっても、本物の戻りを待たせない。"""
    daemon_threads = True
    allow_reuse_address = allow_reuse_port = False      # 使っている番号を、ほかのプログラムが重ねて取れないように
    timeout = 1.0

    def __init__(self, state: str) -> None:
        super().__init__(("127.0.0.1", 0), _Callback)
        self.state = state
        self.got: Optional[dict[str, str]] = None


class _Callback(http.server.BaseHTTPRequestHandler):
    timeout = 10.0

    def do_GET(self) -> None:  # noqa: N802 — http.server の決まりの名前
        u = urlsplit(self.path)
        got = _answer(u.query, self.server.state) if u.path == "/callback" else None  # type: ignore[attr-defined]
        if got is None:
            self.send_error(404)
            return
        ja = (self.headers.get("Accept-Language") or "").lower().startswith("ja")
        ok = "code" in got
        text = (("つながりました。ターミナルに戻ってください。" if ok else "つないでいません。") if ja else
                ("Connected. Go back to your terminal." if ok else "Not connected."))
        body = (f'<!doctype html><meta charset="utf-8"><title>{NAME}</title><p style="font:18px system-ui;text-align:center;margin-top:20vh">{text}</p>').encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        self.server.got = got  # type: ignore[attr-defined]

    def log_message(self, *a: Any) -> None:      # 受け取った符号を画面に出さない
        pass


def _answer(query: str, state: str) -> Optional[dict[str, str]]:
    """戻ってきた引数。合い札（state）が違えば None（よそから来た返事を受けない）。"""
    q = {k: v[0] for k, v in parse_qs(query).items() if v}
    if not hmac.compare_digest(q.get("state", "").encode(), state.encode()):
        return None
    if q.get("code"):
        return {"code": q["code"]}
    return {"error": q.get("error") or "no_code"}


def _open_browser(url: str) -> bool:
    """この機械でブラウザを開けるか。SSH の先や画面の無い Linux では開かない（文字のブラウザが端末を奪うため）。"""
    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"):
        return False
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and "microsoft" not in os.uname().release.lower():
        return False
    try:
        return bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001 — 開けなければ貼り付けで
        return False


def _wait_callback(srv: _Loopback) -> dict[str, str]:
    end = time.monotonic() + LOGIN_WAIT_S
    while srv.got is None and time.monotonic() < end:
        srv.handle_request()
    return srv.got or {"error": "timeout"}


def _paste(state: str) -> dict[str, str]:
    if not sys.stdin.isatty():
        raise ClientError(0, "no_terminal", "run this in your own terminal: janction-render free login --paste")
    _say("After you press Connect, the browser shows a page that does not load. Copy its whole address and paste it here.")
    for _ in range(3):
        print("address: ", end="", file=sys.stderr, flush=True)      # 標準出力には出さない（--json の答えを汚さない）
        got = _answer(urlsplit(input().strip()).query, state)
        if got is not None:
            return got
        _say("that is not the address from this sign-in; it starts with http://127.0.0.1")
    return {"error": "no_code"}


def login(paste: bool) -> dict[str, Any]:
    srv = server()
    http_ = Http(srv)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    with _Loopback(state) as back:
        redirect = f"http://127.0.0.1:{back.server_port}/callback"
        try:
            reg = http_.call("POST", "/register", json={"client_name": "janction-render CLI", "redirect_uris": [redirect], "token_endpoint_auth_method": "none",
                                                        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]}).json()
        except ClientError as exc:
            if exc.status == 404:
                raise ClientError(404, "not_open", f"{NAME} does not take the terminal yet; use the page: {srv}/app") from None
            raise
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        url = f"{srv}/authorize?" + urlencode({"response_type": "code", "client_id": reg["client_id"], "redirect_uri": redirect, "code_challenge": challenge,
                                               "code_challenge_method": "S256", "state": state, "scope": "render", "resource": srv + "/mcp"})
        opened = not paste and _open_browser(url)
        _say(("Your browser opens this page; sign in and press Connect:" if opened else "Open this page, sign in and press Connect:") + f"\n  {url}")
        got = _wait_callback(back) if opened else _paste(state)
    if "code" not in got:
        raise ClientError(0, got["error"], "not connected" if got["error"] == "access_denied" else "the sign-in did not finish; run it again (or with --paste)")
    tok = http_.call("POST", "/token", data={"grant_type": "authorization_code", "code": got["code"], "redirect_uri": redirect, "client_id": reg["client_id"],
                                             "code_verifier": verifier, "resource": srv + "/mcp"}).json()
    write_private(TOKEN_FILE, json.dumps({"server": srv, "token": tok["access_token"], "client_id": reg["client_id"],
                                          "expires_at": time.time() + float(tok.get("expires_in") or 0)}))
    return account(Http(srv, tok["access_token"]))


def logout() -> bool:
    """この端末の札を消し、受付の側でも使えなくする。受付に届かなくても、手元の札は消す。

    知らせる先は、札を出した受付（札と一緒に書いてある）。今の向き先（環境変数）が別の所でも、そちらには札を見せない。"""
    d = _read()
    srv, tok = str(d.get("server") or ""), str(d.get("token") or "")
    if tok.startswith("jrt_") and _safe(srv):
        try:
            Http(srv).call("POST", "/revoke", data={"token": tok, "client_id": str(d.get("client_id") or "")})
        except ClientError:
            _say(f"could not reach the service; you can also remove this terminal at {srv}/app")
    return _forget()


# ------------------------------------------------------------------ 描く

def account(h: Http) -> dict[str, Any]:
    return h.call("GET", "/pg/api/agent").json()


def _when(seconds: Optional[float]) -> str:
    m = max(1, round(float(seconds or 0) / 60))
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def _summary(acc: dict[str, Any]) -> str:
    g = acc["gpu_seconds"]
    line = f"{g['usable_now']} GPU seconds to use now (up to {g['per_render_max']} per render)"
    if g.get("next_free_in_s"):
        line += f"; {g['next_free_s']} more in {_when(g['next_free_in_s'])}"
    fhd = (acc.get("limits") or {}).get("full_hd")
    if fhd:
        line += f"\nFull HD (--size {fhd['size']}): {fhd['left_today']} of {fhd['per_day']} left today"
    return line + (f"\n{acc['use_of_renders']}" if acc.get("use_of_renders") else "")


def _scene_file(path: str, anyway: bool, max_mb: int) -> Path:
    p = Path(path).expanduser()
    if not p.is_file():
        raise ClientError(0, "file_not_found", f"no such file: {path}")
    if p.suffix.lower() != ".blend":
        raise ClientError(0, "unsupported", f"{NAME} takes .blend files. For glb, fbx, usd, obj or a bpy script: janction-render preview \"{path}\"")
    mb = p.stat().st_size / 1e6
    if mb > max_mb:
        raise ClientError(0, "too_large", f"{p.name} is {mb:.0f} MB; {NAME} takes up to {max_mb} MB. For larger scenes: janction-render preview \"{path}\"")
    if not anyway:
        if importlib.util.find_spec("blender_asset_tracer") is None:        # uvx で素のまま動かしたとき。黙って飛ばさない
            _say("note: this install cannot look for textures outside the .blend. Pack them first (File > External Data > Pack Resources), "
                 "or install janction-render[blend] to have them checked")
        try:
            found, missing = trace_blend_assets(p)
        except Exception:  # noqa: BLE001 — 調べられないだけなら、そのまま送る
            found, missing = [], []
        names = [Path(n).name for n, _ in found] + [Path(str(m).split(" (")[0]).name for m in missing]
        if names:       # 送れるのは .blend 1 つだけ。絵の抜けた 1 枚に無料の秒を使わせない
            more = f" and {len(names) - 3} more" if len(names) > 3 else ""
            raise ClientError(0, "not_packed", f"this scene uses files that are not inside the .blend ({', '.join(names[:3])}{more}). In Blender: File > External Data > "
                                               "Pack Resources, save, and run again (or add --anyway to render without them)")
    return p


def _upload(h: Http, p: Path) -> str:
    size = p.stat().st_size
    _say(f"sending {p.name} ({size / 1e6:.1f} MB)")
    with p.open("rb") as fh:
        r = h.call("POST", "/pg/api/scenes", timeout=(10, 600), data=fh if size else b"",
                   headers={"X-File-Name": quote(p.name), "Content-Type": "application/octet-stream"})
    return r.json()["scene_id"]


def _check_out(out: str) -> None:
    """保存できない先を、無料の秒を使う前に断る。"""
    p = Path(out).expanduser() if out else Path()
    picture = p.suffix.lower() in PICTURES
    if (picture and p.is_dir()) or (p.suffix and not picture and not p.is_dir() and not out.endswith(("/", "\\"))):
        raise ClientError(0, "bad_out", f"--out takes a .png or .jpg file, or a folder (end a new folder with /); got {out}")
    here = p.parent if picture else p
    while not here.exists() and here != here.parent:
        here = here.parent
    if not here.is_dir() or not os.access(here, os.W_OK):
        raise ClientError(0, "cannot_write", f"cannot write to {here}; choose another place with --out")


def _out_path(out: str, stem: str, fmt: str) -> tuple[Path, str]:
    """(保存先, 形)。--out はファイルかフォルダ。名前を書かなければ、今のフォルダに、ある物を上書きしない名前で。"""
    p = Path(out).expanduser() if out else Path()
    if out and p.suffix.lower() in PICTURES:
        return p, "png" if p.suffix.lower() == ".png" else "jpg"
    for n in range(1, 1000):
        q = p / (f"{stem}.{fmt}" if n == 1 else f"{stem}-{n}.{fmt}")
        if not q.exists():
            return q, fmt
    raise ClientError(0, "bad_out", f"no free file name in {p}")


def _follow(h: Http, job_id: str, timeout: float) -> dict[str, Any]:
    """終わるまで見る。変わったときだけ 1 行出す。"""
    end, last, lost = time.monotonic() + timeout, "", 0
    while True:
        try:
            v = h.call("GET", f"/pg/api/jobs/{quote(job_id, safe='')}").json()
        except ClientError as exc:
            lost += 1
            if not _passing(exc) or lost > LOST_MAX or time.monotonic() >= end:
                raise
            time.sleep(max(POLL_S, min(30.0, float(exc.extra.get("retry_after_s") or 0))))
            continue
        lost = 0
        if v["status"] not in ACTIVE:
            return v
        if v.get("gpu_online") is False:
            line = "the free GPU is offline right now; your place in line is kept"
        elif v["status"] == "queued" and v.get("position"):
            line = ("next in line" if v["position"] == 1 else f"in line: {v['position']}") + (f" (about {_when(v['wait_s'])})" if v.get("wait_s") else "")
        else:
            line = "rendering" if v["status"] != "queued" else "waiting for the GPU"
        if line != last:
            _say(line)
            last = line
        if time.monotonic() >= end:
            raise ClientError(0, "still_waiting", f"not finished yet. Get it later with: janction-render free get {job_id}")
        time.sleep(POLL_S)


def _passing(exc: ClientError) -> bool:
    """待てば直る見込みがあるか（受付に届かない・受付の側の不調・聞きすぎ）。"""
    return exc.error == "server_unreachable" or exc.status >= 500 or (exc.status == 429 and exc.error != "too_many_downloads")


def _save(h: Http, v: dict[str, Any], out: str, stem: str, fmt: str) -> dict[str, Any]:
    if v["status"] != "done" or not v.get("image"):
        err = v.get("error") or {}
        raise ClientError(1, str(err.get("code") or v["status"]), str(err.get("reason") or f"the render is {v['status']}"))
    path, fmt = _out_path(out, stem, fmt)
    data = h.call("GET", f"/pg/api/jobs/{quote(v['job_id'], safe='')}/image?format={fmt}&download=1").content
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError as exc:
        raise ClientError(0, "cannot_write", f"could not write {path} ({exc.strerror or type(exc).__name__})") from None
    if v.get("problem"):
        _say(f"note: there is little or nothing to see in this image: {v['problem']}")
    return {"job_id": v["job_id"], "status": "done", "file": str(path), "gpu_seconds": v.get("used_s"),
            **({"problem": v["problem"]} if v.get("problem") else {})}


def render(args: argparse.Namespace) -> dict[str, Any]:
    if bool(args.scene) == bool(args.sample):
        raise ClientError(0, "bad_request", "give one .blend file, or --sample NAME")
    h = _signed_in()
    acc = account(h)
    if acc.get("use_of_renders"):       # 画面の描くボタンの下に出る 1 行と同じ
        _say(f"note: {acc['use_of_renders']}")
    if args.sample:
        stem, scene_id = args.sample, h.call("POST", "/pg/api/samples", json={"name": args.sample}).json()["scene_id"]
    else:
        p = _scene_file(args.scene, args.anyway, int(acc["limits"]["upload_mb"]))
        stem, scene_id = p.stem, _upload(h, p)
    job = h.call("POST", "/pg/api/jobs", json={"scene_id": scene_id, "size": args.size, "shape": args.shape, "samples": args.samples, "engine": args.engine}).json()
    try:
        v = _follow(h, job["job_id"], args.timeout)
    except KeyboardInterrupt:       # 止めたら受付の側も止める（無料の秒を使い続けない）
        try:
            h.call("POST", f"/pg/api/jobs/{job['job_id']}/cancel")
            _say("\ncanceled")
        except ClientError:
            _say(f"\nstill running on the service: {job['job_id']}")
        raise
    except ClientError as exc:
        raise _later(exc, job["job_id"]) from None
    try:
        return _save(h, v, args.out, stem, "jpg" if args.jpg else "png")
    except ClientError as exc:
        raise _later(exc, job["job_id"]) from None


def _later(exc: ClientError, job_id: str) -> ClientError:
    """受け取れなかっただけのとき、あとで受け取る 1 行を足す（描けなかったときは足さない）。番号は --json の答えにも入れる。"""
    exc.extra = {**exc.extra, "job_id": job_id}
    if (_passing(exc) or exc.error == "cannot_write") and "free get" not in exc.detail:
        exc.detail += f". Get the image later with: janction-render free get {job_id}"
    return exc


# ------------------------------------------------------------------ コマンド

def _fail(exc: ClientError, args: argparse.Namespace) -> int:
    """断りを 1 行と次の一手で。終わりの番号は有料の側と同じ（1 描けなかった・2 そのほか・4 無料の枠を使い切った）。"""
    code = 1 if exc.status == 1 or exc.error == "still_waiting" else 4 if exc.error in ("need_seconds", "daily_limit", "fhd_limit") else 2
    out: dict[str, Any] = {"ok": False, "error": exc.error, "message": exc.detail}
    if isinstance(exc.extra.get("job_id"), str):
        out["job_id"] = exc.extra["job_id"]
        if exc.error == "job_running":
            out["message"] += f". Wait for it with: janction-render free get {out['job_id']}"
    if exc.status == 401 and exc.error == "invalid_token":      # ほかの 401・受付が閉じている間（503）では、札を捨てない
        _forget()
        out["message"] = "this terminal is not connected any more; run: janction-render free login"
    if exc.error == "need_seconds":
        try:
            g = account(_signed_in())["gpu_seconds"]
            out["next_free_in_s"] = g.get("next_free_in_s")
        except ClientError:
            pass
    if exc.error == "fhd_limit":
        out["message"] = "today's free Full HD renders are used up. Render now with --size 720p, or in Full HD again tomorrow"
    elif code == 4:
        more = f"; more come in {_when(out['next_free_in_s'])}" if out.get("next_free_in_s") else ""
        out["message"] = (f"your free GPU seconds are used up{more} ({server()}/app). To render now on JANCTION Render, a separate paid service with free time for a "
                          "new key: janction-render preview " + (f'"{args.scene}"' if getattr(args, "scene", None) else "scene.blend"))
    if getattr(args, "json", False):
        _put(json.dumps(out, ensure_ascii=True), sys.stdout)
    else:
        _say(f"error: {out['message'] or exc.error}")
    return code


def run(_client: Any, args: argparse.Namespace) -> int:
    """入口（cli.main から）。_client は有料の側の口なので使わない＝鍵を作らない。"""
    cmd, as_json = getattr(args, "free_cmd", None), bool(getattr(args, "json", False))
    if not cmd:
        args.free_help()
        return 0
    try:
        if cmd == "login":
            out = login(args.paste)
            text = f"connected. {_summary(out)}\nnext: janction-render free render scene.blend"
        elif cmd == "logout":
            gone = logout()
            out, text = {"ok": True, "removed": gone}, "disconnected" if gone else "this terminal was not connected"
        elif cmd == "status":
            out = account(_signed_in())
            q = out["queue"]
            text = _summary(out) + f"\nin line: {q['waiting']}" + ("" if q["gpu_online"] else " (the free GPU is offline right now)")
        else:
            _check_out(args.out)
            if cmd == "get":
                h = _signed_in()
                out = _save(h, _follow(h, args.job_id, args.timeout), args.out, args.job_id, "jpg" if args.jpg else "png")
            else:
                out = render(args)
            text = f"{out['file']}  ({out['gpu_seconds'] or 0:g} GPU seconds)"
    except ClientError as exc:
        return _fail(exc, args)
    except KeyboardInterrupt:
        return 130
    _put(json.dumps(out, ensure_ascii=True) if as_json else text, sys.stdout)
    return 0


def add_parser(sub: Any) -> None:
    """`janction-render free` を足す。受付を全員に開けるまでは、--help の一覧に説明を出さない（help を渡さない）。"""
    p = sub.add_parser("free", formatter_class=argparse.RawDescriptionHelpFormatter,
                       description=f"{NAME} ({DEFAULT_SERVER}): one still image per render on a shared GPU, free.\n"
                                   "Sign in with your email in the browser; no API key, no card.",
                       epilog="  janction-render free login\n  janction-render free render scene.blend\n  janction-render free render --sample bottle --size 540p\n"
                              "  janction-render free status\n")
    p.set_defaults(fn=run, free_help=p.print_help)
    f = p.add_subparsers(dest="free_cmd")

    def cmd(name: str, text: str) -> argparse.ArgumentParser:
        s = f.add_parser(name, help=text)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="machine-readable output")
        return s

    def saving(s: argparse.ArgumentParser) -> None:
        s.add_argument("--jpg", action="store_true", help="save a JPEG instead of a PNG")
        s.add_argument("--out", default="", help="file or folder (default: this folder, named after the scene)")
        s.add_argument("--timeout", type=float, default=1800, help="seconds to wait for the image (default 1800)")

    s = cmd("login", "connect this terminal in the browser")
    s.add_argument("--paste", action="store_true", help="for a remote machine: open the page on another computer and paste the address back")
    s = cmd("render", "render one still image")
    s.add_argument("scene", nargs="?", help=".blend file with its textures packed")
    s.add_argument("--sample", choices=["bottle", "headphones", "room", "city"], help="a built-in scene instead of a file")
    s.add_argument("--size", choices=["1080p", "720p", "540p", "360p"], default="720p", help="1080p only while Full HD is listed in: janction-render free status")
    s.add_argument("--shape", choices=["16:9", "1:1", "9:16", "4:3"], default="16:9")
    s.add_argument("--samples", type=int, default=32, help="default 32; the limit is in: janction-render free status --json")
    s.add_argument("--engine", choices=["cycles", "eevee"], default="cycles")
    s.add_argument("--anyway", action="store_true", help="render even if the .blend uses files that are not packed")
    saving(s)
    s = cmd("get", "wait for an earlier render and save it")
    s.add_argument("job_id")
    saving(s)
    cmd("status", "GPU seconds left and the queue")
    cmd("logout", "disconnect this terminal")
