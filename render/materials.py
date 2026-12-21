"""What every part of every block mesh is made of, chosen by eye from the labelled sheets (sheets.py), never guessed from its colour.

TABLE: name pattern -> "default  group=material  group=material@new colour"; groups are the numbers shown on the sheets (groups.json).
"""
import json
import os
import re

MATS = ['wood', 'timber', 'bark', 'endgrain', 'brick', 'masonry', 'stone', 'plaster', 'clay', 'metal', 'plate', 'cloth', 'leather',
        'thatch', 'tile', 'soil', 'glow', 'soot', 'smooth', 'plant']

TABLE = [
    # workplaces with fire and metal
    (r'^furnace', 'brick@9a5138 1=soot 2=metal 3=timber'),
    (r'^blastfurnace', 'plate@7d8288 1=masonry@8d8378 2=brick@9a5138 3=metal@5a5e64 4=soot'),
    (r'^bloomery', 'clay@a8664a 3=soot 4=metal 5=metal 6=timber'),
    (r'^kiln', 'brick@a65a3e 2=timber 3=metal 4=timber 5=metal'),
    (r'^glassblower', 'masonry@85837f 2=metal 3=soot'),
    (r'^stove', 'plate@45484b 1=metal 2=metal@b06a3c 3=smooth'),
    (r'^firepit', 'masonry 2=soot 3=metal'),
    (r'^bronzeanvil', 'metal@b0783a 0=bark 2=endgrain'),
    (r'^jewellerbench', 'metal@8e9298 0=metal@d0a040 3=timber 4=metal 5=metal'),
    (r'^metallathe', 'metal 2=metal@c8923e 5=metal'),
    (r'^bombearly', 'plate 1=stone 2=smooth 3=smooth'),
    (r'^bombfusedelay', 'metal'),
    (r'^shapedcharge', 'plate 2=smooth 3=smooth'),
    (r'^trap(loaded|loading|unloaded)', 'plate 1=metal 2=soot'),
    (r'^bronzelockbox', 'plate@b0783a 2=metal 3=metal'),
    (r'^steellockbox', 'plate 2=metal'),
    (r'^copperlockbox', 'wood 1=plate@b5683c 2=plate@b5683c'),
    (r'^lantern', 'metal 1=glow'),
    (r'^waterpump', 'metal'),
    # rails and lifts
    (r'^elevatorgateway', 'timber 0=metal 3=metal 4=metal 5=smooth'),
    (r'^elevatorshaft', 'timber 2=metal'),
    (r'^elevatorhorizontalgateway', 'metal 0=timber 1=wood 2=wood 5=smooth'),
    (r'^elevatorhorizontalshaft4way', 'metal 1=timber'),
    (r'^elevatorhorizontal', 'metal 0=timber 5=metal'),
    # stone
    (r'^stonestair', 'masonry'),
    (r'^slinger', 'stone'),
    (r'^stonemasonworkbench', 'stone 3=metal 4=metal 6=timber'),
    (r'^(pillar|architrave)|^corbel', 'stone'),
    (r'^crownmoulding', 'plaster'),
    (r'^deco/statue(farmer|monster)', 'stone 2=metal'),
    (r'^deco/statuevictory', 'stone 2=metal@a8763a 3=metal@a8763a'),
    (r'^failsafe3', 'stone 2=metal'),
    (r'^sanctifiertable', 'masonry 1=stone 2=smooth 3=cloth 4=metal'),
    # benches
    (r'^alarmbell', 'timber 0=stone 2=metal 3=stone'),
    (r'^alchemisttable', 'wood 2=smooth 3=smooth 4=smooth 5=smooth 6=smooth 8=smooth'),
    (r'^archer', 'leather 1=smooth 2=timber 3=smooth'),
    (r'^artisttable', 'smooth 0=wood 1=wood 2=cloth 4=metal 6=timber'),
    (r'^beehive', 'wood 1=thatch 2=soot'),
    (r'^bookcase', 'leather 0=wood 1=wood 2=wood 3=wood'),
    (r'^chestmaker', 'smooth 0=wood 1=timber 2=cloth 3=metal 6=timber'),
    (r'^chickencoop', 'wood 3=soot 4=smooth'),
    (r'^compostingbin', 'wood 0=soil 2=timber'),
    (r'^cottonengine', 'wood 2=metal 3=timber 4=cloth 5=metal'),
    (r'^crossbow', 'metal 1=timber 2=smooth'),
    (r'^dyer', 'smooth 0=wood 1=timber 2=cloth 3=cloth 4=cloth 6=cloth 8=wood'),
    (r'^engineerbench', 'wood 4=metal 5=timber 6=timber 7=metal'),
    (r'^failsafe', 'cloth 1=timber 2=timber'),
    (r'^fisherman', 'timber'),
    (r'^fletcherbench', 'timber 0=stone 2=leather 4=smooth'),
    (r'^goldenstatue|^outpostbanner', 'cloth 2=timber'),
    (r'^banner', 'cloth 2=timber'),
    (r'^grenadelauncherguard', 'timber 2=metal 3=metal'),
    (r'^grindstone', 'wood 1=stone 3=stone'),
    (r'^guardhandcannon', 'metal 1=timber'),
    (r'^guardmusket', 'timber 2=metal'),
    (r'^gunsmith', 'metal 0=masonry@8d8880 1=wood 4=timber'),
    (r'^jobblockcrafteradvanced', 'timber 0=stone 1=wood 3=wood 4=metal 5=leather 6=metal'),
    (r'^jobblockcrafter', 'timber 0=wood 1=stone 2=metal 6=metal'),
    (r'^merchanthub\.', 'wood 1=metal 2=metal 3=smooth 4=metal 5=metal'),
    (r'^minerjob', 'wood 1=metal 2=timber 3=soot'),
    (r'^npcshop\.', 'wood 1=cloth'),
    (r'^papermakersmould', 'wood 0=timber 1=timber 2=smooth 3=metal 4=metal 5=metal 8=smooth'),
    (r'^poisonguard', 'timber 2=clay 3=soot'),
    (r'^potterystation', 'clay 1=stone 2=wood 3=wood 4=soot'),
    (r'^printingpress', 'wood 0=timber 3=smooth 4=metal'),
    (r'^researcherworkdesk', 'leather 0=wood 1=wood 3=smooth'),
    (r'^ropemakersworkbench', 'wood 2=metal 3=metal'),
    (r'^scribedesk', 'wood 2=smooth 3=smooth 4=leather'),
    (r'^scrollshelf0', 'wood'),
    (r'^scrollshelf', 'wood 2=smooth'),
    (r'^signroof', 'wood 2=metal'),
    (r'^splittingstump', 'bark 1=endgrain 2=metal'),
    (r'^statisticsboard', 'wood 2=smooth'),
    (r'^tabulator', 'smooth 0=wood 1=wood 3=metal'),
    (r'^tailorshop', 'smooth 0=wood 1=wood 2=cloth 3=cloth 4=timber 5=cloth 6=timber'),
    (r'^tannersbench', 'timber 2=wood 3=leather'),
    (r'^toolshop\.', 'wood 1=masonry 2=cloth 3=metal 4=timber'),
    (r'^watergatherer', 'wood 2=smooth'),
    (r'^wisteriajob', 'wood 2=smooth'),
    (r'^workbench', 'wood 3=metal 4=timber'),
    (r'^writerdesk', 'wood 1=smooth'),
    (r'^torch', 'timber 1=metal 2=thatch'),
    (r'^torchy', 'timber 1=thatch'),
    # boxes with plants
    (r'^wallflowerbox', 'plant 0=clay 1=clay 2=soil'),
    (r'^groundflowerbox', 'plant 0=clay 3=clay 6=soil 8=clay'),
    (r'^wisteriaplant', 'plant 0=wood 3=soil 4=plant 5=timber'),
    (r'stage\d|^berrybush|^sapling', 'plant'),
    # furniture of the deco set
    (r'^bed\.', 'wood 1=cloth 2=cloth'),
    (r'^bed3\.', 'wood 0=cloth 1=cloth'),
    (r'^deco/bed3red', 'wood 0=cloth #72221c=cloth'),
    (r'^deco/bed3', 'wood 0=cloth 2=cloth'),
    (r'^deco/bunkbed', 'cloth 0=wood 3=wood 5=wood'),
    (r'^deco/basicchair', 'timber 1=cloth 2=cloth'),
    (r'^deco/(deskfull|fancychair)', 'wood 1=leather'),
    (r'^deco/foods', 'smooth 0=clay 1=clay'),
    (r'^deco/goods', 'smooth 0=leather 3=stone 7=timber'),
    (r'^deco/items', 'smooth'),
    (r'^deco/table\.', 'wood 2=metal@a8763a'),
    (r'^deco/tools', 'timber 0=metal 2=metal 5=metal'),
    (r'^huntingtrophy', 'smooth 5=wood'),
    (r'^merchanthub2', 'smooth 0=cloth 1=timber 2=cloth 5=wood 6=metal 12=timber'),
    (r'^npcshop2', 'smooth 0=cloth 1=wood 2=cloth 3=timber 7=cloth'),
    (r'^toolshop2', 'timber 0=wood 1=wood 4=metal 6=metal 7=smooth'),
    # building parts
    (r'^meshes_door', 'wood purple=metal'),
    (r'^meshes_(fence|window)', 'timber'),
    (r'^meshes_roof(blue)?/', 'tile white=plaster orange=timber'),
    (r'^meshes_roofplanks', 'wood white=plaster'),
    (r'^meshes_roofstraw', 'thatch white=plaster dark=timber'),
    (r'', 'wood'),                                             # signs, crates, stairs, shelves: seen to be wooden
]

