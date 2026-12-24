# Light, colour and materials

## Choose a direction, once for the whole home

The rooms that you see from each other share floor, wall white and wood. A bedroom or a guest toilet may go its own way.

Furniture of the library comes in eight styles. The word in front of the name is the style: `arc_` Contemporary, `line_` Minimalist, `forge_` Industrial, `birch_` Scandinavian, `reed_` Japandi, `cove_` Mediterranean, `atoll_` Tropical, `lagoon_` Luxury resort. Use one, and a second for one or two accents. The pieces without such a word are neutral. `examples/styled-home.yaml` shows a whole home.

## Colour

- **60, 30, 10:** about 60 percent calm (walls, ceiling, large cabinets), 30 percent second colour (floor, wood, sofa), 10 percent accent (cushions, one chair, a lamp). An accent appears in two or three places.
- **Warm or cool, not both.** White walls have a tint: choose it with the wood. `#f4f0e8` with oak, `#eef0ee` with grey stone.
- **Two kinds of wood** at most, clearly different. Nearly the same looks like a mistake.
- A dark colour needs daylight or good lamps, and works best on one wall or in a small room.
- Avoid pure white `#ffffff` and pure black `#000000`, and strong colours on large surfaces.

```yaml
finishes:                                      # the whole level
  floor: {kind: wood, color: "#c9aa81", scale: 1.2, rotation: 0}
  wall: {kind: paint, color: "#f1ece2", scale: 1, rotation: 0}
  ceil: {kind: paint, color: "#faf8f3", scale: 1, rotation: 0}
palette: {oak: "#b38c60", oakD: "#6f513a", fabric: "#aaaf98", rug: "#d6c9b5", linen: "#f5f0e4", frame: "#2b2927"}
wall_finishes:
  - {room: Bedroom, line: [150, 150, 4150, 150], kind: slats, color: "#a97f52"}
```

`kind` for a level is `wood`, `tile`, `marble`, `carpet`, `concrete` or `paint`. Wood boards run along the length of the room or towards the window (`rotation`). Tiles belong in wet rooms and, large and calm, in a warm climate everywhere. `wall_finishes` also takes `wallpaper`, `slats`, `fluted` and `panels`: **one feature wall for each room**, the one with the focal point. `glow: true` lights its edges. See `examples/wall-finishes.yaml`.

## Three layers of light

| Layer | Does | In DraftTour |
|---|---|---|
| General | you see the room | `fittings`: `downlight`, `track`, `cove`, `led_ceiling`, `floating`, or a library flush light |
| Work | you see what you do | `under_lights` in kitchens, a `pendant` over a table, a desk lamp, a vanity light |
| Mood | the room feels warm | floor and table lamps, wall lamps, `glow: true`, a light behind a bed or a mirror |

Living rooms and bedrooms need at least two layers, one of them below the eyes of someone who stands. A grid of downlights alone makes a home look like a shop.

- Downlights 600 to 900 from the walls and 1200 to 1800 apart, in line with furniture or cabinets. Not straight above a pillow or the head of someone who sits.
- Warm in homes: `lighting: {warmth: 0.5}` or more. About 2700 to 3000 K in living rooms and bedrooms, a little cooler at a worktop.
- Lamps from the library are off until `lighting: {lamps: 1}`. Add `night: true` to bake the evening too: that is where a light plan shows whether it works. DraftTour does not calculate lux.
- Daylight: keep tall pieces out of the way of windows, and curtains or plants beside them, not in front.

## Things on top

Groups of one or three, of different heights: a vase, two books and a bowl. One large picture before several small ones, middle at 1450 above the floor. Leave most surfaces empty. Plants where daylight reaches them. A thing without a use or a story goes out.

## Signs of a design that is not finished

Every piece against a wall. A rug like a postage stamp. A sofa that looks at nothing. Lamps that do not belong to anything. Cabinets of five widths. Gaps of 50 to 200 beside cabinets. Empty walls beside crowded ones. Four woods. Everything the same height.
