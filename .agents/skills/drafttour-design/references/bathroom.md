# Bathrooms

The drain of the toilet fixes the plan: leave it where it is unless the user agrees to move it.

1. From the door you see the washbasin, not the toilet. Turn the door, or put the toilet behind a half wall or the vanity.
2. **Washbasin** near the door and the daylight. 600 to 1000 wide for one, 1200 to 1400 or more for two bowls. Mirror as wide as the vanity, light at both sides of it or a strip along it, not only above the head.
3. **Toilet** with 450 from its middle to a wall or the next piece, 380 at the least, and 600 to 750 free in front.
4. **Shower** at the end, away from the door: 900 x 900 is comfortable, 800 x 1200 easier to step into, 760 square the smallest. A fixed glass panel of 800 to 1000 without a door when the shower is 1200 or longer.
   `type: shower` with its back to a wall: `glass` names the sides that are not walls (`front`, `left`, `right`), `opening` the side of the way in, and `metal` the taps. From 1200 wide it is a walk-in, narrower ones get a glass door that opens outwards: keep its swing free. Tile its walls in `wall_finishes`.

```yaml
- {type: shower, at: [150, 150, 1550, 1050], face: down, glass: [front, right], opening: left, metal: brass}
```

5. **Bath** along a wall, 1700 x 750. Free-standing only with 150 or more around it, better 300.
6. Free floor of 750 in front of everything. 1500 round for someone in a wheelchair.
7. A closed cabinet, hooks or a rail within reach of the shower, a shelf in the shower.

## Make it look designed

- One tile on the floor and in the shower, one calm wall colour or a second tile. Tile the wet walls to the ceiling, the rest to 1200 or not at all.
- A floating vanity (`design: vanity`) and a wall-hung toilet show more floor, so the room looks larger.
- One metal for the taps, the shower, handles and hooks.
- Warm wood on the vanity stops a white room from looking cold.
- Two lights: general, and at the mirror. In a small guest toilet a dark wall with one good lamp is better than plain white.

Ventilation, falls to the drain, waterproofing and the distance of sockets from water belong to a professional. Name them.
