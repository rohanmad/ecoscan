"""Pure domain logic: turn raw Open Food Facts records into products and rank alternatives.

Nothing in this module touches the network or the database, so it is cheap to test exhaustively.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

VALID_ECO_GRADES = frozenset({"a", "b", "c", "d", "e", "f"})
VALID_NUTRI_GRADES = frozenset({"a", "b", "c", "d", "e"})
NUTRI_RANK = {grade: rank for rank, grade in enumerate("abcde")}

# Categories that are too broad to be useful as an alternatives pool ("snacks" is not a comparison set).
GENERIC_CATEGORIES = frozenset(
    {
        "en:foods",
        "en:beverages",
        "en:groceries",
        "en:meals",
        "en:snacks",
        "en:sweet-snacks",
        "en:salty-snacks",
        "en:plant-based-foods",
        "en:plant-based-foods-and-beverages",
        "en:breakfasts",
    }
)


class EcoScore(BaseModel):
    """Open Food Facts Eco-Score: a 0-100 rating where higher is better, with an A-F grade."""

    known: bool
    grade: str | None = None
    score: int | None = None


class Product(BaseModel):
    code: str
    name: str
    brand: str | None = None
    category: str | None = None
    image_url: str | None = None
    quantity: str | None = None
    eco: EcoScore
    nutri_grade: str | None = None
    nova_group: int | None = None
    # Internal: used to find a comparison pool, not sent to clients.
    category_tags: list[str] = Field(default_factory=list, exclude=True)


class Alternative(Product):
    eco_gain: int
    # Share of the source product's specific categories this alternative also has (0-1).
    similarity: float


def humanize_tag(tag: str) -> str:
    """'en:sweet-spreads' -> 'Sweet spreads'."""
    return tag.split(":", 1)[-1].replace("-", " ").strip().capitalize()


def category_candidates(tags: list[str]) -> list[str]:
    """Return English, non-generic category tags, most specific first.

    Open Food Facts lists categories roughly from broad to narrow, so the last usable tag is usually
    the most specific comparison set. Callers may fall back to the next tag if the pool is too small.
    """
    usable = [t for t in tags if t.startswith("en:") and t not in GENERIC_CATEGORIES]
    ordered: list[str] = []
    for tag in reversed(usable):
        if tag not in ordered:
            ordered.append(tag)
    return ordered


def _clean_text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _as_score(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not 0 <= value <= 100:
        return None
    return round(value)


def normalize_product(raw: dict[str, Any]) -> Product:
    """Map an Open Food Facts product record to our Product model."""
    name = next(
        (
            text
            for text in (
                _clean_text(raw.get("product_name")),
                _clean_text(raw.get("product_name_en")),
                _clean_text(raw.get("generic_name")),
            )
            if text
        ),
        "",
    )
    brand = _clean_text(raw.get("brands")).split(",")[0].strip() or None

    grade = _clean_text(raw.get("ecoscore_grade")).lower()
    score = _as_score(raw.get("ecoscore_score"))
    eco = EcoScore(
        known=score is not None,
        grade=grade if grade in VALID_ECO_GRADES else None,
        score=score,
    )

    nutri = _clean_text(raw.get("nutriscore_grade")).lower()
    nova_raw = raw.get("nova_group")
    nova = int(nova_raw) if isinstance(nova_raw, int | str) and str(nova_raw).isdigit() else None

    tags = list(raw.get("categories_tags") or [])
    candidates = category_candidates(tags)

    return Product(
        code=_clean_text(raw.get("code")),
        name=name,
        brand=brand,
        category=humanize_tag(candidates[0]) if candidates else None,
        image_url=_clean_text(raw.get("image_front_small_url")) or None,
        quantity=_clean_text(raw.get("quantity")) or None,
        eco=eco,
        nutri_grade=nutri if nutri in VALID_NUTRI_GRADES else None,
        nova_group=nova,
        category_tags=candidates,
    )


def _dedupe_key(product: Product) -> tuple[str, str]:
    return (product.name.lower(), (product.brand or "").lower())


def similarity(source: Product, other: Product) -> float:
    """Share of the source's specific categories that `other` also has, from 0 to 1.

    A category pool is broad (Nutella and honey can both be "confectionery spreads"), so this check
    keeps a suggestion from being a different kind of product that merely shares a shelf.
    """
    source_tags = set(source.category_tags)
    if not source_tags:
        return 0.0
    return len(source_tags & set(other.category_tags)) / len(source_tags)


def rank_alternatives(
    source: Product,
    pool: list[Product],
    *,
    min_gain: int,
    limit: int,
    min_similarity: float = 0.5,
) -> list[Alternative]:
    """Pick the best higher-scoring, similar products from a comparison pool.

    Filters: the product must score at least `min_gain` points higher and share at least
    `min_similarity` of the source's specific categories.
    Ranking: highest Eco-Score first, then better Nutri-Score, then name. Duplicate listings of the
    same name and brand are collapsed, and the source product is never suggested back to itself.
    """
    if not source.eco.known or source.eco.score is None:
        return []

    eligible = [
        p
        for p in pool
        if p.code != source.code
        and p.name
        and p.eco.known
        and p.eco.score is not None
        and p.eco.score - source.eco.score >= min_gain
        and similarity(source, p) >= min_similarity
    ]
    eligible.sort(
        key=lambda p: (
            -(p.eco.score or 0),
            NUTRI_RANK.get(p.nutri_grade or "", 9),
            p.name.lower(),
        )
    )

    seen = {_dedupe_key(source)}
    results: list[Alternative] = []
    for product in eligible:
        key = _dedupe_key(product)
        if key in seen:
            continue
        seen.add(key)
        results.append(
            Alternative(
                **product.model_dump(),
                eco_gain=(product.eco.score or 0) - source.eco.score,
                similarity=round(similarity(source, product), 2),
            )
        )
        if len(results) >= limit:
            break
    return results
