import { describe, expect, it } from "vitest";
import type { Category } from "../../lib/category";
import type { Schemas } from "../../lib/client";
import type { Judge } from "../adherents/judges";
import {
  athleteContactCards,
  coachChoices,
  judgeChoices,
  competitionMembersRead,
  competitorStatusesLabel,
  counts,
  defaultDeadline,
  shownDiscipline,
  disciplineColor,
  draftBody,
  draftErrors,
  draftOf,
  filterCompetitions,
  countLine,
  filterRows,
  categoryFilters,
  categoryRows,
  hasPaid,
  isNotInvited,
  memberMatches,
  participantCsv,
  participantRows,
  periodText,
  podiumIcon,
  rankingColor,
  rankingText,
  seasonOf,
  seasons,
  sortCompetitions,
  toMemberSlots,
  NO_CATEGORY_SECTION,
  UNIDENTIFIED,
  type Competition,
  type CompetitorContact,
  type CustomPriceDraft,
  type SavedCompetitorContact,
  type MemberSlot,
} from "./competitions";

const comp = (change: Partial<Competition>): Competition => ({ id: 1, nom: "C", participants: [], ...change });

describe("competitions", () => {
  it("sorts the most recent first, undated last", () => {
    const list = [comp({ id: 1, date_competition: "2026-03-01" }), comp({ id: 2 }), comp({ id: 3, date_competition: "2026-05-01" })];
    expect(sortCompetitions(list).map((c) => c.id)).toEqual([3, 1, 2]);
  });

  it.each([
    [{}, "sans date"],
    [{ date_competition: "2026-03-15" }, "15/03/2026"],
    [{ date_competition: "2026-03-15", date_fin: "2026-03-16" }, "15/03 au 16/03/2026"],
    [{ date_competition: "2026-12-31", date_fin: "2027-01-01" }, "31/12/2026 au 01/01/2027"],
    [{ date_competition: "2026-03-15", date_fin: "2026-03-15" }, "15/03/2026"],
  ])("period %j", (change, expected) => {
    expect(periodText(comp(change))).toBe(expected);
  });

  it.each([
    ["2026-09-01", "2026-2027"],
    ["2027-08-31", "2026-2027"],
    ["2026-08-31T10:00:00", "2025-2026"],
    [undefined, ""],
    ["", ""],
    ["31/08/2026", ""],
  ])("seasonOf %s", (iso, expected) => {
    expect(seasonOf(iso)).toBe(expected);
  });

  it("lists the seasons with competitions and the current one, newest first; undated ones add none", () => {
    const list = [comp({ date_competition: "2026-03-01" }), comp({ date_competition: "2024-10-12" }), comp({})];
    expect(seasons(list, "2026-11-16")).toEqual(["2026-2027", "2025-2026", "2024-2025"]);
    expect(seasons([], "2026-11-16")).toEqual(["2026-2027"]);
  });

  it("badges the disciplines, not « escalade »", () => {
    expect(shownDiscipline({ type: " Bloc " })).toBe("Bloc");
    expect(shownDiscipline({ type: "Escalade" })).toBe("");
    expect(disciplineColor("VITESSE")).toBe("amber");
    expect(disciplineColor("Paraescalade")).toBe("blue");
  });

  it("keeps what the screen needs of the member directory, not the phones", () => {
    expect(
      toMemberSlots([
        {
          id: 1,
          last_name: "X",
          first_name: "Y",
          licence_ffme: "123",
          email_primary: "x@y.fr",
          tarif_name: "T",
          creneau_groupe: "G",
          phone: "06",
        },
      ]),
    ).toEqual([
      {
        id: 1,
        last_name: "X",
        first_name: "Y",
        licence_ffme: "123",
        email_primary: "x@y.fr",
        email_secondary: "",
        tarif_name: "T",
        creneau_groupe: "G",
      },
    ]);
  });

  it("filters by search (name, place, discipline) and date", () => {
    const list = [
      comp({ id: 1, nom: "Open de Lyon", date_competition: "2026-10-01" }),
      comp({ id: 2, nom: "Coupe", lieu: "Saint-Étienne", type: "Bloc", date_competition: "2026-12-01", date_fin: "2026-12-02" }),
      comp({ id: 3, nom: "Sans date" }),
    ];
    const ids = (s: string, w: "all" | "upcoming" | "past") => filterCompetitions(list, s, w, "2026-11-01").map((c) => c.id);
    expect(ids("etienne", "all")).toEqual([2]);
    expect(ids("bloc", "all")).toEqual([2]);
    expect(ids("", "past")).toEqual([1]);
    expect(ids("", "upcoming")).toEqual([2, 3]);
  });

  it("checks and builds the form", () => {
    expect(draftErrors(draftOf())).toEqual({ nom: "Le nom de l'épreuve est obligatoire." });
    expect(draftErrors({ ...draftOf(), nom: "A", prix: "-2", date_fin: "2026-01-01" })).toEqual({
      prix: "Montant invalide.",
      date_fin: "Indiquez d'abord la date de début.",
    });
    expect(defaultDeadline("2026-03-14")).toBe("2026-03-07");
    expect(defaultDeadline("")).toBe("");
    const draft = { ...draftOf(), nom: " Open ", date_competition: "2026-03-14", date_fin: "2026-03-13", prix: "12,5", coach_ids: [3, 1] };
    expect(draftBody(draft)).toMatchObject({
      nom: "Open",
      date_competition: "2026-03-14",
      date_fin: "2026-03-14",
      deadline: "",
      prix: 12.5,
      coach_ids: [3, 1],
    });
    expect(draftBody({ ...draft, date_fin: "2026-03-15" }).date_fin).toBe("2026-03-15");
    expect(draftBody({ ...draft, deadline: "2026-03-01" }).deadline).toBe("2026-03-01");
    const edited = draftOf(comp({ nom: "X", date_competition: "2026-03-14", date_fin: "2026-03-14", prix: 9, lieu: "Lyon" }));
    expect([edited.date_fin, edited.prix, edited.lieu, edited.deadline]).toEqual(["", "9", "Lyon", "2026-03-07"]);
  });

  it("groups the custom prices in rows on opening and saves them by category", () => {
    const competition = comp({ nom: "X", prix: 15, prix_categories: { U11: 12, SENIOR: 25, VETERAN_1: 25 } });
    const draft = draftOf(competition);
    expect(draft.customPrices).toEqual([
      { categories: ["U11"], price: "12" },
      { categories: ["SENIOR", "VETERAN_1"], price: "25" },
    ]);
    expect(draftBody(draft).prix_categories).toEqual(competition.prix_categories);
    expect(draftBody({ ...draft, customPrices: [] }).prix_categories).toEqual({}); // removes them all
    expect(draftOf(comp({})).customPrices).toEqual([]);
  });

  it("checks each custom price, ignores an empty row and accepts 0 and the default price", () => {
    const errorsOf = (customPrices: CustomPriceDraft[]) => draftErrors({ ...draftOf(), nom: "A", prix: "15", customPrices }).customPrices;
    expect(
      errorsOf([
        { categories: ["U11"], price: " " },
        { categories: [], price: "12" },
        { categories: ["U13"], price: "abc" },
        { categories: ["U15"], price: "12,5" },
      ]),
    ).toEqual(["Indiquez un prix.", "Choisissez au moins une catégorie.", "Montant invalide.", ""]);
    const valid: CustomPriceDraft[] = [
      { categories: [], price: "" },
      { categories: ["U11"], price: "0" },
      { categories: ["U13"], price: "15" },
    ];
    expect(errorsOf(valid)).toBeUndefined();
    expect(draftBody({ ...draftOf(), nom: "A", prix: "15", customPrices: valid }).prix_categories).toEqual({ U11: 0, U13: 15 });
  });

  it("offers the competition's coaches first, in their order, then the others by name", () => {
    const coaches = [
      { id: 1, nom: "Zoé" },
      { id: 2, nom: "Alice" },
      { id: 3, nom: "Bob" },
    ];
    expect(coachChoices(coaches, [3, 1]).map((c) => c.id)).toEqual([3, 1, 2]);
    expect(coachChoices(coaches, []).map((c) => c.nom)).toEqual(["Alice", "Bob", "Zoé"]);
  });
});

