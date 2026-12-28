# ☀️ SolarPulse AU: Viewbank Solar Savings & Forecasting

[![Open in Streamlit](https://streamlit.io)](https://solarirradiancetrends.streamlit.app/)

> **Live Interactive Dashboard:** [Launch SolarPulse AU](https://solarirradiancetrends.streamlit.app/)


## What This Project Does
An end-to-end Australian solar analytics and machine learning pipeline built on Bureau of Meteorology (BoM) weather and solar exposure data for Viewbank, VIC (`086068`):
- **Data Ingestion & Validation:** Normalizes raw BoM CSV exports and validates every daily record using strict **Pydantic** data contracts.
- **Interactive Savings Dashboard:** Lets homeowners adjust roof size (`3.3 kW – 13.2 kW`), electricity tariffs, and daily usage to visualize cumulative bill savings and seasonal solar output.
