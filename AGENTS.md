# DraftTour: guide for AI agents

For any AI that works on this repository. `CLAUDE.md` and `GEMINI.md` only load this file, so write changes here.

DraftTour turns one text file, `plan.yaml`, into CAD sheets, schedules and an offline 3D tour. **Studio** is its local editor in
the browser. There are Mac and Windows apps around it. Python 3.12 or newer, and plain JavaScript without a build step.

**To make or change a floor plan, not the program:** follow [SKILL.md](SKILL.md) instead. It needs no change to the code.

## Start

    tools/setup.sh            # makes .venv with the packages, the test browser and the 34 starter models. Quick when all is there
    .venv/bin/python build.py _starter

On Windows use `.venv\Scripts\python`, and follow "Install" in the README instead of the script.

## Save time

- **Search, do not read whole:** `README.md` (3,200 lines), `tests/editor_browser.py` (8,700 lines), `drafttour/model.py`,
  `drafttour/dxf.py`, `drafttour/viewer/scene.js` and `drafttour/viewer/app.js`. Find the heading or name, then read around it.
- **Never open:** `docs/*.html` (built demos, up to 12 MB), `projects/*/light/` and `tests/projects/*/light/` (calculated light),
  `drafttour/vendor/` (three.js), `drafttour/languages/*.json` (41 languages; use `tools/texts.py`), and any `output/` folder.
- Many lines of code are long. Cut what a search prints, for example with `| cut -c1-200`.
- The first line of every Python file says what it is for: `head -3 drafttour/*.py` is a quick map.
- Run the one test that belongs to your change, not the whole suite. See below.

## Where things are

| To change | Look in | Test |
|---|---|---|
| What a plan may say, and its checks | `drafttour/model.py` | `tests.test_model` |
| Import of CAD drawings and PDFs | `dxf.py`, `dxf_stairs.py`, `dxf_spirals.py`, `dxf_lifts.py`, `dwg.py`, `pdf_lines.py` | `tests.test_dxf`, `tests.test_dxf_lifts`, `tests.test_import_accuracy`, `tests.test_pdf_lines` |
| The CAD sheets | `cad.py`, `symbols.py`, `elevations.py`, `sections.py`, `siteplan.py`, `salesplan.py` | `tests.test_dxf` reads the sheet of `cad.py` back; the others have a test of the same name |
| Lists and schedules | `schedule.py`, `openinglist.py`, `cabinetlist.py`, `gardenlist.py` | the test of the same name |
| The tour: data, page, 3D | `web.py`, `viewer/app.js`, `viewer/scene.js`, `viewer/things.js` | `tests.test_walkthrough`, `editor_browser` |
| Roof, garden, pools, sea | `outside.py`, `levels.py`, `pools.py`, `viewer/outside.js` | `tests.test_outside` |
| Building guidelines | `guidelines.py`, `editor/guidelines.js` | `tests.test_guidelines` |
| Kitchens and fitted furniture | `cabinets.py`, `parametric.py`, `joinery.py`, `editor/cabinetry.js` | `tests.test_cabinets`, `tests.test_cabinetry`, `tests.test_parametric` |
| Studio: the server | `studio.py`, `workspace.py`, `jobs.py`, `team.py` | `tests.test_studio`, `tests.test_workspace`, `tests.test_jobs`, `tests.test_team` |
| What an AI assistant can do with projects | `mcp.py` | `tests.test_mcp` |
| Project files and their picture | `workspace.py`, `editor/picture.js`, `editor/home.html` | `tests.test_project_files` |
| Studio: the editor | `editor/`, one file for each tool; `editor/app.js` is the frame | `tests.test_editor`, `editor_browser` |
| Calculated light and pictures | `bake/`, `render/` | `tests.test_lighting`, `tests.test_render` |
| Lamps, their beams and light files | `lights.py`, `lightfiles.py`, `editor/lightfile.js` | `tests.test_lights`, `tests.test_light_files` |
| Skirting | `skirting.py`, `editor/skirting.js` | `tests.test_skirting` |
| Furniture models | `models.py`, `packs.py`, `collection.py` | `tests.test_models`, `tests.test_packs`, `tests.test_collection` |
| The apps | `mac/`, `windows/` | made and tried on GitHub |

