def main() -> None:
    from pipeline import BomWeatherPipeline

    pipeline = BomWeatherPipeline()
    panel_df, audit_panel_df = pipeline.run_all()
    print(f"Clean rows: {len(panel_df)} | Audited rows: {len(audit_panel_df)}")
