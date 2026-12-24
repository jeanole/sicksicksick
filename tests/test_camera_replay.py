"""tools/camera_replay.py: the recognition run again on kept pictures (here: drawn ones)."""

import json
import os
import sys

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import camera_replay as R  # noqa: E402

S = 0.25   # mm per pixel of the drawn pictures


def drawn(tmp_path, name, at=None, turn=0.0, frame=False):
    """A table of 800 x 600 pixels; AT (mm from its middle, y up): a plate of 40 x 60 mm there."""
    rng = np.random.RandomState(3)
    img = np.clip(rng.normal(150, 3, (600, 800, 3)), 0, 255).astype(np.uint8)
    img[:, :, 1] += 40
    if at is not None:
        box = ((400 + at[0] / S, 300 - at[1] / S), (40 / S, 60 / S), -turn)
        cv2.fillPoly(img, [np.int32(np.rint(cv2.boxPoints(box)))], (70, 70, 70), lineType=cv2.LINE_AA)
        if frame:
            cv2.polylines(img, [np.int32(np.rint(cv2.boxPoints(box)))], True, (60, 60, 255), 2, lineType=cv2.LINE_AA)
    cv2.imwrite(str(tmp_path / name), img)
    return name


def a_set(tmp_path):
    drawn(tmp_path, "empty.png")
    drawn(tmp_path, "a1.png", (10.0, -5.0), 12.0)
    drawn(tmp_path, "a2.png", (10.0, -5.0), 12.0)
    drawn(tmp_path, "a3.png", (10.0, -5.0), 12.0, frame=True)
    spec = {"what": "drawn", "sets": [{"name": "drawn", "kind": "plate", "plate": [40, 60], "mm_per_px": S, "empty": "empty.png",
                                       "frame": [40, 60],
                                       "looks": [{"picture": "a1.png", "group": "A"}, {"picture": "a2.png", "group": "A"},
                                                 {"picture": "a3.png", "group": "A", "red": True, "off": "a1.png"}]}]}
    path = tmp_path / "set.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return str(path)


def test_finds_the_drawn_plate_and_compares_runs(tmp_path, capsys):
    path, saved = a_set(tmp_path), str(tmp_path / "before.json")
    assert R.main([path, "--save", saved]) == 0
    out = capsys.readouterr().out
    assert "found in 3 of 3 pictures" in out and "group A, 2 pictures of the unmoved part" in out
    rows = json.load(open(saved, encoding="utf-8"))["rows"]
    first = rows[0]
    assert first["found"] and abs(first["x"] - 10.0) < 0.3 and abs(first["y"] + 5.0) < 0.3 and abs(first["angle"] - 12.0) < 0.5
    frames = [r for r in rows if r["way"].startswith("fr-") and r["found"]]
    assert frames and all(abs(r["from_part"][0]) < 1.0 and abs(r["from_part"][1]) < 1.0 for r in frames)

    assert R.main([path, "--against", saved, "--no-red"]) == 0
    again = capsys.readouterr().out.split("against")[-1]
    assert "LOST" not in again and "MOVED" not in again and "time:" in again

    # Where the part is no longer found, or found elsewhere, it is told; a lost part is exit code 1.
    before = json.load(open(saved, encoding="utf-8"))
    before["rows"][1]["x"] += 1.0
    json.dump(before, open(saved, "w", encoding="utf-8"))
    assert R.main([path, "--against", saved, "--no-red"]) == 0
    assert "MOVED" in capsys.readouterr().out
    drawn(tmp_path, "a2.png")   # the plate taken away
    assert R.main([path, "--against", saved, "--no-red"]) == 1
    assert "LOST" in capsys.readouterr().out


def test_each_way_by_itself(tmp_path, capsys):
    assert R.main([a_set(tmp_path), "--each", "--no-red"]) == 0
    out = capsys.readouterr().out
    for way in ("station", "outline", "patch", "contrast", "edges"):
        assert "drawn, %s: found in" % way in out


def test_a_kept_report_has_all_the_replay_needs(tmp_path, capsys):
    """An action on the (simulated) machine, its pictures kept: the report beside them is enough to run it again."""
    import glob

    from test_camera import PLATE, load_first, login, make_env

    env, close = make_env(tmp_path, "head")
    try:
        st = env["station"]
        st.keep_pictures = "all"
        c = login(env["client"])
        env["scene"].place_plate(PLATE[0], PLATE[1], cx=9, cy=-6, angle=8)
        load_first(env, c)
        assert c.post("/api/camera/calibrate").status_code == 200
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200 and r.json()["converged"], r.text
        report = glob.glob(os.path.join(st.picture_dir, "*-auto-align-ok.json"))[0]
    finally:
        close()
    info = json.load(open(report, encoding="utf-8"))
    rp = info["replay"]
    assert info["version"] and rp["calibration"]["h"] and rp["template"]["plate_width_mm"] == PLATE[0] and rp["field"]
    assert rp["looks"] and len(rp["looks"]) == r.json()["steps"] + 1   # every reading of the frame, with its numbers
    first = rp["looks"][0]
    assert first["pictures"]["off"] in rp["h"] and first["pictures"]["on"] in info["pictures"]
    assert {"cx", "cy", "long", "short", "angle"} <= set(first["frame"]) and first["frame_wanted"] and "dx" in first["correction"]
    assert rp["looks"][-1]["ok"] and rp["looks"][-1]["off_by"]["mm"] <= 0.15

    assert R.main([report]) == 0
    out = capsys.readouterr().out
    assert "machine" in out and "part at" in out and "frame at" in out and "found in" in out
    rows = [ln for ln in out.splitlines() if " station " in ln]
    assert rows and "NOT FOUND" not in rows[0]
    x, y = float(rows[0].split(" x ")[1].split()[0]), float(rows[0].split(" y ")[1].split()[0])
    assert abs(x - 9) < 0.6 and abs(y + 6) < 0.6
