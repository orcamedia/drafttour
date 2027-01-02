---
name: drafttour-landscape
description: Design what lies around a building in a DraftTour plan - gardens, front yards, terraces, decks, pools, courtyards, roof terraces, beach plots and houses over water, with their paths, levels, trees, planting, shade, furniture and lights. Use when someone asks for landscaping, a garden, outdoor living, a pool area, which trees or plants to use, or when the outside of a tour looks empty, flat or random. It decides what to make and where; the README says how each setting is written, and the design skill does the rooms.
---

# Design a garden

A good garden is a set of outdoor rooms, joined by clear ways, held by planting, shaded where people sit, and seen from inside the house. Decide the rooms first, then levels and ways, then trees, then the rest. Never stop at the first version.

Read these pages before you place anything:

| For | Read |
|---|---|
| Front garden, terrace, pool, courtyard, roof terrace, beach, over water | [places](references/places.md) |
| Trees, shrubs, hedges, beds: how many, how far apart, what grows where, the Maldives | [planting](references/planting.md) |
| Materials, colours, shade, light at night | [look](references/look.md) |

Every setting is in the README under "Outside: roof, garden and pools". `examples/garden-house.yaml` uses most of them.

## 1. The brief

Take these from the request, the plan and its `notes`. Assume what is missing, sensibly, and say what you assumed. Ask only when the answer changes the design and you cannot guess it, such as where the plot ends.

- The plot, north, the slope, the street, neighbours who look in, and the view worth keeping
- Climate: sun, wind, rain, salt. It decides the plants and how much shade
- Who uses it and for what: eating, swimming, children, cars, laundry, growing food. How many people sit at once
- What stays: trees, walls, a well, pipes, tanks. How much work the garden may take each week

Write the idea down in two sentences: *what the garden is about, and what it looks like*. For example: "One long terrace under the trees, from the kitchen to the water. Pale coral stone, grey wood and many shades of green, with white flowers only." Each later choice has to fit them.

## 2. Outdoor rooms and ways

1. Stand in each main room and at each outer door. What does one see? Put the best thing of the garden on that line: a tree, the water, a lit wall.
2. Give each activity a room of its own, the most used one next to the kitchen or the living room. Two or three are enough. Leave one large open surface, and do not fill it.
3. Draw the ways people will really walk: gate to front door, kitchen to table, house to pool, car to house. They are direct. Only a stroll path winds, and it needs a reason to, such as a tree.
4. Set levels: a terrace with the same `level` as `drop` has no step at the door. Every other level needs `steps`, and a reason.
5. Give every room an edge on two sides: a wall, a hedge, planting, a change of level. Leave the side with the view open.
6. Hide what is not worth seeing, such as tanks, bins, a car or a neighbour's window, with planting or a wall before you add anything beautiful.

## 3. Place, from large to small

Hard ground and levels, pool, walls and fence, trees, shade, hedges and shrubs, beds, furniture, lights. Line edges up with the house: a terrace ends at a corner or a wall of it, a path meets the middle of a door.

- Trees before shrubs. One fine tree in the right place does more than twenty small plants.
- Furniture stands in `items` on the ground floor. `layout.py --catalog` of the [layout skill](../drafttour-layout/SKILL.md) lists the models on this computer with their sizes; those of the Garden collection begin with `garden/`. A plan with a model that is not on the computer needs its collection first: the **Library** of Studio downloads it. Ask the person before you download.
- A pergola or a parasol stands over the furniture it shades: give both the same middle.
- Work on a copy, or keep the first version as `original-plan.yaml` beside it. Never put a client's plan or name in this repository.

## 4. Measure

    .venv/bin/python .agents/skills/drafttour-landscape/scripts/check.py FOLDER/name/plan.yaml

It checks the way from the gate to the door, space around tables, trees too near the house or each other, coconut palms over seats, windows behind shrubs, shade, dry ground beside the pool, lights, and how much is paved. Correct every `problem`. Correct each `better`, or say why it stays. It also prints what the garden is made of. The build says by itself when steps are missing, something does not fit, or nobody can walk somewhere.

## 5. Look, and correct

    .venv/bin/python build.py --projects FOLDER name --check

`--check` takes pictures of the rooms by day, and the tour shows the rest: open **Outside**, walk from the gate to the door, out to the terrace and around the pool, look out of every large window, then press the moon. Go through this list, change the plan, and build again until every answer is yes:

- From the sofa and the front door, is there one thing to look at in the garden?
- Do I see at once where to walk, where to sit and where the way in is?
- Does the house sit in planting, rather than on a bare lawn? Are its corners softened, and its windows free?
- Are there three heights: something above my head, something at my waist, something at my feet?
- Do the same plants and materials come back? Is there one calm, open surface?
- Is there a seat in the shade, and one with a view?
- At night, is the way lit, is one tree lit, and is some of it dark?
- Does a fence or a wall show bare for its whole length? Plant in front of it, in groups.
- Is anything there only to fill space? Take it out.

Look at the site plan, `<name>-site-plan.png`, too. A garden that is good from above and dull at eye level is not finished.

## 6. Hand over

Give the tour, the pictures, the site plan, the garden schedule with its plant names, and in a few lines: the idea, what you assumed, what you left out and why, and what the check still says. The plants in the tour stand for a kind and a size: say so when the real one looks different.

Sizes must be checked on site. Levels, drainage, retaining walls, pool structure and safety, railings at high edges, electricity near water, tree roots near pipes, and permits need a local professional. A local nursery confirms what grows there. Never write that a design complies with a rule.

## Where the numbers come from

| Numbers | From |
|---|---|
| Ways: 1200 for two people, 900 for one | garden builders, such as [This Old House](https://www.thisoldhouse.com/sidewalks/21015009/here-s-how-to-build-a-perfect-path), rounded to metric |
| Free around a table: 900 | furniture makers, such as [Castlery](https://www.castlery.com/us/outdoor/outdoor-dining-and-bar-tables), who say 36 to 48 inches |
| Trees from a building: 2500, 4500, 6000 by height | [Mississippi State University Extension](https://extension.msstate.edu/publications/yard-tree-placement-and-risk-assessment), for small, medium and large trees, rounded. They are for trees that are fully grown |
| Falling coconuts | the [University of Florida](https://hort.ifas.ufl.edu/trees/COCNUCB.pdf) warns of them beside walks and patios. The 1500 in the check is ours |
| Plants of the Maldives | V. Selvam, [Trees and shrubs of the Maldives](https://www.fao.org/4/ai387e/AI387E00.htm), FAO 2007 |
| Lamps near a turtle beach | the [Florida Fish and Wildlife Conservation Commission](https://myfwc.com/conservation/you-conserve/lighting/criteria/) |
| Dry ground beside a pool, distance between lamps, share of paving, number of kinds | rules of thumb of ours. Treat them as a range |

What someone asks for, a survey, a local rule and the real plant go before these numbers.
