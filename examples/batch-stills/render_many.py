"""Render every camera (and every variant .blend) of an archviz or product scene on JANCTION Render, in parallel.

Keep your .blend files and your pipeline as they are. This script only uses the public API:

    pip install janction-render
    python render_many.py house.blend                      # every camera in the scene
    python render_many.py house.blend --cameras "Living,Kitchen,Bath"
    python render_many.py option_a.blend option_b.blend --max-yen 2000 --yes
    python render_many.py house_day.blend house_night.blend --frame 1 --out renders
    python render_many.py renderset_split/*.blend --active-camera   # one file per Renderset context or Photographer camera

What it does
- Uploads each .blend once (a file already uploaded is not sent again), then reads its cameras (no GPU time).
- Renders with the file's own resolution, samples, engine and color management (settings='scene'); pass
  --service-settings to use the service defaults instead.
- --active-camera renders only each file's active camera: for files split by Renderset (renderset_split_by_context.py)
  or exported per camera by Photographer's render queue.
- Groups up to 8 cameras per job (one job renders the same frame from each camera) and runs 4 jobs at a time,
  the parallel limit of a paid key, so hundreds of views finish in a fraction of the one-by-one time.
- Estimates the whole batch first and stops before it if the total is over --max-yen (asks unless --yes).
- Every job has a fixed idempotency key: running the script again after a stop or a crash does not render or charge
  twice. Cameras already saved (listed in renders/render_many.done.json) are skipped; only missing or failed ones are sent again.
- Saves each image as <out>/<file name>/<camera name>.png (the file's own format), so jobs never overwrite each other.
  A camera counts as done only when its image is on disk; otherwise the next run fetches it again (no second render or charge).
- If the balance runs out it stops cleanly and prints the payment link; nothing is paid or switched on for you.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from janction_render.client import Client, ClientError

PARALLEL = 4            # paid keys run up to 4 jobs at once; more only queue behind your own jobs
CAMERAS_PER_JOB = 8     # the most cameras one job renders


def scene_info(c: Client, scene_id: str) -> tuple[list[str], str]:
    """The scene's cameras and its active camera. Reading the scene (no GPU time) also lets settings='scene' use its values."""
    j = c.submit(scene_id, kind="info")
    if j["status"] != "done":
        j = c.wait(j["job_id"], timeout=600)
    info = j.get("info") or {}
    return [cam["name"] for cam in info.get("cameras", []) if cam.get("name")], str(info.get("active_camera") or "")


def file_name(camera: str) -> str:
    """A camera name as a file name (no path separators or characters Windows refuses)."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", camera).strip(" .") or "camera"


def save_by_camera(c: Client, job_id: str, done: dict, cameras: list[str], folder: Path) -> list[str]:
    """Download one job into a scratch folder and save each image as <camera>.<ext> in folder. Returns the cameras saved.
    Every job names its images frame_0001.png, frame_0002.png...; the job's camera_files says which is which camera."""
    files = done.get("camera_files") or {}
    folder.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        got = {p.name: p for p in c.download(job_id, tmp, only="frames") or [] if Path(p).is_file()}
        for cam in cameras:
            name = files.get(cam)
            if name is None and len(cameras) == 1 and len(got) == 1:
                name = next(iter(got))                  # one camera, one image (--active-camera)
            src = got.get(name or "")
            if src is None:
                continue
            shutil.copyfile(src, folder / (file_name(cam) + src.suffix))
            saved.append(cam)
    return saved


