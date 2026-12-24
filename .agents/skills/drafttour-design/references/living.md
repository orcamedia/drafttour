# Living, dining, study corner and hall

## Living room

Start with who talks to whom and what they look at. A room has a **group**, not furniture along the walls.

1. **Sofa** opposite or at a right angle to the focal point. Its back may stand free, with 900 behind it when people pass. In a small room it stands against the wall, and nothing else does.
2. **Second seat:** one or two armchairs across from the sofa or at its end, turned 15 to 30 degrees towards it (`angle`). Seats up to 2700 apart can talk. A second sofa only in a room above about 25 sq m.
3. **Low table** 300 to 500 from the sofa, about half to two thirds of its length, and no higher than the seat. Round when people pass close by.
4. **Rug** under at least the front legs of every seat in the group, longer than the sofa, with 300 or more of bare floor to the walls. Too small a rug is the most common mistake. In doubt take the larger: 2000 x 3000 with a three-seat sofa, 2500 x 3500 with armchairs.
5. **Screen** in front of the sofa, not in front of a window: the sofa 1.2 to 2.6 times its diagonal away, so 1700 to 3600 for 55 inch, and its middle at the height of the eyes of someone who sits, about 1100. `type: screen` always hangs with its middle at 1485. For a lower one write a box, as below. A low cabinet wider than the screen under it, or the whole wall as storage with the screen inside.
6. **Side table and lamp** at the end of the sofa. Everyone who sits has a place for a glass within reach.
7. **One large thing** on the wall behind the sofa, about two thirds as wide as the sofa, middle at 1450. Not five small ones.
8. **A plant** in a corner with daylight.

A screen of 55 inch with its middle at 1100, on a wall at the bottom of the page:

```yaml
- {type: box, at: [2000, 5100, 3230, 5150], face: up, above_floor: 750, height: 700, material: screen}
```

`wall_picture` is 750 wide. For a larger piece use a `wall_relief` of the style, two pictures in line, or a panel in `wall_finishes`.

A long room gets two zones, each with its rug and lamp: sitting and eating, or sitting and working. The back of the sofa is a good border.

## Dining

- The table stands near the kitchen, by a window when there is one, and long side along the room.
- For each person 600 along the edge, better 700. A table for six: 1800 x 900. Round for four: 1100 to 1200. Round tables suit square rooms.
- 900 from the edge to a wall or a cabinet, 750 where nobody passes.
- The lamp hangs over the middle of the table, its underside 700 to 950 above the top, at least 300 narrower than the table. Over a long table a long one, or two or three in a row. When the table moves, the lamp moves. `height` is the underside: 1450 to 1700 over a table of 750. Library chandeliers hang from the ceiling at their own length, which is often too high here.

```yaml
fittings:
  - {type: pendant, at: [2900, 2450], length: 1200, height: 1550}      # along: down turns it
```

- A rug under a table reaches 600 past it on every side, or there is no rug.
- One kind of chair. Two at the ends may differ.

## Study corner

Desk 1200 x 600 or larger, at a right angle to the window so that light comes from the side, and not with the back to a door when it can be avoided. 900 behind the desk for the chair. A desk lamp, a closed cabinet for paper, a socket. In an open room, choose a desk with the wood of the other pieces.

## Hall

Something to put keys on, something to hang coats on (350 to 600 deep, not in the route), a mirror near the door with light beside or above it, a place to sit when there are 1200 to spare. Keep 900 free, better 1100.
