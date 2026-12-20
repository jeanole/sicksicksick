# Camera in the laser compartment: live view, alignment, focus check

Status: live view, alignment (plates and parts of any shape) and the focus check are built against the
simulated laser and a drawn camera picture (0.7.2, 2026-12-05). The mount was changed to **fixed on the
housing** on 2026-12-13 (0.8.16, see *Where to fix the camera*), with what that makes possible: one
empty field for every part, plates found against it, a knocked camera noticed, parts lying higher
allowed for, and the focus direction from the column's movement. **No camera exists yet: nothing of it
has run on the machine.** The check after marking and moving the height by software are designed
here, not built.

The camera is optional. `camera.source` is `off` by default; then the portal is exactly as before and
none of the buttons below exist.

## Intent

A camera (probably USB) sits in the laser compartment. In the user's words: it can see the focus
points and look whether the marking is in the right place on an object that may be at another height;
in the end the laser-camera system adjusts height and position (x, y and angle); a live view would be
good.

Decided on 2026-12-05: **alignment and focus are separate functions.** The height of the laser cannot
be adjusted by software for now (the board drives no axes, `docs/sdk-notes.md`), so the alignment never
depends on a focus measurement and never changes height. The focus function measures and tells; the
operator moves the column.

Answered on 2026-12-05:

- The machine's focus aid is **two red lights that meet at focus**. The focus check reads those.
- The camera can go on the laser head or on the housing. Decided on 2026-12-05: on the laser head.
  **Changed on 2026-12-13: on the housing** (`camera.mount: "housing"`, the default; `"head"` stays
  possible). See *Where to fix the camera*.
- The column moves by a **motor with a manual switch**; software cannot drive it without wiring.
- The parts have **different shapes**: pipes, flat marking plates, round pipe parts, condensate pots.
  So a part is found by its outline, taught by example, not only as a rectangle of a known size.

## What exists and what it constrains

- X, Y and angle of a layout can already be moved without touching the template: the alignment of
  the loaded job (`Controller.set_align` → `lmc1_SetRotateMoveParam`), shown by the red light.
  Limits: ±50 mm, ±45° (±180° for a handle, or an outline that fits one way only).
- The red light draws the frame around the layout (or its shapes). It is the only thing the laser
  can show without burning.
- No motorised axis on the laser board. The XL-BOX column moves with its own buttons.
- The packaged program is 32-bit Python 3.8 (Windows 7). OpenCV has a wheel for it
  (`opencv-python-headless`, abi3, win32) and numpy 1.24 too; whether OpenCV loads on Windows 7 is
  not confirmed. The portal must run unchanged when it does not.

## The parts

| Part | State | Needs |
| --- | --- | --- |
| 1 Live view | built | a USB camera |
| 2 Alignment (x, y, angle) | built | 1, a calibration; the template's plate size or a taught part |
| 3 Focus check (height, measure only) | built | 1, the two red focus pointers, taught once with a gauge |
| 4 Check after marking, picture kept with the mark | designed | 1 and 2 |
| 5 Height moved by software | designed | 3, and relays across the column's switch |

### 1 Live view

`backend/camera.py`: one capture thread for all viewers. Opened when somebody looks, closed 6 s after
the last one. Sources `usb` (OpenCV, DirectShow on Windows), `mock` (a drawn compartment for the demo
and the tests), `off`. Sent to the browser as motion JPEG (`GET /api/camera/stream`), which an `<img>`
shows as it is; every signed-in user may look, office PCs included. A camera that is unplugged is
retried every 2 s; the page says why there is no picture.

Shown: on the job and run pages (a card that can be folded away), in the Align window, in the focus
window, on the Station screen.

### 2 Alignment

The principle: **the red light and the part are in the same picture.** The camera measures how far
the red-light frame is from where it belongs on the part and the layout is moved by that. The
calibration only turns the remaining pixels into millimetres, so an imperfect one costs a second
step, not accuracy. It also means a part lying higher or lower than the calibration plane is still
hit: frame and part are compared on the part's own surface. (The mark is then out of focus, which is
part 3's business.)

- **Calibrate** (admin, once, and after the camera was moved or its picture size changed): the frame
  of the loaded job is shown at nine places of the field; where the camera sees it gives the
  pixel → mm matrix. Nothing is burnt. Refused when fewer than 6 places are seen or the fit is worse
  than 1 mm. Typical in the simulation: 0.1 mm.
