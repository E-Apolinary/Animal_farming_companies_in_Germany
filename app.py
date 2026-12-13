import streamlit as st
import pandas as pd
import pgeocode
import pydeck as pdk
from pathlib import Path

st.set_page_config(
    page_title="Animal Farming companies Germany",
    page_icon="🐄",
    layout="wide"
)

DATA_DIR = Path(__file__).parent / "data" / "processed"
PLZ_KEYS = ["plz", "postleitzahl", "postcode", "postal", "zip"]
CITY_KEYS = ["city", "stadt", "ort", "town", "municipality"]
TEXT_KEYS = PLZ_KEYS + ["phone", "telefon"]
CATEGORY_KEYS = [
    "category", "sector", "segment", "industry",
    "state", "region", "classification", "status", "source"
]

# Color palette for sectors (RGBA for pydeck + Hex for legend)
SECTOR_PALETTE = [
    ([220, 38, 38, 190], "#dc2626"),   # Red
    ([37, 99, 235, 190], "#2563eb"),   # Blue
    ([22, 163, 74, 190], "#16a34a"),   # Green
    ([217, 119, 6, 190], "#d97706"),   # Amber
    ([147, 51, 234, 190], "#9333ea"),  # Purple
    ([13, 148, 136, 190], "#0d9488"),  # Teal
    ([219, 39, 119, 190], "#db2777"),  # Pink
    ([79, 70, 229, 190], "#4f46e5"),   # Indigo
    ([101, 163, 13, 190], "#65a30d"),  # Lime
    ([234, 88, 12, 190], "#ea580c"),   # Orange
]
MULTI_SECTOR_COLOR = ([71, 85, 105, 190], "#475569")  # Slate for mixed/multiple sectors


@st.cache_data(ttl=300)
def load_data(path: Path) -> pd.DataFrame:
    columns = pd.read_csv(path, nrows=0).columns
    dtypes = {c: str for c in columns if any(k in c.lower() for k in TEXT_KEYS)}
    return pd.read_csv(path, dtype=dtypes)


@st.cache_resource
def get_geo_data() -> pd.DataFrame:
    geo = pgeocode.Nominatim("de")
    df_geo = geo._data[["postal_code", "place_name", "latitude", "longitude"]].dropna()
    df_geo["city_key"] = (
        df_geo["place_name"]
        .str.lower()
        .str.split(",")
        .str[0]
        .str.strip()
    )
    return df_geo


@st.cache_data
def locate_by_plz(plz_codes: tuple) -> pd.DataFrame:
    geo_df = get_geo_data()
    lookup = geo_df.drop_duplicates("postal_code").set_index("postal_code")
    matched = lookup.reindex(list(plz_codes))
    return matched[["latitude", "longitude"]].reset_index(drop=True)


@st.cache_data
def locate_by_city(cities: tuple) -> pd.DataFrame:
    geo_df = get_geo_data()
    lookup = geo_df.groupby("city_key")[["latitude", "longitude"]].mean()
    keys = [c.lower().strip() for c in cities]
    matched = lookup.reindex(keys)
    return matched[["latitude", "longitude"]].reset_index(drop=True)


def split_values(series: pd.Series) -> pd.Series:
    return (
        series.dropna()
        .astype(str)
        .str.split(r"\s*[,;|]\s*")
        .explode()
        .str.strip()
        .loc[lambda s: s != ""]
    )


st.title("🐄 🐖 🐓 Animal Farming companies Germany")
st.caption("Agricultural Industry Intelligence Platform")

# Load resolved companies dataset
selected_file = DATA_DIR / "resolved_companies.csv"

if not selected_file.exists():
    st.error(f"Dataset not found: {selected_file}")
    st.stop()

# Sidebar
st.sidebar.header("Dashboard Filters")
st.sidebar.subheader("Animal Farming Companies")

df = load_data(selected_file)

# Search
search = st.sidebar.text_input("Search companies").strip()
filtered = df.copy()
if search:
    mask = filtered.astype(str).apply(
        lambda col: col.str.contains(search, case=False, regex=False, na=False)
    ).any(axis=1)
    filtered = filtered[mask]

