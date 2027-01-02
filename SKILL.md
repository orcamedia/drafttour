---
name: drafttour
description: Turn a floor plan (image, PDF, CAD file or written measurements) into an editable CAD drawing, a print-ready A3 sheet and a furnished, to-scale 3D web tour that also works in VR. Use when someone wants a floor plan redrawn, measured in mm and feet, made into a 3D model, virtual tour or walkthrough, or viewed on a headset such as Meta Quest.
---

# Floor plan to CAD drawing, 3D tour and VR

You write one file, `plan.yaml`. The scripts in this skill's folder (called SKILL below) do the rest. Do not edit the
scripts for a normal job, and keep the person's project in their own folder, not in the skill.

For a new single-storey concept in the editor, use the
[floor plan prompt](examples/floor-plan-prompt.md) to turn the brief into a room
list and footprint for **Generate floor plan**. The editor calculates the geometry.
Keep this JSON separate from a full `plan.yaml` requested for a build.

For a furniture layout from a written brief, follow the [layout skill](.agents/skills/drafttour-layout/SKILL.md)
once the room geometry is available. It includes a model catalogue and a placement checker.
For an existing plan, start there and skip tracing.

For a kitchen, a vanity, fitted wardrobes, storage or a table with its own sizes, follow the [cabinetry skill](.agents/skills/drafttour-cabinetry/SKILL.md).
It covers L and U shapes, bars, finishes and how to match a supplier's drawing, with a helper that does the sums.

To design a kitchen, a living room, a bedroom with wardrobes, a bathroom or a whole home well, start with the [design skill](.agents/skills/drafttour-design/SKILL.md).
It helps to choose the arrangement, cabinets, light, colours and materials, and its helper checks the result.

To design a garden, a terrace, a pool area or what grows around the building, follow the [landscape skill](.agents/skills/drafttour-landscape/SKILL.md).
It helps to arrange outdoor places, levels, trees, shade and light, and its helper checks the result.

To check whether a layout is good, improve it or compare layouts, follow the [review skill](.agents/skills/drafttour-review/SKILL.md).
Its helper measures routes, seats, doors, daylight and the way out.

When there is a PDF, DXF or DWG, or an import went wrong, follow the [import skill](.agents/skills/drafttour-import/SKILL.md).
It shows what each layer was taken for, lists the correction for each kind of mistake, and explains how to remake a drawing that cannot be imported.

## Set up once

If `SKILL/.venv` is missing, follow "Install" in `SKILL/README.md`. Then, from the person's working folder:

    SKILL/.venv/bin/python SKILL/build.py --projects . --new "Project name"

This creates `project-name/plan.yaml`: a working example that explains every setting. Read it in full before editing;
it is the reference for the format. Replace the example's contents, do not add to them.

## 1. Read the plan

- Ask whether a DWG or DXF exists. Exact sizes beat tracing. With a DXF, let the script write the first draft:

      SKILL/.venv/bin/python SKILL/build.py --projects . --new "Project name" --dxf plan.dxf

  Then go to step 3 and compare closely. Work through every `check:` line and the comments under `items`, fix where
  open-plan rooms were divided, and ask for the heights. If no walls are found, use the printed layer list with
  `--layer "NAME=wall"`. A wrong overall size means a wrong unit: add `--units`. To import again, delete the new project
  folder first, but only if nobody has edited it. A DWG can be given to `--dxf` too if the ODA File
  Converter or LibreDWG is installed. If not, the person installs one or saves the DWG as DXF.
- The DXF draft also has angled and curved walls, sliding and folding doors, and stairs. Check these by eye:
  - Stairs are written as comments, because a plan with one floor cannot have them. Put them in the lower of the two floors
    and take the `#` away. Where `CHECK up` is written, the direction is a guess: look at the drawing or ask.
  - A folding door drawn shut does not show its side or the end it stacks to: check `swing` and `hinge`.
  - Import one floor at a time, each as its own project. Then join the drafts under `floors` in one `plan.yaml`. Every draft
    starts at its own top left corner, so shift all positions of a smaller floor until the same stairs lie on top of each
    other. The stairs are often drawn on both floors: keep only those of the lower one. Room names must differ between floors.
