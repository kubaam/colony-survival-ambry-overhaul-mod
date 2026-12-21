"""The industrial age: everything new lives in this one table. Writes the game's JSON files, meshes and icons to `render/era`.

Order of play: steam -> concrete -> electricity -> chemistry -> modern defence -> power tools -> appliances -> world fairs."""
import json, math, os, sys
import numpy as np
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = 'ambry'                                                    # prefix of every new block, item, recipe and research
TAB = 'ambryera'                                               # own tab in the stockpile

# key: (Czech, English, what it is for CZ, EN)
ITEMS = {
    'steelpipe': ('Ocelová trubka', 'Steel Pipe', 'Díl do parních strojů a zbraní. Vyrábí Strojník.', 'Part of steam engines and guns. Made by the Machinist.'),
    'steamengine': ('Parní stroj', 'Steam Engine', 'Pohání betonárku i elektrodílnu. Vyrábí Strojník.', 'Drives the concrete mixer and the electric workshop. Made by the Machinist.'),
    'cement': ('Cement', 'Cement', 'Základ betonu. Vyrábí Betonář z kamene a jílu.', 'Base of concrete. Made by the Concrete Worker from stone and clay.'),
    'copperwire': ('Měděný drát', 'Copper Wire', 'Do žárovek a elektromotorů. Vyrábí Elektrikář.', 'For light bulbs and electric motors. Made by the Electrician.'),
    'lightbulb': ('Žárovka', 'Light Bulb', 'Do elektrických světel a spotřebičů. Vyrábí Elektrikář.', 'For electric lights and appliances. Made by the Electrician.'),
    'electricmotor': ('Elektromotor', 'Electric Motor', 'Do nářadí a spotřebičů. Vyrábí Elektrikář.', 'For tools and appliances. Made by the Electrician.'),
    'battery': ('Baterie', 'Battery', 'Do elektrického nářadí a rádia. Vyrábí Elektrikář.', 'For power tools and radios. Made by the Electrician.'),
    'plastic': ('Plast', 'Plastic', 'Na nářadí, zbraně a spotřebiče. Vyrábí Chemik z koksu a minerálního oleje.', 'For tools, guns and appliances. Made by the Chemist from cokes and mineral oil.'),
    'rifleammo': ('Puškové náboje', 'Rifle Rounds', 'Střelivo Střelců i Kulometčíků. Vyrábí Zbrojíř.', 'Ammunition of Riflemen and Machine Gunners. Made by the Armourer.'),
    'rifle': ('Opakovací puška', 'Repeating Rifle', 'Výzbroj Střelce; můžeš s ní střílet i ty. Vyrábí Zbrojíř.', 'Weapon of the Rifleman; you can fire it too. Made by the Armourer.'),
    'machinegun': ('Kulomet', 'Machine Gun', 'Výzbroj Kulometčíka. Vyrábí Zbrojíř.', 'Weapon of the Machine Gunner. Made by the Armourer.'),
    'powertools': ('Elektrické nářadí', 'Power Tools', 'Nejrychlejší nářadí: 2× rychlejší než ocelové. Kolonisté si ho berou sami. Vyrábí Elektrikář.', 'The fastest tools: twice the speed of steel. Colonists take them on their own. Made by the Electrician.'),
}
# key: (Czech, English, use CZ, use EN)
# Things for every age of the colony, made at workplaces the game already has. They sit in the game's own stockpile tabs.
MEALS = {                                                      # ... and the food points of one portion
    'cabbagesoup': ('Zelňačka', 'Cabbage Soup', 'Levné teplé jídlo. Vaří se na ohništi ze zelí.', 'Cheap warm food. Cooked at the fire pit from cabbage.', 3),
    'fishstew': ('Rybí guláš', 'Fish Stew', 'Syté jídlo z ryb a zelí. Vaří Kuchař.', 'Filling food of fish and cabbage. Made by the Cook.', 4),
    'meatpie': ('Masový koláč', 'Meat Pie', 'Vydatné jídlo z masa, mouky a zelí. Peče Kuchař.', 'Hearty food of meat, flour and cabbage. Baked by the Cook.', 6),
    'berrypie': ('Borůvkový koláč', 'Berry Pie', 'Sladké jídlo z mouky a bobulí. Peče Kuchař.', 'Sweet food of flour and berries. Baked by the Cook.', 5),
}
HOME = {                                                       # full blocks
    'cobbleroad': ('Dlážděná cesta', 'Cobbled Road', 'Kolonisté po ní chodí rychleji. Vyrábí Kameník ze sutě.', 'Colonists walk faster on it. Made by the Stonemason from rubble.'),
    'timberframe': ('Hrázděná stěna', 'Timber Frame', 'Světlá stěna s trámy na domky. Vyrábí Dřevorubec.', 'Pale wall with beams for houses. Made by the Woodcutter.'),
    'checkerfloor': ('Šachovnicová podlaha', 'Checkered Floor', 'Podlaha do síní a obchodů. Vyrábí Kameník.', 'Floor for halls and shops. Made by the Stonemason.'),
    'carpetred': ('Červený koberec', 'Red Carpet', 'Blok s kobercem, chodí se po něm rychleji. Vyrábí Krejčí.', 'Carpeted block, colonists walk faster on it. Made by the Tailor.'),
    'hedge': ('Živý plot', 'Hedge', 'Hustý zelený plot do zahrad a k cestám. Vyrábí Kompostář.', 'Dense green fence for gardens and roads. Made by the Composter.'),
}
DECOR = {
    'gardenbench': ('Lavička', 'Garden Bench', 'Ozdoba na náves a k cestám. Vyrábí Dřevorubec.', 'For squares and roads. Made by the Woodcutter.'),
    'flowerpot': ('Květináč', 'Flower Pot', 'Ozdoba k domu, kupec ji vykoupí. Vyrábí Hrnčíř.', 'For the house; the merchant buys it. Made by the Potter.'),
    'barrel': ('Sud', 'Barrel', 'Ozdoba ke skladu, kupec ji vykoupí. Vyrábí Dřevorubec.', 'For the storehouse; the merchant buys it. Made by the Woodcutter.'),
    'autocrossbow': ('Automatická kuše', 'Automatic Crossbow', 'Střílí sama na 18 bloků, bez kolonisty. Bere měděné šípy ze skladu. Vyrábí Šípař.', 'Shoots by itself up to 18 blocks, needs no colonist. Takes copper arrows from the stockpile. Made by the Fletcher.'),
    'infirmary': ('Ošetřovna', 'Infirmary', 'Léčí kolonisty i hráče do 12 bloků. Vyrábí Krejčí.', 'Heals colonists and players within 12 blocks. Made by the Tailor.'),
    'weaponrack': ('Stojan na zbraně', 'Weapon Rack', 'Stráže do 6 bloků dávají o 25 % větší zranění. Vyrábí Kovotepec mědi.', 'Guards within 6 blocks deal 25% more damage. Made by the Coppersmith.'),
    'toolcart': ('Nářaďový vozík', 'Tool Cart', 'Dílny do 6 bloků mají 15% šanci na kus navíc. Vyrábí Kovotepec mědi.', 'Workshops within 6 blocks have a 15% chance of an extra product. Made by the Coppersmith.'),
    'travelstone': ('Cestovní kámen', 'Travel Stone', 'Postav aspoň dva. Pravým klikem na jeden se přesuneš k jinému. Vyrábí Kameník.', 'Place at least two. Right-click one to travel to another. Made by the Stonemason.'),
    'signpost': ('Rozcestník', 'Signpost', 'Ozdoba ke křižovatkám. Vyrábí Dřevorubec.', 'For crossroads. Made by the Woodcutter.'),
    'woodpile': ('Hranice dřeva', 'Wood Pile', 'Ozdoba ke kamnům a chalupám. Vyrábí Dřevorubec.', 'For stoves and cottages. Made by the Woodcutter.'),
    'scarecrow': ('Strašák', 'Scarecrow', 'Pole do 10 bloků dají při sklizni o 20 % víc. Vyrábí Krejčí.', 'Fields within 10 blocks yield 20% more. Made by the Tailor.'),
    'marketstall': ('Tržní stánek', 'Market Stall', 'Každé ráno vydělá 3 body, nejvýš 5 stánků. Vyrábí Krejčí.', 'Earns 3 points every morning, 5 stalls at most. Made by the Tailor.'),
    'trophy': ('Trofej z výzvy', 'Challenge Trophy', 'Za výzvu splněnou beze ztrát. Nedá se vyrobit, jen vybojovat.', 'For a challenge passed without losses. It can only be won, never made.'),
    'wonderwell': ('Div: Studna přání', 'Wonder: Wishing Well', 'První div kolonie. Staví ho Stavitel dílen.', 'The first wonder of the colony. Made by the Job Block Crafter.'),
    'wonderfountain': ('Div: Měděná kašna', 'Wonder: Copper Fountain', 'Druhý div kolonie. Staví ho Stavitel dílen.', 'The second wonder of the colony. Made by the Job Block Crafter.'),
    'wonderstatue': ('Div: Zlatý zakladatel', 'Wonder: Golden Founder', 'Třetí div kolonie. Staví ho Stavitel dílen.', 'The third wonder of the colony. Made by the Job Block Crafter.'),
    'wonderclock': ('Div: Ocelový orloj', 'Wonder: Steel Clock', 'Čtvrtý div kolonie. Staví ho Pokročilý stavitel dílen.', 'The fourth wonder of the colony. Made by the Advanced Job Block Crafter.'),
    'streetlamp': ('Pouliční lampa', 'Street Lamp', 'Teplé světlo s velkým dosahem na cesty a hradby. Vyrábí Kovotepec mědi.', 'Warm light with a long range for roads and walls. Made by the Coppersmith.'),
}
BLOCKS = {
    'concrete': ('Beton', 'Concrete', 'Pevný stavební blok. Vyrábí Betonář.', 'Strong building block. Made by the Concrete Worker.'),
    'concretedark': ('Tmavý beton', 'Dark Concrete', 'Stavební blok. Vyrábí Betonář.', 'Building block. Made by the Concrete Worker.'),
    'concretepanel': ('Betonový panel', 'Concrete Panel', 'Panel se spárou, vhodný na moderní fasády. Vyrábí Betonář.', 'Jointed panel for modern facades. Made by the Concrete Worker.'),
    'asphalt': ('Asfalt', 'Asphalt', 'Silnice: kolonisté po něm chodí rychleji. Vyrábí Betonář.', 'Road surface: colonists walk faster on it. Made by the Concrete Worker.'),
    'tileswhite': ('Bílý obklad', 'White Tiles', 'Obklad do kuchyní a laboratoří. Vyrábí Betonář.', 'Tiles for kitchens and laboratories. Made by the Concrete Worker.'),
    'steelplate': ('Ocelový plát', 'Steel Plate', 'Nýtovaný stavební blok. Vyrábí Strojník.', 'Riveted building block. Made by the Machinist.'),
    'ceilinglight': ('Zářivkový blok', 'Light Panel', 'Elektrické světlo s bílým jasem a velkým dosahem. Vyrábí Elektrikář.', 'Electric light with a bright white glow and long range. Made by the Electrician.'),
}
# workstations: key: (block CZ, EN, job CZ, EN, use CZ, EN)
SHOPS = {
    'machineshop': ('Strojírna', 'Machine Shop', 'Strojník', 'Machinist', 'machinist', 'Pracoviště Strojníka: trubky, parní stroje, ocelové pláty.', 'Workplace of the Machinist: pipes, steam engines, steel plates.'),
    'concretemixer': ('Betonárka', 'Concrete Mixer', 'Betonář', 'Concrete Worker', 'concreteworker', 'Pracoviště Betonáře: cement, beton, asfalt, obklady.', 'Workplace of the Concrete Worker: cement, concrete, asphalt, tiles.'),
    'electricshop': ('Elektrodílna', 'Electric Workshop', 'Elektrikář', 'Electrician', 'electrician', 'Pracoviště Elektrikáře: dráty, žárovky, motory, baterie, nářadí, spotřebiče.', 'Workplace of the Electrician: wires, bulbs, motors, batteries, tools, appliances.'),
    'chemlab': ('Chemická laboratoř', 'Chemical Laboratory', 'Chemik', 'Chemist', 'chemist', 'Pracoviště Chemika: plasty.', 'Workplace of the Chemist: plastics.'),
    'armoury': ('Zbrojovka', 'Arms Factory', 'Zbrojíř', 'Armourer', 'armourer', 'Pracoviště Zbrojíře: pušky, kulomety, náboje a stanoviště stráží.', 'Workplace of the Armourer: rifles, machine guns, rounds and guard posts.'),
}
# furniture: rotatable things to place and to sell
GOODS = {
    'radio': ('Rádio', 'Radio', 'Ozdoba do domu, kupec ho vykoupí za body. Vyrábí Elektrikář.', 'Furniture; the merchant buys it for points. Made by the Electrician.'),
    'fridge': ('Lednice', 'Refrigerator', 'Ozdoba do kuchyně, kupec ji vykoupí za body. Vyrábí Elektrikář.', 'Kitchen furniture; the merchant buys it for points. Made by the Electrician.'),
    'television': ('Televize', 'Television', 'Nejdražší zboží pro kupce. Vyrábí Elektrikář.', 'The most valuable goods for the merchant. Made by the Electrician.'),
}
# guards: key: (npc, CZ, EN, sleep, damage, cooldown, range, use CZ, EN)
GUARDS = {
    'riflemanday': ('Denní Střelec', 'Day Rifleman', 'Night', 900, 4.0, 34), 'riflemannight': ('Noční Střelec', 'Night Rifleman', 'Day', 900, 4.0, 34),
    'gunnerday': ('Denní Kulometčík', 'Day Machine Gunner', 'Night', 700, 2.0, 30), 'gunnernight': ('Noční Kulometčík', 'Night Machine Gunner', 'Day', 700, 2.0, 30),
}
# npc type: (outfit in jobkit, Czech, English)
NPCS = {v[4]: (v[4], v[2], v[3]) for v in SHOPS.values()} | {k: ('rifleman' if 'rifle' in k else 'gunner', v[0], v[1]) for k, v in GUARDS.items()}

