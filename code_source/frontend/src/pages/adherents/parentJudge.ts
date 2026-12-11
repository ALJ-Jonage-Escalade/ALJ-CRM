/* Adhérents › Juges: the parent of a member as a judge (plans/judges.md): people suggested from the child's
   registration, and the form their details are typed in. */
import type { Schemas } from "../../lib/client";
import { looksLikeEmail } from "../../lib/email";
import { emergencyContactsOf, type EmergencyContactSource } from "../../lib/emergencyContacts";
import { normKey } from "../../lib/text";
import { DISCIPLINES, personName, type Discipline, type Judge, type Level } from "./judges";

/** The details sent to the server. */
export type ParentFields = Schemas["ParentFields"];

// ---------------------------------------------------------------- Suggestions

export interface SuggestedParent {
  last_name: string;
  first_name: string;
  phone: string;
  email: string;
}

/** Names are typed freely: the words in capitals are the last name, else the order usual for this source decides. */
function splitName(text: string, usualOrder: "last first" | "first last"): { last_name: string; first_name: string } {
  const words = text.trim().split(/\s+/);
  const isCapitals = (word: string) => word.length > 1 && word === word.toUpperCase();
  const capitals = words.filter(isCapitals);
  if (capitals.length && capitals.length < words.length) {
    return { last_name: capitals.join(" "), first_name: words.filter((word) => !isCapitals(word)).join(" ") };
  }
  const [first = "", ...others] = words;
  const rest = others.join(" ");
  if (!rest) {
    return { last_name: "", first_name: first };
  }
  return usualOrder === "last first" ? { last_name: first, first_name: rest } : { last_name: rest, first_name: first };
}

/** The same person whatever the order, case and accents of their names. */
const personKey = (name: string): string => normKey(name).split(/\s+/).sort().join(" ");

export type Registration = EmergencyContactSource & { last_name: string; first_name: string; payer: string; payer_email: string };

/** The emergency contacts and payers of a child's registrations, each person once, the child left out. */
export function suggestedParents(registrations: readonly Registration[]): SuggestedParent[] {
  const people = new Map<string, SuggestedParent>();
  const children = new Set(registrations.map((r) => personKey(personName(r))));
  const suggest = (name: string, usualOrder: "last first" | "first last", details: { phone?: string; email?: string }) => {
    const key = personKey(name);
    if (!key || children.has(key)) {
      return;
    }
    const known = people.get(key) ?? { ...splitName(name, usualOrder), phone: "", email: "" };
    people.set(key, { ...known, phone: known.phone || (details.phone ?? ""), email: known.email || (details.email ?? "") });
  };
  for (const registration of registrations) {
    for (const contact of emergencyContactsOf(registration)) {
      suggest(contact.name, "last first", { phone: contact.phone });
    }
  }
  for (const registration of registrations) {
    suggest(registration.payer, "first last", { email: registration.payer_email });
  }
  return [...people.values()];
}

// ---------------------------------------------------------------- Form

export interface ParentDraft {
  last_name: string;
  first_name: string;
  email: string;
  phone: string;
  licence: string;
  /** An empty level: no qualification in this discipline. */
  qualifications: Record<Discipline, { level: Level | ""; date: string }>;
}

export type ParentField = "last_name" | "first_name" | "email" | `${Discipline}-date`;
export type ParentErrors = Partial<Record<ParentField, string>>;

const noQualifications = (): ParentDraft["qualifications"] => ({ bloc: { level: "", date: "" }, difficulte: { level: "", date: "" } });

/** A form prefilled with a suggested person, empty for someone else. */
export function newParentDraft(person?: SuggestedParent): ParentDraft {
  return { last_name: "", first_name: "", email: "", phone: "", ...person, licence: "", qualifications: noQualifications() };
}

export function parentDraftOf({ last_name, first_name, email, phone, licence, qualifications }: Judge): ParentDraft {
  const draft: ParentDraft = { last_name, first_name, email, phone, licence, qualifications: noQualifications() };
  for (const held of qualifications) {
    draft.qualifications[held.discipline] = { level: held.level, date: held.date ?? "" };
  }
  return draft;
}

/** What stops the form from being saved, by field, in the order shown. */
export function parentErrors(draft: ParentDraft): ParentErrors {
  const errors: ParentErrors = {};
  if (!draft.last_name.trim()) {
    errors.last_name = "Le nom est obligatoire.";
  }
  if (!draft.first_name.trim()) {
    errors.first_name = "Le prénom est obligatoire.";
  }
  if (!looksLikeEmail(draft.email.trim())) {
    errors.email = draft.email.trim() ? "Adresse e-mail invalide." : "L'e-mail est obligatoire.";
  }
  for (const discipline of DISCIPLINES) {
    const { level, date } = draft.qualifications[discipline];
    if (level && !date) {
      errors[`${discipline}-date`] = "La date du diplôme est obligatoire.";
    }
  }
  return errors;
}

export function parentFields(draft: ParentDraft): ParentFields {
  const { last_name, first_name, email, phone, licence } = draft;
  return {
    last_name,
    first_name,
    email,
    phone,
    licence,
    qualifications: DISCIPLINES.flatMap((discipline) => {
      const { level, date } = draft.qualifications[discipline];
      return level ? [{ discipline, level, date }] : [];
    }),
  };
}
