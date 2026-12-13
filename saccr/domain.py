"""Validated inputs for the Basel calculation. Currency amounts use bank perspective."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from math import fsum, isfinite
from types import MappingProxyType


class InputError(ValueError):
    """An input falls outside the supported contract."""


class Asset(str, Enum):
    RATES = "interest_rate"
    FX = "fx"
    CREDIT = "credit"
    EQUITY = "equity"
    COMMODITY = "commodity"


class Margin(str, Enum):
    NONE = "none"
    TWO_WAY = "two_way"
    COUNTERPARTY_POSTS = "counterparty_posts"
    BANK_POSTS = "bank_posts"

    @property
    def is_margined(self) -> bool:
        return self in (Margin.TWO_WAY, Margin.COUNTERPARTY_POSTS)


@dataclass(frozen=True)
class ProductSpec:
    asset: Asset
    directions: frozenset[str]
    form: str = "linear"
    is_index: bool = False


def spec(asset: Asset, directions: str, form: str = "linear", index: bool = False) -> ProductSpec:
    return ProductSpec(asset, frozenset(directions.split()), form, index)


PRODUCTS: Mapping[str, ProductSpec] = MappingProxyType(
    {
        "irs": spec(Asset.RATES, "pay_fixed receive_fixed"),
        "basis_swap": spec(Asset.RATES, "receive_first pay_first"),
        "fra": spec(Asset.RATES, "pay_fixed receive_fixed"),
        "swaption": spec(Asset.RATES, "buy sell", "option"),
        "cap": spec(Asset.RATES, "buy sell", "scheduled"),
        "floor": spec(Asset.RATES, "buy sell", "scheduled"),
        "fx_forward": spec(Asset.FX, "long_first short_first"),
        "fx_option": spec(Asset.FX, "buy sell", "option"),
        "cds": spec(Asset.CREDIT, "buy_protection sell_protection"),
        "cds_index": spec(Asset.CREDIT, "buy_protection sell_protection", index=True),
        "cds_option": spec(Asset.CREDIT, "buy sell", "option"),
        "cds_index_option": spec(Asset.CREDIT, "buy sell", "option", index=True),
        "cdo_tranche": spec(Asset.CREDIT, "buy_protection sell_protection", "tranche", index=True),
        "nth_to_default": spec(Asset.CREDIT, "buy_protection sell_protection", "tranche"),
        "equity_forward": spec(Asset.EQUITY, "long short"),
        "equity_swap": spec(Asset.EQUITY, "long short"),
        "equity_index_swap": spec(Asset.EQUITY, "long short", index=True),
        "equity_option": spec(Asset.EQUITY, "buy sell", "option"),
        "equity_index_option": spec(Asset.EQUITY, "buy sell", "option", index=True),
        "digital_asset_option": spec(Asset.EQUITY, "buy sell", "asset_digital"),
        "digital_cash_option": spec(Asset.EQUITY, "buy sell", "digital"),
        "commodity_forward": spec(Asset.COMMODITY, "long short"),
        "commodity_swap": spec(Asset.COMMODITY, "long short"),
        "commodity_option": spec(Asset.COMMODITY, "buy sell", "option"),
    }
)
SINGLE_NAME_RATINGS = frozenset({"AAA", "AA", "A", "BBB", "BB", "B", "CCC"})
INDEX_GRADES = frozenset({"IG", "SG"})
COMMODITY_GROUPS = frozenset({"energy", "metals", "agriculture", "other"})
PREMIUM_TREATMENTS = frozenset({"sold_option_zero", "protection_seller_cap"})


def require(condition: bool, message: str) -> None:
    if not condition:
        raise InputError(message)


def currency_code(value: str) -> bool:
    return len(value) == 3 and value.isascii() and value.isalpha() and value.isupper()


def positive(value: float | None) -> bool:
    return value is not None and isfinite(value) and value > 0


def time_window(start: float | None, end: float | None) -> bool:
    return (
        start is not None
        and end is not None
        and isfinite(start)
        and isfinite(end)
        and 0 <= start < end
    )


@dataclass(frozen=True)
class FxSnapshot:
    """Reporting-currency units per unit of quoted currency on a single date."""

    as_of: date
    reporting_currency: str
    rates: Mapping[str, float]

    def __post_init__(self) -> None:
        require(type(self.as_of) is date, "valuation date is required")
        require(currency_code(self.reporting_currency), "invalid reporting currency")
        require(
            self.rates.get(self.reporting_currency) == 1.0,
            "reporting currency must be present at rate 1",
        )
        for currency, rate in self.rates.items():
            require(currency_code(currency) and positive(rate), f"invalid FX rate for {currency}")
        object.__setattr__(self, "rates", MappingProxyType(dict(self.rates)))

    def to_reporting(self, amount: float, currency: str) -> float:
        if currency not in self.rates:
            raise InputError(f"no {self.reporting_currency} conversion rate for {currency}")
        converted = amount * self.rates[currency]
        require(isfinite(converted), f"conversion overflow for {currency}")
        return converted


@dataclass(frozen=True)
class NettingTerms:
    counterparty_id: str
    netting_set_id: str
    enforceable_netting: bool
    margin: Margin = Margin.NONE
    vm: float = 0.0
    nica: float = 0.0
    threshold: float = 0.0
    minimum_transfer: float = 0.0
    estimated_mpor_days: int = 10
    remargin_days: int = 1
    hard_to_replace: bool = False
    qualifying_disputes: int = 0
    exposure_currency: str | None = None

    def __post_init__(self) -> None:
        require(
            bool(self.counterparty_id.strip() and self.netting_set_id.strip()),
            "counterparty and netting set identifiers are required",
        )
        require(isinstance(self.margin, Margin), "invalid margin arrangement")
        require(
            self.exposure_currency is None or currency_code(self.exposure_currency),
            "invalid exposure_currency",
        )
        require(
            type(self.enforceable_netting) is bool and type(self.hard_to_replace) is bool,
            "netting and replacement flags must be boolean",
        )
        require(
            all(isfinite(x) for x in (self.vm, self.nica, self.threshold, self.minimum_transfer)),
            "cash terms must be finite",
        )
        require(
            self.threshold >= 0 and self.minimum_transfer >= 0,
            "threshold and minimum transfer must be non-negative",
        )
        require(self.margin != Margin.NONE or self.vm == 0, "no VM without a margin agreement")
        require(
            self.margin != Margin.COUNTERPARTY_POSTS or self.vm >= 0,
            "counterparty-only VM cannot be negative",
        )
        require(self.margin != Margin.BANK_POSTS or self.vm <= 0, "bank-only VM cannot be positive")
        require(
            self.margin.is_margined or (self.threshold == self.minimum_transfer == 0),
            "threshold and minimum transfer require counterparty VM",
        )
        require(
            all(
                type(x) is int
                for x in (self.estimated_mpor_days, self.remargin_days, self.qualifying_disputes)
            ),
            "MPOR inputs must be integer business days and counts",
        )
        require(
            self.estimated_mpor_days > 0
            and self.remargin_days > 0
            and self.qualifying_disputes >= 0,
            "invalid MPOR inputs",
        )

    @property
    def collateral(self) -> float:
        return self.vm + self.nica


@dataclass(frozen=True)
class Trade:
    trade_id: str
    counterparty_id: str
    netting_set_id: str
    product: str
    direction: str
    market_value: float
    maturity_years: float
    currency: str
    notional: float | None = None
    start_years: float | None = None
    end_years: float | None = None
    currency_2: str | None = None
    notional_2: float | None = None
    reference: str | None = None
    credit_grade: str | None = None
    commodity_group: str | None = None
    electricity: bool = False
    basis_first: str | None = None
    basis_second: str | None = None
    risk_factor: str = "spot"
    quantity: float | None = None
    unit_price: float | None = None
    option_type: str | None = None
    underlying: float | None = None
    strike: float | None = None
    expiry_years: float | None = None
    settlement: str | None = None
    cash_payout: float | None = None
    attachment: float | None = None
    detachment: float | None = None
    default_order: int | None = None
    basket_size: int | None = None
    premium_treatment: str | None = None
    remaining_payment_obligation: bool | None = None
    exercise_style: str | None = None

    @property
    def spec(self) -> ProductSpec:
        return PRODUCTS[self.product]

    @property
    def asset(self) -> Asset:
        return self.spec.asset

    def __post_init__(self) -> None:
        require(
            all(x.strip() for x in (self.trade_id, self.counterparty_id, self.netting_set_id)),
            "trade, counterparty and netting set identifiers are required",
        )
        require(self.product in PRODUCTS, f"unsupported product {self.product!r}")
        require(
            self.direction in self.spec.directions,
            f"{self.product} direction must be one of {', '.join(sorted(self.spec.directions))}",
        )
        require(
            isfinite(self.market_value) and positive(self.maturity_years),
            "market value must be finite and maturity must be positive",
        )
        require(currency_code(self.currency), "currency must be an uppercase three-letter code")
        if self.exercise_style is not None:
            require(
                self.spec.form == "option"
                and (
                    self.exercise_style == "european"
                    or (self.exercise_style == "bermudan" and self.product == "swaption")
                    or (
                        self.exercise_style in {"american", "bermudan", "asian"}
                        and self.asset in {Asset.FX, Asset.EQUITY, Asset.COMMODITY}
                        and self.risk_factor == "spot"
                    )
                ),
                f"{self.product}: unsupported exercise style {self.exercise_style!r}",
            )
        self._validate_risk_factors()
        if self.spec.form in {"option", "digital", "asset_digital"}:
            self._validate_option()
        else:
            require(
                all(
                    x is None
                    for x in (
                        self.option_type,
                        self.underlying,
                        self.strike,
                        self.expiry_years,
                        self.settlement,
                    )
                ),
                "single-option inputs require a vanilla or digital option",
            )
        require(
            self.spec.form == "digital" or self.cash_payout is None,
            "cash payout is only used for a cash digital",
        )
        if self.spec.form == "tranche":
            self._validate_tranche()
        require(
            self.premium_treatment is None or self.premium_treatment in PREMIUM_TREATMENTS,
            "unsupported premium treatment",
        )

    def _validate_risk_factors(self) -> None:
        if self.asset in {Asset.RATES, Asset.CREDIT} and self.spec.form != "scheduled":
            require(time_window(self.start_years, self.end_years), "require 0 ≤ S < E")
            require(
                positive(self.notional)
                or (
                    self.notional is None
                    and self.product in {"irs", "basis_swap", "cds", "cds_index"}
                ),
                "notional must be positive",
            )
            if self.spec.form in {"linear", "tranche"}:
                valid_maturity = self.maturity_years == self.end_years
                if self.product == "fra":
                    valid_maturity = valid_maturity or self.maturity_years == self.start_years
                require(valid_maturity, "maturity must equal the supported settlement date")
        if self.product == "basis_swap":
            require(
                bool(
                    self.basis_first and self.basis_second and self.basis_first != self.basis_second
                ),
                "basis swap requires two distinct rate indices",
            )
        else:
            require(
                self.basis_first is None and self.basis_second is None,
                "two basis indices require a basis swap",
            )
        if self.asset == Asset.FX:
            require(
                self.currency_2 is not None
                and currency_code(self.currency_2)
                and self.currency != self.currency_2,
                "FX trade requires two distinct currencies",
            )
            require(
                positive(self.notional) and positive(self.notional_2),
                "FX trade requires both positive leg notionals",
            )
        else:
            require(
                self.currency_2 is None and self.notional_2 is None,
                "a second currency leg requires an FX trade",
            )
        if self.asset in {Asset.EQUITY, Asset.COMMODITY, Asset.CREDIT}:
            require(bool(self.reference and self.reference.strip()), "reference is required")
        if self.asset == Asset.CREDIT:
            grades = INDEX_GRADES if self.spec.is_index else SINGLE_NAME_RATINGS
            require(self.credit_grade in grades, "invalid credit grade for the reference type")
        if self.asset == Asset.COMMODITY:
            require(self.commodity_group in COMMODITY_GROUPS, "invalid commodity group")
            require(
                not self.electricity or self.commodity_group == "energy",
                "electricity belongs to the energy hedging set",
            )
        require(
            self.risk_factor == "spot"
            or (
                self.asset in {Asset.EQUITY, Asset.COMMODITY}
                and self.risk_factor in {"volatility", "variance"}
                and self.spec.form != "digital"
            ),
            "unsupported volatility or variance mapping",
        )
        if self.asset in {Asset.EQUITY, Asset.COMMODITY} and self.spec.form != "digital":
            require(
                positive(self.quantity) and positive(self.unit_price),
                "quantity and unit price must be positive",
            )

    def _validate_option(self) -> None:
        require(self.option_type in {"call", "put"}, "option type must be call or put")
        require(
            self.underlying is not None
            and isfinite(self.underlying)
            and self.strike is not None
            and isfinite(self.strike),
            "option underlying and strike must be finite",
        )
        require(
            self.expiry_years is not None
            and isfinite(self.expiry_years)
            and self.expiry_years >= 0,
            "option expiry must be non-negative",
        )
        if self.asset in {Asset.RATES, Asset.CREDIT}:
            if self.exercise_style == "bermudan":
                require(
                    self.start_years < self.expiry_years < self.end_years,
                    "Bermudan swaption requires earliest exercise < latest exercise < swap end",
                )
            else:
                require(
                    self.expiry_years == self.start_years,
                    "option expiry must equal underlying start",
                )
            require(self.settlement in {"cash", "physical"}, "option settlement is required")
            maturity = self.expiry_years if self.settlement == "cash" else self.end_years
        else:
            require(self.settlement in {None, "cash"}, "only cash-settled expiry is supported")
            maturity = self.expiry_years
        require(self.maturity_years == maturity, "maturity does not match option settlement")
        if self.spec.form == "asset_digital":
            require(
                self.risk_factor == "spot"
                and positive(self.strike)
                and self.underlying == self.unit_price,
                "asset digital requires a positive strike and one consistent share price",
            )
        if self.spec.form == "digital":
            require(
                positive(self.cash_payout) and positive(self.strike),
                "cash digital requires a positive payout and strike",
            )

    def _validate_tranche(self) -> None:
        if self.product == "nth_to_default":
            require(
                type(self.default_order) is int
                and type(self.basket_size) is int
                and 1 <= self.default_order <= self.basket_size,
                "require 1 ≤ default order ≤ basket size",
            )
            require(
                self.attachment is None and self.detachment is None,
                "nth-to-default boundaries are derived from default order and basket size",
            )
        else:
            require(
                self.attachment is not None
                and self.detachment is not None
                and 0 <= self.attachment < self.detachment <= 1,
                "require 0 ≤ attachment < detachment ≤ 1",
            )


@dataclass(frozen=True)
class NotionalPeriod:
    trade_id: str
    start_years: float
    end_years: float
    notional: float

    def __post_init__(self) -> None:
        require(
            time_window(self.start_years, self.end_years) and positive(self.notional),
            f"{self.trade_id}: invalid notional period",
        )


@dataclass(frozen=True)
class NotionalSchedule:
    periods: tuple[NotionalPeriod, ...]

    @classmethod
    def for_trade(cls, trade: Trade, rows: list[NotionalPeriod]) -> NotionalSchedule:
        ordered = tuple(sorted(rows, key=lambda p: p.start_years))
        require(
            bool(ordered)
            and ordered[0].start_years == trade.start_years
            and ordered[-1].end_years == trade.end_years
            and all(a.end_years == b.start_years for a, b in zip(ordered, ordered[1:])),
            f"{trade.trade_id}: notional schedule must cover S to E without gaps or overlaps",
        )
        return cls(ordered)

    def weight(self, row: NotionalPeriod) -> float:
        return (row.end_years - row.start_years) / (
            self.periods[-1].end_years - self.periods[0].start_years
        )

    @property
    def average(self) -> float:
        return fsum(p.notional * self.weight(p) for p in self.periods)


@dataclass(frozen=True)
class OptionPeriod:
    trade_id: str
    start_years: float
    end_years: float
    maturity_years: float
    notional: float
    underlying: float
    strike: float

    def __post_init__(self) -> None:
        require(time_window(self.start_years, self.end_years), "invalid cap/floor period")
        require(
            self.maturity_years >= self.end_years and isfinite(self.maturity_years),
            "caplet or floorlet must settle at or after period end",
        )
        require(
            positive(self.notional) and isfinite(self.underlying) and isfinite(self.strike),
            "invalid caplet or floorlet notional, underlying or strike",
        )


@dataclass(frozen=True)
class PremiumPayment:
    trade_id: str
    amount: float
    paid: bool

    def __post_init__(self) -> None:
        require(positive(self.amount), "premium amount must be positive")
        require(type(self.paid) is bool, "premium payment status must be boolean")


SOVEREIGN_RATINGS = (
    ("AAA", "AA+", "AA", "AA-"),
    ("A+", "A", "A-", "BBB+", "BBB", "BBB-"),
    ("BB+", "BB", "BB-"),
)


@dataclass(frozen=True)
class CollateralPosition:
    collateral_id: str
    netting_set_id: str
    currency: str
    direction: str
    purpose: str
    market_value: float
    segregated: bool = False
    kind: str = "cash"
    issuer: str | None = None
    rating: str | None = None
    residual_maturity_years: float | None = None

    def __post_init__(self) -> None:
        require(bool(self.collateral_id.strip()), "collateral_id is required")
        require(bool(self.netting_set_id.strip()), "netting_set_id is required")
        require(currency_code(self.currency), "invalid collateral currency")
        require(self.direction in ("received", "posted"), "direction must be received or posted")
        require(self.purpose in ("vm", "independent"), "purpose must be vm or independent")
        require(
            isfinite(self.market_value) and self.market_value >= 0,
            "invalid collateral market_value",
        )
        require(type(self.segregated) is bool, "segregated must be boolean")
        require(not self.segregated or self.purpose == "independent", "segregation applies to ICA")
        require(self.kind in ("cash", "sovereign_bond"), "kind must be cash or sovereign_bond")
        if self.kind == "cash":
            require(
                self.issuer is self.rating is self.residual_maturity_years is None,
                "cash cannot have bond terms",
            )
        else:
            require(bool(self.issuer and self.issuer.strip()), "sovereign bond issuer is required")
            require(
                any(self.rating in bucket for bucket in SOVEREIGN_RATINGS),
                "sovereign bond rating must be from AAA to BB-",
            )
            require(
                positive(self.residual_maturity_years), "positive bond residual maturity required"
            )


@dataclass(frozen=True)
class ExerciseDate:
    trade_id: str
    exercise_years: float

    def __post_init__(self) -> None:
        require(
            isfinite(self.exercise_years) and self.exercise_years >= 0,
            f"{self.trade_id}: invalid exercise time",
        )


@dataclass(frozen=True)
class Portfolio:
    fx: FxSnapshot
    trades: tuple[Trade, ...]
    netting_sets: tuple[NettingTerms, ...]
    option_periods: tuple[OptionPeriod, ...] = ()
    premium_payments: tuple[PremiumPayment, ...] = ()
    rate_shifts: Mapping[str, float] = field(default_factory=dict)
    collateral: tuple[CollateralPosition, ...] = ()
    notional_periods: tuple[NotionalPeriod, ...] = ()
    exercise_dates: tuple[ExerciseDate, ...] = ()
    schedules: Mapping[str, NotionalSchedule] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._validate_exercise_dates()
        variable = {
            t.trade_id: t
            for t in self.trades
            if t.product in {"irs", "basis_swap", "cds", "cds_index"} and t.notional is None
        }
        grouped = {key: [] for key in variable}
        for row in self.notional_periods:
            require(
                row.trade_id in variable,
                f"{row.trade_id}: schedule requires a supported trade with blank notional",
            )
            grouped[row.trade_id].append(row)
        schedules = {
            key: NotionalSchedule.for_trade(t, grouped[key]) for key, t in variable.items()
        }
        object.__setattr__(self, "schedules", MappingProxyType(schedules))
        for currency, shift in self.rate_shifts.items():
            require(
                currency_code(currency) and isfinite(shift) and shift >= 0,
                f"invalid rate shift for {currency}",
            )
        object.__setattr__(self, "rate_shifts", MappingProxyType(dict(self.rate_shifts)))

    def _validate_exercise_dates(self) -> None:
        options = {t.trade_id: t for t in self.trades if t.exercise_style == "bermudan"}
        dates = {key: [] for key in options}
        for row in self.exercise_dates:
            require(
                row.trade_id in dates, f"{row.trade_id}: exercise dates require a Bermudan option"
            )
            dates[row.trade_id].append(row.exercise_years)
        for key, trade in options.items():
            times = sorted(dates[key])
            require(
                len(times) >= 2
                and len(set(times)) == len(times)
                and times[-1] == trade.expiry_years,
                f"{key}: require distinct Bermudan dates ending at expiry",
            )
            if trade.product == "swaption":
                require(
                    times[0] == trade.start_years, f"{key}: first exercise must equal swap start"
                )
