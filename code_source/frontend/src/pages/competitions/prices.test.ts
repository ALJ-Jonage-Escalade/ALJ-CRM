import { describe, expect, it } from "vitest";
import type { Competition } from "./competitions";
import { isPaymentMismatch, priceOf, pricesText, sectionPriceText } from "./prices";

const comp = (change: Partial<Competition>): Competition => ({ id: 1, nom: "C", participants: [], ...change });

describe("pricesText", () => {
  it("shows the single price as before, with or without the field (older cached copies)", () => {
    expect(pricesText(comp({ prix: 15 }))).toBe("15,00\u00a0€");
    expect(pricesText(comp({ prix: 15, prix_categories: {} }))).toBe("15,00\u00a0€");
  });

  it("lists the default price then the custom ones, categories of the same price together, youngest first", () => {
    const prices = { VETERAN_2: 25, SENIOR: 25, U11: 12, VETERAN_1: 25 };
    expect(pricesText(comp({ prix: 15, prix_categories: prices }))).toBe(
      "Défaut : 15\u00a0€ · U11 : 12\u00a0€ · Sénior, Vétéran 1, Vétéran 2 : 25\u00a0€",
    );
  });
});

describe("priceOf", () => {
  it("is the category's own price, free included, else the default one", () => {
    const competition = comp({ prix: 15, prix_categories: { SENIOR: 25, U11: 0 } });
    expect([priceOf(competition, "SENIOR"), priceOf(competition, "U11"), priceOf(competition, "U13")]).toEqual([25, 0, 15]);
    expect([priceOf(competition, ""), priceOf(competition, undefined)]).toEqual([15, 15]);
    expect(priceOf(comp({ prix: 15 }), "SENIOR")).toBe(15);
    expect(priceOf(comp({}), "SENIOR")).toBe(0);
  });
});

describe("sectionPriceText", () => {
  it("shows the price of every section once a category has its own, nothing otherwise", () => {
    const competition = comp({ prix: 15, prix_categories: { SENIOR: 25 } });
    expect(sectionPriceText(competition, [{ categorie: "SENIOR" }])).toBe(" · 25\u00a0€");
    expect(sectionPriceText(competition, [{ categorie: "" }])).toBe(" · 15\u00a0€");
    expect(sectionPriceText(comp({ prix: 15 }), [{ categorie: "SENIOR" }])).toBe("");
  });

  it("lists the prices of a section mixing categories (« Non identifiés »)", () => {
    const competition = comp({ prix: 15, prix_categories: { SENIOR: 25 } });
    expect(sectionPriceText(competition, [{ categorie: "SENIOR" }, { categorie: "U11" }])).toBe(" · 25\u00a0€ / 15\u00a0€");
  });
});

describe("isPaymentMismatch", () => {
  const paid = (amount: number) => ({ statut_paiement: "paye", montant_paye: amount });

  it("flags a paid amount below or above the price, not an exact one", () => {
    expect([isPaymentMismatch(paid(15), 25), isPaymentMismatch(paid(30), 25), isPaymentMismatch(paid(25), 25)]).toEqual([
      true,
      true,
      false,
    ]);
    expect(isPaymentMismatch(paid(0.1 + 0.2), 0.3)).toBe(false); // the same to the cent
  });

  it("ignores a price of 0 € (maybe not entered), a cancelled competitor and one who has not paid", () => {
    expect(isPaymentMismatch(paid(15), 0)).toBe(false);
    for (const status of ["annule_perdu", "annule_reporte", "en_attente"]) {
      expect(isPaymentMismatch({ statut_paiement: status, montant_paye: 15 }, 25)).toBe(false);
    }
  });
});