describe("judgeChoices", () => {
  const judge = (id: number, lastName: string, held: [string, boolean][], extra: Partial<Judge> = {}): Judge => ({
    id,
    type: "MEMBER",
    user_id: id,
    child_name: "",
    last_name: lastName,
    first_name: "Harry",
    email: "",
    phone: "",
    licence: "",
    address: "",
    season: "2026-2027",
    season_competition_count: 0,
    last_competition_date: null,
    competitions_by_season: [],
    children: [],
    shares_children_with: [],
    season_children_competition_count: 0,
    children_competitions_by_season: [],
    qualifications: held.map(([discipline, expired]) => ({
      discipline: discipline as "bloc" | "difficulte",
      level: "N1" as const,
      date: null,
      expires_on: null,
      expired,
    })),
    ...extra,
  });
  const judges = [
    judge(1, "BLOC", [["bloc", false]]),
    judge(2, "DIFF", [["difficulte", false]]),
    judge(3, "EXPIRE", [["bloc", true]]),
    judge(4, "SANS", []),
    judge(5, "PARENT", [["bloc", false]], { type: "PARENT", first_name: "Lily", child_name: "PARENT Harry" }),
  ];
  const ids = (discipline: string, assigned: Schemas["CompetitionJudge"][] = []) =>
    judgeChoices(judges, assigned, discipline).map((choice) => choice.id);

  it("offers the judges qualified in the competition's discipline, every judge for another one", () => {
    expect(ids("Bloc")).toEqual([1, 5]);
    expect(ids("Difficulté")).toEqual([2]);
    expect(ids("Combiné")).toEqual([1, 2, 5]);
    expect(ids("Vitesse")).toEqual([1, 2, 3, 4, 5]);
    expect(ids("")).toEqual([1, 2, 3, 4, 5]);
  });

  it("names a parent with their child", () => {
    expect(judgeChoices(judges, [], "Bloc").map((choice) => choice.label)).toEqual(["BLOC Harry", "PARENT Lily (parent de PARENT Harry)"]);
  });

  it("keeps the assigned judges first, with a warning when no longer qualified or deleted", () => {
    const assigned = [
      { judge_id: 3, type: "MEMBER" as const, last_name: "EXPIRE", first_name: "Harry" },
      { judge_id: 9, type: "PARENT" as const, last_name: "PARTI", first_name: "Remus" },
    ];
    expect(judgeChoices(judges, assigned, "Bloc")).toEqual([
      { id: 3, label: "EXPIRE Harry", warning: "⚠️ plus qualifié" },
      { id: 9, label: "PARTI Remus", warning: "supprimé" },
      { id: 1, label: "BLOC Harry", warning: "" },
      { id: 5, label: "PARENT Lily (parent de PARENT Harry)", warning: "" },
    ]);
  });

  it("shows the assigned judges without a warning while the judges list is not loaded", () => {
    const assigned = [{ judge_id: 9, type: "PARENT" as const, last_name: "PARTI", first_name: "Remus" }];
    expect(judgeChoices(null, assigned, "Bloc")).toEqual([{ id: 9, label: "PARTI Remus", warning: "" }]);
  });
});

