"""Wspólna baza dla źródeł na Drupalu z włączonym JSON:API (UG, NCK)."""

from __future__ import annotations

from abc import abstractmethod
from typing import Any, ClassVar, Iterable

from ..models.raw import RawEvent
from .base import FetchContext, RawPage, SourceAdapter


class DrupalJsonApiAdapter(SourceAdapter):
    base_url: ClassVar[str]  # np. "https://ug.edu.pl/news/pl"
    resource: ClassVar[str]  # np. "node/wydarzenie"
    end_date_path: ClassVar[str]  # pole, po którym filtrujemy „jeszcze trwa/będzie"
    sort: ClassVar[str | None] = None
    fields: ClassVar[list[str]] = []
    page_limit: ClassVar[int] = 50
    max_pages: ClassVar[int] = 20

    @property
    def resource_type(self) -> str:
        return self.resource.replace("/", "--")  # node/wydarzenie → node--wydarzenie

    def build_params(self, ctx: FetchContext) -> dict[str, str]:
        params = {
            "filter[upcoming][condition][path]": self.end_date_path,
            "filter[upcoming][condition][operator]": ">=",
            "filter[upcoming][condition][value]": ctx.today.isoformat(),
            "page[limit]": str(self.page_limit),
        }
        if self.sort:
            params["sort"] = self.sort
        if self.fields:
            params[f"fields[{self.resource_type}]"] = ",".join(self.fields)
        return params

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]:
        url: str = f"{self.base_url}/jsonapi/{self.resource}"
        params: dict[str, str] | None = self.build_params(ctx)
        for _ in range(self.max_pages):
            page = ctx.http.get(
                url, params=params, headers={"Accept": "application/vnd.api+json"}
            )
            yield page
            next_link = page.json().get("links", {}).get("next")
            href = next_link.get("href") if isinstance(next_link, dict) else next_link
            if not href:
                return
            url, params = href, None

    def parse(self, page: RawPage) -> Iterable[RawEvent]:
        doc = page.json()
        for node in doc.get("data", []):
            yield from self.map_node(node, doc)

    @abstractmethod
    def map_node(self, node: dict[str, Any], doc: dict[str, Any]) -> Iterable[RawEvent]:
        """Zamienia jeden węzeł JSON:API na 0..n RawEvent (np. po jednym na termin).
        `doc` to cała odpowiedź (np. do odczytu `included`)."""

    @staticmethod
    def included_index(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {item["id"]: item for item in doc.get("included") or []}

    @staticmethod
    def related(node: dict[str, Any], field: str, index: dict[str, dict[str, Any]]) -> list[dict]:
        data = (node.get("relationships", {}).get(field) or {}).get("data") or []
        if isinstance(data, dict):
            data = [data]
        return [index[r["id"]] for r in data if r.get("id") in index]

    def node_url(self, node: dict[str, Any]) -> str:
        attrs = node.get("attributes", {})
        alias = (attrs.get("path") or {}).get("alias")
        if alias:
            return f"{self.base_url}{alias}"
        nid = attrs.get("drupal_internal__nid")
        return f"{self.base_url}/node/{nid}" if nid else self.homepage
