# Hemp 1.16.0: state and next step

**Installed in the owner's game on 2026-12-28 (1.16.0, commit 92a78e2 and later data), not released on GitHub.** World and version 1.15.0 are in `world_backups/`. All tests pass: Test 45, HempTest 35, HempLive 11, Live, clientsetup 8; the people smoother ran over 29,000 models without a crash.
Next: realistic workers (`render/human.py`, plan in `render/people.tsv`, three appearances for every job), first the look, then the game, then all jobs. The living people must stay near 100 MB together.

Branch `hemp-1.16`.

## Done
- `render/era.py`, `render/erabuild.py`: five strains, products, live rosin, four researches, quest, own tab.
- `mod/src/Hemp.cs`: strain menu in the command tool, grow boxes. `Buildings.cs`: CBD oil.
- Server test `test/HempTest.cs` and the regression `test/Test.cs` pass.

## Open
1. **Looks: the owner has not seen the new hemp in the game yet.** Everything below was judged in Blender only.
2. See in the game: plants, both stations in all four rotations, the crafter at the bench (are tray and dish on the right sides? he fits only the two long sides), the farmer in the field, the icons.
3. `test/HempLive.cs` passed before the new models (planting, leaf, harvest, workshop). It used to pick the field nearest the banner, which in the owner's world is dead: its box `[339:167:711]-[343:167:715]` lies one block underground, so no farmer comes. The test now takes the nearest field that holds a crop. Run it with 400 seconds.
4. Then: install once the game is closed (back up to `world_backups/`), release.

## Hemp files, 2026-12-28
- `render/hempreal.py`: five strains in four stages, detailed and plain, and their sheet. The game's own field hemp uses Charlotte's Web (stages 1 and 3).
- `render/hempitems.py`: 16 item icons, rendered in one start of Blender by `erabuild.py`.
- `render/hempstation.py`: workshop and grow box, detailed and plain, their sheet and icons. The bench top is at .50, because the crafter's clip needs it. The clip brings the lever, the snips and the finished joint; do not model them on the bench.
- `render/workclips.py` `WHOLE`: complete work clips of the crafter and the farmer; `python render/workclips.py` checks feet, reach and loop.
- After a change of `hempreal.py` run `erabuild.py` and `mod/make.sh` together: sheet, plain and detailed models must come from one version.

## Detailed plant (client add-on), 2026-12-28
- `mod/client/HempLook.cs` swaps `Mesh`, `Material` and `MeshUV2` of the game's `WorldRenderer.MeshedBlockListRenderer` for the detailed models of plants and stations.
- Seen in the game on 2026-12-28 (test copy, `test/photo.sh` then `run.sh Photo.cs 600`). The owner has the picture next to real plants and has not answered yet.
- Why photos showed no block models: the game puts the camera back to the middle of its parent every frame and picks the models to draw from there, and with culling switched off the model renderer gets an empty map of visible chunks. `PhotoClient.cs` now gives the camera a parent at the place of the picture and leaves culling on; `Photo.cs` waits for the client's `in_world` file before it teleports. All cameras of `cams.txt` work now.
- Asked by the owner on 2026-12-28: real size, at most 2 blocks tall, growth in stages, no flowers at once. Plan: four stages (seedling, leafy bush, early flower, ripe).
- Something tall near the banner of the owner's world throws a large shadow on the photo stage: move the stage before taking the picture to show.

## Right from the first moment (owner, 2026-12-28)
Everything must look right at once. `HempLook.Preload()` reads the detailed models already in the main menu, one file a frame, and `BestPicture.cs` sets the picture quality to maximum once (never the draw distance). Keep both when changing the client; new models for the add-on must be read by `Preload()` too.

## Colours in the game against Blender, measured on photos of 2026-12-28 04:27
The game's light and picture grading wash the sheet out: flowers that are mid green in the Blender preview come out pale yellow-green and separate calyxes lose their contrast. Compare `D:/Temp/claude/s/355745458175/scratchpad/s7.png` (Blender) with `v_bud.png`, `v_ripe.png`, `v_row.png` in the same folder (game). So the sheet's flower and leaf greens must be darker, bluer and more saturated than what looks right in Blender, calyxes need clearly different tints from one another and a dark core between them, and gloss must stay low.

## Facts about the client, measured in the game
- Block models: UV from the mesh is used (`s`/`t` in PLY, `TEXCOORD_0` in GLB), texture chosen by the type's `sideall`, vertex colours multiply it.
- `customData.useNormalMap` and `useHeightMap` work; the height map gives strong relief.
- No alpha cutout in the game's model shader; `Universal Render Pipeline/Lit` exists but its cutout variant is stripped. Outlines must be geometry.
- Texture arrays are 256 px at the best quality setting. The importer gives every face its own normal (flat shading), at most 65,000 vertices.
- The client add-on (`mod/client`) can go past both limits: clone the material from `TerrainMaterial.GetMeshesMaterial()`, give it its own 2K texture arrays, and swap mesh and material of the hemp renderers. Players without the add-on see the server version. Untested idea.
- Models share a budget of indices per frame: 100 million at the highest detail setting, 10 million at the next one. A chunk full of plants counts whole.

## Direction for the plant
Bushy plant with many leaves, mostly green. Long flowers along the upper third of every stem, built from many small separate calyxes, sugar leaves and pistils. Textures hold colour only, no painted light or shadow. The serrated leaves (`leaflet` in `render/hempart.py`) work well in the game and are worth keeping.

## Tools
- `test/photo.sh`, `test/Photo.cs`, `test/PhotoClient.cs`: pictures from a copy of the game. Only the first camera in `cams.txt` shows models. Never publish pictures of the owner's world.
- Rebuilding the ignored `render/` folders from the installed mod: see the project memory; clips come from `render/anim.py`.
