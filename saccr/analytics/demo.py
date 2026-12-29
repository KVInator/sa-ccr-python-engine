"""Deterministic fictional books generated from public market calibration summaries."""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from math import fsum, sqrt
from random import Random

from saccr.core.domain import (
    FxSnapshot,
    Margin,
    NettingTerms,
    OptionPeriod,
    Portfolio,
    PremiumPayment,
    Trade,
    require,
)
from saccr.reporting.io import LoadedPortfolio, parse_portfolio, portfolio_files

CALIBRATION = "dtcc_ecb_2026-12-04.json"
DEMO_SEED = 20261204
DEMO_COUNTERPARTIES = 64
DEMO_TRADES_PER_COUNTERPARTY = 64
CURRENCIES = ("USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF")
FX_PAIRS = (
    ("EUR", "USD"),
    ("GBP", "USD"),
    ("USD", "JPY"),
    ("AUD", "USD"),
    ("USD", "CAD"),
    ("USD", "CHF"),
    ("EUR", "GBP"),
    ("EUR", "JPY"),
    ("GBP", "JPY"),
)
COMMODITIES = (
    ("CRUDE_OIL", "energy", 70.0, False),
    ("NATURAL_GAS", "energy", 3.5, False),
    ("POWER", "energy", 48.0, True),
    ("SILVER", "metals", 34.0, False),
    ("COPPER", "metals", 4.5, False),
    ("WHEAT", "agriculture", 7.0, False),
    ("COFFEE", "agriculture", 2.3, False),
    ("FREIGHT", "other", 120.0, False),
)
EQUITIES = (
    ("STOCK_A", 45.0),
    ("STOCK_B", 150.0),
    ("STOCK_C", 220.0),
    ("STOCK_D", 95.0),
    ("STOCK_E", 65.0),
    ("STOCK_F", 180.0),
)
RATE_LEVELS = {
    "USD": 0.04,
    "EUR": 0.023,
    "GBP": 0.044,
    "JPY": 0.009,
    "AUD": 0.041,
    "CAD": 0.027,
    "CHF": 0.006,
}


@dataclass(frozen=True)
class DemoProduct:
    name: str
    family: str
    directions: tuple[str, str]
    weight: int
    option: bool = False


PRODUCT_MIX = (
    DemoProduct("irs", "rates", ("pay_fixed", "receive_fixed"), 30),
    DemoProduct("fx_forward", "fx", ("long_first", "short_first"), 24),
    DemoProduct("cds_index", "credit_index", ("buy_protection", "sell_protection"), 8),
    DemoProduct("equity_swap", "equity", ("long", "short"), 7),
    DemoProduct("commodity_swap", "commodity", ("long", "short"), 6),
    DemoProduct("swaption", "rates", ("buy", "sell"), 5, True),
    DemoProduct("fx_option", "fx", ("buy", "sell"), 4, True),
    DemoProduct("cds", "credit_single", ("buy_protection", "sell_protection"), 3),
    DemoProduct("equity_option", "equity", ("buy", "sell"), 3, True),
    DemoProduct("commodity_option", "commodity", ("buy", "sell"), 3, True),
    DemoProduct("basis_swap", "rates", ("receive_first", "pay_first"), 2),
    DemoProduct("fra", "rates", ("pay_fixed", "receive_fixed"), 2),
    DemoProduct("cap", "rates", ("buy", "sell"), 2, True),
    DemoProduct("floor", "rates", ("buy", "sell"), 2, True),
    DemoProduct("cds_option", "credit_single", ("buy", "sell"), 2, True),
    DemoProduct("cds_index_option", "credit_index", ("buy", "sell"), 2, True),
    DemoProduct("equity_index_swap", "equity", ("long", "short"), 2),
    DemoProduct("equity_index_option", "equity", ("buy", "sell"), 2, True),
    DemoProduct("digital_cash_option", "equity", ("buy", "sell"), 1, True),
    DemoProduct("cdo_tranche", "credit_index", ("buy_protection", "sell_protection"), 1),
    DemoProduct("nth_to_default", "credit_single", ("buy_protection", "sell_protection"), 1),
    DemoProduct("equity_forward", "equity", ("long", "short"), 1),
    DemoProduct("commodity_forward", "commodity", ("long", "short"), 1),
)


