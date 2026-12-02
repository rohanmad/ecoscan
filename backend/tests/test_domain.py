from app.domain import (
    category_candidates,
    humanize_tag,
    normalize_product,
    rank_alternatives,
    similarity,
)


def raw(code, name, score, grade="c", nutri="c", brand="Brand", tags=None, **extra):
    record = {
        "code": code,
        "product_name": name,
        "brands": brand,
        "categories_tags": tags if tags is not None else ["en:foods", "en:sweet-spreads"],
        "ecoscore_grade": grade,
        "ecoscore_score": score,
        "nutriscore_grade": nutri,
    }
    record.update(extra)
    return record


def test_normalize_reads_eco_score_and_brand():
    product = normalize_product(
        raw("3017620422003", "Nutella", 12, grade="f", brand="Ferrero, Nutella")
    )
    assert product.code == "3017620422003"
    assert product.name == "Nutella"
    assert product.brand == "Ferrero"
    assert product.eco.known is True
    assert product.eco.grade == "f"
    assert product.eco.score == 12
    assert product.nutri_grade == "c"


def test_normalize_marks_missing_or_invalid_eco_score_as_unknown():
    missing = normalize_product(raw("1", "Mystery", None, grade="unknown"))
    assert missing.eco.known is False
    assert missing.eco.score is None
    assert missing.eco.grade is None

    out_of_range = normalize_product(raw("2", "Odd", 140, grade="a"))
    assert out_of_range.eco.known is False

    boolean = normalize_product(raw("3", "Bool", True, grade="a"))
    assert boolean.eco.known is False


def test_normalize_falls_back_to_english_name_and_drops_bad_nutri_grade():
    product = normalize_product(
        {"code": "9", "product_name": "  ", "product_name_en": "Oat drink", "nutriscore_grade": "x"}
    )
    assert product.name == "Oat drink"
    assert product.nutri_grade is None


def test_humanize_tag():
    assert humanize_tag("en:sweet-spreads") == "Sweet spreads"


def test_category_candidates_skip_generic_and_non_english_and_put_specific_first():
    tags = [
        "en:foods",
        "en:spreads",
        "fr:pates-a-tartiner",
        "en:sweet-spreads",
        "en:hazelnut-spreads",
    ]
    assert category_candidates(tags) == ["en:hazelnut-spreads", "en:sweet-spreads", "en:spreads"]


def test_category_candidates_deduplicate():
    tags = ["en:spreads", "en:sweet-spreads", "en:spreads"]
    assert category_candidates(tags) == ["en:spreads", "en:sweet-spreads"]


def test_category_candidates_empty_when_only_generic():
    assert category_candidates(["en:foods", "en:beverages"]) == []


def test_rank_requires_known_source_score():
    source = normalize_product(raw("1", "Unknown", None, grade="unknown"))
    pool = [normalize_product(raw("2", "Good", 80, grade="a"))]
    assert rank_alternatives(source, pool, min_gain=10, limit=5) == []


def test_rank_only_returns_products_that_beat_the_gain_threshold():
    source = normalize_product(raw("1", "Source", 50))
    pool = [
        normalize_product(raw("2", "Barely", 55)),  # gain 5, below threshold
        normalize_product(raw("3", "Clear win", 70, brand="Other")),  # gain 20
        normalize_product(raw("4", "Worse", 30, brand="Third")),
    ]
    results = rank_alternatives(source, pool, min_gain=10, limit=5)
    assert [r.name for r in results] == ["Clear win"]
    assert results[0].eco_gain == 20


def test_rank_never_suggests_the_source_product_or_its_duplicate_listing():
    source = normalize_product(raw("1", "Oat Milk", 40, brand="Acme"))
    pool = [
        normalize_product(raw("1", "Oat Milk", 90, brand="Acme")),  # same barcode
        normalize_product(raw("2", "oat milk", 85, brand="ACME")),  # same name and brand
        normalize_product(raw("3", "Other Oat Milk", 80, brand="Beta")),
    ]
    results = rank_alternatives(source, pool, min_gain=10, limit=5)
    assert [r.code for r in results] == ["3"]


def test_rank_orders_by_score_then_nutri_then_name_and_respects_limit():
    source = normalize_product(raw("1", "Source", 10))
    pool = [
        normalize_product(raw("2", "Beta", 60, nutri="d", brand="B")),
        normalize_product(raw("3", "Alpha", 60, nutri="a", brand="A")),
        normalize_product(raw("4", "Gamma", 90, nutri="e", brand="G")),
        normalize_product(raw("5", "Delta", 30, nutri="a", brand="D")),
    ]
    results = rank_alternatives(source, pool, min_gain=10, limit=3)
    assert [r.name for r in results] == ["Gamma", "Alpha", "Beta"]


def test_rank_skips_products_without_a_name():
    source = normalize_product(raw("1", "Source", 10))
    pool = [normalize_product({"code": "2", "ecoscore_score": 90, "ecoscore_grade": "a"})]
    assert rank_alternatives(source, pool, min_gain=10, limit=5) == []


