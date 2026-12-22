"""HelloAsso mirror items: manual links and ignored items (coach only)."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Request
from fastapi.responses import Response

from api.auth.me import author_of
from api.responses import STORAGE_ERRORS, SUCCESS, error_responses, json_with_etag
from api.competitions.schemas.helloasso_items import ItemIgnore, ItemLink
from api.competitions.schemas.views import Done, HelloAssoItem, ItemLinked
from services.json_types import Doc
from services.competitions.helloasso_items import HelloAssoItemService as Service

router = APIRouter(prefix="/api/helloasso/items")


@router.get("", response_model=List[HelloAssoItem], responses=error_responses(*STORAGE_ERRORS))
def list_helloasso_items(request: Request) -> Response:
    return json_with_etag(request, Service.list_items())


@router.put("/{id_item}/link", response_model=ItemLinked, responses=error_responses(404, *STORAGE_ERRORS))
def link_helloasso_item(id_item: int, body: ItemLink) -> Doc:
    result = Service.link_item(id_item, body.competition_id, body.adherent_id, body.commentaire)
    return {**SUCCESS, "linked": result.linked, "licence_problem": result.licence_problem}


@router.put("/{id_item}/ignore", response_model=Done, responses=error_responses(404, *STORAGE_ERRORS))
def ignore_helloasso_item(id_item: int, body: ItemIgnore, request: Request) -> Doc:
    Service.ignore_item(id_item, body.ignore, body.motif, body.commentaire, by=author_of(request))
    return SUCCESS
