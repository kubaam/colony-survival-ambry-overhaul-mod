# Draws the models of the town into render/town: the sheet, two levels of detail and the crate the server sends. build.py puts them into the mod.
set -e; cd "${AMBRY_WORK:?set AMBRY_WORK to the repository root}"; O="$AMBRY_WORK/render/town"; mkdir -p "$O"
python render/town_tex.py "$O"
"${BLENDER:-/c/Program Files/Blender Foundation/Blender 5.3/blender.exe}" -b --python-exit-code 1 -P render/town.py -- "$(cygpath -m "$O")" > "$O/town.log" 2>&1 || { tail -5 "$O/town.log"; exit 1; }
grep -c MODEL "$O/town.log"