- A PDF from a CAD program is read in the same way: `--pdf plan.pdf --scale 100`, with `--page` and `--crop` if needed. A scan has to be traced.
- Without a DXF, look at the whole image, then enlarged crops of every part. List each written dimension, wall, door and its swing (or `slide`),
  window, column and fixture.
- If the scan is crooked, straighten the image before you measure: one degree moves the end of a 10 m wall by 175 mm.
- Get `mm_per_px` from the longest written dimension and confirm it on two others, across and down.
- Add up each chain of dimensions. If it does not match the overall size, keep the figure as written, mark it with
  `suffix: "*"`, explain it in `notes` and tell the person. Never change a written figure silently.

## 2. Write plan.yaml

- Millimetres from the outer top-left corner: x right, d down. Walls at an angle, rooms with slanted sides and several floors with
  stairs are supported: the starter file explains them and `SKILL/projects/reef-house/plan.yaml` is a complete
  example with a garden, a pool and fitted kitchens. `SKILL/tests/projects/reef-house/plan.yaml` is a small one with walls at an angle.
- With several floors, find what lines up on all of them (stairs, outside walls, columns) and measure every floor from the
  same corner. Read the stairs' direction from the arrow on the plan: it points up unless it says down.
  A circle with lines from its middle is a spiral: `shape: spiral`, `at` the square around it, and `leave` for the side where you walk off at the top.
- A room can have its own `ceiling`: a height, one slope, two slopes with a ridge, or `open` for a double-height room. Look for
  these in sections, in notes such as "void" or "open to below", and in a crossed rectangle on the upper floor. A plan rarely gives the heights: ask, or assume and say so in `notes`.
- A box with a cross through it, often marked LIFT or ELEVATOR, is a lift: `lifts` on the lowest floor it serves, `at` the outside
  of its shaft and `door` the side it opens on. Leave its walls and door out of `walls` and `doors`, on every floor.
- Not supported: roof windows, lifts with doors on two sides, and stairs that are at an angle or have three flights. Say so before starting. A folding door is `fold: true`.
- The floor of one room: `floor: tile`, or a finish such as `floor: {kind: marble, color: "#eeeae3", scale: 1.5, rotation: 0}`. It goes before the floor in `finishes`, which covers the rest of the level.
- Put `~` before room sides you scaled from the image.
- If the person wants their firm on the drawings, fill in `brand` (`firm`, `logo`, `disclaimer`), unless it is already set for all projects on Studio's Projects page. A plan with `brand` uses only that. The sheets also say to check sizes on site, unless `site_check: false`. The logo must be a PNG, JPEG or WebP inside the project folder.
- Draw what the plan shows. Furniture you add gets `added: true`.
- For a more realistic look, give items a `model` from the library (listed in the README under Realistic furniture), where one fits the style.
  Build a kitchen as a list of units in the order of the plan (sink under the window, hob under the hood), not as one plain block. When its sizes are
  known, use the [cabinetry skill](.agents/skills/drafttour-cabinetry/SKILL.md).
  Without a model: `seats` for a sofa, table, bench or bar; `ends` and `chairs: dining` for a table; `chairs: none` for a desk or bench whose chair is a model of its own; `headboard` (mm, 0 for none) and `pillows` for a bed; `height` for a desk, table, coffee table, cupboard, divider, shelf, locker or box.
  `colors: {fabric: "#2f6b4f"}` gives one piece colours of its own, by the materials of `palette`; a model with its own colours has `part1`, `part2` and so on.
  `flipped: true` on an item with one model gives its mirror image, such as a corner sofa with its long side on the other hand. To mirror a whole
  unit, use the editor (Floors, stairs & lifts, Mirror) rather than working out the numbers by hand.
  For the person's own furniture, put the `.glb` file in the project folder and write `model: chair.glb`. It has to be plain glTF 2.0
  in metres, without compression. Above 20,000 triangles it is slow on phones, above 200,000 it is refused.
  Use a brand's own model only if the person has the right to share it: the tour contains it.
