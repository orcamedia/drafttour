---
name: drafttour-assets
description: Where DraftTour's 3D models and other large assets live. Use before adding, moving, deleting or looking for a model, a texture or a collection of them in this repository, or when a task needs more furniture than the starter set has.
---

# DraftTour's models are in two places

## The starter set, in this repository

`models.json` in `drafttour/library` lists the models that come with the app. They work without internet in the installed apps, and the examples, the tests and the installers use them.

- Our own models are made by `drafttour/library/originals.cjs` and `drafttour/library/make.py`. A new model of ours for the starter set is added there, when the user asks for one.
- The README's picture of the starter models, `docs/library.webp`, is kept up to date by `drafttour/library/picture.py`: its first lines say how to add the tile of a new model.
- 34 models come from Poly Haven. Their files are not in this repository: `drafttour/library/collections.json` names the size and checksum of each, at one exact version of drafttour-assets, and `drafttour/packs.py` keeps them once on a computer. To get them, start Studio once or run `python -m drafttour.packs`. In a test, ask `models.find('armchair', None)` for the file; do not build a path into `drafttour/library`.

## Everything else, in drafttour-assets

<https://github.com/drafttour/drafttour-assets> holds models beyond the starter set, as libraries in the format of the studio library (`drafttour/collection.py`): `library.json`, `models/<id>.glb`, `pictures/<id>.webp`.

- Its `poly-haven` library has the 34 Poly Haven models that the app takes from it, each with its page, maker and licence.
- Its `collections.json` lists every library. The Library screen of Studio reads it and offers each one as a collection to download (`packs.offered`, `packs.download`). A downloaded collection is kept once on a computer, beside the 34, and a plan names its models `collection/id`: nothing is copied into a project. A new collection there needs no change here.
- For a test or a trial, set `DRAFTTOUR_ASSETS` to a folder laid out the same way, and `DRAFTTOUR_COLLECTIONS` to a temporary folder, so that nothing is downloaded into the real one. `tests/test_packs.py` (class `Offered`) shows how.
- To work on it, clone it beside this checkout: `git clone https://github.com/drafttour/drafttour-assets`. Its own skill, `.agents/skills/drafttour-assets/SKILL.md` there, says how to add and check a model.

## Rules

- Do not add a downloaded model, a texture collection or any other large asset to this repository. Add it to drafttour-assets. If the task seems to need it here, say so and ask.
- Do not add the 34 Poly Haven models, or any other model of a collection, to `drafttour/library` again. A test fails when git tracks one.
- Do not make a feature copy a model of a collection into a project. A plan links to it by name. Only the studio's own library (`models/<id>.glb`) copies.
- A model that goes into either place needs a licence that lets anyone use, change and pass it on, and its maker and source written down. Nothing bought, and nothing that belongs to a studio or a client.
- A published model does not change: a better version gets a new name. To add a model of a collection to the starter set, add it in drafttour-assets first, run `python tools/check.py --write` there, then add it to `models.json` and to `collections.json` here, with the new version of drafttour-assets in the address.
