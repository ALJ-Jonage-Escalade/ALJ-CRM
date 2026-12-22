"""Body of the competition judges route (api.competitions.judges)."""

from __future__ import annotations

from typing import List

from api.request_body import RequestBody


class CompetitionJudgesIn(RequestBody):
    judge_ids: List[int]
