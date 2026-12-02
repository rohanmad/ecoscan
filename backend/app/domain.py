"""Pure domain logic: turn raw Open Food Facts records into products and rank alternatives.

Nothing in this module touches the network or the database, so it is cheap to test exhaustively.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

VALID_ECO_GRADES = frozenset({"a+", "a", "b", "c", "d", "e", "f"})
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


class EcoFactor(BaseModel):
    """One bonus or penalty applied on top of the Agribalyse lifecycle base score."""

    label: str
    points: int
    detail: str | None = None


class EcoBreakdown(BaseModel):
    """Transparent breakdown of how Open Food Facts computed the Eco-Score."""

    base_score: int | None = None
    base_category: str | None = None
    co2_per_kg: float | None = None
    factors: list[EcoFactor] = Field(default_factory=list)


class EcoScore(BaseModel):
    """Open Food Facts Eco-Score: a 0-100 rating where higher is better, with an A-F grade."""

    known: bool
    grade: str | None = None
    score: int | None = None
    breakdown: EcoBreakdown | None = None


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
    # Internal: used to find and rank a comparison pool, not sent to clients.
    category_tags: list[str] = Field(default_factory=list, exclude=True)
    popularity: int = Field(default=0, exclude=True)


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


def _clean_brand(raw_brands: Any) -> str | None:
    """Normalize brand from either product API (comma string) or Search-a-licious (list of tags)."""
    if isinstance(raw_brands, list):
        first = next((_clean_text(b) for b in raw_brands if _clean_text(b)), "")
    else:
        first = _clean_text(raw_brands).split(",")[0].strip()
    if not first:
        return None
    if ":" in first and len(first.split(":", 1)[0]) == 2:
        first = first.split(":", 1)[1].strip()
    if not first:
        return None
    # Turn lowercase slugified tags like "rigoni-di-asiago" or "ferrero" into Title Case,
    # while preserving intentional casing like "OAT-LY!" or "McEnnedy".
    if first == first.lower():
        return first.replace("-", " ").title()
    return first


def _as_score(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not 0 <= value <= 100:
        return None
    return round(value)


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(value)


def _extract_eco_breakdown(raw: dict[str, Any]) -> EcoBreakdown | None:
    """Parse Open Food Facts `ecoscore_data` into a plain-language breakdown."""
    data = raw.get("ecoscore_data")
    if not isinstance(data, dict):
        return None

    agri = data.get("agribalyse") if isinstance(data.get("agribalyse"), dict) else {}
    base_score = _as_score(agri.get("score"))
    base_category = _clean_text(agri.get("name_en")) or None
    co2_raw = agri.get("co2_total")
    co2_per_kg = (
        round(float(co2_raw), 2)
        if isinstance(co2_raw, int | float) and not isinstance(co2_raw, bool) and co2_raw >= 0
        else None
    )

    adj = data.get("adjustments") if isinstance(data.get("adjustments"), dict) else {}
    factors: list[EcoFactor] = []

    origins = adj.get("origins_of_ingredients")
    if isinstance(origins, dict) and (pts := _as_int(origins.get("value"))) is not None:
        warn = _clean_text(origins.get("warning"))
        detail = (
            "Ingredient origins not disclosed"
            if "unknown" in warn
            else "Based on ingredient origin and transport distance"
        )
        factors.append(EcoFactor(label="Origins & transport", points=pts, detail=detail))

    packaging = adj.get("packaging")
    if isinstance(packaging, dict) and (pts := _as_int(packaging.get("value"))) is not None:
        warn = _clean_text(packaging.get("warning"))
        detail = (
            "Packaging recyclability data missing or low"
            if warn
            else "Based on packaging materials and recyclability"
        )
        factors.append(EcoFactor(label="Packaging", points=pts, detail=detail))

    production = adj.get("production_system")
    if isinstance(production, dict) and (pts := _as_int(production.get("value"))) is not None:
        labels = production.get("labels")
        if isinstance(labels, list) and labels:
            pretty = ", ".join(humanize_tag(str(lb)) for lb in labels[:3])
            detail = f"Certified: {pretty}"
        elif pts > 0:
            detail = "Certified organic or eco-label bonus"
        else:
            detail = "No organic or eco-certifications listed"
        factors.append(EcoFactor(label="Eco certifications", points=pts, detail=detail))

    threatened = adj.get("threatened_species")
    if isinstance(threatened, dict) and (pts := _as_int(threatened.get("value"))) is not None:
        ing = _clean_text(threatened.get("ingredient"))
        detail = (
            f"Contains {humanize_tag(ing).lower()}"
            if ing
            else "No deforestation-linked ingredients flagged"
        )
        factors.append(EcoFactor(label="Threatened species", points=pts, detail=detail))

    if base_score is None and not factors:
        return None
    return EcoBreakdown(
        base_score=base_score,
        base_category=base_category,
        co2_per_kg=co2_per_kg,
        factors=factors,
    )


def normalize_product(raw: dict[str, Any]) -> Product:
    """Map an Open Food Facts product record (v2 product API or Search-a-licious) to Product."""
    name = next(
        (
            text
            for text in (
                _clean_text(raw.get("product_name_en")),
                _clean_text(raw.get("product_name")),
                _clean_text(raw.get("generic_name")),
            )
            if text
        ),
        "",
    )
    brand = _clean_brand(raw.get("brands"))

    # Search-a-licious uses environmental_score_*; the v2 product API uses ecoscore_*.
    raw_grade = raw.get("ecoscore_grade") or raw.get("environmental_score_grade")
    raw_score = raw.get("ecoscore_score")
    if raw_score is None:
        raw_score = raw.get("environmental_score_score")

    grade = _clean_text(raw_grade).lower()
    if grade == "a-plus":
        grade = "a+"
    score = _as_score(raw_score)
    eco = EcoScore(
        known=score is not None,
        grade=grade if grade in VALID_ECO_GRADES else None,
        score=score,
        breakdown=_extract_eco_breakdown(raw) if score is not None else None,
    )

    nutri = _clean_text(raw.get("nutriscore_grade")).lower()
    nova_raw = raw.get("nova_group")
    nova = int(nova_raw) if isinstance(nova_raw, int | str) and str(nova_raw).isdigit() else None

    raw_tags = raw.get("categories_tags") or raw.get("categories") or []
    candidates = category_candidates(list(raw_tags))

    scans_raw = raw.get("unique_scans_n")
    popularity = (
        int(scans_raw) if isinstance(scans_raw, int) and not isinstance(scans_raw, bool) else 0
    )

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
        popularity=popularity,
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
    max_per_brand: int = 2,
) -> list[Alternative]:
    """Pick the best higher-scoring, similar products from a comparison pool.

    Filters: the product must score at least `min_gain` points higher and share at least
    `min_similarity` of the source's specific categories.
    Ranking: highest Eco-Score first, then better Nutri-Score, then higher popularity, then name.
    Duplicate listings of the same name and brand are collapsed, at most `max_per_brand` items per
    brand are returned when variety is available, and the source product is never suggested back.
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
            -p.popularity,
            p.name.lower(),
        )
    )

    seen = {_dedupe_key(source)}
    brand_counts: dict[str, int] = {}
    results: list[Alternative] = []
    overflow: list[Product] = []

    for product in eligible:
        key = _dedupe_key(product)
        if key in seen:
            continue
        seen.add(key)
        brand_key = (product.brand or "").lower()
        if brand_key and brand_counts.get(brand_key, 0) >= max_per_brand:
            overflow.append(product)
            continue
        if brand_key:
            brand_counts[brand_key] = brand_counts.get(brand_key, 0) + 1
        results.append(
            Alternative(
                **product.model_dump(),
                eco_gain=(product.eco.score or 0) - source.eco.score,
                similarity=round(similarity(source, product), 2),
            )
        )
        if len(results) >= limit:
            break

    for product in overflow:
        if len(results) >= limit:
            break
        results.append(
            Alternative(
                **product.model_dump(),
                eco_gain=(product.eco.score or 0) - source.eco.score,
                similarity=round(similarity(source, product), 2),
            )
        )
    results.sort(
        key=lambda a: (-(a.eco.score or 0), NUTRI_RANK.get(a.nutri_grade or "", 9), a.name.lower())
    )
    return results
