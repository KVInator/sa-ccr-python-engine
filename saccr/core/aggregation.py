"""Calculate effective notionals and aggregate eligible hedges."""

from collections import defaultdict
from dataclasses import dataclass, replace
from math import fsum, hypot, isfinite, sqrt

from saccr.core import rules
from saccr.core.domain import (
    Asset,
    require,
)
from saccr.core.trades import HedgeKey, TradeExposure


@dataclass(frozen=True)
class SubsetExposure:
    hedge: HedgeKey
    subset: str
    effective_notional: float
    supervisory_factor: float
    signed_addon: float
    correlation: float | None


@dataclass(frozen=True)
class HedgeExposure:
    key: HedgeKey
    addon: float


@dataclass(frozen=True)
class AddonRisk:
    trades: tuple[TradeExposure, ...]
    subsets: tuple[SubsetExposure, ...]
    hedges: tuple[HedgeExposure, ...]
    asset_addons: tuple[tuple[Asset, float], ...]
    addon: float


def addon_risk(components: list[TradeExposure], mpor_days: int | None) -> AddonRisk:
    trades = []
    for row in components:
        factor = rules.maturity_factor(row.maturity_years, mpor_days)
        effective = row.effective_notional * factor
        digital = row.digital
        if digital is not None:
            ceiling = digital.effective_notional_ceiling
            digital = replace(digital, uncapped_effective_notional=effective)
            effective = max(-ceiling, min(ceiling, effective))
        require(isfinite(effective), f"{row.trade_id}: effective notional overflow")
        trades.append(
            replace(row, maturity_factor=factor, effective_notional=effective, digital=digital)
        )
    subsets, hedges = _aggregate(trades)
    asset_addons = tuple(
        (asset, fsum(hedge.addon for hedge in hedges if hedge.key.asset == asset))
        for asset in Asset
    )
    addon = fsum(value for _, value in asset_addons)
    return AddonRisk(tuple(trades), subsets, hedges, asset_addons, addon)


def _aggregate(
    trades: list[TradeExposure],
) -> tuple[tuple[SubsetExposure, ...], tuple[HedgeExposure, ...]]:
    groups: dict[tuple[HedgeKey, str], list[TradeExposure]] = defaultdict(list)
    by_hedge: dict[HedgeKey, list[SubsetExposure]] = defaultdict(list)
    for trade in trades:
        groups[trade.risk.hedge, trade.risk.subset].append(trade)
    for (hedge, subset), rows in sorted(groups.items()):
        categories = {row.risk.category for row in rows}
        require(len(categories) == 1, f"{hedge.group}/{subset}: inconsistent classification")
        risk = rows[0].risk
        effective = fsum(row.effective_notional for row in rows)
        by_hedge[hedge].append(
            SubsetExposure(
                hedge, subset, effective, risk.factor, effective * risk.factor, risk.correlation
            )
        )
    return (
        tuple(row for rows in by_hedge.values() for row in rows),
        tuple(HedgeExposure(key, _hedge_addon(key, rows)) for key, rows in by_hedge.items()),
    )


def _hedge_addon(key: HedgeKey, rows: list[SubsetExposure]) -> float:
    if key.asset == Asset.RATES:
        amounts = {row.subset: row.signed_addon for row in rows}
        scale = max(abs(value) for value in amounts.values())
        if scale == 0:
            return 0.0
        first, second, third = (amounts.get(bucket, 0.0) / scale for bucket in ("1", "2", "3"))
        return scale * sqrt(
            fsum(
                (
                    first**2,
                    second**2,
                    third**2,
                    1.4 * first * second,
                    1.4 * second * third,
                    0.6 * first * third,
                )
            )
        )
    if key.asset == Asset.FX:
        return abs(rows[0].signed_addon)
    systematic = fsum(row.correlation * row.signed_addon for row in rows)
    idiosyncratic = [sqrt(1 - row.correlation**2) * row.signed_addon for row in rows]
    return hypot(systematic, *idiosyncratic)
