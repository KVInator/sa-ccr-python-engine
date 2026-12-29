"""Run the unmodified comparison modules from a pinned Git object in a temporary directory."""

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

REVISION = "d76684070423486a99d17268dc5b9863f31f8fc3"
MODULES = (
    "CSA.py",
    "Trade.py",
    "IRD.py",
    "Credit.py",
    "Commodity.py",
    "CalcAddon.py",
    "supervisory_factors.csv",
)


def external_trade(t: dict):
    from Commodity import Commodity
    from Credit import CreditIndex, CreditSingle
    from IRD import IRDSwap, IRDSwaption

    product = t["product"]
    args = dict(
        MtM=t["market_value"],
        Currency=t["currency"],
        Si=t["start_years"] or 0,
        Ei=t["end_years"] or t["maturity_years"],
        BuySell="Buy"
        if t["direction"] in ("pay_fixed", "buy", "buy_protection", "long")
        else "Sell",
    )
    if product == "commodity_forward":
        return Commodity(
            **args,
            Notional=t["unit_price"] * t["quantity"],
            SubClass=t["commodity_group"].title(),
            commodity_type=t["reference"],
        )
    args["Notional"] = t["notional"]
    if product == "irs":
        return IRDSwap(**args)
    if product == "swaption":
        return IRDSwaption(
            **args,
            OptionType=t["option_type"].title(),
            UnderlyingPrice=t["underlying"],
            StrikePrice=t["strike"],
        )
    credit = {"cds": CreditSingle, "cds_index": CreditIndex}
    return credit[product](**args, SubClass=t["credit_grade"], RefEntity=t["reference"])


def external_run(case: dict) -> dict:
    import CalcAddon as ref
    from CSA import CSA

    trades = [external_trade(t) for t in case["trades"]]
    terms = case["terms"]
    csa = mf = None
    if terms["margin"] == "two_way":
        csa = CSA(
            thres_cpty=terms["threshold"],
            MTA_cpty=terms["minimum_transfer"],
            IM_cpty=terms["nica"],
            remargin_freq=terms["remargin_days"],
        )
        mf = csa.CalcMF()
    rc = ref.CalcRC(trades, csa, terms["vm"] + terms["nica"])
    addon = ref.CalcAddon(trades, mf)
    pfe = ref.CalcPFE(rc["V_C"], addon)
    values = {
        "unsecured": rc["V_C"],
        "rc": rc["RC"],
        "addon": addon,
        "multiplier": pfe / addon,
        "pfe": pfe,
        "ead": ref.CalcEAD(rc["RC"], pfe),
    }
    for raw, t in zip(case["trades"], trades):
        key = raw["trade_id"]
        values.update(
            {
                f"{key}.adjusted": t.AdjNotional,
                f"{key}.delta": ref.TradeSupervDelta(t),
                f"{key}.mf": mf or t.MaturityFactor,
                f"{key}.effective": ref.SingleTradeAddon(t, mf),
            }
        )
    return {"sha256": case["sha256"], "values": values}


def capture(repo: Path) -> dict:
    from saccr.validation.benchmark_cases import benchmark_cases

    inputs = {}
    for case in benchmark_cases():
        p = case.portfolio
        if p.collateral or any(rate != 1 for rate in p.fx.rates.values()):
            raise ValueError("Adapter requires USD equivalents and scalar balances")
        (terms,) = p.netting_sets
        inputs[case.name] = dict(
            sha256=case.digest, trades=[asdict(t) for t in p.trades], terms=asdict(terms)
        )
    with TemporaryDirectory() as tmp:
        for name in MODULES:
            data = subprocess.check_output(
                [
                    "git",
                    "--no-replace-objects",
                    "-C",
                    str(repo),
                    "cat-file",
                    "blob",
                    f"{REVISION}:{name}",
                ]
            )
            (Path(tmp) / name).write_bytes(data)
        shutil.copyfile(__file__, Path(tmp) / "adapter.py")
        process = subprocess.run(
            [sys.executable, "-B", "adapter.py", "--worker"],
            cwd=tmp,
            input=json.dumps(inputs),
            text=True,
            capture_output=True,
        )
        if process.returncode:
            raise RuntimeError(process.stderr)
        return {"revision": REVISION, "cases": json.loads(process.stdout)}


def main() -> None:
    if sys.argv[1:] == ["--worker"]:
        json.dump(
            {k: external_run(v) for k, v in json.load(sys.stdin).items()},
            sys.stdout,
            allow_nan=False,
        )
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = capture(args.repository)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"Captured {len(result['cases'])} cases from {REVISION}")


if __name__ == "__main__":
    main()