# research, one clear line: key: (CZ, EN, text CZ, text EN, points, items, after, icon)
SCIENCE = [
    ('steam', '1. Pára', '1. Steam', 'Začátek průmyslové éry. Odemkne Strojírnu, trubky, parní stroj a ocelové pláty.', 'Start of the industrial age. Unlocks the Machine Shop, pipes, the steam engine and steel plates.', 12000, {'bookofknowledge': 60, 'chestresource': 30, 'steelparts': 20, 'metalgear': 20}, ['pipliz.lathe'], 'steamengine'),
    ('concrete', '2. Beton', '2. Concrete', 'Odemkne Betonárku, cement, beton, panely, asfalt a obklady.', 'Unlocks the Concrete Mixer, cement, concrete, panels, asphalt and tiles.', 15000, {'bookofknowledge': 80, 'chestresource': 40, P + 'steamengine': 5}, ['steam'], 'concrete'),
    ('electricity', '3. Elektřina', '3. Electricity', 'Odemkne Elektrodílnu, dráty, žárovky, motory a zářivkové bloky.', 'Unlocks the Electric Workshop, wires, bulbs, motors and light panels.', 20000, {'bookofknowledge': 100, 'chestresource': 50, P + 'steamengine': 10, P + 'cement': 100}, ['concrete'], 'lightbulb'),
    ('chemistry', '4. Chemie', '4. Chemistry', 'Odemkne Chemickou laboratoř, plast a baterie.', 'Unlocks the Chemical Laboratory, plastic and batteries.', 25000, {'bookofknowledge': 120, 'chestresource': 60, P + 'electricmotor': 10, P + 'lightbulb': 20}, ['electricity'], 'plastic'),
    ('modernarms', '5. Moderní zbraně', '5. Modern Arms', 'Odemkne Zbrojovku, opakovací pušku, náboje a stanoviště Střelce.', 'Unlocks the Arms Factory, the repeating rifle, rounds and the Rifleman post.', 30000, {'bookofknowledge': 140, 'chestresource': 70, P + 'steelpipe': 50, P + 'plastic': 50}, ['chemistry', 'pipliz.musket'], 'rifle'),
    ('machineguns', '6. Kulomety', '6. Machine Guns', 'Odemkne kulomet a stanoviště Kulometčíka, nejsilnější obranu ve hře.', 'Unlocks the machine gun and the Machine Gunner post, the strongest defence in the game.', 40000, {'chestresource': 90, 'chestluxury': 20, P + 'rifle': 10, P + 'rifleammo': 500}, ['modernarms'], 'machinegun'),
    ('powertools', '7. Elektrické nářadí', '7. Power Tools', 'Odemkne elektrické nářadí: všichni kolonisté s ním pracují 2× rychleji než s ocelovým.', 'Unlocks power tools: colonists work twice as fast as with steel tools.', 45000, {'chestresource': 100, 'chestluxury': 30, P + 'electricmotor': 50, P + 'battery': 50}, ['chemistry'], 'powertools'),
    ('appliances', '8. Spotřebiče', '8. Appliances', 'Odemkne rádio, lednici a televizi: ozdoby domu a nejlepší zboží pro kupce.', 'Unlocks the radio, refrigerator and television: furniture and the best goods for the merchant.', 50000, {'chestresource': 120, 'chestluxury': 40, P + 'lightbulb': 100, P + 'plastic': 200}, ['powertools'], 'radio'),
]
FAIRS = 5                                                      # world fairs: each raises the price of appliances
for i in range(1, FAIRS + 1):
    SCIENCE.append((f'fair{i}', f'{8 + i}. Světová výstava {i}', f'{8 + i}. World Fair {i}', f'Kupec zaplatí za spotřebiče o {i * 20} % víc než na začátku.', f'The merchant pays {i * 20} % more for appliances than at the start.',
                    50000 + 25000 * i, {'chestresource': 150 * i, 'chestluxury': 50 * i, P + 'radio': 20 * i, P + 'television': 10 * i}, ['appliances' if i == 1 else f'fair{i - 1}'], 'television'))