def job_key(sha: str, cams: list[str], frame: int, attempt: int) -> str:
    raw = f"{sha}|{','.join(cams)}|{frame}|{attempt}"
    return "batch-stills-" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blend", nargs="+", type=Path)
    ap.add_argument("--cameras", default="", help="comma-separated camera names (default: every camera in each file)")
    ap.add_argument("--frame", type=int, default=1)
    ap.add_argument("--out", type=Path, default=Path("renders"))
    ap.add_argument("--max-yen", type=int, default=0, help="stop before starting if the estimate is over this (0 = ask)")
    ap.add_argument("--yes", action="store_true", help="do not ask before starting")
    ap.add_argument("--attempt", type=int, default=0, help="raise to force fresh renders of failed jobs with the same inputs")
    ap.add_argument("--active-camera", action="store_true", help="render only each file's active camera (Renderset/Photographer splits)")
    ap.add_argument("--service-settings", action="store_true", help="use the service's resolution and samples, not the file's")
    a = ap.parse_args()
    c = Client(client="batch-stills")
    manifest = a.out / "render_many.done.json"        # cameras already saved, per file (skipped on the next run)
    done_map: dict[str, list[str]] = json.loads(manifest.read_text()) if manifest.exists() else {}
    lock = threading.Lock()

    # 1. upload once per file, list the cameras, build the jobs (skip images already on disk)
    jobs: list[dict] = []
    for blend in a.blend:
        up = c.upload(blend)
        sid, sha = up["scene_id"], up["sha256"]
        all_cams, active = scene_info(c, sid)
        if a.active_camera:
            cams = [active] if active else []
        else:
            cams = [x.strip() for x in a.cameras.split(",") if x.strip()] or all_cams
        if not cams:
            print(f"{blend.name}: no cameras found", file=sys.stderr)
            continue
        folder = a.out / blend.stem
        todo = [cam for cam in cams if cam not in done_map.get(f"{blend.name}@{a.frame}", [])]
        for i in range(0, len(todo), CAMERAS_PER_JOB):
            group = todo[i:i + CAMERAS_PER_JOB]
            jobs.append({"blend": blend.name, "scene_id": sid, "cameras": group, "folder": folder,
                         "key": job_key(sha, group, a.frame, a.attempt),
                         "send": {} if a.active_camera else {"cameras": group}})
        print(f"{blend.name}: {len(cams)} cameras, {len(todo)} to render")
    if not jobs:
        print("nothing to render")
        return 0

    # 2. estimate the whole batch from one job of each file, then confirm
    look = {} if a.service_settings else {"settings": "scene"}     # keep the file's resolution, samples and engine
    per_file: dict[str, float] = {}
    for j in jobs:
        if j["scene_id"] not in per_file:
            e = c.estimate(j["scene_id"], kind="final", frame_start=a.frame, frame_end=a.frame, **j["send"], **look)
            cost = e.get("cost") or {}
            per_file[j["scene_id"]] = float(cost.get("list_price_yen") or cost.get("charged_yen") or 0) / max(1, len(j["cameras"]))
    total = sum(per_file[j["scene_id"]] * len(j["cameras"]) for j in jobs)
    n_img = sum(len(j["cameras"]) for j in jobs)
    print(f"{n_img} images in {len(jobs)} jobs, about {total:,.0f} JPY; balance {c.me().get('balance_yen', '?')} JPY")
    if a.max_yen and total > a.max_yen:
        print(f"over --max-yen {a.max_yen}; nothing started")
        return 2
    if not a.yes and input("start? [y/N] ").strip().lower() != "y":
        return 0

    # 3. submit and wait, 4 at a time; the idempotency key makes a re-run pick up the same jobs
    def run(j: dict) -> tuple[dict, list[str], str]:
        try:
            r = c.submit(j["scene_id"], kind="final", frame_start=a.frame, frame_end=a.frame, **j["send"], **look,
                         idempotency_key=j["key"], max_yen=int(per_file[j["scene_id"]] * len(j["cameras"]) * 3) + 10)
        except ClientError as exc:
            pay = exc.payment()
            if pay:
                return j, [], "payment:" + str(pay.get("checkout_url") or "")
            return j, [], f"error: {exc}"
        done = c.wait(r["job_id"], timeout=6 * 3600)
        if done["status"] != "done":
            return j, [], f"{done['status']}: {(done.get('failure') or {}).get('reason') or done.get('error') or ''}"[:200]
        saved = save_by_camera(c, r["job_id"], done, j["cameras"], j["folder"])
        if saved:
            with lock:
                done_map.setdefault(f"{j['blend']}@{a.frame}", []).extend(saved)
                a.out.mkdir(parents=True, exist_ok=True)
                manifest.write_text(json.dumps(done_map, indent=1))
        missing = [cam for cam in j["cameras"] if cam not in saved]
        if missing:
            return j, saved, f"not saved: {', '.join(missing)} (run again to fetch them; no second render)"
        return j, saved, "ok"

    t0, ok, failed, pay = time.time(), 0, [], ""
    with ThreadPoolExecutor(PARALLEL) as pool:
        futs = [pool.submit(run, j) for j in jobs]
        for f in as_completed(futs):
            j, saved, res = f.result()
            ok += len(saved)
            if res == "ok":
                pass
            elif res.startswith("payment:"):
                pay = res[8:]
                failed.append((j, "balance ran out"))
            else:
                failed.append((j, res))
            print(f"[{ok}/{n_img}] {j['blend']} {','.join(j['cameras'])}: {res if res != 'ok' else 'saved'}")
    print(f"done: {ok}/{n_img} images in {time.time() - t0:,.0f} s -> {a.out}")
    if pay:
        print(f"The balance ran out. Top up here, then run the same command again (finished images are skipped): {pay}")
    if failed:
        print(f"{len(failed)} job(s) not finished; run the same command again to retry only those"
              " (add --attempt 1 if the same inputs failed and you changed nothing)")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
