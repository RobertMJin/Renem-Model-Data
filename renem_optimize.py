"""Exact MILP reformulation of the ReNeM location-and-rebate model (Gurobi).

Implements the multi-precipitation Problem (7) using the auxiliary-variable
reformulation of the CN / D8 water-balance relations. Symbol names that were
garbled in the source text are resolved as follows:

- ``z_bar`` (z̄): upper bound on the rebate discount factor ``z``
- ``x_min`` / ``x_max`` (x̲ / x̄): cardinality bounds on selected HRUs
- ``L[i,k]`` / ``U[i,k]``: valid bounds on the overflow residual ``R``
- Hatted groundwater big-M uses ``z_bar * L`` and ``z_bar * U`` (keeps MILP)
- ``D_lo`` = min{K^s, A}, ``D_hi`` = K^l``; ``H_lo`` = min{0, z_bar D_lo},
  ``H_hi`` = z_bar D_hi`` bound ``Δ̂ = z Δ``
- Depth hydrology is in inches; volumes enter the economic block via
  ``h = area_acres / 12`` (acre-feet per inch of depth)
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import gurobipy as gp
import numpy as np
import pandas as pd
from gurobipy import GRB

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_SUBSET = (
    DEFAULT_EXPORTS
    / "dwr_gsa_pajaro"
    / "hru_120m"
    / "subsets"
    / "11840_9545_10746_10910"
)
M2_PER_ACRE = 4046.8564224
MM_PER_INCH = 25.4
DEFAULT_CN_S = 85.0  # used only when CN/S is missing
DEFAULT_BASIN_HRU_COUNT = 16_000  # used to scale basin-level g / V caps


@dataclass
class AffinePiece:
    """One piece of the max-of-affine water-sourcing cost C(V)."""

    a: float
    b: float
    name: str = ""


@dataclass
class ModelParams:
    """Agency / hydrology parameters that are not HRU-specific."""

    fp: float = 300.0  # pumping fee $/AF
    cp: float = 50.0  # agency pumping cost $/AF
    phi: float = 0.5  # minimum compensation ratio
    budget: float = 1.0e6  # fixed-cost budget b
    g: float = 0.0  # basin-level minimum recharge AF/year
    x_min: int = 0
    x_max: int | None = None  # default: min(#candidates, floor(b/F))
    z_bar: float = 1.0
    alpha: float = 0.2
    eta: float = 0.5
    fixed_cost: float = 1.0  # uniform c^f_i; paper uses F>=1 when unknown
    opportunity_scale: float = 1.0  # optional sensitivity scale on π_i
    default_cn_s: float = DEFAULT_CN_S
    basin_hru_count: int = DEFAULT_BASIN_HRU_COUNT
    max_water_sourcing_volume: float | None = None  # basin-level V upper bound
    cost_pieces: list[AffinePiece] = field(
        default_factory=lambda: [AffinePiece(0.0, 0.0), AffinePiece(100.0, 0.0)]
    )
    time_limit: float | None = None
    mip_gap: float | None = None
    # filled at solve time after subset scaling
    g_effective: float | None = None
    max_water_sourcing_volume_effective: float | None = None


@dataclass
class HruData:
    """Per-HRU inputs after joining subset, demand, return, and flow."""

    hru_ids: list[int]
    # topological upslope → downslope order
    order: list[int]
    upslope: dict[int, list[int]]
    demand_af: dict[int, float]
    opportunity_usd: dict[int, float]
    fixed_cost: dict[int, float]
    area_acres: dict[int, float]
    h_af_per_inch: dict[int, float]
    S_s_inch: dict[int, float]
    S_l_inch: dict[int, float]
    eligible: dict[int, bool]  # False ⇒ x_i fixed at 0


@dataclass
class RainfallData:
    """Representative precipitation profiles."""

    profile_ids: list[int]
    M: dict[int, float]  # expected events / year
    # P[k][i] precipitation inches at HRU i under profile k
    P_inch: dict[int, dict[int, float]]


@dataclass
class HydroParams:
    """Precomputed state-dependent CN constants and big-M bounds."""

    # indexed by (hru_id, profile_id, state) with state in {"s", "l"}
    p: dict[tuple[int, int, str], float]
    q: dict[tuple[int, int, str], float]
    K: dict[tuple[int, str], float]  # K depends only on S, not on P
    L: dict[tuple[int, int], float]
    U: dict[tuple[int, int], float]
    A: dict[tuple[int, int], float]
    D_lo: dict[tuple[int, int], float]
    D_hi: dict[tuple[int, int], float]
    H_lo: dict[tuple[int, int], float]
    H_hi: dict[tuple[int, int], float]


def retention_from_cn(cn: float) -> float:
    if cn <= 0 or cn > 100:
        raise ValueError(f"CN must be in (0, 100], got {cn}")
    return 1000.0 / cn - 10.0


def load_params(path: Path | None) -> ModelParams:
    params = ModelParams()
    if path is None:
        return params
    raw = json.loads(path.read_text())
    for key in (
        "fp",
        "cp",
        "phi",
        "budget",
        "g",
        "x_min",
        "z_bar",
        "alpha",
        "eta",
        "fixed_cost",
        "opportunity_scale",
        "default_cn_s",
        "basin_hru_count",
        "max_water_sourcing_volume",
        "time_limit",
        "mip_gap",
    ):
        if key in raw:
            setattr(params, key, raw[key])
    # backward-compatible alias
    if "g" not in raw and "recharge_target" in raw:
        params.g = float(raw["recharge_target"])
    if "x_max" in raw:
        params.x_max = raw["x_max"]
    if "cost_pieces" in raw:
        pieces: list[AffinePiece] = []
        for piece in raw["cost_pieces"]:
            pieces.append(
                AffinePiece(
                    a=float(piece["a"]),
                    b=float(piece["b"]),
                    name=str(piece.get("name", "")),
                )
            )
        params.cost_pieces = pieces
    if params.fixed_cost < 1.0:
        raise ValueError(
            f"fixed_cost must be >= 1 (got {params.fixed_cost}); "
            "use F=1 when real conversion costs are unavailable"
        )
    return params


def params_to_dict(params: ModelParams) -> dict[str, Any]:
    data = asdict(params)
    data["cost_pieces"] = [asdict(piece) for piece in params.cost_pieces]
    return data


def scale_basin_quantity(basin_value: float, n_model: int, n_basin: int) -> float:
    """Scale a basin-level AF quantity down to the modeled HRU subset."""
    if n_basin <= 0:
        raise ValueError(f"basin_hru_count must be positive, got {n_basin}")
    if n_model < 0:
        raise ValueError(f"n_model must be nonnegative, got {n_model}")
    return float(basin_value) * float(n_model) / float(n_basin)


def resolve_x_max(hrus: HruData, params: ModelParams) -> int:
    """x̄ = min(#candidates, floor(b/F)) when x_max is omitted."""
    n_candidates = sum(1 for i in hrus.hru_ids if hrus.eligible[i])
    if params.fixed_cost <= 0:
        budget_cap = n_candidates
    else:
        budget_cap = int(math.floor(params.budget / params.fixed_cost))
    derived = min(n_candidates, max(budget_cap, 0))
    if params.x_max is None:
        return derived
    return min(int(params.x_max), derived)


def _parse_parent_ids(value: object) -> list[int]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return []
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none"}:
        return []
    parents: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if part:
            parents.append(int(float(part)))
    return parents


def topological_order(hru_ids: list[int], upslope: dict[int, list[int]]) -> list[int]:
    """Return an upslope-to-downslope order; raises if a cycle exists."""
    id_set = set(hru_ids)
    children: dict[int, list[int]] = {i: [] for i in hru_ids}
    indeg = {i: 0 for i in hru_ids}
    for i in hru_ids:
        for parent in upslope.get(i, []):
            if parent not in id_set:
                continue
            children[parent].append(i)
            indeg[i] += 1
    queue = [i for i in hru_ids if indeg[i] == 0]
    order: list[int] = []
    while queue:
        # stable: process lower ids first when ties occur
        queue.sort()
        node = queue.pop(0)
        order.append(node)
        for child in children[node]:
            indeg[child] -= 1
            if indeg[child] == 0:
                queue.append(child)
    if len(order) != len(hru_ids):
        raise ValueError("Flow graph contains a cycle; expected a DAG from D8 routing")
    return order


def load_hru_table(
    subset_csv: Path,
    demand_csv: Path | None,
    return_csv: Path | None,
    params: ModelParams,
) -> HruData:
    hrus = pd.read_csv(subset_csv)
    if "hru_id" not in hrus.columns:
        raise ValueError(f"{subset_csv} must contain hru_id")

    if demand_csv is not None and demand_csv.exists():
        demand = pd.read_csv(demand_csv)[
            ["hru_id", "hru_area_m2", "crop_demand_acre_ft"]
        ]
        hrus = hrus.merge(demand, on="hru_id", how="left", suffixes=("", "_demand"))
        if "hru_area_m2_demand" in hrus.columns:
            hrus["hru_area_m2"] = hrus["hru_area_m2"].fillna(hrus["hru_area_m2_demand"])
            hrus = hrus.drop(columns=["hru_area_m2_demand"])
    if return_csv is not None and return_csv.exists():
        return_cols = ["hru_id"]
        peek = pd.read_csv(return_csv, nrows=0)
        for col in ("pi_i_usd", "gross_return_usd"):
            if col in peek.columns:
                return_cols.append(col)
        returns = pd.read_csv(return_csv)[return_cols]
        hrus = hrus.merge(returns, on="hru_id", how="left")

    if "hru_area_m2" not in hrus.columns or hrus["hru_area_m2"].isna().all():
        # 120 m nominal square when area was not joined
        cell = float(hrus["cell_size_m"].iloc[0]) if "cell_size_m" in hrus.columns else 120.0
        hrus["hru_area_m2"] = cell * cell

    hru_ids = [int(v) for v in hrus["hru_id"].tolist()]
    id_set = set(hru_ids)
    upslope: dict[int, list[int]] = {}
    for row in hrus.itertuples(index=False):
        i = int(row.hru_id)
        parents = [p for p in _parse_parent_ids(getattr(row, "flow_from_hru_ids", None)) if p in id_set]
        upslope[i] = parents

    order = topological_order(hru_ids, upslope)

    demand_af: dict[int, float] = {}
    opportunity_usd: dict[int, float] = {}
    fixed_cost: dict[int, float] = {}
    area_acres: dict[int, float] = {}
    h_af_per_inch: dict[int, float] = {}
    S_s_inch: dict[int, float] = {}
    S_l_inch: dict[int, float] = {}
    eligible: dict[int, bool] = {}

    for row in hrus.itertuples(index=False):
        i = int(row.hru_id)
        acres = float(row.hru_area_m2) / M2_PER_ACRE
        area_acres[i] = acres
        h_af_per_inch[i] = acres / 12.0
        demand_af[i] = float(getattr(row, "crop_demand_acre_ft", 0.0) or 0.0)
        pi_i = getattr(row, "pi_i_usd", None)
        if pi_i is None or (isinstance(pi_i, float) and math.isnan(pi_i)):
            # Legacy crop-return CSVs without π_i: fall back to scaled gross.
            pi_i = float(getattr(row, "gross_return_usd", 0.0) or 0.0)
        opportunity_usd[i] = params.opportunity_scale * float(pi_i or 0.0)
        fixed_cost[i] = float(params.fixed_cost)

        s_s = getattr(row, "S_s_inch", None)
        s_l = getattr(row, "S_l_inch", None)
        has_s = s_s is not None and not (isinstance(s_s, float) and math.isnan(s_s))
        has_l = s_l is not None and not (isinstance(s_l, float) and math.isnan(s_l))
        if has_s:
            S_s_inch[i] = float(s_s)
        else:
            S_s_inch[i] = retention_from_cn(params.default_cn_s)
        if has_l and float(s_l) > S_s_inch[i]:
            S_l_inch[i] = float(s_l)
            eligible[i] = True
        else:
            # cannot improve retention ⇒ never select as infiltration pool
            S_l_inch[i] = S_s_inch[i]
            eligible[i] = False

    return HruData(
        hru_ids=hru_ids,
        order=order,
        upslope=upslope,
        demand_af=demand_af,
        opportunity_usd=opportunity_usd,
        fixed_cost=fixed_cost,
        area_acres=area_acres,
        h_af_per_inch=h_af_per_inch,
        S_s_inch=S_s_inch,
        S_l_inch=S_l_inch,
        eligible=eligible,
    )


def load_rainfall(
    patterns_csv: Path,
    vectors_csv: Path,
    hru_ids: list[int],
    profile_ids: list[int] | None = None,
) -> RainfallData:
    patterns = pd.read_csv(patterns_csv)
    vectors = pd.read_csv(vectors_csv)
    if patterns.empty:
        raise ValueError(f"{patterns_csv} has no profiles")

    available = [int(v) for v in patterns["profile_id"].tolist()]
    if profile_ids is None:
        keep = available
    else:
        missing = sorted(set(profile_ids) - set(available))
        if missing:
            raise ValueError(f"Unknown profile_id(s): {missing}")
        keep = list(profile_ids)
    patterns = patterns[patterns["profile_id"].isin(keep)]

    M = {
        int(row.profile_id): float(row.frequency_per_year)
        for row in patterns.itertuples(index=False)
    }
    vectors = vectors.set_index("profile_id")
    P_inch: dict[int, dict[int, float]] = {}
    for k in keep:
        if k not in vectors.index:
            raise ValueError(f"profile {k} missing from {vectors_csv}")
        row = vectors.loc[k]
        precip: dict[int, float] = {}
        for i in hru_ids:
            col = f"hru_{i}"
            if col not in row.index:
                raise ValueError(f"missing precipitation column {col}")
            precip[i] = float(row[col]) / MM_PER_INCH
        P_inch[k] = precip
    return RainfallData(profile_ids=keep, M=M, P_inch=P_inch)


def restrict_hrus(hrus: HruData, max_hrus: int | None) -> HruData:
    """Keep the first ``max_hrus`` cells in topological order (induced subgraph).

    Useful for size-limited Gurobi licenses. Parents outside the kept set are
    dropped, so boundary cells lose external inflow.
    """
    if max_hrus is None or max_hrus >= len(hrus.hru_ids):
        return hrus
    if max_hrus < 1:
        raise ValueError("max_hrus must be >= 1")
    keep = hrus.order[:max_hrus]
    keep_set = set(keep)
    upslope = {
        i: [p for p in hrus.upslope[i] if p in keep_set] for i in keep
    }
    order = topological_order(keep, upslope)
    return HruData(
        hru_ids=keep,
        order=order,
        upslope=upslope,
        demand_af={i: hrus.demand_af[i] for i in keep},
        opportunity_usd={i: hrus.opportunity_usd[i] for i in keep},
        fixed_cost={i: hrus.fixed_cost[i] for i in keep},
        area_acres={i: hrus.area_acres[i] for i in keep},
        h_af_per_inch={i: hrus.h_af_per_inch[i] for i in keep},
        S_s_inch={i: hrus.S_s_inch[i] for i in keep},
        S_l_inch={i: hrus.S_l_inch[i] for i in keep},
        eligible={i: hrus.eligible[i] for i in keep},
    )


def cn_runoff(p_eff: float, S: float) -> tuple[float, float, float]:
    """Return (p, rho=(p)+, q) for the CN runoff formula."""
    rho = max(p_eff, 0.0)
    if rho <= 0.0:
        return p_eff, 0.0, 0.0
    q = (rho * rho) / (rho + S)
    return p_eff, rho, q


def compute_hydro_params(
    hrus: HruData,
    rain: RainfallData,
    params: ModelParams,
) -> HydroParams:
    alpha = params.alpha
    eta = params.eta
    z_bar = params.z_bar
    states = ("s", "l")

    p: dict[tuple[int, int, str], float] = {}
    q: dict[tuple[int, int, str], float] = {}
    K: dict[tuple[int, str], float] = {}

    for i in hrus.hru_ids:
        S = {"s": hrus.S_s_inch[i], "l": hrus.S_l_inch[i]}
        for a in states:
            K[i, a] = (1.0 - eta) * S[a]
        for k in rain.profile_ids:
            P = rain.P_inch[k][i]
            for a in states:
                p_eff, _rho, q_val = cn_runoff(P - alpha * S[a], S[a])
                p[i, k, a] = p_eff
                q[i, k, a] = q_val

    L: dict[tuple[int, int], float] = {}
    U: dict[tuple[int, int], float] = {}
    A: dict[tuple[int, int], float] = {}
    D_lo: dict[tuple[int, int], float] = {}
    D_hi: dict[tuple[int, int], float] = {}
    H_lo: dict[tuple[int, int], float] = {}
    H_hi: dict[tuple[int, int], float] = {}

    # Recursive L/U in topological order (paper: j ∈ Up(i) ⇒ j ≺ i)
    for k in rain.profile_ids:
        for i in hrus.order:
            parents = hrus.upslope[i]
            B = {a: p[i, k, a] - q[i, k, a] - K[i, a] for a in states}
            parent_q_min = sum(
                min(q[j, k, "s"], q[j, k, "l"]) for j in parents
            )
            parent_term_max = sum(
                max(q[j, k, "s"], q[j, k, "l"]) + U[j, k] for j in parents
            )
            L[i, k] = min(0.0, min(B.values()) + parent_q_min)
            U[i, k] = max(0.0, max(B.values()) + parent_term_max)

            A[i, k] = min(p[i, k, a] - q[i, k, a] for a in states) + parent_q_min
            D_lo[i, k] = min(K[i, "s"], A[i, k])
            D_hi[i, k] = K[i, "l"]
            H_lo[i, k] = min(0.0, z_bar * D_lo[i, k])
            H_hi[i, k] = z_bar * D_hi[i, k]

    return HydroParams(
        p=p,
        q=q,
        K=K,
        L=L,
        U=U,
        A=A,
        D_lo=D_lo,
        D_hi=D_hi,
        H_lo=H_lo,
        H_hi=H_hi,
    )


def build_model(
    hrus: HruData,
    rain: RainfallData,
    hydro: HydroParams,
    params: ModelParams,
) -> gp.Model:
    """Build the exact multi-event MILP reformulation."""
    I = hrus.hru_ids
    Kset = rain.profile_ids
    n_model = len(I)
    n_basin = int(params.basin_hru_count)
    g_eff = scale_basin_quantity(params.g, n_model, n_basin)
    params.g_effective = g_eff
    v_cap_eff: float | None = None
    if params.max_water_sourcing_volume is not None:
        v_cap_eff = scale_basin_quantity(
            params.max_water_sourcing_volume, n_model, n_basin
        )
        params.max_water_sourcing_volume_effective = v_cap_eff
    x_max = resolve_x_max(hrus, params)
    z_bar = params.z_bar
    fp = params.fp
    cp = params.cp
    phi = params.phi

    m = gp.Model("renem_rebates")
    m.ModelSense = GRB.MAXIMIZE
    if params.time_limit is not None:
        m.Params.TimeLimit = params.time_limit
    if params.mip_gap is not None:
        m.Params.MIPGap = params.mip_gap

    # --- primary decisions -------------------------------------------------
    x = m.addVars(I, vtype=GRB.BINARY, name="x")
    z = m.addVar(lb=0.0, ub=z_bar, name="z")
    w = m.addVars(I, lb=0.0, ub=z_bar, name="w")  # w_i = z x_i
    delta = m.addVars(I, Kset, vtype=GRB.BINARY, name="delta")

    for i in I:
        if not hrus.eligible[i]:
            m.addConstr(x[i] == 0, name=f"ineligible[{i}]")

    # --- hydrologic (depth, inches) ----------------------------------------
    YP = m.addVars(I, Kset, lb=-GRB.INFINITY, name="YP")
    YQ = m.addVars(I, Kset, lb=0.0, name="YQ")
    YG = m.addVars(I, Kset, lb=0.0, name="YG")
    R = m.addVars(I, Kset, lb=-GRB.INFINITY, name="R")
    Delta = m.addVars(I, Kset, lb=-GRB.INFINITY, name="Delta")

    # --- z-scaled hydrologic -----------------------------------------------
    YP_hat = m.addVars(I, Kset, lb=-GRB.INFINITY, name="YP_hat")
    YQ_hat = m.addVars(I, Kset, lb=0.0, name="YQ_hat")
    YG_hat = m.addVars(I, Kset, lb=0.0, name="YG_hat")
    R_hat = m.addVars(I, Kset, lb=-GRB.INFINITY, name="R_hat")
    Delta_hat = m.addVars(I, Kset, lb=-GRB.INFINITY, name="Delta_hat")
    lam = m.addVars(I, Kset, lb=-GRB.INFINITY, name="lambda")  # x_i * Delta_hat

    V = m.addVar(lb=-GRB.INFINITY, name="V")
    T = m.addVar(lb=0.0, name="T")

    # w = z x
    for i in I:
        m.addConstr(w[i] <= z_bar * x[i], name=f"w_le_zbar_x[{i}]")
        m.addConstr(w[i] <= z, name=f"w_le_z[{i}]")
        m.addConstr(w[i] >= z - z_bar * (1 - x[i]), name=f"w_ge_z_x[{i}]")

    for i in I:
        for k in Kset:
            ps, pl = hydro.p[i, k, "s"], hydro.p[i, k, "l"]
            qs, ql = hydro.q[i, k, "s"], hydro.q[i, k, "l"]
            Ks, Kl = hydro.K[i, "s"], hydro.K[i, "l"]
            parents = hrus.upslope[i]

            m.addConstr(
                YP[i, k] == ps + (pl - ps) * x[i],
                name=f"YP[{i},{k}]",
            )
            m.addConstr(
                YQ[i, k] == qs + (ql - qs) * x[i],
                name=f"YQ[{i},{k}]",
            )
            m.addConstr(
                R[i, k]
                == YP[i, k]
                - YQ[i, k]
                + gp.quicksum(YQ[j, k] + YG[j, k] for j in parents)
                - Ks
                - (Kl - Ks) * x[i],
                name=f"R[{i},{k}]",
            )
            # YG = max{0, R}
            m.addConstr(YG[i, k] >= R[i, k], name=f"YG_ge_R[{i},{k}]")
            m.addConstr(
                YG[i, k] <= R[i, k] - hydro.L[i, k] * (1 - delta[i, k]),
                name=f"YG_le_R_L[{i},{k}]",
            )
            m.addConstr(
                YG[i, k] <= hydro.U[i, k] * delta[i, k],
                name=f"YG_le_U[{i},{k}]",
            )
            m.addConstr(
                Delta[i, k]
                == YP[i, k]
                - YQ[i, k]
                + gp.quicksum(YQ[j, k] + YG[j, k] for j in parents)
                - YG[i, k],
                name=f"Delta[{i},{k}]",
            )

            # z-scaled copies (induction on topo order)
            m.addConstr(
                YP_hat[i, k] == ps * z + (pl - ps) * w[i],
                name=f"YP_hat[{i},{k}]",
            )
            m.addConstr(
                YQ_hat[i, k] == qs * z + (ql - qs) * w[i],
                name=f"YQ_hat[{i},{k}]",
            )
            m.addConstr(
                R_hat[i, k]
                == YP_hat[i, k]
                - YQ_hat[i, k]
                + gp.quicksum(YQ_hat[j, k] + YG_hat[j, k] for j in parents)
                - Ks * z
                - (Kl - Ks) * w[i],
                name=f"R_hat[{i},{k}]",
            )
            m.addConstr(YG_hat[i, k] >= R_hat[i, k], name=f"YG_hat_ge_R[{i},{k}]")
            m.addConstr(
                YG_hat[i, k]
                <= R_hat[i, k] - z_bar * hydro.L[i, k] * (1 - delta[i, k]),
                name=f"YG_hat_le_R_L[{i},{k}]",
            )
            m.addConstr(
                YG_hat[i, k] <= z_bar * hydro.U[i, k] * delta[i, k],
                name=f"YG_hat_le_U[{i},{k}]",
            )
            m.addConstr(
                Delta_hat[i, k]
                == YP_hat[i, k]
                - YQ_hat[i, k]
                + gp.quicksum(YQ_hat[j, k] + YG_hat[j, k] for j in parents)
                - YG_hat[i, k],
                name=f"Delta_hat[{i},{k}]",
            )
            m.addConstr(
                Delta_hat[i, k] >= hydro.H_lo[i, k],
                name=f"Delta_hat_lo[{i},{k}]",
            )
            m.addConstr(
                Delta_hat[i, k] <= hydro.H_hi[i, k],
                name=f"Delta_hat_hi[{i},{k}]",
            )

            # λ = x * Delta_hat  (general binary-continuous product)
            Hlo, Hhi = hydro.H_lo[i, k], hydro.H_hi[i, k]
            m.addConstr(lam[i, k] <= Hhi * x[i], name=f"lam_le_Hhi_x[{i},{k}]")
            m.addConstr(lam[i, k] >= Hlo * x[i], name=f"lam_ge_Hlo_x[{i},{k}]")
            m.addConstr(
                lam[i, k] <= Delta_hat[i, k] - Hlo * (1 - x[i]),
                name=f"lam_le_Dhat_Hlo[{i},{k}]",
            )
            m.addConstr(
                lam[i, k] >= Delta_hat[i, k] - Hhi * (1 - x[i]),
                name=f"lam_ge_Dhat_Hhi[{i},{k}]",
            )

    # volume conversion: depth inches → AF via h_i
    annual_recharge = gp.quicksum(
        rain.M[k] * hrus.h_af_per_inch[i] * Delta[i, k]
        for i in I
        for k in Kset
    )
    annual_rebate_volume = gp.quicksum(
        rain.M[k] * hrus.h_af_per_inch[i] * lam[i, k]
        for i in I
        for k in Kset
    )
    pumping = gp.quicksum(hrus.demand_af[i] * (1 - x[i]) for i in I)

    m.addConstr(V == pumping - annual_recharge, name="net_pumping")
    for idx, piece in enumerate(params.cost_pieces):
        m.addConstr(T >= piece.a * V + piece.b, name=f"cost_piece[{idx}]")

    for i in I:
        m.addConstr(
            fp
            * gp.quicksum(
                rain.M[k] * hrus.h_af_per_inch[i] * lam[i, k] for k in Kset
            )
            >= phi * hrus.opportunity_usd[i] * x[i],
            name=f"compensation[{i}]",
        )

    m.addConstr(x.sum() >= params.x_min, name="x_min")
    m.addConstr(x.sum() <= x_max, name="x_max")
    m.addConstr(
        gp.quicksum(hrus.fixed_cost[i] * x[i] for i in I) <= params.budget,
        name="budget",
    )
    m.addConstr(annual_recharge >= g_eff, name="recharge_target_g")
    if v_cap_eff is not None:
        m.addConstr(V <= v_cap_eff, name="max_water_sourcing_volume")

    m.setObjective(
        (fp - cp) * pumping - fp * annual_rebate_volume - T
    )

    # stash references for solution extraction
    m._renem = {
        "x": x,
        "z": z,
        "w": w,
        "delta": delta,
        "Delta": Delta,
        "Delta_hat": Delta_hat,
        "lam": lam,
        "V": V,
        "T": T,
        "YG": YG,
        "hrus": hrus,
        "rain": rain,
        "params": params,
        "x_max_effective": x_max,
        "g_effective": g_eff,
        "max_water_sourcing_volume_effective": v_cap_eff,
        "n_model": n_model,
        "n_basin": n_basin,
    }
    return m


def extract_solution(model: gp.Model) -> dict[str, Any]:
    ctx = model._renem
    hrus: HruData = ctx["hrus"]
    rain: RainfallData = ctx["rain"]
    params: ModelParams = ctx["params"]
    x = ctx["x"]
    z = ctx["z"]
    Delta = ctx["Delta"]
    lam = ctx["lam"]
    V = ctx["V"]
    T = ctx["T"]

    selected = [i for i in hrus.hru_ids if x[i].X > 0.5]
    annual_recharge = float(
        sum(
            rain.M[k] * hrus.h_af_per_inch[i] * Delta[i, k].X
            for i in hrus.hru_ids
            for k in rain.profile_ids
        )
    )
    annual_rebate_af = float(
        sum(
            rain.M[k] * hrus.h_af_per_inch[i] * lam[i, k].X
            for i in selected
            for k in rain.profile_ids
        )
    )
    rows = []
    for i in hrus.hru_ids:
        recharge_i = sum(
            rain.M[k] * hrus.h_af_per_inch[i] * Delta[i, k].X
            for k in rain.profile_ids
        )
        rebate_i = sum(
            rain.M[k] * hrus.h_af_per_inch[i] * lam[i, k].X
            for k in rain.profile_ids
        )
        rows.append(
            {
                "hru_id": i,
                "selected": int(x[i].X > 0.5),
                "eligible": int(hrus.eligible[i]),
                "demand_af": hrus.demand_af[i],
                "opportunity_usd": hrus.opportunity_usd[i],
                "annual_recharge_af": recharge_i,
                "annual_rebate_af": rebate_i,
                "rebate_usd": params.fp * rebate_i,
            }
        )

    return {
        "status": int(model.Status),
        "status_name": model.Status,
        "objective": float(model.ObjVal) if model.SolCount else None,
        "z": float(z.X) if model.SolCount else None,
        "n_selected": len(selected),
        "selected_hru_ids": selected,
        "V_af": float(V.X) if model.SolCount else None,
        "sourcing_cost": float(T.X) if model.SolCount else None,
        "annual_recharge_af": annual_recharge if model.SolCount else None,
        "annual_rebate_af": annual_rebate_af if model.SolCount else None,
        "g_basin": params.g,
        "g_effective": ctx.get("g_effective"),
        "max_water_sourcing_volume_basin": params.max_water_sourcing_volume,
        "max_water_sourcing_volume_effective": ctx.get(
            "max_water_sourcing_volume_effective"
        ),
        "x_max_effective": ctx.get("x_max_effective"),
        "n_model": ctx.get("n_model"),
        "n_basin": ctx.get("n_basin"),
        "hru_results": rows,
    }


def solve_instance(
    subset_csv: Path,
    patterns_csv: Path,
    vectors_csv: Path,
    demand_csv: Path | None,
    return_csv: Path | None,
    params: ModelParams,
    *,
    optimize: bool = True,
    max_hrus: int | None = None,
    profile_ids: list[int] | None = None,
) -> tuple[gp.Model, HydroParams, dict[str, Any] | None]:
    hrus = load_hru_table(subset_csv, demand_csv, return_csv, params)
    hrus = restrict_hrus(hrus, max_hrus)
    rain = load_rainfall(
        patterns_csv, vectors_csv, hrus.hru_ids, profile_ids=profile_ids
    )
    hydro = compute_hydro_params(hrus, rain, params)
    model = build_model(hrus, rain, hydro, params)
    solution = None
    if optimize:
        model.optimize()
        if model.SolCount:
            solution = extract_solution(model)
    return model, hydro, solution


def write_outputs(
    out_dir: Path,
    solution: dict[str, Any],
    params: ModelParams,
    subset_csv: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {k: v for k, v in solution.items() if k != "hru_results"}
    summary["params"] = params_to_dict(params)
    summary["subset_csv"] = str(subset_csv)
    (out_dir / "renem_solution_summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n"
    )
    pd.DataFrame(solution["hru_results"]).to_csv(
        out_dir / "renem_hru_results.csv", index=False
    )
    selected = [row for row in solution["hru_results"] if row["selected"]]
    pd.DataFrame(selected).to_csv(out_dir / "renem_selected_hrus.csv", index=False)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Solve the ReNeM location-and-rebate MILP with Gurobi"
    )
    parser.add_argument(
        "--subset",
        type=Path,
        default=DEFAULT_SUBSET / "hru_subset.csv",
        help="HRU subset CSV (with CN + flow columns)",
    )
    parser.add_argument(
        "--rainfall-dir",
        type=Path,
        default=DEFAULT_SUBSET / "prism_rainfall",
        help="directory with rainfall_patterns.csv and rainfall_pattern_vectors.csv",
    )
    parser.add_argument(
        "--demand",
        type=Path,
        default=(
            DEFAULT_EXPORTS
            / "dwr_gsa_pajaro"
            / "hru_120m"
            / "hru_120m_with_crop_demand_2025.csv"
        ),
    )
    parser.add_argument(
        "--return-csv",
        type=Path,
        default=(
            DEFAULT_EXPORTS
            / "dwr_gsa_pajaro"
            / "hru_120m"
            / "hru_120m_with_crop_return_2024.csv"
        ),
    )
    parser.add_argument(
        "--params",
        type=Path,
        help="JSON file overriding ModelParams (fp, cp, phi, budget, ...)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output directory (default: <subset-dir>/renem_solution)",
    )
    parser.add_argument(
        "--x-min",
        type=int,
        help="override minimum number of infiltration HRUs",
    )
    parser.add_argument(
        "--x-max",
        type=int,
        help="override maximum number of infiltration HRUs",
    )
    parser.add_argument(
        "--g",
        type=float,
        help=(
            "basin-level minimum recharge target g (AF/year); "
            "scaled to g * N_model / basin_hru_count"
        ),
    )
    parser.add_argument(
        "--basin-hru-count",
        type=int,
        help="full-basin HRU count used to scale g and V caps (default: 16000)",
    )
    parser.add_argument(
        "--opportunity-scale",
        type=float,
        help=(
            "optional sensitivity multiplier on pi_i_usd from crop_return.py "
            "(default 1.0; π_i is already max(land rent, 10%% × gross) × crop acres)"
        ),
    )
    parser.add_argument(
        "--phi",
        type=float,
        help="override minimum compensation ratio φ",
    )
    parser.add_argument(
        "--max-hrus",
        type=int,
        help=(
            "keep only the first N HRUs in topological order (induced "
            "subgraph). Use ~15–20 with a size-limited Gurobi license."
        ),
    )
    parser.add_argument(
        "--profile-ids",
        type=str,
        help="comma-separated precipitation profile ids to include (default: all)",
    )
    parser.add_argument(
        "--build-only",
        action="store_true",
        help="build the model and write an .lp file without optimizing",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    params = load_params(args.params)
    if args.x_min is not None:
        params.x_min = args.x_min
    if args.x_max is not None:
        params.x_max = args.x_max
    if args.g is not None:
        params.g = args.g
    if args.basin_hru_count is not None:
        params.basin_hru_count = args.basin_hru_count
    if args.opportunity_scale is not None:
        params.opportunity_scale = args.opportunity_scale
    if args.phi is not None:
        params.phi = args.phi

    patterns_csv = args.rainfall_dir / "rainfall_patterns.csv"
    vectors_csv = args.rainfall_dir / "rainfall_pattern_vectors.csv"
    out_dir = args.out or (args.subset.parent / "renem_solution")
    profile_ids = None
    if args.profile_ids:
        profile_ids = [
            int(part.strip())
            for part in args.profile_ids.split(",")
            if part.strip()
        ]

    model, _hydro, solution = solve_instance(
        args.subset,
        patterns_csv,
        vectors_csv,
        args.demand,
        args.return_csv,
        params,
        optimize=not args.build_only,
        max_hrus=args.max_hrus,
        profile_ids=profile_ids,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    lp_path = out_dir / "renem_model.lp"
    model.write(str(lp_path))
    print(f"Wrote {lp_path}")
    print(
        f"Model: {model.NumVars} vars ({model.NumBinVars} binary), "
        f"{model.NumConstrs} constrs"
    )

    if args.build_only:
        return

    if solution is None:
        print(f"No solution (status={model.Status})")
        return

    write_outputs(out_dir, solution, params, args.subset)
    print(f"Status: {model.Status}")
    print(f"Objective: {solution['objective']:.4f}")
    print(f"z: {solution['z']:.4f}")
    print(f"Selected HRUs: {solution['n_selected']}")
    print(
        f"g effective (AF): {solution['g_effective']:.4f} "
        f"(basin g={solution['g_basin']}, "
        f"N={solution['n_model']}/{solution['n_basin']})"
    )
    print(f"Annual recharge (AF): {solution['annual_recharge_af']:.4f}")
    print(f"Net pumping V (AF): {solution['V_af']:.4f}")
    if solution.get("max_water_sourcing_volume_effective") is not None:
        print(
            f"V cap effective (AF): "
            f"{solution['max_water_sourcing_volume_effective']:.4f}"
        )
    print(f"Wrote {out_dir / 'renem_solution_summary.json'}")
    print(f"Wrote {out_dir / 'renem_hru_results.csv'}")


if __name__ == "__main__":
    main()
