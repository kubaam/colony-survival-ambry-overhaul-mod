# Hemp 1.16.0: state and next step

Branch `hemp-1.16`. Not released and not installed in the live game.

## Done
- `render/era.py`, `render/erabuild.py`: five strains, products, live rosin, four researches, quest, own tab.
- `mod/src/Hemp.cs`: strain menu in the command tool, grow boxes. `Buildings.cs`: CBD oil.
- Server test `test/HempTest.cs` and the regression `test/Test.cs` pass.

## Open
1. **Looks: rejected by the owner.** Flowers read as eggs on bare stalks, painted (baked) shading looks bad, the target is hyperreal.
2. `test/HempLive.cs` passes (planting, leaf, harvest, workshop). It used to pick the field nearest the banner, which in the owner's world is dead: its box `[339:167:711]-[343:167:715]` lies one block underground, so no farmer comes. The test now takes the nearest field that holds a crop. Run it with 330 seconds.
3. Then: build, install once the game is closed (back up to `world_backups/`), release.

## Detailed plant (client add-on), 2026-12-28
- `render/hempreal.py` writes one ripe plant (Gorilla Glue, about 200,000 triangles: too many for whole fields, cut after the look is agreed) and a 2K sheet; `mod/client/HempLook.cs` swaps `Mesh`, `Material` and `MeshUV2` of the game's `WorldRenderer.MeshedBlockListRenderer`. In the test copy the log says "hemp 1 of 1 plants detailed".
- **Not yet seen in the game.** Photos of the test copy show no block models at all, the game's own included, with the old add-on too. Tried without effect: waiting for the client to enter the world, teleporting again, at least 8 rendered frames. The game hands models over only when `PlayerCamera.lastRenderFrame` is the frame before (`ShouldSubmitImmediateDraws`). The photo tools carry these attempts; they are unproven.
- Only a Blender preview exists (scratchpad `prev.py`), not shown to the owner as the game.
- Something tall near the banner of the owner's world throws a large shadow on the photo stage: move the stage before taking the picture to show.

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
