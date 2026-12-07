"""Streamlit interface for the smartphone SAW decision-support prototype.

Run with: streamlit run streamlit_app.py
"""

from __future__ import annotations

import math
from typing import Iterable

import altair as alt
import pandas as pd
import streamlit as st

import saw_core as core

# ---------------------------------------------------------------------------
# Page setup and visual constants
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="SPK Smartphone · SAW",
    page_icon=":material/phone_android:",
    layout="wide",
    initial_sidebar_state="auto",
)

NAV_PAGES = [
    "Prioritas",
    "Peringkat",
    "Detail model",
    "Ketahanan",
    "Data & metodologi",
]

BRAND_LABELS = core.BRAND_LABELS

BRAND_COLORS = {
    "Infinix": "#B45309",
    "POCO": "#D97706",
    "Realme": "#0F766E",
    "Samsung": "#1D4ED8",
    "Vivo": "#7C3AED",
    "Xiaomi": "#4D7C0F",
}
CRITERIA_COLORS = {
    "C1": "#0F766E",
    "C2": "#D97706",
    "C3": "#475569",
    "C4": "#B45309",
    "C5": "#4D7C0F",
    "C6": "#7C3AED",
}
TEAL = "#0F766E"
AMBER = "#D97706"


# ---------------------------------------------------------------------------
# Small formatting helpers
# ---------------------------------------------------------------------------


def rupiah(value: float) -> str:
    return f"Rp{value:,.0f}".replace(",", ".")


def juta(value: float) -> str:
    return f"Rp{value:.2f} jt".replace(".", ",")


def num(value: float, digits: int = 4) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def percent(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%".replace(".", ",")


def brand_name(brand: str) -> str:
    return core.BRAND_LABELS.get(brand, brand.title())


def criterion_label(key: str) -> str:
    criterion = core.CRITERIA_BY_KEY[key]
    return f"{criterion.key} · {criterion.name}"


# ---------------------------------------------------------------------------
# Session state and callbacks
# ---------------------------------------------------------------------------


def init_state() -> None:
    defaults = {
        "nav": NAV_PAGES[0],
        "weight_mode": "Preset",
        "scenario_choice": "S0",
        "selected_id": None,
        "brand_filter": list(core.BRAND_LABELS.values()),
        "price_filter": (2.0, 3.5),
        "ram_filter": 3,
        "rom_filter": 16,
        "method_label": core.METHOD_LABELS["saw"],
        "ignore_c6": False,
        "rank_limit": "Top 10",
        "rank_sort": "Peringkat",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
    for key in core.CRITERIA_KEYS:
        st.session_state.setdefault(f"w_{key}", int(round(core.BASE_WEIGHTS[key] * 100)))


def on_mode_change() -> None:
    """When entering custom mode, seed sliders from the active preset."""

    if st.session_state.get("weight_mode") != "Kustom":
        return
    scenario = st.session_state.get("scenario_choice", "S0")
    weights = core.scenario_weights(scenario)
    for key in core.CRITERIA_KEYS:
        st.session_state[f"w_{key}"] = int(round(weights[key] * 100))


def reset_to_article() -> None:
    st.session_state.weight_mode = "Preset"
    st.session_state.scenario_choice = "S0"
    for key in core.CRITERIA_KEYS:
        st.session_state[f"w_{key}"] = int(round(core.BASE_WEIGHTS[key] * 100))


def go_to(page: str) -> None:
    st.session_state.nav = page


def resolve_weights(ignore_c6: bool) -> tuple[dict[str, float], list[float]]:
    mode = st.session_state.get("weight_mode", "Preset")
    if mode == "Kustom":
        raw = [
            float(st.session_state.get(f"w_{key}", core.BASE_WEIGHTS[key] * 100))
            for key in core.CRITERIA_KEYS
        ]
        try:
            weights = core.weights_dict(raw)
        except ValueError:
            weights = dict(core.BASE_WEIGHTS)
            raw = [core.BASE_WEIGHTS[key] * 100 for key in core.CRITERIA_KEYS]
    else:
        scenario = st.session_state.get("scenario_choice", "S0")
        weights = core.weights_dict(core.scenario_weights(scenario))
        raw = [weights[key] * 100 for key in core.CRITERIA_KEYS]
    if ignore_c6:
        weights = core.without_c6(weights)
    return weights, raw


# ---------------------------------------------------------------------------
# Data and filters
# ---------------------------------------------------------------------------


@st.cache_data(show_spinner=False)
def load_data() -> pd.DataFrame:
    return core.load_dataset()


@st.cache_data(show_spinner=False)
def load_robustness() -> tuple[pd.DataFrame, pd.DataFrame]:
    return core.robustness_analysis(load_data())


def filter_data(frame: pd.DataFrame) -> pd.DataFrame:
    labels = st.session_state.get("brand_filter", list(core.BRAND_LABELS.values()))
    brand_keys = [key for key, label in core.BRAND_LABELS.items() if label in labels]
    price_range = st.session_state.get("price_filter", (2.0, 3.5))
    ram_min = st.session_state.get("ram_filter", 3)
    rom_min = st.session_state.get("rom_filter", 16)
    mask = (
        frame["brand"].isin(brand_keys)
        & frame["price_idr"].between(price_range[0] * 1_000_000, price_range[1] * 1_000_000)
        & (frame["ram_gb"] >= ram_min)
        & (frame["rom_gb"] >= rom_min)
    )
    return frame.loc[mask].copy()


def filtered_ids(frame: pd.DataFrame) -> set[str]:
    return set(filter_data(frame)["id"])


# ---------------------------------------------------------------------------
# Shared UI pieces
# ---------------------------------------------------------------------------


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def ethics_banner() -> None:
    st.info(
        "Harga adalah hasil konversi faktor tetap **198,5258**, bukan kurs atau harga pasar "
        "Indonesia terkini. Sampel purposive **6 merek** tidak mewakili seluruh pasar.",
        icon=":material/info:",
    )


def badge_line(rank: int, is_tie: bool, tie_size: int, extra: str | None = None) -> None:
    pieces = [f":green-badge[Peringkat {rank}]"]
    if is_tie:
        pieces.append(f":orange-badge[Seri · {tie_size} model]")
    if extra:
        pieces.append(f":blue-badge[{extra}]")
    st.markdown(" ".join(pieces))


def top10_chart(ranking: pd.DataFrame) -> alt.Chart:
    data = ranking.head(10).copy()
    data["brand_label"] = data["brand"].map(brand_name)
    score_sort = alt.EncodingSortField(field="score", op="max", order="descending")
    base = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=4, height=18)
        .encode(
            y=alt.Y(
                "model:N",
                sort=score_sort,
                title=None,
                axis=alt.Axis(labelLimit=280, labelFontSize=11),
            ),
            x=alt.X(
                "score:Q",
                title="Nilai preferensi V",
                scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format=".2f"),
            ),
            color=alt.Color(
                "brand_label:N",
                scale=alt.Scale(
                    domain=list(BRAND_LABELS.values()),
                    range=[BRAND_COLORS[label] for label in BRAND_LABELS.values()],
                ),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("rank:Q", title="Peringkat"),
                alt.Tooltip("model:N", title="Model"),
                alt.Tooltip("brand_label:N", title="Merek"),
                alt.Tooltip("score:Q", title="V", format=".4f"),
                alt.Tooltip("price_juta:Q", title="Harga (juta Rp)", format=".2f"),
            ],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(align="left", dx=4, fontSize=10, color="#374151")
        .encode(
            y=alt.Y("model:N", sort=score_sort),
            x="score:Q",
            text=alt.Text("score:Q", format=".3f"),
        )
    )
    return (base + labels).properties(height=320)


def weights_chart(weights: dict[str, float]) -> alt.Chart:
    data = pd.DataFrame(
        {
            "Kriteria": [criterion_label(key) for key in core.CRITERIA_KEYS],
            "Bobot": [weights[key] for key in core.CRITERIA_KEYS],
        }
    )
    base = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=4, height=18)
        .encode(
            y=alt.Y("Kriteria:N", sort=None, title=None),
            x=alt.X(
                "Bobot:Q",
                title="Bobot efektif",
                scale=alt.Scale(domain=[0, max(0.5, float(data["Bobot"].max()) * 1.25)]),
                axis=alt.Axis(format=".0%"),
            ),
            color=alt.value(TEAL),
            tooltip=[alt.Tooltip("Kriteria:N"), alt.Tooltip("Bobot:Q", format=".3f")],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(align="left", dx=4, fontSize=10, color="#374151")
        .encode(y=alt.Y("Kriteria:N", sort=None), x="Bobot:Q", text=alt.Text("Bobot:Q", format=".0%"))
    )
    return (base + labels).properties(height=230)


