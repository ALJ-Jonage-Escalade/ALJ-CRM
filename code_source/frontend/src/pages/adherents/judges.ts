/* Adhérents › Juges: the club's competition judges (plans/judges.md), what the page shows of them. */
import type { Schemas } from "../../lib/client";
import { formatDayText } from "../../lib/format";
import { normKey, plural } from "../../lib/text";
import { collator } from "./members";

export type Judge = Schemas["Judge"];
export type JudgeChild = Schemas["JudgeChild"];
export type SuggestedChild = Schemas["SuggestedChild"];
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

const matchesName = (judge: Judge, search: string): boolean => normKey(personName(judge)).includes(normKey(search));

/** The judges matching the name, and holding one qualification of the chosen discipline, level and validity. */
export function shownJudges(judges: readonly Judge[], filters: JudgeFilters): Judge[] {
  const matches = (q: Qualification) =>
    (!filters.discipline || q.discipline === filters.discipline) &&
    (!filters.level || q.level === filters.level) &&
    (!filters.validity || q.expired === (filters.validity === "expired"));
  const anyQualification = !filters.discipline && !filters.level && !filters.validity;
  return judges.filter((j) => matchesName(j, filters.search) && (anyQualification || j.qualifications.some(matches)));
}

/** The judges with children in the club matching the name: those of « Statistiques des juges parents ». */
export const parentJudges = (judges: readonly Judge[], search: string): Judge[] =>
  judges.filter((j) => j.children.length > 0 && matchesName(j, search));

/** This season: competitions judged minus those their children entered. */
export const competitionGap = (judge: Judge): number => judge.season_competition_count - judge.season_children_competition_count;

/** « −3 », « 0 », « +1 » */
export function gapLabel(judge: Judge): string {
  const gap = competitionGap(judge);
  return gap < 0 ? `−${-gap}` : gap > 0 ? `+${gap}` : "0";
}

const MATCH_LABEL: Record<SuggestedChild["match"], string> = { phone: "même téléphone", email: "même e-mail", name: "même nom" };
/** What the judge has in common with an emergency contact or a payer of the child. */
export const matchLabel = (child: SuggestedChild): string => MATCH_LABEL[child.match];
/** A name alone is a weak match: two people can have the same one. */
export const isStrongMatch = (child: SuggestedChild): boolean => child.match !== "name";
/** « 1 enfant possible », « 2 enfants possibles » */
export const possibleChildrenLabel = (count: number): string => `${count} enfant${plural(count)} possible${plural(count)}`;

/** The record of a member, in the season given. */
export const recordLink = (member: { user_id: number; season: string }): string =>
  `/bureau/adherents?${new URLSearchParams({ id: String(member.user_id), saison: member.season })}`;

export interface Candidate {
  user_id: number;
  name: string;
  hasJudgeDiploma: boolean;
}

type MemberNames = { user_id: number; last_name: string; first_name: string; raw_diplomas: string };

/** The members who are not judges themselves yet, by name. */
export const candidates = (members: readonly MemberNames[], judges: readonly Judge[]): Candidate[] =>
  peopleExcept(members, new Set(judges.filter((j) => j.type === "MEMBER").map((j) => j.user_id)));

/** The members to link as a child of the judge: neither the judge (user_id of a member judge) nor a linked child. */
export const childCandidates = (members: readonly MemberNames[], judge: Judge): Candidate[] =>
  peopleExcept(members, new Set([judge.user_id, ...judge.children.map((child) => child.user_id)]));

/** Each person once (a member may have several memberships), by name. */
function peopleExcept(members: readonly MemberNames[], excluded: ReadonlySet<number>): Candidate[] {
  const unique = new Map(members.filter((m) => !excluded.has(m.user_id)).map((m) => [m.user_id, m]));
  return [...unique.values()]
    .map((m) => ({ user_id: m.user_id, name: personName(m), hasJudgeDiploma: normKey(m.raw_diplomas).includes("juge de ") }))
    .sort((a, b) => collator.compare(a.name, b.name));
}
