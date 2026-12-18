# Plan: Competition prices by age category

> Source PRD: design interview of 2026-12-16 (no separate document; the user stories and decisions are below)

A competition usually has one price, but some have another price for the senior categories, or one per category.
Today `prix` is a single amount, used for the balance, the cash/cheque form and the e-mails.

## User stories

1. As a coach, I set a default price and custom prices for one or more age categories.
2. As a coach, I edit or remove a custom price, and the default applies again.
3. As a coach, I can't give a category two prices or save an incomplete row.
4. As a user, I see each category's price on the competition page.
5. As a coach, I see the right amount due in the balance and in the cash/cheque form.
6. As a competitor, I receive an e-mail with the price for my category.
7. As a coach, I can spot a competitor who paid the wrong amount.
8. As the club, I get an "all paid" e-mail with the correct prices and any mismatches.

## Architectural decisions

Durable decisions that apply across all phases:

- **Schema**: `prix` stays and is the default price. New optional field `prix_categories` on the competition document,
  a map of category code → price in euros: `{"SENIOR": 25, "VETERAN_1": 25, "U11": 12}`. One entry per category, so a
  duplicate cannot be stored.
- **No data migration**: competitions are Firestore documents; a missing `prix_categories` means no custom price.
- **Categories**: the existing `Category` codes (U11 … VETERAN_2), by age only; sex is ignored.
- **Price of a competitor**: the price of their `categorie` (copied when they were added to the competition) if it has
  one, else `prix`. A competitor without a category pays `prix`. This rule is written once on the server and once in the
  Vue app (which computes the balance itself, offline too).
- **Always the current price**: no price is stored per competitor. A price change applies to everyone, including those
  who have already paid (the balance then shows an amount due or a credit), without a warning on save.
- **Routes**: no new route. `POST /api/competitions` and `PATCH /api/competitions/{id}` accept `prix_categories` (known
  categories only, prices ≥ 0). On PATCH, a missing field leaves the prices unchanged and `{}` removes them all. The
  competition returned by the API carries the field. Roles unchanged (coach writes).
- **Payment status**: unchanged. Any HelloAsso payment still marks the competitor « Payé », whatever its amount.
- **Delivery**: one branch (`feat/multi_comp_pricing`), one commit per phase, one PR. **Phases 1 to 3 go to production
  together**: with phase 1 alone, e-mails would still ask for the default price.

Out of scope: results poster, Excel and PDF exports (no price in them today), blocking or refusing a payment,
price freeze per competitor, price by sex.

---

## Phase 1: Set and see prices by category

**User stories**: 1, 2, 3, 4

### What to build

In the create/edit form, the price leaves « Informations complémentaires » for a block « Tarifs » of its own, always
visible, between the dates and « Informations complémentaires ». It holds the default price and a button
« + Ajouter un tarif par catégorie ». Each added row is one price for one or more categories, with a button to remove it.
Categories used in a row are not offered in the others. On reopening, categories with the same custom price are grouped
in one row.

The prices are saved with the competition and shown on its page: all of them in the header, and one per category heading
as soon as there is a custom price.

### Acceptance criteria

- [ ] A competition can be created with a default price only, exactly as before (an empty default price is saved as 0)
- [ ] A competition can be created with one custom price covering several categories, and reopens with the same rows
- [ ] A category already used in a row cannot be picked in another; the add button disappears once all eight are used
- [ ] Categories without a price: error « Indiquez un prix. »; a price without a category: error « Choisissez au moins une
      catégorie. »; a completely empty row is ignored; 0 typed in is accepted (free)
- [ ] A custom price equal to the default is accepted and kept
- [ ] Removing a custom price and saving applies the default price to that category again
- [ ] The API refuses an unknown category or a negative price; a PATCH without `prix_categories` leaves the prices unchanged
- [ ] Other writes to the competition (participants, payments, results) keep the custom prices
- [ ] Single price: header and headings look as they do today
- [ ] With a custom price: every heading shows its price, « Sans catégorie » and default-price ones included, and the header
      lists them all (« Défaut : 15 € · U11 : 12 € · Sénior, Vétéran 1, Vétéran 2 : 25 € »)
- [ ] Existing competitions, and copies cached on a phone before the update, display without `prix_categories`

---

## Phase 2: Correct amounts due

**User stories**: 5

### What to build

Every amount due follows the competitor's category: the season balance (lines, totals, CSV) and the amount prefilled when
a coach records a cash or cheque payment.

### Acceptance criteria

- [ ] With a 15 € default and Sénior at 25 €, a selected Sénior owes 25 € and a selected U13 owes 15 € in the balance
- [ ] A competitor without a category owes the default price
- [ ] Balance totals and CSV use the same amounts
- [ ] Cancelled participations keep their current rules (lost: balanced; carried over: credit)
- [ ] The cash/cheque form is prefilled with the competitor's own price and stays editable
- [ ] Changing a custom price changes the amount due of everyone in that category, including those who have paid
- [ ] The balance is correct offline, from the cached competitions

---

## Phase 3: Correct price in competitor e-mails

**User stories**: 6

### What to build

The variable `{montant_competition}` holds the price of each recipient, in the preview and in the e-mail sent. Existing
templates need no edit.

### Acceptance criteria

- [ ] One send to a Sénior and a U13 gives each their own price
- [ ] The preview shows the same amount as the e-mail the previewed competitor receives
- [ ] A recipient without a category, or not in the competition's list, gets the default price
- [ ] The category comes from the stored competition, not from the request sent by the page
- [ ] A single-price competition sends the same e-mails as before

---

## Phase 4: Payment mismatches

**User stories**: 7, 8

### What to build

A competitor whose paid amount differs from their price is flagged in orange on the competition page, still « Payé ». The
"all paid" e-mail to the club lists the competition's prices instead of a single unit price, and flags the same
competitors. It is sent at the same moment as today.

### Acceptance criteria

- [ ] A Sénior who paid 15 € for a 25 € price shows « Payé (15 € sur 25 €) » in orange, on the table and on the cards
- [ ] An exact payment looks as it does today; overpayments are flagged too
- [ ] No flag for a cancelled competitor, nor when the expected price is 0 € (it can mean that no price was entered)
- [ ] The "all paid" e-mail lists every price, and shows the paid and expected amounts of each mismatch (HTML and text)
- [ ] The e-mail of a single-price competition without mismatch keeps its current content
- [ ] The status and the sending conditions of the e-mail are unchanged

---

## Every phase

- [ ] Tests for the new behaviour; all CI checks pass (backend, API contract, frontend)
- [ ] `openapi.json` and the generated API types are up to date when the API changes
- [ ] `APP_VERSION` and `VERSION` bumped together