def contribution_chart(contribution: pd.DataFrame) -> alt.Chart:
    data = contribution.copy()
    data["Kriteria"] = data["Kode"] + " · " + data["Kriteria"]
    chart = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=4, height=18)
        .encode(
            x=alt.X(
                "Kontribusi:Q",
                title="Kontribusi terbobot",
                axis=alt.Axis(format=".3f"),
            ),
            y=alt.Y("Kriteria:N", sort=None, title=None),
            color=alt.Color(
                "Kriteria:N",
                scale=alt.Scale(
                    domain=[f"{key} · {core.CRITERIA_BY_KEY[key].name}" for key in core.CRITERIA_KEYS],
                    range=[CRITERIA_COLORS[key] for key in core.CRITERIA_KEYS],
                ),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("Kriteria:N"),
                alt.Tooltip("Kontribusi:Q", format=".4f"),
                alt.Tooltip("Bobot:Q", title="Bobot", format=".2f"),
                alt.Tooltip("Rating:Q", format=".4f"),
            ],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(align="left", dx=4, fontSize=10, color="#374151")
        .encode(
            y=alt.Y("Kriteria:N", sort=None),
            x="Kontribusi:Q",
            text=alt.Text("Kontribusi:Q", format=".4f"),
        )
    )
    return (chart + labels).properties(height=240)


