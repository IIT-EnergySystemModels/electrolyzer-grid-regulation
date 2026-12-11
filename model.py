"""
Maximum permitted utilization of a grid-connected electrolyzer under EU
hydrogen regulation (RFNBO and low-carbon hydrogen).

A plant combines a dedicated renewable facility (PV + wind) with grid
electricity. The MILP maximizes annual hydrogen production subject to the
emission rules of the selected allocation method:

    A     annual grid emission intensity, country level
    A_BZ  annual grid emission intensity, bidding-zone level
    B     hourly grid emission intensity, day-ahead generation mix
    C     annual budget of zero-emission operating hours

B_actual applies method B with the actual generation mix instead of the
day-ahead one. The regulation does not allow it and it is used for comparison.

Energy is expressed in MWh, hydrogen in t and emissions in t CO2eq.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pyomo.environ as pyo
from scipy.optimize import brentq

# ---------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------

DATA_DIR = Path(__file__).parent / "data"
RESULTS_DIR = Path(__file__).parent / "results"

HOURS = 8760          # standard year (29 February removed in leap years)
PV_SHARE = 0.5        # share of PV in the dedicated renewable capacity
LHV_H2 = 120          # lower heating value of hydrogen, MJ/kg

SOLVER_OPTIONS = {
    "gurobi_direct": {"MIPGap": 1e-4, "MIPFocus": 1, "TimeLimit": 3600},
    "appsi_highs": {"mip_rel_gap": 1e-4, "time_limit": 3600},
}

# Calendar month (1-12) of each hour of a standard year
DAYS_PER_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MONTH = np.repeat(np.arange(1, 13), np.array(DAYS_PER_MONTH) * 24)


# ---------------------------------------------------------------------------
# Input data
# ---------------------------------------------------------------------------

def load_hourly_data(year, country, sep=","):
    """Hourly capacity factors and grid emission intensities (see README)."""
    path = DATA_DIR / f"hourly_{country}_{year}.csv"
    df = pd.read_csv(path, sep=sep)
    if len(df) != HOURS:
        raise ValueError(f"{path.name} has {len(df)} rows, expected {HOURS}")
    if df.isna().any().any():
        raise ValueError(f"{path.name} contains missing values")
    return df


def load_annual_data(year, country, sep=","):
    """Renewable share of the grid and zero-emission hours of Method C."""
    df = pd.read_csv(DATA_DIR / "annual_parameters.csv", sep=sep)
    row = df[(df["country"] == country) & (df["year"] == year)]
    if len(row) != 1:
        raise ValueError(f"annual_parameters.csv needs one row for {country} {year}")
    return row.iloc[0]


# ---------------------------------------------------------------------------
# Sizing of the dedicated renewable facility
# ---------------------------------------------------------------------------

def island_dispatch(generation, C_Elec, min_load):
    """
    Hourly electricity (MWh) that an off-grid electrolyzer takes from the
    dedicated renewables: production is capped at C_Elec and hours below the
    minimum load are not used.
    """
    return np.where(generation >= min_load * C_Elec,
                    np.minimum(generation, C_Elec), 0.0)


def size_renewables(cf_pv, cf_wind, flh_target, C_Elec, min_load):
    """
    PV and wind capacity (MW) with which the electrolyzer reaches `flh_target`
    full-load hours using dedicated renewables only.
    """
    cf_mix = PV_SHARE * cf_pv + (1 - PV_SHARE) * cf_wind

    def flh_error(capacity):
        used = island_dispatch(cf_mix * capacity, C_Elec, min_load)
        return used.sum() / C_Elec - flh_target

    capacity = brentq(flh_error, 0, 5000, xtol=0.01)
    return capacity * PV_SHARE, capacity * (1 - PV_SHARE)


# ---------------------------------------------------------------------------
# Optimization model
# ---------------------------------------------------------------------------
def build_model(cf_pv, cf_wind, C_PV, C_Wind, dedicated_profile, ren_share,
                grid_intensity, method, aggregation, emission_allowed,
                method_c_hours, SC, C_Elec, min_load, sb_load):
    """
    cf_pv, cf_wind        hourly capacity factors of PV and wind (0-1)
    C_PV, C_Wind          installed PV and wind capacity, MW
    dedicated_profile     MWh per hour that the off-grid electrolyzer takes from
                          the dedicated renewables (island_dispatch). The
                          grid-connected plant uses exactly this profile
    ren_share             annual renewable share of grid electricity (0-1)
    grid_intensity        grid emission intensity per hour, tCO2eq/MWh
    method                'A', 'A_BZ', 'B', 'B_actual' or 'C'
    aggregation           'monthly' or 'hourly' verification (not method C)
    emission_allowed      emission threshold, tCO2eq/tH2
    method_c_hours        annual budget of zero-emission hours (method C)
    SC                   specific consumption, kWh/kg (= MWh/t)
    C_Elec                electrolyzer capacity, MW
    min_load              minimum load, fraction of C_Elec
    sb_load               standby consumption, fraction of C_Elec
    """
    m = pyo.ConcreteModel()
    m.T = pyo.RangeSet(0, len(cf_pv) - 1)


    # --- Parameters

    m.e_DC = pyo.Param(m.T, initialize=lambda m, t: dedicated_profile[t])  # dedicated renewables, off-grid profile

    # --- Variables ---------------------------------------------------------
    m.h = pyo.Var(m.T, domain=pyo.NonNegativeReals)             # hydrogen
    m.e_GRID = pyo.Var(m.T, domain=pyo.NonNegativeReals)        # grid, total
    m.e_RFNBO_GRID = pyo.Var(m.T, domain=pyo.NonNegativeReals)  # grid, renewable share
    m.e_LC = pyo.Var(m.T, domain=pyo.NonNegativeReals)          # grid, remaining share
    m.e_SB_DC = pyo.Var(m.T, domain=pyo.NonNegativeReals)       # standby, renewables
    m.e_SB_GRID = pyo.Var(m.T, domain=pyo.NonNegativeReals)     # standby, grid
    m.surplus = pyo.Var(m.T, domain=pyo.NonNegativeReals)       # unused renewables

    # Operating states
    m.z_on = pyo.Var(m.T, domain=pyo.Binary)
    m.z_sb = pyo.Var(m.T, domain=pyo.Binary)
    m.z_start = pyo.Var(m.T, domain=pyo.Binary)
    m.z_off = pyo.Var(m.T, domain=pyo.Binary)

    # --- Objective ---------------------------------------------------------
    m.objective = pyo.Objective(expr=pyo.quicksum(m.h[t] for t in m.T),
                                sense=pyo.maximize)

    # --- Electricity balances ----------------------------------------------
    @m.Constraint(m.T)
    def renewable_balance(m, t):
        return (m.e_DC[t] + m.e_SB_DC[t] + m.surplus[t]
                == cf_pv[t] * C_PV + cf_wind[t] * C_Wind)
    @m.Constraint(m.T)
    def grid_renewable_share(m, t):
        return m.e_RFNBO_GRID[t] == m.e_GRID[t] * ren_share

    @m.Constraint(m.T)
    def grid_remaining_share(m, t):
        return m.e_LC[t] == m.e_GRID[t] * (1 - ren_share)

    @m.Constraint(m.T)
    def standby_consumption(m, t):
        return m.e_SB_DC[t] + m.e_SB_GRID[t] == sb_load * C_Elec * m.z_sb[t]

    # --- Hydrogen production -----------------------------------------------
    def production_input(t):
        return m.e_DC[t] + m.e_RFNBO_GRID[t] + m.e_LC[t]

    @m.Constraint(m.T)
    def hydrogen_production(m, t):
        return m.h[t] == production_input(t) / (SC/1000)

    @m.Constraint(m.T)
    def maximum_load(m, t):
        return production_input(t) <= C_Elec * m.z_on[t]

    @m.Constraint(m.T)
    def minimum_load(m, t):
        return production_input(t) >= min_load * C_Elec * m.z_on[t]

  

    # --- Operating states --------------------------------------------------
    @m.Constraint(m.T)
    def single_state(m, t):
        return m.z_on[t] + m.z_sb[t] + m.z_start[t] + m.z_off[t] == 1

    @m.Constraint(m.T)
    def no_off_to_standby(m, t):
        return pyo.Constraint.Skip if t == 0 else m.z_sb[t] + m.z_off[t - 1] <= 1

    @m.Constraint(m.T)
    def no_off_to_on(m, t):
        return pyo.Constraint.Skip if t == 0 else m.z_on[t] + m.z_off[t - 1] <= 1

    @m.Constraint(m.T)
    def startup_after_off(m, t):
        return pyo.Constraint.Skip if t == 0 else m.z_start[t] <= m.z_off[t - 1]

    @m.Constraint(m.T)
    def on_after_startup(m, t):
        return pyo.Constraint.Skip if t == 0 else m.z_start[t - 1] <= m.z_on[t]

    # --- Emission rules ----------------------------------------------------
    if method == "C":
        # All electricity for production and grid electricity in standby count
        # against the annual budget of zero-emission hours
        @m.Constraint()
        def emission_limit(m):
            return pyo.quicksum(production_input(t) + m.e_SB_GRID[t]
                                for t in m.T) <= method_c_hours * C_Elec
    else:
        # Each month must comply, including grid electricity used in standby
        hours_of = {i: [t for t in m.T if MONTH[t] == i] for i in range(1, 13)}

        @m.Constraint(range(1, 13))
        def monthly_emission_limit(m, i):
            return (3600 * pyo.quicksum((m.e_GRID[t] + m.e_SB_GRID[t]) * grid_intensity[t]
                                        for t in hours_of[i])
                    <= emission_allowed * pyo.quicksum(m.h[t] * LHV_H2 for t in hours_of[i]))

        if aggregation == "hourly":
            @m.Constraint(m.T)
            def hourly_emission_limit(m, t):
                return 3600 * m.e_GRID[t] * grid_intensity[t] <= emission_allowed * m.h[t] * LHV_H2

    return m

# ---------------------------------------------------------------------------
# Case: data + sizing + optimization + results
# ---------------------------------------------------------------------------

class Case:
    """
    One plant configuration under one regulatory setup.

    >>> hourly, monthly = Case(2024, "SPAIN", 2000, "B").run()
    """

    def __init__(self, year, country, flh_dedicated, method,
                 aggregation="monthly", emission_allowed=3.048,
                 SC=51.27, C_Elec=50, min_load=0.1, sb_load=0.02,
                 csv_separator=","):
        if method not in ("A", "A_BZ", "B", "B_actual", "C"):
            raise ValueError(f"Unknown method '{method}'")
        if aggregation not in ("monthly", "hourly"):
            raise ValueError(f"Unknown aggregation '{aggregation}'")
        self.year = year
        self.country = country
        self.flh_dedicated = flh_dedicated          # h/year
        self.method = method
        self.aggregation = aggregation
        self.emission_allowed = emission_allowed    # tCO2eq/tH2
        self.SC = SC                                # kWh/kg
        self.C_Elec = C_Elec                        # MW
        self.min_load = min_load                    # fraction of C_Elec
        self.sb_load = sb_load                      # fraction of C_Elec
        self.csv_separator = csv_separator          # of the input files

    @property
    def name(self):
        threshold = self.emission_allowed 
        return (f"{self.country}_{self.year}_method_{self.method}_{self.aggregation}"
                f"_FLH{self.flh_dedicated}_{threshold:.1f}gCO2")

    def run(self, solver="gurobi_direct", export=True):
        """Solves the case and returns the hourly and monthly results."""
        hourly_data = load_hourly_data(self.year, self.country, self.csv_separator)
        annual_data = load_annual_data(self.year, self.country, self.csv_separator)

        # Renewable sizing
        cf_pv = hourly_data["cf_pv"].to_numpy()
        cf_wind = hourly_data["cf_wind"].to_numpy()
        self.C_PV, self.C_Wind = size_renewables(cf_pv, cf_wind,
                                                 self.flh_dedicated, self.C_Elec,
                                                 self.min_load)

        # Grid emission intensity, from gCO2eq/MJ to tCO2eq/MWh. Under method C,
        # electricity within the budget is certified as zero-emission
        if self.method == "C":
            grid_intensity = np.zeros(HOURS)
        else:
            grid_intensity = hourly_data[f"ghg_{self.method}"].to_numpy()

        # Hourly renewable generation and the part of it the off-grid
        # electrolyzer uses. The grid-connected case keeps that profile
        self.generation = cf_pv * self.C_PV + cf_wind * self.C_Wind
        self.dedicated_profile = island_dispatch(self.generation, self.C_Elec,
                                                 self.min_load)
        self.flh_island = self.dedicated_profile.sum() / self.C_Elec

        self.model = build_model(
            cf_pv=cf_pv,
            cf_wind=cf_wind,
            C_PV=self.C_PV,
            C_Wind=self.C_Wind,
            dedicated_profile=self.dedicated_profile,
            ren_share=annual_data["renewable_share"],
            grid_intensity=grid_intensity,
            method=self.method,
            aggregation=self.aggregation,
            emission_allowed=self.emission_allowed,
            method_c_hours=annual_data["method_C_hours"],
            SC=self.SC,
            C_Elec=self.C_Elec,
            min_load=self.min_load,
            sb_load=self.sb_load,
        )
        self._solve(solver)

        hourly = self._hourly_results(grid_intensity)
        monthly = self._monthly_results(hourly)
        if export:
            RESULTS_DIR.mkdir(exist_ok=True)
            hourly.to_csv(RESULTS_DIR / f"{self.name}_hourly.csv", index=False)
            monthly.to_csv(RESULTS_DIR / f"{self.name}_monthly.csv", index=False)
        return hourly, monthly

    def _solve(self, solver):
        opt = pyo.SolverFactory(solver)
        opt.options.update(SOLVER_OPTIONS[solver])
        status = opt.solve(self.model).solver.termination_condition
        if status == pyo.TerminationCondition.maxTimeLimit:
            print(f"WARNING: {self.name} stopped at the time limit, "
                  "the solution may not be optimal")
        elif status != pyo.TerminationCondition.optimal:
            raise RuntimeError(f"{self.name}: solver finished with status '{status}'")

    def _hourly_results(self, grid_intensity):
        m = self.model

        def values(var):
            return np.array([pyo.value(var[t]) for t in m.T])

        df = pd.DataFrame({"hour": list(m.T), "month": MONTH[:len(m.T)]})
        df["H2_t"] = values(m.h)/1000
        df["generation_MWh"] = self.generation
        df["island_MWh"] = self.dedicated_profile
        for var in ("e_DC", "e_RFNBO_GRID", "e_LC", "e_SB_DC", "e_SB_GRID", "surplus"):
            df[f"{var}_MWh"] = values(getattr(m, var))
        states = np.column_stack([values(z) for z in (m.z_on, m.z_sb, m.z_start, m.z_off)])
        df["state"] = np.array(["ON", "STANDBY", "STARTUP", "OFF"])[states.argmax(axis=1)]
        df["emissions_tCO2"] = 3600 * (values(m.e_GRID) + values(m.e_SB_GRID)) * grid_intensity / 1e6
        return df

    def _monthly_results(self, hourly):
        """Monthly results, with the annual total in the last row."""
        def summarize(df, label):
            h2, emissions = df["H2_t"].sum(), df["emissions_tCO2"].sum()
            flh_dc, flh_rfnbo, flh_lc = (
                df[f"{e}_MWh"].sum() / self.C_Elec for e in ("e_DC", "e_RFNBO_GRID", "e_LC"))
            return {
                "month": label,
                "hours": len(df),
                "hours_on": (df["state"] == "ON").sum(),
                "H2_t": h2,
                "FLH_RFNBO_DC": flh_dc,
                "FLH_RFNBO_GRID": flh_rfnbo,
                "FLH_LC_GRID": flh_lc,
                "FLH_total": flh_dc + flh_rfnbo + flh_lc,
                "emissions_tCO2": emissions,
                "intensity_gCO2_MJ": emissions / h2 * 1000 / LHV_H2 if h2 > 1e-6 else 0,
                "C_PV_MW": self.C_PV,
                "C_Wind_MW": self.C_Wind,
            }

        rows = [summarize(df, month) for month, df in hourly.groupby("month")]
        rows.append(summarize(hourly, "Total"))
        return pd.DataFrame(rows)