- **Measure**: red light off → find a rectangle of the template's plate size (both sides within
  12 %). Red light on → find the frame. Answer: where the part lies, how far the frame is off.
- **Align automatically**: measure, move the alignment by what is missing, measure again, up to 4
  steps, until within the tolerance (`camera.tolerance_mm` 0.15, `tolerance_deg` 0.2). The red light
  stays on and the picture shows part (green), target (dashed) and frame (red). A part that would
  need more than the alignment's limits is refused and nothing is moved.
- **Keep this position as target**: by default the frame belongs centred and parallel on the plate
  (as the template preview already assumes). When the layout sits elsewhere on the part, the operator
  aligns one part by hand and keeps that; it is stored per template name.

Stored in `camera_data` (portal database, so it is in the backup); every change in the change log.

#### Parts of any shape (pipes, vessels, round parts)

A plate is found as a rectangle of the template's plate size. Anything else is **taught by example**,
per template, in the Align window under *Teach a part*:

1. **Take the empty field**: the part out, the jig in. The picture is kept (`bg:<template>`).
2. **Teach the part**: one part in, the red-light frame aligned on it by hand. Kept: the part's outline
   in mm (what differs from the empty field, up to 300 points) and where the frame sat
   (`target:<template>`, kind `shape`).

After that, measuring and aligning find the part by laying its outline over the taught one
(`vision.part_outline`, `vision.lay_over`: nearest points, the worst sixth left out, turn and shift by
least squares). The turn and shift of the part are applied to the taught frame position; that is where
the frame belongs. The loop with the red light is the same as for plates.

- What lies there but is not the taught part (outlines more than 1.5 mm apart, or the area not within
  70 to 140 %) is refused.
- A part that looks the same turned round (a pipe from above: by 180°; a ring: at any angle) is read in
  the turn nearest to how it was taught, and the result says so. A ring gives x and y, not the angle. A
  round plate with a handle or a nose gives the angle too.
- A tall part is seen from the side by an angled camera: its silhouette is not its top face. Because
  the frame's place was taught on the same silhouette, most of that cancels; it grows with how far the
  part lies from where it was taught. A jig that puts parts roughly in the same place keeps it small.
- The empty field must still look the same: the same jig, about the same light. A picture that differs
  nearly everywhere is refused ("take the empty field again").
- *Keep this position as target* keeps teaching the way the template was taught last; *Delete
  teaching* makes it a plate of its size again.

Limits, by design or for now:

- One part per run. A run of several plates is refused: the alignment is one transform for the whole
  run. Per-plate alignment needs the agent to take an alignment per slot.
- The part needs contrast to what it lies on (plates) or to the empty field (taught parts).
- A rectangle looks the same turned by 180° (a square by 90°): the direction nearest to the frame's
  is taken. A part put in upside down is not noticed.
- Mirror-like steel can throw the red light elsewhere. The calibration refuses a bad fit; a wrong
  single measurement shows in the picture before Mark is pressed. The operator still presses Mark.

### 3 Focus check (separate from the alignment)

Measure only: "Head 2.4 mm up". Nothing is switched and nothing is moved; the alignment never asks
for it and it never touches the alignment. *Check focus* (camera card of the job and run pages, and
Station) opens a window with the live picture and one large line, read twice a second while the
operator moves the column with its switch: **Head x mm up / down**, or **In focus** inside
`camera.focus_tolerance_mm` (0.5).

How: the two red pointers meet on the surface at the focus distance; nearer or further they move
apart. They are always on, so they are found in one picture by what they look like (very bright, red,
often white in the middle: `vision.find_red_dots`). The red-light frame of the galvo is as red: while
it is on, the window says so and reads nothing (a button there switches it off).

Taught once (admin at the machine, *Teach the focus* in the same window), with a gauge block:

1. Surface at focus (dots meet, a test mark is sharp): **This is focus**.
2. A gauge of known thickness on that surface (dots apart): **Gauge is on**.

That gives where the dots meet in the picture and how many pixels each moves per mm
(`vision.fit_focus`). A measurement fits both dots to that (`vision.focus_height`):

- **Amount** from how far the dots are apart; near focus, where they run into one blob, from where
  that blob sits.
