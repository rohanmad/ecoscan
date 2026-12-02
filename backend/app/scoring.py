"""Multi-factor sustainability (Eco) and nutrition/ingredient (Health) scoring engines.

Both algorithms are pure functions over raw Open Food Facts product records. Every sub-score
(0-100), its weight, and the concrete product evidence behind it are returned so the UI can show
users the exact math instead of a black-box number.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field


class ScoreComponent(BaseModel):
    """One weighted pillar of a composite score."""

    name: str
    weight: float
    score: int
    weighted: float
    detail: str


class ScoreResult(BaseModel):
    """Composite 0-100 score with grade (A+ to F) and full pillar breakdown."""

    known: bool
    score: int | None = None
    grade: str | None = None
    components: list[ScoreComponent] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


def grade_for_score(score: int) -> str:
    if score >= 90:
        return "a+"
    if score >= 75:
        return "a"
    if score >= 60:
        return "b"
    if score >= 45:
        return "c"
    if score >= 30:
        return "d"
    if score >= 15:
        return "e"
    return "f"


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if math.isnan(value) or math.isinf(value):
        return None
    return float(value)


def _tags(raw: dict[str, Any], *keys: str) -> set[str]:
    out: set[str] = set()
    for key in keys:
        vals = raw.get(key)
        if isinstance(vals, list):
            out.update(str(v).lower() for v in vals if v)
    return out


# ---------------------------------------------------------------------------
# 1. EcoSwap Sustainability Score (5 weighted pillars)
# ---------------------------------------------------------------------------

ECO_CERT_BONUS: dict[str, tuple[int, str]] = {
    "en:eu-organic": (22, "EU Organic"),
    "en:organic": (20, "Organic"),
    "en:usda-organic": (22, "USDA Organic"),
    "en:fair-trade": (14, "Fair Trade"),
    "en:max-havelaar": (14, "Fair Trade"),
    "en:rainforest-alliance": (12, "Rainforest Alliance"),
    "en:msc": (15, "MSC Sustainable Fishing"),
    "en:asc": (12, "ASC Aquaculture"),
    "en:demeter": (20, "Demeter Biodynamic"),
}

HIGH_IMPACT_KEYWORDS: list[tuple[str, int, str]] = [
    ("beef", 32, "beef"),
    ("lamb", 30, "lamb"),
    ("veal", 28, "veal"),
    ("pork", 14, "pork"),
    ("cheese", 12, "cheese"),
    ("butter", 12, "butter"),
    ("cocoa", 12, "cocoa"),
    ("chocolate", 10, "chocolate"),
    ("coffee", 14, "coffee"),
    ("shrimp", 18, "shrimp"),
]

PACKAGING_MATERIAL_SCORES: dict[str, tuple[int, str]] = {
    "cardboard": (88, "cardboard"),
    "paper": (85, "paper"),
    "glass": (78, "glass"),
    "aluminium": (76, "aluminum"),
    "aluminum": (76, "aluminum"),
    "metal": (74, "metal"),
    "steel": (74, "steel"),
    "wood": (82, "wood"),
    "plastic": (42, "plastic"),
    "pet": (50, "PET plastic"),
    "hdpe": (48, "HDPE plastic"),
    "pp": (42, "PP plastic"),
    "ldpe": (34, "LDPE film"),
    "ps": (22, "polystyrene"),
    "composite": (28, "multi-layer composite"),
}


def _carbon_pillar(raw: dict[str, Any]) -> tuple[int, str, float | None] | None:
    """Log-scaled carbon intensity score anchored to Poore & Nemecek (2018) food LCA ranges."""
    eco_data = raw.get("ecoscore_data") if isinstance(raw.get("ecoscore_data"), dict) else {}
    agri = eco_data.get("agribalyse") if isinstance(eco_data.get("agribalyse"), dict) else {}
    co2 = _num(agri.get("co2_total"))
    if co2 is not None and co2 >= 0:
        # 0.3 kg CO2e/kg -> ~97, 1.5 kg -> ~79, 5 kg -> ~57, 10 kg -> ~43, 25+ kg -> ~23
        score = round(_clamp(100.0 - 25.0 * math.log1p(co2)))
        cat = str(agri.get("name_en") or "").strip()
        detail = f"~{co2:.2f} kg CO₂e / kg" + (f" ({cat})" if cat else "")
        return score, detail, round(co2, 2)

    agri_score = _num(agri.get("score"))
    if agri_score is not None and 0 <= agri_score <= 100:
        cat = str(agri.get("name_en") or "").strip()
        detail = f"Agribalyse lifecycle index ({cat})" if cat else "Agribalyse lifecycle index"
        return round(agri_score), detail, None
    return None


def _packaging_pillar(raw: dict[str, Any]) -> tuple[int, str]:
    packagings = raw.get("packagings")
    if isinstance(packagings, list) and packagings:
        scores: list[float] = []
        materials_found: list[str] = []
        recyclable_hits = 0
        for pkg in packagings:
            if not isinstance(pkg, dict):
                continue
            mat = str(pkg.get("material") or "").lower()
            rec = str(pkg.get("recycling") or "").lower()
            base = 52.0
            for key, (val, label) in PACKAGING_MATERIAL_SCORES.items():
                if key in mat:
                    base = float(val)
                    if label not in materials_found:
                        materials_found.append(label)
                    break
            if "recycle" in rec:
                base += 14.0
                recyclable_hits += 1
            elif "discard" in rec:
                base -= 16.0
            scores.append(_clamp(base))
        if scores:
            avg = round(sum(scores) / len(scores))
            mat_text = ", ".join(materials_found[:3]) if materials_found else "unspecified material"
            rec_text = (
                f"{recyclable_hits}/{len(scores)} recyclable"
                if recyclable_hits
                else "recyclability not confirmed"
            )
            return avg, f"{mat_text.capitalize()} · {rec_text}"

    # Fallback if packagings array is absent: check ecoscore_data packaging adjustment
    eco_data = raw.get("ecoscore_data") if isinstance(raw.get("ecoscore_data"), dict) else {}
    adj = eco_data.get("adjustments") if isinstance(eco_data.get("adjustments"), dict) else {}
    pkg_adj = adj.get("packaging") if isinstance(adj.get("packaging"), dict) else {}
    pkg_val = _num(pkg_adj.get("value"))
    if pkg_val is not None:
        return round(_clamp(75.0 + pkg_val * 2.5)), "Estimated from packaging recyclability data"
    return 50, "No packaging details disclosed (neutral default)"


def _ingredient_footprint_pillar(raw: dict[str, Any]) -> tuple[int, str]:
    analysis = _tags(raw, "ingredients_analysis_tags")
    cats = " ".join(_tags(raw, "categories_tags", "categories"))
    ing_text = str(raw.get("ingredients_text_en") or raw.get("ingredients_text") or "").lower()
    haystack = f"{cats} {ing_text}"

    score = 72.0
    notes: list[str] = []

    if "en:palm-oil" in analysis:
        score -= 26
        notes.append("contains palm oil")
    elif "en:palm-oil-free" in analysis:
        score += 10
        notes.append("palm-oil free")

    if "en:vegan" in analysis:
        score += 16
        notes.append("plant-based")
    elif "en:non-vegan" in analysis:
        score -= 8

    for kw, penalty, label in HIGH_IMPACT_KEYWORDS:
        if kw in haystack:
            score -= penalty
            notes.append(f"includes {label}")
            if len(notes) >= 3:
                break

    detail = ", ".join(notes).capitalize() if notes else "Standard mixed-ingredient footprint"
    return round(_clamp(score)), detail


def _certifications_pillar(raw: dict[str, Any]) -> tuple[int, str]:
    labels = _tags(raw, "labels_tags", "labels")
    score = 45.0
    matched: list[str] = []
    for tag, (bonus, name) in ECO_CERT_BONUS.items():
        if tag in labels and name not in matched:
            score += bonus
            matched.append(name)
    if matched:
        return round(_clamp(score)), "Certified: " + ", ".join(matched[:3])
    return round(score), "No organic or sustainability certifications listed"


def _processing_energy_pillar(raw: dict[str, Any]) -> tuple[int, str]:
    nova_raw = raw.get("nova_group")
    nova = int(nova_raw) if isinstance(nova_raw, int | str) and str(nova_raw).isdigit() else None
    mapping = {
        1: (95, "NOVA 1 · minimally processed (low industrial energy)"),
        2: (80, "NOVA 2 · basic culinary ingredient"),
        3: (62, "NOVA 3 · processed food"),
        4: (35, "NOVA 4 · ultra-processed (higher manufacturing energy)"),
    }
    if nova in mapping:
        return mapping[nova]
    return 60, "Processing level not reported"


def compute_eco_score(raw: dict[str, Any]) -> ScoreResult:
    """Compute EcoSwap's 5-pillar sustainability score from raw Open Food Facts data."""
    carbon = _carbon_pillar(raw)
    if carbon is None:
        # Lightweight search hits don't include ecoscore_data/packagings; keep OFF's score if present.
        raw_score = raw.get("ecoscore_score")
        if raw_score is None:
            raw_score = raw.get("environmental_score_score")
        val = _num(raw_score)
        if val is not None and 0 <= val <= 100:
            s = round(val)
            return ScoreResult(known=True, score=s, grade=grade_for_score(s))
        return ScoreResult(known=False)

    carbon_score, carbon_detail, co2_per_kg = carbon
    pkg_score, pkg_detail = _packaging_pillar(raw)
    ing_score, ing_detail = _ingredient_footprint_pillar(raw)
    cert_score, cert_detail = _certifications_pillar(raw)
    proc_score, proc_detail = _processing_energy_pillar(raw)

    pillars = [
        ("Carbon footprint", 0.40, carbon_score, carbon_detail),
        ("Packaging & circularity", 0.20, pkg_score, pkg_detail),
        ("Ingredient footprint", 0.20, ing_score, ing_detail),
        ("Certifications & farming", 0.10, cert_score, cert_detail),
        ("Processing energy", 0.10, proc_score, proc_detail),
    ]
    components = [
        ScoreComponent(
            name=name,
            weight=weight,
            score=score,
            weighted=round(score * weight, 1),
            detail=detail,
        )
        for name, weight, score, detail in pillars
    ]
    total = round(_clamp(sum(c.score * c.weight for c in components)))
    metrics: dict[str, Any] = {}
    if co2_per_kg is not None:
        metrics["co2_per_kg"] = co2_per_kg
    return ScoreResult(
        known=True,
        score=total,
        grade=grade_for_score(total),
        components=components,
        metrics=metrics,
    )