describe("participants", () => {
  const c = comp({
    participants: [
      {
        adherent_id: 1,
        nom: "MARTIN",
        prenom: "Léo",
        selectionne: true,
        statut_paiement: "paye",
        montant_paye: 12,
        tarif: "Ancien",
        urgence_nom: "Copie",
        urgence_tel: "0600",
        classement: "1",
      },
      {
        adherent_id: 2,
        nom: "DURAND",
        prenom: "Zoé",
        selectionne: true,
        statut_paiement: "en_attente",
        urgence_tel: "0611",
        email: "copie@x.fr",
      },
      { adherent_id: 3, nom: "ABEL", prenom: "Max", selectionne: false, statut_paiement: "non_invite" },
    ],
  });
  const members: MemberSlot[] = [{ id: 1, tarif_name: "Compétition U18", creneau_groupe: "Compét. U18", email_primary: "leo@x.fr" }];
  const contacts = [
    {
      adherent_id: 2,
      last_name: "DURAND",
      first_name: "Zoé",
      phone: "06 22",
      creneau_groupe: "Compét. U14",
      emergency_contacts: [{ name: "Paul", phone: "06 01" }],
      emergency1_name: "Paul",
      emergency1_phone: "06 01",
      emergency2_name: "",
      emergency2_phone: "",
    },
  ];

  it("takes the current tariff and slot group, phone, e-mail and emergency contacts when known", () => {
    const rows = participantRows(c, members, contacts);
    expect(rows.map((r) => [r.group, r.tarif])).toEqual([
      ["Compét. U18", "Compétition U18"],
      ["Compét. U14", ""],
      ["", ""],
    ]);
    expect(rows[0]!.emergency).toEqual([{ name: "Copie", phone: "0600" }]); // copied when added
    expect(rows[1]!.emergency).toEqual([{ name: "Paul", phone: "06 01" }]); // the competitor's contacts
    expect(rows[1]!.phone).toBe("06 22");
    expect(rows.map((r) => r.email)).toEqual(["leo@x.fr", "copie@x.fr", ""]);
  });

  it("shows the changes waiting in the outbox", () => {
    const rows = participantRows(c, members, contacts, (id) => (id === 1 ? false : undefined));
    expect([rows[0]!.selectionne, rows[0]!.queued]).toEqual([false, true]);
    expect(rows[1]!.queued).toBe(false);
  });

  it("counts and searches", () => {
    const rows = participantRows(c, members, contacts);
    expect(counts(rows)).toEqual({ all: 3, selected: 2, unpaid: 1, paid: 1 });
    expect(filterRows(rows, "zoe").map((r) => r.nom)).toEqual(["DURAND"]);
    expect(filterRows(rows, "")).toHaveLength(3);
    expect(countLine(counts(rows), 3)).toBe("2 compétiteurs sélectionnés sur 3");
  });

  const climber = (adherent_id: number, categorie: Category | "", sex: "F" | "H" | null, selectionne = true) => ({
    adherent_id,
    nom: `N${adherent_id}`,
    categorie,
    sex,
    selectionne,
  });
  const ladder = comp({
    participants: [
      climber(1, "VETERAN_1", "H"),
      climber(2, "U13", "H"),
      climber(3, "", "F"),
      climber(4, "U13", "F", false),
      climber(5, "U11", null),
      climber(6, "SENIOR", "F"),
      { nom: "INCONNU", selectionne: false },
    ],
  });

  it("puts competitors in category and sex sections, youngest first, girls first, then without category and unidentified", () => {
    const rows = participantRows(ladder, [], []);
    expect(categoryRows(rows).map(([section, list]) => [section, list.map((r) => r.adherent_id ?? null)])).toEqual([
      ["U11", [5]],
      ["U13 F", [4]],
      ["U13 H", [2]],
      ["Sénior F", [6]],
      ["Vétéran 1 H", [1]],
      [NO_CATEGORY_SECTION, [3]],
      [UNIDENTIFIED, [null]],
    ]);
  });

  it("offers every category and sex of the list, selected or not, and combines it with the search", () => {
    const rows = participantRows(ladder, [], []);
    expect(categoryFilters(rows).slice(0, 3)).toEqual([
      { section: "U11", n: 1 },
      { section: "U13 F", n: 1 },
      { section: "U13 H", n: 1 },
    ]);
    expect(categoryFilters(rows)).toHaveLength(7);
    expect(filterRows(rows, "", "U13 F").map((r) => r.adherent_id)).toEqual([4]);
    expect(filterRows(rows, "N2", "U13 F")).toEqual([]);
    expect(countLine(counts(rows), 1, "U13 F")).toBe("1 compétiteur en « U13 F »");
  });

  it("tells who paid, who was never invited, and their ranking", () => {
    const [leo, zoe, max] = c.participants!;
    expect([hasPaid(leo!), hasPaid(zoe!), hasPaid({ ...leo!, statut_paiement: "annule_reporte" })]).toEqual([true, false, false]);
    expect([isNotInvited(max!), isNotInvited(zoe!)]).toEqual([true, false]);
    expect(rankingText(leo!)).toBe("🥇 1er");
    expect(rankingText({ classement: "4", total_categorie: 23 })).toBe("4 / 23");
    expect(rankingText({ resultat_ffme: "12e" })).toBe("12e");
    expect(rankingText({})).toBe("");
  });

  it.each([
    ["1", "🥇", "gold"],
    ["2", "🥈", "silver"],
    ["3", "🥉", "bronze"],
    ["4", "", "slate"],
    ["", "", "slate"],
  ])("gives rank %s the medal %s and the %s pill", (classement, icon, color) => {
    expect(podiumIcon({ classement })).toBe(icon);
    expect(rankingColor({ classement })).toBe(color);
  });

  it("finds members to add, not listed yet", () => {
    const all: MemberSlot[] = [
      { id: 1, last_name: "MARTIN", first_name: "Léo" },
      { id: 4, last_name: "MARTINEZ", first_name: "Éva", licence_ffme: "123456" },
    ];
    expect(memberMatches(all, c, "m")).toEqual([]);
    expect(memberMatches(all, c, "mart").map((m) => m.id)).toEqual([4]);
    expect(memberMatches(all, c, "eva").map((m) => m.id)).toEqual([4]);
    expect(memberMatches(all, c, "1234").map((m) => m.id)).toEqual([4]);
  });

  it("asks the server for the members at the competitor statuses only", () => {
    expect(competitionMembersRead()).toEqual({ path: "/api/competition-members", query: { status: ["Terminé"] } });
    expect(competitorStatusesLabel).toBe("« Terminé »");
  });

  it("exports the participants with their category", () => {
    const rows = participantCsv(participantRows(ladder, [], []));
    expect(rows[0]!.slice(0, 4)).toEqual(["Nom", "Prénom", "N° Licence", "Catégorie"]);
    expect(rows.slice(1).map((r) => r[3])).toEqual(["U11", "U13 F", "U13 H", "Sénior F", "Vétéran 1 H", "", ""]);
  });

  it("exports the participants", () => {
    const rows = participantCsv(participantRows(c, members, contacts));
    expect(rows[0]!.slice(0, 3)).toEqual(["Nom", "Prénom", "N° Licence"]);
    expect(rows.slice(1).map((r) => [r[0], r[4], r[5], r[6]])).toEqual([
      ["ABEL", "", "Non", "Non invité"],
      ["DURAND", "", "Oui", "En attente"],
      ["MARTIN", "1er", "Oui", "Payé"],
    ]);
  });

  it("builds one card per contact, e-mail on the athlete's card only", () => {
    const p = { nom: "DUPONT", prenom: "Lucas", email: "lucas@test.fr" };
    const member: MemberSlot = {
      id: 10,
      last_name: "DUPONT",
      first_name: "Lucas",
      email_primary: "lucas@test.fr",
      email_secondary: "maman@test.fr",
    };
    const contact: CompetitorContact = {
      adherent_id: 10,
      last_name: "DUPONT",
      first_name: "Lucas",
      phone: "06 00 11 22 33",
      creneau_groupe: "",
      emergency_contacts: [
        { name: "Dupont Marie", phone: "06 11 11 11 11" },
        { name: "Dupont Jean", phone: "06 22 22 22 22" },
        { name: "Dupont Anna", phone: "06 33 33 33 33" },
      ],
      emergency1_name: "Dupont Marie",
      emergency1_phone: "06 11 11 11 11",
      emergency2_name: "Dupont Jean",
      emergency2_phone: "06 22 22 22 22",
    };
    expect(athleteContactCards(p, member, contact)).toEqual([
      { role: "athlete", title: "🧗 Athlète", name: "Lucas DUPONT", phone: "06 00 11 22 33", email: "lucas@test.fr" },
      { role: "emergency", title: "🚨 Contact d'urgence 1", name: "Dupont Marie", phone: "06 11 11 11 11", email: "" },
      { role: "emergency", title: "🚨 Contact d'urgence 2", name: "Dupont Jean", phone: "06 22 22 22 22", email: "" },
      { role: "emergency", title: "🚨 Contact d'urgence 3", name: "Dupont Anna", phone: "06 33 33 33 33", email: "" },
    ]);
  });

  it("lists every contact of a competitor as a link, and reads a copy saved offline before the list existed", () => {
    const entry = { adherent_id: 2, last_name: "", first_name: "", phone: "", creneau_groupe: "" };
    const three: CompetitorContact = {
      ...entry,
      emergency_contacts: [
        { name: "A", phone: "01" },
        { name: "Sans numéro", phone: "" },
        { name: "C", phone: "03" },
      ],
      emergency1_name: "",
      emergency1_phone: "",
      emergency2_name: "",
      emergency2_phone: "",
    };
    const competition = {
      id: 1,
      nom: "Coupe",
      participants: [{ adherent_id: 2, nom: "X", prenom: "Y", urgence_nom: "Copie", urgence_tel: "0600" }],
    };
    const row = participantRows(competition, [], [three])[0]!;
    expect(row.emergency).toEqual([
      { name: "A", phone: "01" },
      { name: "C", phone: "03" },
    ]);
    expect(row.contacts.map((card) => card.title)).toEqual([
      "🧗 Athlète",
      "🚨 Contact d'urgence 1",
      "🚨 Contact d'urgence 2",
      "🚨 Contact d'urgence 3",
    ]);

    const saved: SavedCompetitorContact = {
      ...three,
      emergency_contacts: null,
      emergency1_name: "Ancien",
      emergency1_phone: "01",
      emergency2_name: "Autre",
      emergency2_phone: "02",
    };
    expect(participantRows(competition, [], [saved])[0]!.emergency).toEqual([
      { name: "Ancien", phone: "01" },
      { name: "Autre", phone: "02" },
    ]);
  });

  it("uses the copy made when the member was added only without a competitor entry", () => {
    const competition = {
      id: 1,
      nom: "Coupe",
      participants: [{ adherent_id: 2, nom: "X", prenom: "Y", urgence_nom: "Copie", urgence_tel: "0600" }],
    };
    expect(participantRows(competition, [], [])[0]!.contacts[1]).toMatchObject({ name: "Copie", phone: "0600" });
    const emptied: CompetitorContact = {
      adherent_id: 2,
      last_name: "",
      first_name: "",
      phone: "",
      creneau_groupe: "",
      emergency_contacts: [],
      emergency1_name: "",
      emergency1_phone: "",
      emergency2_name: "",
      emergency2_phone: "",
    };
    expect(participantRows(competition, [], [emptied])[0]!.emergency).toEqual([]);
  });

  it("handles empty or partial contacts gracefully", () => {
    const p = { nom: "SOLO", prenom: "Han" };
    const cards = athleteContactCards(p);
    expect(cards).toHaveLength(2);
    expect(cards[0]!.name).toBe("Han SOLO");
    expect(cards[0]!.phone).toBe("");
    expect(cards[0]!.email).toBe("");
    expect(cards[1]).toEqual({ role: "emergency", title: "🚨 Contact d'urgence", name: "", phone: "", email: "" });
  });
});
