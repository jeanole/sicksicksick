# Idea: fixed markers round the part (not built yet)

Noted 2026-12-23, to come back to. The program does **not** read these markers yet; until then the
printed sheet is only a matt green underlay.

## What for

Eight markers stay on the table, round the free area the part lies in. In every picture they could tell:

- whether the camera was knocked (today only checked for a camera on the housing, not on the head);
- whether the head stands at another height than when calibrating, and by how much the scale differs: allowed for
  instead of a wrong size;
- whether the underlay lies tilted to the camera;
- the height, instead of the two red focus dots. In the logs of 2026-12-23 those read 18 to 23 mm out of focus, which
  is hardly right.

They do not help against reflections on the steel, nor tell which way round a plate lies (its hole does).

## Why only at the edge

Lines under the part end at its outline and look like edges. The picture of the empty field takes them out only while
the camera stands exactly as before; on the head it moves with the column.

## The sheet

- `unterlage-gruen-A4.pdf`: green all over, on white film or paper. `unterlage-nur-marken-A4.pdf`: markers alone, for
  matt green film. `make_underlay.py` draws both.
- A4 landscape. ArUco `DICT_4X4_250`, numbers 100 to 107 (left to right, top to bottom, the middle left out), side
  15 mm, outer edge 9 mm from the sheet's edge. Not `DICT_4X4_50`, which the calibration sheet and the desk sheet
  use: `find_sheet` does not see these, so a calibration sheet can lie on top.
- Print at 100 %, check the 100 mm ruler. Matt, **no PVC** (it gives off hydrogen chloride when the laser hits it).

## Checked so far

Only calculated, not printed and not on the machine: the sheet drawn into one real picture of the empty field and
seven with a plate on green paper. All eight markers are read at 1600 x 1200; the plate's place differs by less than
0.01 mm from the same picture with plain green.

## To build

1. Teach: with the calibration, keep where each marker lies in the field (mm).
2. Every measurement: find the markers in the picture without red light; from at least four, spread out, the matrix
   pixel -> mm anew. Fewer: as today, with a log line.
3. The markers lie on the underlay, the part's face is higher by its thickness: allow for it.
4. Height and tilt from the markers: needs the lens (focal length, distortion), or one calibration at two heights.
5. A note when height or tilt is out of tolerance, one short line, in place of the focus dots' note.
6. Leave the markers' places out of the search for the part, and refuse nothing when a part covers some.

Worth it when the logs show that height or camera place vary: compare `scale` and the calibration check over some weeks.
