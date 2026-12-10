"""Run the whole pipeline end to end: data -> database + SQL -> analysis -> forecast -> staffing -> dashboard."""
import runpy
from pathlib import Path

HERE = Path(__file__).parent
for step in ["generate_data", "build_db", "analysis", "forecast", "staffing", "scenarios", "dashboard"]:
    print(f"\n=== {step} ===")
    runpy.run_path(str(HERE / f"{step}.py"), run_name="__main__")