# ---------------------------------------------------------------------------
# 2. EcoSwap Health Score (4 weighted pillars)
# ---------------------------------------------------------------------------

# High-concern additives (nitrites, artificial sweeteners, synthetic dyes, BHA/BHT, trans/emulsifiers)
HIGH_CONCERN_ADDITIVES = frozenset(
    {
        "en:e102",
        "en:e104",
        "en:e110",
        "en:e122",
        "en:e124",
        "en:e129",
        "en:e133",
        "en:e150c",
        "en:e150d",
        "en:e171",
        "en:e249",
        "en:e250",
        "en:e251",
        "en:e252",
        "en:e320",
        "en:e321",
        "en:e407",
        "en:e433",
        "en:e466",
        "en:e471",
        "en:e472e",
        "en:e621",
        "en:e950",
        "en:e951",
        "en:e952",
        "en:e954",
        "en:e955",
    }
)
BENIGN_ADDITIVES = frozenset({"en:e300", "en:e306", "en:e322", "en:e330", "en:e440", "en:e500"})


def _nutrient_pillar(nutr: dict[str, Any]) -> tuple[int, str, dict[str, Any]] | None:
    sugars = _num(nutr.get("sugars_100g"))
    sat_fat = _num(nutr.get("saturated-fat_100g"))
    salt = _num(nutr.get("salt_100g"))
    fiber = _num(nutr.get("fiber_100g"))
    protein = _num(nutr.get("proteins_100g"))

    if all(v is None for v in (sugars, sat_fat, salt, fiber, protein)):
        return None

    score = 72.0
    notes: list[str] = []
    metrics: dict[str, Any] = {}

    if sugars is not None:
        metrics["sugars_100g"] = round(sugars, 1)
        # WHO / UK FSA: <=5g low, >22.5g high
        if sugars > 5:
            score -= min(38.0, (sugars - 5.0) * 1.15)
        if sugars >= 22.5:
            notes.append(f"high sugar ({sugars:.1f}g/100g)")
        elif sugars <= 5:
            score += 6
            notes.append(f"low sugar ({sugars:.1f}g)")

    if sat_fat is not None:
        metrics["saturated_fat_100g"] = round(sat_fat, 1)
        # UK FSA: <=1.5g low, >5g high
        if sat_fat > 1.5:
            score -= min(24.0, (sat_fat - 1.5) * 2.2)
        if sat_fat >= 5.0:
            notes.append(f"high sat. fat ({sat_fat:.1f}g)")

    if salt is not None:
        metrics["salt_100g"] = round(salt, 2)
        # UK FSA: <=0.3g low, >1.5g high
        if salt > 0.3:
            score -= min(20.0, (salt - 0.3) * 11.0)
        if salt >= 1.5:
            notes.append(f"high salt ({salt:.2f}g)")

    if fiber is not None:
        metrics["fiber_100g"] = round(fiber, 1)
        if fiber >= 3.0:
            score += min(16.0, fiber * 2.4)
            notes.append(f"good fiber ({fiber:.1f}g)")

    if protein is not None:
        metrics["proteins_100g"] = round(protein, 1)
        if protein >= 6.0:
            score += min(12.0, (protein - 4.0) * 1.1)
            if len(notes) < 3:
                notes.append(f"{protein:.1f}g protein")

    detail = ", ".join(notes[:3]).capitalize() if notes else "Balanced macronutrient profile"
    return round(_clamp(score)), detail, metrics


