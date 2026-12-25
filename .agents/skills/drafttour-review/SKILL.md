---
name: drafttour-review
description: Review how well the layout of a DraftTour plan works, and improve it. Use when someone asks whether a floor plan or office layout is good, what is wrong with it, how to optimise or tweak it, whether walkways, doors, desks or toilets have enough room, or to compare layouts. Measures routes, seats, doors, daylight, privacy and the way out, then proposes alternatives as separate copies. For furnishing an empty room from a brief, use the layout skill.
---

# Review a layout and improve it

The script measures; you judge. Report numbers from the script and never estimate a distance by looking at a picture.

## Measure

    review=.agents/skills/drafttour-review/scripts/review.py
    .venv/bin/python "$review" projects/NAME/plan.yaml --out REVIEW_FOLDER

It prints the findings, most serious first, and saves a picture and a JSON file. In the picture green floor is at least as wide as the target for a route, yellow at least the minimum and red narrower, with everyone on their seat. The numbers are those of the printed list. Look at the picture before you write about it.

- `--visitors "Board room"` names the rooms that guests go to. Without it, rooms with meeting, conference or board in their name.
- `--judge home` or `--judge work` chooses the targets when the script takes the plan for the wrong kind.
- `--home DIR` finds the models when a copy of the plan lies outside its project.
- `--targets my.yaml` replaces targets, for example `route: {low: 1000, good: 1500}`. Use it when the user or a local rule gives other numbers.

A plan with a bed, or with rooms of a home and no more than two desks, is judged as a home, with smaller targets.

Under each finding stands what would help, and at the end what is in order. The user sees the same list in Studio, under **Check the layout**, and can fix things there while it measures again. Tell them so when they have Studio.

## What the targets are

| Measure | Aim for | From |
|---|---|---|
| Corridors and routes | 1200 mm | Approved Document M volume 2 (England), corridors |
| Doorways | 800 mm clear | the same, table 2, new buildings, straight approach |
| Free circle in a toilet | 1500 mm | a common wheelchair turning space |
| Longest walk with one way out | 18 m | Approved Document B volume 2, table 2.1, offices, one direction |
| Floor for each desk | 6 sq m | the same, table D1: a factor for counting people, not a comfort rule |
| Behind a desk, past seated people, in front of cupboards, distance to a window | see `TARGETS` in `drafttour/layoutcheck.py` | planning practice. Published guides differ |

These are guidance, not the law of the place where the building stands. Say so, and ask for a local architect or the fire authority wherever a finding is about escape or access. Never write that a layout complies.

## Judge

Read the plan's `notes` first: they hold what the client asked for. Then separate the findings:

1. Safety and access: the way out, doors, routes, toilets.
2. What annoys people every day: seats that can only be reached when someone moves, chairs that hit a wall, tight aisles.
3. What the room could give: daylight for people and not for shelves, guests who need not walk past every desk, noise, privacy of toilets and cabins.

The script cannot see noise, glare, smells, wiring, pipes, structure, cost or how a team works. Name what matters here. Do not hide a finding that your own proposal does not solve.

## Propose

Make two or three layouts that differ in idea, not in centimetres: one that keeps every wall that is solid, one that moves rooms. Work on copies in new project folders and leave the original alone. Keep structure, columns, windows, toilets and pipes in place unless the user agrees to move them.

What usually helps:

- Two rows of chairs that share one aisle need less floor than two aisles along walls. Put a single row of desks against the wall and let it share its aisle with the next row.
- Rooms for guests go beside the entrance, stores to the places without daylight.
- Leave a chair's length between a door and the first seat inside a room.
- A corridor gets wider when only one light partition moves.

Then compare, and correct your proposals until the list shows no new problem:

    .venv/bin/python "$review" projects/NAME/plan.yaml OPTION_A/plan.yaml OPTION_B/plan.yaml --out REVIEW_FOLDER

Fewer findings do not make a layout better by themselves. Tell the user what each proposal costs: desks, storage, walls to move, and wishes of the client that it goes against. Build the ones worth walking through (`build.py`), check their warnings, and give the comparison with links to the tours. Recommend one.
