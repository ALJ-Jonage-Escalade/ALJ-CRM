# Plan: Parent judge statistics (« Statistiques des juges parents »)

> Source PRD: design interview (grilling) of 2026-12-20 (no separate document; the user stories and decisions are below).
> Follows `plans/judges.md` and `plans/competition-judges.md`. **Status: phase 1 built (awaiting review), phase 2 not started.**

A second table on Adhérents › Juges, under the list of judges: for each judge with children in the club, the competitions
they judged against the competitions their children entered. Today a parent judge is linked to one child, and a member
judge to none, so the links between judges and children come first.

## User stories

1. As an admin, I link a judge (member or parent) to several children, and unlink them.
2. As an admin, I choose which linked child gives a parent judge's address.
3. As a coach, I compare, for this season, the competitions a judge judged and those their children entered.
4. As a coach, I see when another judge shares the same children.
5. As a coach, I see the detail behind the figures, past seasons included.
6. As an admin adding a parent judge, I get their other children suggested.
7. As an admin, I am told when a judge may have a child not linked yet (a sibling who joins later, for example).
8. As an admin, I dismiss a wrong suggestion for good.

## Decisions

| # | Decision |
|---|---|
| D1 | **Every judge with at least one linked child is listed**, `MEMBER` or `PARENT`: `PARENT` only means « no member record », a climbing parent is a `MEMBER` |
| D2 | **A child entered a competition when `selectionne`**, upcoming competitions included. Same logic as the judges (assigned = attended); `present` depends on a manual check-in. A no-show still counts |
| D3 | **Distinct competitions**: one counts once when at least one linked child is selected, whatever the number of siblings. Entries would penalise large families: a parent judges a competition only once |
| D4 | **A multi-day competition counts once**, even with a child on day 1 and another on day 2: very rare, accepted |
| D5 | **Current season** (September to August, undated competitions included) in the table, past seasons in the panel: the rules of `plans/competition-judges.md` S1 to S3 |
| D6 | **Every competition judged counts**, also without their child |
| D7 | **« Écart » = judged − children's**, the largest shortfall first. Neutral: no colour, no quota wording, no percentage |
| D8 | **Counted per judge**, never by family. « avec DUPONT Paul » is shown when another judge is linked to one of the same children |
| D9 | **A link is always confirmed by an admin**: contacts are free text and can be a grandparent or a neighbour |
| D10 | **A dismissed suggestion is remembered**, else the « à vérifier » count never reaches zero. Unlinking a child dismisses the pair. A dismissed child can still be linked by hand |
| D11 | **A parent judge keeps a reference child** (`judges.user_id`): address, season, link to the record. Always linked, can't be unlinked; choosing another linked child swaps the two |

## Architectural decisions

Durable decisions that apply across all phases:

- **Schema**: new table `judge_children`, SQLite cache replicated to Firestore (`crm_judge_children`):

  | Column | Content |
  |---|---|
  | `id` | own key, as the other replicated tables |
  | `judge_id` → `judges.id` | the judge |
  | `user_id` → `users.id` | the child |
  | `status` | `linked` or `dismissed` |
  | `created_at`, `updated_at` | |

  Unique on (`judge_id`, `user_id`). Tracked by the replication, with both references declared, so that a renumbered
  judge or member keeps their links.
- **Linked children of a judge** = the reference child (`PARENT` only) + the `linked` rows, each child once. This rule is
  written in one place on the server.
- **No data migration**: the current parent judges have their reference child, so they are in the table from the first release.
- **Children's competitions**: a competitor's `adherent_id` is the member's `user_id`, the same in every season, so no name matching.
- **Computed on read**, nothing stored, from the same competition list as the current statistics. Competitions unreadable → 503, never zeros.
- **Routes** (Pydantic `response_model`, regenerated API contract, route inventory):
  - `GET /api/judges` (coach): each judge also has their children, the judges sharing them, and the children's competitions by season
  - `PUT /api/judges/{judge_id}/children/{user_id}` (admin), body `{status}`: links or dismisses a child
  - `PUT /api/judges/{judge_id}/reference-child` (admin), body `{user_id}`: one of the linked children of a parent judge
  - `GET /api/judges/child-suggestions` (admin, **reads included**: to declare as such, the reads of `/api/judges` being open
    to coaches): suggestions for every judge
  - `POST /api/judges/child-suggestions` (admin), body: the name, phone and e-mail of a parent being added (personal
    details, so never in the URL)
