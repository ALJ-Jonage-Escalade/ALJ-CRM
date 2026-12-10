/* Adhérents › Juges: the club's competition judges (plans/judges.md), what the page shows of them. */
import type { Schemas } from "../../lib/client";
import { normKey } from "../../lib/text";
import { collator } from "./members";

export type Judge = Schemas["Judge"];
export type Qualification = Schemas["JudgeQualification"];
export type Discipline = Qualification["discipline"];
export type Level = Qualification["level"];

export const DISCIPLINE_LABEL: Record<Discipline, string> = { bloc: "Bloc", difficulte: "Difficulté" };
/** The FFME's own wording: « Juge de bloc 1 » is level N1. */
export const LEVEL_LABEL: Record<Level, string> = { local: "local", N1: "1", N2: "2", N3: "3" };
export const NO_DIPLOMA = "Aucun diplôme dans le fichier FFME";

export const personName = (p: { last_name: string; first_name: string }): string => `${p.last_name} ${p.first_name}`.trim();

export const qualificationLabel = (q: Qualification): string =>
  `Juge de ${DISCIPLINE_LABEL[q.discipline].toLowerCase()} ${LEVEL_LABEL[q.level]}`;

export interface JudgeFilters {
  search: string;
  discipline: Discipline | "";
  level: Level | "";
}

/** The judges matching the name, and holding one qualification of the chosen discipline and level. */
export function shownJudges(judges: readonly Judge[], filters: JudgeFilters): Judge[] {
  const needle = normKey(filters.search);
  const matches = (q: Qualification) =>
    (!filters.discipline || q.discipline === filters.discipline) && (!filters.level || q.level === filters.level);
  return judges.filter(
    (j) =>
      (!needle || normKey(personName(j)).includes(needle)) && ((!filters.discipline && !filters.level) || j.qualifications.some(matches)),
  );
}

export interface Candidate {
  user_id: number;
  name: string;
  hasJudgeDiploma: boolean;
}

/** The members who can be added, each person once (a member may have several memberships), by name. */
export function candidates(
  members: readonly { user_id: number; last_name: string; first_name: string; raw_diplomas: string }[],
  judges: readonly Judge[],
): Candidate[] {
  const listed = new Set(judges.map((j) => j.user_id));
  const unique = new Map(members.filter((m) => !listed.has(m.user_id)).map((m) => [m.user_id, m]));
  return [...unique.values()]
    .map((m) => ({ user_id: m.user_id, name: personName(m), hasJudgeDiploma: normKey(m.raw_diplomas).includes("juge de ") }))
    .sort((a, b) => collator.compare(a.name, b.name));
}