def _interpolate(values: list[float], random: Random) -> float:
    low = random.randrange(len(values) - 1)
    return random.uniform(values[low], values[low + 1])


class DemoGenerator:
    """Sample tenor bands and conditional size ranges without retaining trade-level observations."""

    def __init__(self, seed: int) -> None:
        raw = files("saccr").joinpath("data", CALIBRATION).read_text(encoding="utf-8")
        calibration = json.loads(raw)
        self.random = Random(seed)
        self.fx = FxSnapshot(
            date.fromisoformat(calibration["as_of"]),
            calibration["reporting_currency"],
            calibration["reporting_per_currency"],
        )
        self.distributions = calibration["families"]

    def _size_and_tenor(self, family: str) -> tuple[float, float]:
        bands = self.distributions[family]
        band = self.random.choices(bands, [b["count"] for b in bands])[0]
        return (
            _interpolate(band["usd_notional"], self.random),
            _interpolate(band["tenor_years"], self.random),
        )

    def _trade(
        self, spec: DemoProduct, number: int, counterparty: str, netting_set: str
    ) -> tuple[Trade, list[OptionPeriod]]:
        rng = self.random
        usd_notional, maturity = self._size_and_tenor(spec.family)
        product = spec.name
        direction = rng.choice(spec.directions)
        currencies = CURRENCIES if spec.family == "rates" else ("USD", "USD", "EUR", "GBP")
        currency = rng.choice(currencies)
        fx = self.fx.rates
        trade_id = f"T{number:07d}"
        mtm_scale = usd_notional * sqrt(min(maturity, 5.0))
        market_value = (1 if direction == "buy" else -1) * abs(rng.gauss(0, 0.006)) * mtm_scale
        if not spec.option:
            market_value = rng.gauss(0, 0.009) * mtm_scale
        fields = {
            "trade_id": trade_id,
            "counterparty_id": counterparty,
            "netting_set_id": netting_set,
            "product": product,
            "direction": direction,
            "market_value": round(market_value, 2),
            "maturity_years": maturity,
            "currency": currency,
        }
        periods: list[OptionPeriod] = []
        if spec.family in {"rates", "credit_single", "credit_index"}:
            fields.update(notional=usd_notional / fx[currency], start_years=0.0, end_years=maturity)
        if spec.family == "rates":
            periods = self._rates_terms(fields, RATE_LEVELS[currency], maturity)
        elif spec.family == "fx":
            self._fx_terms(fields, usd_notional)
        elif spec.family.startswith("credit"):
            self._credit_terms(fields, maturity, spec.family == "credit_index")
        elif spec.family == "equity":
            self._equity_terms(fields, usd_notional)
        else:
            self._commodity_terms(fields, usd_notional)
        return Trade(**fields), periods

    def _option_terms(self, fields: dict, price: float, expiry: float) -> None:
        fields.update(
            option_type=self.random.choice(("call", "put")),
            underlying=price,
            strike=price * self.random.uniform(0.88, 1.12),
            expiry_years=expiry,
        )

    def _rates_terms(self, fields: dict, price: float, maturity: float) -> list[OptionPeriod]:
        p = fields["product"]
        if p == "basis_swap":
            index = fields["currency"]
            fields["basis_first"], fields["basis_second"] = self.random.choice(
                [
                    (f"{index}_OIS", f"{index}_TERM_3M"),
                    (f"{index}_TERM_3M", f"{index}_TERM_6M"),
                    (f"{index}_TERM_6M", f"{index}_TERM_3M"),
                ]
            )
        elif p == "fra":
            start = max(0.05, min(maturity, 2.0))
            fields.update(start_years=start, end_years=start + 0.25, maturity_years=start)
        elif p == "swaption":
            expiry = max(0.05, min(0.2 * maturity, 3.0))
            end = expiry + max(maturity, 0.25)
            settlement = self.random.choice(("physical", "cash"))
            fields.update(
                start_years=expiry,
                end_years=end,
                settlement=settlement,
                maturity_years=expiry if settlement == "cash" else end,
            )
            self._option_terms(fields, price, expiry)
        elif p in {"cap", "floor"}:
            count = max(2, min(8, round(maturity * 2)))
            periods = [
                OptionPeriod(
                    fields["trade_id"],
                    0.25 + i * 0.5,
                    0.75 + i * 0.5,
                    0.75 + i * 0.5,
                    fields["notional"] * (1 - 0.04 * i),
                    price * (1 + i * 0.005),
                    price,
                )
                for i in range(count)
            ]
            fields.update(
                maturity_years=periods[-1].maturity_years,
                notional=None,
                start_years=None,
                end_years=None,
            )
            return periods
        return []

    def _fx_terms(self, fields: dict, usd_notional: float) -> None:
        first, second = self.random.choice(FX_PAIRS)
        if self.random.random() < 0.25:
            first, second = second, first
        rates = self.fx.rates
        price = rates[first] / rates[second]
        first_amount = usd_notional / rates[first]
        fields.update(
            currency=first,
            currency_2=second,
            notional=first_amount,
            notional_2=first_amount * price * self.random.uniform(0.985, 1.015),
        )
        if fields["product"] == "fx_option":
            self._option_terms(fields, price, fields["maturity_years"])

    def _credit_terms(self, fields: dict, maturity: float, index: bool) -> None:
        if index:
            grade = self.random.choice(("IG", "IG", "SG"))
            reference = f"CREDIT_INDEX_{grade}"
        else:
            entity = self.random.randrange(12)
            grade = ("AA", "A", "BBB", "BB")[entity % 4]
            reference = f"REFERENCE_{entity:02d}"
        fields.update(reference=reference, credit_grade=grade)
        product = fields["product"]
        if product in {"cds_option", "cds_index_option"}:
            expiry = min(0.75, max(0.025, maturity / 4))
            fields.update(
                start_years=expiry,
                end_years=expiry + maturity,
                maturity_years=expiry,
                settlement="cash",
            )
            self._option_terms(fields, 0.009 if grade in {"IG", "AA", "A"} else 0.023, expiry)
        elif product == "cdo_tranche":
            fields.update(attachment=0.03, detachment=0.07)
        elif product == "nth_to_default":
            fields.update(
                default_order=2, basket_size=100, reference="REFERENCE_BASKET", credit_grade="BBB"
            )

    def _equity_terms(self, fields: dict, usd_notional: float) -> None:
        product = fields["product"]
        reference, price = self.random.choice(EQUITIES)
        if "index" in product:
            reference, price = self.random.choice(
                (("EQUITY_INDEX_A", 4500.0), ("EQUITY_INDEX_B", 2500.0))
            )
        currency = fields["currency"]
        fields["reference"] = reference
        if product == "digital_cash_option":
            fields["cash_payout"] = usd_notional / self.fx.rates[currency] * 0.08
            self._option_terms(fields, price, fields["maturity_years"])
            return
        if product == "equity_swap" and self.random.random() < 0.12:
            price = 0.22
            fields["risk_factor"] = "volatility"
        fields.update(unit_price=price, quantity=usd_notional / (price * self.fx.rates[currency]))
        if product.endswith("option"):
            self._option_terms(fields, price, fields["maturity_years"])

    def _commodity_terms(self, fields: dict, usd_notional: float) -> None:
        ref, group, price, electricity = self.random.choice(COMMODITIES)
        fields.update(
            reference=ref,
            commodity_group=group,
            electricity=electricity,
            unit_price=price,
            quantity=usd_notional / (price * self.fx.rates[fields["currency"]]),
        )
        if fields["product"] == "commodity_option":
            self._option_terms(fields, price, fields["maturity_years"])

    @staticmethod
    def _terms(counterparty: str, netting_set: str, trades: list[Trade], case: int) -> NettingTerms:
        v = fsum(t.market_value for t in trades)
        gross = fsum(abs(t.market_value) for t in trades)
        margin = (
            Margin.TWO_WAY,
            Margin.NONE,
            Margin.TWO_WAY,
            Margin.BANK_POSTS,
            Margin.COUNTERPARTY_POSTS,
            Margin.NONE,
        )[case % 6]
        nica = (0.10 if case % 5 else -0.04) * gross
        if margin == Margin.NONE:
            return NettingTerms(counterparty, netting_set, True, nica=nica)
        if margin == Margin.BANK_POSTS:
            return NettingTerms(
                counterparty, netting_set, True, margin, vm=min(v, 0.0) * 0.8, nica=nica
            )
        threshold = (0.55 if case % 11 == 0 else 0.012) * gross
        vm = (0.9 * max(abs(v) - threshold, 0.0)) * (1 if v >= 0 else -1)
        if margin == Margin.COUNTERPARTY_POSTS:
            vm = max(vm, 0.0)
        return NettingTerms(
            counterparty,
            netting_set,
            True,
            margin,
            vm=vm,
            nica=nica,
            threshold=threshold,
            minimum_transfer=0.001 * gross,
            remargin_days=5 if case % 4 == 2 else 1,
            hard_to_replace=case % 9 == 2,
            qualifying_disputes=3 if case % 13 == 2 else 0,
        )

    def generate(self, counterparties: int, trades_per_counterparty: int) -> Portfolio:
        require(
            counterparties > 0 and trades_per_counterparty >= 8,
            "demo requires at least one counterparty and eight trades per counterparty",
        )
        trades: list[Trade] = []
        terms: list[NettingTerms] = []
        periods: list[OptionPeriod] = []
        premiums: list[PremiumPayment] = []
        for cp_index in range(counterparties):
            cp = f"CP{cp_index + 1:04d}"
            grouped: dict[str, list[Trade]] = defaultdict(list)
            for i in range(trades_per_counterparty):
                n = cp_index * trades_per_counterparty + i + 1
                set_id = f"{cp}-{'B' if cp_index % 4 == 0 and i % 2 else 'A'}"
                if cp_index == 0 and i < 2:
                    special, payment = self._standalone(n, cp, f"{cp}-S{i + 1}", i)
                    trades.append(special)
                    terms.append(NettingTerms(cp, special.netting_set_id, False))
                    premiums.append(payment)
                    continue

                if cp_index == 0 and i - 2 < len(PRODUCT_MIX):
                    product = PRODUCT_MIX[i - 2]
                else:
                    product = self.random.choices(PRODUCT_MIX, [row.weight for row in PRODUCT_MIX])[
                        0
                    ]
                trade, legs = self._trade(product, n, cp, set_id)
                trades.append(trade)
                grouped[set_id].append(trade)
                periods.extend(legs)
            terms.extend(
                self._terms(cp, key, rows, cp_index + i)
                for i, (key, rows) in enumerate(sorted(grouped.items()))
            )
        return Portfolio(self.fx, tuple(trades), tuple(terms), tuple(periods), tuple(premiums))

    @staticmethod
    def _standalone(number: int, cp: str, set_id: str, case: int) -> tuple[Trade, PremiumPayment]:
        tid = f"T{number:07d}"
        if case == 0:
            trade = Trade(
                tid,
                cp,
                set_id,
                "equity_option",
                "sell",
                -2000.0,
                0.5,
                "USD",
                reference="STOCK_A",
                quantity=1300,
                unit_price=45,
                option_type="call",
                underlying=45,
                strike=47,
                expiry_years=0.5,
                premium_treatment="sold_option_zero",
                remaining_payment_obligation=False,
            )
            return trade, PremiumPayment(tid, 2000.0, True)
        trade = Trade(
            tid,
            cp,
            set_id,
            "cds",
            "sell_protection",
            3000.0,
            3.0,
            "USD",
            notional=12e6,
            start_years=0,
            end_years=3,
            reference="REFERENCE_05",
            credit_grade="A",
            premium_treatment="protection_seller_cap",
        )
        return trade, PremiumPayment(tid, 15000.0, False)


def generate_demo(seed: int, counterparties: int, trades_per_counterparty: int) -> Portfolio:
    """Produce fictional books using a fixed public DTCC/ECB calibration."""
    return DemoGenerator(seed).generate(counterparties, trades_per_counterparty)


def demo_source(
    seed: int = DEMO_SEED,
    counterparties: int = DEMO_COUNTERPARTIES,
    trades_per_counterparty: int = DEMO_TRADES_PER_COUNTERPARTY,
) -> LoadedPortfolio:
    """Load the same generated input bytes as a demo written and read by the CLI."""
    return parse_portfolio(
        portfolio_files(generate_demo(seed, counterparties, trades_per_counterparty))
    )
