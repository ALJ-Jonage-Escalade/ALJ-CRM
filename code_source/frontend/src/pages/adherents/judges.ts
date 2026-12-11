/* Adhérents › Juges: the club's competition judges (plans/judges.md), what the page shows of them. */
import type { Schemas } from "../../lib/client";
import { formatDayText } from "../../lib/format";
import { normKey } from "../../lib/text";
import { collator } from "./members";

export type Judge = Schemas["Judge"];
export type Qualification = Schemas["JudgeQualification"];
export type Discipline = Qualification["discipline"];
export type Level = Qualification["level"];

export const DISCIPLINE_LABEL: Record<Discipline, string> = { bloc: "Bloc", difficulte: "Difficulté" };
export const DISCIPLINES: readonly Discipline[] = ["bloc", "difficulte"];
/** The FFME's own wording: « Juge de bloc 1 » is level N1. */
export const LEVEL_LABEL: Record<Level, string> = { local: "local", N1: "1", N2: "2", N3: "3" };

/** What to show for a judge without qualifications: a member's come from the FFME file, a parent's are typed. */
export const noQualification = (judge: Judge): string =>
  judge.type === "PARENT" ? "Aucune qualification" : "Aucun diplôme dans le fichier FFME";

export const typeLabel = (judge: Judge): string => (judge.type === "PARENT" ? `Parent de ${judge.child_name}` : "Adhérent");

export const personName = (p: { last_name: string; first_name: string }): string => `${p.last_name} ${p.first_name}`.trim();

export const qualificationLabel = (q: Qualification): string =>
  `Juge de ${DISCIPLINE_LABEL[q.discipline].toLowerCase()} ${LEVEL_LABEL[q.level]}`;

/** « jusqu'au 14/03/2030 », « ⚠️ expiré »; empty for a member: the FFME file drops the expired diplomas. */
export function expiryLabel(q: Qualification): string {
  if (q.expired) {
    return "⚠️ expiré";
  }
  return q.expires_on ? `jusqu'au ${formatDayText(q.expires_on)}` : "";
}

export interface JudgeFilters {
  search: string;
  discipline: Discipline | "";
  level: Level | "";
  validity: "valid" | "expired" | "";
}

/** The judges matching the name, and holding one qualification of the chosen discipline, level and validity. */
export function shownJudges(judges: readonly Judge[], filters: JudgeFilters): Judge[] {
  const needle = normKey(filters.search);
  const matches = (q: Qualification) =>
    (!filters.discipline || q.discipline === filters.discipline) &&
    (!filters.level || q.level === filters.level) &&
    (!filters.validity || q.expired === (filters.validity === "expired"));
  const anyQualification = !filters.discipline && !filters.level && !filters.validity;
  return judges.filter((j) => (!needle || normKey(personName(j)).includes(needle)) && (anyQualification || j.qualifications.some(matches)));
}

export interface Candidate {
  user_id: number;
  name: string;
  hasJudgeDiploma: boolean;
}

/** The members who are not judges themselves yet, each person once (a member may have several memberships), by name. */
export function candidates(
  members: readonly { user_id: number; last_name: string; first_name: string; raw_diplomas: string }[],
  judges: readonly Judge[],
): Candidate[] {
  const listed = new Set(judges.filter((j) => j.type === "MEMBER").map((j) => j.user_id));
  const unique = new Map(members.filter((m) => !listed.has(m.user_id)).map((m) => [m.user_id, m]));
  return [...unique.values()]
    .map((m) => ({ user_id: m.user_id, name: personName(m), hasJudgeDiploma: normKey(m.raw_diplomas).includes("juge de ") }))
    .sort((a, b) => collator.compare(a.name, b.name));
}