Files without a folder are in `drafttour/`; `viewer/`, `editor/`, `bake/` and `render/` are too. More is in the README under
"Where things are".

## Tests

    .venv/bin/python -m unittest tests.test_dxf                                          # one file
    .venv/bin/python -m unittest tests.test_dxf.Stairs                                   # one class
    PYTHONPATH=.:tests .venv/bin/python -m unittest editor_browser.EditorBrowser.test_mirror      # one browser test

- `grep -n "def test_" tests/editor_browser.py | grep <word>` finds a browser test.
- The whole suite takes 45 minutes or more on a small machine. Leave it to GitHub, which runs it on Windows for each pull request.
- Node is needed for the tests of the editor and the tour.
- A browser test that runs out of time on a busy computer is run again by itself before anything is changed for it.
- Say which tests you ran, and which you did not.

## Rules of the code

- **Two copies of the same sums.** The editor works without Python, so stairs, lifts, doors, the garden and the cabinets are worked out
  both in `drafttour/*.py` and in `drafttour/editor/*.js`. Change both. Tests compare them.
- **The editor's scripts share one scope.** A name used in one `editor/*.js` cannot be used again in another. Ids in
  `editor/index.html` are unique. A new script there is loaded by itself.
- **A new setting in the plan** raises the version: `VERSIONS` in `ids.py`, `PLAN_SCHEMA` in `editor/ids.js`, the list in the README,
  then `python tools/format.py --write`.
- **Number fields** in the editor carry `data-mm`, or are named in `PLAIN` in `tests/test_units.py`.
- **New texts in the tour** need all languages. `tools/texts.py` says how. Texts in Studio may wait in English.
- **Windows:** write paths with `.as_posix()`, and open text files with `encoding='utf-8'`.
- **Existing plans keep their look.** A new feature must not change a plan that does not use it, or its calculated light becomes out of date.
- Sizes are in mm, x to the right and d down the page.
- Match the style around you: short names, few comments, and plain English in every message a person reads.

## Rules of the project

- Work on a branch and open a pull request. Do not merge or publish a release unless the person asks for it.
- This repository is public. Never commit a client's plan, name, photo or drawing. Projects belong in the person's own folder;
  git ignores `projects/*` but for the three examples.
- Models beyond the starter set go in [drafttour-assets](https://github.com/drafttour/drafttour-assets), only with a licence of CC0 or CC BY, or your own
  work. Read the [assets skill](.agents/skills/drafttour-assets/SKILL.md) first.
- Do not build `docs/*.html` again unless the demos are the task.
- When a change can be seen by users, change the README in the same pull request.

## Skills

Read the file when the task fits. They work for any agent.

| Task | File |
|---|---|
| Make a tour from a floor plan | [SKILL.md](SKILL.md) |
| Import a PDF, DXF or DWG, and correct it | [import](.agents/skills/drafttour-import/SKILL.md) |
| Furnish rooms from a brief | [layout](.agents/skills/drafttour-layout/SKILL.md) |
| Design a room or a home well | [design](.agents/skills/drafttour-design/SKILL.md) |
| Design a garden, a terrace or a pool area | [landscape](.agents/skills/drafttour-landscape/SKILL.md) |
| Kitchens, wardrobes and furniture to size | [cabinetry](.agents/skills/drafttour-cabinetry/SKILL.md) |
| Check and improve a layout | [review](.agents/skills/drafttour-review/SKILL.md) |
| Add, move or find 3D models | [assets](.agents/skills/drafttour-assets/SKILL.md) |
