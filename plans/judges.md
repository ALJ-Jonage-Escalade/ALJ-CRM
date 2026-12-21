# Plan: Judges (« Juges »)

> Source: design interview (grilling) of 2026-12-10. **Status: phases 1 (2.67.0, automatic adding 2.68.0) and 2 (2.69.0, typed member diplomas 2.70.0) built, phases 3 and 4 to do.**

A sub-page of Adhérents listing the club's competition judges. A judge is either a member, or the parent of a member
who has no record of their own in the CRM.

## Data format decisions

| # | Decision |
|---|---|
| D1 | **The type depends on the person's record**: `MEMBER` when they have their own `users` row (even if they are also a parent), `PARENT` otherwise |
| D2 | **Every judge has a row**, added by the FFME import (D11) or by an admin. A `MEMBER` row only holds the link: name, contact details, licence and diplomas are read live from the member, never copied |
| D3 | **Member diplomas come from the FFME import** (`users.raw_diplomas`). The FFME export drops a diploma whose holder missed the 4-year continuing training (confirmed by the owner), so no date is stored for members. An admin can type their judge diplomas while the file is behind: written in the same field, in the FFME wording, so the next import replaces them (the other diplomas are kept) |
| D4 | **An empty « Diplômes » cell erases the stored diplomas** at the FFME import (today it keeps them). Diplomas only: licence, passports and health document keep the current rule. The preview shows the removal. A file without the « Diplômes » column changes nothing |
| D5 | **Parent qualifications** are a JSON array on the row, one entry per discipline, highest level only. Can be empty |
| D6 | **Expiry is computed, never stored**: `date` + 4 years for N1 to N3, end of the sporting season for `local`. An expired judge stays listed |
| D7 | **A parent is linked to one child**, who gives the address. A child can have two parent judges; a member is a judge only once. Extended by `plans/parent-judge-statistics.md`: this child is the reference child, and any judge can be linked to several children |
| D8 | **Parent details are copied once** from the child's emergency contacts or HelloAsso payer (or typed), then independent. No link to an emergency contact: those rows are reused by position |
| D9 | **E-mail, phone and licence are optional for a parent** (the e-mail was required at first) |
| D10 | **Removing a judge deletes the row**: no archive, no history. The Firestore tombstone keeps only the key |
| D11 | **The FFME import adds a member to the judges with their first judge diploma** (none stored before, one in the file). So a judge removed by an admin is not added back by the next import, unless the diploma disappears then returns. The import never removes a judge |

Left out on purpose: « Président de jury », a comment field, a flag for member judges who did not renew, siblings
(since added by `plans/parent-judge-statistics.md`),
converting a parent into a member (delete, then add again as a member), detecting a parent who registers.

## Table

`judges`, SQLite cache replicated to Firestore (`crm_judges`):

| Column | `MEMBER` | `PARENT` |
|---|---|---|
| `id` | ✔ | ✔ |
| `type` | `MEMBER` | `PARENT` |
| `user_id` → `users.id` | the judge | the child |
| `last_name`, `first_name` | empty | required |
| `email` | empty | optional |
| `phone` | empty | optional |
| `licence_ffme` | empty | optional |
| `qualifications` (JSON, default `[]`) | `[]` | see below |
| `created_at`, `updated_at` | ✔ | ✔ |

- Partial unique index on `user_id` where `type = 'MEMBER'` (D7)
- `cloud_sync/common.py`: `judges` in `TRACKED_TABLES`, and `("judges", "user_id")` in `REFERENCES["users"]`; without
  it, a renumbered member leaves their judge row on another member's id

### Qualifications (parents)

```json
[
  {"discipline": "bloc", "level": "N1", "date": "2024-03-16"},
  {"discipline": "difficulte", "level": "local", "date": "2026-10-04"}
]
```

- `discipline`: `bloc` | `difficulte`; `level`: `local` | `N1` | `N2` | `N3`. The label (« Juge de bloc 1 ») is built
  from them