def test_similarity_is_share_of_source_categories():
    source = normalize_product(raw("1", "Source", 10, tags=["en:a", "en:b", "en:c", "en:d"]))
    half = normalize_product(raw("2", "Half", 80, tags=["en:a", "en:b"]))
    one = normalize_product(raw("3", "One", 80, tags=["en:a"]))
    assert similarity(source, half) == 0.5
    assert similarity(source, one) == 0.25


def test_rank_excludes_products_that_only_share_a_broad_category():
    source = normalize_product(
        raw(
            "1",
            "Nutella",
            12,
            tags=["en:spreads", "en:chocolate-spreads", "en:hazelnut-spreads", "en:cocoa-spreads"],
        )
    )
    honey = normalize_product(raw("2", "Honey", 94, tags=["en:spreads"]))
    cocoa = normalize_product(
        raw(
            "3",
            "Cocoa spread",
            60,
            tags=["en:spreads", "en:chocolate-spreads", "en:hazelnut-spreads"],
        )
    )
    results = rank_alternatives(source, [honey, cocoa], min_gain=10, limit=5)
    assert [r.name for r in results] == ["Cocoa spread"]
    assert results[0].similarity == 0.75


def test_normalize_handles_search_a_licious_fields_and_brand_slugs():
    record = {
        "code": "8052575090254",
        "product_name": "Nocciolata bio",
        "brands": ["xx:rigoni-di-asiago"],
        "categories": ["en:spreads", "en:cocoa-and-hazelnuts-spreads"],
        "environmental_score_grade": "c",
        "environmental_score_score": 55,
        "unique_scans_n": 704,
    }
    product = normalize_product(record)
    assert product.brand == "Rigoni Di Asiago"
    assert product.eco.known is True
    assert product.eco.grade == "c"
    assert product.eco.score == 55
    assert product.category == "Cocoa and hazelnuts spreads"
    assert product.popularity == 704


def test_rank_limits_brand_repetition_when_other_brands_exist():
    source = normalize_product(raw("1", "Nutella", 12))
    pool = [
        normalize_product(raw("2", "Spread A", 60, brand="Store")),
        normalize_product(raw("3", "Spread B", 58, brand="Store")),
        normalize_product(raw("4", "Spread C", 56, brand="Store")),
        normalize_product(raw("5", "Other Brand", 45, brand="Rigoni")),
    ]
    results = rank_alternatives(source, pool, min_gain=10, limit=3, max_per_brand=2)
    assert [r.brand for r in results] == ["Store", "Store", "Rigoni"]


def test_normalize_computes_weighted_eco_and_health_scores():
    record = raw(
        "3017620422003",
        "Nutella",
        12,
        grade="f",
        nova_group=4,
        ecoscore_data={
            "agribalyse": {
                "name_en": "Chocolate spread with hazelnuts",
                "score": 42,
                "co2_total": 9.11,
            },
        },
        packagings=[{"material": "en:glass", "recycling": "en:recycle"}],
        ingredients_analysis_tags=["en:palm-oil"],
        nutriments={
            "sugars_100g": 56.3,
            "saturated-fat_100g": 10.6,
            "salt_100g": 0.11,
            "fiber_100g": 0.0,
            "proteins_100g": 6.3,
        },
        additives_tags=["en:e322"],
        ingredients_n=7,
    )
    product = normalize_product(record)
    assert product.eco.known is True
    assert len(product.eco.components) == 5
    assert product.eco.metrics["co2_per_kg"] == 9.11
    assert abs(sum(c.weight for c in product.eco.components) - 1.0) < 1e-6

    assert product.health.known is True
    assert len(product.health.components) == 4
    assert product.health.score is not None and product.health.score < 50
    assert product.health.metrics["sugars_100g"] == 56.3
    assert product.health.metrics["additives_count"] == 1


def test_health_score_rewards_whole_foods_over_ultra_processed():
    oats = normalize_product(
        raw(
            "1",
            "Rolled Oats",
            90,
            nova_group=1,
            labels_tags=["en:organic"],
            nutriments={
                "sugars_100g": 1.0,
                "saturated-fat_100g": 1.2,
                "salt_100g": 0.01,
                "fiber_100g": 10.0,
                "proteins_100g": 13.0,
            },
            additives_tags=[],
            ingredients_n=1,
        )
    )
    soda = normalize_product(
        raw(
            "2",
            "Cola",
            40,
            nova_group=4,
            nutriments={"sugars_100g": 30.0, "saturated-fat_100g": 0.0, "salt_100g": 0.05},
            additives_tags=["en:e150d", "en:e950", "en:e951"],
            ingredients_n=16,
        )
    )
    assert oats.health.score is not None and soda.health.score is not None
    assert oats.health.score >= 85
    assert soda.health.score <= 45