- **Roles**: coaches read the table and the children; admins edit; suggestions are for admins only; readonly sees nothing.
- **Deleting a judge** deletes their `judge_children` rows in the same transaction (`plans/judges.md` D10).
- **Versioning**: `APP_VERSION` and `VERSION` bumped with each phase.

Left out on purpose: a family row, splitting the count between parents, a season selector, an export, a presence-based
count, a judging quota, links created without confirmation.

---

## Phase 1: links and statistics

**User stories**: 1, 2, 3, 4, 5

### What to build

The panel of any judge gets an « Enfants » section: the linked children, each opening their record. An admin adds a child by
searching the members, unlinks one, and for a parent chooses the reference child (marked « adresse »).

Under the list of judges, the « Statistiques des juges parents » table:

| Nom | Enfants | Compét. jugées | Compét. des enfants | Écart |
|---|---|---|---|---|
| DUPONT Marie (avec DUPONT Paul) | Léa, Tom | 2 | 5 | −3 |
| MARTIN Paul | Hugo | 4 | 4 | 0 |

« Compét. des enfants » has the tooltip « Compétitions où au moins un enfant est sélectionné, à venir comprises ». The columns
are sortable and a row opens the judge's panel. The name search filters both tables; discipline, level and validity only the first.

The panel lists, by season, the competitions the children entered, with their names and whether the judge judged each one.
The development seed gets siblings, a couple of judges and a member judge with children.

### Acceptance criteria

- [ ] An existing parent judge is in the table, with their child, without any action
- [ ] A member judge is in the table once a child is linked, and leaves it when the last one is unlinked
- [ ] Two siblings selected for the same competition count 1; for two different ones, 2
- [ ] A child listed but not selected, or cancelled, does not count
- [ ] A competition judged without their child counts as judged
- [ ] Undated and upcoming competitions count in the current season; the season changes on 1 September
- [ ] A judge whose children entered nothing shows 0; the largest shortfall comes first
- [ ] Two judges sharing a child each show « avec … » and their own count
- [ ] The panel shows past seasons, and the children entered in each competition
- [ ] Unlinking the reference child is refused; choosing another one keeps both linked and changes the address
- [ ] Unknown judge or child → 404; a member can't be their own child; a reference child who isn't linked is refused
- [ ] Deleting a judge deletes their links; the links survive a cache rebuild from Firestore
- [ ] A coach reads but gets 403 on writes; readonly gets 403
- [ ] Competitions unreadable → 503

---

## Phase 2: suggestions

**User stories**: 6, 7, 8

### What to build

The server compares a judge with the emergency contacts and payers of the members of every season:

- **strong match**: same phone as a contact (+33, 0033 and 0 alike), or same e-mail as a payer
- **weak match**: same name as a contact or payer, whatever the order, case and accents

The judge themself, their linked children and the dismissed ones are never suggested. Adults can be (a spouse with the same
emergency contact): the admin dismisses them.

Adding a parent judge lists the children found once the parent's details are known, strong matches ticked, weak ones not.
Saving creates the judge and the ticked links together.

Later, an admin sees « 1 enfant possible » on the judge's row, and in the panel « Enfant possible : Tom DUPONT (même
téléphone) » with « Lier » and « Ignorer ». Under the statistics table, « 3 juges ont des enfants possibles à vérifier » opens the list
of these judges: a member judge without any link is not in the table, so they would go unnoticed.

### Acceptance criteria

- [ ] Same phone in another format → suggested and ticked; same name only, words swapped → suggested, not ticked
- [ ] An empty phone, e-mail or name never matches another empty one
- [ ] A child matching in several ways or seasons is suggested once, with the strongest reason
- [ ] Adding a parent with two ticked children links both; when the save is refused, nothing is created
- [ ] « Lier » adds the child to the statistics; « Ignorer » removes the suggestion, still gone after a reload
- [ ] An unlinked child is not suggested again; a dismissed child can be linked by hand
- [ ] A sibling who joins later is suggested for an existing judge
- [ ] The « à vérifier » line counts the judges left to check and disappears at zero
- [ ] A coach sees no suggestion and gets 403 on the suggestion routes, reads included
- [ ] Suggestions unreadable: the two tables still show
