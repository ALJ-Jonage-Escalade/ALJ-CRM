"""Judges of a competition (plans/competition-judges.md): the competition keeps a copy of each judge, made here from
the SQLite cache of the judges (every season, current names), so deleting a judge loses nothing on it.

Knows nothing about HTTP: failures are raised as domain.errors.
"""

from __future__ import annotations

from typing import List

from domain.errors import NotFound
from infrastructure.firestore.competitions import competitions
from infrastructure.firestore.competitions.documents import CompetitionDoc, CompetitionJudge
from services.competitions.store import competition_not_found, write
from services.judges.judges import Judge, JudgeService


def _copy(judge: Judge) -> CompetitionJudge:
    return CompetitionJudge(judge_id=judge["id"], type=judge["type"], last_name=judge["last_name"], first_name=judge["first_name"])


class CompetitionJudgeService:

    @staticmethod
    @write
    def set_judges(competition_id: int, judge_ids: List[int]) -> CompetitionDoc:
        """Replaces the judges of the competition by `judge_ids`; returns the competition."""
        judges = {judge["id"]: judge for judge in JudgeService.list_judges()}
        judge_ids = list(dict.fromkeys(judge_ids))  # a judge listed twice is kept once, in their first place

        def change(current: List[CompetitionJudge]) -> List[CompetitionJudge]:
            # A judge already on the competition keeps their copy, even when deleted since (D6)
            copies = {judge["judge_id"]: judge for judge in current}
            unknown = [judge_id for judge_id in judge_ids if judge_id not in copies and judge_id not in judges]
            if unknown:
                raise NotFound("Juge introuvable.")
            return [copies.get(judge_id) or _copy(judges[judge_id]) for judge_id in judge_ids]

        doc = competitions.update_judges(competition_id, change)
        if doc is None:
            raise competition_not_found()
        return competitions.competition_api_doc(doc)
