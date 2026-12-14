"""Restricted structured text; HTML and arbitrary media URLs are never stored."""

import re
import uuid
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator


def safe_link(value: str) -> bool:
    try:
        url = urlsplit(value)
        return (
            len(value) <= 2000
            and not re.search(r"[\s\x00-\x1f\x7f]", value)
            and url.scheme in ("https", "http")
            and bool(url.hostname)
            and url.username is None
            and url.password is None
        )
    except ValueError:
        return False


BLOCKS = {"paragraph", "heading", "bulletList", "orderedList", "blockquote", "table", "image"}
INLINE = {"text", "hardBreak"}


class RichDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    type: Literal["doc"] = "doc"
    version: Literal[1] = 1
    content: list[dict[str, Any]] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def validate_nodes(self) -> "RichDocument":
        count = 0
        length = 0

        def visit(node: Any, allowed: set[str], depth: int) -> dict[str, Any]:
            nonlocal count, length
            count += 1
            if depth > 12 or count > 5000 or not isinstance(node, dict):
                raise ValueError("Document trop complexe")
            if set(node) - {"type", "attrs", "content", "text", "marks"}:
                raise ValueError("Champ de document interdit")
            kind = node.get("type")
            if not isinstance(kind, str) or kind not in allowed:
                raise ValueError("Élément de document interdit")
            result: dict[str, Any] = {"type": kind}
            attrs = node.get("attrs", {})
            if not isinstance(attrs, dict):
                raise ValueError("Attributs invalides")
            attrs = dict(attrs)
            permitted_attrs = {
                "heading": {"level"},
                "orderedList": {"start"},
                "image": {"media_id", "alt", "caption"},
                "tableCell": {"colspan", "rowspan", "colwidth"},
                "tableHeader": {"colspan", "rowspan", "colwidth"},
            }.get(kind, set())
            if set(attrs) - permitted_attrs:
                raise ValueError("Attribut interdit")
            if kind == "heading" and attrs.get("level") not in (2, 3):
                raise ValueError("Niveau de titre invalide")
            if kind == "orderedList" and (
                type(attrs.get("start", 1)) is not int or not 1 <= attrs.get("start", 1) <= 10000
            ):
                raise ValueError("Début de liste invalide")
            if kind in ("tableCell", "tableHeader"):
                for key in ("colspan", "rowspan"):
                    if type(attrs.get(key, 1)) is not int or not 1 <= attrs.get(key, 1) <= 20:
                        raise ValueError("Dimensions de cellule invalides")
                widths = attrs.get("colwidth")
                if widths is not None and (
                    not isinstance(widths, list)
                    or len(widths) > 20
                    or any(type(w) is not int or not 40 <= w <= 2000 for w in widths)
                ):
                    raise ValueError("Largeur de cellule invalide")
            if kind == "image":
                try:
                    attrs["media_id"] = str(uuid.UUID(str(attrs.get("media_id"))))
                except (ValueError, TypeError) as exc:
                    raise ValueError("Identifiant média invalide") from exc
                if (
                    not isinstance(attrs.get("alt"), str)
                    or not 1 <= len(attrs["alt"].strip()) <= 1000
                ):
                    raise ValueError("Texte alternatif requis")
                if attrs.get("caption") is not None and (
                    not isinstance(attrs["caption"], str) or len(attrs["caption"]) > 2000
                ):
                    raise ValueError("Légende invalide")
            if attrs:
                result["attrs"] = {k: v for k, v in attrs.items() if v is not None}
            children = node.get("content", [])
            if not isinstance(children, list):
                raise ValueError("Contenu invalide")
            if kind == "text":
                value = node.get("text")
                if not isinstance(value, str) or not value or children:
                    raise ValueError("Texte invalide")
                length += len(value)
                if length > 100000:
                    raise ValueError("Texte trop long")
                result["text"] = value
                marks = node.get("marks", [])
                if not isinstance(marks, list) or len(marks) > 4:
                    raise ValueError("Mise en forme invalide")
                clean_marks = []
                for mark in marks:
                    if (
                        not isinstance(mark, dict)
                        or set(mark) - {"type", "attrs"}
                        or mark.get("type") not in ("bold", "italic", "underline", "link")
                    ):
                        raise ValueError("Mise en forme interdite")
                    if mark["type"] == "link":
                        link_attrs = mark.get("attrs", {})
                        if (
                            not isinstance(link_attrs, dict)
                            or set(link_attrs) - {"href", "target", "rel", "class"}
                            or not isinstance(link_attrs.get("href"), str)
                            or not safe_link(link_attrs["href"])
                        ):
                            raise ValueError("Lien non autorisé")
                        clean_marks.append({"type": "link", "attrs": {"href": link_attrs["href"]}})
                    else:
                        if mark.get("attrs"):
                            raise ValueError("Attribut de mise en forme interdit")
                        clean_marks.append({"type": mark["type"]})
                if len({m["type"] for m in clean_marks}) != len(clean_marks):
                    raise ValueError("Mise en forme répétée")
                if clean_marks:
                    result["marks"] = sorted(clean_marks, key=lambda m: m["type"])
                return result
            if node.get("text") is not None or node.get("marks"):
                raise ValueError("Texte ou marque à un emplacement invalide")
            child_types = {
                "paragraph": INLINE,
                "heading": INLINE,
                "bulletList": {"listItem"},
                "orderedList": {"listItem"},
                "listItem": BLOCKS,
                "blockquote": BLOCKS,
                "table": {"tableRow"},
                "tableRow": {"tableCell", "tableHeader"},
                "tableCell": BLOCKS - {"table", "image"},
                "tableHeader": BLOCKS - {"table", "image"},
            }.get(kind, set())
            if kind in ("image", "hardBreak") and children:
                raise ValueError("Élément sans enfants")
            if (
                kind
                in (
                    "bulletList",
                    "orderedList",
                    "listItem",
                    "table",
                    "tableRow",
                    "tableCell",
                    "tableHeader",
                )
                and not children
            ):
                raise ValueError("Élément incomplet")
            if kind == "table" and len(children) > 20 or kind == "tableRow" and len(children) > 10:
                raise ValueError("Tableau trop grand")
            if (
                kind == "listItem"
                and children
                and (not isinstance(children[0], dict) or children[0].get("type") != "paragraph")
            ):
                raise ValueError("Une liste commence par un paragraphe")
            if children:
                result["content"] = [visit(c, child_types, depth + 1) for c in children]
            return result

        self.content = [visit(node, BLOCKS, 1) for node in self.content]
        return self

    def plain_text(self) -> str:
        def visit(node: dict[str, Any]) -> str:
            if node["type"] == "text":
                return str(node["text"])
            if node["type"] == "hardBreak":
                return "\n"
            separator = "" if node["type"] in ("paragraph", "heading") else "\n\n"
            return separator.join(visit(c) for c in node.get("content", []))

        return "\n\n".join(visit(c) for c in self.content).strip()

    def images(self) -> list[dict[str, Any]]:
        result = []

        def visit(node: dict[str, Any]) -> None:
            if node["type"] == "image":
                result.append(node["attrs"])
            for child in node.get("content", []):
                visit(child)

        for node in self.content:
            visit(node)
        return result