- `date`: diploma obtained, or last renewed by continuing training. A renewal or a new level replaces the entry
- Reference: [FFME, Cursus juges 2025-2026](https://www.ffme.fr/wp-content/uploads/2025/10/251015-Cursus-juges-2025-2026.pdf)

### FFME wording (members)

Labels seen in the licensee export of 2026-11-19, separated by commas in the « Diplômes » cell: « Juge de bloc local »,
« Juge de difficulté local », « Juge de difficulté 1 ». So: « Juge de <bloc|difficulté> <local|1|2|3> », the level `1`
being our `N1`. The same wording is shown for parents.

## To check during implementation

- The end date of the sporting season for a `local` certificate: 31 August assumed (`expiry_date`), still to confirm, the
  FFME document above gives no validity period

## Feature decisions

| # | Decision |
|---|---|
| F1 | **Scope**: a directory of the judges, and e-mails to them. Assigning judges to competitions is a separate, later plan (`plans/competition-judges.md`) |
| F2 | **Page**: Adhérents › « Juges », path `/bureau/adherents/juges`, `access: "staff"`, `offline: "none"`, computer only |
| F3 | **Roles**: coaches and admins read and send e-mails; adding, editing and deleting is admin only (server-enforced, buttons hidden for coaches); readonly sees nothing |
| F4 | **List**: name, type (« Adhérent » / « Parent de … »), qualifications, competitions of the season and last one (`plans/competition-judges.md`); e-mail and phone are in the panel only. Name search; filters by discipline, level and validity. In the panel, the member's name links to their record (for « Parent de … », the child's name); the table has no link |
| F5 | **Validity**: a parent's qualification shows its expiry date or « ⚠️ expiré »; a member's shows no date; a member without a judge diploma shows « Aucun diplôme dans le fichier FFME » |
| F6 | **Detail panel** on a row: all the details, licence and address included. Admins: « Supprimer », and « Modifier »: every detail of a parent, only the judge diplomas of a member (the rest is edited on their record) |
| F7 | **Adding**: « Adhérent » (choose the member; « Seulement avec un diplôme de juge » narrows the list, off by default) or « Parent d'un adhérent » (choose the child, then a suggested person, emergency contact or payer, or « autre personne »; the prefilled form is checked before saving) |
| F8 | **No suggestions**: replaced by the automatic adding (D11). Diplomas imported before it: one-shot `scripts/migrate_judges.py`, run once after the deploy, then deleted with its test |
| F9 | **E-mail**: tick judges (expired ones included), one personalised copy each through `/api/send-email`. New template kind `juge`, variables `{Prénom}` and `{Nom}` only. **No link to a competition**: `competition_id` is never sent, as those sends mark competitors as contacted by e-mail address, and a parent often shares their child's |

## Routes

- `GET /api/judges`: every judge, both types in one shape
- `POST /api/judges`: add a member or a parent (admin)
- `PATCH /api/judges/{judge_id}`: edit a parent (admin)
- `PUT /api/judges/{judge_id}/diplomas`: judge diplomas of a member, until the next FFME import (admin)
- `DELETE /api/judges/{judge_id}` (admin)

`("/api/judges", writes only)` goes in `ADMIN_AREAS`, and each route in `tests/test_route_inventory.py`.

## Phases

### Phase 1: list and member judges

The table and its replication; `GET`, `POST` (member) and `DELETE`; the sub-page with the list, filters and
panel; automatic adding by the FFME import, and the one-shot script. The type column and the validity filter come with the parents (phase 2).

- [x] A member judge shows the member's current name, contact details, licence and judge diplomas
- [x] Adding the same member twice → 409
- [x] A coach can read but gets 403 on writes; readonly gets 403 on everything
- [x] Deleting the judge leaves the member untouched
- [x] A first judge diploma in the FFME file adds the member; a removed judge is not added back
- [ ] `scripts/migrate_judges.py` run in production, then deleted

### Phase 2: parent judges

`POST` and `PATCH` for a parent; the prefilled form; qualifications with computed expiry.

- [x] A parent without a last name or first name, or with an invalid e-mail → 422
- [x] Two entries for the same discipline → 422
- [x] Expiry: `date` + 4 years for N1 to N3, end of the season for `local`
- [x] The address shown is the child's current one

### Phase 3: FFME import

- [ ] An empty « Diplômes » cell erases the stored diplomas, and the preview shows it
- [ ] A file without the « Diplômes » column erases nothing
- [ ] Empty licence, passport and health document cells still keep the stored values

### Phase 4: e-mails

The `juge` template kind (server, frontend mirror and shared golden cases, Communications page); the send dialog;
parent judges' addresses added to `EmailDispatchService.known_member_emails`, otherwise a coach is refused.

- [ ] A coach can write to a parent judge
- [ ] A parent is logged without a member id, never with their child's
