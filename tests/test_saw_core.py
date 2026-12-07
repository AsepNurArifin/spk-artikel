"""Reference tests from PRD section 9 and the article's published results."""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest

import saw_core as core


@pytest.fixture(scope="module")
def dataset() -> pd.DataFrame:
    return core.load_dataset()


@pytest.fixture(scope="module")
def base_ranking(dataset: pd.DataFrame) -> pd.DataFrame:
    return core.rank_alternatives(dataset, core.BASE_WEIGHTS, "saw")


def test_dataset_contract(dataset: pd.DataFrame) -> None:
    assert len(dataset) == 192
    assert set(dataset["brand"]) == set(core.BRANDS)
    assert dataset["brand"].value_counts().to_dict() == {
        "infinix": 12,
        "poco": 20,
        "realme": 36,
        "samsung": 41,
        "vivo": 32,
        "xiaomi": 51,
    }
    assert dataset["C1"].min() == pytest.approx(2_044_815.74, abs=0.01)
    assert dataset["C1"].max() <= core.PRICE_MAX_IDR
    assert not dataset[list(core.CRITERIA_KEYS)].isna().any().any()
    assert (dataset[list(core.CRITERIA_KEYS)] > 0).all().all()
    assert dataset["model"].is_unique


def test_base_saw_top_three(base_ranking: pd.DataFrame) -> None:
    top = base_ranking.head(3)
    assert top["model"].tolist() == [
        "Infinix Note 12 Pro",
        "Xiaomi Redmi 10 Power",
        "Xiaomi Redmi Note 11S (8GB RAM + 128GB)",
    ]
    assert top["score"].tolist() == pytest.approx(
        [0.877367, 0.835898, 0.812728], abs=5e-7
    )


def test_base_statistics(base_ranking: pd.DataFrame) -> None:
    stats = core.score_statistics(base_ranking)
    assert stats["min"] == pytest.approx(0.436794, abs=5e-7)
    assert stats["min_model"] == "Vivo Y55S"
    assert stats["mean"] == pytest.approx(0.718392, abs=5e-7)
    assert stats["median"] == pytest.approx(0.719388, abs=5e-7)
    assert stats["sd"] == pytest.approx(0.047207, abs=5e-7)
    assert round(stats["mean"], 4) == 0.7184
    assert round(stats["median"], 4) == 0.7194
    assert round(stats["sd"], 4) == 0.0472


def test_reference_ties(base_ranking: pd.DataFrame) -> None:
    indexed = base_ranking.set_index("model")
    assert indexed.loc["Infinix Hot 20S", "score"] == pytest.approx(
        indexed.loc["Realme 10s", "score"], abs=1e-12
    )
    assert indexed.loc["POCO M4 Pro 4G (8GB RAM + 128GB)", "score"] == pytest.approx(
        indexed.loc["Xiaomi Redmi Note 10S (8GB RAM + 128GB)", "score"], abs=1e-12
    )
    assert bool(indexed.loc["Infinix Hot 20S", "is_tie"])
    assert bool(indexed.loc["POCO M4 Pro 4G (8GB RAM + 128GB)", "is_tie"])


def test_scenario_s1(dataset: pd.DataFrame) -> None:
    ranking = core.rank_alternatives(dataset, core.scenario_weights("S1"), "saw")
    summary, _ = core.robustness_analysis(dataset)
    row = summary.loc[summary["Kode"] == "S1"].iloc[0]
    assert ranking.iloc[0]["model"] == "Xiaomi Redmi 10 Power"
    assert ranking.iloc[0]["score"] == pytest.approx(0.8404, abs=5e-5)
    assert row["Spearman ρ"] == pytest.approx(0.844, abs=5e-4)
    assert row["Irisan top-10"] == 4


def test_scenario_s5_is_identical_to_base(dataset: pd.DataFrame, base_ranking: pd.DataFrame) -> None:
    ranking = core.rank_alternatives(dataset, core.scenario_weights("S5"), "saw")
    summary, _ = core.robustness_analysis(dataset)
    row = summary.loc[summary["Kode"] == "S5"].iloc[0]
    assert row["Spearman ρ"] == pytest.approx(1.0, abs=5e-4)
    assert row["Irisan top-10"] == 10
    assert ranking.iloc[0]["model"] == base_ranking.iloc[0]["model"]
    assert set(ranking.head(10)["model"]) == set(base_ranking.head(10)["model"])


def test_rom_cap(dataset: pd.DataFrame) -> None:
    ranking = core.rank_alternatives(dataset, core.BASE_WEIGHTS, "saw_rom128")
    summary, _ = core.robustness_analysis(dataset)
    row = summary.loc[summary["Kode"] == "saw_rom128"].iloc[0]
    assert ranking.iloc[0]["model"] == "Xiaomi Redmi 10 Power"
    assert ranking.iloc[0]["score"] == pytest.approx(0.9109, abs=5e-5)
    assert row["Spearman ρ"] == pytest.approx(0.946, abs=5e-4)
    assert row["Irisan top-10"] == 10
    # Models are capped, not dropped.
    assert len(ranking) == 192
    assert ranking["r_C3"].max() == pytest.approx(1.0)


def test_minmax(dataset: pd.DataFrame) -> None:
    ranking = core.rank_alternatives(dataset, core.BASE_WEIGHTS, "minmax")
    summary, _ = core.robustness_analysis(dataset)
    row = summary.loc[summary["Kode"] == "minmax"].iloc[0]
    assert ranking.iloc[0]["model"] == "Xiaomi Redmi 10 Power"
    assert ranking.iloc[0]["score"] == pytest.approx(0.8006, abs=5e-5)
    assert row["Spearman ρ"] == pytest.approx(0.862, abs=5e-4)
    assert row["Irisan top-10"] == 6


