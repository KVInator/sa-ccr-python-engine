"""Shared exposure tables for the dashboard, notebook and sensitivity report."""

from collections import defaultdict
from math import fsum

from saccr.analytics.scenarios import ScenarioRun
from saccr.core.domain import Asset
from saccr.core.engine import Exposure, NettingSetExposure
from saccr.core.rules import ALPHA
from saccr.reporting.report import Record, counterparty_rows


def ranked_counterparties(run: ScenarioRun) -> list[Record]:
    rows = sorted(counterparty_rows(run.results), key=lambda row: -row["final_ead"])
    total = run.ead
    return [
        {"rank": rank, **row, "ead_share": row["final_ead"] / total if total else None}
        for rank, row in enumerate(rows, 1)
    ]


def asset_addon_rows(run: ScenarioRun) -> list[Record]:
    by_asset: dict[Asset, list[float]] = defaultdict(list)
    for row in run.results:
        for asset, amount in row.exposure.asset_addons:
            by_asset[asset].append(amount)
    return [
        {"asset_class": asset.value, "addon": fsum(amounts)} for asset, amounts in by_asset.items()
    ]


def scenario_rows(
    runs: tuple[ScenarioRun, ...], *, netting_set_id: str | None = None
) -> list[Record]:
    rows: list[Record] = []
    base_ead = 0.0
    for run in runs:
        exposure = [
            row for row in run.results if netting_set_id in (None, row.terms.netting_set_id)
        ]
        final_ead = fsum(row.ead for row in exposure)
        pre_cap = fsum(row.exposure.ead for row in exposure)
        if not rows:
            base_ead = final_ead
        change = final_ead - base_ead
        rows.append(
            {
                "case": run.scenario.label,
                "assumption": run.assumption,
                "replacement_cost": fsum(row.exposure.replacement_cost for row in exposure),
                "pfe": fsum(row.exposure.pfe for row in exposure),
                "ead_before_caps": pre_cap,
                "cap_adjustment": fsum(row.ead - row.exposure.ead for row in exposure),
                "final_ead": final_ead,
                "ead_change": change,
                "ead_change_rate": change / base_ead if base_ead else None,
                "binding_unmargined_caps": sum(
                    row.binding_cap == "unmargined_ead" for row in exposure
                ),
            }
        )
    return rows


def exposure_bridge(row: NettingSetExposure) -> list[Record]:
    exposure = row.exposure
    rc = ALPHA * exposure.replacement_cost
    return [
        {"step": "α × RC", "start": 0.0, "end": rc, "kind": "Component"},
        {"step": "α × PFE", "start": rc, "end": exposure.ead, "kind": "Component"},
        {"step": "Pre-cap EAD", "start": 0.0, "end": exposure.ead, "kind": "Subtotal"},
        {"step": "Cap adjustment", "start": exposure.ead, "end": row.ead, "kind": "Adjustment"},
        {"step": "Final EAD", "start": 0.0, "end": row.ead, "kind": "Total"},
    ]


def collateral_bridge(exposure: Exposure) -> list[Record]:
    """Reconcile signed gross collateral, haircut effects and excluded positions."""
    items = exposure.collateral_value.items
    gross = fsum(item.signed_gross for item in items)
    haircut = fsum(-abs(item.signed_gross) * item.applied_haircut for item in items)
    after_haircuts = fsum((gross, haircut))
    return [
        {"step": "Signed gross", "start": 0.0, "end": gross, "kind": "Subtotal"},
        {"step": "Haircuts", "start": gross, "end": after_haircuts, "kind": "Adjustment"},
        {
            "step": "Segregation",
            "start": after_haircuts,
            "end": exposure.collateral,
            "kind": "Adjustment",
        },
        {"step": "Net collateral", "start": 0.0, "end": exposure.collateral, "kind": "Total"},
    ]


def collateral_comparison_columns(currency: str) -> dict[str, str]:
    return {
        "case": "Collateral",
        "gross": f"Gross ({currency})",
        "haircut": "Applied haircut",
        "recognised": f"Recognised ({currency})",
        "replacement_cost": f"RC ({currency})",
        "pfe": f"PFE ({currency})",
        "final_ead": f"Final EAD ({currency})",
        "ead_change": f"Change from cash ({currency})",
    }


def collateral_item_columns(currency: str) -> dict[str, str]:
    return {
        "exposure_view": "Exposure view",
        "collateral_id": "Position",
        "kind": "Kind",
        "direction": "Direction",
        "purpose": "Purpose",
        "currency": "Collateral currency",
        "exposure_currency": "Exposure currency",
        "signed_gross": f"Signed gross ({currency})",
        "haircut_days": "Scaling horizon (bd)",
        "security_haircut_10d": "Security haircut (10 bd)",
        "fx_haircut_10d": "FX haircut (10 bd)",
        "applied_haircut": "Applied haircut",
        "treatment": "Treatment",
        "signed_adjusted": f"Signed recognised ({currency})",
    }
