"""Komut satırı: `dtqlab run pilot`, `dtqlab status`, `dtqlab analyze`."""

import argparse
import json
from collections import Counter
from pathlib import Path

RESULTS = Path("results")


def main() -> None:
    parser = argparse.ArgumentParser(prog="dtqlab", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="bir deney planını kaldığı yerden yürütür")
    run.add_argument("plan", choices=["pilot", "main", "visibility", "backlog", "retry", "race"])
    run.add_argument("--limit", type=int, help="yalnız ilk N koşu (deneme amaçlı)")
    run.add_argument("--out", type=Path, default=RESULTS)
    commands.add_parser("status", help="planların tamamlanma durumunu gösterir")
    analyze = commands.add_parser("analyze", help="ham verilerden tablo ve grafikleri yeniden üretir")
    analyze.add_argument("--results", type=Path, default=RESULTS, help="çözümlenecek ölçüm klasörü")
    args = parser.parse_args()
    {"run": _run, "status": _status, "analyze": _analyze}[args.command](args)


def _run(args: argparse.Namespace) -> None:
    from dtqlab.db.connection import apply_schema
    from dtqlab.harness.campaign import run_plan
    from dtqlab.harness.plans import PLANS

    apply_schema()
    plan = PLANS[args.plan]()[: args.limit]
    totals = run_plan(plan, args.out / args.plan)
    print(json.dumps(totals, ensure_ascii=False))


def _status(_: argparse.Namespace) -> None:
    from dtqlab.harness.campaign import Checkpoint
    from dtqlab.harness.plans import PLANS

    for name, build in PLANS.items():
        entries = Checkpoint(RESULTS / name / "checkpoint.jsonl").entries
        counts = Counter(e["valid"] for e in entries)
        print(f"{name:<11} plan {len(build()):>4}  geçerli {counts[True]:>4}  geçersiz {counts[False]:>3}")


def _analyze(args: argparse.Namespace) -> None:
    from dtqlab.analysis.report import build_report

    # Başka bir ölçümün çıktıları kendi klasöründe kalır, makalenin değerlerini ezmez.
    paper = Path("makale") if args.results == RESULTS else args.results / "makale"
    build_report(args.results, paper)


if __name__ == "__main__":
    main()
