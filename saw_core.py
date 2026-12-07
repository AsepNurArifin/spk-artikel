"""Pure ranking engine for the smartphone SAW decision-support prototype.

The module contains no Streamlit or other UI code. It reproduces the reference
results of the article "Model Perankingan Pemilihan Smartphone Menggunakan
Metode Simple Additive Weighting" and exposes the pieces the UI needs:
normalisation, five ranking methods, weight scenarios, robustness statistics,
tie detection, validation, and CSV export.

Criteria (C1-C6)
    C1 Harga            cost     Rp (converted)
    C2 RAM              benefit  GB
    C3 ROM              benefit  GB
    C4 Baterai          benefit  mAh
    C5 Kamera utama     benefit  MP
    C6 Jumlah inti      benefit  core
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PRICE_FACTOR = 198.5258
"""Fixed technical conversion factor from the article (not an exchange rate)."""

PRICE_MIN_IDR = 2_000_000
PRICE_MAX_IDR = 3_500_000

BRANDS = ("infinix", "poco", "realme", "samsung", "vivo", "xiaomi")
BRAND_LABELS = {
    "infinix": "Infinix",
    "poco": "POCO",
    "realme": "Realme",
    "samsung": "Samsung",
    "vivo": "Vivo",
    "xiaomi": "Xiaomi",
}

DATA_PATH = Path(__file__).resolve().parent / "data" / "smartphones_curated.csv"
EXPECTED_ROWS = 192

CRITERIA_KEYS = ("C1", "C2", "C3", "C4", "C5", "C6")


@dataclass(frozen=True)
class Criterion:
    key: str
    name: str
    unit: str
    direction: str
    column: str
    description: str

    @property
    def is_cost(self) -> bool:
        return self.direction == "cost"


CRITERIA: tuple[Criterion, ...] = (
    Criterion(
        "C1",
        "Harga",
        "Rp",
        "cost",
        "price_idr",
        "Harga hasil konversi faktor tetap 198,5258; semakin rendah semakin baik.",
    ),
    Criterion(
        "C2",
        "RAM",
        "GB",
        "benefit",
        "ram_gb",
        "Kapasitas memori kerja; semakin besar semakin baik.",
    ),
    Criterion(
        "C3",
        "ROM",
        "GB",
        "benefit",
        "rom_gb",
        "Kapasitas penyimpanan internal; semakin besar semakin baik.",
    ),
    Criterion(
        "C4",
        "Baterai",
        "mAh",
        "benefit",
        "battery_mah",
        "Kapasitas baterai; semakin besar semakin baik.",
    ),
    Criterion(
        "C5",
        "Kamera utama",
        "MP",
        "benefit",
        "camera_mp",
        "Resolusi kamera belakang utama; semakin besar semakin baik.",
    ),
    Criterion(
        "C6",
        "Jumlah inti",
        "inti",
        "benefit",
        "cores",
        "Proksi kinerja prosesor; nyaris konstan pada sampel ini.",
    ),
)
CRITERIA_BY_KEY = {criterion.key: criterion for criterion in CRITERIA}

BASE_WEIGHTS: dict[str, float] = {
    "C1": 0.25,
    "C2": 0.15,
    "C3": 0.15,
    "C4": 0.15,
    "C5": 0.10,
    "C6": 0.20,
}

SCENARIO_LABELS: dict[str, str] = {
    "S0": "S0 · Bobot dasar",
    "S1": "S1 · Harga dominan",
    "S2": "S2 · RAM dan ROM",
    "S3": "S3 · Baterai dan kamera",
    "S4": "S4 · Bobot sama",
    "S5": "S5 · Tanpa prosesor",
    "S6": "S6 · Harga rendah",
}

SCENARIO_NOTES: dict[str, str] = {
    "S0": "Bobot acuan artikel: C1 0,25; C2-C4 0,15; C5 0,10; C6 0,20.",
    "S1": "Harga 0,40; bobot lainnya turun proporsional.",
    "S2": "RAM 0,25; ROM 0,20; harga 0,20; baterai 0,15; kamera 0,10; prosesor 0,10.",
    "S3": "Baterai 0,30; kamera 0,20; harga 0,20; RAM 0,10; ROM 0,10; prosesor 0,10.",
    "S4": "Semua kriteria sama rata (1/6).",
    "S5": "C6 dihapus; bobotnya dibagi ulang proporsional ke lima kriteria lain.",
    "S6": "Harga 0,10; RAM, ROM, dan baterai 0,20; kamera dan prosesor 0,15.",
}

SCENARIO_WEIGHTS: dict[str, dict[str, float]] = {
    "S0": dict(BASE_WEIGHTS),
    "S1": {
        "C1": 0.40,
        "C2": 0.12,
        "C3": 0.12,
        "C4": 0.12,
        "C5": 0.08,
        "C6": 0.16,
    },
    "S2": {
        "C1": 0.20,
        "C2": 0.25,
        "C3": 0.20,
        "C4": 0.15,
        "C5": 0.10,
        "C6": 0.10,
    },
    "S3": {
        "C1": 0.20,
        "C2": 0.10,
        "C3": 0.10,
        "C4": 0.30,
        "C5": 0.20,
        "C6": 0.10,
    },
    "S4": {key: 1 / 6 for key in CRITERIA_KEYS},
    "S5": {
        "C1": 0.3125,
        "C2": 0.1875,
        "C3": 0.1875,
        "C4": 0.1875,
        "C5": 0.125,
        "C6": 0.0,
    },
    "S6": {
        "C1": 0.10,
        "C2": 0.20,
        "C3": 0.20,
        "C4": 0.20,
        "C5": 0.15,
        "C6": 0.15,
    },
}

METHOD_LABELS: dict[str, str] = {
    "saw": "SAW dasar",
    "saw_rom128": "SAW ROM ≤ 128 GB",
    "minmax": "SAW min–max",
    "wp": "Weighted Product",
    "topsis": "TOPSIS",
}

METHOD_NOTES: dict[str, str] = {
    "saw": "Normalisasi benefit x/max dan cost min/x, lalu jumlah terbobot.",
    "saw_rom128": "ROM 256 GB dipotong menjadi 128 GB sebelum normalisasi; model tetap diikutkan.",
    "minmax": "Benefit (x−min)/(max−min); cost (max−x)/(max−min).",
    "wp": "Perkalian berpangkat bobot pada rating ternormalisasi, lalu dibagi total agar nilai relatif berjumlah 1.",
    "topsis": "Normalisasi vektor, jarak ke solusi ideal dan anti-ideal, lalu kedekatan relatif.",
}

ADDITIVE_METHODS = {"saw", "saw_rom128", "minmax"}

RAW_COLUMNS = ("price_idr", "ram_gb", "rom_gb", "battery_mah", "camera_mp", "cores")
REQUIRED_COLUMNS = ("id", "brand", "model", *RAW_COLUMNS, *CRITERIA_KEYS)


# ---------------------------------------------------------------------------
# Data loading and validation
# ---------------------------------------------------------------------------


class DatasetValidationError(ValueError):
    """Raised when the dataset cannot be used for ranking."""

    def __init__(self, report: "ValidationReport"):
        self.report = report
        failed = [check.label for check in report.errors]
        super().__init__("Data tidak valid: " + "; ".join(failed))


@dataclass(frozen=True)
class ValidationCheck:
    key: str
    label: str
    passed: bool
    detail: str
    severity: str = "error"


@dataclass
class ValidationReport:
    checks: list[ValidationCheck] = field(default_factory=list)
    n_rows: int = 0
    n_brands: int = 0
    brands: tuple[str, ...] = ()

    @property
    def errors(self) -> list[ValidationCheck]:
        return [c for c in self.checks if not c.passed and c.severity == "error"]

    @property
    def warnings(self) -> list[ValidationCheck]:
        return [c for c in self.checks if not c.passed and c.severity == "warning"]

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "Pemeriksaan": check.label,
                    "Status": "Lulus" if check.passed else "Gagal",
                    "Tingkat": "Error" if check.severity == "error" else "Peringatan",
                    "Keterangan": check.detail,
                }
                for check in self.checks
            ]
        )


def load_dataset(path: str | Path | None = None, *, require_valid: bool = True) -> pd.DataFrame:
    """Load the curated CSV and coerce its numeric columns.

    ``require_valid`` raises :class:`DatasetValidationError` when a critical
    check fails, so the UI can show a clear message instead of ranking bad data.
    """

    frame = pd.read_csv(path or DATA_PATH)
    for column in ("price_idr", "ram_gb", "rom_gb", "battery_mah", "camera_mp", "cores", *CRITERIA_KEYS):
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    report = validate_dataset(frame)
    if require_valid and not report.passed:
        raise DatasetValidationError(report)
    return frame


def validate_dataset(frame: pd.DataFrame) -> ValidationReport:
    """Run the tabayyun checks displayed on the Data page."""

    checks: list[ValidationCheck] = []
    columns = set(frame.columns)

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in columns]
    checks.append(
        ValidationCheck(
            "columns",
            "Kelengkapan kolom",
            not missing_columns,
            "Semua kolom wajib tersedia."
            if not missing_columns
            else "Kolom hilang: " + ", ".join(missing_columns),
        )
    )

    if missing_columns:
        return ValidationReport(checks=checks, n_rows=len(frame))

    numeric_columns = [*RAW_COLUMNS, *CRITERIA_KEYS]
    missing_values = int(frame[numeric_columns].isna().sum().sum())
    checks.append(
        ValidationCheck(
            "missing",
            "Tanpa sel kosong",
            missing_values == 0,
            "Tidak ada sel kosong pada C1-C6."
            if missing_values == 0
            else f"{missing_values} sel kosong ditemukan.",
        )
    )

    non_numeric = 0
    for column in numeric_columns:
        non_numeric += int(pd.to_numeric(frame[column], errors="coerce").isna().sum())
    checks.append(
        ValidationCheck(
            "numeric",
            "Nilai numerik",
            non_numeric == 0,
            "Semua nilai kriteria numerik."
            if non_numeric == 0
            else f"{non_numeric} nilai tidak dapat dibaca sebagai angka.",
        )
    )

    numeric = frame[numeric_columns].apply(pd.to_numeric, errors="coerce")
    non_positive = int((numeric <= 0).sum().sum())
    checks.append(
        ValidationCheck(
            "positive",
            "Nilai lebih dari nol",
            non_positive == 0,
            "Semua nilai kriteria positif."
            if non_positive == 0
            else f"{non_positive} nilai ≤ 0 ditemukan.",
        )
    )

    duplicates = int(frame["model"].duplicated().sum())
    checks.append(
        ValidationCheck(
            "duplicates",
            "Nama model unik",
            duplicates == 0,
            "Tidak ada duplikasi nama model."
            if duplicates == 0
            else f"{duplicates} nama model duplikat ditemukan.",
        )
    )

    if "brand" in frame.columns:
        brands = tuple(sorted(frame["brand"].dropna().astype(str).unique()))
    else:
        brands = ()
    unknown_brands = sorted(set(brands) - set(BRANDS))
    checks.append(
        ValidationCheck(
            "brands",
            "Enam merek purposive",
            len(brands) == 6 and not unknown_brands,
            "Merek: " + ", ".join(BRAND_LABELS.get(brand, brand) for brand in brands)
            if brands
            else "Kolom merek tidak tersedia.",
            severity="warning",
        )
    )

    price_min = float(numeric["price_idr"].min()) if len(numeric) else 0.0
    price_max = float(numeric["price_idr"].max()) if len(numeric) else 0.0
    in_band = PRICE_MIN_IDR <= price_min and price_max <= PRICE_MAX_IDR
    checks.append(
        ValidationCheck(
            "price_band",
            "Rentang harga Rp2,0–3,5 juta",
            in_band,
            f"Rp{price_min:,.0f} – Rp{price_max:,.0f}".replace(",", ".")
            if len(numeric)
            else "Tidak ada harga.",
            severity="warning",
        )
    )

    checks.append(
        ValidationCheck(
            "rows",
            "Jumlah alternatif artikel",
            len(frame) == EXPECTED_ROWS,
            f"{len(frame)} alternatif (acuan artikel: {EXPECTED_ROWS}).",
            severity="warning",
        )
    )

    return ValidationReport(
        checks=checks,
        n_rows=len(frame),
        n_brands=len(brands),
        brands=brands,
    )


def criteria_matrix(frame: pd.DataFrame) -> np.ndarray:
    """Return the 192×6 decision matrix in C1-C6 order."""

    missing = [key for key in CRITERIA_KEYS if key not in frame.columns]
    if missing:
        raise DatasetValidationError(
            ValidationReport(
                checks=[
                    ValidationCheck(
                        "criteria",
                        "Kolom kriteria",
                        False,
                        "Kolom hilang: " + ", ".join(missing),
                    )
                ],
                n_rows=len(frame),
            )
        )
    return frame.loc[:, CRITERIA_KEYS].to_numpy(dtype=float)


# ---------------------------------------------------------------------------
# Weights
# ---------------------------------------------------------------------------


def normalize_weights(weights: Mapping[str, float] | Sequence[float]) -> np.ndarray:
    """Validate and normalise weights so they sum to one.

    Zero weights are allowed (S5 removes C6). Negative or non-finite weights,
    or an all-zero vector, are rejected with a clear message.
    """

    if isinstance(weights, Mapping):
        values = np.array([weights.get(key, 0.0) for key in CRITERIA_KEYS], dtype=float)
    else:
        values = np.array(list(weights), dtype=float)

    if values.shape != (len(CRITERIA_KEYS),):
        raise ValueError("Bobot harus berisi tepat enam nilai untuk C1-C6.")
    if not np.all(np.isfinite(values)):
        raise ValueError("Bobot mengandung nilai yang tidak valid.")
    if np.any(values < 0):
        raise ValueError("Bobot tidak boleh negatif.")
    total = float(values.sum())
    if total <= 0:
        raise ValueError("Total bobot harus lebih dari nol.")
    return values / total


def weights_dict(weights: Mapping[str, float] | Sequence[float]) -> dict[str, float]:
    values = normalize_weights(weights)
    return {key: float(value) for key, value in zip(CRITERIA_KEYS, values)}


def scenario_weights(name: str) -> dict[str, float]:
    try:
        return dict(SCENARIO_WEIGHTS[name.upper()])
    except KeyError as exc:
        raise ValueError(f"Skenario tidak dikenal: {name}") from exc


def effective_weights(
    preset: str | None = None,
    custom: Mapping[str, float] | Sequence[float] | None = None,
) -> dict[str, float]:
    """Resolve a preset or custom weights into a normalised six-key dict."""

    if custom is not None:
        return weights_dict(custom)
    if preset is None:
        return dict(BASE_WEIGHTS)
    return weights_dict(scenario_weights(preset))


def without_c6(weights: Mapping[str, float] | Sequence[float]) -> dict[str, float]:
    """Drop C6 and redistribute its weight proportionally (the S5 treatment).

    If C6 was the only weighted criterion, the remaining five receive equal
    weights instead of producing an unusable all-zero vector.
    """

    values = normalize_weights(weights).copy()
    values[5] = 0.0
    total = float(values.sum())
    if total <= 0:
        values[:5] = 1 / 5
    else:
        values = values / total
    return {key: float(value) for key, value in zip(CRITERIA_KEYS, values)}


# ---------------------------------------------------------------------------
# Scoring methods
# ---------------------------------------------------------------------------


@dataclass
class ScoreResult:
    method: str
    scores: pd.Series
    normalized: pd.DataFrame
    weighted: pd.DataFrame
    additive: bool

    def as_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        result = frame.copy()
        result["score"] = self.scores.to_numpy()
        for key in CRITERIA_KEYS:
            result[f"r_{key}"] = self.normalized[key].to_numpy()
            result[f"k_{key}"] = self.weighted[key].to_numpy()
        return result


def _saw_normalized(matrix: np.ndarray) -> np.ndarray:
    normalized = np.zeros_like(matrix, dtype=float)
    for index, criterion in enumerate(CRITERIA):
        column = matrix[:, index]
        if criterion.is_cost:
            normalized[:, index] = column.min() / column
        else:
            normalized[:, index] = column / column.max()
    return normalized


def _minmax_normalized(matrix: np.ndarray) -> np.ndarray:
    normalized = np.zeros_like(matrix, dtype=float)
    for index, criterion in enumerate(CRITERIA):
        column = matrix[:, index]
        spread = float(column.max() - column.min())
        if spread == 0:
            normalized[:, index] = 1.0
        elif criterion.is_cost:
            normalized[:, index] = (column.max() - column) / spread
        else:
            normalized[:, index] = (column - column.min()) / spread
    return normalized


def score_alternatives(
    frame: pd.DataFrame,
    weights: Mapping[str, float] | Sequence[float] = BASE_WEIGHTS,
    method: str = "saw",
) -> ScoreResult:
    """Score every alternative with one of the five methods.

    Returns scores plus the method-specific normalised and weighted matrices so
    the detail page can show the arithmetic without recomputing it.
    """

    method = method.lower()
    if method not in METHOD_LABELS:
        raise ValueError(f"Metode tidak dikenal: {method}")

    weights_array = normalize_weights(weights)
    matrix = criteria_matrix(frame)
    weight_row = pd.Series(weights_array, index=CRITERIA_KEYS)

    if method in {"saw", "saw_rom128"}:
        working = matrix.copy()
        if method == "saw_rom128":
            working[:, 2] = np.minimum(working[:, 2], 128.0)
        normalized = _saw_normalized(working)
        weighted = normalized * weights_array
        scores = weighted.sum(axis=1)
        additive = True
    elif method == "minmax":
        normalized = _minmax_normalized(matrix)
        weighted = normalized * weights_array
        scores = weighted.sum(axis=1)
        additive = True
    elif method == "wp":
        # WP in the article multiplies the SAW-normalised ratings, then
        # divides by their total so the relative preferences sum to one.
        normalized = _saw_normalized(matrix)
        weighted = np.power(normalized, weights_array)
        raw = weighted.prod(axis=1)
        scores = raw / raw.sum()
        additive = False
    else:  # TOPSIS
        denominator = np.sqrt((matrix**2).sum(axis=0))
        denominator[denominator == 0] = 1.0
        normalized = matrix / denominator
        weighted = normalized * weights_array
        ideal = np.where(
            np.array([criterion.is_cost for criterion in CRITERIA]),
            weighted.min(axis=0),
            weighted.max(axis=0),
        )
        anti_ideal = np.where(
            np.array([criterion.is_cost for criterion in CRITERIA]),
            weighted.max(axis=0),
            weighted.min(axis=0),
        )
        distance_ideal = np.sqrt(((weighted - ideal) ** 2).sum(axis=1))
        distance_anti = np.sqrt(((weighted - anti_ideal) ** 2).sum(axis=1))
        total_distance = distance_ideal + distance_anti
        scores = np.divide(
            distance_anti,
            total_distance,
            out=np.full_like(distance_anti, 0.5),
            where=total_distance != 0,
        )
        additive = False

    normalized_frame = pd.DataFrame(
        normalized, columns=CRITERIA_KEYS, index=frame.index
    )
    weighted_frame = pd.DataFrame(weighted, columns=CRITERIA_KEYS, index=frame.index)
    return ScoreResult(
        method=method,
        scores=pd.Series(scores, index=frame.index, name="score"),
        normalized=normalized_frame,
        weighted=weighted_frame,
        additive=additive,
    )


def rank_alternatives(
    frame: pd.DataFrame,
    weights: Mapping[str, float] | Sequence[float] = BASE_WEIGHTS,
    method: str = "saw",
) -> pd.DataFrame:
    """Return a ranking sorted by score, with sequential rank and tie flags.

    Ties keep a deterministic order but are explicitly marked; the order inside
    a tie is never presented as a real advantage.
    """

    result = score_alternatives(frame, weights, method)
    ranked = result.as_frame(frame)
    ranked = ranked.sort_values(
        ["score", "brand", "model"], ascending=[False, True, True], kind="stable"
    ).reset_index(drop=True)
    ranked.insert(0, "rank", np.arange(1, len(ranked) + 1))
    rounded = ranked["score"].round(9)
    tie_sizes = rounded.map(rounded.value_counts())
    ranked["tie_size"] = tie_sizes.astype(int)
    ranked["is_tie"] = ranked["tie_size"] > 1
    ranked["score_rounded"] = ranked["score"].round(4)
    ranked["price_juta"] = ranked["price_idr"] / 1_000_000
    ranked["value_per_million"] = ranked["score"] / ranked["price_juta"]
    return ranked


def tie_groups(ranking: pd.DataFrame) -> pd.DataFrame:
    """Return only alternatives that share an identical score."""

    tied = ranking.loc[ranking["is_tie"]].copy()
    if tied.empty:
        return tied
    tied["grup_seri"] = tied["score"].round(9).astype(str)
    return tied.sort_values(["score", "rank"], ascending=[False, True])


def contributions(
    frame: pd.DataFrame,
    identifier: str,
    weights: Mapping[str, float] | Sequence[float] = BASE_WEIGHTS,
    method: str = "saw",
) -> pd.DataFrame:
    """Per-criterion contribution for one alternative (additive methods)."""

    result = score_alternatives(frame, weights, method)
    if not result.additive:
        raise ValueError("Kontribusi aditif hanya tersedia untuk SAW dan min–max.")
    row = frame.index[frame["id"] == identifier]
    if len(row) == 0:
        raise KeyError(f"Alternatif tidak ditemukan: {identifier}")
    index = row[0]
    return pd.DataFrame(
        {
            "Kriteria": [criterion.name for criterion in CRITERIA],
            "Kode": list(CRITERIA_KEYS),
            "Bobot": normalize_weights(weights),
            "Nilai": criteria_matrix(frame)[frame.index.get_loc(index)],
            "Rating": result.normalized.loc[index, list(CRITERIA_KEYS)].to_numpy(),
            "Kontribusi": result.weighted.loc[index, list(CRITERIA_KEYS)].to_numpy(),
        }
    )


# ---------------------------------------------------------------------------
# Statistics and robustness
# ---------------------------------------------------------------------------


def score_statistics(ranking: pd.DataFrame) -> dict[str, float | str]:
    scores = ranking["score"]
    minimum_row = ranking.loc[scores.idxmin()]
    return {
        "min": float(scores.min()),
        "max": float(scores.max()),
        "mean": float(scores.mean()),
        "median": float(scores.median()),
        "sd": float(scores.std(ddof=1)),
        "min_id": str(minimum_row["id"]),
        "min_model": str(minimum_row["model"]),
        "min_brand": str(minimum_row["brand"]),
    }


def brand_summary(ranking: pd.DataFrame, top_n: int = 15) -> pd.DataFrame:
    top_ids = set(ranking.nsmallest(top_n, "rank")["id"])
    rows = []
    for brand in sorted(ranking["brand"].unique()):
        subset = ranking.loc[ranking["brand"] == brand]
        top_count = int(subset["id"].isin(top_ids).sum())
        rows.append(
            {
                "Merek": BRAND_LABELS.get(brand, brand),
                "Jumlah model": len(subset),
                "Harga rata-rata (juta)": subset["price_juta"].mean(),
                "V rata-rata": subset["score"].mean(),
                f"Top-{top_n}": top_count,
                f"% Top-{top_n}": top_count / len(subset) * 100,
            }
        )
    return pd.DataFrame(rows).sort_values("V rata-rata", ascending=False)


def price_class_summary(ranking: pd.DataFrame) -> pd.DataFrame:
    classes = [
        ("Rp2,0–2,5 juta", PRICE_MIN_IDR, 2_500_000, True),
        ("Rp2,5–3,0 juta", 2_500_000, 3_000_000, False),
        ("Rp3,0–3,5 juta", 3_000_000, PRICE_MAX_IDR + 1, False),
    ]
    rows = []
    for label, low, high, include_low in classes:
        if include_low:
            subset = ranking.loc[(ranking["price_idr"] >= low) & (ranking["price_idr"] <= high)]
        else:
            subset = ranking.loc[(ranking["price_idr"] > low) & (ranking["price_idr"] <= high)]
        best = subset.loc[subset["score"].idxmax()] if len(subset) else None
        rows.append(
            {
                "Kelas harga": label,
                "Jumlah model": len(subset),
                "V rata-rata": subset["score"].mean() if len(subset) else np.nan,
                "Model terbaik": best["model"] if best is not None else "–",
                "V terbaik": best["score"] if best is not None else np.nan,
            }
        )
    return pd.DataFrame(rows)


def robustness_analysis(
    frame: pd.DataFrame,
    baseline_weights: Mapping[str, float] | Sequence[float] = BASE_WEIGHTS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare S0-S6 and the five methods against the base SAW ranking.

    Returns ``(summary, rank_matrix)``. ``summary`` has one row per scenario or
    method; ``rank_matrix`` has one row per alternative and one column per
    condition. The reference for Spearman ρ and top-10 overlap is always the
    article's S0 SAW ranking, not the user's custom weights.
    """

    baseline = rank_alternatives(frame, baseline_weights, "saw")
    base_scores = baseline.set_index("id")["score"]
    base_top10 = set(baseline.head(10)["id"])

    summary_rows: list[dict[str, object]] = []
    rank_columns: dict[str, pd.Series] = {}

    def add_condition(kind: str, key: str, label: str, ranking: pd.DataFrame) -> None:
        scores = ranking.set_index("id")["score"].reindex(base_scores.index)
        rho = float(spearmanr(base_scores, scores).statistic)
        top10 = set(ranking.head(10)["id"])
        top_row = ranking.iloc[0]
        summary_rows.append(
            {
                "Jenis": kind,
                "Kode": key,
                "Kondisi": label,
                "Peringkat 1": top_row["model"],
                "Merek": BRAND_LABELS.get(top_row["brand"], top_row["brand"]),
                "V tertinggi": float(top_row["score"]),
                "Spearman ρ": rho,
                "Irisan top-10": len(base_top10 & top10),
                "Top-10 (%)": len(base_top10 & top10) / 10 * 100,
            }
        )
        rank_columns[key] = ranking.set_index("id")["rank"].reindex(base_scores.index)

    for key in ("S0", "S1", "S2", "S3", "S4", "S5", "S6"):
        ranking = rank_alternatives(frame, scenario_weights(key), "saw")
        add_condition("Skenario", key, SCENARIO_LABELS[key], ranking)

    for key in ("saw", "saw_rom128", "minmax", "wp", "topsis"):
        ranking = rank_alternatives(frame, baseline_weights, key)
        add_condition("Metode", key, METHOD_LABELS[key], ranking)

    summary = pd.DataFrame(summary_rows)
    rank_matrix = pd.DataFrame(rank_columns)
    rank_matrix.index.name = "id"
    return summary, rank_matrix


