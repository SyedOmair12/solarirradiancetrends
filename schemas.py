from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel, Field, model_validator

# Canonical weather columns required before a daily row can be treated as "complete"
# for solar/climate modeling and feature engineering.
CORE_WEATHER_COLS: list[str] = [
    "solar_mj",
    "max_temp_c",
    "min_temp_c",
    "rainfall_mm",
]

# Maps Australian Bureau of Meteorology (BoM) product codes to:
# (metric_key, raw_csv_column_name, clean_output_column_name, quality_column_or_None)
# Centralizing this here avoids scattering column strings across parsers and notebooks.
SCHEMA_MAP: dict[str, tuple[str, str, str, Optional[str]]] = {
    "IDCJAC0016": ("solar", "Daily global solar exposure (MJ/m*m)", "solar_mj", None),
    "IDCJAC0010": ("max_temp", "Maximum temperature (Degree C)", "max_temp_c", "max_temp_qual"),
    "IDCJAC0011": ("min_temp", "Minimum temperature (Degree C)", "min_temp_c", "min_temp_qual"),
    "IDCJAC0009": ("rainfall", "Rainfall amount (millimetres)", "rainfall_mm", "rain_qual"),
}


class DailySolarWeatherRecord(BaseModel):
    """Row-level contract enforcing types, physical ranges, and temperature physics."""

    # Metadata fields identify where/when the observation occurred.
    region_id: str
    station_id: str
    Date: datetime.date

    # Physical bounds catch sensor corruption, sentinel codes (e.g., -999), and unit mix-ups.
    solar_mj: float = Field(ge=0.0, le=45.0)
    max_temp_c: float = Field(ge=-15.0, le=55.0)
    min_temp_c: float = Field(ge=-20.0, le=45.0)
    rainfall_mm: float = Field(ge=0.0, le=500.0)

    # Quality flags are optional because solar files (IDCJAC0016) do not include one.
    max_temp_qual: Optional[str] = None
    min_temp_qual: Optional[str] = None
    rain_qual: Optional[str] = None

    @model_validator(mode="after")
    def check_temperature_physics(self) -> "DailySolarWeatherRecord":
        """Cross-field check: daily minimum temperature cannot exceed daily maximum."""
        if self.min_temp_c > self.max_temp_c:
            raise ValueError(
                f"min_temp_c ({self.min_temp_c}) cannot exceed max_temp_c ({self.max_temp_c})"
            )
        return self