def test_weighted_product(dataset: pd.DataFrame) -> None:
    ranking = core.rank_alternatives(dataset, core.BASE_WEIGHTS, "wp")
    summary, _ = core.robustness_analysis(dataset)
    row = summary.loc[summary["Kode"] == "wp"].iloc[0]
    assert ranking.iloc[0]["model"] == "Infinix Note 12 Pro"
    assert ranking.iloc[0]["score"] == pytest.approx(0.0067, abs=5e-5)
    assert row["Spearman ρ"] == pytest.approx(0.908, abs=5e-4)
    assert row["Irisan top-10"] == 9


def test_topsis(dataset: pd.DataFrame) -> None:
    ranking = core.rank_alternatives(dataset, core.BASE_WEIGHTS, "topsis")
    summary, _ = core.robustness_analysis(dataset)
    row = summary.loc[summary["Kode"] == "topsis"].iloc[0]
    assert ranking.iloc[0]["model"] == "Infinix Note 12 Pro"
    assert ranking.iloc[0]["score"] == pytest.approx(0.7783, abs=5e-5)
    assert row["Spearman ρ"] == pytest.approx(0.855, abs=5e-4)
    assert row["Irisan top-10"] == 7


def test_custom_weights_are_normalised() -> None:
    weights = core.normalize_weights({"C1": 2.5, "C2": 0.5, "C3": 0.5, "C4": 0.5, "C5": 0.5, "C6": 0.5})
    assert weights.sum() == pytest.approx(1.0)
    assert weights[0] == pytest.approx(0.5)
    with pytest.raises(ValueError, match="negatif"):
        core.normalize_weights({"C1": -0.1, "C2": 0.5, "C3": 0.2, "C4": 0.2, "C5": 0.1, "C6": 0.1})
    with pytest.raises(ValueError, match="lebih dari nol"):
        core.normalize_weights({key: 0 for key in core.CRITERIA_KEYS})
    with pytest.raises(ValueError, match="tepat enam"):
        core.normalize_weights([0.5, 0.5])


def test_without_c6_matches_s5() -> None:
    dropped = core.without_c6(core.BASE_WEIGHTS)
    assert dropped["C6"] == 0
    assert sum(dropped.values()) == pytest.approx(1.0)
    for key in core.CRITERIA_KEYS:
        assert dropped[key] == pytest.approx(core.SCENARIO_WEIGHTS["S5"][key])


def test_validation_rejects_bad_rows(dataset: pd.DataFrame) -> None:
    missing = dataset.copy()
    missing.loc[0, "C2"] = np.nan
    assert not core.validate_dataset(missing).passed

    duplicate = dataset.copy()
    duplicate.loc[1, "model"] = duplicate.loc[0, "model"]
    assert not core.validate_dataset(duplicate).passed

    non_positive = dataset.copy()
    non_positive.loc[0, "C1"] = 0
    assert not core.validate_dataset(non_positive).passed

    unknown = dataset.copy()
    unknown.loc[0, "brand"] = "apple"
    report = core.validate_dataset(unknown)
    assert report.passed  # warning only, not a blocking error
    assert report.warnings


def test_contributions_sum_to_score(dataset: pd.DataFrame, base_ranking: pd.DataFrame) -> None:
    identifier = base_ranking.iloc[0]["id"]
    table = core.contributions(dataset, identifier, core.BASE_WEIGHTS, "saw")
    score = base_ranking.loc[base_ranking["id"] == identifier, "score"].iloc[0]
    assert table["Kontribusi"].sum() == pytest.approx(score, abs=1e-12)
    assert len(table) == 6
    assert table["Kontribusi"].sum() == pytest.approx(
        (table["Rating"] * table["Bobot"]).sum(), abs=1e-12
    )


def test_export_contains_metadata(dataset: pd.DataFrame, base_ranking: pd.DataFrame) -> None:
    payload = core.export_csv(base_ranking, core.BASE_WEIGHTS, "saw", "S0")
    exported = pd.read_csv(io.BytesIO(payload))
    assert len(exported) == 192
    assert {"metode", "skenario", "bobot_C1", "bobot_C6", "faktor_harga"} <= set(exported.columns)
    assert exported["metode"].iloc[0] == "SAW dasar"
    assert exported["faktor_harga"].iloc[0] == pytest.approx(core.PRICE_FACTOR)
    assert exported["bobot_C1"].iloc[0] == pytest.approx(0.25)


def test_rank_matrix_and_stability(dataset: pd.DataFrame) -> None:
    summary, rank_matrix = core.robustness_analysis(dataset)
    assert len(summary) == 12
    assert rank_matrix.shape == (192, 12)
    assert rank_matrix.loc["HP001"].notna().all()
    label, best, worst = core.stability_label(rank_matrix.loc["HP001"])
    assert label in {"Stabil", "Cukup stabil", "Peka terhadap asumsi"}
    assert best <= worst
    assert len(core.leading_candidates(summary)) >= 2


def test_brand_and_price_class_summaries(base_ranking: pd.DataFrame) -> None:
    brands = core.brand_summary(base_ranking)
    assert brands["Jumlah model"].sum() == 192
    assert brands["Top-15"].sum() == 15
    classes = core.price_class_summary(base_ranking)
    assert classes["Jumlah model"].tolist() == [62, 82, 48]
    assert classes["V rata-rata"].round(4).tolist() == [0.7234, 0.7111, 0.7243]
