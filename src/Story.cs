using System;
using System.Collections.Generic;
using Science;

namespace AmbryColonists
{
    /// <summary>
    /// The story of a colony in eight chapters, from the first camp to the World Fair. Every chapter opens with a short
    /// text, asks for three things the colony does anyway at that stage, and pays out when all three are done.
    /// </summary>
    public static class Story
    {
        public sealed class Chapter
        {
            public string TitleCz;
            public string TitleEn;
            public string TextCz;
            public string TextEn;
            public string[] Goals;
            public string[] GoalsCz;
            public string[] GoalsEn;
            public string Gift;
        }

        /// <summary>Goals: "people:N", "days:N", "kills:N", "orders:N", "wonders:N", "moons:N", "meals:N", "item:name:N" or "science:key".</summary>
        public static readonly Chapter[] Chapters =
        {
            new Chapter
            {
                TitleCz = "1. Nový břeh", TitleEn = "1. A New Shore",
                TextCz = "Hrstka osadníků vystoupila na neznámý břeh. Za nimi moře, před nimi les a noc, která přivádí mrtvé. Postavte tábor, nakrmte lidi a přežijte první noci.",
                TextEn = "A handful of settlers stepped onto an unknown shore. Behind them the sea, ahead the forest and a night that brings the dead. Build a camp, feed the people and live through the first nights.",
                Goals = new[] { "people:10", "meals:40", "item:planks:50" },
                GoalsCz = new[] { "10 kolonistů", "40 jídel ve skladu", "50 prken ve skladu" },
                GoalsEn = new[] { "10 colonists", "40 meals in the stockpile", "50 planks in the stockpile" },
                Gift = "bread,60"
            },
            new Chapter
            {
                TitleCz = "2. Osada u ohně", TitleEn = "2. A Hamlet by the Fire",
                TextCz = "Tábor se mění v osadu. Lidé chtějí střechu, pole a luky na noc. Naučte je zemědělství a lukostřelbu a rozrůstejte se.",
                TextEn = "The camp is turning into a hamlet. People want roofs, fields and bows for the night. Teach them farming and archery, and grow.",
                Goals = new[] { "science:pipliz.farming", "science:pipliz.archery", "people:25" },
                GoalsCz = new[] { "výzkum: zemědělství", "výzkum: lukostřelba", "25 kolonistů" },
                GoalsEn = new[] { "research: Farming", "research: Archery", "25 colonists" },
                Gift = "planks,200"
            },
            new Chapter
            {
                TitleCz = "3. Bronzový věk", TitleEn = "3. The Bronze Age",
                TextCz = "V kopcích se našla měď a cín. Kdo ovládne bronz, ten ovládne nářadí i obranu. Města z okolí začínají posílat zakázky.",
                TextEn = "Copper and tin were found in the hills. Whoever masters bronze masters tools and defence. Towns nearby start sending orders.",
                Goals = new[] { "science:pipliz.bronze", "people:50", "orders:3" },
                GoalsCz = new[] { "výzkum: bronz", "50 kolonistů", "3 dodané zakázky" },
                GoalsEn = new[] { "research: Bronze", "50 colonists", "3 orders delivered" },
                Gift = "bronzeingot,40"
            },
            new Chapter
            {
                TitleCz = "4. Železo a kámen", TitleEn = "4. Iron and Stone",
                TextCz = "Dřevěné domy už nestačí. Pece rozžhavte doruda a stavte z cihel. Kolonie má jméno, které se šeptá i v hlavním městě.",
                TextEn = "Wooden houses are no longer enough. Fire the furnaces red and build in brick. People in the capital whisper the colony's name.",
                Goals = new[] { "science:pipliz.iron", "science:pipliz.bricks", "people:80" },
                GoalsCz = new[] { "výzkum: železo", "výzkum: cihly", "80 kolonistů" },
                GoalsEn = new[] { "research: Iron", "research: Bricks", "80 colonists" },
                Gift = "ambrystreetlamp,8"
            },
            new Chapter
            {
                TitleCz = "5. Střelný prach", TitleEn = "5. Gunpowder",
                TextCz = "Noci jsou čím dál horší a jednou za týden vychází krvavý měsíc. Prach a muškety mohou zvrátit válku s mrtvými.",
                TextEn = "Nights grow worse, and once a week a blood moon rises. Powder and muskets can turn the war against the dead.",
                Goals = new[] { "science:pipliz.gunpowder", "science:pipliz.musket", "moons:1" },
                GoalsCz = new[] { "výzkum: střelný prach", "výzkum: mušketa", "1 krvavý měsíc beze ztrát" },
                GoalsEn = new[] { "research: Gunpowder", "research: Musket", "1 blood moon without losses" },
                Gift = "goldingot,30"
            },
            new Chapter
            {
                TitleCz = "6. Ocelové srdce", TitleEn = "6. A Heart of Steel",
                TextCz = "Ocel nese stroje, soustruhy a nástroje, které dřív neexistovaly. Kolonie je město a město potřebuje řád.",
                TextEn = "Steel carries machines, lathes and tools that never existed before. The colony is a city, and a city needs order.",
                Goals = new[] { "science:pipliz.steel", "science:pipliz.lathe", "people:150" },
                GoalsCz = new[] { "výzkum: ocel", "výzkum: soustruh", "150 kolonistů" },
                GoalsEn = new[] { "research: Steel", "research: Lathe", "150 colonists" },
                Gift = "steelingot,40"
            },
            new Chapter
            {
                TitleCz = "7. Pára a jiskra", TitleEn = "7. Steam and Spark",
                TextCz = "Za soustruhem začíná průmyslová éra. Pára pohání dílny, elektřina rozsvítí ulice. Postavte první div, ať svět ví, kdo jste.",
                TextEn = "Beyond the lathe the industrial era begins. Steam drives the workshops, electricity lights the streets. Build the first wonder so the world knows who you are.",
                Goals = new[] { "science:ambry.steam", "science:ambry.electricity", "wonders:1" },
                GoalsCz = new[] { "výzkum: 1. Pára", "výzkum: 3. Elektřina", "1 div kolonie" },
                GoalsEn = new[] { "research: 1. Steam", "research: 3. Electricity", "1 wonder of the colony" },
                Gift = "ambrytrophy,1"
            },
            new Chapter
            {
                TitleCz = "8. Světová výstava", TitleEn = "8. The World Fair",
                TextCz = "Celý svět se sjede na výstavu do vaší kolonie. Dokončete všechny divy, připravte výstavu a ukažte, co dokáže kolonie, která přežila každou noc.",
                TextEn = "The whole world comes to the fair in your colony. Finish all the wonders, prepare the fair and show what a colony that survived every night can do.",
                Goals = new[] { "science:ambry.fair5", "wonders:4", "people:250" },
                GoalsCz = new[] { "výzkum: Světová výstava", "všechny 4 divy", "250 kolonistů" },
                GoalsEn = new[] { "research: World Fair", "all 4 wonders", "250 colonists" },
                Gift = "ambrytrophy,3"
            }
        };

