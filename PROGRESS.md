# Ambry Colonists 1.17.0: state and next step

**1.17.0 is installed in the owner's game and released on GitHub (2026-12-29).** The worlds and 1.16.0 are in `world_backups/`. Guide for friends: `docs/INSTALL.md`. People, cloth, ground, trees, surfaces, water and town are in one build: Test 45, HempTest 35, HempLive 11, Live and clientsetup without a failure. ZIP 323 MB, mod folder 496 MB; a player without the mod loads 293 MB. Median frame at 2560x1440: land 9 ms, lake 10, woods 10, berry field 12, town 14, whole town from above 17; three runs of the same build differ by up to a third. Leaving and rejoining (six times) keeps every part; walking into three blocks of water and a forester's cut of a planted birch are shown. **Open:** the player still walks on the cubes (feet up to 0.67 m below and 0.58 m above the drawn ground on steep banks), grass blades can be missing for some seconds after a jump, a cut of a large wild tree, joining a different server in the same process.

**All 76 jobs have realistic people since commit 8dd5403** (228 appearances, `render/crew.py`). Tested in the test copy only: Test 45, HempTest 35, HempLive 11, no crash. Not installed. Since then: no forearm deeper than 30 mm in any trunk, both hands on rod, fork and shovel, closed skirts, clean necklines, a plain sleeping pose, clothes of its own for every job (`render/people.tsv`), and shirts that stay under the vest when an arm goes up (`tucked` in `render/human.py`). The back edge of men's vests is clean in the game (eight jobs photographed). Men wear six modern haircuts and no ponytails (`Clipped` in `render/human.py`; checked in a separate game copy: all 228 people built, living people 100.2 MB, HempTest passed, Test passed on its second run; the first run had 10 failures on a busy PC, cause not traced). **After pulling this, rebuild the men with `render/crew.py` before `mod/build.py`.** Weak spots: very light side parts and light buzz cuts look a little like a cap up close. Open: with a raised arm the armhole shows a gap, because the vest has no lining; stripes and checks blur into blotches, because they are painted on the vertices of a coarse mesh; `test/Jobs.cs` can report a false ok after a job that timed out. Every job is photographed at work with `test/Jobs.cs`. That build: living people 102.6 MB, clips 39.4 MB; Test 45, HempTest 35, HempLive 11, Live passed. HempLive's "hemp crafter works" can fail when the PC is busy and the server ticks slowly: the crafter needs 232 s, the test looks at 290 s; run it again.

**Clean cloth on clothes (`render/weave.py`):** stripes, checks and bands are cut into the mesh as sharp faces instead of colours blurred between corners, and vest armholes have a lining. Shown in the test copy for 10 of 76 jobs, with the old men's hair: Test 45, HempTest 35, living people 102.1 MB of 103. **Open:** build all people and clips again with haircuts and cloth together, then repeat crew.py, the size check and the tests. Known remains: vests stand off the shoulder, trim of off-shoulder blouses (tailor_f2, jeweller_f1, tabulator_f2) is torn at the armpit, patterns bend at a raised arm.

**Smooth ground (`mod/client/SmoothGround.cs`, `mod/client/shader/`):** natural ground is drawn as rolling slopes with rock on steep parts; dug holes, tunnels and walls keep the shape of the game. `shader/ground.py` builds `ambryground.bundle` from the shader of the installed game, so the bundle and the DLL must always be shipped together; the bundle is not in the repository. A corner moves up or down only: the height over any spot follows from the top of its column, steps of up to two blocks vanish, a step of three or more is a wall and stays upright and sharp. Layers of earth and rock run into each other on such walls. After an error the look of the game comes back by itself. Checked in its own game copy only: digging, tunnel, cave, night, draw distance 1024, forced error. **Open:** a natural cliff of three blocks (about 1 in 14 000 steps in the test world) is drawn as a wall; the corners of an overhang stay square; crops on a slope can stand on a small hump; torches light less by day in the open. `test/ground.sh` checks that the ground is closed and walks over it.

**Walking on the slopes (`mod/client/Stride.cs`):** the body keeps the cubes and collisions of the game, so walls, falls and what the server hears do not change; it climbs one-block steps of natural ground by itself and the eye follows the drawn height. Built steps still need a jump. Other players are drawn on the slope as well. **Open:** a second real player, split screen and vehicles not checked.

**Real trees (`mod/client/Trees.cs`, `mod/client/shader/trees.py`, `render/leaves.py`):** tree, bush and hedge blocks are drawn as trunks, limbs, twigs and leaves; the blocks themselves stay. `render/leaves/trees.gz` (10 MB, not in the repository) is made with `blender -b --factory-startup -P render/leaves.py -- render render/leaves/tex`, then `python render/leaves.py pack render/leaves/tex render/leaves/trees.gz`. Cost at 2560x1440 against the cubes: +1.05 ms in dense wood, +0.06 landscape, +0.18 town (busy PC). After an error the cubes come back. **Open:** a real forester's cut, sapling growth, night light and cherry trees not checked.