def _additives_pillar(raw: dict[str, Any]) -> tuple[int, str, int]:
    additives = _tags(raw, "additives_tags")
    if not additives:
        return 100, "No additives or E-numbers listed", 0

    high = [a for a in additives if a in HIGH_CONCERN_ADDITIVES]
    benign = [a for a in additives if a in BENIGN_ADDITIVES]
    moderate = len(additives) - len(high) - len(benign)

    score = 100.0 - len(high) * 24.0 - moderate * 10.0 - len(benign) * 3.0
    if high:
        names = ", ".join(a.split(":", 1)[-1].upper() for a in sorted(high)[:3])
        detail = f"{len(additives)} additives incl. high-concern ({names})"
    else:
        detail = f"{len(additives)} additive{'s' if len(additives) != 1 else ''}, none flagged high-concern"
    return round(_clamp(score)), detail, len(additives)


def _ingredient_quality_pillar(raw: dict[str, Any]) -> tuple[int, str]:
    analysis = _tags(raw, "ingredients_analysis_tags")
    labels = _tags(raw, "labels_tags", "labels")
    ing_n = _num(raw.get("ingredients_n"))

    score = 78.0
    notes: list[str] = []

    if "en:palm-oil" in analysis:
        score -= 22
        notes.append("contains palm oil")
    if ing_n is not None and ing_n > 0:
        n = int(ing_n)
        if n <= 5:
            score += 14
            notes.append(f"short list ({n} ingredients)")
        elif n >= 15:
            score -= min(25, (n - 12) * 2)
            notes.append(f"long list ({n} ingredients)")
    if any(t in labels for t in ("en:organic", "en:eu-organic", "en:usda-organic")):
        score += 10
        notes.append("organic ingredients")

    detail = ", ".join(notes[:3]).capitalize() if notes else "Standard ingredient profile"
    return round(_clamp(score)), detail