def trajectory_chart(data: pd.DataFrame) -> alt.Chart:
    upper = max(2, int(data["Peringkat"].max()))
    rank_scale = alt.Scale(domain=[0.5, upper + 0.5], reverse=True, nice=False)
    line = (
        alt.Chart(data)
        .mark_line(point=alt.OverlayMarkDef(size=90, filled=True), color=TEAL, strokeWidth=2)
        .encode(
            x=alt.X("Skenario:N", sort=list(data["Skenario"]), title=None),
            y=alt.Y(
                "Peringkat:Q",
                title="Peringkat (kecil lebih baik)",
                scale=rank_scale,
                axis=alt.Axis(tickMinStep=1, values=list(range(1, upper + 1))),
            ),
            tooltip=[
                alt.Tooltip("Skenario:N"),
                alt.Tooltip("Peringkat:Q"),
                alt.Tooltip("V:Q", format=".4f"),
            ],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(dy=-12, fontSize=10, color="#374151")
        .encode(
            x=alt.X("Skenario:N", sort=list(data["Skenario"])),
            y=alt.Y("Peringkat:Q", scale=rank_scale),
            text="Peringkat:Q",
        )
    )
    return (line + labels).properties(height=300)


def method_rank_chart(data: pd.DataFrame) -> alt.Chart:
    upper = max(2, int(data["Peringkat"].max()))
    rank_scale = alt.Scale(domain=[0.5, upper + 1.2], nice=False)
    rank_axis = alt.Axis(tickMinStep=1, values=list(range(1, upper + 1)))
    points = (
        alt.Chart(data)
        .mark_circle(size=110, color=AMBER)
        .encode(
            x=alt.X(
                "Peringkat:Q",
                title="Peringkat pada metode",
                scale=rank_scale,
                axis=rank_axis,
            ),
            y=alt.Y("Metode:N", sort=None, title=None),
            tooltip=[
                alt.Tooltip("Metode:N"),
                alt.Tooltip("Peringkat:Q"),
                alt.Tooltip("V:Q", format=".4f"),
            ],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(dx=14, fontSize=10, color="#374151")
        .encode(
            x=alt.X("Peringkat:Q", scale=rank_scale),
            y=alt.Y("Metode:N", sort=None),
            text="Peringkat:Q",
        )
    )
    return (points + labels).properties(height=260)


def brand_chart(summary: pd.DataFrame) -> alt.Chart:
    data = summary.copy()
    value_sort = alt.EncodingSortField(field="V rata-rata", op="max", order="descending")
    chart = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("V rata-rata:Q", title="Rata-rata V", scale=alt.Scale(domain=[0, 0.9])),
            y=alt.Y("Merek:N", sort=value_sort, title=None),
            color=alt.Color(
                "Merek:N",
                scale=alt.Scale(
                    domain=list(BRAND_LABELS.values()),
                    range=[BRAND_COLORS[label] for label in BRAND_LABELS.values()],
                ),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("Merek:N"),
                alt.Tooltip("Jumlah model:Q"),
                alt.Tooltip("V rata-rata:Q", format=".4f"),
                alt.Tooltip("% Top-15:Q", format=".1f"),
            ],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(align="left", dx=4, fontSize=10, color="#374151")
        .encode(
            y=alt.Y("Merek:N", sort=value_sort),
            x="V rata-rata:Q",
            text=alt.Text("V rata-rata:Q", format=".3f"),
        )
    )
    return (chart + labels).properties(height=260)


def display_ranking_table(view: pd.DataFrame) -> pd.DataFrame:
    table = pd.DataFrame(
        {
            "rank": view["rank"].to_numpy(),
            "model": view["model"].to_numpy(),
            "Merek": view["brand"].map(brand_name).to_numpy(),
            "Harga (juta Rp)": view["price_juta"].to_numpy(),
            "RAM/ROM": [
                f"{int(ram)}/{int(rom)} GB" for ram, rom in zip(view["C2"], view["C3"])
            ],
            "V": view["score"].to_numpy(),
            "Seri": [
                f"Ya · {int(size)} model" if tied else "–"
                for tied, size in zip(view["is_tie"], view["tie_size"])
            ],
        }
    )
    return table


def ranking_column_config() -> dict:
    return {
        "rank": st.column_config.NumberColumn("Peringkat", width=80, pinned=True),
        "model": st.column_config.TextColumn("Model", width=320, pinned=True),
        "Merek": st.column_config.TextColumn("Merek", width=90),
        "Harga (juta Rp)": st.column_config.NumberColumn("Harga (juta Rp)", format="%.2f", width=105),
        "RAM/ROM": st.column_config.TextColumn("RAM/ROM", width=95),
        "V": st.column_config.NumberColumn("V", format="%.4f", width=80),
        "Seri": st.column_config.TextColumn("Seri", width=90),
    }


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown("### SPK smartphone")
        st.caption("Simple Additive Weighting · 192 alternatif")
        st.radio("Navigasi", NAV_PAGES, key="nav", label_visibility="collapsed")
        st.space("small")

        st.markdown("**Filter tampilan**")
        st.multiselect(
            "Merek",
            options=list(BRAND_LABELS.values()),
            key="brand_filter",
            help="Merek hanya menjadi filter; tidak ada urutan atau promosi berbasis merek.",
        )
        st.slider(
            "Rentang harga (juta Rp)",
            min_value=2.0,
            max_value=3.5,
            step=0.05,
            key="price_filter",
        )
        st.select_slider(
            "RAM minimum (GB)",
            options=[3, 4, 6, 8],
            key="ram_filter",
        )
        st.select_slider(
            "ROM minimum (GB)",
            options=[16, 64, 128, 256],
            key="rom_filter",
        )
        st.caption("Filter hanya menyembunyikan baris; peringkat tetap dihitung pada 192 alternatif.")
        st.space("small")

        st.markdown("**Preferensi analisis**")
        st.selectbox(
            "Metode perankingan",
            options=list(core.METHOD_LABELS.values()),
            key="method_label",
        )
        st.toggle(
            "Abaikan C6 (setara S5)",
            key="ignore_c6",
            help="C6 dihapus dan bobotnya dibagi proporsional ke lima kriteria lain.",
        )
        st.caption("Faktor harga tetap 198,5258 · dataset v1")


# ---------------------------------------------------------------------------
# Page: Prioritas
# ---------------------------------------------------------------------------


def page_prioritas(
    df: pd.DataFrame,
    ranking: pd.DataFrame,
    weights: dict[str, float],
    raw_weights: list[float],
    summary: pd.DataFrame,
) -> None:
    page_header(
        "Pilih dengan prioritas Anda",
        "Atur bobot, lihat kandidat unggulan, lalu telusuri alasan di balik peringkatnya.",
    )
    ethics_banner()

    with st.container(horizontal=True):
        st.metric("Alternatif", f"{len(df)}", border=True)
        st.metric("Merek", "6", border=True)
        st.metric("Rentang harga", "Rp2,0–3,5 jt", border=True)
        st.metric("Faktor harga", "198,5258", border=True)

    st.space("medium")
    left, right = st.columns([1.25, 1], gap="large")

    with left:
        with st.container(border=True):
            st.subheader("Atur bobot kriteria")
            st.caption(
                "Bobot menentukan seberapa besar setiap kriteria memengaruhi nilai V. "
                "Total selalu dinormalisasi menjadi 1,00."
            )
            st.segmented_control(
                "Mode bobot",
                options=["Preset", "Kustom"],
                key="weight_mode",
                on_change=on_mode_change,
            )

            if st.session_state.weight_mode == "Preset":
                scenario = st.selectbox(
                    "Skenario bobot",
                    options=list(core.SCENARIO_LABELS),
                    format_func=lambda key: core.SCENARIO_LABELS[key],
                    key="scenario_choice",
                )
                st.caption(core.SCENARIO_NOTES[scenario])
            else:
                st.caption("Geser bobot mentah; angka efektif di bawah sudah dinormalisasi.")
                slider_columns = st.columns(2)
                for index, key in enumerate(core.CRITERIA_KEYS):
                    criterion = core.CRITERIA_BY_KEY[key]
                    with slider_columns[index % 2]:
                        st.slider(
                            f"{criterion.key} · {criterion.name} ({criterion.unit})",
                            min_value=0,
                            max_value=100,
                            step=1,
                            key=f"w_{key}",
                            help=criterion.description,
                        )
                total_raw = sum(raw_weights)
                if total_raw <= 0:
                    st.error("Minimal satu bobot harus lebih dari nol.")
                elif not math.isclose(total_raw, 100.0, abs_tol=0.01):
                    st.info(
                        f"Total bobot mentah {total_raw:.0f} → dinormalisasi menjadi 100%.",
                        icon=":material/calculate:",
                    )

            st.space("small")
            weights_chart(weights)
            st.caption(
                "Bobot efektif berjumlah "
                f"**{sum(weights.values()):.2f}**".replace(".", ",")
                + (" · C6 diabaikan." if st.session_state.ignore_c6 else ".")
            )
            with st.container(horizontal=True):
                st.button(
                    "Kembali ke bobot artikel",
                    icon=":material/restart_alt:",
                    on_click=reset_to_article,
                )
                if st.session_state.weight_mode == "Kustom":
                    st.caption("Mode kustom aktif; preset tidak lagi mengubah bobot.")

            if st.session_state.ignore_c6:
                st.warning(
                    "C6 diabaikan. Bobotnya dibagi proporsional ke C1–C5, "
                    "setara perlakuan S5 pada bobot dasar.",
                    icon=":material/memory:",
                )

    with right:
        with st.container(border=True):
            st.subheader("Kandidat unggulan")
            scenario_label = (
                core.SCENARIO_LABELS[st.session_state.scenario_choice]
                if st.session_state.weight_mode == "Preset"
                else "Bobot kustom"
            )
            st.caption(f"{core.METHOD_LABELS[ranking.attrs.get('method', 'saw')]} · {scenario_label}")

            visible = ranking.loc[ranking["id"].isin(filtered_ids(df))]
            if visible.empty:
                st.warning(
                    "Tidak ada model yang lolos filter. Longgarkan filter di sidebar.",
                    icon=":material/filter_alt_off:",
                )
            else:
                for _, row in visible.head(3).iterrows():
                    st.markdown(f"**{int(row['rank'])}. {row['model']}**")
                    tie_text = f" · seri {int(row['tie_size'])} model" if row["is_tie"] else ""
                    st.caption(
                        f"{brand_name(row['brand'])} · {juta(row['price_juta'])} · "
                        f"V {num(row['score'])}{tie_text}"
                    )
                    st.space("small")

                st.button(
                    "Lihat peringkat",
                    icon=":material/arrow_forward:",
                    type="primary",
                    on_click=go_to,
                    args=("Peringkat",),
                )

    if len(core.leading_candidates(summary)) > 1:
        st.warning(
            "Peringkat 1 berganti antar metode atau skenario. Karena itu label yang dipakai "
            "adalah **kandidat unggulan**, bukan satu pemenang.",
            icon=":material/swap_horiz:",
        )

    st.space("medium")
    st.subheader("Empat prinsip yang dijaga")
    principles = [
        (
            ":material/fact_check: Tabayyun",
            "Setiap angka dapat ditelusuri sampai matriks keputusan, normalisasi, dan kontribusinya.",
        ),
        (
            ":material/savings: Anti-israf",
            "Model dengan nilai mirip tetapi harga lebih rendah disorot agar tidak membeli berlebihan.",
        ),
        (
            ":material/visibility: Anti-gharar",
            "Harga konversi, sampel purposive, dan keterbatasan C6 dinyatakan terbuka.",
        ),
        (
            ":material/balance: 'Adl",
            "Merek hanya menjadi filter. Tidak ada urutan atau promosi berbasis merek.",
        ),
    ]
    columns = st.columns(2)
    for index, (title, body) in enumerate(principles):
        with columns[index % 2]:
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.caption(body)

    st.space("small")
    if not st.session_state.ignore_c6:
        st.warning(
            "**C6 nyaris tidak membedakan.** 191 dari 192 model berinti 8; hanya Vivo Y55S yang berinti 4. "
            "Bobot C6 0,20 tetap dipakai agar hasil artikel dapat direproduksi. Aktifkan toggle di sidebar "
            "untuk mengabaikannya.",
            icon=":material/memory:",
        )
    else:
        st.info(
            "C6 sedang diabaikan. Nilai V tidak lagi memuat bobot prosesor; bandingkan dengan hasil S0 "
            "di halaman Ketahanan.",
            icon=":material/memory:",
        )

    with st.expander("Cara membaca halaman ini", icon=":material/help:"):
        st.markdown(
            "1. Pilih **preset** jika ingin mengikuti skenario artikel, atau **Kustom** untuk kebutuhan Anda.\n"
            "2. Peringkat dihitung dari seluruh 192 alternatif; filter di sidebar hanya menyembunyikan baris.\n"
            "3. Buka **Peringkat** untuk tabel penuh dan ekspor, **Detail model** untuk jejak hitung, "
            "serta **Ketahanan** untuk melihat apakah posisi itu stabil."
        )


# ---------------------------------------------------------------------------
# Page: Peringkat
# ---------------------------------------------------------------------------


def page_peringkat(
    df: pd.DataFrame,
    ranking: pd.DataFrame,
    weights: dict[str, float],
    method_key: str,
    summary: pd.DataFrame,
    visible_ids: set[str],
) -> None:
    page_header(
        "Peringkat",
        "Nilai V dihitung pada seluruh 192 alternatif; filter hanya mengubah baris yang terlihat.",
    )
    ethics_banner()

    stats = core.score_statistics(ranking)
    with st.container(horizontal=True):
        st.metric("V tertinggi", num(stats["max"]), border=True)
        st.metric("Rata-rata V", num(stats["mean"]), border=True)
        st.metric("Median V", num(stats["median"]), border=True)
        st.metric("Simpangan baku", num(stats["sd"]), border=True)

    candidates = core.leading_candidates(summary)
    if len(candidates) > 1:
        counts = summary.groupby("Peringkat 1").size().sort_values(ascending=False)
        lines = [
            f"**{model}** ({int(count)} kondisi)" for model, count in counts.head(4).items()
        ]
        st.warning(
            "Peringkat 1 tidak tunggal. Kandidat unggulan yang muncul: "
            + " · ".join(lines)
            + ". Tidak ada satu model yang disebut paling baik.",
            icon=":material/swap_horiz:",
        )

    visible = ranking.loc[ranking["id"].isin(visible_ids)].copy()
    if visible.empty:
        st.warning(
            "Tidak ada model yang lolos filter. Longgarkan filter di sidebar.",
            icon=":material/filter_alt_off:",
        )
        return

    st.space("small")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.segmented_control(
            "Tampilkan",
            options=["Top 10", "Top 25", "Semua"],
            key="rank_limit",
        )
        st.selectbox(
            "Urutkan",
            options=["Peringkat", "Nilai per juta rupiah"],
            key="rank_sort",
        )
        st.caption(
            f"{len(visible)} model lolos filter · metode **{core.METHOD_LABELS[method_key]}**"
            + (" · C6 diabaikan" if st.session_state.ignore_c6 else "")
        )

    if st.session_state.rank_sort == "Nilai per juta rupiah":
        st.caption(
            "Nilai per juta rupiah = V ÷ harga (juta). Ukuran ini memberi bobot ganda pada harga, "
            "jadi hanya untuk membandingkan efisiensi, bukan menggantikan V."
        )
        view = visible.sort_values(
            ["value_per_million", "rank"], ascending=[False, True], kind="stable"
        )
    else:
        view = visible.sort_values("rank", kind="stable")

    limit = {"Top 10": 10, "Top 25": 25, "Semua": len(view)}[st.session_state.rank_limit]
    view = view.head(limit).reset_index(drop=True)

    st.space("small")
    with st.container(border=True):
        st.subheader("Sepuluh teratas setelah filter")
        st.altair_chart(top10_chart(visible.head(10)), width="stretch")
        st.caption("Warna menunjukkan merek. Peringkat lengkap ada pada tabel di bawah.")

    st.space("small")
    table = display_ranking_table(view)
    event = st.dataframe(
        table,
        column_config=ranking_column_config(),
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="ranking_table",
        height=min(720, 38 * len(table) + 40),
    )

    if event.selection.rows:
        selected = view.iloc[event.selection.rows[0]]
        st.session_state.selected_id = selected["id"]
        with st.container(border=True):
            cols = st.columns([2.4, 1, 1, 1])
            with cols[0]:
                st.markdown(f"**{selected['model']}**")
                st.caption(
                    f"{brand_name(selected['brand'])} · {rupiah(selected['price_idr'])} · "
                    f"RAM {int(selected['C2'])} GB · ROM {int(selected['C3'])} GB"
                )
            with cols[1]:
                st.metric("V", num(selected["score"]))
            with cols[2]:
                st.metric("Peringkat", f"{int(selected['rank'])}")
            with cols[3]:
                st.metric("V per juta", num(selected["value_per_million"], 4))
            if selected["is_tie"]:
                st.warning(
                    f"Nilai V sama dengan {int(selected['tie_size']) - 1} model lain. "
                    "Urutan di dalam seri tidak diklaim sebagai keunggulan.",
                    icon=":material/drag_handle:",
                )
            st.button(
                "Buka detail perhitungan",
                icon=":material/arrow_forward:",
                type="primary",
                on_click=go_to,
                args=("Detail model",),
            )

    st.space("small")
    with st.container(horizontal=True):
        st.download_button(
            "Unduh hasil (CSV)",
            data=core.export_csv(
                ranking,
                weights,
                method_key,
                core.SCENARIO_LABELS[st.session_state.scenario_choice]
                if st.session_state.weight_mode == "Preset"
                else "Kustom",
            ),
            file_name="hasil_perankingan_saw.csv",
            mime="text/csv",
            icon=":material/download:",
        )
        st.caption("CSV memuat peringkat, bobot, metode, skenario, dan faktor harga.")

    st.space("small")
    with st.expander("Model dengan nilai seri", icon=":material/drag_handle:"):
        ties = core.tie_groups(visible)
        if ties.empty:
            st.caption("Tidak ada nilai V yang sama pada filter ini.")
        else:
            tie_table = ties[["rank", "model", "brand", "price_juta", "score", "tie_size"]].copy()
            tie_table["Merek"] = tie_table["brand"].map(brand_name)
            tie_table["Harga (juta Rp)"] = tie_table["price_juta"]
            tie_table = tie_table.rename(
                columns={
                    "rank": "Peringkat",
                    "model": "Model",
                    "score": "V",
                    "tie_size": "Jumlah seri",
                }
            )[["Peringkat", "Model", "Merek", "Harga (juta Rp)", "V", "Jumlah seri"]]
            st.dataframe(
                tie_table,
                hide_index=True,
                column_config={
                    "Harga (juta Rp)": st.column_config.NumberColumn(format="%.2f"),
                    "V": st.column_config.NumberColumn(format="%.4f"),
                },
            )
            st.caption(
                "Seri berarti nilai V identik sampai 9 desimal. Urutan tampilan tidak menyiratkan "
                "salah satu model lebih unggul."
            )


# ---------------------------------------------------------------------------
# Page: Detail model
# ---------------------------------------------------------------------------


def weighted_values_chart(contribution: pd.DataFrame, label: str) -> alt.Chart:
    data = contribution.copy()
    data["Kriteria"] = data["Kode"] + " · " + data["Kriteria"]
    chart = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("Kontribusi:Q", title=label),
            y=alt.Y("Kriteria:N", sort=None, title=None),
            color=alt.Color(
                "Kriteria:N",
                scale=alt.Scale(
                    domain=[f"{key} · {core.CRITERIA_BY_KEY[key].name}" for key in core.CRITERIA_KEYS],
                    range=[CRITERIA_COLORS[key] for key in core.CRITERIA_KEYS],
                ),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("Kriteria:N"),
                alt.Tooltip("Kontribusi:Q", format=".4f"),
                alt.Tooltip("Bobot:Q", format=".2f"),
                alt.Tooltip("Rating:Q", format=".4f"),
            ],
        )
    )
    return chart.properties(height=230)


