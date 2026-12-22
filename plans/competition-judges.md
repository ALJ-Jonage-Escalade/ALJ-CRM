# Plan: Judges of a competition

> Source: design interview (grilling) of 2026-12-12. Follows `plans/judges.md` (F1: assigning judges to competitions is a
> separate plan). **Status: Phases 1 and 2 done.**

Coaches and admins assign the club's judges (Adhérents › Juges) to a competition, as many as needed, like coaches. The
judges are shown under the coaches on the competition page. Adhérents › Juges shows the competitions of each judge.

## Data format decisions

| # | Decision |
|---|---|
| D1 | **The competition keeps a copy of each judge**, made when they are assigned, as it does for its competitors: a `judges` array on the Firestore competition document, `{judge_id, type, last_name, first_name}`. Deleting a judge (D10 of `plans/judges.md`: the row is deleted, no archive) loses nothing on the competitions. A later correction of a parent's name is not carried to the copies |
| D2 | **No archive of judges**: the copy makes it unnecessary |
| D3 | **The statistics (phase 2) count by `judge_id`**. A judge removed then added again (new id) splits their history: accepted, the figures need not be exact |
| D4 | **Assigned = attended**: no presence flag. A judge who did not come is unticked, archived competitions included (they stay editable online) |
| D5 | **The server makes the copy**, never the client: it reads the judges from the SQLite cache (`JudgeService.list_judges()`, every season, current names). The Firestore `adherents` directory holds the active season only, so it cannot name a member judge who did not renew |
| D6 | **A judge already on the competition keeps their copy** when the list is saved again, even when deleted since; they leave only when unticked |
| D7 | **The server accepts any existing judge**, without checking qualifications (D9 is a filter of the form, not a rule): a lapsed diploma never blocks a save. An unknown `judge_id` that is not already on the competition → 404 |

Left out on purpose: a presence flag, a per-judge list of competitions (phase 2), e-mails to the judges
of a competition (F9 of `plans/judges.md` keeps judge e-mails unlinked to competitions), a column in the table view.

## Feature decisions

| # | Decision |
|---|---|
| F1 | **Roles**: coaches and admins assign (the competitions domain is coach-writable); readonly sees the names on the detail |
| F2 | **Form**: a « Juges » multi-select (`components/ui/UiMultiSelect.vue`: the chosen judges as chips, a search field opening the matching ones; ~20 judges are too many for checkboxes) in `CompetitionForm.vue`, right under « Coachs ». Labels: « Nom Prénom », « Nom Prénom (parent de …) » for a parent. The judges list is loaded online only (`offline: false`, as the coaches): editing a competition is already online only |
| F3 | **Filter by the competition's discipline** (`type`): Bloc → judges qualified in bloc; Difficulté → in difficulté; Combiné → in bloc or difficulté; Vitesse, Escalade, empty or any other text → every judge |
| F4 | **Qualified** = a qualification in that discipline, any level (local included), not expired (expiry exists for parents only, D6 of `plans/judges.md`). A member with no judge diploma in the FFME file is never qualified |
| F5 | **Ticked judges always shown**, even when no longer qualified or deleted, with « ⚠️ plus qualifié » or « supprimé »; never unticked automatically (changing the date must not drop a judge) |
| F6 | **Save**: the form saves the competition, then, only when the ticked judges changed, `PUT /api/competitions/{id}/judges`. When this second call fails, the message says the competition is saved but its judges are not, so the coach saves again |
| F7 | **Detail** (`CompetitionDetail.vue`): a « ⚖️ Juges : » line under the coaches, built like it (badges when wide, text when narrow), « Aucun juge assigné » when empty. Names only, no link (readonly cannot open the judges page) |
| F8 | **Card** (`CompetitionCard.vue`): the number only, « ⚖️ 0 juge » / « ⚖️ 2 juges », always shown, 0 included; no names |

## Route

- `PUT /api/competitions/{competition_id}/judges`, body `{judge_ids: [int]}`: replaces the judges of the competition, returns
  the competition. Coach role (under `/api/competitions`, not in the admin-only `/api/judges` area).
- In its own router (e.g. `src/api/competitions/judges.py`) that is **not** added to `FIRESTORE_ONLY_PATHS` in `server.py`:
  the route reads the SQLite cache (judges) and writes the Firestore competition document. Logic in a service of
  `src/services/competitions/` (reads `JudgeService`, keeps the copies of D6, raises `NotFound`).
- The competition save (`POST`/`PUT /api/competitions`) never writes `judges`: an edit of the competition keeps them.
- `tests/test_route_inventory.py` (coach); `response_model`, then `dev/export_openapi.py` and `npm run gen:api`.

## Phase 1: assign and show

The `judges` array on the competition model and its API shape; the route; the form group with its filter; the detail line
and the card count. Version bump (`APP_VERSION` and `VERSION`).

- [x] Assigning two judges stores their copy; the detail lists them under the coaches, the card shows « ⚖️ 2 juges »
- [x] A competition without judges: « Aucun juge assigné » on the detail, « ⚖️ 0 juge » on the card
- [x] Deleting a judge leaves them, with their name, on their competitions; saving the list again keeps them
- [x] A member judge from a past season is copied with their name
- [x] Editing the competition (date, name…) keeps its judges
- [x] Unknown `judge_id` → 404; a coach can assign; readonly gets 403
- [x] Filter: Bloc shows bloc judges only, Combiné both, Vitesse and an empty discipline every judge; an expired parent
      and a member without a judge diploma are hidden on Bloc
- [x] A ticked judge no longer qualified stays ticked with « ⚠️ plus qualifié »; a deleted one with « supprimé »
- [x] The judges call failing after the competition save shows that the judges were not saved

## Phase 2: statistics

> Source: design interview (grilling) of 2026-12-15.

Competitions of each judge on Adhérents › Juges, counted by `judge_id` (D3) over the `judges` arrays of the competitions.

| # | Decision |
|---|---|
| S1 | **Everything counts**: upcoming and archived competitions included, without an « à venir » marker (competitions are not created long in advance). So the last date can be in the future |
| S2 | **Season**: September to August around today, as Compétitions › Bilan, not `ACTIVE_SEASON` (memberships). A competition belongs to the season of its first day |
| S3 | **An undated competition** counts in the current season, as in Bilan, shown « date inconnue », and is never the last one |
| S4 | **Table**: « Compét. saison » (0 included) and « Dernière compét. » (« — » without any), sortable; no new filter |
| S5 | **Panel**: every competition, grouped by season with the count of each, latest first: date, name (link to the competition), discipline |
| S6 | **Computed by the server** on each `GET /api/judges` (`services/judges/statistics.py`), from the cached competition list; nothing stored. Competitions unreadable → 503, never zeros |

Left out on purpose: judges removed from the list, an export, a season selector.

- [x] The season count, last date and list by season, season change on 1 September
- [x] An undated competition counts in the current season
- [x] A judge without competitions: 0, « — », « Aucune compétition »
- [x] Firestore unavailable → 503