def compute_health_score(raw: dict[str, Any]) -> ScoreResult:
    """Compute EcoSwap's 4-pillar Health Score from nutriments, NOVA, additives, and ingredients."""
    nutr = raw.get("nutriments") if isinstance(raw.get("nutriments"), dict) else {}
    nutrient_res = _nutrient_pillar(nutr)
    nova_raw = raw.get("nova_group")
    nova = int(nova_raw) if isinstance(nova_raw, int | str) and str(nova_raw).isdigit() else None

    if nutrient_res is None and nova is None:
        return ScoreResult(known=False)

    nova_map = {
        1: (100, "NOVA 1 · unprocessed or minimally processed"),
        2: (78, "NOVA 2 · processed culinary ingredient"),
        3: (56, "NOVA 3 · processed food"),
        4: (22, "NOVA 4 · ultra-processed formulation"),
    }
    proc_score, proc_detail = nova_map.get(nova or 0, (60, "Processing level not reported"))
    add_score, add_detail, add_count = _additives_pillar(raw)
    qual_score, qual_detail = _ingredient_quality_pillar(raw)

    if nutrient_res is not None:
        nutr_score, nutr_detail, metrics = nutrient_res
        pillars = [
            ("Nutrient profile", 0.40, nutr_score, nutr_detail),
            ("Processing level", 0.25, proc_score, proc_detail),
            ("Additives & E-numbers", 0.20, add_score, add_detail),
            ("Ingredient quality", 0.15, qual_score, qual_detail),
        ]
    else:
        metrics = {}
        pillars = [
            ("Processing level", 0.45, proc_score, proc_detail),
            ("Additives & E-numbers", 0.30, add_score, add_detail),
            ("Ingredient quality", 0.25, qual_score, qual_detail),
        ]

    metrics["additives_count"] = add_count
    components = [
        ScoreComponent(
            name=name,
            weight=weight,
            score=score,
            weighted=round(score * weight, 1),
            detail=detail,
        )
        for name, weight, score, detail in pillars
    ]
    total = round(_clamp(sum(c.score * c.weight for c in components)))
    return ScoreResult(
        known=True,
        score=total,
        grade=grade_for_score(total),
        components=components,
        metrics=metrics,
    )
