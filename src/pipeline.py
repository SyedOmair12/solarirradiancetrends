from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd
from pydantic import ValidationError

from src.schemas import CORE_WEATHER_COLS, SCHEMA_MAP, DailySolarWeatherRecord

# Anchor relative to this file (src/pipeline.py -> repo root) so imports/paths work
# even if a notebook or script is launched from a subfolder like Models/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_enabled_regions(config_path: Path) -> dict[str, dict]:
    """Load regions.json and return only regions where enabled is True (default)."""
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    return {
        region_id: cfg
        for region_id, cfg in raw.get("regions", {}).items()
        # Default to True so newly added configs don't silently drop unless disabled.
        if cfg.get("enabled", True)
    }


def resolve_station_id(region_cfg: dict, metric: str) -> str:
    """Resolve the 6-digit BoM station ID for a metric, honoring per-metric overrides."""
    overrides = region_cfg.get("stations", {})
    # Prefer a metric-specific station (e.g., separate rain gauge); otherwise use primary.
    station = overrides.get(metric, region_cfg["station_id"])
    # zfill(6) preserves leading zeros that CSV/numeric parsers often strip.
    return str(station).strip().zfill(6)


def standardize_bom_file(file_path: Path) -> tuple[str, pd.DataFrame]:
    """Read one BoM CSV, normalize Date + station_id, rename columns, and deduplicate."""
    # Force station number to str on read so leading zeros survive before zfill().
    df = pd.read_csv(file_path, dtype={"Bureau of Meteorology station number": str})

    # Coerce invalid calendar dates to NaT instead of crashing, then drop unparseable rows.
    df["Date"] = pd.to_datetime(df[["Year", "Month", "Day"]], errors="coerce")
    df = df.dropna(subset=["Date"]).copy()
    df["station_id"] = (
        df["Bureau of Meteorology station number"].str.strip().str.zfill(6)
    )

    if df.empty:
        raise ValueError(f"No valid dated rows in {file_path.name}")

    # Detect dataset type from Product code and fail loudly on unexpected schemas.
    code = str(df["Product code"].iloc[0]).strip()
    if code not in SCHEMA_MAP:
        raise ValueError(f"Unknown BoM product code: {code} in {file_path.name}")

    metric, val_col, out_col, qual_col = SCHEMA_MAP[code]

    # Only request Quality if the schema expects it AND the CSV actually contains it.
    cols = ["station_id", "Date", val_col] + (
        ["Quality"] if qual_col and "Quality" in df.columns else []
    )
    rename = {val_col: out_col}
    if qual_col and "Quality" in cols:
        rename["Quality"] = qual_col

    out = df[cols].rename(columns=rename)
    # Turn non-numeric markers/blanks into NaN so downstream math stays numeric.
    out[out_col] = pd.to_numeric(out[out_col], errors="coerce")

    # Keep the latest observation if overlapping exports contain duplicate station/date rows.
    out = (
        out.sort_values(["station_id", "Date"])
        .drop_duplicates(["station_id", "Date"], keep="last")
    )
    return metric, out


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute solar kWh, diurnal spread, rain flag, calendar fields, and leakage-safe lags."""
    if df.empty:
        return df.copy()

    # Sort before shifting/rolling so time-series windows follow chronological order.
    featured = df.sort_values(["region_id", "Date"]).copy()
    featured["Date"] = pd.to_datetime(featured["Date"])

    # Domain conversions: 3.6 MJ = 1 kWh; > 0.2 mm is a standard measurable-rain threshold.
    featured["solar_kwh_m2"] = (featured["solar_mj"] / 3.6).round(3)
    featured["temp_range_c"] = (featured["max_temp_c"] - featured["min_temp_c"]).round(2)
    featured["is_rainy_day"] = (featured["rainfall_mm"].fillna(0) > 0.2).astype(int)

    # Calendar attributes for seasonal grouping, filtering, and dashboard charts.
    featured["year"] = featured["Date"].dt.year
    featured["month_num"] = featured["Date"].dt.month
    featured["month_name"] = featured["Date"].dt.strftime("%b")

    # Group by region_id so lag/rolling calculations never bleed across regions.
    g = featured.groupby("region_id", observed=False)
    featured["solar_kwh_m2_lag_1"] = g["solar_kwh_m2"].shift(1)
    # transform() keeps the result aligned to the original row index.
    featured["solar_kwh_m2_roll_7"] = g["solar_kwh_m2"].transform(
        lambda s: s.rolling(7, min_periods=1).mean().round(3)
    )
    return featured


@dataclass
class BomWeatherPipeline:
    """Reusable multi-region BoM ingestion, validation, auditing, and feature runner."""

    config_path: Path = PROJECT_ROOT / "config" / "regions.json"
    raw_dir: Path = PROJECT_ROOT / "RawData"
    clean_dir: Path = PROJECT_ROOT / "CleanData"
    # strict=False quarantines bad rows into audit logs; strict=True aborts on physics errors.
    strict: bool = False

    def load_regions(self) -> dict[str, dict]:
        """Return enabled region configs from regions.json."""
        return load_enabled_regions(self.config_path)

    def _region_raw_dir(self, region_id: str) -> Path:
        """Prefer per-region raw folders (prevents filename collisions); fallback to flat dir."""
        subdir = self.raw_dir / region_id
        return subdir if subdir.is_dir() else self.raw_dir

    def inspect_raw(self, region_id: Optional[str] = None) -> pd.DataFrame:
        """Summarize CSV file counts, shapes, and year spans for quick data-health checks."""
        search_dir = self._region_raw_dir(region_id) if region_id else self.raw_dir
        rows: list[dict] = []
        for file in sorted(search_dir.rglob("*.csv")):
            df = pd.read_csv(file, dtype={"Bureau of Meteorology station number": str})
            rows.append(
                {
                    "file": str(file.relative_to(self.raw_dir)),
                    "rows": len(df),
                    "cols": len(df.columns),
                    "min_year": df["Year"].min() if "Year" in df.columns and not df.empty else None,
                    "max_year": df["Year"].max() if "Year" in df.columns and not df.empty else None,
                }
            )
        return pd.DataFrame(rows)

    def build_region_archive(self, region_id: str, region_cfg: dict) -> pd.DataFrame:
        """Filter raw CSVs to a region's stations per metric and outer-merge on Date."""
        source_dir = self._region_raw_dir(region_id)
        by_metric: dict[str, list[pd.DataFrame]] = {}

        for csv_path in sorted(source_dir.glob("*.csv")):
            metric, frame = standardize_bom_file(csv_path)
            target_station = resolve_station_id(region_cfg, metric)
            # Drop station_id before merging so metric tables don't collide on station columns.
            filtered = frame[frame["station_id"] == target_station].drop(
                columns="station_id"
            )
            if not filtered.empty:
                by_metric.setdefault(metric, []).append(filtered)

        merged: Optional[pd.DataFrame] = None
        for _, parts in by_metric.items():
            metric_df = (
                pd.concat(parts, ignore_index=True)
                .sort_values("Date")
                .drop_duplicates("Date", keep="last")
            )
            # Outer join keeps partial/asymmetric metric histories instead of dropping days.
            merged = (
                metric_df
                if merged is None
                else merged.merge(metric_df, on="Date", how="outer")
            )

        if merged is None:
            raise ValueError(f"No matching BoM rows found for region '{region_id}'")

        # Attach region metadata so combined multi-region panels remain self-describing.
        merged = merged.sort_values("Date").reset_index(drop=True)
        merged["region_id"] = region_id
        merged["region_name"] = region_cfg.get("region_name", region_id)
        merged["station_id"] = str(region_cfg["station_id"]).strip().zfill(6)
        return merged

    def validate_and_audit(
        self, archive_df: pd.DataFrame, region_id: str
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Split archive_df into Pydantic-valid rows (clean_df) and explained rows (audit_df)."""
        if archive_df.duplicated(subset=["region_id", "Date"]).any():
            raise ValueError(f"Duplicate (region_id, Date) detected for {region_id}")

        df = archive_df.copy()
        df["Date"] = pd.to_datetime(df["Date"])
        max_date = df["Date"].max()

        valid_rows: list[dict] = []
        audit_rows: list[dict] = []

        for idx, row in df.iterrows():
            missing = [c for c in CORE_WEATHER_COLS if pd.isna(row.get(c))]
            # Convert pandas NaN to None so Pydantic sees absent values rather than floats.
            row_dict = {
                k: (None if pd.isna(v) else v) for k, v in row.to_dict().items()
            }

            reasons: list[str] = []
            if missing:
                reasons.append(f"missing: {', '.join(missing)}")
                if row["Date"] == max_date:
                    reasons.append("trailing_incomplete_day")

            record = None
            if not missing:
                try:
                    record = DailySolarWeatherRecord(**row_dict)
                except ValidationError as exc:
                    reasons.append(
                        "pydantic_error: "
                        + "; ".join(
                            f"{'.'.join(map(str, e['loc']))} ({e['msg']})"
                            for e in exc.errors()
                        )
                    )

            if reasons:
                audit_entry = row.to_dict()
                audit_entry["row_index"] = idx
                audit_entry["region_id"] = region_id
                audit_entry["archive_reason"] = " | ".join(reasons)
                audit_rows.append(audit_entry)
            else:
                valid_rows.append(record.model_dump())

        audit_df = pd.DataFrame(audit_rows)
        if not audit_df.empty:
            audit_df["Date"] = pd.to_datetime(audit_df["Date"])
            audit_df = audit_df.sort_values("Date").reset_index(drop=True)

        clean_df = pd.DataFrame(valid_rows)
        if not clean_df.empty:
            clean_df["Date"] = pd.to_datetime(clean_df["Date"])
            clean_df = clean_df.sort_values("Date").reset_index(drop=True)

        # In strict mode, allow missing/incomplete rows to be audited, but fail on bad values.
        if self.strict and not audit_df.empty:
            non_missing = audit_df[
                ~audit_df["archive_reason"].str.startswith("missing:")
            ]
            if not non_missing.empty:
                raise ValueError(
                    f"Pydantic/physics failed on {len(non_missing)} row(s) in {region_id}"
                )

        return clean_df, audit_df

    def run_region(self, region_id: str, region_cfg: dict) -> dict[str, pd.DataFrame]:
        """Execute archive -> validate/audit -> feature engineering and save region CSVs."""
        archive_df = self.build_region_archive(region_id, region_cfg)
        validated_df, audit_df = self.validate_and_audit(archive_df, region_id)
        featured_df = engineer_features(validated_df)

        # Subfolder per region keeps future multi-region exports organized.
        out_dir = self.clean_dir / region_id
        out_dir.mkdir(parents=True, exist_ok=True)
        archive_df.to_csv(out_dir / "archive.csv", index=False)
        featured_df.to_csv(out_dir / "clean.csv", index=False)
        audit_df.to_csv(out_dir / "archived_audit.csv", index=False)

        # Mirror flat filenames for backward compatibility with existing single-region readers.
        archive_df.to_csv(self.clean_dir / f"{region_id}_archive.csv", index=False)
        featured_df.to_csv(self.clean_dir / f"{region_id}_clean.csv", index=False)
        audit_df.to_csv(self.clean_dir / f"{region_id}_archived_audit.csv", index=False)

        return {"archive": archive_df, "clean": featured_df, "audit": audit_df}

    def run_all(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Run all enabled regions and export master panel CSVs for modeling/apps."""
        self.clean_dir.mkdir(parents=True, exist_ok=True)
        regions = self.load_regions()

        cleaned_panels: list[pd.DataFrame] = []
        audits: list[pd.DataFrame] = []

        for region_id, region_cfg in regions.items():
            outputs = self.run_region(region_id, region_cfg)
            cleaned_panels.append(outputs["clean"])
            if not outputs["audit"].empty:
                audits.append(outputs["audit"])

        # Guard empty lists so pd.concat() doesn't crash when 0 regions or 0 audits exist.
        panel_df = (
            pd.concat(cleaned_panels, ignore_index=True)
            .sort_values(["region_id", "Date"])
            .reset_index(drop=True)
            if cleaned_panels
            else pd.DataFrame()
        )
        panel_df.to_csv(self.clean_dir / "regions_clean.csv", index=False)

        audit_panel_df = (
            pd.concat(audits, ignore_index=True)
            .sort_values(["region_id", "Date"])
            .reset_index(drop=True)
            if audits
            else pd.DataFrame(columns=["region_id", "Date", "archive_reason"])
        )
        audit_panel_df.to_csv(self.clean_dir / "regions_archived_audit.csv", index=False)
        return panel_df, audit_panel_df
