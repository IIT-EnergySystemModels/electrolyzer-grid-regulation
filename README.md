# Maximum permitted utilization of grid-connected electrolyzers under EU hydrogen regulation

This repository contains the code and data for the research paper titled "Assessing EU Regulation on Renewable and Low-Carbon Hydrogen Production: Flexibility, Utilization, and Emission Accounting". The study assesses how much the EU framework for renewable fuels of non-biological origin (RFNBOs) and low-carbon hydrogen (LCH) allows a grid-connected electrolyzer to operate, and how the producer's choices on the grid emission allocation method, the temporal aggregation period and the geographical scope affect its maximum utilization and the certified emission intensity of the hydrogen, using the Spanish power system in 2024 as a case study.

The model is a Mixed-Integer Linear Program (MILP) that maximizes the annual hydrogen production of a plant supplied by a dedicated renewable facility (PV + wind) and by the grid, while the hydrogen stays below the emission threshold of the EU framework.

📄 Authors

* Santiago Serna Zuluaga (sserna@comillas.edu, [@ssernaz721](https://github.com/ssernaz721))
* Timo Gerres
* Rafael Cossent

🏛 Affiliations

* Universidad Pontificia Comillas, ICAI, Instituto de Investigación Tecnológica (IIT), Madrid, Spain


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

The scripts must be run in this order:

1. `main.py` solves all the cases of the paper and writes the results as CSV files in `results/`: one hourly and one monthly file per case, and `summary.csv` with the annual totals of all the cases.
2. `plots.py` reads these CSV files and generates the figures of the paper in `figures/`. It does not run the model, so `main.py` must have been run first.

`main.py` uses by default the open-source solver HiGHS. Gurobi is offered as an alternative, although it needs a license, which is free for academic use ([Gurobi](https://www.gurobi.com)).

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
| `aggregation` | Verification period of the threshold: `monthly` or `hourly` | `monthly`|
| `emission_allowed` | Emission threshold, tCO2eq/tH2 | 3.048 (25.4 gCO2eq/MJ) |
| `SC` | Specific electricity consumption, kWh/kg | 51.27 |
| `C_Elec` | Electrolyzer capacity, MW | 50 |
| `sb_load` | Standby consumption, fraction of the capacity | 0.02 |
| `min_load` |Min_load of electrolyzer | 0.1 |

The PV and wind capacities are not inputs. The model calculates the capacity
(50% PV, 50% wind) with which the electrolyzer reaches `flh_dedicated`.

## Allocation methods under DR 2025/2359

| Method | Grid emission intensity |
|---|---|
| `A` | Annual value, country level |
| `A_BZ` | Annual value, bidding-zone level |
| `B` | Hourly value |
| `C` | Zero emission annual budget of operating hours. The model does not allow operation beyond the budget |

## Model formulation

The formulation follows Section 3 and Appendix A of the paper. The names in
brackets are those used in `model.py`.

### Sets

| Symbol | Content |
|---|---|
| $T$ | Hours of the year, $t = 0, \dots, 8759$ (`m.T`) |
| $M$ | Months of the year, $m = 1, \dots, 12$ |
| $T_m \subseteq T$ | Hours that belong to month $m$ |

### Parameters

| Symbol | Content | Unit |
|---|---|---|
| $C_\mathrm{Elec}$ | Electrolyzer capacity (`C_Elec`) | MW |
| $C_\mathrm{PV}$, $C_\mathrm{Wind}$ | Installed PV and wind capacity (`C_PV`, `C_Wind`) | MW |
| $CF^t_\mathrm{PV}$, $CF^t_\mathrm{Wind}$ | Capacity factors of PV and wind (`cf_pv`, `cf_wind`) | 0–1 |
| $e^t_\mathrm{RFNBO,DC}$ | Dedicated renewable supply, off-grid profile (`e_DC`) | MWh |
| $S.C$ | Specific electricity consumption (`SC`) | kWh/kg |
| $\alpha_\mathrm{ren}$ | Renewable share of grid electricity (`renewable_share`) | 0–1 |
| $\varepsilon^t_\mathrm{grid}$ | Grid emission intensity (`grid_intensity`) | gCO2eq/MJ of electricity |
| $\bar{\varepsilon}_\mathrm{H_2}$ | Emission threshold of hydrogen (`emission_allowed`) | gCO2eq/MJ of hydrogen |
| $LHV_\mathrm{H_2}$ | Lower heating value of hydrogen (`LHV_H2`) | 120 MJ/kg |
| $load_\mathrm{min}$ | Minimum load (`min_load`) | fraction of $C_\mathrm{Elec}$ |
| $load_\mathrm{SB}$ | Standby consumption (`sb_load`) | fraction of $C_\mathrm{Elec}$ |
| $FLH_\mathrm{allowed}$ | Zero-emission budget of method C (`method_C_hours`) | h |

### Variables

| Symbol | Content | Unit |
|---|---|---|
| $s^t$ | Curtailed renewable generation (`surplus`) | MWh |
| $g^t$ | Grid electricity for hydrogen production (`e_GRID`) | MWh |
| $e^t_\mathrm{RFNBO,GRID}$ | Renewable share of $g^t$ (`e_RFNBO_GRID`) | MWh |
| $e^t_\mathrm{LCH}$ | Remaining share of $g^t$ (`e_LC`) | MWh |
| $e^t_\mathrm{SB,DC}$, $e^t_\mathrm{SB,GRID}$ | Standby consumption from renewables and grid (`e_SB_DC`, `e_SB_GRID`) | MWh |
| $h^t$ | Hydrogen production (`h`) | kg |
| $z^t_\mathrm{ON}$, $z^t_\mathrm{SB}$, $z^t_\mathrm{STARTUP}$, $z^t_\mathrm{OFF}$ | Operating states (`z_on`, `z_sb`, `z_start`, `z_off`) | binary |

### Dedicated renewable supply (preprocessing)

The hourly renewable generation is

$$
G^t = CF^t_\mathrm{PV} \cdot C_\mathrm{PV} + CF^t_\mathrm{Wind} \cdot C_\mathrm{Wind}
$$

and the electricity an off-grid electrolyzer would take from it is

$$
e^t_\mathrm{RFNBO,DC} =
\begin{cases}
\min\left(G^t,\ C_\mathrm{Elec}\right) & \text{if } G^t \geq load_\mathrm{min} \cdot C_\mathrm{Elec} \\
0 & \text{otherwise}
\end{cases}
\qquad \forall t \in T
$$

(`island_dispatch`). With $C_\mathrm{PV} = C_\mathrm{Wind}$, the total capacity
is found by root-finding so that
$\sum_{t} e^t_\mathrm{RFNBO,DC} / C_\mathrm{Elec}$ equals `flh_dedicated`
(`size_renewables`). The grid-connected plant uses exactly this hourly profile,
so the configurations with and without grid connection receive the same
renewable input.

### Objective

$$
\max \sum_{t \in T} h^t
$$

Since the specific consumption is constant, this is equivalent to maximizing
the full-load hours $\sum_t e^t_\mathrm{tot} / C_\mathrm{Elec}$, with

$$
e^t_\mathrm{tot} = e^t_\mathrm{RFNBO,DC} + e^t_\mathrm{RFNBO,GRID} + e^t_\mathrm{LCH} \qquad \forall t \in T
$$

### Electricity balances

$$
s^t + e^t_\mathrm{RFNBO,DC} + e^t_\mathrm{SB,DC} = CF^t_\mathrm{PV} \cdot C_\mathrm{PV} + CF^t_\mathrm{Wind} \cdot C_\mathrm{Wind} \qquad \forall t \in T
$$

$$
e^t_\mathrm{RFNBO,GRID} = g^t \cdot \alpha_\mathrm{ren}, \qquad
e^t_\mathrm{LCH} = g^t \cdot (1 - \alpha_\mathrm{ren}) \qquad \forall t \in T
$$

$$
e^t_\mathrm{SB,DC} + e^t_\mathrm{SB,GRID} = C_\mathrm{Elec} \cdot load_\mathrm{SB} \cdot z^t_\mathrm{SB} \qquad \forall t \in T
$$

### Electrolyzer

$$
h^t = \frac{e^t_\mathrm{tot}}{S.C / 1000} \qquad \forall t \in T
$$

$$
C_\mathrm{Elec} \cdot load_\mathrm{min} \cdot z^t_\mathrm{ON} \;\leq\; e^t_\mathrm{tot} \;\leq\; C_\mathrm{Elec} \cdot z^t_\mathrm{ON} \qquad \forall t \in T
$$

### Operating states

$$
z^t_\mathrm{ON} + z^t_\mathrm{SB} + z^t_\mathrm{OFF} + z^t_\mathrm{STARTUP} = 1 \qquad \forall t \in T
$$

$$
z^t_\mathrm{STARTUP} \leq z^{t-1}_\mathrm{OFF}, \qquad
z^{t-1}_\mathrm{STARTUP} \leq z^t_\mathrm{ON}, \qquad
z^{t-1}_\mathrm{OFF} + z^t_\mathrm{SB} \leq 1, \qquad
z^{t-1}_\mathrm{OFF} + z^t_\mathrm{ON} \leq 1 \qquad \forall t \geq 1
$$

The start-up state lasts one hour, produces no hydrogen and can only follow
OFF. Standby can only be reached from ON. The initial state is free, and the
constraints with $t-1$ are not applied in the first hour.

### Emission constraints, methods A, A_BZ and B

Monthly verification, always active:

$$
3600 \cdot \sum_{t \in T_m} \left(g^t + e^t_\mathrm{SB,GRID}\right) \varepsilon^t_\mathrm{grid}
\;\leq\; \bar{\varepsilon}_\mathrm{H_2} \cdot \sum_{t \in T_m} h^t \cdot LHV_\mathrm{H_2} \qquad \forall m \in M
$$

Hourly verification (`aggregation="hourly"`), added to the monthly one:

$$
3600 \cdot g^t \cdot \varepsilon^t_\mathrm{grid} \;\leq\; \bar{\varepsilon}_\mathrm{H_2} \cdot h^t \cdot LHV_\mathrm{H_2} \qquad \forall t \in T
$$

Both sides are in gCO2eq. The factor 3600 converts MWh into MJ, and
$LHV_\mathrm{H_2}$ converts kg of hydrogen into MJ.

### Emission constraint, method C

The plant operates only within the annual budget of zero-emission hours.
Standby consumption from the grid also counts against it:

$$
\sum_{t \in T} \left(e^t_\mathrm{tot} + e^t_\mathrm{SB,GRID}\right) \;\leq\; FLH_\mathrm{allowed} \cdot C_\mathrm{Elec}
$$

## Input data

`data/hourly_{country}_{year}.csv`, with 8,760 rows (29 February removed in leap years):

| Column | Unit | Content |
|---|---|---|
| `hour` | – | 0 to 8759 |
| `cf_pv`, `cf_wind` | 0–1 | Capacity factors of the dedicated PV and wind plants |
| `ghg_A` | gCO2eq/MJ of electricity | Hourly grid emission intensity, method A (constant) |
| `ghg_A_BZ` | gCO2eq/MJ of electricity | Hourly grid emission intensity, bidding zone (constant) |
| `ghg_B` | gCO2eq/MJ of electricity | Hourly grid emission intensity, method B |

`data/annual_parameters.csv`, with one row per country and year:

| Column | Content |
|---|---|
| `renewable_share` | Renewable share of grid electricity (0–1) applied in that year |
| `method_C_hours` | Annual budget of zero-emission operating hours under method C |


## Results

For each case, `main.py` writes `{case}_hourly.csv` and `{case}_monthly.csv`
(the last row is the annual total). `summary.csv` gathers the annual totals of
all the cases. `RFNBO_DC`, `RFNBO_GRID` and `LC_GRID` are the RFNBO production
from dedicated renewables, the RFNBO production from the grid and the low-carbon
production from the grid.
