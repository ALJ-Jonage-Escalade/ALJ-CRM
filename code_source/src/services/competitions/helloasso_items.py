"""HelloAsso mirror items: campaign sync, manual links to a participant, and ignored items.

Knows nothing about HTTP: failures are raised as domain.errors.
"""

from __future__ import annotations

from typing import List, NamedTuple, Optional, TypedDict

from domain.competitions import matching as competition_matching
from domain.helloasso_campaigns import parse_campaign_identifier
from domain.errors import Conflict, InvalidRequest, NotFound, UpstreamUnavailable
from infrastructure.firestore.app_settings import HELLOASSO_COMPETITION_CAMPAIGN, AppSettingsRepository
from infrastructure.firestore.competitions import competitions, helloasso_items, member_directory, participants
from infrastructure.helloasso.api import HelloAssoApiError, fetch_form_items
from services.competitions.eligibility import adding_problem, adding_problems
from services.competitions.store import competition_not_found, storage, write
from services.json_types import Doc


def _item_not_found() -> NotFound:
    return NotFound("Article HelloAsso introuvable.")


class CampaignSyncStats(TypedDict):
    nb_items: int
    nb_auto: int
    nb_manual: int
    nb_applied: int
    nb_unlinked: int


class LinkResult(NamedTuple):
    linked: bool  # the item now pays for a participant
    licence_problem: Optional[str]  # why the chosen member could not be added to the competition


def _flag_unlicensed_links() -> None:
    """Marks the paid items linked to a member who cannot be added to the competition, and unmarks the ones solved since."""
    links = helloasso_items.paid_links()
    problems = adding_problems(set(links.values()))
    helloasso_items.replace_licence_problems({item_id: problems[entry] for item_id, entry in links.items() if entry in problems})


class HelloAssoItemService:

    @staticmethod
    @write
    def sync_campaign() -> CampaignSyncStats:
        """Reads the competitions' HelloAsso campaign and links its payments (mirror, automatic links, participants).
        InvalidRequest `no_campaign`: no usable campaign chosen. UpstreamUnavailable: HelloAsso could not be read
        completely, and nothing is written (automatic links are recomputed from the items read, so a partial read
        would unlink the payments it missed)."""
        reference = AppSettingsRepository.get(HELLOASSO_COMPETITION_CAMPAIGN) or ""
        if not reference.strip():
            raise InvalidRequest("Aucune campagne compétitions choisie : choisissez-la dans Paramètres › Campagne HelloAsso.",
                                 "no_campaign")
        try:
            campaign = parse_campaign_identifier(reference)
        except ValueError as e:
            raise InvalidRequest(f"Campagne compétitions inexploitable ({e}) : choisissez-la dans Paramètres › Campagne HelloAsso.",
                                 "no_campaign") from e
        try:
            items = fetch_form_items(campaign["form_type"], campaign["slug"])
        except HelloAssoApiError as e:
            raise UpstreamUnavailable(f"{e.message} Rien n'a été modifié.", e.code) from e
        summarized = competition_matching.summarize_items(items)

        helloasso_items.update_helloasso_mirror(summarized, items, campaign["slug"])

        competition_refs = [{"id": c.id, "id_ffme": c.id_ffme, "nom": c.nom} for c in competitions.list_competitions()]
        existing_links = helloasso_items.list_helloasso_links()
        links = competition_matching.auto_link_items(summarized, competition_refs, member_directory.list_members(), existing_links)
        helloasso_items.replace_auto_links(links)
        _flag_unlicensed_links()
        applied_count = helloasso_items.apply_links_to_participants()

        return CampaignSyncStats(
            nb_items=len(items),
            nb_auto=len([link for link in (links or {}).values() if link]),
            nb_manual=len([link for link in existing_links.values() if link.get("source") == "manuel"]),
            nb_applied=applied_count,
            nb_unlinked=len(helloasso_items.list_unlinked_items()),
        )

    @staticmethod
    @storage
    def list_items() -> List[Doc]:
        return helloasso_items.list_item_docs()

    @staticmethod
    @write
    def link_item(id_item: int, competition_id: Optional[int], adherent_id: Optional[int],
                  commentaire: str) -> LinkResult:
        """Saves the coach's link. When both a competition and a member are chosen, the member
        is (re)selected for the competition and their payment recomputed from all the paid
        items linked to them (a refunded or pending item adds nothing). The participant the
        item was linked to before has theirs recomputed too: the item no longer pays for them.
        A member without a licence for the competition's season is not added: the link is kept, and the
        item stays on the to-do list with the reason."""
        item = helloasso_items.get_item(id_item)
        if item is None:
            raise _item_not_found()
        if competition_id is not None and competitions.get_competition(competition_id) is None:
            raise competition_not_found()
        prev_comp, prev_adherent = item.get("competition_id"), item.get("adherent_id")
        problem = None
        if competition_id is not None and adherent_id is not None:
            problem = adding_problem(competition_id, adherent_id)
        helloasso_items.save_manual_link(id_item, competition_id, adherent_id, commentaire, licence_problem=problem)
        linked = False
        if competition_id is not None and adherent_id is not None and problem is None:
            linked = True
            participants.add_participant(competition_id, adherent_id, selectionne=True)
            helloasso_items.refresh_helloasso_payment(competition_id, adherent_id)
        if (prev_comp is not None and prev_adherent is not None
                and (prev_comp, prev_adherent) != (competition_id, adherent_id)):
            helloasso_items.refresh_helloasso_payment(prev_comp, prev_adherent)
        return LinkResult(linked, problem)

    @staticmethod
    @write
    def ignore_item(id_item: int, ignore: bool, motif: str, commentaire: str, by: str) -> None:
        """Ignores (reason required) or restores an item. Refused (Conflict `already_linked`)
        when the item got linked meanwhile. `by`: e-mail of the coach, kept for audit."""
        if ignore and not motif:
            raise InvalidRequest("Indiquez un motif pour ignorer cette ligne.", "motif_required")
        try:
            found = helloasso_items.set_item_ignored(id_item, ignore, motif, commentaire, by=by)
        except helloasso_items.ItemAlreadyLinked as e:
            raise Conflict("Cette ligne vient d'être rattachée à un compétiteur : "
                           "elle ne peut pas être ignorée.", "already_linked") from e
        if not found:
            raise _item_not_found()
