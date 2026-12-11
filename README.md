# Maximum permitted utilization of grid-connected electrolyzers under EU hydrogen regulation

Code and input data of the paper:

> [AUTHORS], "[TITLE]", [JOURNAL], [YEAR]. DOI: [DOI]

The model is a Mixed-Integer Linear Program (MILP) that maximizes the annual
hydrogen production of a plant supplied by a dedicated renewable facility
(PV + wind) and by the grid, while the hydrogen stays below the emission
threshold of the EU framework for RFNBOs and low-carbon hydrogen (LCH).

## Structure

| File | Content |
|---|---|
| `model.py` | Data loading, renewable sizing, optimization model and results (`Case` class) |
| `main.py` | Runs all the cases of the paper |
| `plots.py` | Generates the figures from the results |
| `data/` | Input data |
| `results/` | Created by `main.py` |
| `figures/` | Created by `plots.py` |

## Usage

```bash
pip install -r requirements.txt
python main.py
python plots.py
```

`main.py` uses [Gurobi](https://www.gurobi.com), which needs a license (free for
academic use). The open-source solver HiGHS can be used instead, although it is
slower:

```bash
python main.py --solver appsi_highs
```

A single case can be run from Python:

```python
from model import Case

hourly, monthly = Case(2024, "SPAIN", 2000, "B", aggregation="hourly").run()
```

| Argument | Meaning | Default |
|---|---|---|
| `year`, `country` | Select the input data | |
| `flh_dedicated` | Full-load hours (FLH) supplied by the dedicated renewables, h/year | |
| `method` | Grid emission allocation method: `A`, `A_BZ`, `B` or `C` | |
| `aggregation` | Verification period of the threshold: `monthly` or `hourly` | `monthly` |
| `emission_allowed` | Emission threshold, tCO2eq/tH2 | 3.048 (25.4 gCO2eq/MJ) |
| `SC` | Specific electricity consumption, kWh/kg | 51.27 |
| `C_Elec` | Electrolyzer capacity, MW | 50 |
| `sb_load` | Standby consumption, fraction of the capacity | 0.02 |

The PV and wind capacities are not inputs. The model calculates the capacity
(50% PV, 50% wind) with which the electrolyzer reaches `flh_dedicated`.

## Allocation methods

| Method | Grid emission intensity |
|---|---|
| `A` | Annual value, country level |
| `A_BZ` | Annual value, bidding-zone level |
| `B` | Hourly value |
| `C` | Zero within an annual budget of operating hours. The model does not allow operation beyond the budget |

## Input data

`data/hourly_{country}_{year}.csv`, with 8,760 rows (29 February removed in leap years):

| Column | Unit | Content |
|---|---|---|
| `hour` | – | 0 to 8759 |
| `cf_pv`, `cf_wind` | 0–1 | Capacity factors of the dedicated PV and wind plants |
| `ghg_A` | gCO2eq/MJ of electricity | Grid emission intensity, method A (constant) |
| `ghg_A_BZ` | gCO2eq/MJ of electricity | Grid emission intensity, bidding zone (constant) |
| `ghg_B` | gCO2eq/MJ of electricity | Grid emission intensity, method B |

`data/annual_parameters.csv`, with one row per country and year:

| Column | Content |
|---|---|
| `renewable_share` | Renewable share of grid electricity (0–1) applied in that year |
| `method_C_hours` | Annual budget of zero-emission operating hours under method C |

Data sources: [SOURCES]

## Results

For each case, `main.py` writes `{case}_hourly.csv` and `{case}_monthly.csv`
(the last row is the annual total). `summary.csv` gathers the annual totals of
all the cases. `RFNBO_DC`, `RFNBO_GRID` and `LC_GRID` are the RFNBO production
from dedicated renewables, the RFNBO production from the grid and the low-carbon
production from the grid.

The annual utilization is unique, but the same optimum can be reached with
different hourly schedules, so the split between hours and months may differ
slightly between solvers.

## License

[LICENSE]
