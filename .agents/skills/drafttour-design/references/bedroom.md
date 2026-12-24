# Bedrooms, wardrobes and dressing rooms

## Bedroom

1. **The bed** stands with its head against a solid wall, seen from the door but not with its feet straight in front of it. Not under a low window, and not with the head against the wall of a bathroom when there is another.
2. **Both sides** of a double bed stay open: 600 or more, 450 at the least. Against a wall only for one person. 750 to 900 at the foot, 900 when a wardrobe opens there.
3. **Bedside table and lamp** on each side, the table about as high as the mattress. Wall lamps or small pendants when there are less than 450.
4. **The wall behind the bed** is the focal point: one finish over its whole width, such as `panels`, `slats`, wallpaper or a darker paint. The other three stay calm.
5. **Rug** under the lower two thirds of the bed, 450 to 600 past each side, or a narrow one on each side.
6. **Wardrobes** along one whole wall, best beside the door or on the wall across from the window. Not in front of a window.
7. **Curtains** that darken: `curtains: both` on every window, from the ceiling to the floor.

Sizes of beds: 900 x 2000 for one, 1400 for a tight double, 1600 and 1800 for two. Room for a double bed with wardrobes across from the foot: 2000 + 900 + 600 = 3500 deep.

## Wardrobe walls

Each person needs about 900 to 1200 of width. Plan what is inside before the doors:

| Part | Height inside | Width |
|---|---|---|
| Short hanging: shirts, jackets, skirts | 950 to 1050 | 500 to 1000 |
| Two rails above each other | 2100 or more in all | 800 to 1000 |
| Long hanging: dresses, coats | 1500 to 1800 | 400 to 600, one is enough for most |
| Shelves for folded clothes | 300 to 350 apart, 400 to 500 deep | 400 to 600 |
| Drawers | 150 for small things, 200 to 250 for the rest, below 1100 | 400 to 900 |
| Shoes | 180 to 220 apart, boots 450 | 600 to 900 |
| Top shelf for suitcases | what is left above 2100 | the whole width |

For two people, two thirds hanging and one third shelves and drawers. Hanging needs a depth of 580 to 600 outside. Less than that only with shelves.

- **Doors:** hinged ones 400 to 600 wide need 900 of free floor in front. With less than 700, choose sliding doors 800 to 1200 wide, or no wardrobe there.
- **From wall to wall and up to the ceiling**, with a panel at each end and a plinth of 60 to 100. All doors equally wide. That one line makes it look built in.
- **Quiet fronts:** the colour of the wall makes the room larger, wood makes it warmer. A long row can have one open niche of 600 to 900 with light, for a seat or a dressing table. Not more.

Make a wall as `type: cabinet` with `tall_unit`. Closed ones do not show their inside: write it in `notes`, part by part from left to right.

```yaml
- {type: cabinet, at: [150, 150, 3150, 750], face: down, model: [{unit: side_panel, width: 50, height: 2600}, {unit: tall_unit, width: 1000, height: 2600}, {unit: tall_unit, width: 1000, height: 2600}, {unit: tall_unit, width: 900, height: 2600}, {unit: side_panel, width: 50, height: 2600}]}
```

To show the inside, give a unit `with`: `hanging`, `double_hanging`, `shelves` or `hanging_drawers`. It is open, with clothes in it, and drawn on the elevations. `doors` puts glass doors in front. Best for a dressing room, or for one or two parts of a closed wall:

```yaml
- type: cabinet
  at: [150, 150, 3450, 750]
  face: down
  model: [{unit: tall_unit, width: 900, height: 2400, with: hanging}, {unit: tall_unit, width: 900, height: 2400, with: double_hanging}, {unit: tall_unit, width: 600, height: 2400, with: shelves}, {unit: tall_unit, width: 900, height: 2400, with: hanging_drawers, doors: 2}]
  under_lights: true
```

`side_panel` closes the gap to the wall. `filler` is only as high as a worktop, so it does not suit tall units.

## Dressing room

One row: 600 + 900 = 1500 wide inside. Two rows: 600 + 900 + 600 = 2100, better 2300. Open shelves are fine behind a door. Light in front of the clothes, not behind the person. A mirror of the full height at the end, with 1000 in front of it.

## Children

Bed along a wall, the middle of the room free to play, a desk at the window, low open shelves, one closed wardrobe. Heavy or tall pieces are fixed to the wall: put that in `notes`.