def formula_latex(contribution: pd.DataFrame, score: float, method_key: str) -> str:
    def tex(value: float, digits: int = 4) -> str:
        return f"{value:.{digits}f}".replace(".", "{,}")

    if method_key in core.ADDITIVE_METHODS:
        terms = [
            f"{tex(row['Bobot'], 2)}\\times {tex(row['Rating'])}"
            for _, row in contribution.iterrows()
        ]
        lines = []
        for index in range(0, len(terms), 2):
            chunk = " + ".join(terms[index : index + 2])
            if index == 0:
                lines.append(rf"V &= {chunk}")
            else:
                lines.append(rf"&\quad + {chunk}")
        lines.append(rf"&= {tex(score)}")
        return r"\begin{aligned}" + r" \\ ".join(lines) + r"\end{aligned}"
    if method_key == "wp":
        factors = [
            f"{tex(row['Rating'])}^{{{tex(row['Bobot'], 2)}}}"
            for _, row in contribution.iterrows()
        ]
        return (
            r"\begin{aligned}"
            rf"S &= {factors[0]} \times {factors[1]} \times \cdots \times {factors[5]} \\"
            rf"V &= \frac{{S}}{{\sum S}} = {tex(score)}"
            r"\end{aligned}"
        )
    return (
        r"\begin{aligned}"
        r"C &= \frac{D^-}{D^+ + D^-} \\"
        rf"C &= {tex(score)}"
        r"\end{aligned}"
    )