        public const string EpilogueCz = "Příběh je dopsán: z hrstky osadníků vyrostla legenda. Kolonie dál žije svými sezónami, měsíci a milníky.";
        public const string EpilogueEn = "The story is complete: a handful of settlers became a legend. The colony lives on through its seasons, moons and milestones.";

        /// <summary>The chapter at an index: the eight written ones, then legends without end that ask for more each time.</summary>
        public static Chapter At(int index)
        {
            if (index < Chapters.Length)
            {
                return Chapters[index];
            }
            int legend = index - Chapters.Length + 1;
            int people = 250 + 50 * legend;
            int moons = 1 + 2 * legend;
            int kills = 3000 * legend;
            return new Chapter
            {
                TitleCz = "Legenda " + legend, TitleEn = "Legend " + legend,
                TextCz = "Příběh skončil, ale svět nezapomíná. Poutníci vyprávějí o kolonii, kterou noc nezlomila. Každá legenda chce víc: víc lidí, víc přečkaných krvavých měsíců a víc padlých monster.",
                TextEn = "The story is over, but the world does not forget. Travellers tell of a colony the night could not break. Every legend asks for more: more people, more blood moons survived and more monsters fallen.",
                Goals = new[] { "people:" + people, "moons:" + moons, "kills:" + kills },
                GoalsCz = new[] { people + " kolonistů", moons + " krvavých měsíců beze ztrát", kills + " padlých monster" },
                GoalsEn = new[] { people + " colonists", moons + " blood moons without losses", kills + " monsters fallen" },
                Gift = legend % 2 == 0 ? "ambrytrophy,2" : "steelingot,60"
            };
        }

        /// <summary>How far a goal is, as "have" and "need".</summary>
        public static void Progress(ColonyGroup group, string goal, Func<string, long> measure, out long have, out long need)
        {
            string[] parts = goal.Split(':');
            switch (parts[0])
            {
                case "science":
                    need = 1;
                    have = group.ScienceData != null && new ScienceKey(parts[1]).IsCompleted(group.ScienceData) ? 1 : 0;
                    return;
                case "item":
                    need = long.Parse(parts[2]);
                    ItemTypes.ItemType type;
                    have = ItemTypes.TryGetType(parts[1], out type) ? group.Stockpile.AmountContained(type.ItemIndex) : 0;
                    return;
                case "meals":
                    need = long.Parse(parts[1]);
                    have = group.Stockpile.TotalMeals;
                    return;
                default:
                    need = long.Parse(parts[1]);
                    have = measure(parts[0]);
                    return;
            }
        }
    }
}
