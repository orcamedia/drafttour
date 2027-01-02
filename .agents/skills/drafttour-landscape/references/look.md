# Materials, shade and light

## Materials

- Two hard materials and one soft one, in the whole garden: for example pale stone, wood and grass. The terrace takes its colour from the floor inside, a little lighter or darker, so that the room seems to go on.
- Put the better material where people sit and by the door, the simple one, such as gravel, elsewhere.
- In strong sun avoid white, which blinds, and dark stone and dark boards, which burn bare feet: `#cfc4b2`, `#bfb29c`, `#a98d6d`. In grey climates go warmer.
- Boards run along the longest view or towards the water.
- The outer wall, the boundary wall and low walls share one colour. A dark green or brown fence disappears behind plants, a white one does not.
- Keep more than half of the garden soft: rain has to go somewhere, and planted ground is cooler.
- Grass only where someone uses it. The rest is beds, gravel, sand or ground cover.

## Shade

Every place where people sit for longer than a few minutes has shade at the hour it is used. Lunch is at noon: shade from overhead, such as a tree, a pergola, a parasol or a deep roof. Dinner is in low sun: shade from the west, such as a tree, a screen or a climber. Set the real sun in **Lighting → Sun by location** and look at the shadows before you move a tree.

## Furniture

One family of furniture outside, in one wood or metal. Sets of two, four or six, turned to each other or to the view. Cushions repeat a colour from the living room. One large pot is better than five small ones, in pairs only beside a door.

## Water, stone and one special thing

One in a garden: a tree with a fine shape, a group of three rocks, a fire pit with seats around it, a coloured wall. It stands at the end of a view, not in the middle of the lawn. Rocks look right when they are sunk in planting, in different sizes of one kind.

## Night

Light what people need, then one or two things that are beautiful. Leave the rest dark.

- `path` lights every 2500 to 3000, on one side of the way, or in turns on both. One at each flight of steps and at each change of level.
- A `spot` 600 to 1200 from the trunk of the two or three best trees, on the side from which they are seen. Not every tree.
- `light: true` on the pool. It lights the terrace beside it too.
- A table has a lamp within 2500, at two corners when it is a large one. Look at it at night: under a pergola it is soon too dark.
- Something lit at the far end of the garden keeps the windows of the living room from being black mirrors.
- Warm light, pointed down where it can be. On a beach where turtles nest use few lamps, low, shielded and amber or red, none that shines on the sand or the sea. Warm white is not enough. Ask for the local rule.

```yaml
outside:
  plot: [-6000, -8000, 14000, 15000]
  planting: realistic
  areas:
    - {type: gravel, at: [4800, 5300, 6100, 15000], color: "#c8bda8"}
  plants:
    - {type: tree, at: [1000, 10500], height: 4800, name: Frangipani (Plumeria obtusa)}
  lights:
    - {type: path, at: [4500, 6500]}
    - {type: path, at: [4500, 9300]}
    - {type: path, at: [4500, 12100]}
    - {type: spot, at: [1800, 9900]}
environment: {haze: 0.15, breeze: 0.3, ripples: 0.4}
```

`haze`, `breeze` and `ripples` make a live tour less still. A little is enough.

## Signs of a garden that is not finished

A lawn with plants dotted over it. One plant of everything. Shrubs in a single line along the fence. A house that rises straight out of the grass. A path that leads to nothing. A terrace too shallow for its chairs. All planting at one height. A pool far from the house with no seat. Lamps in rows, like a runway. A wide bare wall at the end of the best view.