def stability_label(ranks: Iterable[float]) -> tuple[str, int, int]:
    """Classify how far a model moves across scenarios and methods."""

    values = [int(value) for value in ranks if pd.notna(value)]
    if not values:
        return "Tidak tersedia", 0, 0
    spread = max(values) - min(values)
    if spread <= 5:
        return "Stabil", min(values), max(values)
    if spread <= 20:
        return "Cukup stabil", min(values), max(values)
    return "Peka terhadap asumsi", min(values), max(values)


def leading_candidates(summary: pd.DataFrame) -> list[str]:
    """Distinct rank-1 models across conditions, in order of appearance."""

    seen: list[str] = []
    for model in summary["Peringkat 1"]:
        if model not in seen:
            seen.append(model)
    return seen


def similar_but_cheaper(
    ranking: pd.DataFrame,
    identifier: str,
    tolerance: float = 0.01,
) -> pd.DataFrame:
    """Models with a similar score but a lower price (anti-israf highlight)."""

    target_rows = ranking.loc[ranking["id"] == identifier]
    if target_rows.empty:
        return ranking.iloc[0:0]
    target = target_rows.iloc[0]
    mask = (
        (ranking["id"] != identifier)
        & (ranking["score"] >= target["score"] - tolerance)
        & (ranking["score"] <= target["score"] + tolerance)
        & (ranking["price_idr"] < target["price_idr"])
    )
    columns = ["rank", "brand", "model", "price_juta", "score", "score_rounded"]
    return ranking.loc[mask, columns].sort_values("price_juta")


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_csv(
    ranking: pd.DataFrame,
    weights: Mapping[str, float] | Sequence[float] = BASE_WEIGHTS,
    method: str = "saw",
    scenario: str = "Kustom",
) -> bytes:
    """CSV bytes with method, scenario, and six weights recorded per row."""

    normalised = normalize_weights(weights)
    exported = ranking.copy()
    exported["metode"] = METHOD_LABELS.get(method, method)
    exported["skenario"] = scenario
    for key, value in zip(CRITERIA_KEYS, normalised):
        exported[f"bobot_{key}"] = round(float(value), 6)
    exported["faktor_harga"] = PRICE_FACTOR
    exported["versi_dataset"] = "192 alternatif · 6 merek · Rp2,0–3,5 juta"

    columns = [
        "rank",
        "id",
        "brand",
        "model",
        "price_idr",
        "ram_gb",
        "rom_gb",
        "battery_mah",
        "camera_mp",
        "cores",
        "score",
        "tie_size",
        "metode",
        "skenario",
        "bobot_C1",
        "bobot_C2",
        "bobot_C3",
        "bobot_C4",
        "bobot_C5",
        "bobot_C6",
        "faktor_harga",
        "versi_dataset",
    ]
    return exported.loc[:, columns].to_csv(index=False).encode("utf-8-sig")


def comparison_table(
    frame: pd.DataFrame,
    identifiers: Sequence[str],
    weights: Mapping[str, float] | Sequence[float] = BASE_WEIGHTS,
    method: str = "saw",
) -> pd.DataFrame:
    """Side-by-side rows for 2-3 selected models."""

    ranking = rank_alternatives(frame, weights, method)
    selected = ranking.loc[ranking["id"].isin(identifiers)].copy()
    order = {identifier: index for index, identifier in enumerate(identifiers)}
    selected["_order"] = selected["id"].map(order)
    return selected.sort_values("_order").drop(columns="_order")
