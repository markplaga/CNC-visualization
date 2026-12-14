# Little Light Oven

A 3D toy-oven baking game. Pick a recipe, drag the right jars into the bowl,
stir, slide the pan through the light-bulb oven, take it out when it's golden,
then decorate it.

## Controls

- **Mouse / touch**: drag jars and the pan, circle over the bowl to stir, tap the cake to add toppings. Tapping works for most steps too.
- **Hand tracking**: press *Hand tracking*, allow the camera, point with your index finger and pinch thumb and finger to grab or press buttons. Uses MediaPipe Hand Landmarker, which runs in the browser. Needs a page served over https or localhost with camera access (the claude.ai artifact preview blocks the camera).

## Running

```bash
cd toy-oven && python3 -m http.server 8000   # open http://localhost:8000
```

## Blender model

`blender/build_oven.py` builds the oven, pan and bowl in Blender and exports
`oven.glb` (open it in Blender: File > Import > glTF 2.0) and `oven.json`
(the same scene as embedded glTF, which the game loads).

```bash
blender -b -P blender/build_oven.py      # or: pip install bpy && python blender/build_oven.py
```

Keep the object names (Body, Window, Dial, DialMark, Indicator, SlotIn, SlotOut, Pan, Bowl): the game looks them up.
