import { describe, expect, it } from "vitest";
import { participantRows, type Competition } from "../competitions";
import { renderTemplate } from "../../../lib/templateVariables";
import { audience, defaultTemplate, sendBody, sentMessage, variables } from "./email";

const COMP: Competition = {
  id: 10,
  nom: "Coupe",
  id_ffme: "EVT-9",
  prix: 15.5,
  date_competition: "2027-03-14",
  date_fin: "2027-03-15",
  whatsapp_link: "https://chat",
  participants: [
    { adherent_id: 1, nom: "Martin", prenom: "Léo", selectionne: true, statut_paiement: "paye", email: "leo@x.fr", num_licence: "123" },
    { adherent_id: 2, nom: "Durand", prenom: "Zoé", selectionne: true, statut_paiement: "en_attente", email: "" },
    { adherent_id: 3, nom: "Abel", prenom: "Max", selectionne: false, email: "max@x.fr" },
    { adherent_id: null, nom: "Inconnu", selectionne: true },
  ],
};
const ROWS = participantRows(COMP, [{ id: 2, email_primary: "", email_secondary: "zoe@x.fr" }], []);

describe("competition e-mail", () => {
  it("picks the audience among the known members", () => {
    expect(audience(ROWS, "selected").map((r) => r.adherent_id)).toEqual([1, 2]);
    expect(audience(ROWS, "unpaid").map((r) => r.adherent_id)).toEqual([2]);
    expect(audience(ROWS, "all").map((r) => r.adherent_id)).toEqual([1, 2, 3]);
  });

  it("fills the competition's variables as the server does", () => {
    const values = variables(COMP, ROWS[0]);
    expect(
      renderTemplate(
        "{First_Name} {last_name} : {name_competition} n°{no_competition} du {date_competition}, {montant_competition} €. {bloc_whatsapp} {inconnu}",
        values,
      ),
    ).toBe(
      "Léo MARTIN : Coupe n°EVT-9 du 14/03/2027 au 15/03/2027, 15,50 €. Voici le lien du groupe WhatsApp dédié à cette compétition : https://chat {inconnu}",
    );
    expect(variables({ ...COMP, date_fin: "2027-03-14" }, undefined).date_competition).toBe("14/03/2027");
    expect(variables(COMP, undefined).competition_deadline).toBe("07/03/2027");
    expect(variables({ ...COMP, deadline: "2027-03-05" }, undefined).competition_deadline).toBe("05/03/2027");
  });

  it("shows the previewed competitor the price of their category, as in the e-mail they receive", () => {
    const competition: Competition = {
      ...COMP,
      prix: 15,
      prix_categories: { SENIOR: 25.5 },
      participants: [
        { adherent_id: 1, nom: "Martin", categorie: "SENIOR" },
        { adherent_id: 2, nom: "Durand", categorie: "U13" },
        { adherent_id: 3, nom: "Abel", categorie: "" },
      ],
    };
    const amounts = participantRows(competition, [], []).map((row) => [row.nom, variables(competition, row).montant_competition]);
    expect(Object.fromEntries(amounts)).toEqual({ Martin: "25,50", Durand: "15", Abel: "15" });
  });

  it("offers the club's competition template first", () => {
    const t = (name: string) => ({ name, subject: "", body: "", sender_email: "", sender_name: "", kind: "competition" as const });
    expect(defaultTemplate([t("Bienvenue"), t("Compétition - relance"), t("Compétition - 1er Inscription")])!.name).toBe(
      "Compétition - 1er Inscription",
    );
    expect(defaultTemplate([t("Bienvenue")])!.name).toBe("Bienvenue");
    expect(defaultTemplate([])).toBeUndefined();
  });

  it("sends to the recipients with an address, the secondary one when needed", () => {
    const body = sendBody(COMP, audience(ROWS, "selected"), " Sujet ", "Texte ");
    expect(body).toEqual({
      subject: "Sujet",
      body: "Texte",
      competition_id: 10,
      recipients: [
        { id: 1, first_name: "Léo", last_name: "Martin", email: "leo@x.fr", num_licence: "123" },
        { id: 2, first_name: "Zoé", last_name: "Durand", email: "zoe@x.fr", num_licence: "" },
      ],
    });
  });
});

describe("sentMessage", () => {
  it("counts the failures and says when the send is missing from the history", () => {
    expect(sentMessage({ sent_count: 2, errors_count: 0, log_notice: null })).toBe("✅ 2 e-mail(s) envoyé(s) avec succès.");
    expect(sentMessage({ sent_count: 2, errors_count: 1, log_notice: "x" })).toBe(
      "✅ 2 e-mail(s) envoyé(s) avec succès, 1 en échec. ⚠️ Envoyé, mais non enregistré dans l'historique.",
    );
  });
});