- **Direction** (too near or too far) from where the pair sits in the picture. That needs a camera
  that sees the two dots move differently, which a camera on the head looking at an angle does. If
  the dots are not where the teaching expects them (camera knocked, or a camera on the housing and a
  part of another height) only the amount is given, and the window says the direction is not known.
- Teaching again: after the camera or the pointers were moved, or the picture size changed.

**The one place where aligning mentions the focus.** With the camera on the head, a measurement taken
out of focus uses a picture that is larger or smaller than calibrated. The alignment takes a picture
with the red light off anyway; if the focus was taught, the dots in it are read and the result carries
a note when they are outside the tolerance (*not in focus: head 2.4 mm up; set the focus, then align
again*). A part that is not found gets the same note added to its refusal. It stays a note: the
layout is aligned as before, the alignment does not wait for it, and without focus teaching nothing
is read or said (`CameraStation._focus_note`).

In the simulation it reads within 0.1 mm over ±8 mm. On the machine the limit will be how round the
dots are on a rough or curved surface (a pipe spreads them along its axis); to be seen.

Not known yet and to check on the machine: whether both pointers are on without software (if one of
them is the galvo's own red light, it shows only while the red light is on, and then draws the frame,
not a dot: the check would need the portal to park the red light on one point first).

### 4 Check after marking (not built)

After a mark the camera takes a picture with the door still closed and keeps it with the mark log
entry (History shows it). Second step: compare where the mark is with where the frame was, and say so
when it is off.

### 5 Height moved by software (not built)

Comes after the focus check and needs hardware: two outputs of the laser board wired through relays
across the column's up/down switch. The portal would move in short pulses while the camera watches,
until the error is inside the tolerance, with a time limit and a stop on any dot it cannot read. The
inputs `focus_up` / `focus_down` already have names in *Buttons and switches*; the outputs would get
theirs. Until then the operator is the motor.

## Where to fix the camera: on the housing (changed on 2026-12-13)

`camera.mount`: `housing` (default) or `head`. Both work with the same code; what differs is listed
below.

**First decided on 2026-12-05: on the head**, because in focus the head is always at the same distance
from the surface, so the pixel → mm calibration would hold for every part height and the focus dots
would show their direction. **Changed on 2026-12-13: on the housing**, because the reasons for the
head turned out weaker than its costs:

- *The calibration for every height* is not needed for the alignment. Frame and part are compared on
  the part's own surface; a surface lying higher only makes the camera's millimetres larger than the
  laser's (a uniform scale about the point under the camera: exactly, for a pinhole camera). The
  alignment now measures that scale from how far the frame moved for the step it was given and
  corrects by it, so a part 40 mm up converges in two to three steps as a flat one does. For plates,
  the plate's own known size gives the scale before the first step.
- *The focus direction from one picture* is replaced by the direction of the column's movement: the
  operator moves the column anyway, and whether the distance from focus shrinks or grows says which
  way is right (`_focus_trend`, the straight line through the last 1.5 s of readings).
- *A still picture* is worth more than both. It gives **background subtraction**: the picture of the
  empty field (with the jig) holds for every part, every template and every head height, so it is
  taken once (`bg:*`, shared; a template can still have its own). Plates are then found as what
  differs from it, not by contrast: a jig, a bright patch of the table or the table's slots are never
  taken for the plate, and a plate on a jig of its own colour is still found. And it makes a **moved
  camera detectable**: the picture taken at calibration is kept; before every measurement, empty
  field and teaching the new picture is compared with it (patches all over the picture are looked for,
  the shift most of them agree on counts, so a part lying elsewhere or the red light do not; a plain
  picture gives no verdict). Moved by more than 2 pixels: refused, *calibrate again*. On the head the
  picture changes with the column, so neither works there.
- On the housing the cable does not move, the camera is further from spatter and the lens, and the
  live picture does not swim while the column moves.

What the housing costs, and how it is handled:

- A plate lying higher looks larger: it is found by its proportions within 1/1.5 to 1.5 × its size
  (`PLATE_SCALE_MAX`), not by its size within 12 %. That would let a jig of the same proportions count
  as a plate, which is why the plate is looked for against the empty field first (contrast only when
  there is no empty field, or it no longer fits).
- A tall part hides part of the table and is seen partly from the side. Its silhouette is taught at
  its own height and the jig keeps it at about the same place, so most of that cancels (as before).
