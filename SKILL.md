---
name: plan2tour
description: Turn a floor plan (image, PDF, CAD file or written measurements) into an editable CAD drawing, a print-ready A3 sheet and a furnished, to-scale 3D web tour that also works in VR. Use when someone wants a floor plan redrawn, measured in mm and feet, made into a 3D model, virtual tour or walkthrough, or viewed on a headset such as Meta Quest.
---

# Floor plan to CAD drawing, 3D tour and VR

You write one file, `plan.yaml`. The scripts in this skill's folder (called SKILL below) do the rest. Do not edit the
scripts for a normal job, and keep the person's project in their own folder, not in the skill.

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
  folder first, but only if nobody has edited it. A DWG has to be saved as DXF by the person first.
- Without a DXF, look at the whole image, then enlarged crops of every part. List each written dimension, wall, door and its swing (or `slide`),
  window, column and fixture.
- Get `mm_per_px` from the longest written dimension and confirm it on two others, across and down.
- Add up each chain of dimensions. If it does not match the overall size, keep the figure as written, mark it with
  `suffix: "*"`, explain it in `notes` and tell the person. Never change a written figure silently.

## 2. Write plan.yaml

- Millimetres from the outer top-left corner: x right, d down. Walls at an angle, rooms with slanted sides and several floors with
  stairs are supported: the starter file explains them and `SKILL/projects/reef-house/plan.yaml` is a complete example.
- With several floors, find what lines up on all of them (stairs, outside walls, columns) and measure every floor from the
  same corner. Read the stairs' direction from the arrow on the plan: it points up unless it says down.
- Not supported: sloped ceilings, rooms two storeys high, spiral stairs, lifts. Say so before starting. A folding door is `fold: true`.
- Put `~` before room sides you scaled from the image.
- Draw what the plan shows. Furniture you add gets `added: true`.
- For a more realistic look, give items a `model` from the library (listed in the README under Realistic furniture), where one fits the style.
  Build a kitchen as a list of units in the order of the plan (sink under the window, hob under the hood), not as one plain block.
  Use a brand's own model only if the person has the right to share it.
- Do not invent doors or walls. If something is unclear, choose the likeliest reading, put it in `notes`, and ask.
- Copy the image into the project folder and fill in `reference`, so the tracing can be checked.

## 3. Build and compare

    SKILL/.venv/bin/python SKILL/build.py --projects . project-name

Fix every error and `check:` warning. Open `output/check-against-original.png` and compare it with the plan: walls are
red, windows and furniture blue, doors green. Correct anything more than a wall's thickness out, then build again.
Also look at the A3 sheet (`.png`) for overlapping text.

If the person wants to move walls, openings, furniture, rooms or dimensions by hand, or walk through a change, add `--edit` and give them `output/editor.html`. It exports a
draft without the comments of `plan.yaml`: build it with `--draft FILE` first, and replace `plan.yaml` only when they approve it.

## 4. Check the tour

    SKILL/.venv/bin/python SKILL/build.py --projects . project-name --check

It walks every staircase and the tour across all floors. Passing is not enough: look at the pictures in `output/check/` for furniture in walls, blocked doors and dark rooms.

## 5. Realistic light, when the layout is settled

Add `--bake`. It needs Blender 5 and Node and takes a few minutes. Bake again after changes to walls, furniture,
fittings, `palette`, `sun`, or the `lighting` settings `direct`, `sky`, `warmth`, `softness` and `lamps`.
Changing only `exposure` reuses the existing bake. The tour uses live lighting until a new bake is ready.

## 6. Hand over

- Give the paths of the DXF, PDF, room schedule and `-tour.html`, and list the assumptions from `notes`.
- For comments and sign-off, build with `--review` and hand over `-review.html`. The client downloads a `.json` file and sends
  it back. The page is not protected, so say that anyone who has it can see the plan.
- The tour is one file that opens with a double-click. VR works only from an `https://` address. `--vr` serves the tour
  to a headset on the same Wi-Fi until it is stopped: run it only when the person asks, and tell them that anyone on
  that network can open it meanwhile.
- A hosted tour shows the client's floor plan to anyone with the link. Ask before putting it online.
- `--check` does not test VR. Say so unless it was tried on a headset.
