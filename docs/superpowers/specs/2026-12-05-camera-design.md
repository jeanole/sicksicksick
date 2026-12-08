# Camera in the laser compartment: live view, alignment, focus check

Status: live view, alignment (plates and parts of any shape) and the focus check are built against the
simulated laser and a drawn camera picture (0.7.2, 2026-12-05). **No camera exists yet: nothing of it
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
- The camera can go on the laser head or on the housing. **Decided: on the laser head** (see *Where
  to fix the camera*), with the order at the machine that follows from it: focus first, then align.
- The column moves by a **motor with a manual switch**; software cannot drive it without wiring.
- The parts have **different shapes**: pipes, flat marking plates, round pipe parts, condensate pots.
  So a part is found by its outline, taught by example, not only as a rectangle of a known size.

## What exists and what it constrains

- X, Y and angle of a layout can already be moved without touching the template: the alignment of
  the loaded job (`Controller.set_align` → `lmc1_SetRotateMoveParam`), shown by the red light.
  Limits: ±50 mm, ±45°.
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

## Where to fix the camera: on the laser head

Both are possible. **Decided on 2026-12-05: on the head**, for one reason: a part can only be marked
in focus, and in focus the head is always at the same distance from the surface. A camera that moves with the head
therefore sees every part, thick or thin, from the same distance:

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

Also against it: the cable moves with the column (leave a loop), and the camera sits nearer to the
lens (spatter, reflections).

On the housing the picture never moves, which is simpler for finding parts: the empty field always
fits. But the part's surface is nearer to the camera the taller the part is, so a pipe or a vessel is
seen larger and shifted against the calibration (a 60 mm part under a camera 400 mm up: 15 %), the
focus check gives the amount without the direction, and the head itself can stand in the camera's
way when it is low. It is the easier mount, and enough for flat plates of one thickness.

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
- Mount it rigidly. Any knock means calibrating again (15 s) and teaching the focus again (a minute).
- Steady light in the compartment helps finding the part; `camera.exposure` fixes the exposure. With
  a fixed, rather short exposure the red dots are not washed out.
- A fibre laser's light (1064 nm) and the bright spot of the mark reach the camera: it needs its
  infrared filter (webcams have one) and should not look into the direct reflection of a flat part.
  Whether a webcam survives daily marking next to it is to be seen on site.

## Still to find out on the machine

1. Are both focus pointers on without software, and bright enough against the room light?
2. Which PC: Windows 7 or newer? (Decides how much trust OpenCV gets before the first try.)
3. Do shiny pipes throw the red light or the dots somewhere else?
4. Is there a free output pair and room for two relays (part 5)?

## Tests

`tests/test_camera.py`: the maths on drawn pictures with known truth (calibration, plate at four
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