- The head can stand in the camera's way when it is low (thin parts): mount the camera so it sees the
  whole field past the head at its lowest working height.
- The focus check: one picture gives the amount only (the two dots move apart alike, seen from a
  camera that does not move with them). The direction comes from the movement, so the operator has to
  move a little first: *Richtige Richtung: weiter so fahren* / *Falsche Richtung*.

### Fixing it to the housing: what to look for

- Rigid, on the housing itself, not on a door or a cover that is taken off. A knock is noticed and
  refused, but costs a calibration (15 s) and a new focus teaching (a minute).
- Looking at the field **from the side, at 30 to 45°**, high enough that the head at its lowest
  working height does not hide the field, and both focus dots stay in the picture over the column's
  usual range.
- Not from the plane the two focus pointers lie in (seen from there both dots move the same way).
- Calibrate on the plane most parts lie on (the jig's surface); parts higher or lower are allowed for.
- The lens out of the line of spatter and of the direct reflection from a flat part; a cheap
  protective glass in front of it can be swapped.
- Things in the picture that do not move (table holes, jig edges, housing) are what the check for a
  moved camera recognises: the picture should show some of them besides the part.

## The camera on the laser head (`camera.mount: "head"`)

The first design, still possible. A camera that moves with the head sees every part, thick or thin,
from the same distance in focus:

- the pixel → mm calibration holds for every part height (on the housing it is right only for parts
  as high as the one it was calibrated with, and the loop has to make up the rest);
- the focus dots sit at the same place in the picture whenever the surface is at focus, so the focus
  check knows the direction, not only the amount;
- the view is steeper, so tall parts hide less of themselves.

**The head moves while focusing, and the camera with it.** That is what the above relies on, and it
has a price:

- While the column moves, the live picture changes (the part grows, shrinks and wanders). The focus
  check is made for that: it looks only at the two dots, and where they sit depends on nothing but the
  distance from head to surface.
- Everything else the camera knows holds **at focus distance only**: the pixel → mm calibration, and
  the picture of the empty field for a taught part. So the order at the machine is **focus first, then
  align**, and calibrating and teaching are done in focus too. Aligning out of focus still ends on the
  part (frame and part are compared in one picture), but a plate may not be found by its size, and a
  taught part not by its outline, because the empty field then looks different.
- Parts of one template have one height, so the head stands at one height for them and the empty field
  taught for that template fits. A template used for parts of different heights needs the empty field
  taken again after the head was moved.
- No empty field shared between templates, and no check for a moved camera.

Also against it: the cable moves with the column (leave a loop), and the camera sits nearer to the
lens (spatter, reflections).

### Fixing it to the head: what to look for

- With the head at focus height the picture must hold **the whole marking field and both focus dots**,
  with some margin: the dots move apart when the head is too high or too low, and they should stay in
  the picture over the range the column is usually moved (a few cm).
- Look at the field **from the side, at an angle** (20 to 40° off the lens axis is plenty), and not
  from the plane the two focus pointers lie in: seen from there both dots move the same way and the
  focus check cannot tell too near from too far.
- A stiff bracket on the head itself, not on a cover that is taken off. After any knock: calibrate
  again and teach the focus again.
- The lens of the camera out of the line of spatter and of the direct reflection from a flat part; a
  cheap protective glass in front of it can be swapped.
- The USB cable in a loop that follows the whole travel of the column, fixed at both ends. A USB 2
  cable of up to 3 m works without a repeater; longer needs an active one.

## Choosing the camera

- Any UVC camera works (no driver). Useful: **fixed focus** or focus that can be locked (autofocus
  changes the picture's scale and breaks the calibration; the portal switches it off where the camera
  allows), 1280 × 720 or more, a lens that sees the whole field from where it is fixed. At 720p a
  110 mm field gives about 0.15 mm per pixel, which is the limit of the alignment.
- Mount it rigidly. Any knock means calibrating again (15 s) and teaching the focus again (a minute);
  on the housing a knock is noticed and the alignment refuses until then.
- Steady light in the compartment helps finding the part; `camera.exposure` fixes the exposure. With
  a fixed, rather short exposure the red dots are not washed out.
- A fibre laser's light (1064 nm) and the bright spot of the mark reach the camera: it needs its
  infrared filter (webcams have one) and should not look into the direct reflection of a flat part.
  Whether a webcam survives daily marking next to it is to be seen on site.

## Logging, for finding out on the machine (0.8.17)

The first weeks on the machine will be spent tuning limits that were set on drawn pictures (how red
the red light must be, how far a plate may be off its size, when outlines are another part, when the
camera counts as moved). So every action logs the numbers behind each decision, numbered (`camera #12
auto-align: ...`) and with its timings, and an action that fails keeps the pictures it looked at with
a `.json` of its numbers (`camera.keep_pictures`, data folder `logs\camera`, the newest 400 files).
With those, a refusal can be replayed through `vision` on any PC, and a limit changed with the
pictures it would have changed the answer for. The README lists what is logged.

## Taking the red-light pictures (0.8.18)

Calibrating shows the frame at nine places; each place used to cost a fixed wait (`settle_ms`, 0.6 s)
plus eight pictures, about 11 s in all, most of it waiting. Two things replace the wait and the fixed
count:

- **The agent tells what the red light draws.** Its red-light loop takes the alignment, mode and
  object at the start of every pass; its status gives the pass being drawn (`preview.drawing`) and
  the last whole one (`preview.shown`), numbered. A move during a pass shows from the next pass on, so
  the camera asks (every 20 ms) until a pass at the alignment it set has begun, and only then takes
  pictures. That is shorter than the fixed wait for a quick red light, and right for a slow one,
  which the fixed wait was not: a pass longer than `settle_ms` was photographed at its old place.
- **Pictures until the outline is whole.** The galvo may draw only part of the frame while the camera
  exposes one picture. The pictures are added up one by one (the brightest red per pixel); when two
  in a row add less than 2 % to the outline, it is whole. A picture between two passes (no red) is
  not counted; at most `frames` with red light are taken. Two quiet pictures rather than one: a
  picture that happens to catch only a part already seen must not end it.

Since 0.8.19 one picture that adds nothing to the outline and shows at least 90 % of it by itself
ends the gathering too: the camera's exposure caught the whole pass, twice alike. A galvo slower than
the exposure gives pictures of a part each, which fail that test, and the two-quiet rule applies.
(Pictures that each catch the same part, because pass and picture keep step, would fool both rules
alike; a third picture would not help.)

The two pictures a USB camera may still hold from before are skipped after a move or after switching
the red light off. When it was off already, nothing changed that those pictures could show wrong:
the picture without the red light is the median of the one the camera holds (at most 0.25 s old)
and the next two. With an agent older
than 0.8.18 (no `drawing` in its status) the camera waits `settle_ms` as before. Each calibration place
logs how long the red light took and how many pictures were taken; the action's last line counts the
pictures.

## Still to find out on the machine

1. Are both focus pointers on without software, and bright enough against the room light?
2. Which PC: Windows 7 or newer? (Decides how much trust OpenCV gets before the first try.)
3. Do shiny pipes throw the red light or the dots somewhere else?
4. Is there a free output pair and room for two relays (part 5)?
5. How long does one red-light pass of a frame take, and does a picture catch the whole frame or a
   part of it? (The calibration log says how many pictures each place took.)

## Tests

`tests/test_camera.py`: the maths on drawn pictures with known truth (since 0.8.16 also with a camera
fixed to the housing: a moved camera seen to a fifth of a pixel and a moved part or the red light not
taken for one, plates found against the empty field at 0, 25 and 60 mm up and a jig of the plate's
proportions not taken for one, a plate 40 mm up aligned through the HTTP API, a knocked camera
refused until calibrated again, the focus direction from the column's movement) (calibration, plate at four
poses, red light on dark table and bright plate, room light change, target reproduction; a vessel and
a plate with a handle found by outline at three poses, a pipe and a ring read as symmetric; the focus
dots finer than a pixel, height and direction over ±8 mm), the capture service (open fails then works,
fresh frames, closes when nobody looks, rotate/mirror), and the station flow through the HTTP API
against the simulated laser: calibrate → measure → auto-align lands within 0.6 mm / 0.7° of the truth;
teach; a part taught by example and found elsewhere; the focus taught with a gauge and read while the
column moves; refusals; who may do what.

The demo (`sickshitserver.exe demo`) shows all of it with the drawn camera. Because that camera has
no hands, the demo adds buttons for what is done by hand on the machine (part out and in, another
part, another kind of part, column up and down, gauge on and off); they exist only with
`camera.source: "mock"`.
