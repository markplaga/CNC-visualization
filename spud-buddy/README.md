# Spud Buddy 2.0

An original plug-in potato toy, modelled entirely in Blender with Python. Every piece has a peg, the potato has a matching socket for each one, and you can swap any part.

![Hero](renders/hero_classic.png)

## What's in the box (32 pieces)

| Slot | Pieces |
|---|---|
| Potato | Russet Spud, Sweet Spud (lumpy displaced body with procedural skin, peg sockets) |
| Eyes | Goggle Eyes, Sleepy Eyes (lidded, with lashes) |
| Nose | Carrot Nose, Berry Nose |
| Mouth | Gap-Tooth Grin, Whoa Mouth, Handlebar Mustache |
| Ears | Pointy Ears, Headphones (with boom mic) |
| Arms | Bendy Arms, Waving Arms (mittens, cuffs) |
| Feet | Sneakers, Rain Boots |
| Hats | Pom-Pom Beanie, Propeller Cap, Chef's Toque, Wizard Hat, Royal Crown, Horned Helmet |
| Eyewear | Round Specs (glass lenses), Star Shades |
| Neckwear | Polka Bow Tie, Knit Scarf |
| Pins | Daisy Pin, Sheriff Star |
| Back | Explorer Backpack, Hero Cape |
| In hand | Party Balloon, Swirl Lollipop, Magic Wand |

![Kit](renders/parts_kit.png)
![Lineup](renders/lineup.png)

## Files

- `build_spud_buddy.py`: the whole model, built procedurally. Rerunning it regenerates everything.
- `spud_buddy.blend`: master parts, the assembled toy with every piece plugged in, the lineup, the kit layout, lights and camera.
- `viewer/`: a three.js "Build-a-Spud" page. It loads `spud_buddy.glb`, which holds every piece in its plugged-in position, and lets you swap parts per slot, pick presets or shuffle.
- `renders/`: Cycles renders of the hero shot, the lineup and the parts kit.

## Rebuild

```bash
pip install bpy                    # Blender as a Python module (5.x)
python3 build_spud_buddy.py        # model + GLB + renders + .blend  (~15 min CPU)
python3 build_spud_buddy.py --no-render          # model + GLB + .blend only (~30 s)
python3 build_spud_buddy.py out/ --samples 32    # quicker renders to another folder
# or inside Blender:  blender -b -P build_spud_buddy.py -- --no-render
```

To open the viewer locally, run `cd viewer && python3 -m http.server`, then open http://localhost:8000.

Adding a part means writing a `make_*()` function that builds it facing −Y (face parts, peg along +Y) or +Z (hats, peg along −Z), then calling `reg(slot, key, label, obj, placements)`. Placement on the lumpy potato is found by ray-casting against the body, so new parts sit flush on its surface.
