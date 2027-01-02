# Planting

## Three layers

1. **Trees** give height, shade and scale. Place them first: one to shade where people sit, one to end a view, a group to hide or to shelter.
2. **Shrubs and hedges**, from knee to eye, make the edges. They cover the foot of a wall, the corners of the house and the fence.
3. **Low plants and beds** join the shrubs to the ground along paths and the terrace.

Each bed has at least two layers, the higher one at the back. A single row of shrubs along a wall is not planting.

## How many, and how

- Choose few: one or two trees, two or three shrubs, one or two low plants. Repeat them everywhere.
- Groups of three or five of the same plant, as an uneven triangle and not in a row, with different heights. Write `height` on each: 900, 1200, 1050.
- Formal gardens do the opposite: the same plant at the same distance and height, in line with the house. Do one or the other.
- Beds are deep: 1000 at the least, 2000 beside a large wall. Let them widen at corners.
- Neighbours in a group may touch. Trees stand about as far apart as one is wide.
- Leave about a third of the planted ground to one calm surface, such as a lawn, sand or ground cover.

| Plant in DraftTour | Leaves reach to each side | From the building |
|---|---|---|
| `tree` 5500 high | 0.45 of its height, 2500 | 2500 |
| `tree` 7500 to 12000 | 3400 to 5400 | 4500 |
| `palm` | 0.6 of its height | 2500, and its leaves may reach over a roof |
| `pine` | 0.25 of its height | by height, as a tree |
| `shrub` | 0.7 of its height | 600, and under the sill in front of a window |
| `climber` | as wide as it is high | on the wall, within 600 |

`planting: realistic` for anything that is shown to people. Plant at the size it has after some years, and say which. `height` is free, so the same `tree` can be a small frangipani or a large shade tree.

## Names

Every plant gets a `name` with the botanical one in brackets, and a flowerbed and a hedge a `plant`. They go into the garden schedule. `SPECIES` in `drafttour/outside.py` lists common ones. The name does not change how a plant looks: a `flowerbed` shows flowers of mixed colours, whatever its `plant` is. Where the idea needs one colour, or leaves only, use groups of `shrub` or library models there. Never name a plant that does not grow in that climate. When you are not sure, say so and leave it to a local nursery. Avoid plants that are known as invasive there.

## Models or `plants`

Plants under `outside` are light: hundreds are fine. Models of a library look better close by, and each costs a phone 2,000 to 12,000 triangles. Use models for the few trees people stand beside, and `plants` for groups further away. A model in `items` has `type: plant`, `model`, `at` as its middle, and `angle`: turn each copy differently.

The Garden collection has ferns, big-leaf plants, anthuriums, gazanias, shrubs, rocks and planters. The Maldives collection has coconut palms, a screwpine and sea lettuce, and grows: read its list in Studio or in `library.json` rather than guess a name.

## Hot and wet by the sea: the Maldives

Shade is worth more than lawn. Salt, wind and poor coral sand decide what lives. Names in Dhivehi help with a local nursery.

| Plant | Dhivehi | Height, m | Use it | Salt and wind |
|---|---|---|---|---|
| Sea lettuce (Scaevola taccada) | Magoo | to 3 | first row on the beach, loose hedge, windbreak | very hard |
| Beach heliotrope, octopus bush (Heliotropium arboreum) | Boshi | 4 to 6 | front row, alone or in threes, silver leaves | very hard |
| Ironwood (Pemphis acidula) | Kuredhi | 4 to 6 | on rock at the water, slow, sculptural | very hard, sea at its roots |
| Screwpine (Pandanus odoratissimus, tectorius) | Maakashikeyo, Boa kashikeyo | to 15, tectorius smaller | second row, holds sand, striking roots | very hard |
| Nit pitcha (Guettarda speciosa) | Uni | 5 to 10 | second row, scented white flowers | very hard |
| Portia tree (Thespesia populnea) | Hirun'dhu | 6 to 10 | shade for a street or a yard | very hard |
| Sea hibiscus (Hibiscus tiliaceus) | Dhiggaa | 3 to 10 | wide shade, wider than high: give it room | hard |
| Coconut palm (Cocos nucifera) | Dhivehi ruh | 20 to 30 | groups of three to five, height and movement | hard, suffers from drought |
| Sea trumpet (Cordia subcordata) | Kaani | to 15 | broad shade, orange flowers | behind the first rows |
| Sea almond (Terminalia catappa) | Midhili | 10 to 25 | large shade tree, drops its leaves | wind yes, spray less |
| Frangipani (Plumeria obtusa, rubra) | Gulchampa | 4 to 5 | courtyard, entrance, beside a terrace | hard |
| Indian mulberry (Morinda citrifolia) | Ahi | 3 to 10 | screen, under palms | very hard |
| Breadfruit (Artocarpus altilis) | Ban'bukeyo | to 30 | inland shade and food, large plot | keep away from the beach |
| Banyan (Ficus benghalensis) | Nika | to 25 | a public square, never beside a house | – |

- Beds and pots behind shelter: spider lily, ixora, periwinkle, hibiscus, ferns and big-leaf plants in the shade. Bougainvillea on walls and pergolas, in full sun.
- Keep coconut palms 1500 or more from seats, tables, the pool and parked cars, or have the nuts cut. A leaning palm drops them where its crown is.
- Plants with big roots, such as banyan, sea almond and breadfruit, stay far from walls, wells and septic tanks.
- Sea poison tree (Barringtonia asiatica, Kin'bi) and oleander are poisonous: not where children play.

## Other climates

- **Dry and hot, Mediterranean:** olive, stone pine, rosemary, lavender, agapanthus, gravel instead of lawn. Silver and grey greens, few flowers.
- **Mild and wet, northern Europe:** birch, apple, maple, beech or yew hedges, hydrangea, lawn. Plan for winter: half of it evergreen.
- **Cold:** spruce and pine for shelter on the windy side, birch for light, leafy trees on the sunny side so that winter sun reaches the windows.

North of the equator shade comes from trees to the south and west, south of it from the north and west. Near the equator the sun is high: only what stands overhead gives shade at noon, and low sun comes from the east and the west.
