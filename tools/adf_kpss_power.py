"""Measure ADF/KPSS-only power on an exact AR(1) spread.

This is the calibration behind the half-life ceiling decision. It is deliberately
not the full screening funnel: no correlation, EG, BH or OU stages are applied,
so the result answers only "can ADF/KPSS see a stationary spread of this
half-life with 180 observations?". The end-to-end funnel power is lower and is
reported separately in docs/studies/stability-2026-11-28.md.

Run:
    ./.tools/uv run python tools/adf_kpss_power.py --reps 1000
"""

from __future__ import annotations

import argparse

import numpy as np

from pares.stats.stationarity import stationarity


def _ar1(rng: np.random.Generator, *, phi: float, size: int, burn: int) -> np.ndarray:
    shocks = rng.normal(0.0, 1.0, size=size + burn)
    series = np.empty(size + burn)
    series[0] = shocks[0] / np.sqrt(1.0 - phi * phi)
    for index in range(1, size + burn):
        series[index] = phi * series[index - 1] + shocks[index]
    return series[burn:]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261128)
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--burn", type=int, default=500)
    parser.add_argument(
        "--half-lives",
        default="1,2,4,5,8,30",
        help="Comma-separated AR(1) half-lives in days.",
    )
    args = parser.parse_args()
    if args.reps <= 0 or args.days < 20:
        raise SystemExit("--reps must be positive and --days at least 20")

    rng = np.random.default_rng(args.seed)
    print(
        f"ADF/KPSS-only · AR(1) exacto · n={args.days} · {args.reps} reps · "
        f"seed {args.seed}"
    )
    print("| half-life | phi | pase conjunto |")
    print("|---:|---:|---:|")
    for raw in args.half_lives.split(","):
        half_life = float(raw)
        if half_life <= 0:
            raise SystemExit("half-lives must be positive")
        phi = 0.5 ** (1.0 / half_life)
        passed = 0
        for _ in range(args.reps):
            spread = _ar1(rng, phi=phi, size=args.days, burn=args.burn)
            result = stationarity(spread)
            passed += int(result.adf_p < 0.05 and result.kpss_p > 0.05)
        print(f"| {half_life:g} d | {phi:.6f} | {passed}/{args.reps} = {passed / args.reps:.1%} |")


if __name__ == "__main__":
    main()
