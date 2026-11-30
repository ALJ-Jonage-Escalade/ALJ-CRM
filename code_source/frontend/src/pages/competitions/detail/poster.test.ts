import { describe, expect, it } from "vitest";
import { posterBlocks, posterSummary } from "./poster";
import type { Participant } from "../competitions";
import type { Category } from "../../../lib/category";
import type { Sex } from "../../../lib/sex";

const climber = (nom: string, categorie: Category | "", sex: Sex | null, classement: string, total_categorie = 20): Participant => ({
  adherent_id: 1,
  nom,
  prenom: "A",
  categorie,
  sex,
  classement,
  total_categorie,
});

const titles = (participants: Participant[]): string[] => posterBlocks(participants).map((block) => block.title);

describe("posterBlocks", () => {
  it("lists the ranked climbers of a category and leaves out the unranked", () => {
    const blocks = posterBlocks([
      climber("BASSO", "U13", "F", "8", 25),
      climber("ABSENTE", "U13", "F", ""),
      { nom: "SANS", prenom: "Résultat" },
    ]);

    expect(blocks).toEqual([{ title: "U13 Femme", lines: [{ name: "BASSO A", place: "8 / 25", color: "slate" }] }]);
  });

  it("orders the blocks as the competition page: youngest first, F then H, then without category and unidentified", () => {
    const participants = [
      { ...climber("INCONNU", "U13", "H", "1"), adherent_id: null },
      climber("SANS", "", "F", "1"),
      climber("VETERAN", "VETERAN_1", "H", "1"),
      climber("U17H", "U17", "H", "1"),
      climber("U13H", "U13", "H", "1"),
      climber("U13F", "U13", "F", "1"),
      climber("SENIOR", "SENIOR", null, "1"),
    ];

    expect(titles(participants)).toEqual([
      "U13 Femme",
      "U13 Homme",
      "U17 Homme",
      "Sénior",
      "Vétéran 1 Homme",
      "Sans catégorie",
      "Non identifiés",
    ]);
  });

  it("orders the climbers of a block by place, then by name", () => {
    const [block] = posterBlocks([
      climber("LOMBARD", "U13", "H", "11"),
      climber("VELEINE", "U13", "H", "4"),
      climber("ABRIAL", "U13", "H", "4"),
    ]);

    expect(block?.lines.map((line) => line.name)).toEqual(["ABRIAL A", "VELEINE A", "LOMBARD A"]);
  });

  it("marks the podium places with their medal and colour, as on the competition page", () => {
    const [block] = posterBlocks(["1", "2", "3", "4"].map((place) => climber(`C${place}`, "U15", "F", place, 20)));

    expect(block?.lines.map(({ place, color }) => [place, color])).toEqual([
      ["🥇 1 / 20", "gold"],
      ["🥈 2 / 20", "silver"],
      ["🥉 3 / 20", "bronze"],
      ["4 / 20", "slate"],
    ]);
  });
});

describe("posterSummary", () => {
  it("counts the ranked climbers and the podium places, every category together", () => {
    const blocks = posterBlocks([
      climber("A", "U13", "F", "1"),
      climber("B", "U13", "F", "5"),
      climber("C", "U15", "H", "3"),
      climber("D", "U15", "H", ""),
    ]);

    expect(posterSummary(blocks)).toEqual({ ranked: 3, podiums: 2 });
  });
});
