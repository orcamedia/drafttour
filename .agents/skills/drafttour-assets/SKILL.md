---
name: drafttour-assets
description: Where DraftTour's 3D models and other large assets live. Use before adding, moving, deleting or looking for a model, a texture or a collection of them in this repository, or when a task needs more furniture than the starter set has.
---

# DraftTour's models are in two places

## The starter set, in this repository

`drafttour/library` holds the models that come with the app, and `models.json` lists them. They work without internet, and the examples, the tests and the installers use them.

- Our own models are made by `drafttour/library/originals.cjs` and `drafttour/library/make.py`. A new model of ours for the starter set is added there, when the user asks for one.
- 34 models come from Poly Haven. `models.json` names the maker of each. `drafttour/library/collections.json` names the size and checksum of each file, at one exact version of drafttour-assets.

## Everything else, in drafttour-assets

<https://github.com/drafttour/drafttour-assets> holds models beyond the starter set, as libraries in the format of the studio library (`drafttour/collection.py`): `library.json`, `models/<id>.glb`, `pictures/<id>.webp`.

- Its `poly-haven` library has the 34 Poly Haven models, the same files as here, each with its page, maker and licence.
- To work on it, clone it beside this checkout: `git clone https://github.com/drafttour/drafttour-assets`. Its own skill, `.agents/skills/drafttour-assets/SKILL.md` there, says how to add and check a model.

## Rules

- Do not add a downloaded model, a texture collection or any other large asset to this repository. Add it to drafttour-assets. If the task seems to need it here, say so and ask.
- Do not delete the 34 Poly Haven models from `drafttour/library` unless the user asks for it. DraftTour can take them from drafttour-assets where they are not in that folder (`drafttour/packs.py`), but the builds of the apps and the tests on GitHub may still expect them there.
- A model that goes into either place needs a licence that lets anyone use, change and pass it on, and its maker and source written down. Nothing bought, and nothing that belongs to a studio or a client.
- A Poly Haven model is the same file in both places, and a test fails when one here differs from `collections.json`. A published model does not change: a better version gets a new name. To add one, add it in drafttour-assets first, run `python tools/check.py --write` there, then add it to `models.json` and to `collections.json` here, with the new version of drafttour-assets in the address.