**Photo-scanned surfaces (`mod/client/PhotoSurfaces.cs`, `render/surfaces.py`):** 24 surfaces from 22 CC0 scans of Poly Haven (`render/surfaces_credits.md`) on 42 blocks, drawn by the add-on only: the server does not send them, players without the mod folder keep the old textures. `render/surfaces/surfaces.bin` (59 MB) and the downloaded scans in `render/surfaces/src` are not in the repository; rebuild with `python render/surfaces.py render/surfaces/src mod/AmbryColonists/textures/albedo render/surfaces/surfaces.bin`. Ground, trees and surfaces ran together in the test copy on 2026-12-29: eight views fine, no error. **Open:** frame time of the three together on an idle PC; dark rock patches on green hills; coal hard to see in shade.

**Real water (`mod/client/RealWater.cs`, `mod/client/shader/water.py`):** reflections, clear shallows, waves, wet shore and foam, own look under water; `ambrywaves.png` comes from `shader/waves.py`. Shown in a test copy with ground, trees and surfaces at seven times of day; +1.33 ms at the lake, +0.62 ms at the shore. After an error the water of the game comes back. **Open:** fog, caves, waterfalls, shores without sand; reflections can end in straight edges when looking down.

**New town models (`render/town.sh`, `render/town.py`, `HempLook.cs`):** bed, crate, all red roof pieces, guard's post, furnace, crossbow, torches, anvil, strongbox, tool cart and scroll shelves are detailed models on one sheet; `render/town` is not in the repository. The crate is a mesh of the server too (75 KB), so it needs `render/town/crate.ply`. No measurable rise of frame time in three town views. **Open:** blue, straw and plank roofs and steel and copper strongboxes keep the old look. `erabuild.py` needs scipy, which the installed Python 3.13 no longer has: the crate entry was added to `render/era/overrides.json` by hand, exactly as the script writes it.

**Installed in the owner's game on 2026-12-28 (1.16.0, commit 92a78e2 and later data), not released on GitHub.** World and version 1.15.0 are in `world_backups/`. All tests pass: Test 45, HempTest 35, HempLive 11, Live, clientsetup 8; the people smoother ran over 29,000 models without a crash.
Next: the owner looks at the six converted jobs, then all 76 are produced (see "Realistic people").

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

## Realistic people, 2026-12-28 (installed only in the test copy)
- Done for hempfarmer, hempworker, chestmaker, coppersmith, bowguard and miner; every other job keeps its old people. One command makes the rest:
  `CS_GAME=<game> HUMAN_ASSETS=<MPFB data> python render/crew.py`, then `mod/build.py` (or `mod/make.sh`).
- `render/human.py` builds a person, `render/things.py` holds what they carry and how real hands take it, `render/crew.py` runs production, clips and checks, `render/skeleton.json` holds the joints. Results go to `render/people/` (ignored).
- All people of one sex have the same joints (`warp` in human.py), so they share clips. All women are 1.77 m, all men 1.80 m.
- **Exactly 64 bones.** The client finds a bone in its animation picture with a 16-bit float; with 70 bones it read a little beside it and tools flew out of the hands. Blender pictures cannot show this, only the game.
- Names carry a sex by colonist id, so the four looks m1 m2 f1 f2 stay; where the second one of a sex is missing, ColonistVariants.cs shows the first.
- Bodies for the ragdoll: `corpse` in human.py, 16 bones, a triangle over two bones written for both. Players keep the old model and share the clip `dead` with them.
- `anim.planted` used to let feet sink 8 cm in deep squats, because it ignored that the knee sits in front of the leg; fixed for old and new people.
- `test/Jobs.cs` photographs people at work, a dozen jobs per start of the game; `scene.txt` and `cams.txt` are described at its top.
- `render/people.tsv` is the table the people are built from, one row each; edit it and run `crew.py <job>`. Columns: outfit (the cut), main, second and accent colour (names of `PAINT` in `render/outfits.py`, with pale_, deep_ or dark_ in front), material (weaves and stains), hair style, hair colour, face, belt (one of `BELTS`), extras (small personal things). Reading it checks that two jobs with the same cut never share a main colour and that no job has two women with the same hair style.
- 64 bones are still the limit: since the clavicle got an in-between bone, the shoulder has three instead of four. Old models and new clips do not mix, so after a change in `joints` all people have to be built again.
- Joining: a friend without the mod loads 289 MB (1.15.0: 244 MB). While they load, their game sends nothing, and the server drops everybody who is silent for `NetworkTimeoutSeconds` (30). PatientServer.cs holds that back for `Patience`. With 300 s a line of 6 Mbit/s was dropped after 330 s, with 1.15.0 too; with 1800 s it joined after 398 s. A client that closes is removed in the same second. Friends who come through the Steam relay instead of an address get at most 512 KiB/s (`NetworkSteam.SetupConfig`), about 9.5 minutes.
- `test/Photo.cs`: `place`, `visit` (with `kill` or `shoot`) take pictures of several jobs in one run.
