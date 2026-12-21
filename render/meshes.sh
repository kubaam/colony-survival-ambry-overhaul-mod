cd "${AMBRY_WORK:?set AMBRY_WORK to the repository root}"
B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"; P=()
for k in 0 1 2; do "$B" -b --python render/furniture.py -- $AMBRY_WORK/render/mesh $k 3 > mesh$k.log 2>&1 & P+=($!); done; for p in "${P[@]}"; do wait $p; done
grep -hE "MESHES|Error" mesh?.log | cut -c1-420; find render/mesh -type f | wc -l; du -sh render/mesh | cut -f1
O="${CS_GAME:?set CS_GAME to the Colony Survival folder}/gamedata/meshes"; N="$AMBRY_WORK/render/mesh"; F=(); for n in bed3.glb deco/bunkbedred.glb stove.ply researcherworkdesk.ply; do F+=("$O/$n"); done; for n in bed3.glb deco/bunkbedred.glb stove.ply researcherworkdesk.ply kiln.ply grindstone.ply merchanthub2.glb bookcase3.ply meshes_fence/fencemiddlex.ply meshes_doorsingle/$(ls "$N/meshes_doorsingle" | head -1) banner__0.ply sapling__0.ply; do F+=("$N/$n"); done
"$B" -b --python render/meshview.py -- $AMBRY_WORK/render/m1.png 4 "${F[@]}" 2>&1 | grep -iE "error|Saved"