# recipes: job: [(result, amount, seconds, limit, {ingredients}, research)]
A = P
RECIPES = {
    'pipliz.firepit': [('cabbagesoup', 2, 40, 50, {'cabbage': 8, 'potwater': 1, 'planks': 1}, 'pipliz.porridge')],
    'pipliz.cook': [
        ('fishstew', 3, 55, 50, {'rawfish': 4, 'cabbage': 4, 'potwater': 1, 'firewood': 1}, 'pipliz.cook'),
        ('meatpie', 3, 70, 50, {'rawmeat': 1, 'potflour': 1, 'cabbage': 3, 'firewood': 1}, 'pipliz.bread'),
        ('berrypie', 3, 60, 50, {'berry': 8, 'potflour': 1, 'firewood': 1}, 'pipliz.bread')],
    'pipliz.fletcher': [('autocrossbow', 1, 120, 5, {'planks': 10, 'copperingot': 8, 'bow': 1}, 'pipliz.archery')],
    'pipliz.stonemason': [('travelstone', 1, 150, 2, {'stonerubble': 20, 'copperingot': 5}, 'pipliz.stonemason'), ('checkerfloor', 4, 60, 10, {'stonerubble': 4, 'clay': 2}, 'pipliz.stonemason'), ('cobbleroad', 5, 60, 20, {'stonerubble': 5}, 'pipliz.stonemason')],
    'pipliz.woodcutter': [
        ('timberframe', 4, 50, 5, {'planks': 3, 'clay': 2}, 'pipliz.furnace'),
        ('signpost', 1, 50, 2, {'planks': 3}, 'pipliz.furnace'),
        ('woodpile', 1, 40, 2, {'firewood': 6}, 'pipliz.furnace'),
        ('gardenbench', 1, 60, 3, {'planks': 4}, 'pipliz.furnace'),
        ('barrel', 1, 60, 3, {'planks': 5}, 'pipliz.furnace')],
    'pipliz.tailorshop': [
        ('carpetred', 2, 60, 5, {'linen': 1, 'planks': 1, 'alkanet': 1}, '@tailorshop'),
        ('infirmary', 1, 120, 2, {'linen': 5, 'planks': 8, 'berry': 10}, '@tailorshop'),
        ('scarecrow', 1, 90, 2, {'straw': 6, 'linen': 1, 'planks': 2}, '@tailorshop'),
        ('marketstall', 1, 150, 2, {'planks': 8, 'linen': 3}, '@tailorshop')],
    'pipliz.jobblockcrafter': [
        ('wonderwell', 1, 900, 1, {'stonebricks': 40, 'planks': 200, 'potwater': 20}, 'pipliz.trading'),
        ('wonderfountain', 1, 1200, 1, {'stonebricks': 80, 'copperingot': 250, 'candle': 100}, 'pipliz.trading'),
        ('wonderstatue', 1, 1500, 1, {'goldingot': 150, 'stonebricks': 60, 'copperingot': 100}, 'pipliz.trading')],
    'pipliz.composter': [('hedge', 4, 30, 5, {'leavestemperate': 10}, '@composter')],
    'pipliz.potter': [('flowerpot', 1, 90, 3, {'clay': 4, 'planks': 1, 'berry': 1}, 'pipliz.pottery')],
    'pipliz.coppersmith': [('weaponrack', 1, 120, 3, {'planks': 6, 'copperingot': 10}, '@coppersmith'), ('toolcart', 1, 120, 3, {'planks': 8, 'copperingot': 8, 'coppertools': 1}, '@coppersmith'), ('streetlamp', 1, 90, 3, {'copperingot': 2, 'torch': 2, 'planks': 1}, '@coppersmith')],
    'pipliz.jobblockcrafteradvanced': [
        ('wonderclock', 1, 1800, 1, {'steelingot': 100, 'brassparts': 40, 'goldingot': 60, 'glasspiece': 30}, 'pipliz.chestresource'),
        ('machineshop', 1, 600, 1, {'steelparts': 8, 'metalgear': 8, 'brassparts': 6, 'planks': 20}, 'steam'),
        ('concretemixer', 1, 600, 1, {'steamengine*': 1, 'steelparts': 6, 'planks': 10}, 'concrete'),
        ('electricshop', 1, 600, 1, {'steamengine*': 2, 'brassparts': 8, 'copperingot': 20, 'planks': 20}, 'electricity'),
        ('chemlab', 1, 600, 1, {'tileswhite*': 20, 'glasspiece': 30, 'steelpipe*': 10, 'vialempty': 10}, 'chemistry'),
        ('armoury', 1, 600, 1, {'steamengine*': 1, 'steelplate*': 10, 'electricmotor*': 2, 'steelparts': 10}, 'modernarms')],
    'machinist': [
        ('steelpipe', 2, 20, 100, {'steelingot': 1}, 'steam'),
        ('steamengine', 1, 90, 10, {'steelpipe*': 4, 'steelparts': 3, 'metalgear': 3, 'brassparts': 2}, 'steam'),
        ('steelplate', 5, 30, 50, {'steelingot': 2}, 'steam')],
    'concreteworker': [
        ('cement', 2, 15, 200, {'stonerubble': 3, 'clay': 1, 'coalore': 1}, 'concrete'),
        ('concrete', 10, 20, 200, {'cement*': 2, 'sand': 3, 'stonerubble': 3}, 'concrete'),
        ('concretedark', 10, 20, 0, {'cement*': 2, 'coalore': 1, 'sand': 3}, 'concrete'),
        ('concretepanel', 10, 25, 0, {'cement*': 2, 'sand': 3, 'ironwrought': 1}, 'concrete'),
        ('asphalt', 10, 20, 0, {'stonerubble': 4, 'vialmineraloil': 1}, 'concrete'),
        ('tileswhite', 10, 25, 0, {'cement*': 1, 'clay': 3, 'silicasand': 2}, 'concrete')],
    'electrician': [
        ('copperwire', 4, 15, 200, {'copperingot': 1}, 'electricity'),
        ('lightbulb', 2, 25, 100, {'glasspiece': 1, 'copperwire*': 2, 'brassparts': 1}, 'electricity'),
        ('electricmotor', 1, 45, 25, {'copperwire*': 8, 'steelparts': 1, 'metalgear': 1}, 'electricity'),
        ('ceilinglight', 2, 30, 20, {'lightbulb*': 2, 'glasspiece': 2, 'steelparts': 1}, 'electricity'),
        ('battery', 2, 30, 50, {'leadingot': 2, 'vialsulphuricacid': 1, 'plastic*': 1}, 'chemistry'),
        ('powertools', 1, 60, 25, {'electricmotor*': 1, 'battery*': 1, 'plastic*': 2, 'steelparts': 1}, 'powertools'),
        ('radio', 1, 90, 5, {'battery*': 1, 'lightbulb*': 2, 'copperwire*': 10, 'plastic*': 4}, 'appliances'),
        ('fridge', 1, 120, 5, {'electricmotor*': 2, 'steelplate*': 4, 'plastic*': 8}, 'appliances'),
        ('television', 1, 180, 5, {'glasspiece': 8, 'lightbulb*': 6, 'copperwire*': 20, 'plastic*': 10}, 'appliances')],
    'chemist': [('plastic', 4, 30, 200, {'cokes': 2, 'vialmineraloil': 1}, 'chemistry')],
    'armourer': [
        ('rifleammo', 10, 30, 500, {'brassingot': 1, 'leadingot': 1, 'gunpowder': 2}, 'modernarms'),
        ('rifle', 1, 120, 5, {'steelpipe*': 2, 'steelparts': 3, 'planks': 2}, 'modernarms'),
        ('riflemannightjob', 1, 120, 3, {'rifle*': 1, 'steelparts': 1}, 'modernarms'), ('riflemandayjob', 1, 120, 0, {'rifle*': 1, 'steelparts': 1}, 'modernarms'),
        ('machinegun', 1, 240, 3, {'steelpipe*': 6, 'steelparts': 8, 'metalgear': 4, 'plastic*': 4}, 'machineguns'),
        ('gunnernightjob', 1, 180, 2, {'machinegun*': 1, 'concrete*': 10}, 'machineguns'), ('gunnerdayjob', 1, 180, 0, {'machinegun*': 1, 'concrete*': 10}, 'machineguns')],
}
TRADE = {'flowerpot': (35, 'pipliz.pottery'), 'barrel': (25, 'pipliz.trading')}     # points the merchant pays from the start
PRICES = {'radio': 400, 'fridge': 900, 'television': 1600}
# quests that lead through the age: (title CZ, EN, text CZ, EN, conditions, reward)
made = lambda item, n: {'type': 'craftedItemCount', 'item': P + item, 'amount': n}
hired = lambda npc, n=1: {'type': 'npcTypeCount', 'npcType': 'pipliz.' + npc, 'amount': n}
known = lambda s: {'type': 'scienceCompleted', 'science': f'{P}.{s}'}
QUESTS = [
    ('Éra páry', 'Age of Steam', ['Vyzkoumej 1. Pára.', 'V pokročilé dílně nech vyrobit Strojírnu a postav ji.', 'Zaměstnej v ní Strojníka a vyrob 5 parních strojů.'], ['Research 1. Steam.', 'Have the advanced job block crafter build a Machine Shop and place it.', 'Hire a Machinist and make 5 steam engines.'], [known('steam'), hired('machinist'), made('steamengine', 5)], {'steelparts': 20}),
    ('Město z betonu', 'Concrete City', ['Vyzkoumej 2. Beton.', 'Postav Betonárku a zaměstnej Betonáře.', 'Vyrob 200 bloků betonu.'], ['Research 2. Concrete.', 'Place a Concrete Mixer and hire a Concrete Worker.', 'Make 200 blocks of concrete.'], [known('concrete'), hired('concreteworker'), made('concrete', 200)], {P + 'asphalt': 100}),
    ('Rozsviť kolonii', 'Light Up the Colony', ['Vyzkoumej 3. Elektřina.', 'Postav Elektrodílnu a zaměstnej Elektrikáře.', 'Vyrob 10 zářivkových bloků.'], ['Research 3. Electricity.', 'Place an Electric Workshop and hire an Electrician.', 'Make 10 light panels.'], [known('electricity'), hired('electrician'), made('ceilinglight', 10)], {P + 'ceilinglight': 20}),
    ('Věk plastu', 'Age of Plastic', ['Vyzkoumej 4. Chemie.', 'Postav Chemickou laboratoř a zaměstnej Chemika.', 'Vyrob 100 plastů.'], ['Research 4. Chemistry.', 'Place a Chemical Laboratory and hire a Chemist.', 'Make 100 plastic.'], [known('chemistry'), hired('chemist'), made('plastic', 100)], {P + 'battery': 20}),
    ('Moderní obrana', 'Modern Defence', ['Vyzkoumej 5. Moderní zbraně.', 'Postav Zbrojovku a zaměstnej Zbrojíře.', 'Postav stanoviště nočního Střelce.'], ['Research 5. Modern Arms.', 'Place an Arms Factory and hire an Armourer.', 'Place a post for a night Rifleman.'], [known('modernarms'), hired('armourer'), hired('riflemannight')], {P + 'rifleammo': 200}),
    ('Kolonie na plný výkon', 'Full Power', ['Vyzkoumej 7. Elektrické nářadí.', 'Vyrob 25 kusů elektrického nářadí.'], ['Research 7. Power Tools.', 'Make 25 power tools.'], [known('powertools'), made('powertools', 25)], {P + 'powertools': 10}),
    ('Světová výstava', 'World Fair', ['Vyzkoumej 8. Spotřebiče.', 'Vyrob 10 televizí a prodávej je kupci.', 'Vyzkoumej Světovou výstavu 1.'], ['Research 8. Appliances.', 'Make 10 televisions and sell them to the merchant.', 'Research World Fair 1.'], [known('appliances'), made('television', 10), known('fair1')], {'chestluxury': 25}),
]
# independent of the industrial chain: (key, title CZ, EN, steps CZ, EN, conditions, reward, icon, the game's quest that comes before)
HOME_QUESTS = [
    ('table', 'Plný stůl', 'A Full Table', ['Uvař na ohništi 20 zelňaček.', 'Nech Kuchaře připravit 30 rybích gulášů.', 'Upeč 15 borůvkových koláčů.'], ['Cook 20 cabbage soups at the fire pit.', 'Have the Cook make 30 fish stews.', 'Bake 15 berry pies.'],
     [made('cabbagesoup', 20), made('fishstew', 30), made('berrypie', 15)], {P + 'berrypie': 50}, 'berrypie', 'foodsource'),
    ('roads', 'Cesty jako z cukru', 'Proper Roads', ['Vyrob 100 dlážděných cest: kolonisté po nich chodí rychleji.', 'Vyrob 5 pouličních lamp.'], ['Make 100 cobbled roads: colonists walk faster on them.', 'Make 5 street lamps.'],
     [made('cobbleroad', 100), made('streetlamp', 5)], {P + 'streetlamp': 10}, 'streetlamp', 'foodsource'),
    ('village', 'Útulná náves', 'A Cosy Square', ['Vyrob 5 laviček, 5 květináčů a 5 sudů.', 'Vyrob 20 živých plotů.'], ['Make 5 garden benches, 5 flower pots and 5 barrels.', 'Make 20 hedges.'],
     [made('gardenbench', 5), made('flowerpot', 5), made('barrel', 5), made('hedge', 20)], {P + 'flowerpot': 10, P + 'timberframe': 50}, 'gardenbench', 'foodsource'),
    ('defence', 'Obrana bez lidí', 'Defence without People', ['Nech Šípaře vyrobit 4 automatické kuše a postav je na hradby.', 'Vyrob 2 stojany na zbraně a postav je ke strážím.', 'Vyrob ošetřovnu.'], ['Have the Fletcher make 4 automatic crossbows and place them on the walls.', 'Make 2 weapon racks and place them next to guards.', 'Make an infirmary.'],
     [made('autocrossbow', 4), made('weaponrack', 2), made('infirmary', 1)], {'copperarrow': 300, P + 'autocrossbow': 2}, 'autocrossbow', 'foodsource'),
    ('helpers', 'Chytrá kolonie', 'A Clever Colony', ['Vyrob 2 nářaďové vozíky a postav je mezi dílny.', 'Vyrob 2 strašáky a postav je k polím.', 'Vyrob 2 cestovní kameny.'], ['Make 2 tool carts and place them among workshops.', 'Make 2 scarecrows and place them by the fields.', 'Make 2 travel stones.'],
     [made('toolcart', 2), made('scarecrow', 2), made('travelstone', 2)], {P + 'travelstone': 1, P + 'toolcart': 1}, 'toolcart', 'foodsource'),
    ('market', 'Tržiště', 'The Market', ['Vyrob 3 tržní stánky a 2 rozcestníky.', 'Vyrob 20 šachovnicových podlah.'], ['Make 3 market stalls and 2 signposts.', 'Make 20 checkered floors.'],
     [made('marketstall', 3), made('signpost', 2), made('checkerfloor', 20)], {P + 'marketstall': 2, P + 'carpetred': 40}, 'marketstall', 'foodsource'),
    ('wonders', 'Divy kolonie', 'Wonders of the Colony', ['Postav Studnu přání.', 'Postav Měděnou kašnu.', 'Postav Zlatého zakladatele.', 'Postav Ocelový orloj.'], ['Build the Wishing Well.', 'Build the Copper Fountain.', 'Build the Golden Founder.', 'Build the Steel Clock.'],
     [made('wonderwell', 1), made('wonderfountain', 1), made('wonderstatue', 1), made('wonderclock', 1)], {P + 'streetlamp': 50, P + 'trophy': 1}, 'wonderstatue', 'foodsource'),
]
# words of the overview on the colony screen
SCREEN = {
    'counter.waiting': ('Dílny bez materiálu', 'Workshops without materials'), 'counter.monsters': ('Zombie u praporu', 'Zombies near banner'),
    'overview': ('Přehled kolonie', 'Colony Overview'), 'overview.beds': ('Postele / kolonisté', 'Beds / colonists'), 'overview.meals': ('Jídlo vydrží (dní)', 'Food lasts (days)'), 'overview.short': ('Dojde nejdřív (dní)', 'Runs out first (days)'),
    'overview.guards': ('Stráže s municí', 'Guards with ammunition'), 'overview.waiting': ('Dílny bez materiálu', 'Workshops without materials'), 'overview.resting': ('Dílny s hotovou prací', 'Workshops with all work done'),
    'overview.missing': ('Nejvíc chybí (kolika lidem)', 'Most missing (for how many)'), 'adaptive': ('Adaptivní priority výroby', 'Adaptive crafting priorities'),
    'adaptive.on': ('Zapnuto', 'On'), 'adaptive.off': ('Vypnuto', 'Off'),
    'adaptive.help': ('Podle skutečné spotřeby za poslední dny: co dojde nejdřív, vyrábí se první, jídlo hlavně. Čeho je na víc než 15 dní, jde dozadu. Tvoje ruční priority a limity mají vždy přednost.', 'From the real use of the last days: what runs out first is made first, food above all. What lasts over 15 days goes last. Priorities and limits you set yourself always win.'),
}