# Category filters (supports single and comma/pipe/semicolon-separated values)
category_columns = [
    col for col in df.columns
    if any(key in col.lower() for key in CATEGORY_KEYS)
]

for col in category_columns:
    options = sorted(split_values(df[col]).unique())
    if 1 < len(options) <= 100:
        selected = st.sidebar.multiselect(col, options)
        if selected:
            selected_set = set(selected)
            row_matches = filtered[col].fillna("").astype(str).apply(
                lambda val: bool(
                    selected_set.intersection(
                        item.strip() for item in pd.Series([val]).str.split(r"\s*[,;|]\s*").iloc[0]
                    )
                )
            )
            filtered = filtered[row_matches]

# Key performance indicators
col1, col2, col3 = st.columns(3)
col1.metric("Total Companies", f"{len(df):,}")
col2.metric("Filtered Companies", f"{len(filtered):,}")
col3.metric("Duplicate Rows", f"{int(df.duplicated().sum()):,}")

if filtered.empty:
    st.warning("No records match these filters.")

# Dashboard navigation
overview, directory, map_tab, quality = st.tabs([
    "Industry Overview", "Company Directory", "Map", "Data Quality"
])

with overview:
    st.subheader("Industry Distribution")
    if not category_columns:
        st.info("No recognized category columns found.")
    elif not filtered.empty:
        chart_column = st.selectbox("Group records by", category_columns)
        counts = (
            split_values(filtered[chart_column])
            .value_counts()
            .head(20)
            .rename_axis(chart_column)
            .reset_index(name="Companies")
        )
        st.bar_chart(counts, x=chart_column, y="Companies", sort="-Companies")

with directory:
    st.subheader("Animal Farming Companies")
    link_cols = {
        col: st.column_config.LinkColumn(col.replace("_", " ").title())
        for col in filtered.columns
        if any(k in col.lower() for k in ["website", "url", "link"])
    }
    st.dataframe(
        filtered,
        width="stretch",
        hide_index=True,
        column_config=link_cols
    )
    st.download_button(
        label="Download Filtered Data",
        data=filtered.to_csv(index=False).encode("utf-8"),
        file_name="animal_farming_companies.csv",
        mime="text/csv"
    )

