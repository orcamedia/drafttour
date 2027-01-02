# Places

Sizes in mm. They are comfortable ones: a small garden takes the lower end.

## The way in

- The path from the gate to the door is 1200 to 1500 wide, straight or with one turn, and wider at both ends. Side paths are 900.
- Put the door on show: a tree or a pair of large shrubs beside it, a light, and paving at least as wide as the door and 1500 deep.
- A car needs 3000 by 5500, two need 5500 by 5500, and a car door opens over planting better than into a wall. Keep the car out of the line from the gate to the door.
- A gate for people is 1000 to 1600 wide, for cars 3500 to 5000.
- Low planting along the street, higher beside the house. Screen windows from the street with a tree in between rather than a high wall.

## The terrace

- Eating: the table and 900 on every side, so about 4000 by 3000 for six. Sitting: about 3500 by 3500 for a sofa and two chairs around a low table.
- A terrace along the house is at least 3000 deep. 2000 is a passage.
- Same level as the floor, next to the kitchen or the living room, in front of the widest door. Behind a low wall of 450 people also sit.
- Give eating and sitting each a place, two metres apart or with a planter or a step between them. One big paved field with furniture scattered on it looks like a shop.
- A barbecue stands downwind, 1000 or more from walls, plants and parasols.

```yaml
outside:
  drop: 450
  plot: [-6000, -8000, 14000, 15000]
  areas:
    - {type: paving, at: [0, 5300, 6300, 9300], level: 450, name: Terrace, color: "#d3cabb"}
    - {type: flowerbed, at: [6300, 5300, 7300, 9300], level: 300, plant: Spider lily (Hymenocallis littoralis)}
  steps:
    - {at: [1500, 9300, 4500, 9900], up: up}
  low_walls:
    - {at: [0, 5300, 300, 9300], height: 450, color: "#c9bda9"}
```

## The pool

- Sun on the water for most of the day, no tree whose leaves reach over it, and seen from the living room, so that an adult can watch it.
- One long side has dry ground 2000 to 2500 deep for loungers. At least 1200 on the sides where people walk. The far side can be planting.
- A family pool is 3500 by 7000 or more, a lap pool 2500 by 12000 or more, a plunge pool 2500 by 3000. Shape it to the garden: a straight house and a small plot want a rectangle.
- Turn it along the house or square to it. Leave 2000 or more between the two, with something green in part of it.
- Loungers in pairs with a small table, and a shelter for those who do not swim. An outdoor shower stands on the way back to the house.
- Two ways out for a pool longer than 8 m: `steps` and a `ladder` or a `shelf`.
- Ask about children. A fence and a gate around the water may be required.

```yaml
outside:
  drop: 150
  plot: [-6000, -8000, 14000, 17000]
  areas:
    - {type: decking, at: [-500, 5300, 8500, 13300], level: 150, color: "#a98d6d", name: Pool deck}
  pools:
    - {at: [400, 7600, 7900, 11000], form: rectangle, edge: 300, depth: 1500, shallow: 1100, deep: right, steps: {side: left}, bench: right, light: true}
  planting: realistic
```

## A courtyard or a narrow side

- One idea only: one tree, one bench, one surface, one plant repeated. It is looked at more than used.
- Place the tree off the middle, where it is seen from two rooms. Choose one that stays under 5000 with an open crown, such as a frangipani.
- Pale ground and walls bring light into the rooms beside it. Light the tree from below.
- A side yard of 1500 is a path with climbers, not a garden. Gravel, a row of one plant and a lamp at its end.

## A roof terrace or a balcony

- Weight, water and wind decide: pots and low planters with tough plants, no trees in soil, and a structural engineer for anything heavy or wet.
- Shade is the first thing people need there: a pergola or a strong parasol. Then a seat with its back to the wind.
- Keep planting inside the railing, and nothing beside it that a child can climb.

## By the sea

- Keep the plants that hold the beach. Build behind them, and cut one narrow way through rather than clear the front.
- From the water to the house: salt-hard shrubs first, then salt-hard trees, then palms, then everything else. See [planting](planting.md).
- The view is a picture between two groups of palms, not a wide empty strip.
- Paths of sand or boards, 1200 wide. No lawn to the water's edge: salt burns it.

```yaml
outside:
  drop: 450
  plot: [-6000, -8000, 30000, 15000]
  ground: sand
  shore: {side: right, beach: 9000, below: 700}
  planting: realistic
  beyond: palm
  areas:
    - {type: decking, at: [6300, 400, 11000, 4900], level: 450, name: Sea deck}
    - {type: decking, at: [11600, 2000, 19000, 3200]}
  steps:
    - {at: [11000, 2000, 11600, 3200], up: left}
  plants:
    - {type: palm, at: [14000, -2500], height: 7500, name: Coconut palm (Cocos nucifera)}
    - {type: palm, at: [15800, -4200], height: 6000, name: Coconut palm (Cocos nucifera)}
    - {type: palm, at: [13800, 7600], height: 8000, name: Coconut palm (Cocos nucifera)}
    - {type: shrub, at: [18500, -1000], height: 1400, name: Sea lettuce (Scaevola taccada)}
    - {type: shrub, at: [19200, -2600], height: 1600, name: Sea lettuce (Scaevola taccada)}
    - {type: shrub, at: [18300, -4300], height: 1300, name: Sea lettuce (Scaevola taccada)}
```

## Over water

With `ground: water` the decks are the garden. Give each a use and its own level: sun deck, shaded table, a low one to step into the sea from. Plants stand in pots, few and large. Keep the edge towards the view empty.
