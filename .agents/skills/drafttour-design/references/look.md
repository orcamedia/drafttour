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
palette: {floor: "#c9aa81", tile: "#cbc3b4", wall: "#f1ece2", ceil: "#faf8f3", oak: "#b38c60", oakD: "#6f513a", fabric: "#aaaf98", rug: "#d6c9b5", linen: "#f5f0e4", frame: "#2b2927"}
wall_finishes:
  - {room: Bedroom, line: [150, 150, 4150, 150], kind: slats, color: "#a97f52"}
```

`floor` in the palette is the wooden floor, and `tile` the floor of the rooms with `floor: tile`: write that on bathrooms and toilets. For another material on a whole level use `finishes: {floor: {kind: marble, color: "#e1d9c9", scale: 1.2, rotation: 0}}`, with `wood`, `tile`, `marble`, `carpet`, `concrete` or `paint`. It covers the tiled rooms as well, so do not use it for wood when a bathroom is on that level. Tiles belong in wet rooms and, large and calm, in a warm climate everywhere. `wall_finishes` also takes `wallpaper`, `slats`, `fluted` and `panels`: **one feature wall for each room**, the one with the focal point. `glow: true` lights its edges. See `examples/wall-finishes.yaml`.

## Three layers of light

| Layer | Does | In DraftTour |
|---|---|---|
| General | you see the room | `fittings`: `downlight`, `track`, `cove`, `led_ceiling`, `floating`, or a library flush light |
| Work | you see what you do | `under_lights` in kitchens, a `pendant` over a table, a desk lamp, a vanity light |
| Mood | the room feels warm | floor and table lamps, wall lamps, `glow: true`, a light behind a bed or a mirror |

Living rooms and bedrooms need at least two layers, one of them below the eyes of someone who stands. A grid of downlights alone makes a home look like a shop.

- As soon as you write one light in `fittings`, the automatic ones of the whole floor are gone. Then give every room its own.
- Downlights 600 to 900 from the walls and 1200 to 1800 apart, in line with furniture or cabinets. Not straight above a pillow or the head of someone who sits.
- Warm in homes: `lighting: {warmth: 0.5}` or more. About 2700 to 3000 K in living rooms and bedrooms, a little cooler at a worktop.
- Lamps from the library are off until `lighting: {lamps: 1}`. Add `night: true` to bake the evening too: that is where a light plan shows whether it works. DraftTour does not calculate lux.
- Daylight: keep tall pieces out of the way of windows, and plants beside them, not in front. Curtains go on the window or glass door itself.
- A garden that is shown at night needs lamps under `outside`: a `path` light every 2 to 3 m along a path or a terrace, a `spot` beside each tree worth seeing, and `light: true` on the pool. Leave some of it dark.
- Use levels in a garden: give a terrace the same `level` as `drop`, so that one walks out onto it without a step, lead `steps` down to the lawn, and put a `low_walls` seat along an open edge. A raised bed is 300 to 450 mm high. Every raised place that people use needs steps.
- Give each plant in a garden a `name`, with the botanical one in brackets: `name: Frangipani (Plumeria rubra)`. Choose what grows in that climate. The build lists them in the garden schedule.
- Windows: one frame colour and width through the whole home, the same head height as the doors, and few large panes rather than many small ones. Say what opens: every living room and bedroom needs a pane that does, a bathroom a `top` or `louvre` with `frosted` glass. Wide openings to a terrace: `slide: panel` with three `panels` opens two thirds.
- Arches: one shape through the whole home, for the openings people walk through rather than for every window. `passage: true` with `arch: round` and `height: 2400` joins a hall to a living room.
- Rounded panels: on both sides of a TV or a bed, `fluted` with `corners` at the top on the inner side and `edge: brass`, over paint on the whole wall. Keep one radius in a room.
- **A cabinet with round ends** under a television: `{type: cabinet, height: 420, above_floor: 180, parametric: {fronts: 6, radius: 180, top: 40, light: true}}`, with `color`, `top_color` and `strip` (`brass`, `black`, `none`). Let it reach a little past the panels beside the television. A radius of about 0.4 of its depth looks right. Each front needs 200 mm or more, and more than the radius.
- **Wall lights:** `{type: wall_light, at: [570,150,630,260]}`, a brass tube that shines up, down and behind. One on each side of a television, a bed or a mirror, at the same height, in the middle of a reeded panel. Use the same `metal` as the panel's `edge`. `height` is its length and `above_floor` its lower end: the usual 650 and 1250 suit a room 2700 high.
- **A whole TV wall:** start from `examples/tv-wall.yaml`: paint on the wall, a reeded panel with a round corner on each side, a cabinet with round ends that reaches a little over both, the television as a `box` of `material: screen` 90 above it, a wall light on each panel, and an LED ceiling with three spots. With an LED ceiling, end the panels at its underside with `to`.
- Curved walls: `bow` on a wall with a path of two points. One is enough in a home: around the living room, or at the end of a hall. Slats and reeded panels (`fluted`) show the curve best. Doors, windows and glowing finishes go on straight walls.
- Curtains: `curtains: both` in living rooms and bedrooms, `sheer` where only the view in matters, `{kind: blind}` in kitchens, bathrooms and studies. They hang from the ceiling to the floor, which makes a room look higher. `to: sill` only above a worktop, a desk or a radiator. Keep 200 free of furniture in front of them, and take one colour for the whole room: a tone of the wall, or of the rug.

## Things on top

Groups of one or three, of different heights: a vase, two books and a bowl. One large picture before several small ones, middle at 1450 above the floor. Leave most surfaces empty. Plants where daylight reaches them. A thing without a use or a story goes out.

## Signs of a design that is not finished

Every piece against a wall. A rug like a postage stamp. A sofa that looks at nothing. Lamps that do not belong to anything. Cabinets of five widths. Gaps of 50 to 200 beside cabinets. Empty walls beside crowded ones. Four woods. Everything the same height.