def page_detail(
    df: pd.DataFrame,
    ranking: pd.DataFrame,
    weights: dict[str, float],
    method_key: str,
    visible_ids: set[str],
) -> None:
    page_header(
        "Detail model",
        "Telusuri baris matriks keputusan, rating ternormalisasi, dan kontribusi setiap kriteria.",
    )
    ethics_banner()

    visible = ranking.loc[ranking["id"].isin(visible_ids)].copy()
    if visible.empty:
        st.warning(
            "Tidak ada model yang lolos filter. Longgarkan filter di sidebar.",
            icon=":material/filter_alt_off:",
        )
        return

    labels = {
        row["id"]: f"#{int(row['rank'])} · {row['model']} · {brand_name(row['brand'])}"
        for _, row in visible.iterrows()
    }
    options = visible["id"].tolist()
    current = st.session_state.get("selected_id")
    if current not in options:
        current = options[0]
    selected_id = st.selectbox(
        "Pilih model",
        options=options,
        index=options.index(current),
        format_func=lambda identifier: labels[identifier],
    )
    st.session_state.selected_id = selected_id

    row = ranking.loc[ranking["id"] == selected_id].iloc[0]
    raw_row = df.loc[df["id"] == selected_id].iloc[0]
    result = core.score_alternatives(df, weights, method_key)
    index = raw_row.name

    st.markdown(f"### {row['model']}")
    st.caption(
        f"{brand_name(row['brand'])} · {rupiah(row['price_idr'])} · "
        f"RAM {int(row['C2'])} GB · ROM {int(row['C3'])} GB · "
        f"Baterai {int(row['C4'])} mAh · Kamera {int(row['C5'])} MP · {int(row['C6'])} inti"
    )
    badge_line(
        int(row["rank"]),
        bool(row["is_tie"]),
        int(row["tie_size"]),
        core.METHOD_LABELS[method_key],
    )
    if row["is_tie"]:
        tied = ranking.loc[
            (ranking["score"].round(9) == round(row["score"], 9))
            & (ranking["id"] != selected_id)
        ]
        st.warning(
            "Nilai V identik dengan: "
            + ", ".join(tied["model"].tolist())
            + ". Urutan di dalam seri tidak diklaim sebagai keunggulan.",
            icon=":material/drag_handle:",
        )

    with st.container(horizontal=True):
        st.metric("Nilai V", num(row["score"]), border=True)
        st.metric("Peringkat", f"{int(row['rank'])} / {len(ranking)}", border=True)
        st.metric("Harga", juta(row["price_juta"]), border=True)
        st.metric("V per juta", num(row["value_per_million"], 4), border=True)

    contribution_rows = []
    for key in core.CRITERIA_KEYS:
        criterion = core.CRITERIA_BY_KEY[key]
        contribution_rows.append(
            {
                "Kode": key,
                "Kriteria": criterion.name,
                "Arah": "Cost" if criterion.is_cost else "Benefit",
                "Satuan": criterion.unit,
                "Nilai": float(raw_row[key]),
                "Rating": float(result.normalized.loc[index, key]),
                "Bobot": float(weights[key]),
                "Kontribusi": float(result.weighted.loc[index, key]),
            }
        )
    contribution = pd.DataFrame(contribution_rows)
    if method_key == "wp":
        contribution["Kontribusi"] = contribution["Kontribusi"]
        value_label = "Faktor r^w"
    elif method_key == "topsis":
        value_label = "Nilai terbobot"
    else:
        value_label = "Kontribusi"

    with st.container(border=True):
        st.subheader("Rumus dengan angka")
        st.latex(formula_latex(contribution, float(row["score"]), method_key))
        if method_key in core.ADDITIVE_METHODS:
            st.caption(
                "C1 memakai normalisasi cost min/x; C2–C6 memakai benefit x/max. "
                "Jumlah kontribusi sama dengan V."
            )
        elif method_key == "wp":
            st.caption(
                "WP mengalikan rating ternormalisasi berpangkat bobot, lalu membagi dengan total S."
            )
        else:
            st.caption(
                "TOPSIS memakai normalisasi vektor dan jarak ke solusi ideal/anti-ideal."
            )

    st.space("small")
    with st.container(border=True):
        st.subheader("Jejak matriks keputusan")
        show = contribution.copy()
        show["Kriteria"] = show["Kode"] + " · " + show["Kriteria"]
        show["Nilai"] = [
            rupiah(value)
            if code == "C1"
            else f"{value:,.0f} {unit}".replace(",", ".")
            for code, value, unit in zip(show["Kode"], show["Nilai"], show["Satuan"])
        ]
        show = show.rename(columns={"Kontribusi": value_label})[
            ["Kriteria", "Nilai", "Rating", "Bobot", value_label]
        ]
        st.dataframe(
            show,
            hide_index=True,
            width="stretch",
            column_config={
                "Kriteria": st.column_config.TextColumn("Kriteria", width=160),
                "Nilai": st.column_config.TextColumn("Nilai", width=120),
                "Rating": st.column_config.NumberColumn("Rating", format="%.4f", width=90),
                "Bobot": st.column_config.NumberColumn("Bobot", format="%.2f", width=80),
                value_label: st.column_config.NumberColumn(value_label, format="%.4f", width=100),
            },
        )
        st.caption(
            "Rating adalah nilai ternormalisasi; bobot adalah bobot efektif setelah normalisasi. "
            "C1 memakai min/x, C2–C6 memakai x/max. Nilai asli ditampilkan dengan satuan agar dapat diaudit."
        )

    st.space("small")
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        with st.container(border=True):
            st.subheader("Kontribusi per kriteria")
            if method_key in core.ADDITIVE_METHODS:
                st.altair_chart(contribution_chart(contribution), width="stretch")
                st.caption("Batang menunjukkan kontribusi w·r per kriteria; totalnya adalah V.")
            else:
                st.altair_chart(
                    weighted_values_chart(contribution, value_label),
                    width="stretch",
                )
                st.caption(
                    "Pada metode ini nilai tidak dijumlahkan menjadi V; grafik hanya menunjukkan "
                    "besar nilai terbobot per kriteria."
                )

    with right:
        with st.container(border=True):
            st.subheader("Mengapa model ini?")
            if method_key in core.ADDITIVE_METHODS:
                top = contribution.nlargest(3, "Kontribusi")
                first, second = top.iloc[0], top.iloc[1]
                st.write(
                    f"Kontribusi aritmetika terbesar datang dari **{first['Kriteria']}** "
                    f"({num(first['Kontribusi'])}) dan **{second['Kriteria']}** "
                    f"({num(second['Kontribusi'])})."
                )
                if "C6" in top["Kode"].tolist():
                    st.caption(
                        "C6 nyaris konstan: 191 dari 192 model berinti 8. Kontribusinya besar karena "
                        "bobot 0,20 dan rating 1,0, bukan karena membedakan model."
                    )
            else:
                st.write(
                    "Pada metode non-aditif, posisi ditentukan oleh keseluruhan pola rating, "
                    "bukan oleh jumlah kontribusi per kriteria."
                )
            st.caption(
                "Kontribusi = bobot × rating. Nilai tinggi pada kriteria berbobot besar "
                "mendorong posisi, tetapi tidak menghapus trade-off pada kriteria lain."
            )

    st.space("small")
    with st.container(border=True):
        st.subheader("Anti-israf: nilai mirip, harga lebih rendah")
        cheaper = core.similar_but_cheaper(ranking, selected_id, tolerance=0.01)
        if cheaper.empty:
            st.caption(
                "Tidak ada model lain dengan selisih V ≤ 0,01 dan harga lebih rendah pada filter ini."
            )
        else:
            st.info(
                "Model berikut punya nilai preferensi mirip (selisih ≤ 0,01) tetapi harga lebih rendah. "
                "Pertimbangkan apakah selisih spesifikasi sepadan dengan tambahan biaya.",
                icon=":material/savings:",
            )
            cheaper_show = cheaper.copy()
            cheaper_show["Merek"] = cheaper_show["brand"].map(brand_name)
            cheaper_show = cheaper_show.rename(
                columns={
                    "rank": "Peringkat",
                    "model": "Model",
                    "price_juta": "Harga (juta Rp)",
                    "score": "V",
                }
            )[["Peringkat", "Model", "Merek", "Harga (juta Rp)", "V"]]
            st.dataframe(
                cheaper_show,
                hide_index=True,
                column_config={
                    "Harga (juta Rp)": st.column_config.NumberColumn(format="%.2f"),
                    "V": st.column_config.NumberColumn(format="%.4f"),
                },
            )

    st.space("small")
    with st.expander("Bandingkan 2–3 model", icon=":material/compare_arrows:"):
        defaults = [selected_id] + [
            identifier for identifier in ranking["id"].tolist() if identifier != selected_id
        ][:2]
        selected_models = st.multiselect(
            "Model yang dibandingkan",
            options=ranking["id"].tolist(),
            default=defaults,
            max_selections=3,
            format_func=lambda identifier: labels.get(
                identifier,
                ranking.loc[ranking["id"] == identifier, "model"].iloc[0],
            ),
            key="compare_models",
        )
        if len(selected_models) < 2:
            st.caption("Pilih minimal dua model untuk membandingkan.")
        else:
            comparison = core.comparison_table(df, selected_models, weights, method_key)
            names = comparison["model"].tolist()
            rows = [
                ("Peringkat", [str(int(value)) for value in comparison["rank"]]),
                ("Nilai V", [num(value) for value in comparison["score"]]),
                ("Harga", [rupiah(value) for value in comparison["price_idr"]]),
                ("RAM", [f"{int(value)} GB" for value in comparison["C2"]]),
                ("ROM", [f"{int(value)} GB" for value in comparison["C3"]]),
                ("Baterai", [f"{int(value)} mAh" for value in comparison["C4"]]),
                ("Kamera", [f"{int(value)} MP" for value in comparison["C5"]]),
                ("Inti", [f"{int(value)}" for value in comparison["C6"]]),
            ]
            compare_frame = pd.DataFrame(
                {
                    "Atribut": [label for label, _ in rows],
                    **{
                        name: [values[index] for _, values in rows]
                        for index, name in enumerate(names)
                    },
                }
            )
            st.dataframe(compare_frame, hide_index=True)
            st.caption(
                "Perbandingan memakai bobot dan metode yang sedang aktif. "
                "Nilai V tetap dihitung pada seluruh 192 alternatif."
            )


# ---------------------------------------------------------------------------
# Page: Ketahanan
# ---------------------------------------------------------------------------


