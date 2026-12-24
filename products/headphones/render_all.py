# /// script
# requires-python = ">=3.11"
# dependencies = ["janction-render"]
# ///
"""Render the headphones on JANCTION Render, one set at a time.

    pip install janction-render
    python render_all.py stills        four 1080p stills
    python render_all.py clay          the exploded view in grey clay
    python render_all.py turn          360 degrees, 1920x1080
    python render_all.py turn-tall     360 degrees, 1080x1920
    python render_all.py open          the exploded view, 1920x1080
    python render_all.py open-tall     the exploded view, 1080x1920

Put xmas- in front of stills, turn, turn-tall, open or open-tall for the same headphones on the Christmas set
(christmas_tail.py). xmas-snow is the exploded view, all in snow.

A video first renders 10 frames, checks them, prints the price of the rest and stops. With --yes it goes on to the whole
video, and the 10 frames are not rendered or charged again. A free key is made on first use.
"""
import sys
from pathlib import Path

from janction_render.client import Client

HERE = Path(__file__).resolve().parent
WIDE, TALL = {"width": 1920, "height": 1080}, {"width": 1080, "height": 1920}
FILM = {"kind": "final", "samples": 128, "fps": 24, "output": "mp4"}
TURN = {**FILM, "orbit": True, "orbit_frames": 120, "orbit_elevation": 11, "orbit_distance": 0.88, "frame_start": 1, "frame_end": 120}
OPEN = {**FILM, "frame_start": 201, "frame_end": 344}
SETS = {
    "stills": {"kind": "final", "cameras": ["Hero", "Front", "Side", "Detail"], "samples": 256, "output": "png", **WIDE},
    "clay": {"kind": "final", "camera": "Wide", "frame_start": 268, "frame_end": 268, "samples": 256, "output": "png", **WIDE},
    "turn": {**TURN, **WIDE},
    "turn-tall": {**TURN, **TALL},
    "open": {**OPEN, "camera": "Wide", **WIDE},
    "open-tall": {**OPEN, "camera": "Tall", **TALL},
    "xmas-stills": {"kind": "final", "frame_start": 1, "frame_end": 4, "samples": 256, "output": "png", **WIDE},
    "xmas-snow": {"kind": "final", "frame_start": 268, "frame_end": 268, "samples": 256, "output": "png", **WIDE},
    "xmas-turn": {**FILM, "frame_start": 1, "frame_end": 120, **WIDE},
    "xmas-turn-tall": {**FILM, "frame_start": 1, "frame_end": 120, **TALL},
    "xmas-open": {**OPEN, **WIDE},
    "xmas-open-tall": {**OPEN, **TALL},
}


def scene_file(name):
    if name.startswith("xmas-"):            # the same scene, then the Christmas set over it
        path = HERE / f"scene_{name}.py"
        shot = name[len("xmas-"):].replace("-", "_")
        path.write_text((HERE / "scene.py").read_text(encoding="utf-8") + f'\n\nSHOT = "{shot}"\n' + (HERE / "christmas_tail.py").read_text(encoding="utf-8"),
                        encoding="utf-8", newline="\n")
        return path
    if name != "clay":
        return HERE / "scene.py"
    path = HERE / "scene_clay.py"           # the same scene with one grey material over everything
    path.write_text((HERE / "scene.py").read_text(encoding="utf-8") + (HERE / "clay_tail.py").read_text(encoding="utf-8"),
                    encoding="utf-8", newline="\n")
    return path


def run(client, scene_id, **params):
    job = client.submit(scene_id, **params)
    job = client.wait(job["job_id"], timeout=1800)
    if job["status"] != "done":
        sys.exit(f"{job['job_id']}: {job['status']}")
    return job


def main():
    names = [a for a in sys.argv[1:] if a in SETS]
    if len(names) != 1:
        sys.exit(__doc__)
    name, params = names[0], SETS[names[0]]
    client = Client()
    scene_id = client.upload(scene_file(name))["scene_id"]
    if params["output"] == "mp4":
        test = run(client, scene_id, **params, test="contiguous")
        print(test["final_test"]["tell_user"])
        if "--yes" not in sys.argv:
            sys.exit("Add --yes to render the whole video.")
    job = run(client, scene_id, **params)
    files = client.download(job["job_id"], HERE / "out" / name, only="mp4" if params["output"] == "mp4" else "frames")
    print(f"{job['job_id']}: {job['gpu_seconds']} GPU seconds, {job['cost'].get('final_yen')} JPY")
    print("\n".join(str(f) for f in files))


if __name__ == "__main__":
    main()
