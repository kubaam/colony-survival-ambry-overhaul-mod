# Ambry Colonists: návod k instalaci / install guide

[Česky](#česky) · [English](#english)

## Česky

Potřebuješ Colony Survival 0.18 na Windows a asi 1 GB volného místa. Stávající světy fungují dál. Svět si pro jistotu nejdřív zazálohuj.

1. **Zavři hru i server.**
2. Stáhni `AmbryColonists.zip` (323 MB) z [posledního vydání](https://github.com/kubaam/colony-survival-ambry-overhaul-mod/releases/latest).
3. Otevři složku hry: ve Steamu klikni na Colony Survival pravým tlačítkem, pak **Spravovat** a **Procházet místní soubory**.
4. Jdi do `gamedata/mods`. Pokud tam už je stará složka `AmbryColonists`, smaž ji.
5. Rozbal ZIP sem. Správně to vypadá takhle: `gamedata/mods/AmbryColonists/modInfo.json`. Složka v další stejné složce fungovat nebude.
6. Spusť hru a načti svět. Mód si přitom sám zapne nový vzhled.
7. **Poprvé hru ještě jednou vypni a zapni.** Od té chvíle jede nový terén, stromy, voda i město pokaždé hned od začátku.

### Hraní s kamarády

- **Hostitel** musí mít mód vždy.
- **Kdo se jen připojuje, nemusí nic instalovat.** Postavy, bloky, konopí a zvuky mu pošle server, poprvé asi 290 MB. Terén, stromy, vodu a většinu města ale uvidí ve starém vzhledu.
- **Kdo chce plný vzhled i při připojení,** nainstaluje si mód podle kroků 1 až 7. V kroku 6 stačí spustit jakýkoli vlastní svět. Pak se připojí normálně. Všichni by měli mít stejnou verzi.

### Když něco nejde

- **Vidím staré kostky:** hru úplně vypni a zapni. Pak zkontroluj cestu z kroku 5 a že jsi na tomhle počítači aspoň jednou spustil vlastní svět s módem.
- **Připojování trvá dlouho:** poprvé se stahuje asi 290 MB, server čeká až 30 minut.
- **Seká se to:** plný vzhled je náročnější na grafiku. Měřeno na RTX 3080 Ti při 2560x1440: krajina asi 80 až 115 FPS, velké město 40 až 60.

### Odinstalace

Zazálohuj svět, zavři hru, spusť `VYPNOUT-LEPSI-OBRAZ.cmd` ve složce módu a složku smaž. Bloky z módu pak ve světě nebudou fungovat.

## English

You need Colony Survival 0.18 on Windows and about 1 GB of free space. Existing worlds keep working. Back up your world first to be safe.

1. **Close the game and the server.**
2. Download `AmbryColonists.zip` (323 MB) from the [latest release](https://github.com/kubaam/colony-survival-ambry-overhaul-mod/releases/latest).
3. Open the game folder: in Steam, right-click Colony Survival, then **Manage** and **Browse local files**.
4. Go to `gamedata/mods`. If an old `AmbryColonists` folder is there, delete it.
5. Unzip the file here. The result must be `gamedata/mods/AmbryColonists/modInfo.json`. A folder inside another folder of the same name does not work.
6. Start the game and load a world. The mod switches the new look on by itself.
7. **The first time, close the game and start it once more.** From then on the new ground, trees, water and town are there from the start.

### Playing with friends

- **The host** always needs the mod.
- **Players who only join need no install.** The server sends them people, blocks, hemp and sounds, about 290 MB the first time. They see the ground, trees, water and most of the town in the old look.
- **For the full look when joining,** install the mod with steps 1 to 7. In step 6 any world of your own will do. Then join as usual. Everyone should have the same version.

### Troubleshooting

- **I still see the old cubes:** close the game fully and start it again. Then check the path from step 5, and that you have run a world of your own with the mod on this PC at least once.
- **Joining takes long:** the first download is about 290 MB, and the server waits up to 30 minutes.
- **It stutters:** the full look needs more from the graphics card. Measured on an RTX 3080 Ti at 2560x1440: about 80 to 115 FPS in open land, 40 to 60 in a large town.

### Uninstall

Back up your world, close the game, run `VYPNOUT-LEPSI-OBRAZ.cmd` in the mod folder and delete the folder. Blocks from the mod then stop working in the world.
