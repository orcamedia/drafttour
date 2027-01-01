---
name: drafttour-design
description: Design a home or a room well in a DraftTour plan - kitchens and their cabinets, living and dining rooms, bedrooms, wardrobe walls and dressing rooms, bathrooms, studies, with their light, colours and materials. Use when someone asks to design, style, improve or make a room look better or more realistic, to choose cabinets, furniture, lighting or finishes, or when a room that was made looks empty, random or cheap. It decides what to make; the cabinetry skill says how to write cabinets, the layout skill places furniture, and the review skill measures routes.
---

# Design a place

A good room starts from what people do in it, has one thing to look at, leaves floor free, is lit from more than the ceiling, and repeats a few materials. Decide that first. Then place things, measure, look, and correct. Never stop at the first version.

Read the page of the room you design, and always the last one:

| Room | Read |
|---|---|
| Kitchen, pantry, bar | [kitchen](references/kitchen.md) |
| Living room, dining, study corner, hall | [living and dining](references/living.md) |
| Bedroom, wardrobes, dressing room | [bedrooms and wardrobes](references/bedroom.md) |
| Bathroom, guest toilet | [bathroom](references/bathroom.md) |
| Everything | [light, colour and materials](references/look.md) |

## 1. The brief

Get these from the request, the plan and its `notes`. Assume what is missing, sensibly, and say what you assumed. Ask only when the answer changes the design and you cannot guess it, such as whether pipes can move.

- Who lives there, how many cook, sleep and eat, and what they do in the room by day and in the evening
- What stays: walls, columns, windows, pipes, sockets, furniture they own, a budget
- Style, in a few words or pictures. Pictures give direction. Do not copy another designer's room, and never put a client's plan or name in this repository

Write the idea down in two sentences before you place anything: *what the room is about, and what it looks like*. For example: "Cooking and eating are one place, with the island facing the sea. Oak, warm white and one dark green, light under the cabinets in the evening." Each later choice has to fit them.

## 2. Zones and one focal point

Build and review the empty plan first, and keep that list. What is wrong there already, such as two doors that hit each other, is not yours to hide: tell the user and offer the change.

1. Mark doors, windows, columns, water, drains, sockets, and the route between the doors. The route is free floor: nothing stands in it.
2. Give each activity a zone, the most important one the best light and view.
3. Choose one focal point for each room: a window with a view, a bed wall, a dining table under its lamp, a wall of cabinets. The main piece faces it. Everything else is quieter.
4. Use whole walls. One full wall of cabinets is calmer and holds more than three separate pieces.

## 3. Place, from large to small

Built-in pieces, then the main piece, then what belongs to it, then light, then two or three small things. Leave something out before you make a route or a chair tight. Line up edges: the island with the run, the lamp with the middle of the table, the rug with the sofa, tops of tall cabinets, wall cabinets and doors at one height.

- Write cabinets with the [cabinetry skill](../drafttour-cabinetry/SKILL.md) and its `fit.py`.
- Place library furniture with the [layout skill](../drafttour-layout/SKILL.md) and its catalogue. Use real model sizes; never stretch a model to fill a gap.
- Pendants, wall and table lamps, vases, pictures and mirrors: `layout.py --small` lists them with sizes. `docs/library.webp` and `docs/lighting-collection.png` show many.
- What hangs on a wall has to hang in front of its finish. Slats stand 29 mm off the wall, a reeded panel 16, panelling 24, a board with round corners 30 and one with a glow 45, each with its own battens on top. Add that and half the depth of the picture to the face of the wall for `at`. `check.py` names each one that is inside its wall.
- Work on a copy: DraftTour reads `plan.yaml` in a project folder, so copy the folder, or keep the first version as `original-plan.yaml` beside it. Offer a second design when there is a real choice, such as an island or a table.

## 4. Measure

    .venv/bin/python .agents/skills/drafttour-design/scripts/check.py FOLDER/name/plan.yaml
    .venv/bin/python .agents/skills/drafttour-review/scripts/review.py FOLDER/name/plan.yaml --out REVIEW_FOLDER

The first checks what belongs together: worktop beside the hob and the sink, sofa and table, rug, lamp over the table, both sides of the bed, wardrobe for each person, a second kind of light. The second checks routes, doors and free floor. Correct every problem that you can, and give a reason for each finding that you leave. Some stay when walls and doors are fixed, such as a bathroom that opens into the living room.

## 5. Look, and correct

    .venv/bin/python build.py --projects FOLDER name --check
    .venv/bin/python build.py --projects FOLDER name --bake --samples 48

For light at all, a plan with a library lamp needs `lighting: {lamps: 1}`. 48 samples are enough to judge, leave them out for the last version. With `night: true`, open the tour and choose **Night** as well: `--check` takes its pictures by day.

Set `stand` and `look` of the room so that the picture shows the focal point from the door. That is one picture for each room, plus `start`. To see the other zones of an open room, a wardrobe wall or the toilet, copy the project folder, change `stand` and `look` there and build the copy with `--check`. Open the pictures in `output/check/` and look at each as a stranger would. Go through this list, change the plan, and build again until every answer is yes:

- Do I see at once what the room is for, and one thing to look at?
- Does everything stand on the floor or a wall, face the right way, and have a believable size beside a door? Is a picture, a mirror or a lamp half inside its wall?
- Are edges in line, and are gaps on purpose? A strip of 80 mm between a cabinet and a wall needs a filler.
- Is about half of the floor free, in one piece?
- Are there at most three main colours and two kinds of wood, each seen at least twice?
- Is there light at the height of someone who sits? Bake before you judge light and colour.
- Is one wall or surface calm? Is anything there only to fill space? Take it out.

## 6. Hand over

Give the pictures, the tour, the plan, and in a few lines: the idea, what you assumed, what you left out and why, and what the checks still say. Sizes must be checked on site before ordering. Gas, electricity, water, ventilation, fire safety and structure need a local professional: never write that a design complies with a rule.

## Where the numbers come from

| Numbers | From |
|---|---|
| Kitchen: triangle, aisles, worktop beside hob, sink and fridge, preparation, dishwasher | the planning guidelines of the American kitchen association NKBA, as [restated by Better Homes & Gardens](https://www.yahoo.com/lifestyle/kitchen-planning-guidelines-020640989.html), rounded to metric. They describe comfortable kitchens. In a small one use the lower limits in `check.py` |
| Toilet to its sides, free floor in a bathroom | the same association's bathroom guidelines, as [restated by Bob Vila](https://www.bobvila.com/articles/15445-the-basics-of-bathroom-design/) |
| Sofa and table, rugs, height of lamps, beds, wardrobes | rules of thumb of designers and shops. They differ from each other: treat them as a range |

What someone asks for, a drawing of a supplier, and the real product go before these numbers.