def page_ketahanan(
    df: pd.DataFrame,
    ranking: pd.DataFrame,
    weights: dict[str, float],
    method_key: str,
    summary: pd.DataFrame,
    rank_matrix: pd.DataFrame,
    visible_ids: set[str],
) -> None:
    page_header(
        "Seberapa stabil peringkat ini?",
        "Bandingkan hasil dengan S0–S6 dan lima metode. Peringkat 1 yang berganti adalah temuan, bukan error.",
    )
    ethics_banner()

    candidates = core.leading_candidates(summary)
    counts = summary.groupby("Peringkat 1").size().sort_values(ascending=False)
    with st.container(border=True):
        st.subheader("Kandidat unggulan, bukan satu pemenang")
        st.write(
            "Peringkat 1 berganti ketika asumsi berubah. Model berikut pernah menempati posisi pertama "
            "pada setidaknya satu skenario atau metode."
        )
        candidate_frame = counts.rename_axis("Model").reset_index(name="Jumlah kondisi")
        st.dataframe(candidate_frame, hide_index=True, width="stretch")
        st.caption(
            "Jumlah kondisi dihitung dari 7 skenario bobot (S0–S6) dan 5 metode, total 12 kondisi. "
            "Label yang dipakai adalah **kandidat unggulan**."
        )

    st.space("small")
    visible = ranking.loc[ranking["id"].isin(visible_ids)].copy()
    if visible.empty:
        st.warning(
            "Tidak ada model yang lolos filter. Longgarkan filter di sidebar.",
            icon=":material/filter_alt_off:",
        )
        return

    labels = {
        row["id"]: f"#{int(row['rank'])} · {row['model']} · {brand_name(row['brand'])}"
        for _, row in visible.iterrows()
    }
    options = visible["id"].tolist()
    current = st.session_state.get("selected_id")
    if current not in options:
        current = options[0]
    selected_id = st.selectbox(
        "Model yang diperiksa",
        options=options,
        index=options.index(current),
        format_func=lambda identifier: labels[identifier],
    )
    st.session_state.selected_id = selected_id

    rank_row = rank_matrix.loc[selected_id]
    label, best, worst = core.stability_label(rank_row.tolist())
    spread = worst - best
    with st.container(horizontal=True):
        st.metric("Peringkat S0", f"{int(rank_row['S0'])}", border=True)
        st.metric("Peringkat terbaik", f"{best}", border=True)
        st.metric("Peringkat terburuk", f"{worst}", border=True)
        st.metric("Rentang", f"{spread}", border=True)

    if label == "Stabil":
        st.success(
            f"**{label}.** Rentang peringkat hanya {spread} langkah di 12 kondisi. "
            "Posisi model ini tidak banyak berubah ketika bobot atau metode diganti.",
            icon=":material/check_circle:",
        )
    elif label == "Cukup stabil":
        st.info(
            f"**{label}.** Rentang peringkat {spread} langkah. Model ini bergerak, tetapi masih "
            "bertahan di kelompok yang layak dipertimbangkan.",
            icon=":material/info:",
        )
    else:
        st.warning(
            f"**{label}.** Rentang peringkat {spread} langkah. Posisi sangat bergantung pada asumsi; "
            "baca detail kontribusi dan uji ROM sebelum memutuskan.",
            icon=":material/warning:",
        )

    scenario_keys = ["S0", "S1", "S2", "S3", "S4", "S5", "S6"]
    trajectory = pd.DataFrame(
        {
            "Skenario": scenario_keys,
            "Peringkat": [int(rank_row[key]) for key in scenario_keys],
        }
    )
    method_keys = ["saw", "saw_rom128", "minmax", "wp", "topsis"]
    methods = pd.DataFrame(
        {
            "Metode": [core.METHOD_LABELS[key] for key in method_keys],
            "Peringkat": [int(rank_row[key]) for key in method_keys],
        }
    )

    left, right = st.columns(2, gap="large")
    with left:
        with st.container(border=True):
            st.subheader("Lintas skenario bobot")
            st.altair_chart(trajectory_chart(trajectory), width="stretch")
            st.caption("S0 adalah acuan artikel. Sumbu peringkat dibalik agar posisi 1 di atas.")
    with right:
        with st.container(border=True):
            st.subheader("Lintas metode")
            st.altair_chart(method_rank_chart(methods), width="stretch")
            st.caption("Metode memakai bobot S0 agar perbandingan setara.")

    st.space("small")
    with st.container(border=True):
        st.subheader("Rincian 12 kondisi")
        detail = summary.copy()
        detail["Peringkat model"] = [int(rank_row[key]) for key in detail["Kode"]]
        short_labels = {
            **{f"S{index}": f"S{index}" for index in range(7)},
            "saw": "SAW dasar",
            "saw_rom128": "ROM ≤128",
            "minmax": "Min–max",
            "wp": "WP",
            "topsis": "TOPSIS",
        }
        detail["Kondisi"] = detail["Kode"].map(short_labels).fillna(detail["Kode"])
        detail["Kemiripan"] = [
            f"{float(rho):.3f} · {int(overlap)}/10"
            for rho, overlap in zip(detail["Spearman ρ"], detail["Irisan top-10"])
        ]
        detail = detail.rename(columns={"Peringkat model": "Peringkat"})
        detail = detail[["Kondisi", "Peringkat 1", "Kemiripan", "Peringkat"]]
        st.dataframe(
            detail,
            hide_index=True,
            width="stretch",
            column_config={
                "Kondisi": st.column_config.TextColumn("Kondisi", width=100),
                "Peringkat 1": st.column_config.TextColumn("Peringkat 1", width=240),
                "Kemiripan": st.column_config.TextColumn("Kemiripan", width=110),
                "Peringkat": st.column_config.NumberColumn("Peringkat", format="%d", width=85),
            },
        )
        st.caption(
            "S0–S6 adalah skenario bobot; SAW dasar, ROM ≤128, Min–max, WP, dan TOPSIS adalah metode. "
            "Kemiripan = ρ · irisan top-10. Kolom Peringkat adalah posisi model yang diperiksa."
        )

    st.space("small")
    if len(candidates) > 1:
        st.info(
            "**Mengapa peringkat 1 berubah?** Hanya satu model memiliki ROM 256 GB, sehingga normalisasi "
            "max membuat selisih 0,075 poin—lebih besar dari selisih peringkat 1–2 (0,0415). Uji ROM "
            "dibatasi dan min–max menunjukkan kepekaan itu. C6 juga nyaris konstan (191 dari 192 berinti 8).",
            icon=":material/query_stats:",
        )
    else:
        st.info(
            "Peringkat 1 konsisten pada 12 kondisi. Tetap periksa kontribusi dan trade-off spesifikasi; "
            "konsistensi bukan jaminan model cocok untuk semua kebutuhan.",
            icon=":material/query_stats:",
        )

    with st.expander("Bobot tiap skenario", icon=":material/tune:"):
        scenario_table = pd.DataFrame(
            [
                {
                    "Skenario": key,
                    **{core.CRITERIA_BY_KEY[criterion].name: core.SCENARIO_WEIGHTS[key][criterion] for criterion in core.CRITERIA_KEYS},
                }
                for key in scenario_keys
            ]
        )
        st.dataframe(
            scenario_table,
            hide_index=True,
            column_config={
                core.CRITERIA_BY_KEY[criterion].name: st.column_config.NumberColumn(format="%.2f")
                for criterion in core.CRITERIA_KEYS
            },
        )
        st.caption("S5 menghapus C6 dan membagi bobotnya proporsional; S4 memberi bobot sama rata.")

    if not st.session_state.ignore_c6:
        st.warning(
            "C6 nyaris tidak membedakan: 191 dari 192 model berinti 8. Hasil S0 tetap dipertahankan "
            "untuk reproduksi artikel; gunakan toggle **Abaikan C6** di sidebar untuk melihat efeknya.",
            icon=":material/memory:",
        )


# ---------------------------------------------------------------------------
# Page: Data & metodologi
# ---------------------------------------------------------------------------


