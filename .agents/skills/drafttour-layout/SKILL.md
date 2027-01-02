---
name: drafttour-layout
description: Furnish rooms in an existing DraftTour plan.yaml or exported draft from a written brief. Use for furniture placement, space planning, alternative layouts, or staging a walkable 3D tour. For kitchens and furniture made to exact sizes, use the drafttour-cabinetry skill. For tracing a new floor plan, start with the repository's drafttour skill.
---

# Furnish a DraftTour project

Interpret the brief and choose the layout yourself. The helper supplies model dimensions, checks your placements and writes a new YAML draft. Run commands from the DraftTour checkout containing build.py. Use the environment described in the README installation section.

When the brief leaves the design to you, or asks for a room that looks good, read the [design skill](../drafttour-design/SKILL.md) first, and for a garden the [landscape skill](../drafttour-landscape/SKILL.md).

## Read the space

- Locate the user's project, most recent requested source and target rooms. Prefer a supplied editor export when it contains unsaved edits. Keep the original file, unrelated rooms, structural elements, fixed services and existing furniture intact unless the brief requests changes.
- Read the relevant floor's `rooms`, `outline`, openings, columns, partitions, stairs, lifts, ceiling and items. Coordinates are millimetres from the common outer top left, x right and y down. Room extents are the union of `rects` or the `shape` polygon. A room pin is a label position.
- Infer practical priorities from occupancy, style, requested activities and similar furnished rooms. If the brief leaves a choice open, use a reasonable assumption and mention it. For missing geometry, use the [plan tracing workflow](../../../SKILL.md) before furnishing.

## Design a layout

    helper=.agents/skills/drafttour-layout/scripts/layout.py
    .venv/bin/python "$helper" --catalog

`--catalog` lists free-standing pieces. `--small` lists lamps, pictures, mirrors and things that stand on others, which you write as items yourself. Choose actual catalogue names. Start with the main activity and its largest piece. Face seating toward the conversation or view, leave space to pull chairs out and keep bed access, appliance fronts, windows and service points usable. Check continuous paths from doors to each activity and to other rooms. Compare alternative orientations when a set is tight. Drop optional pieces before compromising the brief. The helper places library models only: for a kitchen, fitted wardrobes or a piece that must have an exact size, follow the [cabinetry skill](../drafttour-cabinetry/SKILL.md).

Write a small placements YAML file using exact room names. Each row holds a model, centre x, centre y and front direction. Left and right swap the printed width and depth. These example coordinates fit the bundled starter project only.

```yaml
Living room:
  - [armchair, 3200, 1600, left]
Bedroom:
  - [nightstand, 7300, 4900, left]
```

## Check and deliver

Adapt the paths below. Use fresh names for each alternative. The helper accepts free-standing models and appends solid, editable items, visible in CAD and included in route checks.

    project=projects/_starter
    helper=.agents/skills/drafttour-layout/scripts/layout.py
    .venv/bin/python "$helper" --home "$project" "$project/plan.yaml" placements.yaml furnished.yaml
    .venv/bin/python build.py --projects "$(dirname "$project")" "$(basename "$project")" --draft furnished.yaml --edit

For rearrangements, move requested pieces in a separate source copy before adding new items. For custom models or decorative items, follow the item examples in projects/_starter/plan.yaml. For tour-only staging, check the solid draft first and mark only the new staging items `added: true` in a second draft. This hides them from CAD and excludes them from solid navigation checks.

Resolve new errors and review every `check:` warning. Revise the proposal and rerun from the original source to avoid duplicates. Inspect the floor-plan PNG and verify furniture facing, open doors, sliding panels, accessible seating and walking routes. The helper checks footprints and reserves door approaches. It cannot verify every use of the space.

Builds reuse the project's output/draft folder. Preserve any prior deliverables before building another option. Return links to the new YAML, floor plan, editor.html and tour HTML, along with assumptions, tradeoffs and any unverified checks. Keep publishing separate unless requested.
