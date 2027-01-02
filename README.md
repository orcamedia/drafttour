# DraftTour

**Turn floor plans into immersive 3D experiences.**

### Live demos: [apartment](https://orcamedia.github.io/drafttour/) and [house with a pool](https://orcamedia.github.io/drafttour/house.html)

Walk around a made-up apartment, or a house with four bedrooms, a balcony, a garden and a pool, in your browser. Press the moon to see
either of them at night. Works on phones, and on VR headsets with **View in VR**.

[![A walk through the Lagoon Apartment demo](docs/tour.webp)](https://orcamedia.github.io/drafttour/)

| 3D overview | CAD drawing |
| --- | --- |
| ![The apartment seen from above, with dimensions](docs/overview.png) | ![The same apartment as a dimensioned A3 sheet](docs/plan.png) |
| ![The house from its garden, with the spa, the pool, the terrace and the balcony](docs/house.png) | ![The ground floor of the house: guest suite, stairs, kitchen with an island, and sliding doors to the terrace](docs/house-plan.png) |

Describe a floor plan in one text file and get an editable DXF, a print-ready A3 sheet, a room schedule and a furnished 3D tour in a
single HTML file that works on phones, computers and VR headsets. Every size is shown in millimetres and in feet and
decimal inches (`5' 8.9"`).

## Install

Download the app for your computer from the [latest release](https://github.com/orcamedia/drafttour/releases/latest).

**The Mac app** (macOS 14 or newer) needs nothing else and works offline. Choose **apple-silicon** for an M1 or newer, or **intel**
for an older Mac; **About This Mac** in the Apple menu says which you have. Open the disk image, drag **DraftTour** into **Applications** and open it from there. Studio opens in the app's own window, and
so does a tour or a built file that you open. Closing the window quits the app.

- The app from the release is signed and checked by Apple, so macOS only asks once whether to open it. A copy that
  [somebody made themselves](#make-the-mac-app) without Apple's check is blocked the first time: open
  **System Settings → Privacy & Security** and choose **Open Anyway**.
- To update, quit it and drag the new one over the old one. To remove it, put it in the Trash. Your projects are
  [kept somewhere else](#where-projects-are-kept) either way.
- Quitting asks first when your plan has changes that are not saved, or when pictures or light are still being made.
- A download asks where to save it. Web addresses open in your browser, and **File → Open in Browser** shows Studio there too.
- If Studio ever stops while your plan has changes, the plan stays on screen: choose **Export**, then **Export YAML**, to keep them. The Windows app
  does the same.
- Room pictures work at once. In the app for Apple silicon they have the quality of a photo and realistic light works too. The first use of each takes up to
  a minute longer. On an Intel Mac both need [Blender](https://www.blender.org) 5. The tour check needs Google Chrome.
- Publishing to GitHub and the other options of `build.py` need the folder version below.

**The Windows app** (Windows 10 or 11, 64-bit) is an installer of about 170 MB. Open it and follow the steps. It needs no administrator. Studio opens in the app's own
window, and so does a tour or a built file that you open. Closing the window quits the app.

- The installer is not signed yet, so Windows may say that it protected your PC. Choose **More info**, then **Run anyway**.
- To update, run a newer installer. To remove it, use **Settings → Apps**. Your projects are
  [kept somewhere else](#where-projects-are-kept) either way.
- Closing asks first when your plan has changes that are not saved, or when pictures or light are still being made.
- A download asks where to save it, and web addresses open in your browser.
- The window is shown by WebView2, the part of Microsoft Edge that Windows 11 has and Windows 10 nearly always has. On a PC without
  it, Studio opens in your browser as before; then keep the small DraftTour window open while you work. To have it that way on any
  PC, set the environment variable `DRAFTTOUR_BROWSER` to `1`.
- Room pictures have the quality of a photo and realistic light works, both without Blender. The app works them out on the processor, so a
  picture can take minutes and light takes several minutes for each floor, at **Normal** about four times as long. Studio says so and starts with the shorter choice.
  With [Blender](https://www.blender.org) 5 installed both use a suitable graphics card instead, which is many times faster.
- The tour check uses Chrome or Edge, so nothing has to be installed. **View on headset** needs
  `openssl`, which Windows does not have; putting the tour on an `https://` web host works instead.

**From the folder on a Mac**, nothing has to be installed first either:

1. On the [project page](https://github.com/orcamedia/drafttour), choose **Code**, then **Download ZIP**, and open the file.
2. Put the folder where you want to keep it, such as your home folder.
3. Double-click **Open Studio.command** in it.

The first start needs the internet and takes a few minutes. It downloads Python and the parts Studio needs into
the folder itself, which then takes about 500 MB, and 34 furniture models (16 MB) that are [kept once](#models-that-are-kept-once)
beside your projects. If you already have [uv](https://docs.astral.sh/uv/), it uses that. Later starts are immediate and work offline.

If macOS says that the file cannot be opened because it was downloaded, open **System Settings → Privacy & Security** and choose
**Open Anyway** next to its name. This is needed once.

**To update**, download it again and replace the folder. Your projects and firm details are [kept somewhere else](#where-projects-are-kept),
so first let Studio move any project that is still inside the old folder. The next start
sets the new folder up again. With `git pull`, it installs only what changed.
**To remove it**, delete the folder.

**For the command line**, or on Linux, you need uv and Python 3.12 or newer:

    git clone https://github.com/orcamedia/drafttour.git
    cd drafttour
    uv venv .venv --python 3.12
    uv pip install --python .venv/bin/python -r requirements.txt
    .venv/bin/python build.py _starter          # builds the example into projects/_starter/output/

On a Mac, starting Studio once also does the two `uv` steps.

Optional: the tour check needs a browser (`.venv/bin/playwright install chromium`, or Chrome). Baking indirect light needs
Node and Blender 5, or [Cycles alone](#cycles-without-blender); if they are not found, set `BLENDER` or `NODE` to their full path. The VR test server needs openssl.
Still and panorama rendering needs Node, and Blender 5 or a C++17 compiler. With Blender the pictures have the quality of
a photo and are made on the graphics chip. So they are without Blender on a Mac with Apple silicon, and on Windows on the processor, once
[Cycles is made](#cycles-without-blender). Otherwise the small renderer draws them on the processor: it needs
a compiler such as Clang or GCC. On macOS, install the Xcode Command Line Tools with `xcode-select --install`. Set `CXX` to
the compiler's executable path if it is outside your PATH.
Reading the sizes written on a picture needs RapidOCR, about 165 MB with what it uses:
`uv pip install --python .venv/bin/python rapidocr-onnxruntime==1.4.4`. It reads on this computer and sends nothing.
Developed on macOS. Every pull request is also tested on Windows. On Linux, only the [team server](#run-it-for-your-team) has been tried.

## Use it with Claude

This folder is also a Claude Code skill: [SKILL.md](SKILL.md) teaches Claude to read a floor plan image, write the
project file, build it and check the result. Clone it to `~/.claude/skills/drafttour`, install it as above, then
give Claude a floor plan and ask for a 3D tour. Without Claude, write the project file yourself as described below.

### Connect an AI assistant

With `build.py --mcp` an assistant can work on your projects from its own window: Claude, Codex, Cursor or any other app that speaks the
[Model Context Protocol](https://modelcontextprotocol.io). Ask, for example, "Put a dining table for six in the living room of Reef House copy, and
show me." It reads the plan, looks up how to write a part, makes the change, measures it and looks at pictures of the result.

It needs DraftTour in a folder, [installed for the command line](#install). The Mac and Windows apps do not have it yet. The assistant's app starts it by itself, so
there is nothing to keep open. Put in the full path of your folder. For Claude Code:

    claude mcp add drafttour -- /path/to/drafttour/.venv/bin/python /path/to/drafttour/build.py --mcp

For the Claude app, choose **Settings → Developer → Edit Config**, add this and start the app again. Other apps take the same two lines in settings of their own:

```json
{"mcpServers": {"drafttour": {
  "command": "/path/to/drafttour/.venv/bin/python",
  "args": ["/path/to/drafttour/build.py", "--mcp"]}}}
```

On Windows the program is `.venv\\Scripts\\python.exe`, with each `\` written twice. For projects in another folder, add `"--projects", "/path/to/projects"`.

| It can | With |
|---|---|
| List your projects, and read a plan or one part of it | `projects`, `read_plan` |
| Read how plans are written and rooms are designed | `guide` |
| Find furniture on this computer | `find_models` |
| Start a project: empty, from a plan, as a copy, or from a DXF, DWG or PDF | `new_project` |
| Change a plan | `change_plan` |
| Measure it, and say what to correct | `check_plan` |
| See the floor plan, the site plan, a room, the garden, or the view from any place, also at night | `picture` |
| Make the tour, sheets and schedules | `build` |

- It cannot delete or publish anything, and it reaches only the projects that Studio lists. To start from a drawing it opens the DXF, DWG or PDF file it is given.
- A change that DraftTour would refuse is not saved. Before each change the plan goes into the project's `backups` folder, and **Earlier versions** in Studio brings it back.
- With the project open in Studio, save there first and load the page again after the assistant's change. Neither writes over the other without saying so.
- **What the assistant reads goes to the AI service behind it**: the plans it opens, with their notes and prices, and the pictures it asks for. Use it
  only for projects that may be shared with that service. DraftTour itself opens no port for it and sends nothing.

**To let an AI work on the code**, such as Claude, Codex, Cursor, Copilot or Gemini, give it this repository. [AGENTS.md](AGENTS.md) tells
it where things are, which test to run and what to leave alone; `CLAUDE.md` and `GEMINI.md` only load that file. `tools/setup.sh` installs what the
work needs on a Mac or Linux. In Claude's web sessions it runs by itself, from `.claude/settings.json`, which also keeps Claude
from reading the built demos and the calculated light. For another service on the web, name `tools/setup.sh` as its setup script.

## Make a new tour

1. **Start a project**

       .venv/bin/python build.py --new "Acme House"

   Your projects go into `Documents/DraftTour/projects`, apart from the program. See [where projects are kept](#where-projects-are-kept).
2. **Edit `acme-house/plan.yaml` there.** It starts as a small working example with every setting explained.
   Ask the client for the original DWG or DXF first: a DXF can fill in most of the file, see below. With only an image,
   measure it in pixels and multiply by `mm_per_px` (a written dimension divided by its length in pixels).

3. **Build it**

       .venv/bin/python build.py acme-house

4. **Check it.** If you filled in `reference`, open `output/check-against-original.png`. It draws your plan over the
   client's image: walls in red, windows and furniture in blue, doors in green. The image has to be a PNG, JPEG or WebP
   inside the project folder, up to 80 megapixels.

5. **Bake the light** when the layout is final (about 2 to 3 minutes on an M5 Pro):

       .venv/bin/python build.py acme-house --bake

   Blender, or [Cycles alone](#cycles-without-blender), works out how light spreads through the rooms, and the tour shows the result. It is kept in
   `<name>/light/`. If you then change walls, furniture or ceiling fittings, the tour goes back to simple
   live light until you bake again; the build tells you. Renaming rooms or editing notes does not need a new bake.
   In Studio, choose **Lighting**, then **Make realistic light**.

6. **Check the tour.** This opens it in a hidden browser, walks into every room, plays the tour and tests the phone
   layout. It lists anything wrong and saves pictures of every view in `output/check/`; `check.html` shows them together.
   In Studio, choose **Check every room** after **Build files** or **Tour**. The command line does the same:

       .venv/bin/python build.py acme-house --check

## Angled walls and several floors

- **Angled walls:** give a wall as a `path` with a `thickness`, and the doors and windows in it as a `line`. Furniture
  takes an `angle`, and a room with slanted sides a `shape`.
- **Several floors:** list them under `floors`, lowest first, and add `stairs` (straight, L, U, three flights or spiral) or `lifts`. Stairs with a `color`, such as `"#8a4a2b"`, are of
  timber: steps between two sides, open behind, with a railing of the same wood. The tour gets a button
  for each floor. Visitors walk up the stairs, or tap them, and choose a floor in front of a
  lift. In VR, pointing at the stairs moves you to their other end, and pointing into a lift to its next floor.
  A lift has a door on one side (`door`), and can have one on another (`second_door`), so people walk through it. Both open on every floor,
  unless `opens` says for each floor which one does.
  Each floor gets its own CAD sheet and its own light, so a change on one floor only needs that floor baked again.

The starter file explains each setting. `projects/reef-house` is a whole house with two floors, a garden and a pool. Its furniture is from
the collections, which DraftTour takes from the internet the first time. A [small house](tests/projects/reef-house/plan.yaml) has walls at an angle.

## Realistic furniture

Any item can be shown with a real 3D model instead of the built-in shape. The floor plan, the CAD drawing and the
walking routes work as before.

    items:
      - {type: chair, at: [4050, 6350], face: left, model: armchair}       # [x, d] of its middle: keeps the model's real size
      - {type: cabinet, at: [800, 4500, 2900, 4900], model: sideboard}     # four numbers: fitted to this footprint
      - {type: box, at: [2000, 3000], model: my-sofa.glb}                  # your own file, inside the project folder

![Every model in the library](docs/library.webp)

- **Seating:** `armchair`, `lounge_chair`, `classic_armchair`, `rocking_chair`, `dining_chair`, `bar_stool`, `round_stool`, `pedestal_stool`, `ottoman`, `sofa_2`, `sofa_3`, `corner_sofa`
- **Tables:** `round_coffee_table`, `stone_coffee_table`, `side_table`, `plant_stand`, `wooden_table`, `round_table`
- **Bedroom:** `single_bed`, `small_double_bed`, `queen_bed`, `double_bed`, `king_bed`, `nightstand`
- **Storage:** `sideboard`, `drawer_chest`, `drawer_shelf`, `steel_shelf`, `cube_shelf`, `slim_shelf`, `wardrobe`
- **Kitchen:** `base_unit`, `drawer_unit`, `sink_unit`, `oven_unit`, `dishwasher`, `washing_machine`, `tall_unit`, `tall_oven`, `fridge`, `wall_unit`, `cooker_hood`
- **Pantry:** `coffee_machine`, `electric_kettle`, `white_kettle`, `kettle`, `teapot`, `toaster`, `microwave`, `air_fryer`, `rice_cooker`, `dish_rack`, `glass_holder`, `mugs`, `canisters`, `water_dispenser`
- **Lighting:** `globe_pendant`, `ceiling_fan`, `desk_lamp`, `lagoon_wall_sconce`, `arc_vanity_light`, `reed_flush_ceiling_light`, `line_chandelier`
- **Decor:** `wall_picture`, `arched_mirror`, `wall_aircon`, `photo_frame`, `books`, `slim_vase`, `wide_vase`, `wooden_bowl`, `basket`, `whale_statue`
- **Plants:** `small_plant`, `leafy_plant`
- **Outdoor:** `garden_set`, `picnic_table`

`oven_unit` has a hob, `tall_oven` a microwave, and `wardrobe` is 900 wide, so put several in a row. For a wardrobe of any
other width, [make one to measure](#design-custom-furniture).

The beds go by the width of their mattress: `single_bed` 900, `small_double_bed` 1200, `queen_bed` 1500, `double_bed` 1600
and `king_bed` 1800. On the plan `small_double_bed`, `queen_bed` and `king_bed` are as wide as their mattress and 2060 long,
so the four numbers of a bed on a drawing fit them as drawn. Their covers hang past that in the tour only, and are in
nobody's way. `single_bed` and `double_bed` are older and as large as their covers, 1238 by 2244 and 1959 by 2248, so
place those by their middle, `at: [x, d]`. When a bed does not fit its place, the build names the one that does.

`type` decides the symbol on the drawing; `chair` always needs a model. For a table or bar with separate seats, give it
`seats: 0`. The most is 100. A desk without a model has a monitor on it; `computer: laptop` puts an open laptop there instead.
`drawers: left` or `drawers: right` puts three drawers under that end of the desk, as the person sitting at it sees
it, in place of the legs there. `lamp: false` leaves the lamp off the desk.

Furniture without a model takes more settings. In Studio, select a piece to choose them, or several of the same type to change them all:

| Type | Settings |
|---|---|
| `sofa` | `seats`: how many seat cushions |
| `table` | `seats`: chairs on each side, `ends: true` a chair at each end, `chairs: dining` wooden chairs, `height` 500 to 950 |
| `desk` | `chairs: dining` a wooden chair, or `none`, so that you can place a chair of the library there. `height` 600 to 1300 |
| `bench` | `seats`: desks in a row, `chairs` as for a desk, `plants: false` |
| `bar` | `seats`: stools |
| `bed` | `headboard`: its height, 300 to 1600, or 0 for none. `pillows`: 0, 1 or 2 |
| `coffee_table` | `height` 200 to 700 |
| `cupboard`, `divider` | `height` from 600 to the ceiling |
| `shelf`, `locker`, `box` | `height`, and `material` for a box |

What you leave out follows the size of the piece. `angle` turns any piece by degrees, clockwise around its middle. In Studio, type it under
**Angle**, or press Shift+R to turn a piece by 15 degrees. R turns it by 90.

A `basin` without a model is a washbasin on two drawers, with a tap and a mirror. From 750 mm wide it is a bowl on a
worktop, and from 1400 mm it has two. `design: vanity` makes it a floating wooden vanity with a brass tap, a lit open
shelf, an arched mirror and, from 1000 mm wide, round wall lights. `mirror: arched`, `square` or `none` chooses the mirror
of either one, and `wall_lights: false` leaves the lights of a vanity off. A basin in front of a window has no mirror. In
Studio, select the basin to choose all of these.

    items:
      - {type: basin, at: [350, 150, 1450, 600], design: vanity}
      - {type: basin, at: [2300, 150, 2850, 600], mirror: arched}

**A bathtub** is `type: tub`. It stands free, with a tap on the floor behind it, so `face` points away from the tap. It needs 1300 mm
one way and 700 the other. `height` is 450 to 750 (580 without it) and `metal`, for the tap, is `chrome`, `black` or `brass`.

`tint` makes a tub, or the bowls of a basin, of clear glass in that colour. A basin needs a bowl for it: 750 mm wide or more, or `design: vanity`.
In Studio, choose the glass under **Tub made of** or **Bowl made of**.

    items:
      - {type: tub, at: [2000, 200, 3800, 1150], tint: "#b5651d", metal: brass}
      - {type: basin, at: [350, 150, 1450, 600], design: vanity, tint: "#b5651d"}

**A shower** is `type: shower`, with its back against the wall and `face` to where you step in. It has a level floor with a
drain, a rain head, a hand shower and glass:

    items:
      - {type: shower, at: [150, 150, 1650, 1050], glass: [front, right], opening: left, metal: brass}

`glass` is `front` (as it is without the word), `left`, `right`, a list of them, or `none`. Left and right are as you see
the shower from the front. Leave out the sides that are walls. From 1200 mm wide it is a walk-in shower: fixed glass at the
front, and a way in of 500 to 700 mm beside it, at the `opening`: `right` (the usual one) or `left`. A bar
across the corner holds the glass to the side wall, clear of a window at the back. A narrower one has a
glass door that opens outwards, hinged at that side, and its swing is on the drawing. `metal` is `chrome`, `black` or `brass`. A shower needs
700 mm or more each way. In the tour you can walk into a walk-in shower, but not into one with a door. In Studio, choose shower under Add to plan, then select it for these settings.

See the [bathroom](examples/bathroom.yaml). These mirrors show the room, and what moves in it, to someone who walks up to them in the tour. The two nearest ones
do so at a time. In a headset, in the overview and beyond 6 m they are plain grey glass.

In a tour with calculated light, polished stone, steel, glass and other shiny surfaces reflect the room they stand in: its windows, walls and
furniture. The tour takes a picture of a room when someone first walks in, spread over a few frames, and a new one after a door has moved. The picture is taken from
one place, so a reflection is close, not exact, and does not show the person. A room with more than 16 walls is taken for a rectangle. Under a
roof the slopes count, up to four, but not the ceilings of dormers. In a headset, in the overview and without calculated light these surfaces reflect a plain studio.

A `locker` is a row of steel lockers with a door about every 600 mm. It is 1800 mm tall, and a `shelf` 2100, until
you give `height`. A post is a `box` with `height`, `above_floor` and `material`.

A `wall_light` is a metal tube on the wall that lights the wall above it, below it and softly behind it. `at` is its place on
the drawing, from the wall to its front: as wide as the tube, 30 to 200, and at least 15 deeper. Over wall panels, start at the wall
as well, not at the panel. In Studio, choose wall light under Add to plan. It never stands in the way of walking.

```yaml
items:
  - type: wall_light
    at: [570, 150, 630, 260]      # a tube 60 thick, 110 out from the wall
    height: 650                   # its length, 150 to 2400
    above_floor: 1250             # its lower end
    metal: brass                  # or black, chrome
    shine: around                 # up, down and behind. Or both (up and down), up, down
    tone: warm                    # or neutral, cool
    beam: even                    # or a cone: narrow, medium, wide
```

Everything but `at` may be left out: these are the usual values. See the [example](examples/wall-lights.yaml).

**Small things** use `type: decor`. They show in the tour, stay off the drawing and are never in the way of walking. Pendants and
fans hang from the ceiling, and pictures, mirrors, wall units and the air conditioner `wall_aircon` on the wall, at a height you can change with `above_floor`. For something
on a table, `above_floor` is the height of the table. The editor fills that in when you drop it there:

    items:
      - {type: decor, at: [2600, 1900], model: ceiling_fan}
      - {type: decor, at: [1900, 6450], above_floor: 491, model: wide_vase}

**A kitchen, or a wall of wardrobes,** is a list of units, from left to right as you stand in front of them. `above` hangs a
second row on the wall, for wall units and the cooker hood. A number leaves a gap, in mm:

    items:
      - type: kitchen
        at: [2900, 200, 5900, 800]
        face: down
        model: [drawer_unit, oven_unit, dishwasher, sink_unit, tall_unit]
        above: [wall_unit, cooker_hood, 600, wall_unit]

The units are 600 wide (`fridge` and `wardrobe` 900) and are stretched a little to fill the place; the build warns you when that is too much. The drawing shows
the sink, the hob and the tall units.

**What stands on the worktop** is in the Pantry group: a coffee machine, an electric kettle in steel or in white and one for
the hob, a teapot, a toaster, a microwave, an air fryer, a rice cooker, a dish rack with plates in it, a rack with glasses, mugs
on a tray and jars. They are small things, so give each the height of the worktop it stands on, 900 for these units. `face` turns its front. The editor does
both when you drop one on a worktop, a table or a shelf. `water_dispenser` stands on the floor:

    items:
      - {type: decor, at: [3400, 520], above_floor: 900, face: down, model: coffee_machine}
      - {type: decor, at: [4700, 480], above_floor: 900, face: down, model: dish_rack}
      - {type: box, at: [6300, 450], face: down, model: water_dispenser}

**Cabinets with a size of their own.** Write a unit as `{unit: ..., width: ...}` instead of only its name:

    items:
      - type: kitchen
        at: [150, 150, 3950, 750]
        model:
          - {unit: fridge, height: 2650}                     # cupboards fill the place above it
          - {unit: tall_oven, height: 2650}
          - {unit: base_unit, width: 450}
          - {unit: sink_unit, width: 800}
          - {unit: drawer_unit, width: 1050, drawers: 2}
        above: [1500, {unit: wall_unit, width: 450, height: 1150}, 800, {unit: wall_unit, width: 1050, height: 1150, doors: 3}]
        fronts: {base: "#b9ad94", tall: "#b9ad94", wall: "#efe9dd", worktop: "#f4f1ea"}

| Unit | You can set |
|---|---|
| `base_unit` | `width` 150 to 1200, `doors` 1 to 4, each 100 or wider, `drawers` 1 or 2 side by side above the doors |
| `drawer_unit` | `width` 150 to 1200, `drawers` 1 to 5 |
| `wall_unit` | `width` 150 to 1200, `doors` 1 to 4, `height` 300 to 1500, `start` 1000 to 2400: where it starts above the floor, normally 1500, `niche` 100 to 600: open below the doors, as a part of the height |
| `tall_unit` | `width` 150 to 1200, `doors` 1 to 4, `height` 1800 to 3600 |
| `tall_oven`, `fridge` | `width`, `height`: from its own height up, the rest becomes a cupboard |
| `filler`, `side_panel`, `wall_filler` | Plain boards, `width` 10 to 150: a strip in the base run, a full-height board (`height` 1800 to 3600), and a strip in `above` (`height` 300 to 1500) |
| other units | `width`. They are stretched, from 65% to 150% of their own width |

**Hobs, hoods, glass and a black fridge.** `with` says what a unit is made with:

| Unit | `with` can be |
|---|---|
| `base_unit`, `drawer_unit` | `gas_hob` or `induction_hob`, on a unit at least 500 wide. From 840 wide a gas hob has five burners |
| `wall_unit` | `glass_doors` with slim black frames, `framed_glass` with frames in the colour of the fronts, `open_shelves`, or `hood` for a slim hood under a closed cabinet |
| `tall_unit` | A wardrobe that shows what is in it: `hanging` (one rail for long clothes), `double_hanging` (two rails), `shelves`, or `hanging_drawers` (a rail over three drawers) |
| `tall_oven`, `oven_unit` | `black_oven` |
| `fridge` | `black_doors`, for two tall black doors, or `black_bottom_freezer`, for one wide door with a freezer below |

    model: [{unit: drawer_unit, width: 900, with: gas_hob}, {unit: fridge, height: 2600, with: black_doors}]
    above: [{unit: wall_unit, width: 900, with: hood}]

Glass cabinets and shelves have a strip of light that glows with the lamps, but does not light the room. See the
[kitchen with all of them](examples/kitchen-details.yaml).

**Wardrobes and dressing rooms.** A `tall_unit` with one of those four is open, with clothes in it, and has a shelf with boxes at the top.
With `doors` it gets that many glass doors in slim black frames. `under_lights: true` adds a strip of light under its top shelf.
Rails, shelves and drawers are on the elevations and in the cabinet list:

    items:
      - type: cabinet
        at: [150, 150, 3450, 750]
        model:
          - {unit: tall_unit, width: 900, height: 2400, with: hanging}
          - {unit: tall_unit, width: 900, height: 2400, with: double_hanging}
          - {unit: tall_unit, width: 600, height: 2400, with: shelves}
          - {unit: tall_unit, width: 900, height: 2400, with: hanging_drawers, doors: 2}
        under_lights: true
        wood: true
        fronts: {tall: "#b98a5c"}

See the [dressing room](examples/dressing-room.yaml). In Studio, open the cabinet designer and start with Wardrobe or dressing room.

**L and U shapes.** One item can hold a run along the wall and a side at its left, its right or both. The corners, one worktop without
seams and the wall cabinets around the corner are drawn for you:

    items:
      - type: kitchen
        at: [150, 150, 4150, 2900]                       # around the whole kitchen
        model: [base_unit, {unit: sink_unit, width: 800}, dishwasher, {unit: base_unit, width: 400}]
        left:
          model: [fridge, tall_oven, {unit: drawer_unit, width: 800}]
          above: [1500, {unit: wall_unit, width: 800}]
        right:
          model: [drawer_unit, oven_unit, {unit: base_unit, width: 900}]
          overhang: 300
        splashback: 600

| Setting | What it does |
|---|---|
| `left`, `right` | A side in front of the run, with its own `model` and `above`. Units go from left to right when you face that side, so the left one ends at the corner and the right one starts there |
| `overhang` | On a side: it stands free, with a closed back and a worktop that reaches this far past it, 20 to 600. It cannot have `above` |
| `corner` | How far a corner reaches along both walls. Normally 50 more than the cabinets are deep, a closed corner. With 150 more, or above, it has doors |
| `depth` | How deep the cabinets are, 350 to 900. Normally 600. Give a side its own `depth` when it is slimmer or deeper than the run along the wall |
| `tall_depth` | How deep the tall cabinets, ovens and fridges are, 350 to 900, when they stand out from the rest |
| `splashback` | A panel this high above the worktop, 50 to 600. Also for a straight run. Colour it with `splashback` in `fronts` |

`model` holds only the units between the corners. A wall unit beside a corner is carried on into it; start or end with a gap to leave
that corner open. The gap can be `0` when the units below are just as wide. See the [U-shaped kitchen](examples/joined-kitchen.yaml).

**Islands.** Add `island` to a run and it stands free, with one worktop over all of it:

    items:
      - type: kitchen
        at: [1000, 1850, 3560, 3100]                     # around the whole worktop
        face: up                                         # the way the units in model look
        model: [dishwasher, {unit: sink_unit, width: 800}, drawer_unit, {unit: base_unit, width: 500}]
        island:
          model: [{unit: base_unit, width: 900}, {unit: drawer_unit, width: 700}, {unit: base_unit, width: 900}]
          depth: 350
          overhang: 300
          ends: waterfall

| Setting in `island` | What it does |
|---|---|
| `model` | Cabinets on the other side, from left to right when you face them. Without it the back is closed with a panel |
| `depth` | How deep those cabinets are, 350 to 900. Normally both sides are equally deep |
| `overhang` | How far the worktop reaches past the back, 20 to 600. Leave about 300 for stools |
| `ends` | `waterfall` takes the worktop down to the floor at both ends, 30 thick. `panel` closes them with a board of 20. Without it you see the sides of the cabinets |

| `hood` | A flat steel hood this wide, 500 to 1500, over the first hob of the island. It hangs 1650 above the floor, and its duct reaches the ceiling |
| `bar` | A raised bar over the overhang, with its top this high above the floor, 1000 to 1200. A low panel on the worktop carries it. It needs an `overhang` of 150 or more |

The main units get the depth that is left. Only units that fit under a worktop can be used. An island has no wall cabinets or
splashback, and a sink or hob cannot be at the back when there is a bar. Add stools as items of their own. See the [island kitchen](examples/island-kitchen.yaml) and the
[island with a hood and a bar](examples/bar-island.yaml).

**Plain fronts, plinth and lights.** These finish a whole kitchen, straight or joined:

    handles: channel
    plinth: 140
    under_lights: true
    fronts: {plinth: "#59645d"}

| Setting | What it does |
|---|---|
| `handles` | `bar` for slim black bars, as usual, `brass` for short brass bars, or `channel` for plain fronts with a finger gap above them |
| `wood` | `true` gives the fronts and sides a wood grain, in the colours of `fronts`. Photo renders show the colour without the grain |
| `plinth` | How high the plinth is, 60 to 200. Normally 100. The worktop stays at 900 |
| `under_lights` | `true` for a strip of light under every wall cabinet. It lights the worktop in realistic light (`--bake`) and in photo renders, as bright as the plan's lamps. In the simple live light it only glows |
| `wall_start` | Where the wall cabinets and the cooker hood start above the floor, 1000 to 2400. Normally 1500. One unit can have a `start` of its own, such as a higher hood. Their tops move with them, so change each `height` as well to keep the tops in line |
| `top_panel` | A board this high on top of the wall and tall cabinets, 10 to 400, to close the space up to the ceiling |

See the [plain kitchen](examples/plain-kitchen.yaml), and the [framed kitchen](examples/framed-kitchen.yaml) with framed glass, a niche, side panels and a board above. In the [kitchen with lower wall cabinets](examples/wall-cabinets.yaml) the hood starts higher than the rest.

**Wood and stone.** `finishes` makes the parts of a run of real materials, by the same names as `fronts`:

    finishes: {base: walnut_veneer, tall: walnut_veneer, worktop: white_marble}
    fronts: {wall: "#efe9dd"}

- **Parts:** `base`, `wall`, `tall`, `worktop`, `splashback` and `plinth`.
- **Materials:** `oak_planks`, `walnut_veneer`, `white_marble`, `green_marble` and `terrazzo`. A `worktop` and a `splashback` can also have `zellige` tiles.
- **Joins:** the pattern goes on from one unit to the next. The grain stands upright on fronts and runs along a worktop.
- **Colour:** a material has the colour of its photo, unless `fronts` gives that part another.
- **Splashback:** it goes with the worktop, unless it has a finish or a colour of its own.

In the editor, choose them under each colour in the cabinetry designer. The cabinet list names them too.

**The cabinet list.** Every build of a plan with such a run also makes a list of its cabinets, as an A3 sheet and as a spreadsheet. Each has
a mark: B for base, W for wall, T for tall, P for a board and A for an appliance. Sizes are what is drawn, after any stretching. Heights
are without the worktop. Check them on site before you order.

**Elevations.** The same build draws every wall of the run from the front, for a workshop or an installer: cabinets with their marks, doors with
dashed lines that meet at the hinge, drawers, worktop, plinth, ceiling and sizes. An island is drawn from its front and its back. Where two walls meet, the corner is grey. Print the PDF at
100%, or open the DXF in CAD, where it is 1:1 in mm.

**Sockets and water points.** Give an outlet, switch, data point, water point, drain, valve or board of `services` a `height`, and the build
makes one more drawing for the electrician and the plumber, `<name>-services`: the same walls with the cabinets in grey, and every point numbered,
listed and measured from the left end and from the floor. In the editor, choose **Services**, place the point at the wall behind the cabinets
and type its height.

```yaml
services:
  - {type: outlet, at: [500, 150], height: 480, label: Fridge}
  - {type: outlet, at: [2850, 150], height: 1200, count: 2}
  - {type: outlet, at: [1150, 150], height: 2300, amps: 15, label: Oven}
  - {type: tap, at: [2650, 2400], height: 550, label: Cold}
```

`height` is to the middle of the point, from the finished floor. `count` is how many boxes stand side by side, 1 to 6. `amps` is for an outlet, and one
of 15 or more is drawn with round pins. Each point is drawn on the nearest wall of the kitchen. One past the end of the cabinets is drawn too, when it is on the same
wall, in the same room and not more than 2 m away. A point to the left of them is listed as `1500 before`. In an island, a point under the front cabinets is on its front, and one further back is on its back. DraftTour does not check
the positions against the rules for wiring and plumbing. See the [island kitchen](examples/island-kitchen.yaml).

The cabinets and boards are drawn to size, so a narrow one keeps normal doors and handles. `fronts` colours one run and works for ordinary units
too. See the [fitted kitchen](examples/fitted-kitchen.yaml).

**Colours:** the beds, sofas, stools, wardrobes and kitchen units follow the plan's `palette`: `char` for kitchen fronts, `stone` for
worktops, `oak` for wood, `fabric` for upholstery, `leather` for seats and cushions, `linen` and `white` for bedding. A material called
`palette fabric` in your own `.glb` does the same.

One piece can have colours of its own, while the others keep those of the plan. Select it and choose them under **Colours**; with
several pieces of the same kind selected, all of them change. **Back to the usual look** removes them. In `plan.yaml` it is `colors`:

```yaml
items:
  - {type: sofa, model: sofa_2, at: [2000, 1500], colors: {fabric: "#2f6b4f", leather: "#e0c080"}}
  - {type: coffee_table, at: [1500, 2600, 2500, 3200], colors: {oak: "#3a2a20"}}
  - {type: decor, model: poly-haven/armchair, at: [4000, 1500], colors: {part1: "#30506a"}}
```

The names are the materials of `palette`. A model with colours of its own, such as one of a downloaded collection, has `part1`,
`part2` and so on instead: its wood or cloth keeps its pattern and takes the new colour. Kitchens made of units use `fronts` and `finishes` by the names of their own parts, and
cabinets with round ends have their colours under **Edit custom furniture**. A new colour changes the light around the piece a
little, so a tour with realistic light asks for `--bake` again.

**Fabric, wood and stone:** each part of a piece can be made of a real material:

- fabric: `woven_linen`, `boucle`, `saddle_leather`, `wicker` (rattan) or `loop_rug` (thick wool)
- wood: `oak_planks` or `walnut_veneer`, with the grain along every board and leg
- stone: `white_marble`, `green_marble` or `terrazzo`

Choose it beside each colour, or write `finishes` with the same names as `colors`:

```yaml
items:
  - {type: sofa, model: sofa_2, at: [2000, 1500], finishes: {fabric: boucle, leather: saddle_leather}}
  - {type: chair, model: arc_lounge_chair, at: [4000, 1500], finishes: {fabric: wicker}, colors: {fabric: "#8a6a48"}}
  - {type: table, model: arc_dining_table, at: [2000, 5000], finishes: {oak: walnut_veneer}}
  - {type: coffee_table, at: [1500, 2600, 2500, 3200], finishes: {oak: green_marble}}
```

In the tour, bedding and cushions with the plain cotton of the collections show the photo of linen without being asked.

A material has the colour of its photo unless `colors` gives that part another one. It lies on at its real size, on stretched pieces too. It works on every
model of the library, on your own and downloaded ones, and on the simple built-in shapes. Cabinets take wood and stone by the names of their own parts, as above.

Each model adds up to 0.3 MB to the tour; most kitchen units add less than 0.1 MB. Pictures are made smaller for the page, one that
several models use is stored once, and shapes are packed without losing detail. Your own `.glb` should have its pictures inside, be uncompressed and stay
under 20,000 triangles. This makes a heavy model lighter (the last two numbers are triangles and texture pixels):

    blender -b --factory-startup -P drafttour/library/shrink.py -- heavy.glb ~/Documents/DraftTour/projects/acme-house/my-sofa.glb 5000 1024

Check the licence of a model before you share a tour with it: anyone with the file can take the model out of it. Models
change the light, so bake again after adding them.

## Glass walls and cabins

A partition is a sheet of glass from floor to ceiling with a black frame. Place a door on its line and the opening is made for you,
with glass above the door:

```yaml
partitions:
  - {line: [200, 3600, 4900, 3600]}
doors:
  - {at: [2000, 3580, 2900, 3620], swing: down, hinge: left}
```

The door is glass too, unless you add `glass: false`. It can also slide along the glass with `slide: wall`. On a partition at an
angle, give the door a `line` on it instead of `at`. A partition with a `thickness` of 40 or more is a solid wall, and its doors are wooden.

## One style for all windows and doors

A plan can say once what its windows and its doors look like. Every window and door follows it, also one you add later or import,
until it says something else itself. A plan without these two lines has the usual black windows and plain doors.

```yaml
window_style: casement                                   # or {style: casement, frame: '#eceae3', frame_width: 60, glass: frosted}
door_style: {finish: oak_planks, relief: shaker, handle: lever, metal: black, bars: [2, 5]}
windows:
  - {at: [0, 900, 150, 1700], sill: 900}                 # follows the plan
  - {at: [11050, 2200, 11200, 4400], style: steel}       # has a style of its own
```

| `style` | What it is |
| --- | --- |
| `grid` | Black panes in a grid, as windows have without a style |
| `picture` | Large fixed panes in a slim black frame |
| `casement`, `timber` | Panes that open at the sides, in white or in dark brown |
| `awning` | Panes with their hinges at the top, over fixed glass in a tall window |
| `sliding` | Two panes that slide, or four in a wide window |
| `cottage` | Many small white panes |
| `steel` | Thin black bars |
| `louvre` | Glass louvres |

The style works out how many panes there are from the size of each window. Nothing opens under an arch or in a round window. A window with
`columns`, `rows`, `opens` or `joints`, or with `glass: none`, keeps its own design.

`door_style` takes `finish`, `color`, `relief`, `handle` and `metal`, and for doors of glass `frame`, `frame_width`, `bars` and `solid_below`:
see [how a door looks](#how-a-door-looks). A door with a `finish` or `color` of its own has neither from the plan, and `relief: none` gives it a
flat leaf. Doors of glass have the frame colour of the windows unless `door_style` has a `frame`. Lifts and passages follow neither line.

In Studio, open **Materials & styles** and then **Doors and windows**. It has ready-made looks for the doors too, and a button that makes the ones
that differ follow the plan again. A single window has **Style** in its panel. Hold Shift and select several windows to give them all one style.
[examples/door-looks.yaml](examples/door-looks.yaml) shows every kind of door.

## Windows of your own design

A window has black panes that follow from its size. Any of these gives it a design of its own:

```yaml
windows:
  - {at: [600, 0, 3000, 150], sill: 500, head: 2500, columns: [1, 2, 1], rows: [1, 3], opens: [left, fixed, right], frame: '#f4f3ef'}
  - {at: [3600, 0, 5200, 150], columns: 2, opens: [slide_right, slide_left], frame_width: 60, glass: frosted}
```

| Setting | What it does |
| --- | --- |
| `columns`, `rows` | How many panes, or how large each is against the others: `[1, 2, 1]`. Rows count from the top |
| `opens` | What a pane does: `fixed`, `left`, `right`, `top` or `bottom` (the side its hinges are on), `slide_left`, `slide_right` or `louvre`. One word for all, a list with one for each column of the highest row, or a list for each row |
| `opens_in` | `true` when panes turn into the room. Otherwise they turn outwards |
| `frame`, `frame_width` | The colour of the frame, and its width in mm: 45 unless you say otherwise |
| `glass` | `clear`, `frosted`, `tinted` or `ribbed`, or `none` for an opening without glass and frame |

Ribbed glass has upright ribs of about 25 mm that blur what is behind it. In room images made with Blender or Cycles they bend the light. In a round
or arched pane, and in glass overhead, it is smooth. See the [tiled café](examples/tiled-cafe.yaml).

Left and right are as you see the window from inside the room. With a room on both sides, or none, `inside` says which side is inside: `up`,
`down`, `left` or `right` on the plan. The floor plan shows where panes turn and slide to, on a layer of their own, `A-SASH`.
In Studio, select a window for its sill and top height, and choose **My own design** under **Panes**.
See [a room with several](examples/windows-and-doors.yaml).

### Other shapes than a rectangle

`shape` gives a window an outline of its own. `at`, `sill` and `head` are the rectangle around it, and the wall fills the rest:

```yaml
windows:
  - {at: [500, 0, 1700, 150], sill: 1000, head: 2200, shape: oval, columns: 2, rows: 2, frame: '#6f4a37'}
  - {at: [2200, 0, 4400, 150], sill: 300, head: 2700, shape: l_left, columns: 2, rows: 2}
  - {at: [9100, 0, 10300, 150], sill: 900, head: 2100, shape: octagon, glass: none}
  - {at: [0, 1000, 150, 2600], sill: 800, head: 2400, shape: [[0, 0], [1600, 0], [1600, 900], [800, 1600], [0, 900]]}
```

| Shape | What it is |
| --- | --- |
| `oval` | A circle, or an oval when it is not as wide as it is high |
| `triangle`, `diamond`, `hexagon`, `octagon` | As they are called |
| `slope_left`, `slope_right` | A sloped top that follows a roof, higher on that side |
| `quarter_left`, `quarter_right` | A quarter of a circle, high on that side |
| `l_left`, `l_right` | An L: low all the way, and high on that side |
| `l_top_left`, `l_top_right` | An L upside down: along the top, and down on that side |
| a list of points | Your own outline, with 3 to 40 corners `[across, up]`. It is stretched to fill the window |

`columns` and `rows` divide the glass, and the frame follows the outline. A pane that opens has to be a whole rectangle inside it.
With `glass: none` it is a hole in the wall. Every wall finish runs up to the outline. Framed panels leave out a
frame that it would cut. A shape and an `arch` do not go together.

In Studio, **Shape** has the same list, and **My own outline** has corners to drag. **Style** has the [styles for the whole plan](#one-style-for-all-windows-and-doors),
and a porthole, an arched, a loft and a corner window that fill in the shape, the panes and the frame in one step. See [a room with several](examples/window-shapes.yaml).

### Curved ceilings

A room can have a ceiling with a `curve`, between its lowest and its highest point above the floor:

```yaml
rooms:
  - {name: Cafe, rects: [[200, 200, 7800, 6800]], ceiling: {low: 2650, high: 3000, curve: waves, waves: 4, runs: down}}
  - {name: Reading room, rects: [[7950, 200, 11800, 3900]], ceiling: {low: 2500, high: 3700, curve: vault}}
  - {name: Lounge, rects: [[7950, 4050, 11800, 6800]], ceiling: {low: 2600, high: 2950, curve: coved, edge: 600}}
```

| `curve` | The ceiling |
|---|---|
| `vault` | One round curve from wall to wall: part of a circle, half a circle, or half an oval when it is higher than that |
| `waves` | `waves` of them side by side, from 1 to 12, 3 unless you say otherwise. They start and end low |
| `coved` | Flat in the middle, and rounded down to the walls on all sides over the width of `edge`, from 100 mm to half the room |

`runs` is the way a vault or the waves run, `across` or `down` the plan: along the longer side of the room unless you say otherwise. `over: [left, top, right, bottom]` lets the
curve go on over more than the room, so that two rooms can share one. In a room that is not a rectangle, the curve is that of the rectangle around it.

Lamps, curtains and tall furniture follow the height of the curve above them, people cannot walk where it is lower than 1.85 m, and a section shows its shape. An opening in the ceiling
needs a flat part, such as the middle of a coved one. A roof over the room is drawn flat above its highest point.

In Studio, choose **Rooms**, select the room and set **Ceiling** to **Round vault**, **Waves** or **Flat, with rounded edges**.
See [a cafe with all three](examples/curved-ceilings.yaml).

### Windows in the ceiling and the roof

`ceiling_openings` go through the ceiling of a room and the roof over it, in a flat or a sloped ceiling, with glass or without:

```yaml
ceiling_openings:
  - {at: [1000, 900, 2200, 2100], shape: oval, frame: '#6f4a37'}
  - {at: [3400, 1000, 5200, 2000], columns: 3, glass: frosted}
  - {at: [7200, 900, 8600, 2100], shape: l_left, glass: none}
```

`at` is the rectangle around one on the plan. `shape` is one of the shapes above or your own outline, seen on the plan with its top up.
`glass`, `columns`, `rows`, `frame` and `frame_width` are as for a window. `up` is how far the glass is above the roof, 80 mm unless you say
otherwise. A shaft goes from the ceiling to the roof. Without a roof in the plan, that is 150 mm above the ceiling.

An opening lies in one room and under one slope of its ceiling, where no other floor is above it. Ceiling lights that are placed for you
stay clear of it. On the plan it is dashed, on the layer `A-SKYLIGHT`.

In Studio, choose **Structure**, then **Ceiling opening**, and tap two corners.

### Glass that goes on into the ceiling, or around a corner

`over` lets the glass of a window go up to the ceiling and on into it, that many mm into the room, in the same columns:

```yaml
windows:
  - {at: [900, 5800, 3900, 6000], sill: 0, over: 1800, columns: 3}
```

Its top is the ceiling, so leave out `head`. In Studio it is **Glass goes on into the ceiling**.

For glass around a corner of the house, let two windows both reach over the whole corner. With the same `sill`, `head` and
`frame_width`, and a design such as `columns` for both, their glass meets at one slim post. With `glass: none` for both, the corner is open.
See [a house with all of these](examples/roof-windows.yaml).

### How a door looks

```yaml
doors:
  - {at: [500, 0, 1400, 150], swing: down, hinge: left, relief: louvred, color: '#f4f3ef', handle: knob, metal: brass}
  - {at: [2200, 4850, 3100, 5000], swing: up, hinge: right, glass: true, solid_below: 800, bars: [2, 3]}
```

| Setting | What it does |
| --- | --- |
| `relief` | What a solid leaf has on both faces: `panels`, `arch`, `shaker`, `three` or `six` panels, `grooves`, `louvred`, or `barn` for boards with braces |
| `bars` | Panes across and up in a door of glass: `[2, 5]`. At most 6 and 10 |
| `solid_below` | The part of a door of glass that is solid, from the floor up to this height: 200 to 1400 mm |
| `handle` | `lever`, `knob`, `bar`, `pull` (a long one) or `none` |
| `metal` | `black`, `chrome` or `brass` |

A door without `handle` and `metal` has the usual black one. A door that slides past another leaf or folds has a flat plate to hold, whichever
handle you choose, so it can still open. The door and window schedule names all of this and draws it.

### The frame of glass doors

`frame` and `frame_width` also go on a door of glass, such as a sliding one: the colour of its frame and rails, and how wide the sides of
each panel are, 45 mm unless you say otherwise. Without `frame` it has the palette colour `frame`.

A DXF that is read back has the windows and doors, but not their panes, number of panels or heights: set those again.

### An opening with a sill

`glass: none` makes a window an opening in the wall with nothing in it, such as a serving hatch. Give it a `sill` and a `head`, and an `arch` when you like:

```yaml
windows:
  - {at: [4400, 2000, 4550, 3400], sill: 1000, head: 2100, glass: none}
```

In Studio, choose **Opening** under **Draw** on the tool rail and tap a wall. For a window that is there, choose **No glass, only an opening** under **Panes**.

## Structure and surroundings

```yaml
columns:                                        # the middle, then the width and the depth. One size alone is a square
  - [2500, 3000, 300]
hoods:                                          # a frame around a window that stands out from the wall. sill and head are its bottom and top
  - {at: [540, -200, 1960, 150], sill: 840, head: 2160}
cladding:                                       # the corners of each piece
  - [[3000, 6000], [4800, 6000], [4800, 6120], [3000, 6120]]
context:                                        # what lies around the building: a road, a neighbour, a tree
  lines: [[-900, -600, -900, 6900]]
  rects: [[9300, 1000, 9900, 2600]]
  arcs: [[-900, 3000, 700, 0, 90]]              # the middle, the radius, and from which angle to which, counter-clockwise
```

Columns and surrounds stand in the 3D view and in the tour, and nobody walks through a column. A surround does not cut the wall. Cladding and
the surroundings are on the drawings only, on the layers `A-EXT-FEATURE` and `A-CONTEXT`.

In Studio, choose **Structure** under **Edit** on the tool rail:

- **Floor level** and **Steps:** see [Steps within a floor](#steps-within-a-floor).
- **Column:** tap where its middle goes. The tool stays for the next column, with the size of the last one, until Escape.
- **Wall opening:** the same tool as **Opening**.
- **Ceiling opening:** tap two opposite corners in a room. Choose its shape, its glass and its frame.
- **Window surround:** tap a window. The frame stands 200 mm out on the outside. Type its **Bottom** and **Top**.
- **Cladding:** tap its corners, and the first one again to finish. Drag a small dot between two corners to add one.
- **Line, Box and Arc around:** for what lies around the building. For an arc, tap the middle of its circle, then its two ends.

Select a shape to drag it, drag its handles, type its place and size, duplicate it or delete it. Points snap to corners and edges of the plan; hold Alt to stop that.

## Canopies, shutters and signs

What hangs on the front of a shop or a café:

```yaml
canopies:                                       # at is its place on the plan, face is where its front looks, height is its underside at the wall
  - {at: [3300, 5000, 4700, 6200], face: down, height: 2550}
  - {at: [400, 5000, 3250, 6100], face: down, height: 2650, kind: awning, color: '#2f4a3c', stripe: '#f3efe4'}
  - {at: [5200, 5000, 7400, 6000], face: down, height: 2220, kind: shutter, drop: -150}
signs:                                          # at is the middle of the sign on the face of the wall, height its bottom, size the height of a capital letter
  - {text: CORNER, at: [4000, 6120], face: down, height: 2700, size: 300, lit: front}
  - {text: OPEN, at: [8000, 4300], face: right, height: 1900, size: 170, board: '#20322a', color: '#f3efe4'}
```

| `kind` | What it is | `thickness` | `drop` |
| --- | --- | --- | --- |
| `slab` | A flat canopy. The usual one | 150 | 0 |
| `slats` | A timber frame with slats, open to the sky | 90 | 0 |
| `awning` | Cloth on arms, with a hanging edge. `stripe` is its second colour | 200, the hanging edge | 450 |
| `shutter` | The shutter of a hatch, folded up on two stays | 40 | 0 |

`drop` is how much lower the front is than the wall side, in mm. A minus lifts the front. The build warns when a part is lower than 2000 mm.
A shutter is drawn open. For the hatch below it, use a window with `glass: none`.

A sign can have a `depth` (40), a `weight` (`bold` or `regular`), a `color` and a `board` in a colour behind it. With `lit: front` the faces of its letters
glow. With `lit: behind` it stands off the wall and lights the wall. A sign can also stand on a canopy: put `at` near the canopy's front and `height` at its
top. The letters are those of European languages in Latin script, with numbers and common signs. Other scripts, such as Thaana or Arabic, are not possible yet.

Both are in the tour, in the calculated light, in the 3D file and on the plan, on the layer `A-EXT-FEATURE`, and a canopy is dashed there. See the
[corner café](examples/corner-cafe.yaml).

In Studio, choose **Structure**, then **Canopy**, and tap a door, a window or an outer wall. For **Sign**, tap the wall where its middle goes, then type its **Text**.

## Niches

A niche is a recess in a straight wall, with a flat or a curved top. It can have shelves, light and a lining of its own:

```yaml
niches:                                         # at is the recess on the plan, in the wall, with one side on the face of the wall. face is where that side looks
  - {at: [100, 1000, 350, 1800], face: right, sill: 900, head: 2400, arch: round, shelves: 2, light: shelves}
  - {at: [6700, 280, 7400, 400], face: down, sill: 1100, head: 1500, light: top, lining: {kind: petal_tiles}}
  - {at: [5400, 1300, 5520, 2200], face: left, sill: 0, head: 2200, arch: round, lining: {color: '#b4644a'}}
```

| Setting | What it does |
| --- | --- |
| `sill`, `head` | Its bottom and its top above the floor, in mm: 1000 and 2000 unless you say otherwise. With `sill: 0` it starts at the floor |
| `arch`, `rise` | A curved top, as for a window |
| `shelves` | How many, with the same space between them, or a list of the heights of their tops above the floor. In a niche with a curved top they stay below the curve |
| `shelf`, `shelf_color` | `solid` (the usual one) or `glass`, and a colour. The bottom of a niche with a lining has the same colour |
| `light` | `top` for a strip of light under its top, `shelves` for one under each solid shelf too |
| `lining` | A finish for its back and its two ends, with the settings of a [finish on a wall](#finish-one-room-one-wall-or-part-of-a-wall): `kind`, `color`, `second`, `pattern`, `image`, `scale` and `rotation`. Its top takes the colour. Without a lining it is as the wall |

A niche is 100 to 6000 mm wide and high and 30 to 1000 mm deep, and needs 20 mm of wall behind it, at both ends and below the ceiling. Without that wall, or
with a door or a window in the way, the build leaves it out and says so. It cannot be in a wall at an angle, a curved wall or a partition. For a hole that goes
right through a wall, use a window with `glass: none`. Nobody walks into a niche, also not into one that starts at the floor. What stands on a shelf is
furniture with `above_floor`.

It is in the tour, in the calculated light and in the 3D file. The drawings show the wall whole, with the niche dashed and marked `N1`, `N2` and so on, on the
layer `A-WALL-NICHE`. A lining has a line under that mark in the schedule of wall finishes. See the [niche café](examples/niche-cafe.yaml).

In Studio, choose **Structure**, then **Niche**, and tap the side of the wall where it opens. Drag it along the wall, or drag its sides. It goes along when its
wall moves.

## Curved walls

`bow` makes a wall with a path of two points part of a circle:

```yaml
walls:
  - {path: [[4500, 75], [4500, 4000]], thickness: 120, bow: 900}
```

`bow` is how far the middle of the wall stands out from the straight line between its ends, in mm: at least 10, and at most half of its length,
which is half a circle. It stands out to the right as you go from the first point to the second. With a number less than 0 it stands out to the left.

Write the rooms beside it as if the wall were straight. Their edges, their areas and the finishes on the wall then follow the curve: paint, tiles,
wallpaper, wood, slats, reeded panels and wall panels, on both sides. A few things stay straight: the outer walls of the building, a `glow` on a wall
finish, and doors and windows. For a door beside a curve, end the curved wall there and go on with a straight one.

In Studio, select a wall inside the building and choose **Curve this wall**. Drag the handle in its middle, or type **Curve depth** or **Radius**.
**Other side** turns the curve over and **Straighten** takes it away. See [a room with a curved wall](examples/curved-wall.yaml).

## Arches and passages

`arch` gives a door, a window or a passage a curved top. A passage is an opening with no door in it:

```yaml
doors:
  - {at: [4400, 1200, 4550, 2600], swing: right, hinge: top, passage: true, height: 2400, arch: round}
  - {at: [4400, 3500, 4550, 4400], swing: right, hinge: top, height: 2300, arch: round}
windows:
  - {at: [6900, 0, 8100, 150], sill: 900, head: 2300, arch: corners, rise: 300}
```

| `arch` | Its top | `rise`, unless you say otherwise |
| --- | --- | --- |
| `round` | Half a circle, or half an oval with another `rise` | Half the width |
| `shallow` | A flat curve | A sixth of the width |
| `pointed` | Two curves that meet in a point | Three quarters of the width |
| `corners` | Flat, with round corners | 200 mm |

`rise` is the height of the curve in mm. The `height` of a door and the `head` of a window are at the highest point. A door needs 1000 mm of
straight side below the curve, so a wide round arch needs a high door or less `rise`. The leaves of a door that swings follow the curve, and so do
paint, wood, slats and reeded panels on the wall around it. A door that folds, that slides in panels or that stands in a glass partition has a
flat top. The floor plan shows a passage with dashed lines, on the layer `A-OVERHEAD`, and says nothing about the curve.

In Studio, select a door or a window and choose its **Top**. **No door, only an opening** makes a passage. See [rooms with arches](examples/arches.yaml).

## Sliding doors

Add `slide` to a door. `swing` is then the side of the wall it hangs on, and `hinge` the end it slides to.

| `slide` | The door | Needs |
| --- | --- | --- |
| `wall` | hangs on a rail and slides along the wall | free wall beside the opening, a little wider than the door |
| `pocket` | slides into the wall | a wall of 90 mm or more, without other openings beside it |
| `panel` | glass panels, as on a balcony. Half of the opening stays closed | an opening wide enough to walk through half of it |

A `panel` door can have more panels: `panels: 3` puts each on a track of its own, as far as the wall is thick enough: 44 mm for each. With
fewer `tracks` than panels some of them stay shut: `panels: 4, tracks: 2` slides one of the four. With `double: true` half of the `panels` slide to each side.

Any door can have a `height` of its own, instead of the `door_height` of its floor, and `glass: frosted`, `glass: tinted` or `glass: ribbed`.

A door that is not glass can be made of real wood or stone, or have a colour, and its frame goes with it:

```yaml
doors:
  - {at: [3000, 0, 3900, 150], swing: down, hinge: left, finish: walnut_veneer}
  - {at: [6000, 0, 7000, 150], swing: down, hinge: left, finish: white_marble, height: 2600}
  - {at: [9000, 0, 9900, 150], swing: down, hinge: left, color: "#59645d"}
```

`finish` is `oak_planks`, `walnut_veneer`, `white_marble`, `green_marble` or `terrazzo`. With both, `color` tints the finish. A pair of leaves, or a door in a glass partition, is then solid too, but sliding panels are always glass. The grain stands upright on
the leaf and follows the frame. In Studio, select a door and choose **Made of** and **Colour**, or select several doors to change them together. The door and window schedule names it.

A solid leaf that swings or slides along a wall can be carved on both faces: `relief: panels` is a low panel with a tall one over it, and with `relief: arch` the tall one is round at its top. In a door with an `arch`, the
tall panel follows the arch. In Studio this is **Carved**.

In Studio, select a window and tick **Glass from floor to ceiling**, or a door and tick **Two leaves**. Hold Shift and select several windows, or several doors, to give them a height or a tick together: a field is empty where they differ. With one door selected, **All doors** at the end of the panel has the **Usual height** of the doors on that floor and **Start open in the tour**.

With `double: true` two doors slide apart. The drawing has an arrow in the direction they open. The build warns when a wall is too short or furniture stands in the way. The [small house](tests/projects/reef-house/plan.yaml) has all three.

## Folding doors

Add `fold: true`. `swing` is the side the leaves stack on, and `hinge` the end they stack to. `double: true` stacks a pair to each end.

## Door and window schedule

Every build of a plan with doors or windows makes `<name>-door-window-schedule.pdf`, `.png` and `.csv`. Each door, window and
opening has a line with a small picture, its rooms, the opening in the wall in mm and in feet, sill and head, its leaves or panes,
glass and how it opens. For a door that swings, the hinges are left or right as you see it from the side it opens towards.

The marks are on the floor plan too, on the layer `A-OPENING-MARK`: `D1` in a circle for a door, `W1` in a hexagon for a window,
`R1` in an octagon for one in the ceiling and `O1` in a square for a passage or a hatch. They follow the order in `plan.yaml`. The next floor starts at `D101`, so a new door
downstairs changes no mark upstairs. When you delete a door or window, the ones after it on that floor move up, so print the plan
and the schedule again together.

A window without a [design of its own](#windows-of-your-own-design) says that how it opens is not in the plan. The doors of a lift are
not listed, as they come with the lift.

## Curtains and blinds

A window or a glass door gets curtains with one word:

```yaml
windows:
  - {at: [900, 0, 3100, 150], sill: 300, head: 2400, curtains: both}
  - {at: [4200, 0, 5800, 150], curtains: {kind: blind, drawn: 0.6, color: '#8a7f70'}}
```

| `kind` | What hangs there |
|---|---|
| `drapes` | Heavy curtains, open at the sides unless `drawn` says otherwise |
| `sheer` | Thin curtains that let the light in, closed |
| `both` | Thin curtains with heavy ones in front. `drawn` is for the heavy ones |
| `blind` | A roller blind, 40% down |

`drawn` goes from 0, open, to 1, closed. `color` is for the cloth, otherwise it takes the `linen` of the plan's palette.
Curtains hang from a rail on the ceiling down to the floor, and `to: sill` ends them just under the window. They hang on the side
where the room is. With a room on both sides, `side` says which: `up`, `down`, `left` or `right` on the plan.
A glass door that swings has to open away from its curtains.

In the tour, in baked light and in photo renders thin curtains let light through and heavy ones keep it out. On the floor plan
curtains are waves on a layer of their own, `A-CURTAIN`. A DXF that is read again does not bring them back.
In Studio, select a window or a glass door and choose **Curtains**. See [a room with all of them](examples/curtains.yaml).

## Balconies, terraces and railings

Write `balcony` on a room, and it gets a railing on each side that lies open at the edge of the building:

```yaml
rooms:
  - {name: Balcony, rects: [[0, 5500, 4000, 8000]], balcony: glass}
  - {name: Terrace, rects: [[4120, 5500, 11000, 8000]], balcony: parapet_glass, railing_height: 1200, ceiling: sky}
railings:
  - {line: [4060, 5500, 4060, 7940], type: bars}          # one drawn by hand, between the two
```

- `balcony` is `glass` (panes under a handrail), `bars` (upright bars), `rails` (five level rails), `timber` (posts with three wooden rails), `parapet` (a low wall),
  `parapet_glass` (a low wall with glass on it) or `none` for a balcony without a railing. `balcony: true` is glass.
- A side is open where the room reaches the `outline`, or comes within 250 mm of it, and no wall, column, door or window
  stands there. The railing sits 60 mm inside the edge, turns the corners of the building and stops at each wall and column.
  Two balconies of the same kind side by side share one railing.
- `railing_height` is its height in millimetres, from 300 to 1500. Left out, it is 1100.
- `ceiling: sky` leaves the room open to the sky: no ceiling, no roof and no lamps over it. Without it, a balcony keeps
  the ceiling of its floor, as one under the balcony of the flat above does. A room that is open to the sky needs no
  balcony: a yard between walls is `ceiling: sky` alone. A floor above may not lie over such a room.
- A balcony, and a room open to the sky, has a tiled floor unless you write `floor`.
- `railings` draws one where no edge of the building gives it: along a landing, around a void, or between two balconies.
  Give a `line` with its two ends, or a `path` with more points, and a `type` and a `height` as above. Left out, it is
  glass, 1100 high. It must lie inside the outline.

Nobody walks through a railing. Railings take the colour of the window frames. A balcony with walls
all around it has no open side: the build says so under **What is assumed**, and you draw its railing or write `balcony: none`.

The floor plan draws railings as a double line on the layer `A-RAILING`. The room schedule names the railing of each
balcony, writes "open sky" for a room that is open to the sky, and adds up indoor rooms and balconies and terraces apart. See the
[flat with a balcony and a terrace](examples/balconies.yaml).

In the editor, choose **Balconies** beside **Wall finishes**:

- **Balcony** makes the room you tap a balcony, with the railing you chose last. The panel sets its railing and height, and
  **Open to the sky**. **Not a balcony** makes it a room indoors again.
- **Railing** draws one between two points you tap. Drag an end, or the whole of it, and set its ends, kind and height in
  the panel. It stays inside the building.
- The plan shows each railing as a line with the kind written in its room. **3D model**, **Walk** and the downloaded tour
  show them as the build makes them.

## Steps within a floor

A room, or a part of one, can lie higher or lower than the rest of its floor: a sunken lounge, a platform for a bed, a wet room a
little lower, a split level.

```yaml
rooms:
  - {name: Bathroom, rects: [[6100, 200, 8800, 3000]], level: -20}      # the whole room, 20 mm lower
levels:
  - {at: [600, 600, 3600, 3400], level: -450}                           # a part of a room: at, or shape with its corners
level_steps:
  - {at: [3000, 1500, 3600, 2500], up: right}                           # the steps out of it, and the way they go up
```

- `level` is in millimetres over the floor of the storey, from -1500 to 1500, and at least 10 from it.
- Up to 200 mm is one step, which people take as they walk. A higher edge blocks the way, so it needs `level_steps`. They stand on the
  lower floor, with their high end against the higher one. They are 600 mm wide or more, and their number follows from the height:
  each rises 170 mm or less. The build says so when they are too short.
- A door stands on the higher of the floors on its two sides, with the wall closed under it. Furniture, railings, glass partitions and
  curtains stand on the floor that is there. The heights of a wall finish count from the floor of its room.
- Windows, and the `ceiling` of a room, are still measured from the floor of the storey. The room schedule gives the height between the
  room's own floor and its ceiling.
- Stairs and lifts start on the floor of the storey. On an upper floor, a sunken part needs a slab that is deep enough: give the floor
  below a greater `height`.
- The build warns when furniture stands on two heights, when less than 2 m is left under the ceiling, and when the floor drops more than
  600 mm without a railing.

The plan shows each level in millimetres, such as -450, with the edges and the steps. In Studio, select a room and type its **Floor level**.
For a part of a room, choose **Structure**, then **Floor level** or **Steps**, and tap two opposite corners. Then type the level.

## Outside: roof, garden and pools

`outside` puts the building on its plot. The tour gets a view called **Outside**, with the roof on and the garden around the
house. Visitors can walk out through an outer door, around the pool and back in, and they see the garden through the windows.

```yaml
outside:
  drop: 450                                   # the ground lies this far under the floor
  roof: {type: gable, pitch: 32, overhang: 500, color: "#5b5f63"}
  walls: {kind: paint, color: "#f4f1ea"}      # the outer walls, when they differ from the walls inside
  plot: [-5000, -7000, 21000, 19000]          # left, top, right, bottom, or a list of points
  areas:
    - {type: paving, at: [7000, 6000, 15500, 9500], level: 450, name: Terrace}
  steps:
    - {at: [8000, 9500, 11000, 10100], up: up}
  low_walls:
    - {at: [15500, 6000, 15800, 9500], height: 450}
  pools:
    - {at: [7600, 12100, 16000, 16700], form: kidney, depth: 1800, shallow: 1000, deep: right}
  fence: {type: hedge, height: 1500, gates: [{at: [8500, -7000], width: 1600}]}
  plants:
    - {type: palm, at: [18200, 13000]}
  lights:
    - {type: spot, at: [18900, 13700]}
    - {type: path, at: [16600, 11900]}
  posts:
    - {at: [15300, 9300], foot: 500}
```

Everything is measured in mm from the same corner as the ground floor, so what lies left of the building or above it on the
plan has negative numbers. `outside: {}` is enough to start with: a flat roof, and grass for 6 m around the building.

- `roof` has a `type`: `flat`, `gable`, `hip`, `shed` (one slope) or `none`. A sloped roof has a `pitch` in degrees and an
  `overhang`. `cover: thatch` lays reed on it, 300 mm thick, in place of tiles. It follows every corner of the top floor, also of an L or a T. `ridge: across` or `down` turns a gable roof,
  `rise` says which side of a shed roof is high (`up`, the top of the plan, unless you say otherwise), and `parapet` is the height of the edge of a flat one. `thickness`, `color`
  and `underside` are there too. A storey that is wider than the one above it is closed with a flat roof.
- `walls` takes `paint`, `tile`, `wood`, `concrete`, `marble`, or a [finish from a photo](#edit-surface-materials) such as `coral_stone` or `limewash`, but no fabric and no
  parquet. It needs a `color`. `scale` is the size of one repeat in metres.
- A room with `ceiling: sky` has no roof over it, and neither have the walls around it that are lower than the ceiling, such as the wall of a yard.
- `eaves` is where a sloped roof meets the outer walls, in mm above the floor of the top storey. Without it, that is the top of the walls.
  With `ridge`, `overhang_ends: [600, 3500]` lets a gable roof reach further past its two end walls than past the others: first the left or top one, then the right or
  bottom one, up to 6000 mm. `overhang_ridge: [600, 4000]` is the same for the ridge alone: where it reaches further than the roof does at the eaves, the gable
  comes to a point. `floor: 1` lays the roof over that floor instead of the top one. The floors above it are then open decks beside the roof, with
  `ceiling: sky`, and can lie under its long end.
  With `eaves: 1200` the roof starts lower, the walls end under it, and the top floor becomes rooms under a roof: give each of them
  `ceiling: roof`. Their ceiling then follows every slope of the roof, 30 mm under it. The build stops when the roof cuts through a door, a
  window or a room with another ceiling, and says how high it is there. `ceiling: roof` works without `eaves` too, for a room that is open up to the ridge.
- A sloped roof can have `dormers` and `windows`, each `at` a point `[x, d]` on its slope: `dormers: [{at: [6500, 8800], width: 1800,
  height: 1000}]` and `windows: [{at: [10200, 5000]}]`. A dormer has a `gable` or a `flat` roof as its `type`, and its front stands at
  that point. A window has a `width` and a `length` up the slope. They turn with the slope by themselves.
  Over a room with `ceiling: roof` they open into it: you see out, and daylight comes in. One that lies partly over a wall or another room stays closed, and the build says so.
- `areas` cover the ground with `grass`, `paving`, `decking`, `gravel`, `concrete`, `sand` or a `flowerbed`. Give `at` or a
  `shape` of points. Later ones lie on top. One with a `name` is a stop of the tour. `ground` is what is everywhere else.
- An area with a `level` is raised by that many mm over the rest of the garden, up to 3000. A wall of stone holds it, in its `wall_color`.
  A `level` under 0, down to -2000, is sunken, with the wall around it: `{type: paving, at: [16500, 12000, 20500, 16000], level: -450}`. It must stay
  300 mm away from the building and from the edge of the plot, and the steps out of it stand in it, with their high end against its wall.
  An area without a level lies on whatever is under it, so a flowerbed on a raised lawn is raised too, and so are the plants, lights,
  furniture, fence and pool there. A pool with its edge has to lie on one level. Give a terrace the same `level` as `drop` and
  one walks out onto it without a step.
- `steps` are a box, `at`, that leads `up` to one side: `up`, `down`, `left` or `right`, as on the plan. How many there are follows from the
  height between both ends, at most 170 mm each. They need a width of 600 mm, and 250 mm of length for each step but the last, which
  is the ground above. `form: curved` makes them half round: each one lies inside the one below, so that one can climb from the front and the
  sides. The highest must stay 600 mm wide, and they stand in front of the higher ground, not in it. They can also lead to an outer door. In the
  tour one gets up and down an edge of 600 mm or less without steps. Where the ground is higher and nothing leads up, visitors cannot walk, and the build says so.
- `low_walls` are a box in `at` or a `shape` of points, to sit on or to hold the ground beside them. `finish: boards` clads one with boards instead of stone. `height` is 450 mm unless you say
  otherwise and up to 3000 mm, over the highest ground beside the wall, and `color` is that of its stone.
- `posts` are round and stand at a point, `at`. They reach up to the floor above them, so a deck or a balcony stands on them. Where there is none,
  they are 2600 mm high, or as high as `height` says. `width` is 220 mm unless you say otherwise. `foot: 500` paints that much from the ground in `foot_color`, white unless you say otherwise.
- `frame: {}` puts timber under every floor that reaches over the one below: an edge along its free sides and beams between them. `height`
  is that of the beams, 180 mm unless you say otherwise, and `spacing` how far apart they are, at most 600 mm. They lie the short way, or as `along: right` or `down` says. `color` is that of the wood.
- `pools` have a `form` in `at`: `rectangle`, `rounded` or cut (`octagon`) corners, round ends (`capsule`), `roman` with a bay at both ends,
  `l_shape`, `oval`, `kidney` or `freeform`. Or give a `shape` of points. `edge` is the width of the stone around the water, `waist` says on which side
  a kidney narrows, and `corner` which corner an L leaves out, or to which a freeform pool is turned: `down_right`, `down_left`, `up_right` or `up_left`.
- `depth` is 1500 mm unless you say otherwise. `shallow` and `deep` make the floor fall to one side. `shallow: 0` is a beach entry: the floor
  starts level with the edge, and the water lies over it a little further on.
- `steps: {side: left}` lead into a pool from that side, over its whole length or as wide as you say with `width`. They are 300 mm deep and at most 250 mm high,
  and their number follows from the depth. `form: curved` makes them half round, and with `along: 0` or `100` a quarter round in a corner: `along` is where on
  that side they are, in percent from the left or the top. `platform: true` puts a round platform at the
  top of half round steps, level with the edge: half of it stands in the pool, and `width` is then its width. `form: square` makes them square, around a corner or into the pool. `form: ladder` is a steel ladder, for a deep pool or a short one. The build says so when steps do not fit.
- `bench: right` is a seat along that side, 450 mm wide and as far under the edge. `bench: all` goes all around, as in a spa. `shelf: left` is a sun shelf of 1800 mm,
  250 mm under the edge. Steps on the same side start at its end. With `shelf_width` and `shelf_depth` it is a pool with two depths: `shelf: left,
  shelf_width: 4000, shelf_depth: 900` is a shallow part of 4 m. When it lies more than 400 mm under the edge, the steps on its side lead down onto it.
- `overflow: [down, right]` lets the water of a rectangle, also one with `rounded` corners, run over those sides, for an infinity pool: it stands almost as high as the edge there, and runs over a
  dark tiled rim into a channel with pebbles. `overflow: all` does so all around, for every form. The `edge` is then 600 mm wide unless you say otherwise.
- Furniture in a pool stands on what is under the water there. So a lounger on a sun shelf stands in the shallow water.
- A pool with `floor: 2` stands on that floor instead of in the ground, for a roof terrace. With its edge it has to lie in one room or on
  one terrace, and it is up to 2000 mm deep, because it stands on the floor. It has no name of its own: the tour stops at the terrace.
- `ground: water` puts the building over a lagoon or the sea, on posts, with clear water around it as far as one can see. Its `areas` are then decks
  that stand on posts too, each at its own `level`, down to just over the water. The water lies `water_below` the deck, 1500 mm, and is `water_depth` deep, 1500 mm, over sand.
  Visitors walk on the decks only. `steps` lead from one deck to another, or from a deck into the water when their low end is over it: they end 600 mm under
  its surface. A pool can stick out over the water, or stand in it. Its sides are of timber, in its `wall_color`. A piece of furniture that is not on a deck floats, such as a boat.
  There is no `fence`, and plants and lights stand on a deck. What the tour calls the garden is then called Deck, unless `outside` has a `name`.
- `shore: {side: right}` puts the sea along that side of the plot: `right`, `left`, `down` or `up`. The last 6 m of the plot, or as much as you say with `beach`,
  are sand that falls to the water, 600 mm lower unless `below` says otherwise. The sea gets deeper from there, to `depth`, 2500 mm, and goes on as far as one can see. `color` is
  that of the water. The sea has waves that break, run up the sand and drain back, and it goes on moving while
  a visitor stands outside, on devices that are fast enough. With WebGPU it is a simpler one, which rests. On the other sides a strip of beach goes on beside the plot, with green land behind it. Visitors can walk down to the water. The plot has to be a box, and the building,
  pools, areas, steps and low walls have to stay on the level part. Plants, lights and furniture can stand on the slope. A fence ends where the beach begins to fall.
- `fence` is `timber`, a `wall`, `bars` or a `hedge` along the edge of the plot, with `gates` where you say. With `leaf: boards` or `leaf: bars` a gate has posts and leaves, which stand
  open towards the garden, and `width` is the way between them. By the sea, `beach: 900` lets the fence go on along the top of the beach, 900 mm high there, and a gate can stand in that part too.
- `plants` are a `tree`, `pine`, `palm`, `shrub` or `climber`, each with its own `height` if you like. A `climber` grows up the wall of the building or the low wall
  within 600 mm of it, about as wide as it is high, with flowers in the `color` you say, such as a bougainvillea.
- `planting: realistic` gives the plants, the flowerbeds and a hedge real leaves, bark and flowers in the tour and in the
  editor, and in the rendered pictures and the 3D file. Without it they are drawn simply, which is lighter: realistic plants
  add about 0.4 MB to a tour that has any. A garden that you start in the editor has realistic plants. Choose **Simple** under **Plants and
  flowers** for a lighter tour. A plan without this setting stays as it was.
- `beyond: palm` lets palms grow on the land around the plot, in the tour and in rendered pictures. `tree` and `pine` are the others. It needs
  `planting: realistic`, and leaves a beach free. Seen from outside, the trees between you and the plot step aside. They are not counted in the garden schedule.
- Grass, paving, decking, gravel and flowerbeds are drawn from photos, in the `color` you give them, in the tour, the
  rendered pictures and the 3D file. A tour carries only the pictures that its garden shows, 0.1 to 0.5 MB each. A pool is tiled, and its water is darker where it is deep.
- A plant can have a `name`: `{type: tree, at: [-2500, 14500], name: Frangipani (Plumeria rubra)}`. It goes into the garden schedule, with the
  botanical name in brackets in a column of its own. It does not change how the plant looks. The editor suggests names for each kind.
- A flowerbed and a hedge can say what grows there, in the same way, and how far apart in mm: `{type: flowerbed, at: [...], plant: Lavender (Lavandula
  angustifolia), spacing: 350}` and `fence: {type: hedge, plant: Privet (Ligustrum ovalifolium)}`. Without `spacing` a hedge has a plant every
  400 mm, in one row, and a flowerbed one every 300 mm each way. The garden schedule counts them. It does not change how they look.
- `lights` stand in the garden and shine at night: a `path` light is a low post with a pool of light around it, and a `spot` is a small
  lamp that lights the plant beside it from below. Each can have a `height`. `light: true` on a pool in the ground lights its water. Press the
  moon in the tour to see them. However many there are, a phone does not get slower. They light the ground, the paving, the fence and the
  plants. The furniture in the garden and the outer walls of the house, with their doors and window frames, catch the light of the lamps and
  of a lit pool beside them, also with realistic light at night (`lighting: {night: true}`). Furniture near a path light throws a shadow on
  the ground.
- Furniture in the garden goes in the `items` of the ground floor, as in the house, and stands on the ground there. The library has
  daybeds, loungers, a cabana and an outdoor shower. In Studio, choose a piece under 3D furniture and click in the garden, which the floor plan
  shows faintly: **Fit** (or F) shows all of it when the house is in view already, and the house again the next time. It stays clear of pools, steps, low walls and other furniture. A tree, a parasol
  or a pergola only needs room for its posts, so leaves may hang over a roof or a table.
- A door leads into the garden when it is in an outer wall. The build tells you when no door does.

In Studio, **Outside** in the Project panel has all of this. Draw the plot, ground, low walls and pools on the board by dragging a box or tapping the
corners (a low wall is 300 mm thick when you drag along its line), drag a box for steps, tap to place plants, lights, gates, dormers and roof windows, and drag anything to move it. Tap a piece of ground to raise it: **Raised by**. **Set up as** makes a pool a family pool, a lap pool, a plunge pool, one with two depths, a sun shelf or a beach entry, an infinity pool, a children's pool or a spa. **Everywhere else: Water** puts the house over a lagoon or the sea: draw decks around it, and set how far down the water is and how deep. A pool drawn on the building stands on its highest floor there. The [garden house](examples/garden-house.yaml) uses most settings.

The outside is in everything that is made of the plan:

- The build adds a **site plan**, `<name>-site-plan.dxf`, `.pdf` and `.png`: the roof from above on the plot, with the garden, the
  pools, the fence and the areas, and how high raised ground lies. The floor plan leaves garden furniture that does not fit on its sheet to this one. The sales plan gets a sheet with the garden.
- And a **garden schedule**, `<name>-garden-schedule.pdf`, `.png` and `.csv`, for quotes and orders: the plants and lights with their height and
  number, how many plants the hedge and each flowerbed take, the area of each ground, the walls that hold raised ground, the steps and low walls, the length of the
  fence, its gates, the pools with their water, and the furniture that stands in the garden. Plants that are the same share a mark, P1,
  P2 and so on, and so do lights, L1, L2. The site plan has the same marks.
- `--render` also takes the house from the garden and from above, and a picture in each place outside. For one of them alone, use
  `--room "House from outside"` or the name of the place.
- The editor's **3D model** has the buttons **Rooms** and **From outside**. **Export 3D** and a downloaded tour have the outside too, also
  from an editor page without Studio.

## Picture quality

In Studio, open **Lighting → 3D preview quality** for Walk, Cutaway, wall and outside views.
Visitors use the sliders icon below the tour. The browser remembers the two choices separately.
They leave the plan, exported settings and offline renders unchanged.

- **Auto** (the start setting) is sharp. On a slow phone or computer it draws fewer pixels while the picture moves, and a
  sharp picture again as soon as it stands still. In a tour without baked light it can also use simpler shadows.
  While the tour loads, a trial of about a second finds out where to start, so an older phone does not have to stutter first. The next visit
  starts where the last one ended, and goes up again when the trial is easy.
  No browser says that a phone saves its battery, but it then calls the page less often, 24 or 30 times a second, also while nothing moves. Auto
  notices that and draws somewhat fewer pixels while the picture moves. It stays sharp when it stands still.
  On large displays, Auto also limits pixels during movement, with a smaller budget on touch devices.
  After about three seconds of consistently smooth movement it tries one higher level at a time.
  Studio measures while you work and shows the current resolution and detail under the selector.
- **High** always stays sharp, up to two pixels per CSS pixel.
- **Fast** draws fewer pixels, simplifies live shadows, glass and mirrors, and pauses outdoor animation.
  Auto can make the same adjustments under sustained load.

In **Walk inside**, furniture and plants that stand wholly behind walls are not drawn, so a tour of many rooms stays about as fast as a tour of one.
Plants, hedges and trees farther away than 16 m are drawn with half of their leaves, each twice as wide, and from 35 m with a quarter.
A plain door on hinges counts as a wall while it is shut.

Baked light is also faster to draw than live light, so bake the light for visitors with slow devices. The setting does not
change the sharpness in a VR headset.

## Doors in the tour

Use the arrows beside **Go to a room** to step through rooms in plan order. In **Overview**
and **Top down**, each room fits the current screen. In **Walk inside**, the camera follows
a walking route and turns toward the room's view. Drag or use the movement keys to take
control. With reduced motion or no connected route, selecting a room goes directly there.
**Play tour** follows the planned stops, easing into each arrival before pausing for the view.

In **Walk inside**, doors start closed. With `doors_open: true` in the plan they start open, except those of a lift. Tap a door to open or close it, or press **E** in front of it. Tapping the floor, **Go to a room**, and **Play tour** open the doors on the way. In **Overview** and **Top down**, doors stay open so the rooms can be seen.
In VR, aim at a visible door and release the trigger to toggle it. Open doors before
teleporting through them. Leave room beside the opening for the parked leaves.
Moving doors update live shadows. Realistic light is worked out with every door open, and the open doors throw no shadow in it.

## Start from a CAD drawing (DXF)

If the client has a DXF, most of the plan can be read from it:

    .venv/bin/python build.py --new "Acme House" --dxf acme.dxf

A PDF that comes from a CAD program works too, with the scale of the drawing:

    .venv/bin/python build.py --new "Acme House" --pdf acme.pdf --scale 100

Add `--page 2` for another page, and `--crop 5,5,70,95` to read only a part, in percent of the page. Scans have no lines: import them
in [Studio](#drop-in-a-pdf-image-dxf-or-dwg).

This writes a first draft of `plan.yaml` with the walls, doors, windows, columns, room names, dimensions and known
furniture blocks, builds it, and draws it over the client's drawing in `output/check-against-original.png`. **It is a
draft: compare the two before using it.** Whatever could not be worked out is printed, and listed at the top of the file.

- With an AI agent, the [import skill](.agents/skills/drafttour-import/SKILL.md) tells it how to compare the draft with the drawing,
  correct it, or remake a plan that cannot be imported.
- It goes by layer and block names (English, and some German, French, Spanish, Italian, Dutch and Portuguese). If it finds no walls, it lists the
  layers. Then say which is which: `--layer "XYZ=wall" --layer "ABC=door"`. In a drawing with everything on one layer it tells walls, doors
  and windows apart by their shape. Furniture on that layer can then be taken for walls.
- Walls are read from pairs of parallel lines (lines between the two, such as brick and insulation, belong to the wall), doors from their swing arcs, sliding doors from panels drawn beside, in or
  along an opening (check these), windows from anything on a window layer. A straight wall can be up to 500 mm thick, or 1 m in an old
  house where the outside walls are that thick. Walls at an angle and curved walls stop at 500 mm.
- Swings can be drawn as short lines, and doors half open or wide open. A door drawn as a
  leaf without a swing is read as a swinging door and mentioned, so check it.
- In a drawing without a window layer, lines along the middle of a wall or an opening are read as a window. Check these. Where the wall itself is
  drawn in layers, such as brick and insulation, windows on the wall layer are found when those layers stop at the window, and
  the lines of the glass stand elsewhere in the wall than theirs.
- A wall that runs around the building at a distance and has no windows, such as a garden wall, is left out.
- A room name can stand on two lines, with a number above it or an area below it.
- Room numbers in the drawing are kept. In an open space, rooms end at partitions, and a gap up to 1.1 m counts as a doorway. Where there are
  none, the space is cut between the room names, so check where each one ends.
- A partition drawn without an opening closes the room off. Add a gap or a door, or the tour cannot walk in.
- If the size is wrong, give the unit it was drawn in: `--units mm`, `cm`, `m`, `in` or `ft`.
- Furniture drawn as loose lines is listed as comments with its position and size, for you to name.
- Heights are not in a 2D drawing. Set `ceiling`, `door_height` and the window `sill` and `head` yourself.
- A DWG works the same way, `--dxf acme.dwg`, once a converter is installed on your computer: the free
  [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) or [LibreDWG](https://www.gnu.org/software/libredwg/)
  (`brew install libredwg` on a Mac). DraftTour finds it by itself and the drawing stays on your computer. Without one,
  save the DWG as DXF in a CAD program.
- Walls at an angle and curved walls are read too, with their doors and windows. Curves must be drawn as arcs, not as
  freehand curves (splines).
- Folding doors are read from leaves drawn in a zigzag, not in curved walls. The tour shows two leaves on each side that
  folds, also when the drawing has more. A door drawn shut does not show where it stacks, so check `hinge` and `swing`.
- Import one floor at a time. For a building, join the drafts under `floors`, shift them so that the floors line up, and
  check that each floor has the right name.
- Straight, L, U and spiral stairs, and three flights around a well, are read from lines on a stair layer, with their winders. They are written as comments, because a plan with one floor
  cannot have stairs: take the `#` away in the lower of the two floors. Where the drawing has no arrow and no UP or DOWN,
  the direction is a guess marked CHECK. A spiral is known by its steps, which all point at one post. It must be 1200 to 3600 mm
  across. Stairs at an angle and stairs narrower than 600 mm are left out, because a plan cannot have them.
- Lifts are read from a shaft with the word Lift or Elevator in it, or from a cross on a layer or in a block with such a name. They are
  written as comments too, for the lowest floor that the lift serves. The door is on the side where the shaft has a door or an
  opening. The door drawn there is left out, because a lift brings its own, and the shaft is not listed as a room.

The same importer is in the editor: start [Studio](#start-studio), choose **Import** and drop the DXF there.

## Scan a room

In the editor, choose **Import → Scan a room**. Try **LiDAR JSON** with
[the sample scan](examples/room-scan.json) to preview a 4.4 × 3.6 m room with a
door and a window. Check the wall lengths in mm, floor area, ceiling height and
wall thickness. **Create new draft** replaces the current drawing with a single
editable room. Undo restores the previous drawing.

**Phone camera or saved photo.** Take a high-angle photo showing all the floor
corners and a large rectangle lying flat on the floor, such as a measured rug.
Avoid panoramas and ultrawide lenses. Enter the rectangle's width and depth in
mm. Tap its four corners in order, tracing the width first and the depth second.
Then tap the room's floor corners in perimeter order without repeating the first
one. Use **Zoom in** to mark each
point exactly: at full size, a tap that is 2 pixels off can move a wall by half a metre. The
editor tells you how far the lengths may be off. Use **Undo last point** to correct a tap. The editor estimates distances
on the floor plane. Add doors and windows manually and enter the ceiling height.
The photo is processed locally and omitted from the draft.

**LiDAR on iPhone or iPad.** The companion uses [Apple RoomPlan](https://developer.apple.com/documentation/roomplan).
Open [DraftTourScan.xcodeproj](ios/DraftTourScan.xcodeproj) in Xcode, select a
signing team and unique bundle identifier, and run on a supported LiDAR device
with iOS or iPadOS 17 or later. Tap **Start scan**, follow the prompts around
one room with straight walls, then **Finish scan → Share scan → Save to Files**.
Select that file under **LiDAR JSON** in the editor. The companion exports
measurements only. The browser does not need access to the LiDAR sensor.

The JSON format `plan2tour-room-v1` uses millimetres. Its `outline` contains
interior floor corners in order. Each entry in `openings` has a `center` on the
same plane, a `width` and a type of `door`, `window` or `opening`. Windows use
`sill` and `height`. Open passages become gaps. Doors use an assumed inward swing
and a common height. Review any skipped openings and verify measurements on site
before relying on the plan.

A scan is turned so that its longest wall is level. Walls that are almost square
are then straightened, which can change a length by a few centimetres. Walls at a
clear angle stay angled.

## Edit on a phone or install DraftTour

On a phone, tap **Panel** to give the plan more space. Tap it again to bring back the settings.
The panel has three heights. The short line on its top edge is a handle: drag it up for a tall panel with a strip of the plan above it,
down to the middle for half and half, and further down to put the panel away. A tap on the handle changes between tall and half. The height is kept for the next visit.
**Furniture** opens the library. Tap an item and then its position on the plan. In selection mode,
pinch to zoom the plan or 3D model. Move both fingers together to pan the plan.
Choose **Import → Photograph a plan** to trace a paper plan from the camera. Use **Tour** for
the tour and 3D export actions.

To build an installable app for a project, run the following command from the repository.

    .venv/bin/python build.py _starter --pwa

Serve the contents of `projects/_starter/output/pwa/` together in a dedicated HTTPS folder.
The app contains the starting plan and its embedded assets. Anyone who can open that URL can read them.
Use the example for a public demo. For a local test on the same computer, run
`python3 -m http.server 8000 --bind 127.0.0.1 --directory projects/_starter/output/pwa`
and open [the local app](http://127.0.0.1:8000/).

Open the URL on your phone while connected. In **Projects**, wait for **Ready for offline use**.
Choose **Install DraftTour** where available, or use the browser’s install menu.
On iPhone, use Safari’s **Share → Add to Home Screen**. Open the installed app once online before going offline.

- Choose **Projects → Save a copy** to keep a named snapshot on this device. Each save adds a copy.
  Open or delete copies from the same list, or start a blank plan by entering its width and depth.
- Storage belongs to this browser or installed app, project folder and starting plan. Changing the source
  plan can start a separate list. Export YAML before updating the app or clearing site data.
- Editing, image and DXF imports and HTML tour generation work locally. Studio server features such as
  PDF/DWG conversion, shared project saves and publishing still need Studio. Bring an exported YAML file
  back to Studio with `--draft`.

### Capture a space or an object

In the installable editor, select **Capture** on the tool rail. Name the session, choose a room on the current floor
if relevant, and enter an optional measured feature such as a doorway and its length. The measurement is a note
for later scaling. It does not calibrate the photos automatically.

- **Room**, **Furniture** and **Surroundings** guide you through overlapping passes. Choose **Live camera**,
  allow camera access, then tap the shutter. **Overlay** shows the previous shot in the current pass.
  Move between views, keep the same lens and try to keep three quarters of the previous scene in view.
  The progress bar counts photos against a suggested target. It cannot measure coverage.
- **Take photo** uses the device camera picker. **Add photos** accepts JPEG, PNG and WebP files up to 64 MB each.
  **360° panorama** takes already stitched 2:1 images. **Drone photographs** takes existing aerial images.
  For a drawing, **Photograph a floor plan** opens the usual plan importer instead.
- Tap a thumbnail to review, replace or remove a shot. An exclamation mark flags a very bright or dark image.
  Each shot is saved to this browser. **Done** stops the camera. Reopen the session from **Capture** to continue.
- **Export ZIP** saves numbered files in `images/` and a `capture.json` manifest with project, floor, room, pass,
  scale reference and image details. Original files may contain location metadata. Back up the ZIP before clearing
  site data or replacing the starter plan. Photos are separate from project copies, YAML and client tours.

For a Gaussian splat, use overlapping photos in a reconstruction tool such as COLMAP to estimate camera poses,
then train the scene separately. Capture does not upload photos, generate a 3D model or modify room geometry.

## Edit a plan visually

Generate the editor along with the usual tour and drawings.

    .venv/bin/python build.py _starter --edit

Open `projects/_starter/output/editor.html` in a modern browser. Everything runs offline.
Drag furniture, walls, windows and doors, or use the object list and enter exact positions and sizes in mm.
Drag empty space to pan. Use the arrow keys with the workspace focused to move a selected object by the
chosen increment. Hold Shift for 1 mm steps. Escape cancels a drag or clears the selection.
Use **3D model** to orbit the cutaway with door openings and low walls. Click furniture, a wall, a partition, a door or a window there to select it;
through a window's glass you can click what stands behind it, and anywhere else the glass selects the window.
Drag the selected thing to move it over the floor, with the same snapping as on the plan, and drag the arrow above it to change its
height: it takes the top of what is under it. A wall takes its doors and windows along, and has handles on its top: drag one to make the wall
longer or shorter, to move a corner, to bend a curved wall, or to change a gap in a partition. The **Wall**, **Partition**, **Door**, **Window** and
**Opening** tools draw in the model as well: tap the floor for the corners of a wall, or a wall for a door in it, and drag to turn the model in
between. The model shows walls up to 1050 mm, whatever their height is. Things selected together on
the plan move together. A drag of anything else turns the model. Scroll or pinch to zoom: what is
under the pointer stays there, so point at a corner of the house to look closer at it. Drag with the right or the middle mouse button, or
with two fingers, to slide the picture, and choose **Fit** to see everything again. The arrow keys move the selection the way you see it.
The cutaway leaves the ceiling open to show how sunlight moves across the floor.

The editor is laid out like a drawing program, around the plan:

- The **tool rail** at the left edge holds what the pointer does: under **Edit**, the kind of thing to work on (objects,
  rooms, dimensions, the footprint, services, wall finishes, balconies, structure); under **Draw**, the wall, partition,
  door, window and opening tools; and **Measure**. Point at a tool for what it does and its key.
- The **panel** holds what can be added, in four groups: **Build**, **Furnish**, **Style** and **Project**. In a wide
  window it is away, so that the plan has its room, and the four groups are menus in the bar at the top: a menu opens
  under its name and closes when you choose something in it, press Escape or click the plan. With a menu open, the
  arrow keys move in it and to the next menu. The furniture library, materials, lighting and floors open as a column
  beside the plan and go when you close them. The button at the left of the bar above the plan keeps the whole panel
  open as a column instead, and Studio remembers that. Where this guide says "in the panel", look in the menu of that
  name as well.
- The **bar at the top** has the project's name, the four menus, **Import**, **Save** and its state, **Export** and
  **Tour**. **Tour** is the main button: it makes the tour, and its window has the tour to open, download, check and
  publish. With Studio, **Export** is a menu with **Build files**, **Export 3D** and **Export YAML**. In an editor
  opened from disk the plan is kept by exporting it, so **Export YAML** and **Export 3D** are buttons in the bar. On a
  phone they are in the **Export** menu.
- The **inspector** at the right shows what is selected, with its position, size and actions at the top, and under them
  the plan's settings: snapping, the move increment, and locking and hiding.
- Above the plan are the floor, the view (**Floor plan**, **3D model**, **Walk**, **Wall**), Undo and Redo. Under it are the hint
  for the tool in hand, the language, the units, the **?** that lists the keys, and the zoom.

What the editor tells you has its place, by what it is:

- **What the tool in hand does** is the line under the plan, and nothing else is written there.
- **What just happened** ("Sofa updated", what an import changed, "Saved to …") is a notice over the plan. It goes away by
  itself, a long one later than a short one; it waits while the pointer is on it, and **×** closes it. What went wrong where
  there is no field to point at, such as a plan that could not be saved, is a red notice with an exclamation mark, and stays
  twice as long.
- **A value that was not taken** is said at its field: the field is marked in red, keeps the value it had, and the reason is
  written under it until you type there again.
- **Before something is lost** (a floor, a copy saved on the device, photographs, the client's comments) the editor asks in
  a dialog of its own. The keyboard is on the answer that loses nothing, and Escape is that answer.

In a narrower window the panel and the inspector share one column at the right, and there are no menus. On a phone the plan is on top, the tool
rail runs across under it, and the inspector and the panel follow. In a low window the tools on the rail draw closer, and
lower still they show their pictures alone; point at one for its name.

The editor is close to black and white, on the tour's warm black and paper, in a light and a dark mode. What is chosen or
pressed is ink, not a colour; walnut is kept for the logo in the bar at the top, for what is selected on the plan and for
the ring that shows where the keyboard is. The editor follows the computer; **Dark** or **Light** at the foot of the tool rail changes it, and the choice
is kept for the next visit, also on the Projects, Library and sign-in screens. The drawing board stays paper in both modes: a plan is drawn in ink. The colours are tokens at
the top of each page's stylesheet, each with a light and a dark value. After adding styles with plain colours,
`python tools/retone.py drafttour/editor/index.html` moves them onto the tokens; it takes `home.html`, `library.html` and `login.html` as well.

The sizes are a few values next to the colours, and a new style uses them, not a number of its own: text is 12, 13, 14, 16 or
20 px (`--small`, `--text`, `--body`, `--title`, `--big`); a control is 32 px high in a bar, 36 otherwise and 44 where a finger
presses (`--ctl-s`, `--ctl`, `--ctl-l`), with the tiles of the tool rail as their own kind; corners are 4, 8 or 12 px
(`--round-s`, `--round`, `--round-l`). There are two typefaces: sans for what is read and pressed, and monospace, as on a drawing,
for the names of fields, the headings of groups, the keys and the sizes.

Where the pointer is a finger, on a phone, a tablet or a touch screen that says so (`pointer: coarse`), everything that can be pressed is at least
44 px high and wide: buttons, lists, fields, the lines of tick boxes, the stars and pins on pictures. `--ctl-s` and `--ctl` are 44 px there, so a new
control that uses them needs nothing more. One exception is on a phone with a single floor, where **Walk** and **Wall** share a line with the other
views, Undo and Redo: they are 44 px high and as wide as that line leaves them, 41 and 37 px on a phone of 390. With a mouse nothing changes.
Where the plan's column is narrow, on a phone, an upright tablet or in a narrow window, **Language** and **Units** are in **Plan settings** and not
under the plan, and the line under the plan has its room for the hint. In Safari, and so in the Mac app and in every browser on an iPhone or an iPad,
a dropdown list keeps the height of its letters whatever a page asks for; the editor draws its lists itself there, with its own arrow, so that they
have the height of the other controls.

Every dialog has the same frame. Its title is at the left of its head and a cross at the right closes it: where the dialog has
**Cancel**, the cross does what Cancel does. The head stays in place while a long dialog scrolls. A dialog is 440, 560 or 920 px
wide (`--dlg-s`, `--dlg-m`, `--dlg-l`), and the mood board and the design options 1120. **Cancel** comes before the main
button, which is the one dark button and the last in its row. A question that has to be answered, such as the one before
something is deleted, has no cross; and **Decorate** is a screen of its own.

To work on several objects at once, hold Shift and click each one, or hold Shift and drag a box over open floor: drawn to
the right it takes what lies inside it, drawn to the left also what it touches. Ctrl+A selects everything on the floor.
Drag one of them, or use the arrow keys, to move them all. Doors and windows in a wall that moves go along. Rooms stay
where they are: choose **Find rooms** afterwards. In the inspector, line them up on a side or on their middle, or space three
or more evenly between the first and the last. **Rotate**, or R, turns them a quarter about their middle, each keeping its
place among the others; four turns end where they began. **Mirror ↔** and **Mirror ↕**, or Shift+H and Shift+V, turn them
around to the other side of their middle. A plain click selects one object again.

Mirroring changes hands, not only places: a door gets its hinge on the other side, a corner kitchen its short leg, and a
corner sofa its long side. For the unit on the other side of a corridor, choose **Floors, stairs & lifts** and then **Left to
right** or **Top to bottom** under Mirror. That turns around the whole floor: walls, rooms, doors, windows, furniture, stairs,
lights, finishes, measurements and the tracing image. With several floors it does all of them about one line, so that stairs and
lifts still meet; clear **Every floor together** for this floor only. `north` and the sun belong to the site and stay. Pictures,
books and small appliances keep their own shape. Doing it twice gives the plan back, and so does one Undo.

In the plan, `flipped: true` on an item with one `model` asks for its mirror image:

```yaml
      - {type: sofa, at: [1000, 1000, 3000, 2600], model: corner_sofa, flipped: true}
```

The drawings show a corner sofa as an L, with its long seat on the side it has in 3D.

On a touch screen, choose **Select several** under the object list. Each tap then adds an object or takes it out, and a drag
over open floor draws the box. Choose **Done selecting** to move them.

A right-click on the plan or in a 3D view opens a menu for what is under the pointer. The arrow keys and Enter work in it, and Escape closes it.
On a phone or a tablet, hold a finger still for half a second: the same menu opens, also on an iPhone and an iPad, which have no long press of their
own for a page. A finger that moves still drags, two fingers still zoom, and while a wall is being drawn a long press does nothing.

| Right-click on | What it offers |
|---|---|
| A piece of furniture, or several objects | Duplicate, Copy, Cut, Rotate, Colour and material, Swap for another, Mirror and Delete |
| A wall | Add a door or a window at that place, its finish, and the wall seen from the front |
| A door | Open to the other side, hinge at the other end, how it opens, its colour and material, and its wall from the front |
| A window | The colour of its frame and its glass, and its wall from the front |
| Open floor | For the room there: rename, floor finish, skirting, ceiling, and walk from that place. For the plan: Paste here, Select all, Mirror the floor and Fit plan |
| Anything in **3D model**, **Decorate** or **Walk** | What fits there from the rows above, and for the view: change this finish, walk from here, zoom in here, show everything, and show on the floor plan |
| A lamp, socket or pipe, under **Building services** | Its light pattern and its switch, Duplicate and Delete. On open floor: add a downlight or a pendant there |

Everything in the menu is also in a panel or on a button, for a tablet or a phone.

**Duplicate**, or Ctrl+D, puts a copy beside what is selected and selects the copy. Move the copy and duplicate again to
repeat the same step: that makes a row of desks. Ctrl+C, Ctrl+X and Ctrl+V copy, cut and paste under the pointer, also on
another floor and in another project. The **Copy** and **Paste** buttons in the inspector do the same without a keyboard. Delete or Backspace removes the selection. Other keys on the floor plan: R rotates the selected furniture
or door, F fits the plan, + and − zoom, M measures, and W, P, D and N draw a wall, partition, door or window. On a Mac, ⌘ works as Ctrl.
The **?** under the plan, or the ? key, lists every key.

**Copy to another project:** copy a kitchen, a wardrobe or any selection, open the other project in the same browser, in this tab or
in another, and choose **Paste**. The pieces keep their sizes, their own colours and their places among each other. Pieces without a colour
of their own take the colours of the project they are pasted in. A model of the studio library or a collection is found again there, and a
model that only the first project has is put inside the plan. Studio says so when a pasted piece reaches above the ceiling. Finishes of
walls and floors, lights and sockets are not copied this way. To copy a whole television wall, use
[**Copy this TV wall**](#make-a-tv-wall).

Under **Lock and hide** in the inspector, **Lock** keeps walls, doors and windows, or furniture from being selected: clicks,
selection boxes and Ctrl+A pass over them, and they look faded. Lock the walls to drag a box over a room's furniture
without taking the walls along. A locked door or window still moves with its wall. **Hide** takes a kind off the floor
plan, in every layer, to see the rest more clearly. The 3D model, the walkthrough and the tour still show it. Adding
something of a locked or hidden kind unlocks and shows that kind again. This computer remembers both for each project.
They are not part of the plan, so another person sees everything.

A building with several floors has a floor menu.

### Compare design options

Open **Design options**, type a name and choose **Duplicate & edit**. The copy starts with
every floor, the furniture, finishes, lighting and prices. Change the copy, then open
**Design options** again. The left side shows the active plan. Choose another option on the
right and a floor to compare. Both drawings use the same scale.

Select **Before & after** to reveal one drawing over the other. The alternative is Before
and the active design is After. Drag across the plan, use the slider with the arrow keys,
or tap a design name to show it in full. **Download comparison** saves a standalone HTML
file with the two drawings of this floor. It includes a project total only for a design
that shares its estimate with clients. Budgets stay private. The 3D tour still contains
only the active design.

Set prices and an optional budget in **Project estimate**. The editor and **Decorate** show
the running project total, missing prices and how much is left or over budget. **Style room**
also shows the projected total before you apply the makeover.

**What is different on this floor**, under the drawings, lists what was moved and how far, what has another size, what is only in one
of the two, and how the rooms changed. It knows an object by [its id](#ids-of-objects), so a sofa that went to another room is
still the same sofa. Lights, finishes and services are named when they differ, without details.

**Dim matching walls, openings, partitions and furniture** leaves changed objects at full
contrast. Moving a sofa shows its old position on one side and its new position on the other.
The room list and furniture count cover the displayed floor. Estimates cover the whole project
and are marked partial when prices are missing. Colour swatches show explicit finish and palette colours.

Choose **Edit alternative** to switch. **Rename active** uses the name field. Delete applies
to the alternative and asks for confirmation. Undo and redo include option changes.
A project can hold up to eight designs. Large images and textures increase draft size.

Studio Save and **Export YAML** keep all designs together. The active plan stays at the top
level of the YAML file. Other layouts sit under `design_options.alternatives`. Imported models
are shared across the project. Build, render and generate tours from the active option.
Share the tour when you want clients to see only that layout.

### Check the layout

**Check the layout**, under **Project**, measures how well the plan works and lists what is tight, blocked or in the way. It is there
in Studio, not in an editor file opened from disk.

- The findings are in three parts: safety and access, what gets in the way every day, and what the rooms could give. Each one says
  how much there is, what to aim for and what would help. The pins on the plan have the same numbers.
- It also finds gaps under 600 mm between furniture, or beside a wall, that people squeeze through to save a walk or because there
  is no other way. Chairs, low tables and other things that are moved aside do not count.
- Choose a finding to go there. What it is about is selected, so you can drag it at once. The list is measured again after each
  change, and says how many findings are solved since you started.
- The floor is coloured by how much room there is to walk with everyone on their seat. **Colour the floor by room to walk** turns
  that off.
- **Set aside** puts a finding away that is fine as it is. It stays under **Set aside** and can come back.
- **In order** lists what was measured and is fine, and **Sizes** the narrowest way, doorway and place behind a chair.
- A plan with a bed, or with the rooms of a home, is judged as a home, with smaller targets. **Judge it as** changes that. For a
  workplace, **Visitors go to** says which room guests walk to, to count the desks on their way.

What you choose here is remembered on this computer for each project. It is not in the plan. The targets are planning guidance, not
the building rules of your country. To compare layouts, or to have new ones proposed, use [the review skill](#ask-an-ai-assistant-to-lay-out-rooms).

### Building guidelines

**Building guidelines**, under **Project**, puts the rules of a place beside what the plan measures. It is there in Studio, not in an
editor file opened from disk. It is a help while you draw, not an approval: check with the authority before you build.

- A guideline is a text file. **Add a guideline** reads one and keeps it on this computer, beside your projects. DraftTour comes
  without any; people share theirs in [drafttour-guidelines](https://github.com/drafttour/drafttour-guidelines). **Get an example** saves a small one to begin with, and **Save a copy** gives back a file that you added, to change it.
- Tick the guidelines that the plan follows. Some rules need what no drawing says, such as the front of the plot or the zone. These
  are asked once. The answers, and the rules that you tick off as checked, are in the plan, so they go along with the project.
- Each rule **does not fit**, **needs an answer**, is one to **check yourself**, **fits**, or is **not about this plan**. What does not
  fit has a pin on the plan. The list is measured again after each change.
- Rules about the edges of the plot need `plot` under [outside](#outside-roof-garden-and-pools).
- The plan also keeps the edition of each guideline, and says when this computer has another one.

```yaml
guidelines:
  - {id: my-town-homes, edition: "1", answers: {front: bottom, zone: centre}, checked: [trees]}
```

#### Write a guideline

A file has `format: 1`, an `id`, a `name` and `rules`. It can also have `edition`, `status`, `country`, `covers`, `language`, `source` (with `number`,
`title`, `issued_by`, `date` and `link`), `areas` (`sq m` or `sq ft`) and `ask`. It holds words and sizes only, never code.

```yaml
ask:
  zone: {text: Zone on the town map, choices: [centre, outskirts]}    # or number: true
rules:
  - id: height
    title: Height
    article: "6"
    text: At most 15 m in the centre, and 9 m elsewhere.
    measure: building_height
    limits:                                   # the first one that holds counts
      - {when: {zone: centre}, max: 15000}
      - {max: 9000}
```

A rule has an `id`, a `title` and a `text`, and can have an `article`, a `page`, a `question` or `note` of whoever wrote it down, and the `original` text in
its own language. Without `measure` people check it themselves. `when` says for which plans a rule or a limit counts: a choice, a list
of them, or `{from: , to: }` for a number. It can ask for your own questions, and for `plot_area`, `pavement`, `front`, `building_height` and `floor_count`.

| `measure` | What it measures | It can have |
|---|---|---|
| `setback` | mm from the edge of the plot to the building and its balconies, for each floor. Less than 0 is over the edge | `at`: `front`, `rear`, `one side` (the widest) or `both sides`; `floors`, `height` |
| `eaves` | mm that the roof goes further out than the building | `at` |
| `coverage` | % of the plot under the building | |
| `floor_ratio` | the area of all floors, divided by the plot. Without lift shafts, openings in a floor and roof terraces | |
| `building_height` | mm from the pavement to the top of the roof slab, of a pitched roof, or to the floor of a roof terrace | |
| `floor_count` | floors, without a roof terrace | |
| `lift` | the height in mm of a building without a lift | |
| `fence` | mm, the fence around the plot | |
| `ceiling` | mm, the lowest place in each room | `floors`, `only`, `except` |
| `room_area`, `room_width` | the area in the unit of `areas`, and the widest circle that fits in mm | `floors`, `only`, `except`; `room_area` also `total: true` |
| `openings` | % of the floor that opens to the air. Rooms without a wall between them count as one | `floors`, `only`, `except` |
| `sill` | mm, windows that open, but not onto a balcony | `floors`, `height` |
| `no_window_on_edge` | windows in a wall on the edge of the plot, except at the front. It has no limits | `floors` |
| `door_width` | mm, the opening in the wall | `floors`, `only`, `except` |
| `railing` | mm, railings of balconies and drawn ones, not those of stairs | `floors` |

`floors` is `all`, `ground` or `upper`. `only` and `except` are words in the names of rooms, such as `[bedroom]`. `height: {from: 3000}` takes only the floors or
windows that start so many mm above the pavement. Write the rules in your own words, and name the official text as the source.

### Ids of objects

Every object in a plan has an `id`, such as `door-4k9x2m`: walls, doors, windows, furniture and rooms, but also lifts, columns, railings, wall finishes, sockets,
dimensions, notes, floors, the pools, areas, plants and gates of the garden, and the dormers and windows of the roof. It is the object's name for as long as it is in the plan.
Moving it, changing the order of the list, undo and redo, saving and opening again all leave it as it is. A copy gets an id
of its own. When a wall is split, the first part keeps the wall's id and the second gets a new one. When two walls are
joined, the id of the selected one stays. A piece put in the place of another with **Swap** keeps the id, and so does a room
that gets another name or shape. A design option made with **Duplicate & edit** has the same objects under the
same ids, so one door can be found in every option. What hangs from the ceiling under `fittings`, such as ducts and beams, counts with the lights. Lights that the tour places
by itself have no ids until you change one. Only the lines, rectangles and arcs under `context`, which show what lies around the building, have none.

A plan without ids gets them when the editor opens it. They are written when you save or export, not before, and from then
on they stay. Ids change nothing in the tour: that of a plan with ids is the same file, byte for byte. Only the
[review page](#client-review) has them, to know what a comment is about.

    schema: 22
    walls:
      - {at: [0, 0, 8000, 150], id: wall-7h6id6}
      - {path: [[4950, 150], [4950, 5850]], thickness: 100, bow: -900, id: wall-umfg3d}
    doors:
      - {at: [4900, 1200, 5000, 1900], swing: right, hinge: top, id: front-door}
    items:
      - {type: sofa, at: [500, 600, 2700, 1500], id: item-p3v8qa}
    rooms:
      - {name: Living, rects: [[150, 150, 4900, 5850]], id: room-c27hzd}
    columns:
      - {at: [4000, 3000, 300], id: column-m3k8wd}
    cladding:
      - {shape: [[0, 0], [600, 0], [600, 40]], id: cladding-x9r2ta}

A straight wall with an id is written with `at`, its rectangle. Without an id it stays a list of four numbers, and both read
the same. So does a column, and a piece of cladding has its corners under `shape`. In a plan you write by hand, ids are optional and you can choose your own: 1 to 40 lower-case letters, digits, `-`
or `_`, starting with a letter or a digit. If two objects have the same id, as after copying a line, the second counts as a
copy without an id of its own. The build says which one, and Studio gives it an id when it saves.

`schema` is the version of the plan's format. A plan without it is version 1 and opens as before. Version 2 has ids for walls, doors and
windows, version 3 for partitions, furniture and rooms too, version 4 can have a roof, a garden
and pools under `outside`, version 5 has ids for stairs, ceiling lights, floors and pools, version 6 for everything else,
version 7 can have dormers, roof windows and pools on a floor, version 8 the `beam` of lamps, version 9 realistic `planting` in the garden,
version 10 finishes from photos, version 11 the `finishes` of a piece of furniture, version 12 wood and stone among them, version 13 `lights` in the garden and in a pool, version 14 wood and stone for cabinets and worktops, version 15 the `name` of a plant, version 16 wood and stone for cabinets with round ends, version 17 the `finish` and `color` of a door, version 18 rooms under a sloped roof, version 19 `level`, `steps` and `low_walls` in the garden, version 20 the `plant` and `spacing` of a hedge and a flowerbed, version 21 sunken ground, version 22 curved steps in the garden, version 23 more forms of pools, with steps, a ladder, a bench and a shelf in them, version 24 a building and its decks over water, and a thatched roof, and version 25 the sea along one side of the plot, a roof over a lower floor with longer ends, timber railings, and low walls up to 3 m, version 26 bathtubs, clear coloured glass, a round platform at the steps of a pool, climbing plants and carved doors, version 27 a gable that comes to a point, low walls with boards, and trees beyond the plot, version 28 posts in the garden and a timber frame under a floor that reaches out, version 29 floors that lie higher or lower and the steps between them, version 30 windows with a shape of their own, frames for glass doors, openings in ceilings and roofs, glass that goes on into the ceiling or around a corner, and stairs of timber, version 31 the language of the drawings and lists, version 32 a fence along the top of a beach and gates with leaves, version 33 `skirting`, version 34 `light_files`, version 35 the light patterns that come with DraftTour, version 36 stairs with `winders` or three flights and lifts with a `second_door`, version 37 `zellige` tiles, version 38 `canopies` and `signs`, version 39 tiles in two colours and `ribbed` glass, version 40 the `environment` and the surface properties of finishes, version 41 room reflections, walkthrough cameras and glass, version 42 `sections`, version 43 sun shafts, atmospheric haze, wind and moving water, version 44 indirect light, woven fabrics and window casings, version 45 `niches`, version 46 a `curve` in a ceiling, version 47 `window_style`, `door_style`, and handles and more looks for doors, version 48 `guidelines`, and version 49 the finish `coral_stone`, and finishes from photos on the outer walls. A plan
saved by a newer DraftTour than yours says so instead of opening wrongly: update DraftTour to read it. Studio writes the newest
version it knows, so people who share a project should update together.

If you add a setting to the code, or a value to one, give the format a new version: a line in `VERSIONS` in `drafttour/ids.py` and the same
number in `drafttour/editor/ids.js`. Then run `python tools/format.py --write`. A test stops a change without one.

### Draw straight on the plan

Under **Draw** on the tool rail, choose **Wall**, **Partition**, **Door** or **Window**, or press W, P, D
or N on the floor plan. The tool stays in the hand, so one door follows another. Escape, **Done drawing** or the same
button again puts it down.

- **Wall**: tap each corner. A corner goes straight up or across from the one before; switch **Straight up or across**
  off for walls at an angle, or hold Shift to keep one corner straight. Enter, a right-click or a second tap on the last
  corner ends the wall, and tapping the first corner again closes a room. Backspace takes the last corner back. A corner
  near a wall takes the middle line of that wall, so the two are joined; hold Alt to leave the walls out of it. The walls
  are added in one step for Undo, as boxes like the other walls of a plan, with whole corners. Set the thickness in
  the inspector.
- **Door** and **Window**: point at a wall and tap. The opening is fitted into that wall, beside other openings where it
  has to be, at the width set in the inspector. A door opens to the side of the wall the pointer is on, and also fits in
  a partition. Use **Other side** and **Other end** in the inspector afterwards.
- **Partition**: tap its two ends. Choose glass or a solid thickness in the inspector.

A wall has to stay inside the building and cannot run along another wall. Rooms are not changed: choose **Find rooms**
under Rooms when the walls are drawn.

### Draw on an imported plan

The **Draw in a window** controls, under **Build** in the panel, open the current floor
with its reference image and objects, for drawing by lengths and angles, for a wall lower than the ceiling, a partition
with a gap, the outer footprint and stairs. Tap to place points. Drag a point to
adjust it or select it and enter X and Y in millimetres. The grid sets the
rounding step. **Undo point** removes the last point. Cancel discards the sketch.

- **Walls** draws a connected run. Tap a starting point and each corner. Turn
  off **Orthogonal** to draw freely or hold Shift to constrain a segment.
  To draw an exact segment, enter its length and clockwise angle from the right
  (0° right, 90° down), then choose **Add segment**. Typed angles override
  the orthogonal setting. **Close loop** connects back to the first point.
  Set the thickness and height, then choose **Add walls**. Undo removes the
  entire run. Each segment can be selected and edited independently.
- **Footprint** traces a replacement outer boundary. Tap each corner once in
  order. Check the closing edge, side lengths and area before applying. If the
  floor has a single room matching its outline, the room can follow the trace.
  On an empty floor you can also generate perimeter walls inside the trace.
  Existing walls stay in place. Resize rooms that extend beyond the new outline
  before applying a smaller footprint.
- **Partition** takes two endpoints. Choose glass or a solid partition and
  optionally enter the width of a centred opening. After adding it, drag its
  handles or use **Add gap** for further openings.
- **Stairs** takes two opposite corners on the lower floor. If the floor above
  is missing, choose **Add blank floor above & draw stairs**. The new floor is
  a separate undoable change and stays if you cancel the sketch. Choose
  **Review stairs**, adjust shape and direction, then **Add stairs** to check
  the landings and routes. Use **Draw area on plan** in the floors panel to
  redraw an existing stair or lift before updating it.

Check both floors in **Walk**, then save the project in Studio or export a
draft. **Tour** uses the edited footprint, partitions and staircases.

### Reshape walls, partitions and the building

- **Walls.** Drag a wall to move it or drag a round handle to move an end.
  Enter **Length** to extend a straight wall from its first point, or set
  **Angle**, **Thickness** and **Height**. Heights below the ceiling are
  stored on path walls as `height` in mm. Keep walls with openings full height.
  Use **Walk** to check the actual height. The cutaway caps walls at 1050 mm.
- **Split** uses the distance from the first end. Leave at least 100 mm on
  either side and split outside openings. **Join** combines touching collinear
  segments of matching height and thickness. **Add bend** inserts a path point.
- **Keep wall joints and room edges linked** moves shared endpoints, stretches
  perpendicular walls that meet a straight wall, and resizes matching rectangular
  room edges when the wall slides. Uncheck it to detach the wall. Attached doors
  and windows follow either way. Use **Rooms** for other boundary changes.
- **Partitions.** Drag the ends, and drag the small handles to change where you can walk through. **Add gap** makes
  another opening. A thickness of 0 is a glass screen, 40 mm or more a solid wall. Drag a door onto a partition to place it
  there. It becomes a glass door and moves along with the partition. Untick **Show the gaps on the drawing** for a
  partition that the drawing shows as one unbroken line: the gaps stay open in 3D and in the tour (`gaps_on_plan: false`).
- **Round corners.** Under **Footprint**, choose a corner, type a radius and press **Round corner**. The outer walls end where the curve begins, a curved wall
  joins them, and the rooms follow. Choose any point of the curve to change the radius or to **Make it square** again. Doors and windows stay in the straight parts.
- **Footprint.** Choose **Footprint** and drag an edge of the building. The outer walls, the walls that meet them, rooms,
  doors, windows, dimensions and furniture against the wall move along. Or type a length. **Add step** turns a rectangle
  into an L. **Add corner** gives you a new corner to drag, and **Remove corner** takes one away.
  With **Keep square corners** off, a corner moves freely and the walls and rooms beside it turn with it.
  Switch off **Walls, rooms and dimensions follow** to change only the outline.
- Each floor has its own footprint, so change the other floors too. The left and top of the building stay at 0: when you
  make it larger on that side, everything else moves over. An edge cannot move over stairs.

### Give a room its own ceiling

Choose **Rooms**, select a room and set **Ceiling**: the floor's own height, another height, one slope, two slopes with a
ridge, a round vault, waves, flat with rounded edges, open to the floor above, or open to the sky. **Walk** shows it at once, and lamps move to the new height. You cannot walk where the
ceiling is lower than 1.85 m. A ceiling that would reach into the floor above is refused.

For rooms under a roof, open **Outside**, choose a gable, hip or shed roof and lower **Meets the walls at**. The rooms that the roof now cuts through follow it when you save.
On the top floor of a house with such a roof, **Follows the roof** is in the list of ceilings too.

### Edit floors, stairs and lifts

Open **Floors, stairs & lifts**. On the top floor, choose **Add blank floor** to reuse the
outline with one empty room, or **Duplicate floor** to copy the layout and furnishings.
The copy gets unique room names. Use the floor menu to switch levels. Change the
floor name and floor-to-floor height with **Apply settings**. The height includes
the slab and must exceed the ceiling height by at least 50 mm.

On the lower floor, choose **New stairs or lift** or select an existing one. Pick a
straight, L-shaped, U-shaped or spiral stair, or three flights around an open well, set the direction of the first flight and
choose which way to turn. **Winders in the corners** gives steps that turn, three to a corner, in place of landings. They need flights of 700 mm or more. For a spiral, also choose the side where people walk off at the top. Drag the preview into place and drag its corners to change
the size, or enter the footprint in millimetres. Leave both landing markers clear on their respective
floors. Stairs that would cut off a room or an entrance are refused, counting doors as standing open. Click **Add stairs** or **Update stairs** to apply the preview.

For a lift, set the shape to **Lift** on the lowest floor it serves, then choose the side of its door and the floor it goes
up to. **Second door** opens it on another side too, and below it you can choose which door opens on each floor. Its shaft stands on the same place on every floor, so keep that place and the front of its doors clear on each of them.

In **Walk**, approach a landing and choose **Go upstairs** or **Go downstairs**, or stand at a lift and choose **Take the lift**,
to check the other end. The generated tour takes visitors along the steps.
Connect each pair of floors for a continuous walking route. Removing the top
floor also removes stairs leading to it, and lifts then stop one floor lower. Undo restores both.

Select a door to choose how it opens: swinging, sliding along the wall, into the wall, or as glass panels. **Other side**
and **Other end** turn it around.

**Snap walls and doors** is on by default. Drag a wall end close to another wall to join them.
Drag a door near a wall to match its thickness and direction while keeping the clear opening width.
A door can also move onto a wall at an angle, and back. Amber guides indicate a snap. Existing doors and windows block automatic placement.
Without a guide, the door moves freely. Hold Alt or Option while dragging to bypass snapping,
or switch it off in the inspector. Arrow keys and numeric fields always use exact moves.

Moving a wall carries doors and windows that fit within its length and match both wall faces.
Resizing a wall leaves the openings in place. Check the swing and the YAML `outside` flag
when moving a door between interior and exterior walls.

### Generate a floor plan from a brief

Open **Generate floor plan** in the editor. Enter the outside dimensions or
gross area and the rooms you need. Try “12 × 9 m, three bedrooms, two bathrooms,
open kitchen” or “90 m², two bedrooms, a study and a separate kitchen”.

- **Offline** reads simple English briefs with metres, millimetres, feet, m² or
  square feet. Unmarked lengths are metres. The default is a combined living
  room and kitchen with one bathroom. An area alone gives a rectangle with an
  approximate 1.35 to 1 aspect ratio.
- **ChatGPT, Codex, Claude, Gemini or another assistant** works by copy and paste.
  Choose **Copy prompt**, send it to your preferred assistant and paste its JSON
  reply into **Assistant reply**. The prompt contains the brief and format rules.
  DraftTour never contacts these services directly. You can also use the
  [standalone prompt](examples/floor-plan-prompt.md).
- **Ollama** appears when Studio has a model configured as described below.
  Only the brief is sent with the instructions. Review the resulting room list
  because a model may misunderstand requirements.

Choose **Generate layouts**, compare A and B and select **Add as new option**.
The previous design stays in **Design options**. Undo reverses the change.
The editor computes the walls, doors, windows, dimensions and walking route
locally. Adjust the plan and use **Auto-furnish room** to place furniture.

This generator handles one rectangular floor, 5–40 m per side, with 2–12
requested rooms plus an entrance hall. It tries room groups on either side of
a central hall or a compact entrance for a studio. Some combinations will not
fit. The results are concepts. Check all dimensions, access and site constraints
before relying on them.

### Design assistant

Open **Design assistant** in the editor's panel. Write a request, choose
**Preview edits** and check the scope, swatches and any green furniture footprints.
**Apply edits** changes the draft. Undo reverses the entire request in one step.
Cancel or change the text to discard a preview.

The offline editor uses built-in English commands. Try these examples.

- “Use Japandi, paint the walls sage and make it brighter”
- “Cream walls and navy upholstery”
- “Use oak floors and sunset lighting”
- “Make the room cozy” for warmer light and softer shadows
- “Furnish Living room as a study” for an available furniture layout

Combine commands with commas or “and”. Use a listed colour or a six-digit hex
colour such as `#adc8bb`. Surface changes cover the current floor and replace
existing textures on those surfaces. Furniture colours and lighting affect all
floors. A style combines both scopes. Layouts use one exact room name from the
current floor and the existing clearance and route checks. No command removes
objects, changes the structure, saves or publishes the draft.

#### Optional language model in Studio

For more flexible requests, run Ollama with a locally installed model. Launch
Studio with the model name from your installation, for example

```sh
DRAFTTOUR_MODEL="your-installed-model" .venv/bin/python build.py _starter --studio
```

Select **Use Ollama** in the text assistant. Studio sends the request and current
floor's room names to the [Ollama chat endpoint](https://docs.ollama.com/api/chat)
on `127.0.0.1:11434`. Choose a local model for private projects. The text request
omits the plan file, images and 3D models. The editor checks each proposed edit
against supported operations and calculates furniture positions itself. Review
the proposal for missed details or misinterpretations. Turn off Ollama to use
the offline commands again.

### Ask an AI assistant to lay out rooms

Open this checkout in Codex and use [the layout skill](.agents/skills/drafttour-layout/SKILL.md).
For example, ask “Use `$drafttour-layout` to add a reading chair to the living room
and a bedside table to the bedroom in the starter project. Keep the current
furniture and build a draft tour.” The assistant chooses placements from your
brief and checks their footprints against the plan. The helper writes a new
YAML file and leaves the source intact.

For kitchens, fitted wardrobes, storage and tables with exact sizes, use [the cabinetry skill](.agents/skills/drafttour-cabinetry/SKILL.md):
“Use `$drafttour-cabinetry` to build the kitchen in this drawing.” Its helper works out the place a kitchen needs and
where every unit stands, without changing the plan.

For a room that also has to look good, use [the design skill](.agents/skills/drafttour-design/SKILL.md):
“Use `$drafttour-design` to design the kitchen and the living room, in oak and dark green.” It has a page each for kitchens, living and
dining rooms, bedrooms with wardrobes, bathrooms, and light, colour and materials. Its helper checks what belongs together, such as the
worktop beside a hob, a rug under a sofa, a lamp over a table and both sides of a bed:

    .venv/bin/python .agents/skills/drafttour-design/scripts/check.py projects/NAME/plan.yaml

For what lies around the house, use [the landscape skill](.agents/skills/drafttour-landscape/SKILL.md):
“Use `$drafttour-landscape` to design a garden with a pool behind this house, by the sea.” It has pages for places such as a front garden,
a terrace, a pool, a courtyard and a beach, for planting with a list for the Maldives, and for materials, shade and light at night. Its helper
checks the way from the gate to the door, space around tables, trees too near the house, shade, dry ground beside the pool and lights:

    .venv/bin/python .agents/skills/drafttour-landscape/scripts/check.py projects/NAME/plan.yaml

To find out how well a layout works, use [the review skill](.agents/skills/drafttour-review/SKILL.md):
“Use `$drafttour-review` to review this office and propose better layouts.” Its helper also runs by itself:

    .venv/bin/python .agents/skills/drafttour-review/scripts/review.py projects/NAME/plan.yaml --out review

It measures corridors, doors, the space behind desks and in front of cupboards, daylight, what guests walk past and the
walk to the way out, lists what is tight, and draws it on the plan. Give it several plans to compare them. The targets
are planning guidance, not the building rules of your country.

### Edit interiors from eye level or above

Open **Walk → Edit interiors** to use the whole viewport for first-person editing.
You can also choose **3D model → Edit interiors** or **Decorate → Edit**.

- Tap a room floor, the inside face of a wall or the ceiling to open the finish swatches.
  A wall finish covers the selected room edge. Ceiling changes apply across the level.
  Floors outside a named room use the general floor finish.
- Tap furniture for **Finish**, **Rotate**, **Duplicate**, **Resize**, **Swap** and **Delete**.
  Available actions depend on the piece. Finish lets you change a part's colour and, where
  supported, choose a fabric, wood or stone. Use **＋ Furniture** in Walk or the cutaway to add pieces.
- Drag furniture to reposition it. Drag empty space to turn the view. A blocked drop restores
  the previous position. **Snap** aligns centres and edges, finds equal gaps between neighbours
  and attracts pieces to horizontal or vertical walls on the plan. Choose a spacing for nearby
  furniture or duplicates. Hold Alt to bypass alignment while dragging.
- **Undo** reverses a change. **Done** leaves interior editing with changes in the draft.
  Use the regular save or export controls to keep the project.

### Design mood boards

In **Style → Mood boards**, start a board with a room or collection palette, a colour,
material samples and furniture from the library. **Style room → New mood board** copies
the current palette without including the reference photo or applying the makeover.

- Add or drop JPEG, PNG or WebP photos up to 16 MB each. Select a photo and choose
  **Get colours** to extract editable swatches on your device.
- Edit the title, notes and sample captions. Drag samples into order or use the arrow
  buttons on a phone. Each board holds up to 24 samples.
- **Save HTML** creates a standalone client board. Open it in a browser to view or
  print to PDF. **Open board** in Studio makes it editable again.

Boards stay in the current tab until you save them. Save each board separately before
reloading. A board includes its visible notes and selected pictures. It stays separate
from the plan, prices and tour.

### Make over a room from a reference photo

Open **Decorate → Style room → Match a photo**. Choose a JPEG, PNG or WebP up to 16 MB.
The editor clusters colours locally and suggests a furniture collection. A straight-on photo
with a visible floor works best. Review the illustration beside the photo. Adjust the wall,
floor, wood and fabric colours, choose a floor material or try another collection.

For a visual analysis of furniture shapes and materials, configure Studio with a vision-capable
Ollama model using `DRAFTTOUR_MODEL` as described above. **Analyse with Ollama** sends a resized
JPEG (up to 512 pixels on its long side) to that model through Studio. Use a locally installed
model for private photos. The offline match remains available if the model cannot process images.
The photo is discarded when you clear it or close the dialog. DraftTour saves only the applied edits.

The room checklist and projected costs use your actual layout. The photo guides the style,
while the planner finds space for missing pieces. It does not reproduce objects or infer
measurements from the photo. Existing furniture stays in place. To change its colours too,
select **Recolour matching wood and fabric**. Custom finishes stay intact. Choose **Make over room**
or **Apply palette**, then use **Undo** to reverse the whole change.

### Decorate a room in 3D

Choose a floor, then **Decorate** in the view bar. Pick a room and check its suggested use.
Drag to turn the cutaway, scroll or pinch to zoom in where you point, drag with the right mouse button to slide, and use **Fit room** to reset the view.

- Open **Style room** to see a checklist for the selected room use. Choose from eight collections
  including Japandi, Scandinavian and Tropical. Studio suggests a collection from furniture
  already in the room. The illustrations show the colour schemes.
- Tap **Add** for one suggestion, or **Add set** for a piece and its matching companion.
  **Make over room** adds all the suggestions that fit. Existing pieces stay in place. Clear
  **Match floor and wall paint** to keep the current finishes. Individual accent walls stay on top.
  **Undo** reverses the entire makeover in one step. The suggestions run offline.
- Tap **＋** for a suggested position. Go through the furniture and tap a model to place it. In a window that
  is wider than it is high the furniture is a column beside the room, so the room keeps the whole height. On an
  upright screen it is a row under the room, which slides sideways.
  **Next layout** cycles through other arrangements where available. Pins do not change the plan.
- Choose a furniture type to search the room for a free position. Studio checks the footprint,
  ceiling, approaches to doors and walking routes. It can suggest nightstands beside a bed
  or a table in front of a sofa. If there is no clear position, try a smaller piece.
- Tap a piece, **⇄** or **Swap furniture** to try replacements in place. **Revert** restores the
  original. **Keep** finishes the comparison. Several previews count as one step for **Undo**.
- **Done** keeps changes and returns to the previous view. Use the regular 3D model for precise
  dragging and rotation. Furniture must be visible and unlocked.

The tray uses models already loaded in the editor. For wall-mounted objects, items that stand
on another piece and models still in a Studio collection, use **3D furniture**. The suggestions
do not check plumbing or electrical connections.

### Auto-furnish a room

Open **Auto-furnish room** in the panel. Select a room on the current floor and
check its suggested use (bedroom, lounge, dining, study, kitchen or reading).
**Next option** cycles through up to six layouts. Green pieces are additions.
**Apply layout** adds them as editable 3D furniture. **Undo** removes the set
in one step. Cancel leaves the plan unchanged.

A bedroom gets the widest bed that takes up to a third of its floor, from `king_bed` down to `single_bed`, with a
nightstand on each side where they fit.

The assistant runs offline without an API key. It matches the room name to
examples, then searches rotated arrangements of built-in models. When similar
rooms in the draft have matching models, the three closest in area influence
placement, orientation and model choice. Existing solid furniture, walls, door
approaches, window margins, stairs, lifts and sloped ceilings constrain the search.
A layout that would cut off a room, the stairs, a lift or an outside door is left
out. Each set fits within one rectangular room part or one polygon. Try an empty
room first. The search does not know about plumbing or power points.

### Place 3D furniture

Open **3D furniture** in the panel. Choose **Originals** for 368 models: 46 kinds
of furniture in 11 categories, each kind in all eight styles. Try searching for `tropical lounger`,
or combine **Outdoor** and **Luxury resort**. **All** includes the existing library
and imported models. **Reset** clears the filters. **Wide** gives the list three to five columns in place of
two, as the window has room, and stays for the next visit; the plan keeps its room beside it. The search stays
at the top while the list goes by. On a phone the search and **Done** come first, so that a row of models shows
at once, and **Filters** opens the shelves, the categories, the styles and the count. See the furnished
[garden suite](examples/original-furniture.yaml) for a working example.

To furnish a whole home in one style, start from the [styled home](examples/styled-home.yaml). It has a living room, kitchen,
bedroom, study and bathroom, and changing one word in it gives the same home in any of the eight styles.

Choose **Lighting** in the furniture browser to see the [20 new light designs](docs/lighting-collection.png)
alongside the existing lamps. Search for `wall sconce`, `vanity light`, `flush ceiling`
or `chandelier`. Place wall lights against a wall and rotate the front into the room.
Sconces start 1,450 mm above the floor and vanity lights start at 1,950 mm.
Chandeliers and flush lights follow the ceiling above their centre.

Every lamp of the library is a light: the fixtures above, and also the floor lamps,
table lamps, woven pendants, `globe_pendant` and `desk_lamp`. Its bulb glows, its shade
of fabric or glass is lit from inside, and it casts light. A lamp that stands on the
floor or on a table casts it from under its bulb. The task lamp on a desk has a bulb
that glows with the others. `ceiling_fan` has no lamp.

Plans with a lamp from the library start with the lights off unless a lamp intensity
is saved. Choose **Day** or **Night** in the editor's **Lighting** panel or
in the live tour. Day shows the saved lighting. Night previews a dark blue sky
with no direct sun and warm, glowing fixtures. Switching views leaves the plan
unchanged. A tour with realistic light keeps the light it was baked with: save
`lighting: {lamps: 1}` to bake it with its lamps on, and add `night: true` to give it
[Day and Night](#day-and-night-in-realistic-light) as well.

In **Walk**, the live preview selects up to four downward lights per floor for performance. The realistic
bake and room renders include all 20 designs as light sources when placed.
Avoid adding a second fitting at the same spot.

Star a card to save it to **Favourites**. **Recent** shows the last 20 distinct models
you placed, newest first. Both lists stay in the browser when local storage is available.
Models of your studio's library stay in these lists. A model imported into one plan only appears in them during the current editor session.
These lists stay out of the plan and client tour.

Cards show width × depth in millimetres. Drag a model onto the active floor in
the plan, 3D cutaway or walkthrough. On touch screens you can also tap a card and then
tap a spot. Aim at the floor in the walkthrough.

The preview turns red where the footprint would cross a wall, overlap solid furniture
or leave the floor. Press **R** or **Rotate 90°** before placing, or **Escape** to cancel.
When using the keyboard, select a card with Enter, then press Enter again to place at
the plan view centre if clear. Use the normal selection tools to move, rotate, delete
or undo. A new placement starts at its original size.

**Configure furniture.** Select an individual 3D model on the plan or in the object
list, then choose **Configure furniture**. This works with built-in and imported models.

- Enter width, depth and height in millimetres. Width follows the front of the piece
  even after rotation. **Lock proportions** scales all three dimensions together.
  Use **−10%**, **+10%** or **Original size** for quick adjustments.
- Keep the centre fixed or anchor the midpoint of the back edge to resize against
  a wall. Enter an extra clockwise angle relative to the current facing.
- Set **Base** to the height of the underside above the floor. Clear it to restore
  automatic placement, including ceiling fixtures and tabletop objects.
- Check the preview and clearance message, then **Apply changes**. Undo restores
  the previous configuration. Other instances and the library asset stay unchanged.

The preview uses simplified colours. Resizing scales the whole mesh, including
legs and panels. For adjustable construction details use **Custom furniture**
or **Edit cabinetry**. A resized model saves its footprint in `at` and can use
`height`, `angle` and `above_floor`. Large changes can trigger a stretch warning
when building the plan.

**Bring your own model.** Click **+ Import** or drop a file anywhere in
the editor. For a `.gltf` with separate assets, select the model, its `.bin` buffers
and PNG, JPEG or WebP textures together. Companion files are matched by filename.
The editor reads local files only. Find the result under **Imported**, check its
dimensions, then place it like any other furniture.

**Your studio's library.** In Studio, a model that you import goes into your studio's own library, and every project can
use it from then on. Choose **+ Import** and pick one or several models, or drop them on the editor. They appear under
**Studio** in the furniture list, each with a picture. Choose one to give it a name and a category, to correct its size, or
to remove it.

| Format | How it gets in |
| --- | --- |
| GLB | As it is |
| glTF | Packed with the `.bin` and picture files it names. Choose them together with the model |
| OBJ, STL and PLY | Read by Studio itself. For an OBJ, choose its `.mtl` file and its pictures together with the model |
| FBX, USD and USDZ | Converted by [Blender](https://www.blender.org/download/), which is free. Studio finds it when it is installed. Choose the pictures together with the model |
| SketchUp, 3ds Max, Collada, `.blend` and others | Export the model as one of the formats above first |

- **Size.** OBJ, STL and PLY files do not say which units they were drawn in. Studio reads them as metres, centimetres or
  millimetres, whichever gives a size that fits into a building, and tells you which. When another unit would fit as well,
  it asks how long the longest side is, for example 600 mm or 6000 mm, and you click the right one. If a model still comes
  out too large or too small, choose it and type its real **Width**. The whole model changes size with it. The project you have open
  follows. Other projects that saved the model before keep the size they have, until you update them on the Library screen.
- **Heavy models.** A converted model with more than 200,000 triangles is made lighter on the way in, and Studio says so.
  Pictures larger than 2048 pixels are made smaller.
- **What an OBJ, STL or PLY keeps.** An OBJ keeps its colours, pictures, holes, shine and metal. An STL has no colours, so it comes
  in light grey. A PLY keeps its picture coordinates, but a scan with many colours gets one, their average. The pictures of an
  OBJ can be PNG, JPEG, WebP, TGA or BMP.
- **A model and the files it names** can be 32 MB together. The team server's Docker image has no Blender, so there the
  library takes GLB, glTF, OBJ, STL and PLY.
- The models are kept in `Documents/DraftTour/library`, beside your projects: the files as `.glb` in `models`, their
  pictures in `pictures`, and the list in `library.json`. Copy that folder to back the library up or to give it to a colleague.
  On a team server it is `data/library`, and everybody who signs in shares it.
- A plan names such a model `models/<name>.glb`. When you save, the project gets its own copy of the file in its `models`
  folder. So a project still opens and builds on a computer that has no library, and it keeps its model when you remove
  or change the one in the library.
- The list shows the library without loading it. A model is fetched when you choose it, so a large library does not slow
  the editor down.
- A model that you import into the editor when it runs without Studio is kept inside that one plan, as described below.
  There the editor reads GLB and glTF.

**The Library screen.** Choose **Library** at the top of Studio's start page to see every model of your studio in one
place, each with its picture, its size, its weight and the projects that use it. Search by name, tag or supplier, show one
group, or put the newest, the heaviest or the most used first.

- **Add many at once.** Choose **Add models** or **Add a folder**, or drop files or a folder on the page. Each model is
  sent with the files it names: a glTF with its `.bin` and pictures, an OBJ with its `.mtl` and the pictures in it, an FBX
  or USD with the other files of its own folder and the folders inside it. So keep each such model in a folder of its
  own. Studio says which files it could not take and why, and **Stop** ends a long run after the model that is being added.
- **What you know about a model.** Choose one to change its name, group and width, and to note its tags, its supplier, the
  price for one with its currency, and a licence or any other note. These notes are for your studio. They are kept in
  `library.json` and do not change a plan or its cost estimate.
- **Replace the file** puts another file in a model's place, for a better version from the supplier. Its name and notes
  stay, and plans go on naming it.
- **Used in** lists the projects that place the model. After you changed its size or replaced its file, a project that
  saved it before *has an earlier version*, and **Update its copy** gives that project the library's version. Its plan is
  not changed, and the copy it had is not kept. Reload the project if it is open.
- **Remove** asks twice. Projects that use the model keep their copy.

**Collections.** Below your own models, the Library screen lists collections: sets of models that are offered in
[drafttour-assets](https://github.com/drafttour/drafttour-assets), each with its picture, its size and its licence.

- **Download** takes a whole collection once. It is kept on this computer, for every project, in the place the screen names.
- **In a project,** open **3D furniture** and choose **Collections**. A model is placed like any other.
- **Nothing is copied into the project.** The plan only names the model, as `collection/id`, for example
  `garden-kit/pouf`. A hundred projects that use a collection share one copy of it. Tours and built files carry the
  models they show, as always, so a tour still works by itself.
- **On another computer,** opening the project downloads the models its plan names, and nothing more. The Library
  screen there offers the rest. Without a connection, plain boxes stand in and the plan's warnings say so.
- **Lamps give light, and corner sofas show their shape**, when the list of the collection says so: `lampWatts`, `lampAt` (how far
  above its foot the light of a standing lamp leaves, in mm; without it, 60% of its height) and `long` (`left` or `right`), as in `drafttour/library/models.json`.
- **Visitors walk under a parasol, a pergola or a tree and around its posts or trunk**, when the list says where they are: `posts: [[x, z, radius], ...]`, in mm
  from the middle of the piece, with its front on the side of the larger `z`. `walk_through: true` on the item lets them through.
- **Remove** takes a collection off this computer. It asks twice, because a project that uses it then needs a connection.
- **A model that was downloaded stays the file it was.** Each collection lists the checksum of every file. A file that
  does not match is refused, and so is a list that describes another file under a name this computer already has.

Use static glTF 2.0 triangle meshes in metres, up to 24 MiB per selection and
200,000 triangles per model. Keep below 20,000 triangles for mobile tours.
Export without Draco, Meshopt, skins or sparse accessors. Animation is ignored.
The editor centres the model, sets its base on the floor and reduces textures to
768 pixels on the longest edge. The plan uses a rectangular symbol.

Outside the studio library, each placed model is embedded once in the draft under `custom_models`, even when
used across floors. Rebuilding the editor or tour from the draft needs no companion
files. Unplaced imports stay in the current session only. Removing the last instance
omits that model from the next export. Shared tours include the placed geometry and
textures, so check that you have permission to distribute them.

Small things such as a vase or a lamp land on top of the furniture you drop them on, up to 1600 mm high, and come down
again when you drag them off it. Fans and pendants go up to the ceiling. Pictures and mirrors get their usual height, so place
them against a wall.

**Kitchen & bathroom cabinetry** creates a whole run as one object. Start with a kitchen or bathroom vanity,
choose each base and what hangs above it, and use the arrows to move units with their matching wall fittings.
Give each unit its own width, and its number of doors or drawers, or leave that empty to follow the width.
The front view updates as you work. Add up to 12 units. Tall units leave no room for a wall cabinet.
The vanity uses the library sink and an arched mirror.

**Wall units start at** sets how high the upper row starts above the floor, 1500 mm when you leave it empty. Tick **Set it for each unit** for one
that starts higher or lower, such as the hood. The tops stay in one line, so the wall cabinets get taller or shorter.

**Top of the cabinets** is one line for all wall and tall cabinets, and **Up to the ceiling** closes the gap above them.
**Fridge + cupboards** builds the fridge in up to that line. The hobs, the black fridges, glass doors, open shelves and the slim
hood are in the same two lists. The colours belong to this run only.

Choose an L or a U under **Shape**, then fill in each side in its own tab. Give a side an overhang to let it stand free, as a bar with stools,
and a depth of its own when it is slimmer. Choose **Island** for one that stands free, with a closed back or with cabinets on both sides,
an overhang for stools and closed ends. **Fronts**, **Plinth height** and **Lights under wall cabinets** finish the whole kitchen, and the lists under the colours make its parts of wood or stone.

Set the total width and depth in mm. Width scales all units together. **Standard widths** gives every unit its library width again. Select **Add to plan**, then drag and rotate the run to face the room. Check clearance
around doors, windows and sloped ceilings in Walk. Select the run and choose **Edit cabinetry** to revise it.
Changing the preset resets the draft. Cancel leaves the plan untouched.

Runs use the existing `model` and `above` lists and count as one item in the estimate, unless you price by cabinet. Existing rows with
custom models, base gaps or independently positioned upper units can still be moved as a group. Edit those
lists in YAML to preserve their spacing.

The editor includes the whole library for offline use. YAML stores placements and model
names. Generated tours embed only the models the plan uses.

### Swap a piece for another

Select a piece of furniture and choose **Swap for another…**, also in the menu of a right-click. The library opens with the
models most like it first. Tap one and it stands in the plan in place of the old one, so you can compare them where they will be,
on the plan or in 3D. **Done** keeps what you see, Escape puts the old piece back, and everything you tried is one step for Undo.

- The new piece looks the way the old one did. It keeps its back or its side to the wall the old one stood against, and what
  stood on the old one, such as a lamp on a nightstand, stands on the new one.
- It comes in its own size. **Keep the old size** makes it as wide, deep and high as the piece it replaces.
- **Also the others like it on this floor** swaps every dining chair at once. Or select several pieces of one kind first.
- A model that would stand in a wall or go through the ceiling is not put there, and the panel says why. One that touches other
  furniture is, with a note.

Fitted kitchens and wardrobes have their own editor and are not swapped. An [interior style](#apply-an-interior-style) changes
colours and materials everywhere and leaves the models as they are.

### Design custom furniture

Try the [sample furniture studio](examples/parametric-furniture.yaml) or open your own plan.
Open **Custom furniture** below **3D furniture**. Start with cube storage, a bookcase,
a media console, a wardrobe, a dining table or a coffee table. Changing the preset replaces the
settings in the dialog. Change the finish and dimensions in millimetres and check the
preview. **Add to plan** places one editable item. Drag it to move it, rotate it, or select
**Edit custom furniture** to change it again. Cancel discards the draft. Undo and redo
apply to the whole piece.

Storage has 1–8 rows and columns. Doors fill compartments from left to right, starting
at the bottom. Each drawer pair takes one more compartment. Set the foot height to zero
for a flush base. Tables have four square legs. The inset is measured from the outside
edge of the top to the outside face of each leg. Add chairs separately.

A wardrobe is as wide, deep and high as you write, from 300 to 4000 wide. It has 1 to 8 doors side by side, each
250 to 750 wide, with long handles where two doors meet, and stands on a plinth. Set the plinth to zero for doors
down to the floor.

**TV cabinet with round ends** is a low cabinet whose two front corners are round, with plain fronts and a stone top that
follows the curve. It is 600 to 6000 wide and 200 to 1200 high. Lift it off the floor to hang it on the wall, and it can have
a strip of light underneath. A thin band of brass or black stands between the fronts and the top, or none. The drawing shows
its real outline. The [example](examples/round-cabinet.yaml) has one under a television and one on the floor.
Its fronts and its top can be of wood or stone: `finish` and `top_finish` in `parametric`, such as `finish: walnut_veneer, top_finish: white_marble`.
They take the same [materials as a kitchen](#realistic-furniture), and the grain runs around both ends. In the editor, choose them here or in **TV wall**.

The footprint in `at` supplies width and depth. For a piece facing left or right these
axes swap. Save or export YAML to keep the settings. Here are four examples under `items`.

```yaml
items:
  - type: cabinet
    at: [200, 200, 1800, 620]
    height: 650
    material: oakD
    parametric: {panel: 22, rows: 2, columns: 4, doors: 2, drawers: 2, feet: 120}
  - type: table
    at: [2000, 1500, 3800, 2400]
    height: 750
    material: oak
    parametric: {panel: 36, leg: 65, inset: 80}
  - type: cupboard                # a wardrobe: columns is its number of doors, feet the height of its plinth
    at: [4200, 200, 5550, 800]
    height: 2200
    material: oak
    parametric: {panel: 18, columns: 3, feet: 70}
  - type: cabinet                 # round ends: a cabinet that names its fronts
    at: [1000, 150, 5000, 600]
    height: 420
    above_floor: 180              # light needs 40 or more
    parametric: {fronts: 6, radius: 180, top: 40, light: true}      # and color, top_color, finish, top_finish, strip: brass, black or none
```

Choose `oak`, `oakD`, `white` or `char`, and give the piece `colors` or `finishes` of its own if you like. A cabinet with round ends has colours instead. The same geometry is generated for the editor,
tour, lighting bake and still renderer. No model file is required. These are visual
layouts with fixed fronts. Check actual construction, room clearances and sloped
ceilings separately.

### Make a TV wall

**TV wall**, under **Furnish** in the panel, makes a whole television wall in one go: paint, a reeded panel with a round corner on each
side, a cabinet with round ends, the television, wall lights, and a vase and a bowl. Choose the room and the wall, then set the widths,
the size of the television, the colours and which pieces you want. The picture shows the wall as you look at it. It goes on any
straight wall with 2400 mm or more free of doors and windows. In a room of one rectangle it can add an LED ceiling with spots over the wall.
Lights that Studio placed by itself in that room make way for them, and lights you placed stay.

To use a television wall again, open **TV wall** on it and choose **Copy this TV wall**. Then open **TV wall** in another room or another
project, choose the wall, and choose **Use the copied TV wall**. It is put in the middle of that wall, and made smaller when the wall is shorter.
The LED ceiling is not copied: tick **Hidden light in the ceiling** to have one there.

Open **TV wall** again on the same wall to resize it or change its colours. Every piece is an ordinary one, so you can also select
it and change it on its own. One Undo takes the whole wall away. The [example](examples/tv-wall.yaml) shows what it writes.

### Price furniture and estimate project costs

Open **Project estimate** in the editor. Enter prices in your project currency.
Repeated models share one unit price across floors, including imported and
auto-placed models. A plan symbol without a model uses its type. A grouped run of
units counts as one placement under its type. Suggested items are included.

Check **Price kitchens and fitted furniture by cabinet** to give every cabinet a
price of its own instead. Cabinets of the same make and size share one price, and
worktops and splashbacks are priced by the metre. The price of a whole kitchen is
kept for when you switch back. In the plan this is `cabinets: true` under `pricing`,
with keys such as `unit:base_unit 600` and `unit:worktop 600 deep`. A cabinet that
gets another size needs a new price.

- Leave unknown prices blank. The total is marked partial until every placement
  has a price. Enter zero for existing items with no purchase cost.
- Open **Price other library models** to set prices before placing furniture.
  The library displays those prices, and only placed items enter the total.
- Enter delivery, installation and other allowances as fixed amounts. Tax and
  contingency are each calculated on the furniture subtotal plus those charges,
  rounded separately to two decimals. Changing currency relabels the amounts.
- Check **Furniture by room** or **Download CSV** for the floor and room of
  each placement. The item's centre determines its room. The CSV uses the
  current form, including edits you have yet to apply.
- Choose **Apply prices**, then save in Studio or export YAML. Undo restores
  the previous price book. The panel updates when you add or remove furniture.

[Sample pricing](examples/furniture-pricing.yaml) contains illustrative amounts
for the starter project. Copy its top-level `pricing` section into a plan to try
it. Keys such as `model:armchair` and `type:sofa` distinguish a particular model
from a generic plan symbol. Values use up to two decimal places.

Pricing stays in the editable project and exported YAML. Ordinary tours omit it.
To include a breakdown in the client packet's Furniture tab, check **Include
used prices and estimate in client packets** and apply the change before
generating the packet. The budget and unused prices stay out of the packet.

### Apply an interior style

Open **Materials & styles → Interior styles** in the editor. Choose Japandi,
Nordic, Coastal, Mediterranean, Mid-century, Industrial, Art Deco or Minimal.
The illustrated cards show the palette and floor finish. Tap one to see it in
your 3D cutaway or walkthrough. Undo restores all the previous settings in one step.

- **Surfaces** replaces floor, wall and ceiling finishes on this floor or all
  floors. Choose **Keep existing** to preserve tiles and uploaded textures.
- **Furniture & wood** recolours shared materials such as wood, doors,
  upholstery and rugs across all floors. It keeps furniture in place. Imported
  models with fixed textures may retain their original colours.
- **Lighting** sets warmth, shadow softness and lamp intensity throughout the
  project. It keeps the sun direction, sunlight intensity, sky and exposure.

Turn off either checkbox to preserve those settings. Continue editing individual
finishes or lighting after applying a style. Drafts store ordinary `finishes`,
`palette` and `lighting` values, so downloaded tours work offline.

### Set the view outside and floor shadows

Open **Lighting → Environment & floor shadows** in the editor. In **Walk**, look through a window.
Choose **Coastal daylight** or **Hills at dusk** for a generated HDR landscape. Choose **Original sky**
to restore the usual sky and studio reflections. The landscape shows through windows and in metal, glass and
water. It does not colour the light in the rooms, so white walls stay white. Rotate the horizon and adjust
background brightness and reflected light independently. The sun control still determines the direction of cast shadows.

For a view of a real site, choose **Choose panorama** and supply a full 360° × 180° equirectangular
image up to 16 MB. Radiance RGBE `.hdr` files need standard `-Y +X` orientation and a width up to
4096 pixels. JPEG, PNG and WebP photos are stored as JPEG up to 4096 × 2048. A photo gives a
lower dynamic range than HDR. Panoramas stay at a distance as you move. The image travels in the
plan and every exported tour, so use one you can share.

**Contact shadows** darken the floor close to wall and furniture footprints. **Ambient occlusion**
adds a broader fade. These estimates use a floor mask and can shade the space between furniture
legs. Baked tours retain their own shadows. Both sliders start at zero in existing plans.

### Sunlight at the site

Under **Lighting → Sun by location**, enter latitude, longitude, local date and time. North and east
are positive. Use the UTC offset for that date, including daylight saving where applicable. **Use Malé,
Maldives** fills the location and UTC+5. Set north in the sales plan first, measured clockwise from the
top of the plan. **Apply sun direction** saves only the calculated `sun` vector. Reapply it after changing
north or the time. Coordinates and dates stay in the editor fields and are excluded from exports.

The [NOAA solar equations](https://gml.noaa.gov/grad/solcalc/solareqns.PDF) estimate the geometric
solar azimuth and elevation. Below the horizon, the previous direction stays in place. Use Night preview
for an evening view. The sky panorama keeps its own rotation. Rebuild calculated light after moving the sun.

### Atmosphere and outdoor motion

In **Lighting → Interior details**, choose **Apply warm interior** and switch to Walk.
The three settings are optional and shared across floors. **Reset interior details** leaves the camera, sky and sun alone.

- **Light bounce** (`environment.bounce`, 0–1) estimates reflected light from windows and downward lamps using the floor and wall colours. Up to three local lights follow the active floor, sun and day/night setting. They do not trace shadows and can spill through partitions.
- **Curtains & upholstery** (`textile`, `linen` or `velvet`) adds a fine weave and soft highlights to curtains and fabric or linen parts. Sheers keep their transparency. Custom finishes retain their own textures.
- **Window trim** (`casing`, `simple` or `classic`) adds interior casings and sills to straight rectangular exterior windows. Classic adds a stepped edge and apron. Check clearance near corners and neighbouring windows.

These are live 3D effects. Tours with baked lighting keep their calculated surfaces and light. Drawings and schedules are unchanged.

In **Lighting → Atmosphere & motion**, choose **Tropical afternoon** or adjust each slider.
The preset leaves the sun direction unchanged. In Walk, sun shafts approximate scattered light using
layers projected through plain exterior windows. They stop at the floor or a rectangular wall and fade
over distance. They do not trace curtains, furniture or every angled obstruction. Haze fades distant
geometry toward the sky colour. Night preview hides shafts.

In **Outside**, choose **Plant**, select a tree or palm and check **Surround with shrubs** before
placing it. The editor switches to realistic planting and adds up to five editable shrubs where space
allows. Undo removes the group together. Check paths and entrances after planting.
Breeze moves foliage and water motion keeps ripples moving on pools and the sea. Reduced motion
suppresses animation. Fast mode avoids additional idle frames. These effects apply to interactive views.

```yaml
environment: {rays: 0.48, haze: 0.32, breeze: 0.32, ripples: 0.55}
```

### Walkthrough camera and glass

In **Lighting → Walkthrough camera & glass**, choose **Apply cinematic settings**, then open **Walk**.
The preset selects a 55° vertical field of view, AgX tone mapping, adaptive exposure, room reflections
and clear refractive glass. **Reset camera & glass** keeps the panorama and floor shading.

- Choose a lens from Detail to Wide. Portrait screens get a wider view. ACES, AgX and Neutral
  change how highlights and colours appear. Exposure adapts to the estimated daylight from nearby
  windows as you turn. The estimate does not account for objects blocking the light.
- Live reflections use a small picture of the room in six directions, refreshed as you change rooms
  or the lighting. Mirrors use a separate reflected camera. Polished
  finishes in baked tours keep their existing room reflections.
- Clear, smoked and frosted glass apply to ordinary clear panes, including glazed doors. Explicit
  window finishes keep their own appearance. Clear glass only reflects. Smoked and
  frosted glass also bend what is behind them, which draws the scene twice, so panes behind
  other panes may be missing and a phone is slower. Fast mode and VR skip the extra room capture and refraction.

In `plan.yaml` these choices share the project's `environment` settings. Glass thickness is in mm.
Existing plans retain their original settings.

```yaml
environment: {fov: 55, tone: agx, auto_exposure: true, reflections: true, glass: clear, ior: 1.5, thickness: 10}
```

### Edit surface materials

Open **Materials & styles** in the panel. Choose **Floor**, **Walls** or **Ceiling** and tap
a swatch, or drag a swatch onto a surface in the 3D cutaway or walkthrough. Choosing
**Ceiling** opens the walkthrough. Drag the view down to look up.

After choosing a finish, expand **Surface properties** to adjust roughness and metalness.
For polished stone start around 20% roughness and 0% metalness. For brushed steel try 40% and 100%.
Add an OpenGL tangent-space normal map for surface detail and a grayscale roughness map for varying
gloss. Use the same aspect ratio as the colour texture. White uses the full roughness setting and
black gives a smooth surface. Normal strength ranges from 0 to 200%. **Reset surface properties**
keeps the base finish. These settings affect the interactive editor and tours. Offline Blender
lighting and still renders keep their existing material settings.

```yaml
environment: {preset: coast, rotation: 45, intensity: 0.8, brightness: 1, contact: 0.7, occlusion: 0.45}
finishes:
  floor: {kind: marble, color: "#eeeae3", scale: 1.5, rotation: 0, roughness: 0.2, metalness: 0}
```

Each choice covers that surface type across the current level. A floor finish also covers
tiled rooms. For the floor of one room, choose the room under **Where**, or select it under
**Rooms** and press **Choose a finish for this floor**. While a room is chosen there, a swatch
dropped on the 3D model goes to the room it lands on. A room with a floor of its own keeps it
when the rest of the level gets another finish or an interior style; **Restore original** gives
it the floor of the rest again. In `plan.yaml` it is the `floor` of the room:

```yaml
rooms:
  - {name: Kitchen, rects: [[150, 150, 3000, 4000]], floor: {kind: marble, color: "#eeeae3", scale: 1.5, rotation: 0}}
```

`kind` is `wood`, `tile`, `marble`, `carpet`, `concrete` or `paint`. `scale` is the width of one repeat
in metres and `rotation` is in degrees: left out, they are 1 and 0. The tour, the room images, the 3D
export, the sales plan and the room schedule all show it.

 **Restore original** brings the original finishes and room tiles back.
Use the colour picker for paint or tint, and adjust pattern repeat size in metres and
rotation in degrees. Undo and redo include material changes.

**Finishes from photos.** Twelve more kinds come from photographs, so they show real grain, chips and weave, and two are drawn to match them:

| `kind` | What it is |
|---|---|
| `herringbone`, `oak_planks`, `walnut_veneer` | Oak parquet, oak boards, a sheet of walnut |
| `white_marble`, `green_marble`, `terrazzo` | Polished stone |
| `limewash` | Brushed plaster |
| `zellige` | Small glazed tiles with a handmade look, for kitchens and bathrooms |
| `coral_stone` | Rough coral stone in lime, as in old houses on the Maldives |
| `woven_linen`, `boucle`, `saddle_leather`, `wicker`, `loop_rug` | Linen, bouclé, leather, rattan, thick wool |

They work on floors, walls, ceilings and as wall finishes (below), in the tour, the room images and the 3D export. Most of them also go on [furniture](#realistic-furniture). They take any colour: the photo
only says how each spot differs from it. A tour carries only the photos it shows. The photos are CC0, from
[Poly Haven](https://polyhaven.com) and [3D Textures](https://3dtextures.me). `drafttour/viewer/photos/photos.json` names each one and who made it.

**Zellige** tiles are 100 mm wide with narrow joints. Each one has a tone of its own, chipped edges and a slight slant, so light catches some and
not others. Give them the colour of any glaze. `scale: 0.5` makes them 50 mm wide. For a wall behind a sink or a bath, use a
[wall finish](#finish-one-room-one-wall-or-part-of-a-wall) with two heights. See the [zellige kitchen](examples/zellige.yaml).

**Tiles in two colours.** Six patterns take a `color` and a `second` one:

| `kind` | What it is | One repeat |
|---|---|---|
| `checkerboard` | Two tiles by two, dark and light by turns | 0.6 m |
| `petal_tiles`, `star_tiles`, `triangle_tiles` | Cement tiles, one to a repeat | 0.2 m |
| `scallop_tiles` | Round tiles that overlap like the scales of a fish | 0.24 m |
| `hexagon_tiles` | Small six-sided tiles, every third one in the second colour | 0.6 m |

```yaml
rooms:
  - {name: Cafe, rects: [[150, 150, 5600, 4000]], floor: {kind: checkerboard, color: "#ece7dc", second: "#2b2a28", rotation: 45}}
wall_finishes:
  - {room: Cafe, kind: scallop_tiles, color: "#e9e2d3", second: "#b4644a", from: 900, to: 2400}
```

They work where the finishes from photos do, but not on furniture, worktops or the outside of the building. In Studio, choose one under **Materials & styles** or
**Wall finishes**, and then its **Second colour**. `scale` makes the tiles larger or smaller. All six are drawn for DraftTour by `tools/tilings.py`.
See the [tiled café](examples/tiled-cafe.yaml).

**Coral stone** is a wall of broken lumps about 100 mm wide, laid in courses on beds of lime, with dark gaps between neighbours. With
[realistic light](#day-and-night-in-realistic-light) the stones are lit from the side of the window or the lamp, end in lime beside openings and at corners, and on a
computer they also hide each other as you walk past. It adds about 0.7 MB to a tour. Use it
inside as a [wall finish](#finish-one-room-one-wall-or-part-of-a-wall), or on the whole house with `outside: {walls: {kind: coral_stone, color: "#e9e2d3"}}`.
See the [coral house](examples/coral-house.yaml).

The **Material library** includes 41 swatches. Search by name or type, such as
wood, paint or tile. **Used in this project** lists finishes from every level.
Select a swatch to copy that finish onto the current target. After adjusting
the tint, repeat width or rotation, choose **Save a copy** and give it a name.

**Upload or drop textures** accepts up to 20 PNG, JPEG or WebP files at once,
up to 16 MB each. Drop them into the Materials panel, onto a surface button or
onto the 3D model while the panel is open. A single file applies immediately.
A batch goes into **Saved materials** for you to choose from. Use a seamless
image for the best result. The editor converts it to a JPEG with a maximum
long edge of 1024 pixels, keeps its proportions and fills transparency with
white. Repeat width is the real-world width of one copy before rotation.

**Saved materials** uses local browser storage. The collection is shared by
projects opened at the same site in that browser profile. Opening an HTML
file directly can limit storage. If storage is unavailable or full, new
samples last only in the current tab. Use **Edit** under a saved swatch to
rename or remove it. Removing a swatch leaves applied finishes intact.

Export the plan to keep its applied finishes independently of the library.
The YAML and tour include applied texture images, so anyone with the files
can access them. Unused library samples stay in your browser.

### Add skirting

Skirting is the board along the foot of the walls. A plan has none until you ask for it. In Studio, open **Materials & styles**
and then **Skirting**: choose a style, height, thickness and colour for the whole home, or for one room that differs. In `plan.yaml`:

```yaml
skirting: {height: 120, style: classic, color: "#f4f2ee"}      # the whole home. true gives the usual one
rooms:
  - {name: Bathroom, rects: [[150, 150, 2400, 3000]], skirting: false}               # none in this room
  - {name: Study, rects: [[2550, 150, 5600, 3000]], skirting: {color: "#3b3f3e"}}    # as the rest, in another colour
```

- `style` is `plain`, `bevelled`, `rounded` or `classic`. `height` is 40 to 400 mm, 100 unless you say otherwise. `depth` is how far it
  stands out from the wall, 6 to 40 mm, 15 unless you say otherwise.
- `skirting` in a room is `false` for none, `true` for the usual one, or only the settings that differ from the rest of the home.
- It follows curved and angled walls and raised floors. It stops at doors, at openings and glass that come down to the floor, and at kitchens,
  showers, bathtubs and cupboards made to measure. Other furniture stands in front of it.
- A finish of tiles, wood, stone, plaster or panels that starts at the floor takes its place. Paint, wallpaper and cloth do not.
- Balconies, terraces and partitions have none.

The room schedule gives the total, and its `.csv` the metres of each room, without anything to spare for cutting. A tour with calculated light
needs its light calculated again after skirting is added or changed.

### Finish one room, one wall or part of a wall

A finish from **Materials & styles** covers every wall of a level. For one room, one wall or a stretch of a wall,
list it under `wall_finishes` in `plan.yaml`:

```yaml
wall_finishes:
  - {room: Bedroom, kind: wallpaper, pattern: leaves, color: "#b9c4b0"}             # every wall of the room
  - {room: Bedroom, kind: panels, to: 1000}                                         # panelling up to 1 m: the wallpaper shows above it
  - {room: Lounge, line: [5200, 150, 5200, 5050], kind: slats, color: "#a97f52"}    # one wall, from end to end
  - {room: Lounge, line: [2200, 150, 3800, 150], color: "#2f3b3a", from: 300, to: 2500, glow: true}   # part of a wall, between two heights
```

- `room` is the room that sees the finish. `line` is a stretch of one of its walls: the two ends, on the face of the wall
  or within 60 mm of it. Without a line the finish covers every wall of the room.
- `kind` is one of the finishes from photos above, or `paint`, `wallpaper`, `tile`, `wood`, `marble`, `concrete`, `slats` (battens with a gap between them),
  `fluted` (a reeded panel) or `panels` (framed panelling). Left out, it is paint. Slats stand 29 mm off the wall, a reeded panel 16
  and panelling 24. A picture, a mirror or a wall light on that wall is drawn in front of it by itself, in Studio and in the tour. In the plan
  it stays on the wall, so it follows when the finish changes.
- `from` and `to` are heights in millimetres above the floor. Left out, the finish runs from the floor to the ceiling.
- `color` tints it. `scale` is the width of one repeat of a pattern in metres and `rotation` turns it, as for the finish of a level.
- Wallpaper takes a `pattern`: `stripes`, `lattice`, `grasscloth` or `leaves`. For a paper of your own, give `image` an
  embedded JPEG in its place, as the Materials panel writes one for a level.
- Tiles are square. `pattern: handmade` makes them tall and narrow, about 60 by 250 mm, with a glaze that differs a little from tile to tile.
  For small square ones that look handmade, choose the kind `zellige`.
- `glow: true` makes the finish a board that stands 45 mm off the wall, with a strip of light behind its two ends.
  It needs a line. The light on the wall beside it shows in a tour with baked light.
- `corners` makes corners round: `top_left`, `top_right`, `bottom_left`, `bottom_right`, one or a list, as you look at the wall from the
  room. `radius` is their radius in mm, 200 unless you say otherwise. A board that is too small takes as much as fits, so a large radius with both
  corners at the top makes an arch. `edge: brass`, `black` or `steel` puts a thin strip of metal along the curves and the free sides.
  Both make the finish a board 30 mm thick, and what is on the wall behind it shows at its round corners. They need a line.
  `panels` cannot have round corners. See the [rounded wall panels](examples/rounded-panels.yaml).
- A wall that stands free in its room has two faces in that room. Add `face: up`, `down`, `left` or `right` to say
  which way the finished face looks.

Doors and windows stay free: a finish goes around them, over a door and under and over a window. Where two finishes
cover the same place, the later one in the list shows. A line that is on no wall of its room leaves a note under
**What is assumed** and draws nothing.

The floor plan marks each finish with a line just inside the wall and `WF1`, `WF2` and so on, on the layer
`A-WALL-FINISH`. `<name>-wall-finishes.pdf`, `.png` and `.csv` list every mark with its room, finish, colour, heights and
area without doors and windows. See the [feature walls](examples/wall-finishes.yaml).

In the editor, choose **Wall finishes** beside **Services**:

- **One wall** puts a finish on the wall you tap from inside its room, from end to end. Drag an end along the wall, or the
  whole of it, to cover part of the wall. **Whole wall** takes it back to both ends.
- **Whole room** finishes every wall of the room you tap.
- The panel sets the finish, its pattern and colour, the two heights, the round corners, the edge and the light behind its ends. A new finish starts as
  the kind you chose last. **Show on top** moves a finish to the end of the list, where it covers the others.
- Each finish is a band beside its wall, in its own colour and with its mark. The finishes of one room stand in their
  order, the later ones further into the room. **3D model** and **Walk** show them as the tour will.
- A finish goes with its wall when the wall is moved, and with its room when the room is renamed or removed. One that is
  on no wall any more is drawn in red, and is left out of the tour until you move or delete it.

The editor draws a wall at an angle half its thickness longer than the build does, so a finish on one ends that much later there.

### Lay out electrical, plumbing, lighting and air services

Choose **Services** beside **Dimensions** in the editor. Select a floor, then show all systems
together or filter to one. Tap a tool and then the plan. For a route, tap both endpoints.
Tap opposite corners for a light panel or an LED ceiling. Track and cove runs follow the nearest horizontal
or vertical axis. Escape or **Cancel placement** discards a pending line.

- **Electrical** includes outlets, switches, distribution boards, data points and cable routes.
- **Plumbing** includes water points, drains, valves, hot and cold supplies and waste routes.
- **Lighting** shows the current ceiling lights. Add downlights, pendants, tracks, coves,
  panels, [LED ceilings and floating lights](#ceilings-with-hidden-light). Select a pendant to change its length, height or orientation.
- **Mechanical** has AC units and air ducts.
- **Structure** has beams under the ceiling.

Air ducts, pipes and cable trays are for a ceiling without tiles, where the services stay in
view. Each is in the group of its trade and shows in Walk and exported tours, hung from the
ceiling on rods. Tap both ends. A run follows the nearest horizontal or vertical axis.
Select one to set its width and how far its top hangs below the ceiling. A duct is round
until you give it a depth. An AC unit sits in the ceiling until you give it a drop, which
shows the whole unit hanging. A beam is as deep as it is wide until you give it a depth.
A track sits on the ceiling until you give it a drop, which hangs it on wires. Its small spots are on one side of
its lights; **Spots on the other side of their lights**, or `flipped: true`, changes the side. A downlight is set into
the ceiling until you give its can a height, which puts it on the ceiling.

Drag a symbol or a line endpoint, or enter coordinates in mm. Select an electrical or plumbing
element to add a circuit name or note, and the height of a point above the floor, which puts it on the [drawing of its kitchen wall](#realistic-furniture). Routes are independent straight segments. Repeat an
endpoint to draw a bend. Moving a point does not move connected lines.

**Switches and their lights.** Place a switch, then choose **Choose its lights** and tap every light it works. Tap one again to
take it off, then **Done** or Escape. The switch and its lights get the same letter, and a dashed line runs from the switch from
light to light. A switch with two or more buttons (**Side by side**) has a choice for each. For two switches that work the
same lights, as at both ends of a corridor, choose the same name for the second one. Lights of the ceiling and wall lights can be
linked. Lamps from the library cannot, and neither can the lights of a vanity. Under the tools stands how many lights still have
no switch, and the build warns about them too. In the plan a switch has `lights`, one name for each button, and a light has `switch`:

```yaml
services:
  - {type: switch, at: [1700, 4350], height: 1100, count: 2, lights: [a, b]}
  - {type: switch, at: [4950, 3000], height: 1100, lights: [a]}   # the same lights from the other door
fittings:
  - {type: downlight, at: [1400, 1300], switch: a}
items:
  - {type: wall_light, at: [150, 1500, 260, 1560], face: right, switch: b}
```

A name has one to three letters or digits and starts with a letter. A switch works the lights of its name on its own floor. A switch
whose lights are all on another floor, as at the top of the stairs, is not marked as a mistake, but no line is drawn between floors. The lines
show which switch works what, not where the cable runs. See the [example](examples/switches.yaml).

**Download layout SVG** exports the visible systems on this floor with a key, counts and
plan lengths. The DXF build includes separate layers **E-POWER**, **P-PIPE**, **E-LIGHT**, **E-SWITCH** (which switch works which lights),
**M-HVAC** and **S-BEAM**. Turn them on in CAD. They start hidden to keep the architectural sheet clear.
Ducts, pipes, trays and beams are drawn at their width. Electrical and plumbing points and routes are
schematic annotations. The editor does not size circuits, pipes or ducts, calculate vertical
runs or verify code compliance.

Electrical and plumbing points and routes leave automatic lights alone. Editing a light, or
adding an AC unit, duct, pipe or tray, saves the current set as explicit `fittings`, which
appear in Walk and exported tours. Only explicit fittings go into the DXF. Rebuild baked
lighting after changing fixtures. Remove the `fittings` key from the floor in YAML to
regenerate automatic lighting on the next build.

#### Ceiling lights that are placed for you

A floor without `fittings` gets downlights, spaced to the size of each room. A lamp from the library that hangs from the
ceiling, such as a chandelier, takes the place of the downlights within 500 mm of it. Choose something else for the whole
building in **Lighting**, under **Ceiling lights**, or in the plan:

```yaml
lighting: {ceiling: tracks}
```

- `downlights` is what a plan has when it says nothing.
- `tracks` puts tracks in rooms larger than 9 m² and downlights in smaller ones.
- `cove` puts a strip of light at the ceiling along the straight walls. A room with a sloped ceiling keeps downlights.
- `none` places no lights.

Rooms that are open to the floor above have pendants on long cords, except with `none`. Floors with `fittings` of their own keep them.
**Beams.** A lamp spreads its light evenly unless it has a beam. `narrow` (24°), `medium` (40°) and `wide` (60°) throw a cone, with
the arcs on a wall that downlights make and pools of light on the floor. In Studio, choose **Beam of downlights and tracks** under
**Lighting** for the whole plan. A single downlight, track or wall light can have a beam of its own: select it and choose **Beam**.

```yaml
lighting: {beam: medium}
fittings:
  - {type: downlight, at: [1400, 600], beam: narrow}      # aimed at a picture
  - {type: track, line: [500, 2100, 3000, 2100], beam: even}      # as without a beam, whatever the plan says
```

**Light patterns.** A downlight, track, pendant or wall light can also have one of the patterns that come with DraftTour. In Studio, select
it and choose **Light pattern**. In a plan, give its name as `light_file`:

```yaml
fittings:
  - {type: downlight, at: [1400, 600], light_file: scallop}
  - {type: downlight, at: [900, 2000], light_file: wall washer, light_turn: 180}      # to the wall on the left
```

| Pattern | What it does |
|---|---|
| `narrow spot` | A tight pool of light, for a picture or a vase |
| `soft spot` | A wider pool that fades out |
| `scallop` | A bright middle with a ring around it: clear arcs on a wall close by |
| `even floor` | Lights the floor evenly to the edge of a wide circle |
| `wall washer` | Leans to one side and lights a wall evenly from top to bottom. Put it about 900 mm from the wall and turn it there with `light_turn` |
| `up and down` | A beam each way, for a wall light or a pendant |

Each is as bright as an ordinary lamp. They are our own, so a plan with them can be published freely.

**Light files.** Makers of lamps measure how the light of each lamp spreads and give it away as a file: IES (`.ies`, LM-63) or
EULUMDAT (`.ldt`). The same lamps can have the light of such a file, with its scallops on the wall, its
dark edge or its lean to one side. In Studio, select the lamp and choose **Light pattern > Load a file from the maker…**. Studio keeps
what it read inside the plan, so the file is not needed again, and other lamps can choose the same light. In a plan you write
yourself, name files that are in the folder of the plan:

```yaml
light_files: {spot: lamps/spot-24.ies, washer: lamps/washer.ldt}
fittings:
  - {type: downlight, at: [1400, 600], light_file: spot}
  - {type: track, line: [500, 2100, 3000, 2100], light_file: washer, light_turn: 90}
```

- The brightness comes from the file too: a lamp of 800 lumens is as bright as an ordinary lamp of DraftTour.
- `light_turn` turns a light that is not the same all around, 0 to 359 degrees clockwise on the plan. At 0 the direction that the
  file calls C0 is to the right for a downlight or a track, across the length of a pendant, and away from the wall for a wall light.
- A pendant and a wall light also send up what the file measures above the lamp. For a wall light, `shine` still says which ends shine.
- A lamp has a `beam` or a `light_file`, not both.
- Pictures and calculated light have the measured pattern. The 3D view and a tour without calculated light show a plain cone as wide
  as the file's light, or an even light when that is wide.
- Files for floodlights (type A or B) are not read, and lamps that are models, floating lights and LED coves cannot have a file.
- The light of a maker's file is the maker's. Look at their terms before you publish a plan that contains it.

The angle is where the light is half as strong as in its middle. A lamp gives the same light with any beam, so a narrow one is
brighter in its middle and leaves more of the room dark. Room pictures and realistic light show this as it is. The simple live light of
a tour shows only a rough cone, for the few lamps that it lights. Beams make a picture look right; they do not
show whether a room has enough light.

A tour with realistic light needs a new bake after any of this changes. So does a plan without `fittings` that was baked before
downlights became the usual lights.

For a single storey use the top level of the plan. For several storeys put these lists inside each floor.

```yaml
services:
  - {type: outlet, at: [400, 800], label: Desk}
  - {type: wire, line: [400, 800, 1800, 800], label: C1}
  - {type: tap, at: [3200, 750]}
  - {type: cold, line: [3200, 750, 3200, 1800]}
fittings:
  - {type: downlight, at: [1400, 1800]}
  - {type: track, line: [500, 2100, 3000, 2100]}
  - {type: duct, line: [400, 1000, 4700, 1000], width: 350}
  - {type: tray, line: [400, 3000, 3300, 3000]}
  - {type: beam, line: [150, 2600, 4850, 2600], width: 200, depth: 300}
  - {type: track, line: [500, 4000, 3000, 4000], drop: 300}
  - {type: downlight, at: [4200, 1800], surface: 90}
```

A `duct`, `pipe` or `tray` takes `width`, `drop` (from the ceiling to its top) and `material`.
Left out, a duct is 300 mm wide and hangs 100 mm down, a pipe 60 and 60, a tray 300 and 250.
`depth` makes a duct rectangular. The build warns when one hangs lower than 2000 mm above the floor.
Where two ducts or two pipes of the same size end at the same point and turn, the corner is closed.

#### Ceilings with hidden light

An **LED ceiling** is a lowered ceiling with a light strip behind its edge. Tap two opposite corners of the room.
Its shape is a **lowered border** around a raised middle, or a **lowered panel** with light all round it. Set how wide
the border is and how far it drops. Downlights, tracks and pendants that you place under the lowered part hang from it.

A **floating light** is a long body on thin wires. Tap both ends. It shines up at the ceiling, down, or both ways.
Set its width, its thickness and how far its top hangs below the ceiling.

Both have a warm, neutral or cool light. In Walk and in a tour without baked light, the glow on the ceiling is a simple one.
Build with `--bake` for the real spread of the light. The build warns when a lowered ceiling covers the top of a door or a window.

```yaml
fittings:
  - {type: led_ceiling, at: [150, 150, 5400, 6850], width: 700, drop: 200}            # a border around the room
  - {type: led_ceiling, at: [6200, 900, 9000, 4200], form: panel, tone: neutral}      # a panel in the middle
  - {type: floating, line: [7000, 700, 7000, 6300], width: 260, depth: 90, drop: 500, shine: both}
```

Left out, a border is 500 mm wide and drops 150 mm, and a floating light is 200 mm wide, 100 mm thick and hangs 400 mm down, shining up.
`tone` is `warm`, `neutral` or `cool`, `shine` is `up`, `down` or `both`, and `material` is a color of the palette.
In the DXF they are on **E-LIGHT**. See the [example with both](examples/ceiling-lights.yaml).

A `beam` takes `width`, `depth`, `drop` and `material` too. It is 200 mm wide, as deep as it is wide and right
under the ceiling until the plan says otherwise. With a `drop` and a `material` it is also the header over a
glass wall. It has no rods.

Under a slab there is no room to set lights into the ceiling. `drop` on a `track` hangs it that far below
the ceiling on wires. `surface` on a `downlight` is the height of its can, from 20 to 300 mm, which then sits
on the ceiling.

The palette colour `frame` colours the frames of glass partitions and of doors in glass, the handles of
doors and the rail of a sliding door, as coated metal. Without it they are black. Window frames stay black.

### Adjust sunlight and shadows

Open **Lighting** and choose **Morning**, **Noon**, **Sunset** or **Overcast**. These presets
are artistic starting points. They do not calculate the sun position from a date or location.
The same settings apply to every level. **Restore original lighting** returns to the values
in the opened project. Undo and redo work for individual changes.

- **Sun direction** starts at the top of the plan and increases clockwise. At 90° the
  light comes from the right. Lower **Elevation** for longer shadows.
- Adjust **Sunlight** and **Sky fill** to balance direct light against shaded areas.
  **Warmth** changes the sun colour. **Shadow softness** adjusts the edge of the shadow.
- Switch to **Walk** to see the ceiling, sunlight through windows and the effect of **Lamp intensity**.
  The live view uses up to four down-facing fittings on the current level. Only the sun
  casts live shadows. **Exposure** adjusts overall brightness.

**Make realistic light** in Studio saves the plan and works out the indirect light, the same as `--bake`. **Normal** is
meant for clients; **Quick look** has more grain. A window shows the progress and can stop it, and you can go on editing meanwhile.
When it is ready, choose **Build files** to use it in the tours. It is not offered for the examples until you save your own copy.
The garden is not part of that light: the tour draws the shadows of the sun once, when it opens, on the ground, the outer walls, the plants and
the land around the plot. Pools and the sea mirror the sky and what stands around them, as in a tour without realistic light. On a device that
is too slow for this, and with **Quality** on **Fast**, the mirror is left out and shadows get a plain edge.

Whoever walks or looks at the outside sees a drawn sky with thin clouds. It follows the plan's sun and the brightness of its sky, and is dark at night.

Export YAML to keep the project-wide `sun` vector and `lighting` settings. Generated tours
include them automatically. For indirect illumination and all fittings, bake again after
changing the lighting. Exposure alone can change without a new bake.

#### Day and night in realistic light

Tick **Realistic light for the night too** above **Make realistic light**, or write it in the plan:

```yaml
lighting: {lamps: 1, night: true}
```

The light is then worked out twice: by day as before, and by night with only the lamps on under a dark blue sky.
The finished tour has **Day** and **Night** buttons, also while walking.

- It takes about twice as long, and the tour file grows by about the size of its light. The office this was tried on
  went from 4.2 to 6.3 MB.
- The night uses the plan's lamp intensity. If the lamps are off by day, they are fully on at night.
- Each has a file of its own in `light/`. Ticking the box later only works out the night, and moving the sun only the day.
- When the night is missing or too old, the tour shows the day without the buttons, and the build says so.
- Like the day, the night is shown at a brightness that suits the eye. It does not tell whether a room has enough light.

### Render still images and 360° panoramas

Open the project in Studio and choose **Renders & 360°** in the panel.

    .venv/bin/python build.py lagoon-apartment --studio

Select a room or **Every room**, a format and a quality level. **Start** uses your current edits.
With Blender, or Cycles alone, a picture takes about 10 seconds at **Standard** and about a minute at **High** (on an M5 Pro). With the small
renderer, start with **Preview** to check the framing: high quality panoramas can then take more than ten minutes each. You can go on
editing meanwhile, and **Stop** ends it without keeping anything. Studio makes one set of pictures or light at a time.
The pictures also go into the project's `output/renders/` folder, except for the examples. **Open gallery** lets you look around and
download each original image. **Save gallery** keeps the images and viewer in one
offline HTML file. Studio renders locally without publishing anything. If you started
in an offline editor, export YAML first and run Studio with `--draft FILE`.

For a batch or a higher resolution, use the command line.

    .venv/bin/python build.py lagoon-apartment --render --panorama --room "Living room" --render-width 1920 --render-samples 256

- `--render` makes 16:9 perspective PNGs. `--panorama` makes 2:1 equirectangular
  JPEGs with GPano metadata. Use either option or both.
- Repeat `--room` for more rooms, or omit it to render every room on every floor, and the outside if the plan has one.
- Width defaults to 1280 pixels. Use an even value from 160 to 4096.
  Doubling width roughly quadruples render time at the same sample count.
- Blender draws the pictures when it is installed, or its renderer [Cycles alone](#cycles-without-blender) where that is there. Samples default to 128 per pixel, up to 4096: 32 is enough to check the
  framing, 256 or more is for print. `--render-with quick` uses the small renderer all the same. Its samples
  default to 16, up to 512: use 4 for framing and 40 or more to reduce grain.
- Open `output/renders/gallery.html` and drag or use the arrow keys to turn.
  Scroll to zoom. Without WebGPU or WebGL 2 the viewer shows the flat panorama. A draft
  build writes to `output/draft/renders/`. The gallery lists the latest batch.

**Where the camera stands.** As a photographer would, the camera of a picture backs into the corner from which it shows the
most of the room: its floor, its furniture and its windows, with no open door or furniture right in front of the lens. In an
entry or a passage, which has little of its own to show, it looks into the home. It stands 1250 mm above the floor and stays
level, so that walls come out upright, and its lens is wide in a small room (17 mm) and longer in a large one (24 mm). To
choose yourself, give the room a `camera`. Every part of it is optional, and what you leave out is still chosen for you:

```yaml
rooms:
  - name: Living room
    rects: [[200, 4500, 4700, 10000]]
    camera: {at: [4400, 9700], look: [1500, 6000], height: 1100, lens: 28}
```

- `at` is where it stands and `look` a point it faces, both on the plan in mm.
- `height` is above the floor, 300 to 3000 mm.
- `lens` is in mm as on a full-frame camera, 12 to 50: a small number shows more of the room and stretches what is near.

A panorama is taken where a visitor of the tour stands: at the room's `stand`, 1.5 m above the floor, facing its `look`.

**A 360° tour.** The panoramas of all rooms joined in one page, which some call a 720° tour: all around, and up and down as well.
Visitors look around and choose the name at a door to go through it. A small plan shows where they are and which way they look.
Choose **360° tour** as the format in Studio, or use the command line:

    .venv/bin/python build.py lagoon-apartment --pano-tour

- It is one HTML file, `output/lagoon-apartment-360.html`, with every picture inside. It works without internet, and **Publish & share**
  in Studio puts it on GitHub Pages the same way as the 3D tour.
- The names stand where one can walk: at doors, arches and the open side of a kitchen, at the stairs and the lift, and in the garden.
  Nothing has to be placed by hand. Each room is seen from its `stand`.
- With `lighting: {night: true}` it has **Day** and **Night**. Every room is then drawn twice, so it takes twice as long.
- Pictures are 1024 px wide at **Preview**, 2048 at **Standard** and 4096 at **High**. On the command line `--render-width` sets it. A
  visitor sees about a third of that width at a time, so use High for a client. On an M5 Pro with Blender a picture takes about 15
  seconds at Standard and a minute at High.

It is an extra next to the 3D tour. Its pictures have the quality of a photo on any phone, but one looks from one point in each room
and cannot walk freely, open doors or try other finishes.

**What the pictures show.** The same model as the tour, with its placed models, glass, stair openings, sloped ceilings and
rooms open to the floor above, in the plan's `lighting`: the sun, the light of the sky and every lamp, with the light they
throw on to other surfaces. Each picture is exposed for its room, as a photographer would, and `exposure` makes all of them
lighter or darker. Beyond the windows there is a sky and flat ground. A panorama lets you turn at a fixed point. Use the
interactive tour to walk between viewpoints.

**What things are made of.** With Blender or Cycles every surface has a colour, a relief and a shine of its own, so that it answers
the light of the room as the real thing does:

- Floors and walls: boards with joints, tiles with grout that lies lower and is dull, marble with veins, concrete with
  pores, carpet, and paint with the faint mark of the roller. The finishes of walls show as in the tour: wood, marble,
  tiles, concrete and the wallpapers, and slats and fluted panels are timber.
- Furniture: cloth and linen have their weave and are lighter where the eye skims them, leather has its folds, timber its
  grain and a worktop of stone its flecks. A part of a model that takes a colour of the plan is made of what that colour
  names: `fabric`, `linen`, `leather`, `oak` or `stone`.
- A model that brings pictures along is drawn with all of them, as large as its file has them: its colour, its normal map,
  and how rough and how much of a metal each part of it is.

All of it is worked out by the program from numbers, so there is nothing to download and no licence to keep. The small
renderer shows the colour and the pattern of each finish, without relief.

### Generate, download and share a tour

Choose **Tour** in the bar at the top after importing or editing a plan. It builds a tour from
your latest edits and opens a window with what you can do with it. Save the plan, or choose **Export YAML** in an
editor opened from disk, if you want to resume editing later.

- **Open tour** shows the tour in a new tab.
- **Download HTML** saves one HTML file that you can open locally or send to someone.
- **Publish & Share** in Studio shows the destination and asks for confirmation. After
  **Publish publicly**, use **Copy link**. Allow time for GitHub Pages to deploy the file. Where publishing is not
  set up, it says so and nothing leaves the computer.

Standalone editors opened from disk build locally in the browser using the editor's
geometry and navigation checks. They can also share the file on supported devices.
Studio uses the Python builder for full plan validation, furniture textures and publishing.
None of them makes new realistic light. Regenerate older editor files to get the new button.

#### Start Studio

Double-click **Open Studio.command** on macOS, which also [sets everything up](#install),
or run one of these commands. Leave the terminal open while editing. Press Ctrl+C to stop.

    .venv/bin/python build.py --studio                 # all projects
    .venv/bin/python build.py acme-house --studio      # one project
    .venv/bin/python build.py acme-house --studio --draft ~/Downloads/draft.yaml

The start screen lists your projects. To start a new one, type a name, or drop a DXF, DWG, PDF or a picture of a plan there and check the
import that opens. Without a drawing you begin with an empty room.

Each of your projects there has **Make a copy** and **Save as file**. See [Copies, files and other folders](#copies-files-and-other-folders).

Studio saves by itself, two seconds after your last change, and at once when you go to another tab or back to the projects.
The button at the top says **Saved**. If a plan cannot be saved, it says **Not saved** and a notice over the plan says why;
choose the button to try again or to decide. To save only when you choose, turn off **Save automatically** under
**Plan settings**. This computer remembers the choice. An example, a project somebody else is editing and an editor opened
from disk do not save by themselves, and the browser still warns before you leave one with changes.

**Save** (Cmd+S or Ctrl+S) does it now. Saving checks the plan and writes it to `plan.yaml` in the project folder:

- Comments stay with every setting you did not change. Comments inside a changed list, such as `walls`, are lost. In a plan
  with several floors, `floors` counts as one setting. The [ids](#ids-of-objects) that a plan gets at its first save are put into your text, and the comments stay.
- The version before each save goes into `backups/` in the project folder. The first one and the last 20 are kept. While
  Studio saves by itself, one version every ten minutes goes there, and so does the last one you saved yourself, until 20 newer ones have followed.
  **Earlier versions**, under **Project** in the panel, lists them with the time, a small picture and what is different now.
  **Go back to this** makes one the plan again, and the plan you had goes into the list, so you can return to it.
- If `plan.yaml` was changed elsewhere in the meantime, Studio asks before replacing it.
- The examples are never changed: saving one makes a new project. The same goes for a folder whose name starts with `_`,
  such as a template of your own. Its logo, pictures and 3D models are copied along.
- A tracing image is kept as a file in `source/`, not inside `plan.yaml`.
- Saving does not update the drawings and tours in `output/`. Choose **Export**, then **Build files**, for those.

**Build files**, in the **Export** menu, saves the plan and makes everything in the project's `output/` folder: the drawings, A3 sheets, room schedule,
tour, client packet and review tour. It lists what is worth checking and lets you open or download each file. It does the same as
`build.py acme-house --packet --review`, and uses realistic light if it was baked for this layout. If a build fails, the files from
the last one stay as they were. Files you no longer need, such as the sheet of a floor you renamed, are not removed.

Tick **Also make the 360° tour** in that window to get it as well. It starts when the other files are ready, and you can go on
editing while it is made. Studio remembers the tick and the quality for the next time.

**Project details** in the panel changes the project's name, the date on the drawings, the notes, and the firm shown on this project.

Studio listens only on the local machine, at `http://127.0.0.1:28473` when that address is free. It is the same each time, so your
browser remembers the theme, the units and your saved materials. Other accounts on the computer can reach that address too, so
Studio opens only for a browser that came in with the link it opens or prints when it starts. To use another browser, open the
printed link there, or choose **Open in Browser** in the Mac app. The link stops working when Studio stops. This protects Studio, not the files: who can read a
project folder is decided by the computer, so keep projects in your Documents folder or another private one. For publishing, sign in with GitHub CLI
(`gh auth login`) and name the repository when you start Studio:

    .venv/bin/python build.py --studio --pages-repo OWNER/REPOSITORY

There is no default, so a plan cannot become public in the wrong place. Without a name you can
still edit, generate and download. The repository needs a branch-based
HTTPS GitHub Pages site serving the root or `/docs`, Pages read access and permission
to commit to the publishing branch. Workflow-based Pages deployments are unsupported.

To switch features off, for example on a shared computer, set `DRAFTTOUR_OFF` to any of `light`, `render`, `check` and
`headset` before starting Studio, for example `light,headset`. Their buttons disappear and Studio refuses the work.

Publishing creates a new `tours/<unique-id>/index.html` on the Pages branch with your
GitHub no-reply identity. The file includes room names, layout, notes and models. Check
client permission and model licences first. The tracing image, YAML and GitHub credentials
stay local. Treat the URL as public. Removing the file from the branch will take down the
live tour after redeployment, but earlier commits remain in repository history.

### Drop in a PDF, image, DXF or DWG

Open any generated editor and drop a file onto the page or choose **Import**. Files stay on
your device, or go to your [team's server](#run-it-for-your-team) if that is where Studio runs. The browser accepts one file at a time up to 16 MB. Check the preview and choose
**New draft** for a rectangular footprint with one room or **Current floor** to keep your layout.
A new draft is as large as the walls that were found. Make an L-shaped building with **Add step** under **Footprint**.
You can undo the import. Choose **Save** in Studio, or **Export YAML** in an editor opened from disk, to keep your changes.

**Update this floor** is for a revised drawing of a floor you have already worked on. The new drawing is laid over the walls
you have, wherever it sits on its sheet. Walls that did not change stay exactly as they were, new walls are added and walls
that are gone are removed. Doors and windows keep how they open, also one that moved a little along its wall. Furniture, room
names, floors, finishes, heights and the tour stay. Rooms take their new shape, sizes on walls that are gone are removed, and
furniture that now stands in a wall or outside the building is selected for you to move. A notice over the plan says what
changed, and one **Undo** takes it all back. Check these by eye afterwards:

- A picture does not show every door and window. One that the new drawing does not show stays while its wall is there, and is
  counted as *kept to check*.
- A DXF has the walls alone. A door or window stays in its gap, and goes with the gap when that moved up to 400 mm. Where wall
  is now drawn through a door, the door is removed. A window there stays to be checked.
- Walls at an angle stay as they are. New ones are not taken from a drawing: draw those by hand.
- Rooms keep their names by where they are. On a picture the names are read too: a room whose name is written in another
  space of the new drawing goes there, and a room whose space now carries the name of another room is removed. A DXF has no
  names, so check them in the **Rooms** panel when the rooms were planned anew.
- Stairs, lifts, fittings and services are not read from the new drawing. They stay where they are.

A drawing that matches too few of the walls is not taken, as one of another building or at another scale. Check its scale, or
choose **New draft**. A drawing with all its layers at once makes a new plan and cannot update a floor.

- **PDF** (Studio only). Choose the page and enter the scale of the drawing, or click two points on a known span. If the sheet
  names one scale as text, it is filled in, also when the page is smaller or larger than the paper size written beside it.
  Check one size against a written dimension.
  - **The lines in the PDF** is for a PDF that comes from a CAD program. It is read like a DXF, with walls, doors, windows and
    partitions at their drawn size. Some PDFs still have the CAD layers. If not, each colour and line weight becomes a layer, and
    what it holds is guessed. Correct it under **Layers in this drawing**. If other drawings are on the same page, choose **Crop to
    the plan** and click two opposite corners. Room names are read if they are stored as text.
  - **A picture of the page** is for scans and photos, and works like an image, below. Crop to the plan first: it leaves out the
    title block and shows finer detail, so more doors and windows are found. Sizes are a few centimetres off.
- **PNG, JPEG or WebP** up to 16 megapixels. Click the two ends of a known distance on the
  preview and enter its length in mm, or enter the width of the whole picture with its margins. A magnifier follows
  the pointer, and each click goes to the nearest corner of lines, such as the end of a size line where it meets the
  line leading to the wall. Hold Alt to place a point freely. In Studio, the scale is read from the sizes written on
  the drawing first: the text of a PDF page, or what a picture says when RapidOCR is installed (see above). Each
  size is paired with its line, and the scale most of them agree on is set with the longest of them, as if its
  ends had been clicked. Then the plan is detected at that scale. Sizes marked as not sure, such as `3200*` or
  `~3900`, are left out, and the size lines that were read show on the preview: teal where they agree, orange
  where not. **Read written sizes** reads them again. Both points go on the same size line where they can,
  a size drawn across or upright is measured straight, and the preview warns when the two points are on different
  lines. On import the walls are fitted to the written sizes: where the picture is drawn a pixel or two off, the
  wall faces each size ends on are moved, as little as they can be, until it comes out as written. Sizes that do
  not end on two wall or glass faces, such as one across a desk, or that disagree with the rest are left out, and
  the hint says how many were used. The sizes that fitted are drawn on the plan as dimensions, where the drawing has
  them, so the CAD drawing and the tour show them too. One marked as not sure is drawn with a `*`, and a note that
  explains it, when it ends on two faces about that far apart; nothing is fitted to it. A size inside a room only
  counts when a wall stands where it ends. For an existing
  floor set the left and top offsets to align the image. Pick pairs of wall endpoints on the
  plan to trace. Change the thickness under **Tracing image** in the panel and press Escape to finish.
  Then, in a new draft, choose **Fit plan to walls** to cut off the empty part of the image.
  A new draft takes the footprint of its walls: an L or a U shape gets that outline, not the box around it.
  Gaps under a metre in the outside wall are closed, and lines that stick out from the walls are left off.
  Walls at an angle keep the box. Change the shape later with **Footprint**.
  A new draft also gets its rooms: the spaces its walls, glass walls and doors close off, each laid against the
  wall faces around it. Each room takes the largest name written inside it when Studio has read the words; notes
  such as sizes, `18 desks` or long lines are skipped, and words run together such as `MEETINGROOM` are parted.
  A space with two room names in it, such as a waiting area open to a workspace, is cut in two where it is
  narrowest between them, in line with a wall or door face where it can be.
  A space with no door and no name, such as a shower behind a glass screen, is left out. Rooms without a name are
  called Room 1, Room 2 and so on. Rooms named as a bathroom, toilet, shower, laundry or the like get a tiled floor;
  change it under **Rooms**, or in the plan with `floor`.
  If the scale turns out a little off, select a wall whose length you know, type it under **True length of the
  selected wall** and choose **Correct scale**. The whole draft and the image under it take the new scale;
  furniture moves along and keeps its size.
  For a first pass, choose **Detect walls, doors, windows & stairs** after setting the scale.
  The scale matters most: with a wrong one walls look too thin or too thick to be walls. The editor warns when the
  walls it finds have an unusual thickness.
  The editor scans the image locally. Teal marks show walls, orange marks show doors,
  blue marks show windows, pink marks show glass walls and purple marks show stairs. Marks with a dashed edge were
  left out because they look like letters or furniture. Click a mark to exclude or restore it. Excluding an
  opening fills that part of the wall. Excluding a wall also excludes its openings.
  On the current floor, the walls start in its top left corner. Change the offsets to move them.
  The walls have to fit on the floor, the margin of the image does not.
  Change **Ink threshold** and scan again for lighter drawings. Choose **Clear scan &
  calibrate** to return to manual tracing. Import adds editable objects and keeps the
  image underneath. Undo restores the previous plan in one step.

  Dark backgrounds, such as a screenshot of a CAD program, work too. Use the largest image you have:
  in small ones doors and windows are easily missed, and **Include faint lines** helps.

  A scan that is up to 5° off level is turned straight first, and the straightened picture is kept
  in the draft. The scale stays the same. A photo taken at an angle is not corrected.

  Detection works best on high-contrast drawings. It looks for solid bands or
  paired outlines, door leaves or swing arcs, and parallel window lines between wall
  sections. Sliding doors are found when the leaf is drawn beside the opening. A single thin dark line from wall to wall is read as a
  glass wall, with its doors; screens with a free end are not. Unmarked gaps stay open. Walls at an angle are found too, with their doors and
  windows, when they are at least 5° off level, 700 mm long and join another wall.
  Straight, L-shaped and U-shaped stairs, and three flights around a well, are read from evenly spaced step lines, and an arrow tells which way is up.
  They need a floor to lead to: open **Floors, stairs & lifts**, add a floor, go back down and choose **From the scan**.
  Without an arrow the direction is a guess, and **Reverse** turns the stairs around. The words UP and DOWN are not read.
  Winders are read as landings, so tick **Winders in the corners** for them. Spiral stairs and stairs at an angle are left out.
  Check the scale, wall ends, hinge directions and exterior doors before building.
  Thin strokes, furniture, text, curved walls and photos taken at an angle can produce
  errors or omissions. Walls drawn as two thin lines are missed more often than solid ones. Trace missing walls manually. Rooms are still edited separately.
- **DXF or DWG, all layers** (Studio only). A DWG needs a [converter](#start-from-a-cad-drawing-dxf). Walls, doors, windows, columns, partitions, room names, dimensions and known furniture
  blocks are read together, by the same importer as `--dxf`. Check the preview and the list under it. If a layer was
  read wrongly, open **Layers in this drawing** and choose what it holds. The result is a new draft with the drawing underneath;
  **Undo** brings the earlier plan back. Furniture drawn as loose lines is not placed, but stays visible in the tracing image.
  The limits under [Start from a CAD drawing](#start-from-a-cad-drawing-dxf) apply here too. Studio saves the new draft like any other change: by itself, or when you choose **Save** if **Save automatically** is off.
- **DXF, walls from one layer**. The only choice in an editor opened from disk. Choose the wall layer, confirm the drawing units and set the centreline thickness.
  The browser reads straight model-space LINE and LWPOLYLINE entities. Select **Fill orthogonal
  outlines** for closed wall profiles such as the exported A-WALL layer. Coordinates start at
  the top left of the selected geometry. Check the preview before importing. For binary DXF,
  block references, curves or automatic detection of rooms and openings, use **All layers** in Studio or the
  [Python DXF importer](#start-from-a-cad-drawing-dxf).

**Sharing drafts**. Exported YAML and regenerated editors include the original tracing image,
including its metadata. Choose **Remove image** before exporting if the source drawing is private.
The finished tour uses the traced geometry. Rebuilding the draft also generates a comparison
image when a reference is present.

### Walk through a draft while editing

Choose **Walk** for an eye-level view that fills the window. Drag in it to look around. Use **W A S D** or hold
the on-screen arrows to move. The floor plan is a small map in a corner, and the blue marker on it shows your position
and direction. Click a room on the map to stand there: you land on the clear floor nearest to the click. When the house
has an **Outside**, walk through an outside door on the ground floor into the garden, or choose one of its places under
**Go to room**. There you see every floor and the roof, and the map grows to show where you are. **Go to room** jumps to
a room.

The last menu above the view says where the plan is while you walk, and Studio remembers the choice:

- **Small map**: the map in the corner.
- **Plan beside**: the editable plan at the left, at the size and zoom it had, and the walk at the right. Change the
  plan there and watch the walk follow. **Set position** is here: choose it and click clear floor on the plan, and press
  Escape to cancel.
- **No plan**: the walk alone.

Taking a tool of the plan from the rail (a layer, **Wall**, **Door**, **Measure** and the others) brings the plan
beside the walk for that visit, as the tool needs the plan at a size to work on. On a phone Walk also takes the room of
the inspector below it, and gives it back when the plan is beside the walk or you leave Walk.

**Use this view** keeps what is on screen. **As the tour's stop in this room** makes the tour stop where you stand in
the room you are in, facing what you face. **For the picture of this room** puts the camera of its rendered picture
there. **As the start of the tour** is where a visitor begins, on the first floor.

Edits, undo and redo update the preview. If an edit blocks the camera, the editor looks for a
nearby clear spot, preferring the same room. Walking respects the outline, internal openings,
columns, partitions, windows and solid furniture. The preview uses live lighting and continuous
collision checks. The exported tour uses its own navigation grid. Camera movements leave the YAML
start position unchanged, unless you choose **Use this view**.
Walk shows one floor at a time: change floor with the floor menu, or with **Go upstairs** and **Go downstairs** beside the stairs, or **Take the lift** at a lift. Choose **Floor plan** to return to the drawing.

### Record a walkthrough video

Open **Walk → Video** in Studio or the standalone editor. Choose landscape or portrait, then 720p or 1080p.
**Preview** shows the framing. Only the 3D picture is recorded. The plan, controls, microphone and system audio stay out of the clip.

- **Walk freely** records as you drag to look and walk with the arrows or W A S D.
- **Slow pan** turns the camera 60° from the current view.
- **Saved camera path** lets you choose **Save current view**, move to the next spot and repeat.
  Save a view at each turn or doorway. The camera follows straight stretches, easing into each view.
  Studio checks for obstacles before starting. Choose 4, 8 or 12 seconds per move.
  The path lasts for this editing session on the current floor and leaves the plan unchanged.

Choose **Record video**, then **Stop** or press Escape. Pans and paths stop automatically.
Play the clip and choose **Download** before recording another one or leaving the page.
Recording uses the browser’s canvas capture and MediaRecorder support, and saves locally as MP4 or WebM depending on the encoder.
Keep the page visible and stay on the same floor. Clips are limited to two minutes and target 30 frames per second.
Try 720p if movement is uneven. **Lighting → Walkthrough camera & glass** sets the lens and tone mapping.

### Set heights on a wall

Choose **Wall** to look straight at one wall of a room, as on an elevation. It opens at the wall nearest to what is selected.
Choose the room and the wall above the picture, or go around the room with **‹** and **›**.

- **Drag a thing** up, down or along the wall: furniture, wall lights, pictures, shelves, windows, and the outlets, switches and
  water points of the services. What stands on a piece goes with it. A window has handles for its sill and its top, a door
  for its top.
- **The sizes** show how far the selected thing is from the floor, the ceiling and what is beside it. Edges and middles take
  the line of other things while **Snap walls and doors** is on; hold Alt to place freely.
- **The arrow keys** move it by the chosen increment, and by 1 mm with Shift.
- **A dashed point** has no height in the plan yet. It is shown at the usual one, and dragging it up or down sets its height.
- **Outlet**, **Switch** and the other wall points under **Services** can be placed here: choose one and click the wall.
- Drag the wall itself to move the view. Double-click a cabinet run or a piece of custom furniture to open its dialog.

**PDF & CAD** draws walls to print or to send on. Tick the walls you want, or take the **Whole room** or **All rooms** of the
floor, and choose **Draw walls**. You get A3 sheets in one PDF, and a DXF at 1:1 in mm with the same sheets as layouts:

- each wall from the front, drawn from the 3D model, with its doors closed. A curved wall is laid flat, so its length is
  the length along the curve;
- sizes along the wall and up it, and dashed lines that meet at the hinge side of a door;
- a numbered list of what is on the wall: width, height and depth, how far from the left end, and how high above the floor.
  Wall finishes, sockets, switches and water points are in it too. A point without a height in the plan says *not set*.

The scale is the largest at which every wall fits, or the one you choose. The drawing shows the plan as it is on the screen, also
before you save, so make it again after a change. Kitchens and fitted cabinets have sheets of their own with every cabinet,
which **Build files** makes. Wall drawings need Studio.

The inspector has **Above the floor** for every piece that can be raised, in every view. The wall units of a cabinet run are a part
of it: set where they start with **Edit cabinetry**. A curved wall is laid flat, as on the drawings. What you
move along it follows the curve and turns with it. Things across a corner or far out from the wall look stretched there.

### Edit room boundaries and dimensions

Choose **Rooms** and select a room on the drawing or in the inspector. Drag its body to move it,
or drag an edge or corner handle to resize. You can also enter the left and top coordinates,
width and depth in millimetres. **Add part** adds another rectangle to the selected room.

With a room selected, **Name** renames it on the drawing, in the tour and in its visiting order. Every room needs its own
name, also on different floors. **Short name** is what the tour shows where space is tight. A short name or drawing label
written for the old name is removed when you rename. **Floor** gives this room tiles, as for a bathroom, or the floor of
the rest. A floor finish chosen in **Materials & styles** covers tiled rooms too.
Move and resize it to describe a recess or an L-shaped space. The area counts overlapping parts
once. The editor updates existing size labels and preserves the `~` marker on approximate sizes.

A room drawn with `shape` has a handle on each corner. It cannot get extra parts.

Four buttons above the fields of a selected room choose what you set, and what the plan shows of every room.
**Shape** is all of the above.

- **Label** is the name on the CAD drawing and the sales plan. The plan shows each name as large as the sheet draws it.
  A name stands in the middle of its room, or beside the furniture and the doors that are in its way there.
  Drag the name of the selected room to move it, write it another way under **Written as**, set the **Height of the
  letters**, or clear **Name on the drawing** to leave this room without one.
- **Tour** shows the stops of the tour as numbered dots, each with the way it faces. Drag the dot of the selected room
  to where the tour stops, and the ring to what it faces. **Stop in the tour** moves the room in the visiting order
  or takes it out, so that the tour passes it by. **Brightness** shows a dark room brighter: 1 is as the other rooms.
- **Picture** is the camera of the room's rendered picture, which is placed for you. Tick **Place the camera myself**
  to drag it and the point it faces; the shaded part is what the lens takes in. **Camera height** and **Lens** can be
  set either way.

**Add a room** puts a square on the floor that is on screen, to drag and to size: for a space that the walls do not
close off, as a dining corner in a living room. **Delete room** takes the selected room off the plan. The tour then
passes it by and the finishes on its walls go with it. What stands in it stays.

After moving, adding or removing walls, choose **Find rooms** to review this floor on a numbered map.
Each existing room keeps its settings and follows the space most like it. Rooms sharing an open space keep their
dividing line. **Automatic** keeps a doorless glass shower in its room. **Include partitions** counts partitions
as boundaries even without a door. **Ignore partitions** skips them and their doors. The minimum area
(default 1 m²) filters new spaces only.

Match the numbers to the list to rename rooms or uncheck any you want to leave out. The total shows the checked area.
Unchecking an existing room removes its tour stop and wall finishes when you apply. **Cancel** leaves the plan
unchanged. **Apply changes** updates the floor and tour together, and **Undo** restores them in one step.

Room boundaries define floor regions. Walls, openings and independently annotated measurements
stay in place. Check for overlaps with adjoining rooms and walls after moving a boundary.

### Feet and inches

Choose **ft / in** under **Units**, below the plan. Every field that takes a length then shows feet and inches, and so do
the sizes on the plan and the messages. The browser remembers the choice. **m** does the same in metres.

Type a length as you would write it: `5' 8 1/2"`, `5'8.5"`, `5 ft 8 in` or `3/4"`. A number alone is in inches, so `36`
is three feet. You can always give another unit: `900 mm`, `90 cm` or `2.4 m`. The up and down arrows step by an inch,
and by a foot with Shift.

The plan itself stays in mm, and a size that you do not edit is not changed. Fields show the nearest 1/16". The CAD sheet
and the tour give both units whatever you choose here. **Move increment** and the drawing grid stay in mm.

### Measure and place dimensions

Choose **Measure** on the tool rail and tap two points. **Tape** shows the
distance, changes in X and Y, and the angle clockwise from the right.
Tap again to start a new reading. Choose **Place line** and tap where the
label should go to save the measurement as an aligned dimension.

Under **Dimensions** you can also choose a tool directly.

- **Horizontal** and **Vertical** measure the distance along one axis.
  **Aligned dimension** measures the direct distance at any angle. Pick
  the two points, then tap a third time to set the offset of the line.
- **Area** measures a polygon. Tap corners in order, then tap the first point
  again or choose **Finish area**. The perimeter includes the closing edge.
  **Undo point** removes the last corner. **Clear** or Escape ends the tool.
- **Snap to plan** picks nearby corners and edges. Hold Alt to bypass it
  or Shift to keep a segment horizontal or vertical. The move increment
  controls grid rounding. Readings follow **Units** below the plan. Area
  uses square metres or square feet. The YAML uses millimetres.

Tape and area readings are temporary. Placed dimensions are saved with this
floor and appear in the tour and CAD output. Select a line and drag its body
to reposition it. Drag a white end handle to change the span or an orange
handle to move the measured point. Use the inspector to enter exact values.
Changing the length holds the first point fixed. **Insert at view centre**
adds a horizontal or vertical line without picking points. **Fit** brings
off-screen measurements into view.

With a dimension selected, **Mark after the number** adds a short text to it,
such as `*` for a figure in doubt (`suffix`). Say what the mark means in the
`notes` of the plan. Tick **Only in the tour** for a size that is not on the
client's plan, such as the clear space between two walls: it is drawn on the
floor in the tour and left off the CAD drawing (`tour_only`). Studio shows it
with a broken line.

### Write notes on the plan

Under **Dimensions**, choose **Text note** and tap where the text goes, or press **T** on the plan. Type the words and
press Enter. **Note with arrow** first asks what the arrow points at, which takes a nearby corner or edge of the plan,
then where the text goes.

- Drag a note to move it. Its arrow keeps pointing at the same place. Drag the round handle to move the point.
- Double-click a note to change its words, or select it and use the **Text** field.
- **Add arrow** and **Remove arrow** are in the inspector, with the position and the height of the letters. A height of
  220 gives letters about 3 mm tall on the printed sheet at any scale. The editor shows a note as large as the sheet draws it.
- Delete or Backspace removes the selected note.

Notes are saved with the floor and drawn on the CAD sheet. They do not appear in the tour. In `plan.yaml` they are
listed under `labels`, each with `text`, `at` and optionally `to` for the point of the arrow and `height`:

    labels:
      - {text: "Timber floor", at: [2500, 2000]}
      - {text: "Sliding door", at: [6400, 2500], to: [4900, 3600]}

In an editor opened from disk, choose **Export YAML** before closing or reloading; the page warns you if you have not. The downloaded draft contains the plan settings
without the original comments or formatting. Build it separately to validate the layout and continue editing.

    .venv/bin/python build.py _starter --draft ~/Downloads/draft.yaml --edit

The new editor, drawings and tour go into `projects/_starter/output/draft/`.
The original plan and build stay in place. Check warnings and compare the drawings before adopting a draft:
the build names doors and windows that are not in a wall, and rooms nobody can walk to.
For a new light bake, first save the approved plan as the project's `plan.yaml`.

### 3D graphics

The editor, furniture previews, live tours and panorama galleries draw with WebGL 2.
Where WebGL 2 does not start, they try WebGPU. If the editor loses the graphics card
during a session, it rebuilds the preview in WebGL 2
without reloading the plan or resetting the camera. Tours with
baked lighting only work with WebGL 2, for their custom shaders, as do tours on devices that
support immersive VR. The Three.js r180 bundle travels inside the HTML and works offline.
If a tour loses the graphics card, it waits for it or offers to load again at the same place.

A tour shows its first view as soon as that is ready, and prepares the walk, the garden and the mirrors in small steps while you look at it.
Someone who starts to walk before that is done sees the floor plan again for a moment. With WebGPU, on a computer without a graphics card, and when a tour loads again at
the place where you were, everything is prepared first. A script that drives a tour waits for `window.tourReady`.

To try WebGPU, append `?renderer=webgpu` to the page URL. The sky and glass can look different there.
`?renderer=webgl` leaves WebGPU out, also where WebGL 2 does not start.
Inspect the 3D canvas's `data-renderer` attribute to see which backend started.
To rebuild the bundled library, follow the commands in `tools/build-three.sh`.

### Test the editor

Run the standard suite with Node installed to include the offline editor and navigation checks.
The separate Playwright suite exercises mouse and touch controls, layout, 3D rendering and YAML downloads
at four viewport sizes. It requires Chromium.

    .venv/bin/python -m unittest discover -s tests
    .venv/bin/playwright install chromium
    .venv/bin/python -m unittest discover -s tests -p editor_browser.py
    .venv/bin/python -m unittest discover -s tests -p renderer_browser.py

The Mac app shows Studio with Safari's engine, so run the same suite in it too:

    .venv/bin/playwright install webkit
    DRAFTTOUR_BROWSER=webkit .venv/bin/python -m unittest discover -s tests -p editor_browser.py

## Languages of the tour

The tour, the 360° tour and the client packet speak 41 languages. The visitor chooses with the globe, and the page keeps the choice. A page opens in English until someone chooses. To send a link that
opens in another language, put its code after the address: `tour.html#lang=dv`. In Arabic, Dhivehi, Pashto, Persian and Urdu the page reads from right to left.

| | |
|---|---|
| South Asia | Bengali `bn`, Dhivehi `dv`, Gujarati `gu`, Hindi `hi`, Kannada `kn`, Malayalam `ml`, Marathi `mr`, Odia `or`, Pashto `ps`, Punjabi `pa`, Sinhala `si`, Tamil `ta`, Telugu `te`, Urdu `ur` |
| South-East and East Asia | Burmese `my`, Chinese (simplified) `zh`, Chinese (traditional) `zh-Hant`, Indonesian `id`, Japanese `ja`, Javanese `jv`, Korean `ko`, Malay `ms`, Tagalog `tl`, Thai `th`, Vietnamese `vi` |
| Europe and the Middle East | Arabic `ar`, English `en`, French `fr`, German `de`, Italian `it`, Persian `fa`, Polish `pl`, Portuguese (Brazil) `pt`, Russian `ru`, Spanish `es`, Turkish `tr`, Ukrainian `uk` |
| Africa | Amharic `am`, Hausa `ha`, Swahili `sw`, Yoruba `yo` |

Usual names of rooms and floors are translated too, such as Living room or Bedroom 2. Other names, the project's name, your own notes and the
names of furniture stay as you wrote them.

The translations were written by an AI assistant and have not been checked by native speakers. Have someone read them before a client does,
Dhivehi above all. Each language is one file in `drafttour/languages`: the English text and its translation. After changing a text of the tour,
`python -m unittest discover -s tests -p test_languages.py` says which translations are missing.

### The drawings and lists in another language

Choose **Project details → Language of the drawings and lists** in the editor, or write it in `plan.yaml`:

```yaml
language: ar      # the codes are those of the tour
```

The CAD sheet, the wall drawings, the sales plan, the site plan and the schedules of rooms, doors and windows, wall finishes, cabinets and
the garden then use that language. Usual names of rooms and floors are translated here too. These stay as they are:

- what you wrote yourself: the project's name, notes on the plan, your disclaimer, and names that are not usual ones
- names of plants, and names you gave to furniture. The botanical name beside a plant is the same everywhere
- the headings and words in the `.csv` files, so that a spreadsheet or a program that reads them goes on working
- which way a table runs: in Arabic, Dhivehi, Pashto, Persian and Urdu the words read from right to left, but the columns stay where they are

The sheets are drawn with the fonts of your computer. When it has none for the language, they stay in English and the build says so. The DXF
names a font of Windows for each script, and CAD programs that lack it use another one. These translations need a native reader too.

### Studio and the editor in another language

Choose it under **Language**: at the bottom of the editor, and at the top of your projects, the library and the page for signing in. This
computer remembers it, and everyone in a team chooses for themselves. It has nothing to do with the language of the drawings or the tour.

These stay as they are:

- what you typed: names of projects, your notes, and names of rooms that are not usual ones. Usual names, such as Kitchen, are shown in the language but saved as you wrote them
- names of plants
- the names of settings in a message about a mistake in `plan.yaml`, because they are English in the file
- where the buttons and panels stand, also in languages that are read from right to left

An editor saved as one file, without Studio, has English and the language of its project. Switching between them works offline.
Mood boards and before-and-after pages use the editor language at download time. Titles and captions you type stay as written.
These translations need a native reader too: they are
in `drafttour/languages/studio`. `python tools/texts.py missing` lists the texts that have no translation yet. Studio shows those in English.

To have a language corrected, `python tools/corrections.py make dv dhivehi.xlsx` writes a spreadsheet with every text in English and in that language. Whoever
speaks it writes better words in the yellow column, and `python tools/corrections.py take dv dhivehi.xlsx` puts them in. It lists what it could not use.

## Walk on a phone

Choose **Walk inside**. Drag to look, tap the floor to walk there, or use both
thumbs on the Walk and Look pads. Tap a door to open it or tap the mini map
to jump to a spot. The map button above the view hides the map and leaves only the
name of the room; the browser remembers the choice.

The **Person** button in the bar below adds someone 1.70 m tall to compare the rooms with. They walk with the pads, the keys
and the taps on the floor, and you look from behind them. Where there is no room for that, as in a small bathroom, you
look through their eyes; a mirror still shows them. Every visit starts without them.

**Low walls**, in the same bar, is for looking into the rooms from outside. It lowers the walls, partitions, columns and doors to 900 mm.
Furniture, cabinets on a wall, windows, curtains, railings and stairs keep their height.

**Full view** hides the page controls
and requests full screen where available. **Exit full view** brings back the room picker.

On supported phones, open the tour over HTTPS and tap **Motion** to look around
by turning the phone. Grant permission if prompted. **Level view** resets the
vertical angle. You can still drag to adjust your view. Tap **Motion on** to
switch it off. Readings stay on the device. Leaving Walk or hiding the page
stops the sensor listener. Touch controls work without permission.

## See it in VR

The tour has a **View in VR** button on headsets such as Meta Quest. It only works from a secure web address
(`https://`), not from a file opened on the headset. Two ways:

- **On your own Wi-Fi:** build the project, then run the line below and type the address it prints into the headset's
  browser. It warns about the certificate, which was made on your computer: choose Advanced, then Proceed. Anyone on
  the same network can open the tour until you press Ctrl+C.

      .venv/bin/python build.py acme-house --vr

  In Studio, choose **View on headset** after **Build files** or **Tour**. It shows the address to type and tells you
  when a device has opened it. **Headset on** in the header brings the window back; **Stop showing** ends it, and so does
  closing Studio. Showing another tour replaces this one at the same address, so the headset only has to reload.

- **For clients:** put `<name>-tour.html` on any `https://` web host and send the link.

| In VR | Controllers |
| --- | --- |
| Move | Hold the trigger, point at the floor, let go |
| Change floor | The same, pointing at the stairs or into a lift. Or use the room list |
| Walk | Left stick |
| Turn | Right stick, in 30° steps |
| Room list | A or X, or point up and press the trigger |
| Next stop of the tour | B or Y |

With hand tracking, pinch instead of pressing the trigger. Seated visitors are raised to standing eye height.

The room list pauses stick movement. Choose **Stick walking on** to switch to
**Teleport only**, or select it again to restore walking. Reduced motion starts
in teleport-only mode. **Face room** points the view into the current room.
Use **Previous** and **Next** for buildings with more than eight rooms.
Choose **Resume** to dismiss the menu or **Leave VR** to return to the page.

The VR part is `drafttour/viewer/vr.js`. `build.py --check` does not test it.

## Sales plan

Every build makes `<name>-sales-plan.pdf` and `.png` beside the drawings: the floor in colour and furnished, on an A3
sheet at a round scale, for a listing or a sales sheet. Nothing has to be set for it.

- Each room has its name, its area and its size. The words keep clear of the furniture. In a room too small for them
  they get smaller, then the size and the area are left off.
- Floors are boards, the room's own finish where it has one, small tiles in a room with `floor: tile` and large tiles on balconies and terraces, in the colours
  of `palette` and `finishes`. Furniture is drawn from above with a soft shadow, also what is marked `added: true`.
- Beside the plan are the logo and firm of `brand`, the name of the plan, its area, a table of the rooms with their
  sizes and areas (indoor rooms and balconies each with a total), a scale bar and your `disclaimer`.
- With several floors there is a sheet for each, all at one scale. A plan with `outside` gets one more, `<name>-sales-plan-garden`: the ground
  floor on its plot, with the areas of the plot in place of those of the rooms.

In Studio, choose **Sales plan** in the panel, under **Project**, for the settings below. Turn the dial for north. For the key plan, start with the outline of your
plan, then drag boxes or tap corners for the whole floor and for its other parts. **Build files** makes the sheet.

Three settings are optional:

```yaml
north: 35                          # degrees from the top of the plan to north, clockwise. Draws a north arrow
sales_plan:
  subtitle: Type B · Level 4       # under the name
  units: both                      # both, metric or imperial. Without it: both
  key_plan:                        # the whole floor of the building, small, with this home marked
    floor: [[0, 0], [33000, 0], [33000, 12000], [0, 12000]]
    unit: [[22000, 4000], [33000, 4000], [33000, 12000], [22000, 12000]]
    parts:                         # other homes, the corridor, the lift: outlines only
      - [[0, 4000], [11000, 4000], [11000, 12000], [0, 12000]]
```

The key plan has measurements of its own, from any corner and in any unit, because only its shape counts. It is drawn
the same way up as the plan. The area at the top is the plan's `area` when it has one. Without it, it is the gross
area, measured to the outside of the walls, so it is larger than the total of the rooms under the table.
`examples/balconies.yaml` has all three settings.

## Sections

A section shows the building cut from the ground to the roof along a line, and what one sees behind the cut. Write the lines in the plan:

```yaml
sections:
  - {name: A, at: [-800, 5000, 18400, 5000], look: up}
  - {name: B, at: [6000, -800, 6000, 13000], look: right}
```

| Setting | What it is |
|---|---|
| `name` | One to three letters or digits. The sheet calls it Section A–A |
| `at` | The two ends of the line, `[x, d, x, d]` in mm. It runs straight across or straight down the plan. Let it begin and end outside the walls |
| `look` | The way you look at the cut: `up` or `down` for a line across the plan, `left` or `right` for one down the plan |

In a plan with floors, `sections` stands beside `floors`, and each line cuts all of them. A plan can have up to 12.

The build makes `<name>-sections.dxf`, `.pdf` and `.png`, one A3 sheet for each section, all at the same scale. The floor plans show the ends of each line,
with an arrow the way it looks. A plan without `sections` gives the same files as before.

- Walls, floors, stairs and roofs that are cut are grey with a thick outline. Walls, doors, windows, stairs and railings behind the cut are thin lines.
- A niche in a wall is cut out of it, with its shelves.
- Levels stand on the right, in metres over the ground floor. Heights and the widths between walls are in mm.
- Without `outside`, the plan does not say where the ground is or what the roof looks like, so the section ends at the ceiling and has no line for the ground.
- Not on the drawing: foundations, the layers of walls and roofs, furniture, the glazing bars across a window, and the garden with its pools, posts and terraces. The sheet says so for
  foundations and layers. The slab on the ground is as thick as the ground floor lies above the ground (`drop`), or 150 mm.

Studio keeps the lines when it saves, moves or mirrors a plan. It has no tool to draw them yet.

## Client packet in one HTML file

In Studio, choose **Tour** and then **Download client packet**. It uses
the current draft and keeps the packet local. **Publish & Share** still publishes
only the ordinary tour. You can also build the packet from a project or an
editor export with `--draft`.

    .venv/bin/python build.py lagoon-apartment --packet
    .venv/bin/python build.py lagoon-apartment --packet --packet-photo "Living room" living-room.png

Send `output/lagoon-apartment-packet.html` on its own. Open it in a browser
that runs JavaScript. Some phone attachment previews only show a static page.
The packet includes the measured sheet and downloadable A3 PDF per floor,
room dimensions and areas, furniture quantities and sizes, room views and the
interactive walkthrough. The editable DXF stays in the project output.

**3D photos** generates a still from each room's walkthrough viewpoint on demand.
To show your own photo or render of a room instead, choose **Client photos** in Studio's panel, then build. Studio keeps a copy of
up to 1920 pixels in `photos/` in the project, without the place and camera details, and writes its name as `photo` in the room.
In a plan you edit by hand, add `photo: photos/kitchen.jpg` to a room.
With `build.py`, you can also use `--packet-photo "Room name" path/to/image.png` once per room to include your
own renders. If two floors use the same room name, write `"First floor / Bathroom"`. Only explicitly selected images are embedded. Live 3D and generated
views need WebGPU or WebGL 2. The plan, areas, inventory, supplied photos and review work
without it.

In **Review**, add comments for a room or the whole project, enter a name,
then approve or request changes. Choose **Download reviewed HTML** and send
the saved copy back. Open it to read the comments and dated decision. Each copy
is independent. There is no server sync or automatic submission. The typed
decision is editable feedback and anyone with the file can reopen it.

## Client review

The normal tour is only for viewing. To collect comments and a sign-off, build a second one:

    .venv/bin/python build.py acme-house --review

1. Send `<name>-review.html` to the client, or put it on a web host and send the link.
2. The client presses **Comment**, taps a piece of furniture, a wall, a door, a window or a room and writes what should change. Then they enter a name and choose
   **Approve** or **Request changes**.
3. They press **Download review** and send you the small `.json` file.
4. Open the page, press **Load review** and choose that file to see the comments where they were pinned.
5. To fix what they asked for, open the editor, choose **Client comments** in the panel and then **Load review**. Each
   comment is pinned on the floor plan where the client put it, on its own floor. Tap a pin to read it, or a comment in
   the list to centre the plan on it and select what it is about, and tick a comment off when it is dealt with. The editor keeps the comments and the
   ticks in the browser, under the name of the plan, until you choose **Clear**. They are not written into the plan.

A comment says what it is about by the [id](#ids-of-objects) of that object, so it stays with it. Move the sofa, and the pin
moves along, in the editor and in a review page that is built anew. When the sofa is deleted, its comment stays where it was
and says *no longer in the plan*. That goes for walls, doors, windows, partitions, furniture, columns, railings, stairs, lifts and lights, and in the
garden for pools, plants and areas such as a deck. A tap on anything else is about the room. Sockets and dimensions are not in the tour, and a comment on the finish of a wall is about that wall. This needs a plan that was saved in Studio once, because that is when objects get their ids.
In a plan without ids, a comment stays at its place. Only the review page has the ids; the normal tour does not.

Comments stay in the client's own browser until they are downloaded. Nothing is sent by itself. An approval belongs to the
plan it was given for: after a change to the plan, its notes, your firm's details or a 3D model in it, the page says that
it was for an earlier version.

The review page is not protected: anyone who has the file or its link can see the plan and write comments. If that matters,
host it behind a password. The name is what the client typed, not a checked identity or a legal signature.

## Take the model to Blender or SketchUp

The finished model can be saved as one **GLB** file (binary glTF 2.0). Blender opens it with **File → Import → glTF 2.0**,
SketchUp with **File → Import**, and most other 3D programs and viewers read it too.

- In the editor, choose **Export 3D ↓**: under **Export** in Studio, and in the bar at the top of an editor opened from disk. The browser saves `<name>-model.glb` with your latest edits.
  Nothing has to be installed for it.
- From the command line:

      .venv/bin/python build.py acme-house --glb

  writes `output/<name>-model.glb` beside the tour. This way needs Node.js, as room images do.

What is in the file:

- The whole building in metres, with Y up, and every floor at its height.
- An object for each level. In it are **Walls** (with the doors, window frames, stairs, railings and the finishes on
  walls), **Glass**, **Floor**, **Ceiling** (with what hangs from it) and **Furniture**. Hide the ceiling to look in.
- With `outside`, one more object with the **Roof**, **Outer walls**, **Ground**, **Pools**, **Fence** and **Plants**.
- Every piece of furniture as an object of its own, named as in the plan, so that it can be moved, hidden or replaced.
  A kitchen has an object for each cabinet. A model that stands in the plan several times is stored once.
- Materials with their colour, how rough they are and how much of a metal. Glass is see-through and lamps glow.
  Furniture from the library brings its pictures. A finish on a floor, a wall or a ceiling brings one repeat of its
  pattern in its colour, or your photograph, laid at its real size. Pictures are PNG or JPEG, which every program reads.

The surfaces are those of the tour. What is not in the file: lights and the sun, the light that
`--bake` works out, room names and dimension lines. Doors stand open, as the plan draws them. Light the model in the
program that opens it. The command line draws the pattern of a finish as room images have it, and the editor as its own
3D view has it, so the two files can differ a little in how a pattern looks.

## What you get, in the project's `output/` folder

**Build files** in Studio makes all of these except the gallery and the 3D model. With `build.py`, some need the option shown.

| File | Use |
|---|---|
| `<name>-floor-plan.dxf` | Editable CAD drawing, 1:1 in mm. AutoCAD can save it as DWG |
| `<name>-floor-plan.pdf` and `.png` | A3 sheet. Print at 100% |
| `<name>-sales-plan.pdf` and `.png` | The floor in colour and furnished, with the name, size and area of each room, for a listing or a sales sheet. A3, to scale |
| `<name>-site-plan.dxf`, `.pdf` and `.png` | For a plan with `outside`: the building on its plot from above, with its roof, the garden, the pools, the sizes and the areas |
| `<name>-sections.dxf`, `.pdf` and `.png` | For a plan with `sections`: the building cut from the ground to the roof along each line, with levels, heights and room names. The DXF is 1:1 in mm and has the A3 sheets as layouts |
| `<name>-garden-schedule.pdf`, `.png` and `.csv` | For a garden with something in it: the plants, also those of a hedge and flowerbeds, lights, paving, fence, gates, pools and furniture, with numbers, sizes and areas |
| `<name>-room-schedule.pdf`, `.png` and `.csv` | Room names, sizes, areas, finishes and ceiling heights, in mm and feet. Balconies and terraces have a total of their own |
| `<name>-door-window-schedule.pdf`, `.png` and `.csv` | Every door, window and opening with its mark, a small picture, its rooms, size, sill and head, leaves or panes, glass and how it opens. For quotes and orders |
| `<name>-cabinet-list.pdf`, `.png` and `.csv` | With a kitchen or furniture written as a list of units: every cabinet with a mark, its size, doors, drawers and colour, and the lengths of worktop, splashback and plinth. For quotes and orders |
| `<name>-services.dxf`, `.pdf` and `.png` | The sockets, switches and water points on those walls, for plans that give them a height |
| `<name>-elevations.dxf`, `.pdf` and `.png` | The same kitchens and furniture from the front, wall by wall, with sizes and the marks of the cabinet list. The DXF is 1:1 in mm and has the A3 sheets as layouts |
| `<name>-wall-finishes.pdf`, `.png` and `.csv` | For a plan with `wall_finishes`: each finish with its room, heights and area |
| With several floors | One drawing, sheet and sales plan for each floor, with the floor's name at the end. The schedule covers the whole building |
| `*-360.html` with `--pano-tour` | 360° tour: a panorama of every room, joined at the doors |
| `renders/gallery.html` with `--render` or `--panorama` | Offline gallery alongside PNG stills and 360° JPEGs |
| `<name>-model.glb` | With `--glb`, or **Export 3D ↓** in the editor: the finished model for Blender, SketchUp and other 3D programs |
| `<name>-tour.html` | The tour, all in one file. Send it, host it or double-click it. Works offline and asks no other website for anything |
| `<name>-packet.html` | With `--packet`, a single client presentation with measured plans, areas, furniture, photos, Live 3D and review |
| `<name>-review.html` | With `--review`: the same tour, plus comment pins and sign-off |
| `check-against-original.png` | Tracing check, only with `reference` |

## What the build checks for you

It stops when:
- a written dimension does not match the positions you entered
- a room size does not match its shape, or a room lies outside the building
- a setting, furniture type or room name is misspelled

It warns when a room cannot be reached on foot or overlaps a wall, and when stairs are steep or blocked.

## Rules worth keeping

- Put `~` before any room side that was scaled from an image, so it is shown as approximate.
- Mark furniture that is not on the client's plan with `added: true`. It stays off the CAD drawing. The sales plan shows it.
- Downlights are placed automatically, spaced to the size of each room. `lighting: {ceiling: tracks}`, `cove` or `none`
  changes that for the whole plan. To design the lights, use `fittings` (track, pendant, downlight, panel, cove,
  aircon, led_ceiling, floating); the starter file shows each one. For a ceiling without tiles it can also hold what hangs in the open: `duct`,
  `pipe` and `tray`, and an aircon with `drop`. Once you write `fittings`, list the lights too, because nothing is placed
  automatically any more.
- Set the look with `palette` and `sun`, and lift a dark room with `brightness`. The starter file explains them.
- Set the firm's name, logo and disclaimer once on Studio's **Projects** page. They appear on the A3 sheet, the schedules, the
  tour and the client packet of every project without details of its own, also when you run `build.py`. They are kept in
  `Documents/DraftTour/firm/`, or in `.firm` inside the folder given with `--projects`.
- For one project, choose **Project details** in the editor, or fill in `brand` in its plan. That project then uses only its own details,
  never a mix of the two. A logo is a PNG, JPEG or WebP inside the project folder. The DXF title block gets the firm name and
  disclaimer as text.
- "Check all sizes on site before building or ordering." is printed on the sheets and the schedules, also beside a disclaimer.
  Turn it off in the same two places, or with `site_check: false` under `brand`.
- List every assumption in `notes`. Visitors see them under "What is assumed".

- Give a room its own `ceiling` when it is higher, lower or sloped, or when it is open to the floor above. The starter file
  shows each form. The overall model cuts the walls at the floor's `ceiling`, so you see the shape when you walk inside.

## Limits

- A ceiling of your own has one slope, or two that meet in a ridge in the middle. With `ceiling: roof` it has as many as the roof. Windows
  above the floor's own `ceiling` are left out, but for those of dormers.
- With baked light, sun through the upper windows of a double-height room does not reach its floor.
- Curved walls are made of short straight pieces.
- A railing is straight between its points, and a balcony is level with its floor, without a step or a drain. The editor's
  3D view opens the roof over the walls around a room that is open to the sky. The tour keeps it on them.
- Spiral stairs are round, with one post in the middle. Lifts have one door, on the same side on every floor. Both
  are read from drawings, not from scans. Folding doors can be written with `fold: true`.
- Dormers and roof windows open only into rooms with `ceiling: roof`. Nothing checks yet whether tall furniture fits under a slope, so look at it in the walk.
  A pool on a floor stands on it: it is not sunk into it.
- The sales plan is drawn from above with flat symbols and plain colours. It is not a rendered picture: a 3D model is
  shown as the symbol of its kind, and a material as its colour.
- In CAD, stretching a dimension updates the mm but not the feet and inches. Change `plan.yaml` and rebuild instead.

## Where things are

- `projects/`: the examples. `_starter` is the example that new projects copy. `lagoon-apartment` and
  `reef-house` are the live demos.
- `docs/`: the pictures above and the live demo. After a change, build both demos and copy
  `lagoon-apartment-tour.html` to `docs/index.html` and `reef-house-tour.html` to `docs/house.html`.
- `drafttour/`: the shared code. A change here reaches a project the next time it is built.
  - `dxf.py` reads CAD drawings, `dwg.py` has a DWG converted first, `pdf.py` draws the pages of a PDF and `pdf_lines.py` reads their lines. Run the tests with `.venv/bin/python -m unittest discover tests`
  - `model.py` reads and checks the plan, `stairs.py` works out the steps, `lifts.py` the shafts, `cad.py` draws it, `web.py` writes the tour
  - `doors.py` works out sliding and folding doors, and doors in partitions; `editor/walk.js` and `editor/shape.js` have the same sums
  - `viewer/doors.js` opens and closes the leaves in the walkthrough
  - `outside.py` works out the roof, the garden and the pools, `siteplan.py` puts them on a sheet, and `viewer/outside.js` draws them in 3D.
    `viewer/ground` has the photo textures, from [Poly Haven](https://polyhaven.com) (CC0). `ground.json` there names each one and who made it, and `tools/ground.py` makes them.
    `viewer/photos` has the photo finishes in the same way, made by `tools/photofinish.py` and read by `photofinish.py`.
    `editor/garden.js` is their dialog. `levels.py` works out raised ground, steps and low walls. `editor/outsideshape.js` and `editor/gardenlevels.js` have the same sums as `outside.py` and `levels.py`, with `editor/regions.js` for the shapes:
    change both together, `tests/test_outside.py` compares them. `editor/outsideview.js` shows them in the editor
  - `editor.py` puts the editor into one page, and `editor/` has its scripts. A new script file there is loaded by itself, after
    the ones `editor.py` names and before `app.js`, so a new tool adds its file and is named in no list. A test of it that
    runs in Node is `tests/<name>.js`, started with `tests/editor.cjs <page> <name>`
  - `symbols.py` has the 2D furniture; `viewer/scene.js` has the 3D furniture (`MAKE`), materials and
    ceiling fittings. A new type needs both
  - `viewer/app.js` is the page itself, `bake/` runs Blender or Cycles, `vendor/` is the copy of three.js the bake uses (MIT)
  - `viewer/glb.js` writes the 3D model file from the scene of the tour. `glb/` runs it for `build.py`, and
    `editor/modelfile.js` for **Export 3D**
  - `library/` has the models of our own that come with the app. The 34 from Poly Haven that come with it too, and models
    beyond this starter set, are kept in [drafttour-assets](https://github.com/drafttour/drafttour-assets) with their credits.
    The [assets skill](.agents/skills/drafttour-assets/SKILL.md) tells an AI agent which model goes where
  - `mcp.py` lets an AI assistant work on the projects, over the Model Context Protocol. Its tools use what Studio and `build.py` use
  - `packs.py` keeps the models of a collection once on a computer, for every project there. `library/collections.json` names each
    of them with its size and checksum. See [Models that are kept once](#models-that-are-kept-once)

## Where projects are kept

Your projects are in `Documents/DraftTour/projects`, outside the program. You can update or replace the program without touching
them, and client plans cannot end up in its git repository. The folder is made with your first project.

DraftTour was called plan2tour until December 2026. If you have only the older folder `Documents/Plan2tour`, it stays in use, and
settings that start with `PLAN2TOUR_` still count.

- **Another place for good:** set `DRAFTTOUR_HOME` to a folder. Projects go into `projects` inside it, and
  [your studio's library](#place-3d-furniture) into `library`.
- **Another place for one command:** add `--projects some/folder`. The library is then `.library` inside that folder.
- **Projects from before**, still in the program's own `projects/` folder, keep working. Studio shows them too and offers to
  move them. If a project of the same name is already there, the moved one gets a number.
- On a Mac, the first start may ask whether Terminal may use your Documents folder. If it was refused, allow it under
  System Settings, Privacy & Security, Files and Folders.
- If Documents is kept in iCloud or another cloud, so are your projects. Choose another folder if client plans may not be there.

## Copies, files and other folders

**A copy under another name.** In the editor, choose the arrow beside **Save** (or **Save as…** in a wide window, Shift+Cmd+S or
Shift+Ctrl+S). The copy gets what is on screen and opens at once, and the project you had open stays as it was saved last. **Make a copy** on the
start screen does the same with the saved plan. The pictures, 3D models, room photos and realistic light that the plan uses come along. The
earlier versions, the built files and other files in the folder stay behind.

**A whole project as one file.** **Save as one file**, in the same window, or **Save as file** on the start screen, keeps the same things in one
file that ends in `.drafttour`. To open it on another computer, choose **Open a file…** on the start screen or drop it there. It
becomes a new project, and nothing you have is replaced. A plan from **Export YAML** opens the same way. It is only the plan, so room
photos are missing, and one with a logo or a 3D model of its own cannot be opened without them: use the project file for those. Models of a downloaded
[collection](#models-that-are-kept-once) are named in the plan and are not in the file.
The file is a zip: `plan.yaml` is in it, and `unzip` opens it.

**What is in a file.** Before a file becomes a project, Studio shows what it is: a picture of the home, its name, floors, rooms and size. Choose
**Open this project** or **Cancel**. In the Mac and Windows apps, project files have an icon of their own, and a double-click opens them in the app.

**The picture.** Studio makes a small picture of the lowest floor in 3D a few seconds after you save and stop working. The start screen shows
it, and it goes along in the project file. A project that was never opened in the editor shows its walls instead. Whoever has the file can see
the picture without opening the project. To leave it out, clear **Show a picture of the home on the Projects screen and in the file** in **Save as…**.
Studio keeps it as `drafttour-preview.jpg` in the project folder.

**A project in another folder.** **Open a folder…** on the start screen asks for the folder that has the `plan.yaml`, for example on an external
disk or in a client's folder. The project stays there and is saved there, and the start screen lists it with its address from then on. If
it is not found, because the disk is not connected, it stays in the list until you choose **Take off this list**, which deletes
nothing. The list is `.opened.json` in your projects folder. A team's server does not offer this, so that nobody reaches its
other folders; projects go there as a file.

## Models that are kept once

The 34 models from [Poly Haven](https://polyhaven.com) are a collection. DraftTour knows each of them by its checksum and needs
the file once on a computer, for every project there. A plan names such a model, for example `armchair`, and holds no copy of it.

- **The apps for Mac and Windows** and the team server's image have these models inside them and download nothing.
- **Run from the source code,** DraftTour downloads them once from [drafttour-assets](https://github.com/drafttour/drafttour-assets):
  when Studio starts, or when a build needs one. That is 16 MB and takes a few seconds. They are kept in
  `Documents/DraftTour/collections`. For another place, set `DRAFTTOUR_COLLECTIONS`.
- **Only the right file is used.** A file that is not exactly the one this version of DraftTour knows is refused, when it is
  downloaded and when it is read.
- **Without a connection,** a plain box of the model's size stands in for it, in the tour and in Studio's furniture list, and
  the plan's warnings say which models these are. Everything else works, and DraftTour tries again the next time it starts.
- **Before working without a connection,** start Studio once, or run `.venv/bin/python -m drafttour.packs`.
- **The tests need them** and take them the same way. To make an app or a server image, the build puts them inside it
  with `python -m drafttour.packs --into drafttour/library`.
- **To never download,** set `DRAFTTOUR_OFF=download`.

**More collections** are downloaded in the Library screen, as [Place 3D furniture](#place-3d-furniture) describes, or from a terminal:

    .venv/bin/python -m drafttour.packs --list         # what is offered, and what of it is on this computer
    .venv/bin/python -m drafttour.packs --get NAME     # download a whole collection

They are kept in the same place, each with its list and pictures beside its models. On a team server that place is on
the server, so one download serves everyone.

- **Your own address.** Collections are read from drafttour-assets on GitHub. To offer your own, lay a folder out the
  same way (a `collections.json`, and a folder for each collection with `library.json`, `models` and `pictures`) and set
  `DRAFTTOUR_ASSETS` to its `https://` address, or to the folder itself when every computer reaches it, such as a
  shared drive. DraftTour reads one address at a time.

## Run it for your team

One server can run Studio for the whole firm, so nobody else installs anything. You need a computer that stays on, with
[Docker](https://docs.docker.com/get-started/get-docker/), about 2 GB of disk and 4 GB of memory.

1. Get the program: `git clone https://github.com/orcamedia/drafttour.git`, then go into the folder `drafttour`.
2. Copy `docker/example.env` to `.env` and set `DRAFTTOUR_PASSWORD`, at least 10 characters.
3. Run `docker compose up -d --build`. The first time takes several minutes.
4. Open `http://` followed by the server's name or address and `:8080`, such as `http://192.168.1.20:8080`. Enter your name and
   the team password.

- **One person edits a project at a time.** Others see who it is. They can look around, build tours, save a copy or take over.
  A project is free again when its editor closes the page, or about three minutes after their computer goes to sleep.
- **Everyone with the password can open and change everything.** There are no separate rights yet. Names are typed in, not checked.
  Change the password in `.env` and run step 3 again to sign everybody out.
- **Data** is in the folder `data` beside the program: projects, backups, firm details and the studio's library of models. Copy
  that folder to back it up. To move your own projects in, copy the `projects`, `firm` and `library` folders from
  `Documents/DraftTour` into it before the first start.
- **Update:** `git pull`, then step 3 again. Open pages can go on and save afterwards.
- **Outside the office**, use a secure address, because without it the password can be read on the way. Point a domain name to the
  server, open ports 80 and 443, set `DRAFTTOUR_DOMAIN` and `DRAFTTOUR_PORT=127.0.0.1:8080` in `.env`, and run
  `docker compose --profile https up -d --build`. The certificate is made and renewed by itself. A VPN works too.
- **Not included:** Blender, so **Make realistic light** is off. Someone with Blender can run `build.py NAME --bake` on a copy of
  the project and put its `light` folder back. Publishing to GitHub, **View on headset**, Ollama and DWG files are not
  available either; save a DWG as DXF first.
- **Without Docker:** `DRAFTTOUR_PASSWORD='...' .venv/bin/python build.py --serve 8080` does the same on a computer where the program is
  installed.

## Make the Mac app

On a Mac with [uv](https://docs.astral.sh/uv/) and Apple's Command Line Tools (`xcode-select --install`):

    mac/build.sh            # for this Mac
    mac/build.sh x86_64     # for Intel Macs

The disk image, about 190 MB for Intel and 250 MB for Apple silicon, is written to `dist/`. It contains Python, the packages, Node, the renderers and the three examples. Only
files that are in git are put in, never your own projects, and the 34 models that are [kept once](#models-that-are-kept-once), which the
build takes from this computer or downloads. The app runs on macOS 14 or newer.

### Cycles without Blender

The apps for Apple silicon and for Windows draw their room pictures and work out realistic light with Cycles, the renderer of Blender, as a small program of its own.
`mac/build.sh` and `windows/build.ps1` make it the first time. To have it in a copy of the repository as well, make it yourself:

    mac/cycles.sh           # needs Xcode, CMake and Git LFS, and about 150 MB of downloads
    windows/cycles.ps1      # needs PowerShell 7, Visual Studio 2022 or newer with the C++ tools 14.44, CMake, Ninja and Git LFS, and about 350 MB of downloads

It goes to `dist/cycles/`, about 100 MB, where DraftTour finds it. `DRAFTTOUR_CYCLES` names one that is somewhere else. Blender still goes first
when it is installed, and the two give nearly the same picture and the same light. The one for Windows uses only the
processor, not a graphics card. On a Mac the program prepares itself for the graphics chip on the first use,
which takes up to a minute, once for pictures and once for light; the result is kept in `~/Library/Caches/DraftTour`.

Cycles has the Apache 2.0 licence and may be passed on with an app under any licence. The rest of Blender is under the GPL, so the scripts
leave its files out, put DraftTour's own sky and final colours in their place, and stop if a GPL file was used. The licences of
Cycles and its libraries are in `LICENSES.md` beside the program. It is not made for Intel Macs, because Blender no longer makes the
libraries for them.

**Signing:** with a **Developer ID Application** certificate in your keychain, the build signs the app with it. Without one it still builds,
and the app is meant for your own Mac. To give the app to others without a warning from macOS, let Apple check it too. Sign in
once, with an [app-specific password](https://support.apple.com/102654), and name the sign-in when you build:

    xcrun notarytool store-credentials drafttour
    NOTARY_PROFILE=drafttour mac/build.sh

macOS keeps the sign-in in your keychain. The check usually takes a few minutes, and Apple's answer is attached to the disk image.

`mac/DraftTour.swift` is the app itself: a window that starts `build.py --studio --app`, shows Studio in the web view of
macOS, which is Safari's engine, and stops it again. What Studio says is in `~/Library/Logs/DraftTour.log`.
Start the app with `DRAFTTOUR_INSPECT=1` in its environment to look at its pages with Safari's Web Inspector.

GitHub makes and tries the Intel app for every pull request: see `.github/workflows/mac.yml`. It has no certificate, so the app is not signed.
The app for Apple silicon is made and tried as well when that workflow is started by hand: on GitHub, **Actions**, **Mac**,
**Run workflow**, and the branch. It is not part of every pull request, because GitHub's Macs with Apple silicon are often not free
and a job that has waited 15 minutes for one is cancelled. Such a job can be run again from its page with **Re-run failed jobs**.
GitHub's Intel Macs have no graphics card, so the tour is not drawn in the app's window there. That is tried on Apple silicon only:
by the workflow started by hand, or on your own Mac with the two commands below.

To try the window as a person would, make an app that a script can drive, and run the script on it:

    mac/build.sh arm64 check
    .venv/bin/python tests/app_window.py /path/it/printed/DraftTour.app

It opens a project, chooses a file, downloads, opens a tour and sees that it draws the plan, and checks every question the app asks
before work is lost.
The window shows on your screen meanwhile. This app gets no disk image, because it is not for giving away.

## Make the Windows app

GitHub does this for every pull request: see `.github/workflows/windows.yml`. On a Windows computer with
[uv](https://docs.astral.sh/uv/), git, [Inno Setup 6](https://jrsoftware.org/isinfo.php) and a C++ compiler (g++ or clang++), run `windows/build.ps1` in
PowerShell 7. The installer is written to `dist/`.

`windows/DraftTour.cs` is the window, `DraftTour.iss` the installer. The window shows Studio with WebView2, which is the engine of
Microsoft Edge. The build downloads Microsoft's library for it, checks that it is the expected file, and puts it beside the app with its
licence. What Studio says is in `%LOCALAPPDATA%\DraftTour\log.txt`. Start the app with `DRAFTTOUR_INSPECT=1` in its environment to look
at its pages with the developer tools (F12).

The same script as on the Mac tries the window as a person would. It needs an app that a script can drive, beside the installed one:

    windows/build.ps1 -Check "$env:LOCALAPPDATA\Programs\DraftTour\DraftTour-check.exe"
    python tests/app_window.py "$env:LOCALAPPDATA\Programs\DraftTour\DraftTour-check.exe"

`windows/try.ps1` starts the installed app itself, and also once with Studio in the browser.

Where the Windows SDK is installed, the build also makes `DraftTour-<version>-store.msix`, the package for the Microsoft Store
(`windows/store.ps1`). It has the same app in it, and `windows/AppxManifest.xml` says what the Store has to know. The package is not signed, because
the Store signs it when it publishes it, so Windows does not install it by a double click. On GitHub, `windows/try-store.ps1` signs a copy with a
certificate made for that one trial, installs it and tries it. To publish a version, download **DraftTour-store** from the finished run of the
release, and upload the file in Partner Center. What this app keeps is in
`%LOCALAPPDATA%\Packages\<the package>\LocalCache\Local\DraftTour`, and goes when the app is removed. Projects stay in Documents.
The [privacy policy](docs/privacy.html) is the page the Store links to: keep it true when the app starts to use the internet for something new.
To try a finished Mac or Windows app from start to end, run `tests/packaged.py`.

## Make a release

1. On GitHub, open **Actions**, choose **Release**, then **Run workflow**. It runs every test, makes and tries the Windows app,
   and leaves a draft release with the Windows installer. That takes about 15 minutes. The version is the date in UTC, unless
   you give another.
2. On a Mac with the Developer ID certificate, run `mac/release.sh`. It makes both Mac apps from the commit of the draft, signs
   them, has Apple check them, tries them, and adds them to the draft. That takes about 12 minutes. Keep the Mac unlocked for
   the first half: macOS does not give out the sign-in for Apple while the screen is locked. See [signing](#make-the-mac-app)
   for what it needs.
3. Download each file from the draft and try it. Read the notes, then choose **Publish release**.

The notes begin with `.github/release-notes.md`, and GitHub adds the list of changes since the release before. Only people who can
write to the repository see a draft. Running the workflow again for the same version replaces the draft, so run `mac/release.sh` again
after it.

## Licence and credits

MIT, see [LICENSE](LICENSE). Copyright 2026 Orca Media Group.

Contributors: Ibrahim Areef, Hamdhoon W.

The Originals collection uses procedurally drawn geometry and solid colours. Run
`node drafttour/library/originals.cjs` from the repository root to rebuild its GLBs
and catalogue entries with the included Three.js library.

The original kit’s beds, sofas, wardrobe, nightstand, bar stool and kitchen units in `drafttour/library` were made for this kit by `make.py` in
that folder, with fabric and wood patterns from [Poly Haven](https://polyhaven.com). The models credited to individual artists in `models.json` come from Poly Haven, are kept in [drafttour-assets](https://github.com/drafttour/drafttour-assets/blob/main/poly-haven/CREDITS.md), and were made
lighter for the web. Everything from Poly Haven is [CC0](https://polyhaven.com/license), free for any use. Thanks to Amin, Caspian Fortune, James Ray Cock, John Malcolm, Jorge Camacho, Kirill Sannikov, Kuutti Siitonen, Mateusz Sadek, Oliver Harries, Patrik Pangerl, Rico Cilliers, Serhii Khromov, Tina, Ulan Cabanilla, Vibrant Nordic, and for the patterns colormass, Rico Cilliers and Jenelle van Heerden.

Includes [three.js](https://threejs.org) (MIT, `drafttour/vendor/LICENSE`) and the font
[Instrument Sans](https://github.com/Instrument/instrument-sans) (SIL Open Font License, `drafttour/vendor/instrument-sans/OFL.txt`). The letters of signs in
`drafttour/viewer/letters.json` are outlines of it, made by `tools/letters.py`, under the same licence. Parts of the
viewer's page and styling are adapted from the `floorplan-walkthrough` skill by Hamdhoon W, used with permission.

How the waves of the sea come in and run up a beach was written for DraftTour with ideas from [Cozywater](https://github.com/LeanEntropy/cozywater) by Ohad Barzilay (MIT).