- Do not invent doors or walls. If something is unclear, choose the likeliest reading, put it in `notes`, and ask.
- Copy the image into the project folder and fill in `reference`, so the tracing can be checked.

## Room scanning

Use **Import → Scan a room** for a single-room draft. Choose DraftTour Scan
JSON from the iOS companion or a photo with every floor corner visible and a
known rectangular reference on the floor. Mark the reference width first, then
the remaining corners in sequence, then the floor perimeter. Use **Zoom in** to
mark photo corners, and read the accuracy estimate. Scans are turned level and
nearly square walls are straightened. Check dimensions,
wall thickness, ceiling, skipped openings and assumed door swings before creating
the draft. Add photo-based openings manually. Save the existing project first
if it needs to be kept separately. See `examples/room-scan.json` for the format.

## 3. Build and compare

    SKILL/.venv/bin/python SKILL/build.py --projects . project-name

Fix every error and `check:` warning. If it says that an open door closes off a room, or that the foot of the stairs cannot
be reached, the tour will get stuck there: check the door's swing and the stairs against the plan, and ask before you change
what is drawn.

Open `output/check-against-original.png` and compare it with the plan: walls are red, windows and furniture blue, doors green.
Correct anything more than a wall's thickness out, then build again.
Also look at the A3 sheet (`.png`) for overlapping text.

### When the person wants to edit by hand

Add `--edit` and give them `output/editor.html`. It works offline. In it they can:

- move and reshape walls, partitions, openings, furniture, rooms and dimensions, and walk through a change
- change the outer footprint of each floor under **Footprint**: walls, rooms and openings follow
- add floors, stairs and lifts under **Floors, stairs & lifts**
- import their own furniture (GLB or glTF) under **3D furniture**
- start from an image with **Import**: after setting the scale, Detect finds walls, doors, windows and stairs, and straightens
  a scan up to 5° off level. Rooms are not detected. Detected stairs wait under **Floors, stairs & lifts** until there is a floor above.

It exports a draft without the comments of `plan.yaml`. Build it with `--draft FILE` first, and replace `plan.yaml` only
when they approve it. Two things to look for in a draft:

- `# stairs:` at the end: stairs from a scan that have no floor to lead to yet. Add them as you would from a DXF.
- `custom_models:` holds the furniture they imported, as long lines of data. Keep it as it is and do not print it.

## 4. Check the tour

    SKILL/.venv/bin/python SKILL/build.py --projects . project-name --check

It walks every staircase and the tour across all floors. Passing is not enough: look at the pictures in `output/check/` for furniture in walls, blocked doors and dark rooms.

## 5. Realistic light, when the layout is settled

Add `--bake`. It needs Blender 5 and Node and takes a few minutes. Bake again after changes to walls, furniture,
fittings, `palette`, `sun`, or the `lighting` settings `direct`, `sky`, `warmth`, `softness` and `lamps`.
Changing only `exposure` reuses the existing bake. The tour uses live lighting until a new bake is ready.

## 6. Hand over

- Give the paths of the DXF, PDF, room schedule and `-tour.html`, and list the assumptions from `notes`. If `brand` is set, the sheets, the tour and the client packet carry the firm name, logo and disclaimer.
- For a single offline client presentation, build with `--packet` and deliver `-packet.html`. Include optional stills with
  `--packet-photo "Room name" image.png` per room. Clients can comment and sign off under Review, then use Download reviewed HTML
  and send that copy back. The original stays unchanged.
- For Blender, SketchUp or another 3D program, build with `--glb` and hand over `-model.glb`: the finished model with its furniture
  and materials, without lights. It needs Node.js.
- For pinned comments and sign-off, build with `--review` and hand over `-review.html`. The client downloads a `.json` file and sends
  it back. The page is not protected, so say that anyone who has it can see the plan.
- The tour is one file that opens with a double-click. VR works only from an `https://` address. `--vr` serves the tour
  to a headset on the same Wi-Fi until it is stopped: run it only when the person asks, and tell them that anyone on
  that network can open it meanwhile.
- A hosted tour shows the client's floor plan to anyone with the link. Ask before putting it online.
- `--check` does not test VR. Say so unless it was tried on a headset.
