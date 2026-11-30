/* The results poster of a competition (shared as a PNG on WhatsApp): its ranked climbers in category blocks. */
import type { BadgeColor } from "../../../components/ui/palette";
import { rankingColor, rankingText, sectionOf, sectionRank, type Participant } from "../competitions";

/** A climber's line: the place as on the competition page (« 🥇 1 / 25 », « 4 / 19 ») and its badge colour. */
export interface PosterLine {
  name: string;
  place: string;
  color: BadgeColor;
}

export interface PosterBlock {
  title: string;
  lines: PosterLine[];
}

const rankOf = (participant: Participant): number => Number.parseInt(String(participant.classement ?? "").trim(), 10);

const byName = (a: string, b: string): number => a.localeCompare(b, "fr");

/** The climbers with a place, in one block per section of the competition page (category and sex, « U13 F »,
    youngest first: sectionRank), best placed first. */
export function posterBlocks(participants: readonly Participant[]): PosterBlock[] {
  const sections = new Map<string, Participant[]>();
  const ranked = participants.filter((p) => Number.isInteger(rankOf(p))).sort((a, b) => sectionRank(a) - sectionRank(b));
  for (const participant of ranked) {
    const section = sectionOf(participant);
    sections.set(section, [...(sections.get(section) ?? []), participant]);
  }
  const nameOf = (participant: Participant): string => `${participant.nom ?? ""} ${participant.prenom ?? ""}`.trim();
  return [...sections.entries()].map(([title, climbers]) => ({
    title,
    lines: climbers
      .sort((a, b) => rankOf(a) - rankOf(b) || byName(nameOf(a), nameOf(b)))
      .map((participant) => ({ name: nameOf(participant), place: rankingText(participant), color: rankingColor(participant) })),
  }));
}

export interface PosterSummary {
  ranked: number;
  podiums: number;
}

/** The figures under the banner: the climbers with a place, and how many of them are on a podium (1st to 3rd). */
export function posterSummary(blocks: readonly PosterBlock[]): PosterSummary {
  const lines = blocks.flatMap((block) => block.lines);
  return { ranked: lines.length, podiums: lines.filter((line) => line.color !== "slate").length };
}