GROUPS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../groups.json')))
TRAITS = {                                                     # building parts come in many colours, so they go by look
    'purple': lambda r, g, b: g < b - 4 and g < r and max(r, g, b) < 180 and r - b < 40,
    'white': lambda r, g, b: min(r, g, b) > 180,
    'orange': lambda r, g, b: r - b > 50 and g - b > 22,
    'dark': lambda r, g, b: max(r, g, b) < 115,
}


def rule(name):
    """(default, {group or trait: (material, new colour or None)}) for a mesh."""
    words = next(text for pattern, text in TABLE if re.search(pattern, name)).split()
    part = lambda w: (w.split('@')[0], tuple(int(w.split('@')[1][i:i + 2], 16) / 255 for i in (0, 2, 4)) if '@' in w else None)
    special = {k: part(v) for k, v in (w.split('=') for w in words[1:])}
    for m, _ in (part(words[0]), *special.values()):
        assert m in MATS, (name, m)
    return part(words[0]), special


def material(name, rgb):
    """(material, new colour, main colour of the group) of a vertex colour given in sRGB 0..1."""
    default, special = rule(name)
    v = [round(x * 255) for x in rgb]
    best, main, near = None, None, None
    for i, colours in enumerate(GROUPS[name]):
        for h in colours:
            d = sum(abs(int(h[k * 2:k * 2 + 2], 16) - v[k]) for k in range(3))
            if best is None or d < best[0]:
                near, best, main = '#' + h, (d, i), [int(colours[0][k * 2:k * 2 + 2], 16) / 255 for k in range(3)]
    found = special.get(near) or special.get(str(best[1])) or next((special[t] for t, test in TRAITS.items() if t in special and test(*v)), default)
    return (*found, main)