with map_tab:
    st.subheader("Company Locations")
    plz_col = next(
        (c for c in filtered.columns if any(k in c.lower() for k in PLZ_KEYS)),
        None
    )
    city_col = next(
        (c for c in filtered.columns if any(k in c.lower() for k in CITY_KEYS)),
        None
    )
    name_col = next(
        (c for c in filtered.columns if "name" in c.lower()),
        next(
            (c for c in filtered.columns if "company" in c.lower() and "id" not in c.lower()),
            filtered.columns[0] if not filtered.empty else None
        )
    )
    sector_col = next(
        (c for c in filtered.columns if "sector" in c.lower() or "category" in c.lower()),
        None
    )

    if filtered.empty:
        st.info("No records match the current filters.")
    elif plz_col is not None or city_col is not None:
        map_df = filtered.copy()

        if plz_col is not None:
            keys = (
                map_df[plz_col].astype("string")
                .str.strip()
                .str.replace(r"\.0$", "", regex=True)
                .str.zfill(5)
            )
            coords = locate_by_plz(tuple(keys.fillna("")))
            label = "PLZ area centre"
        else:
            keys = map_df[city_col].fillna("").astype(str).str.strip()
            coords = locate_by_city(tuple(keys))
            label = "city centre"

        map_df["latitude"] = coords["latitude"].values
        map_df["longitude"] = coords["longitude"].values
        mappable = map_df.dropna(subset=["latitude", "longitude"]).copy()

        if mappable.empty:
            st.info("No mappable locations found.")
        else:
            mappable["location_label"] = (
                mappable[city_col].fillna("Unknown") if city_col else keys
            )
            mappable["sector_label"] = (
                mappable[sector_col].fillna("Other").astype(str) if sector_col else "Other"
            )

            # Build sector -> color mapping from individual sector names
            unique_sectors = sorted(split_values(mappable["sector_label"]).unique())
            sector_color_map = {
                sec: SECTOR_PALETTE[i % len(SECTOR_PALETTE)]
                for i, sec in enumerate(unique_sectors)
            }

            def resolve_color(sector_str: str) -> list:
                parts = [p.strip() for p in sector_str.split(",") if p.strip()]
                if len(parts) == 1 and parts[0] in sector_color_map:
                    return sector_color_map[parts[0]][0]
                if len(parts) > 1:
                    return MULTI_SECTOR_COLOR[0]
                return SECTOR_PALETTE[0][0]

            # Group companies at the same coordinates
            grouped = (
                mappable.groupby(["latitude", "longitude", "location_label"], as_index=False)
                .agg(
                    company_count=(name_col, "count"),
                    companies=(name_col, lambda s: "<br/>• ".join(s.astype(str).head(10))),
                    sectors=("sector_label", lambda s: ", ".join(sorted(set(
                        item.strip()
                        for val in s.astype(str)
                        for item in val.split(",")
                        if item.strip()
                    ))))
                )
            )
            grouped["companies"] = "• " + grouped["companies"]
            grouped["color"] = grouped["sectors"].apply(resolve_color)

            # Render color legend above map
            if unique_sectors:
                legend_items = [
                    f"<span style='display:inline-flex;align-items:center;margin-right:16px;margin-bottom:6px;'>"
                    f"<span style='width:12px;height:12px;border-radius:50%;background:{hex_col};display:inline-block;margin-right:6px;'></span>"
                    f"<span style='font-size:13px;'>{sec}</span></span>"
                    for sec, (_, hex_col) in sector_color_map.items()
                ]
                if (grouped["sectors"].str.contains(",")).any():
                    legend_items.append(
                        f"<span style='display:inline-flex;align-items:center;margin-right:16px;margin-bottom:6px;'>"
                        f"<span style='width:12px;height:12px;border-radius:50%;background:{MULTI_SECTOR_COLOR[1]};display:inline-block;margin-right:6px;'></span>"
                        f"<span style='font-size:13px;'>Multiple Sectors</span></span>"
                    )
                st.markdown("".join(legend_items), unsafe_allow_html=True)

            layer = pdk.Layer(
                "ScatterplotLayer",
                data=grouped,
                get_position=["longitude", "latitude"],
                get_fill_color="color",
                get_radius=4500,
                radius_min_pixels=6,
                radius_max_pixels=22,
                pickable=True,
            )

            view_state = pdk.ViewState(
                latitude=51.1657,
                longitude=10.4515,
                zoom=5.2,
                pitch=0,
            )
            st.pydeck_chart(
                pdk.Deck(
                    layers=[layer],
                    initial_view_state=view_state,
                    map_style="light",
                    tooltip={
                        "html": (
                            "<b>{location_label}</b> ({company_count})<br/>"
                            "<i>Sectors: {sectors}</i><br/><br/>"
                            "{companies}"
                        ),
                        "style": {
                            "backgroundColor": "#1e293b",
                            "color": "white",
                            "fontSize": "12px",
                            "padding": "10px",
                            "borderRadius": "6px"
                        }
                    }
                ),
                width="stretch"
            )
            st.caption(
                f"{len(mappable):,} of {len(filtered):,} records mapped ({label}, not exact address)."
            )
    else:
        st.info("This dataset has no postal code or city column.")

with quality:
    st.subheader("Data Quality Report")
    report = pd.DataFrame({
        "Column": df.columns,
        "Data Type": df.dtypes.astype(str).values,
        "Missing Values": df.isna().sum().values,
        "Completeness (%)": (df.notna().mean() * 100).round(2).values
    })
    st.dataframe(report, width="stretch", hide_index=True)

st.divider()
st.caption("Animal Farming Germany | Data Engineering Project")