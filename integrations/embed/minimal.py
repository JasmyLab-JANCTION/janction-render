"""Smallest working example of rendering from your own tool through JANCTION Render.

Standard library only (Python 3.7+). It uses ../jr_submit.py, the same client the Maya, Houdini and
Cinema 4D tools use. The flow is the one an integration should keep:

    key (the end user's own)  ->  upload  ->  estimate  ->  preview  ->  wait  ->  download
                                                      \\->  final only after the user agrees to the estimate

    python minimal.py scene.blend                     # a free preview of frame 1
    python minimal.py scene.blend --final 1-48        # prints the estimate and stops
    python minimal.py scene.blend --final 1-48 --yes  # the user agreed: render and download

Key: JANCTION_RENDER_API_KEY, or the key saved by an earlier run in ~/.janction-render.json.
--new-key creates one (free GPU time to start, no sign-up) tagged with --tool, and saves it there.
Never put a key in code, a public repository, a share link or a log.

--tool names your integration (letters, digits and dashes). It goes into the X-Client header and,
for keys made here, into the key's source tag, which is how JANCTION Render counts users who came
through your tool. It changes nothing about price or limits.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import jr_submit as jr  # noqa: E402

TOOL_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")


def new_key(server: str, tool: str) -> jr.Connection:
    """POST /v1/keys with the tool as the source tag, saved to the config file (not printed)."""
    path = jr.default_config_path()
    conn = jr.Connection(server, "", client=tool, config_path=path)
    doc = jr._json(conn, "POST", "/v1/keys", {"label": tool, "source": tool}, auth=False)
    key = str(doc.get("api_key") or "")
    if not key:
        raise jr.JRError("bad_response", "POST /v1/keys returned no api_key")
    cfg = jr.read_config(path)
    cfg.update({"server": server, "api_key": key})
    jr.write_config(path, cfg)
    conn.api_key = key
    print("new key saved to", path)
    return conn


def frames_of(text: str) -> tuple:
    a, _, b = text.partition("-")
    return int(a), int(b or a)


def report_failure(view: dict) -> None:
    f = view.get("failure") or {}
    print("failed:", f.get("code") or view.get("error"))
    if f.get("recommended_action"):
        print("what to do:", f["recommended_action"])
    print("retry the same input:", "may help" if f.get("retryable") else "will fail the same way")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render a scene through JANCTION Render from your own tool")
    ap.add_argument("scene", help=".blend, .py (bpy script), .glb/.gltf, .fbx, .obj, .usd*")
    ap.add_argument("--tool", default="embed-example", help="your integration's name (source tag)")
    ap.add_argument("--final", metavar="START-END", help="frames of a final render (estimate first)")
    ap.add_argument("--yes", action="store_true", help="the user agreed to the final's estimate")
    ap.add_argument("--new-key", action="store_true", help="create a key for this user (tagged with --tool)")
    ap.add_argument("--out", default="janction_out")
    a = ap.parse_args(argv)
    if not TOOL_RE.match(a.tool):
        ap.error("--tool: 3-40 lowercase letters, digits and dashes")

    server = (os.environ.get("JANCTION_RENDER_SERVER") or jr.DEFAULT_SERVER).rstrip("/")
    conn = new_key(server, a.tool) if a.new_key else jr.ensure_key(server=server, client=a.tool)

    scene = jr.upload(a.scene, conn=conn)
    print("scene", scene["scene_id"], "(reused)" if scene.get("reused") else "")
    if scene.get("missing_references"):
        print("files the scene names but were not sent (send them as assets):", scene["missing_references"])

    if a.final:
        start, end = frames_of(a.final)
        body = {"scene_id": scene["scene_id"], "kind": "final", "frame_start": start, "frame_end": end}
        est = jr.estimate(body, conn)
        price = est.get("pricing") or {}
        decision = est.get("decision") or {}
        print("time:", est.get("human"))
        print("price:", price.get("en") or (est.get("cost") or {}).get("estimated_yen"))
        if not decision.get("can_execute", True):
            print("cannot run yet:", decision.get("blocking_reasons"), decision.get("required_actions"))
            return 1
        if not a.yes:
            print("not rendered: show the time and price to the user and run again with --yes once they agree")
            return 0
        if est.get("estimate_id"):
            body["estimate_id"] = est["estimate_id"]   # holds the price the user agreed to (valid for an hour)
    else:
        body = {"scene_id": scene["scene_id"], "kind": "preview", "frames": [1]}

    job = jr.submit(body, conn)
    print("job", job["job_id"], job.get("status"))
    view = jr.wait(job["job_id"], conn=conn, timeout_s=3600,
                   on_progress=lambda v: print(" ", jr.status_line(v)))
    if view.get("status") != "done":
        report_failure(view)
        return 1
    paths = jr.download(job["job_id"], a.out, conn=conn)
    print("gpu seconds:", view.get("gpu_seconds"))
    for p in paths:
        print("saved", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
