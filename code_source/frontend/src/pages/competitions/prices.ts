/* Prices of a competition: `prix` is the default one, `prix_categories` holds the categories with a price of their own
   (missing in copies saved on a device before the field existed). */
import { CATEGORY_ORDER, categoryLabel, type Category } from "../../lib/category";
import { formatEuros } from "../../lib/format";
import { amountText } from "../../lib/templateVariables";
import type { Competition, Participant } from "./competitions";

type Prices = Pick<Competition, "prix" | "prix_categories">;

export interface PriceGroup {
  price: number;
  categories: Category[];
}

/** The custom prices, categories of the same price together, youngest first. */
export function priceGroups(competition: Prices): PriceGroup[] {
  const groups = new Map<number, Category[]>();
  for (const category of CATEGORY_ORDER) {
    const price = competition.prix_categories?.[category];
    if (price !== undefined) {
      groups.set(price, [...(groups.get(price) ?? []), category]);
    }
  }
  return [...groups].map(([price, categories]) => ({ price, categories }));
}

export const hasCustomPrices = (competition: Prices): boolean => priceGroups(competition).length > 0;

/** « 15 € », shorter than formatEuros: several prices share one line. */
export const shortEuros = (price: number): string => `${amountText(price)} €`;

/** « 15,00 € », or every price when some categories have their own: « Défaut : 15 € · U11 : 12 € · Sénior : 25 € ». */
export function pricesText(competition: Prices): string {
  const groups = priceGroups(competition);
  if (!groups.length) {
    return formatEuros(competition.prix);
  }
  const customTexts = groups.map(({ price, categories }) => `${categories.map(categoryLabel).join(", ")} : ${shortEuros(price)}`);
  return [`Défaut : ${shortEuros(competition.prix ?? 0)}`, ...customTexts].join(" · ");
}

/** What a competitor of this category pays; the default price without a category. */
export function priceOf(competition: Prices, category: Category | "" | null | undefined): number {
  const customPrice = category ? competition.prix_categories?.[category] : undefined;
  return customPrice ?? competition.prix ?? 0;
}

/** Paid, but not the expected price (to the cent); never for a price of 0 €, which can mean that none was entered. The server has the
    same rule for the « all paid » e-mail (src/services/competitions/all_paid_notification.py _is_mismatch). */
export function isPaymentMismatch(participant: Pick<Participant, "statut_paiement" | "montant_paye">, expectedPrice: number): boolean {
  const paid = Number(participant.montant_paye ?? 0);
  return participant.statut_paiement === "paye" && expectedPrice > 0 && Math.round(paid * 100) !== Math.round(expectedPrice * 100);
}

/** « · 25 € », the end of a section heading; "" when everyone pays the same price. Several prices only for a section
    mixing categories (unidentified competitors). */
export function sectionPriceText(competition: Prices, rows: readonly Pick<Participant, "categorie">[]): string {
  if (!hasCustomPrices(competition)) {
    return "";
  }
  const prices = new Set(rows.map((row) => priceOf(competition, row.categorie)));
  return ` · ${[...prices].map(shortEuros).join(" / ")}`;
}
