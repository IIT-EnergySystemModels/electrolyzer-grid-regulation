"""
Runs all the cases of the paper and stores the results in results/.

    python main.py                        # Gurobi
    python main.py --solver appsi_highs   # HiGHS (open source)
"""

import argparse

import pandas as pd

from model import RESULTS_DIR, Case

YEAR = 2024
COUNTRY = "SPAIN"
FLH_DEDICATED = [0,2000,4000]
MIN_LOAD = 0.1                # minimum load, fraction of the electrolyzer capacity
CSV_SEPARATOR = ";"           # column separator of the files in data/ ("," or ";")

THRESHOLD = 25.4            # tCO2eq/tH2 (25.4 gCO2eq/MJ), adopted in the paper
THRESHOLD_REGULATION = 28.2  # tCO2eq/tH2 (28.2 gCO2eq/MJ), sensitivity analysis

# (method, aggregation, emission threshold)
# Method C depends neither on the aggregation period nor on the threshold
SETUPS = [
    ("A", "monthly", THRESHOLD),
    ("B", "monthly", THRESHOLD),
    ("C", "monthly", THRESHOLD),
    ("A", "hourly", THRESHOLD),
    ("B", "hourly", THRESHOLD),
    ("A_BZ", "monthly", THRESHOLD),
    ("B_actual", "monthly", THRESHOLD),
    ("B_actual", "hourly", THRESHOLD),
    ("A", "monthly", THRESHOLD_REGULATION),
    ("B", "monthly", THRESHOLD_REGULATION),
]

def main(solver):
    summary = []
    for method, aggregation, threshold in SETUPS:
        for flh in FLH_DEDICATED:
            case = Case(YEAR, COUNTRY, flh, method, aggregation=aggregation,
                        emission_allowed=threshold, min_load=MIN_LOAD,
                        csv_separator=CSV_SEPARATOR)
            _, monthly = case.run(solver=solver)
            total = monthly.iloc[-1].drop("month")
            summary.append({"method": method, "aggregation": aggregation,
                            "emission_allowed": threshold, "flh_dedicated": flh,
                            **total})
            # Saved after every case, so that an interrupted run is not lost
            pd.DataFrame(summary).to_csv(RESULTS_DIR / "summary.csv", index=False)
            print(f"{case.name}: {total['FLH_total']:.0f} FLH, "
                  f"{total['intensity_gCO2_MJ']:.1f} gCO2eq/MJ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--solver", default="gurobi_direct",
                        choices=["gurobi_direct", "appsi_highs"])
    main(parser.parse_args().solver)