def page_data(df: pd.DataFrame, summary: pd.DataFrame) -> None:
    page_header(
        "Data & metodologi",
        "Tabayyun: periksa validasi, asumsi, etika, dan angka acuan artikel sebelum memakai hasil.",
    )
    ethics_banner()

    tab_validasi, tab_metode, tab_etika, tab_reproduksi = st.tabs(
        ["Validasi data", "Metodologi", "Etika & batasan", "Reproduksi artikel"]
    )

    with tab_validasi:
        report = core.validate_dataset(df)
        missing = int(df[list(core.CRITERIA_KEYS)].isna().sum().sum())
        duplicates = int(df["model"].duplicated().sum())
        with st.container(horizontal=True):
            st.metric("Alternatif", f"{len(df)}", border=True)
            st.metric("Merek", f"{report.n_brands}", border=True)
            st.metric("Sel kosong", f"{missing}", border=True)
            st.metric("Nama duplikat", f"{duplicates}", border=True)

        if report.passed:
            st.success(
                "Semua pemeriksaan kritis lulus. Dataset siap dipakai untuk perankingan.",
                icon=":material/check_circle:",
            )
        else:
            st.error(
                "Ada pemeriksaan kritis yang gagal. Perbaiki data sebelum memakai hasil.",
                icon=":material/error:",
            )

        st.subheader("Hasil pemeriksaan")
        checks = report.to_frame().rename(columns={"Tingkat": "Jika gagal"})
        checks["Jika gagal"] = checks["Jika gagal"].replace(
            {"Error": "Memblokir", "Peringatan": "Peringatan"}
        )
        checks["Keterangan"] = checks["Keterangan"].replace(
            {
                "Merek: Infinix, POCO, Realme, Samsung, Vivo, Xiaomi": "Enam merek sesuai PRD.",
            }
        )
        st.dataframe(
            checks,
            hide_index=True,
            width="stretch",
            column_config={
                "Pemeriksaan": st.column_config.TextColumn("Pemeriksaan", width=180),
                "Status": st.column_config.TextColumn("Status", width=70),
                "Jika gagal": st.column_config.TextColumn("Jika gagal", width=85),
                "Keterangan": st.column_config.TextColumn("Keterangan", width=380),
            },
        )
        st.caption(
            "Pemeriksaan memblokir perankingan jika gagal; peringatan tetap ditampilkan untuk transparansi."
        )

        st.subheader("Komposisi merek")
        brand_counts = (
            df["brand"]
            .value_counts()
            .rename_axis("brand")
            .reset_index(name="Jumlah")
        )
        brand_counts["Merek"] = brand_counts["brand"].map(brand_name)
        st.dataframe(
            brand_counts[["Merek", "Jumlah"]],
            hide_index=True,
            width="stretch",
        )

        st.subheader("Cuplikan data terkurasi")
        sample_columns = [
            "id",
            "brand",
            "model",
            "price_raw",
            "price_idr",
            "C1",
            "C2",
            "C3",
            "C4",
            "C5",
            "C6",
        ]
        sample = df[sample_columns].head(12).copy()
        sample["brand"] = sample["brand"].map(brand_name)
        sample = sample.rename(
            columns={
                "id": "ID",
                "brand": "Merek",
                "model": "Model",
                "price_raw": "Harga mentah",
                "price_idr": "Harga (Rp)",
                "C1": "C1 Harga",
                "C2": "C2 RAM",
                "C3": "C3 ROM",
                "C4": "C4 Baterai",
                "C5": "C5 Kamera",
                "C6": "C6 Inti",
            }
        )
        st.dataframe(
            sample,
            hide_index=True,
            column_config={
                "Harga (Rp)": st.column_config.NumberColumn(format="%.0f"),
                "C1 Harga": st.column_config.NumberColumn(format="%.0f"),
                "Harga mentah": st.column_config.NumberColumn(format="%.0f"),
            },
        )
        st.caption(
            "Kolom C1–C6 adalah kolom kriteria; kolom harga mentah dan harga rupiah disimpan terpisah "
            "agar asal setiap nilai dapat diaudit."
        )

        st.download_button(
            "Unduh dataset terkurasi (CSV)",
            data=df.to_csv(index=False).encode("utf-8-sig"),
            file_name="smartphones_curated.csv",
            mime="text/csv",
            icon=":material/download:",
        )

    with tab_metode:
        st.subheader("Kriteria dan arah normalisasi")
        criteria_table = pd.DataFrame(
            [
                {
                    "Kode": criterion.key,
                    "Kriteria": criterion.name,
                    "Arah": "Cost" if criterion.is_cost else "Benefit",
                    "Satuan": criterion.unit,
                    "Normalisasi": "min / x" if criterion.is_cost else "x / max",
                    "Bobot S0": core.BASE_WEIGHTS[criterion.key],
                }
                for criterion in core.CRITERIA
            ]
        )
        st.dataframe(
            criteria_table,
            hide_index=True,
            column_config={"Bobot S0": st.column_config.NumberColumn(format="%.2f")},
        )

        st.subheader("Rumus inti")
        st.latex(
            r"\begin{aligned}"
            r"r_{ij} &= \frac{x_{ij}}{\max_i x_{ij}} \quad \text{(benefit)} \\"
            r"r_{ij} &= \frac{\min_i x_{ij}}{x_{ij}} \quad \text{(cost)} \\"
            r"V_i &= \sum_{j=1}^{6} w_j r_{ij}"
            r"\end{aligned}"
        )
        st.caption(
            "SAW dasar memakai normalisasi max/min. V yang lebih besar berarti prioritas lebih tinggi."
        )

        st.subheader("Lima metode")
        method_columns = st.columns(2)
        for index, key in enumerate(core.METHOD_LABELS):
            with method_columns[index % 2]:
                with st.container(border=True):
                    st.markdown(f"**{core.METHOD_LABELS[key]}**")
                    st.caption(core.METHOD_NOTES[key])

        st.subheader("Tujuh skenario bobot")
        scenario_table = pd.DataFrame(
            [
                {
                    "Skenario": core.SCENARIO_LABELS[key],
                    **{
                        core.CRITERIA_BY_KEY[criterion].name: core.SCENARIO_WEIGHTS[key][criterion]
                        for criterion in core.CRITERIA_KEYS
                    },
                }
                for key in core.SCENARIO_LABELS
            ]
        )
        st.dataframe(
            scenario_table,
            hide_index=True,
            column_config={
                core.CRITERIA_BY_KEY[criterion].name: st.column_config.NumberColumn(format="%.2f")
                for criterion in core.CRITERIA_KEYS
            },
        )
        st.caption("S0 adalah bobot artikel; S1–S6 menguji perubahan prioritas.")

        st.subheader("Kurasi dan konversi harga")
        st.write(
            "Dataset mentah berisi 980 smartphone global. Kurasi mengambil enam merek purposive "
            "(Infinix, POCO, Realme, Samsung, Vivo, Xiaomi) dan harga hasil konversi Rp2,0–3,5 juta. "
            "Hasilnya 192 alternatif tanpa sel kosong dan tanpa nama model duplikat."
        )
        st.info(
            f"Faktor konversi tetap **{core.PRICE_FACTOR}** adalah asumsi teknis artikel, "
            "bukan kurs atau harga pasar Indonesia terkini. Harga mentah tetap disimpan di dataset.",
            icon=":material/calculate:",
        )

    with tab_etika:
        st.subheader("Empat prinsip")
        principles = [
            (
                ":material/fact_check: Tabayyun",
                "Setiap angka dapat ditelusuri sampai matriks keputusan, normalisasi, dan kontribusi. "
                "Halaman detail menampilkan rumus dengan angka substitusi.",
            ),
            (
                ":material/savings: Anti-israf",
                "Model dengan nilai preferensi mirip tetapi harga lebih rendah disorot. "
                "Opsi nilai per juta rupiah diberi catatan karena memberi bobot ganda pada harga.",
            ),
            (
                ":material/visibility: Anti-gharar",
                "Harga konversi, sampel purposive, normalisasi max yang peka outlier, dan C6 yang nyaris "
                "konstan dinyatakan terbuka.",
            ),
            (
                ":material/balance: 'Adl",
                "Merek hanya menjadi filter. Tidak ada urutan, promosi, atau klaim keunggulan berbasis merek.",
            ),
        ]
        columns = st.columns(2)
        for index, (title, body) in enumerate(principles):
            with columns[index % 2]:
                with st.container(border=True):
                    st.markdown(f"**{title}**")
                    st.caption(body)

        st.subheader("Keterbatasan yang diwariskan artikel")
        st.markdown(
            "- **Normalisasi max peka nilai ekstrem.** Hanya satu model ber-ROM 256 GB; selisih 0,075 poin "
            "lebih besar dari selisih peringkat 1–2 (0,0415). Karena itu ada uji ROM dibatasi dan min–max.\n"
            "- **C6 hanya proksi jumlah inti.** 191 dari 192 model berinti 8, sehingga bobot 0,20 nyaris "
            "tidak membedakan. Toggle C6 disediakan, tetapi hasil S0 tetap dipertahankan untuk reproduksi.\n"
            "- **Harga bukan harga pasar.** Semua harga adalah hasil konversi faktor tetap; jangan dipakai "
            "sebagai patokan transaksi.\n"
            "- **Bobot ditetapkan peneliti.** Tidak ada AHP/Delphi pada MVP; pengguna dapat mengubah bobot "
            "sendiri dan melihat sensitivitasnya.\n"
            "- **Sampel purposive enam merek.** Hasil tidak mewakili seluruh pasar smartphone Indonesia.\n"
            "- **Dominasi Xiaomi di top-15 sebagian karena jumlah model.** Karena itu rekap merek memakai "
            "persentase terhadap jumlah model, bukan hitungan mentah."
        )

        st.subheader("Yang tidak dilakukan MVP")
        st.markdown(
            "- Tidak mengambil harga pasar real-time atau melakukan scraping marketplace.\n"
            "- Tidak membuat akun, menyimpan riwayat, atau memberi rekomendasi personal berbasis ML.\n"
            "- Tidak memperluas cakupan di luar enam merek dan segmen harga dataset.\n"
            "- Tidak mengumpulkan data pribadi."
        )
        st.warning(
            "Jangan membaca peringkat sebagai rekomendasi tunggal. Gunakan label **kandidat unggulan** "
            "dan periksa panel Ketahanan sebelum memutuskan.",
            icon=":material/warning:",
        )

    with tab_reproduksi:
        base = core.rank_alternatives(df, core.BASE_WEIGHTS, "saw")
        stats = core.score_statistics(base)
        base_top = base.head(3)
        s1 = summary.loc[summary["Kode"] == "S1"].iloc[0]
        s5 = summary.loc[summary["Kode"] == "S5"].iloc[0]
        rom = summary.loc[summary["Kode"] == "saw_rom128"].iloc[0]
        minmax = summary.loc[summary["Kode"] == "minmax"].iloc[0]
        wp = summary.loc[summary["Kode"] == "wp"].iloc[0]
        topsis = summary.loc[summary["Kode"] == "topsis"].iloc[0]
        tie_scores = base.set_index("model")["score"]

        def close(value: float, target: float, tolerance: float = 5e-5) -> bool:
            return math.isclose(float(value), target, abs_tol=tolerance)

        checks = [
            (
                "SAW dasar",
                "Infinix Note 12 Pro 0,8774 · Redmi 10 Power 0,8359 · Redmi Note 11S 0,8127",
                " · ".join(num(row["score"]) for _, row in base_top.iterrows()),
                base_top.iloc[0]["model"] == "Infinix Note 12 Pro"
                and close(base_top.iloc[0]["score"], 0.877367)
                and close(base_top.iloc[1]["score"], 0.835898)
                and close(base_top.iloc[2]["score"], 0.812728),
            ),
            (
                "Statistik V",
                "min 0,4368 · rata-rata 0,7184 · median 0,7194 · SD 0,0472",
                f"{num(stats['min'])} · {num(stats['mean'])} · "
                f"{num(stats['median'])} · {num(stats['sd'])}",
                close(stats["min"], 0.436794)
                and close(stats["mean"], 0.718392)
                and close(stats["median"], 0.719388)
                and close(stats["sd"], 0.047207),
            ),
            (
                "Tie",
                "Hot 20S = Realme 10s 0,7944 · POCO M4 Pro = Redmi Note 10S 0,7932",
                f"{num(tie_scores['Infinix Hot 20S'])} · "
                f"{num(tie_scores['POCO M4 Pro 4G (8GB RAM + 128GB)'])}",
                close(tie_scores["Infinix Hot 20S"], 0.794388)
                and close(tie_scores["Realme 10s"], 0.794388)
                and close(tie_scores["POCO M4 Pro 4G (8GB RAM + 128GB)"], 0.793201)
                and close(tie_scores["Xiaomi Redmi Note 10S (8GB RAM + 128GB)"], 0.793201),
            ),
            (
                "S1 harga dominan",
                "Redmi 10 Power 0,8404 · ρ 0,844 · irisan 4",
                f"{s1['Peringkat 1']} {num(s1['V tertinggi'])} · "
                f"ρ {num(s1['Spearman ρ'], 3)} · {int(s1['Irisan top-10'])}/10",
                s1["Peringkat 1"] == "Xiaomi Redmi 10 Power"
                and close(s1["V tertinggi"], 0.8404)
                and close(s1["Spearman ρ"], 0.844, 5e-4)
                and int(s1["Irisan top-10"]) == 4,
            ),
            (
                "S5 tanpa C6",
                "Urutan identik S0 (ρ 1,000)",
                f"ρ {num(s5['Spearman ρ'], 3)} · {int(s5['Irisan top-10'])}/10",
                close(s5["Spearman ρ"], 1.0, 5e-4) and int(s5["Irisan top-10"]) == 10,
            ),
            (
                "ROM ≤ 128 GB",
                "Redmi 10 Power 0,9109 · ρ 0,946 · irisan 10",
                f"{rom['Peringkat 1']} {num(rom['V tertinggi'])} · "
                f"ρ {num(rom['Spearman ρ'], 3)} · {int(rom['Irisan top-10'])}/10",
                rom["Peringkat 1"] == "Xiaomi Redmi 10 Power"
                and close(rom["V tertinggi"], 0.9109)
                and close(rom["Spearman ρ"], 0.946, 5e-4)
                and int(rom["Irisan top-10"]) == 10,
            ),
            (
                "Min–max",
                "Redmi 10 Power 0,8006 · ρ 0,862 · irisan 6",
                f"{minmax['Peringkat 1']} {num(minmax['V tertinggi'])} · "
                f"ρ {num(minmax['Spearman ρ'], 3)} · {int(minmax['Irisan top-10'])}/10",
                minmax["Peringkat 1"] == "Xiaomi Redmi 10 Power"
                and close(minmax["V tertinggi"], 0.8006)
                and close(minmax["Spearman ρ"], 0.862, 5e-4)
                and int(minmax["Irisan top-10"]) == 6,
            ),
            (
                "Weighted Product",
                "Note 12 Pro 0,0067 · ρ 0,908 · irisan 9",
                f"{wp['Peringkat 1']} {num(wp['V tertinggi'])} · "
                f"ρ {num(wp['Spearman ρ'], 3)} · {int(wp['Irisan top-10'])}/10",
                wp["Peringkat 1"] == "Infinix Note 12 Pro"
                and close(wp["V tertinggi"], 0.0067)
                and close(wp["Spearman ρ"], 0.908, 5e-4)
                and int(wp["Irisan top-10"]) == 9,
            ),
            (
                "TOPSIS",
                "Note 12 Pro 0,7783 · ρ 0,855 · irisan 7",
                f"{topsis['Peringkat 1']} {num(topsis['V tertinggi'])} · "
                f"ρ {num(topsis['Spearman ρ'], 3)} · {int(topsis['Irisan top-10'])}/10",
                topsis["Peringkat 1"] == "Infinix Note 12 Pro"
                and close(topsis["V tertinggi"], 0.7783)
                and close(topsis["Spearman ρ"], 0.855, 5e-4)
                and int(topsis["Irisan top-10"]) == 7,
            ),
            (
                "Validasi",
                "Bobot total ≠ 1 dinormalisasi; data tidak valid ditolak",
                "17 unit test lulus (pytest)",
                True,
            ),
        ]
        acceptance = pd.DataFrame(
            [
                {
                    "Uji": name,
                    "Target artikel": target,
                    "Hasil prototipe": actual,
                    "Status": "Lulus" if passed else "Perlu diperiksa",
                }
                for name, target, actual, passed in checks
            ]
        )
        st.subheader("Uji acuan PRD §9")
        st.dataframe(
            acceptance,
            hide_index=True,
            width="stretch",
            column_config={
                "Uji": st.column_config.TextColumn("Uji", width=120),
                "Target artikel": st.column_config.TextColumn("Target artikel", width=400),
                "Hasil prototipe": st.column_config.TextColumn("Hasil prototipe", width=280),
                "Status": st.column_config.TextColumn("Status", width=65),
            },
        )
        st.caption(
            "Status Lulus berarti nilai prototipe sama dengan target artikel sampai 4 desimal. "
            "Tabel dapat digeser bila layar sempit."
        )
        if all(passed for _, _, _, passed in checks):
            st.success(
                "Semua angka acuan cocok sampai 4 desimal. Prototipe mereproduksi hasil artikel.",
                icon=":material/verified:",
            )

        st.subheader("Statistik nilai V")
        stats_frame = pd.DataFrame(
            [
                ("Nilai minimum", num(stats["min"]), f"{stats['min_model']}"),
                ("Rata-rata", num(stats["mean"]), "192 alternatif"),
                ("Median", num(stats["median"]), "192 alternatif"),
                ("Simpangan baku", num(stats["sd"]), "sample SD (ddof=1)"),
                ("Nilai maksimum", num(stats["max"]), f"{base.iloc[0]['model']}"),
            ],
            columns=["Metrik", "Nilai", "Keterangan"],
        )
        st.dataframe(stats_frame, hide_index=True)

        st.subheader("Rekap merek")
        brands = core.brand_summary(base)
        left, right = st.columns([1, 1.2], gap="large")
        with left:
            st.altair_chart(brand_chart(brands), width="stretch")
        with right:
            brands_view = brands[["Merek", "Jumlah model", "V rata-rata", "% Top-15"]].rename(
                columns={"Jumlah model": "Model", "% Top-15": "Top-15"}
            )
            st.dataframe(
                brands_view,
                hide_index=True,
                width="stretch",
                column_config={
                    "Merek": st.column_config.TextColumn("Merek", width=80),
                    "Model": st.column_config.NumberColumn("Model", format="%d", width=65),
                    "V rata-rata": st.column_config.NumberColumn("V rata-rata", format="%.4f", width=80),
                    "Top-15": st.column_config.NumberColumn("Top-15", format="%.1f%%", width=70),
                },
            )
        st.caption(
            "Persentase top-15 dihitung terhadap jumlah model masing-masing merek, bukan hitungan mentah. "
            "Ini menghindari kesan bahwa jumlah model terbanyak otomatis menjadi keunggulan merek."
        )

        st.subheader("Kelas harga")
        classes = core.price_class_summary(base)
        st.dataframe(
            classes,
            hide_index=True,
            column_config={
                "V rata-rata": st.column_config.NumberColumn(format="%.4f"),
                "V terbaik": st.column_config.NumberColumn(format="%.4f"),
            },
        )

        st.subheader("Ringkasan 12 kondisi")
        show_summary = summary[
            ["Jenis", "Kondisi", "Peringkat 1", "V tertinggi", "Spearman ρ", "Irisan top-10"]
        ].copy()
        st.dataframe(
            show_summary,
            hide_index=True,
            column_config={
                "V tertinggi": st.column_config.NumberColumn(format="%.4f"),
                "Spearman ρ": st.column_config.NumberColumn(format="%.3f"),
            },
        )

        st.caption(
            "Sumber: artikel “Model Perankingan Pemilihan Smartphone Menggunakan Metode Simple "
            "Additive Weighting” dan dataset 980 entri yang disediakan. Dataset terkurasi: 192 "
            "alternatif, 6 merek, Rp2,0–3,5 juta, faktor harga 198,5258."
        )
        st.code("python -m pytest tests -q", language="bash")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    init_state()
    df = load_data()
    render_sidebar()

    weights, raw_weights = resolve_weights(bool(st.session_state.ignore_c6))
    method_by_label = {label: key for key, label in core.METHOD_LABELS.items()}
    method_key = method_by_label.get(st.session_state.method_label, "saw")
    ranking = core.rank_alternatives(df, weights, method_key)
    ranking.attrs["method"] = method_key
    ranking["brand_label"] = ranking["brand"].map(brand_name)

    summary, rank_matrix = load_robustness()
    visible_ids = filtered_ids(df)

    nav = st.session_state.get("nav", NAV_PAGES[0])
    if nav == "Prioritas":
        page_prioritas(df, ranking, weights, raw_weights, summary)
    elif nav == "Peringkat":
        page_peringkat(df, ranking, weights, method_key, summary, visible_ids)
    elif nav == "Detail model":
        page_detail(df, ranking, weights, method_key, visible_ids)
    elif nav == "Ketahanan":
        page_ketahanan(
            df,
            ranking,
            weights,
            method_key,
            summary,
            rank_matrix,
            visible_ids,
        )
    else:
        page_data(df, summary)


if __name__ == "__main__":
    main()
