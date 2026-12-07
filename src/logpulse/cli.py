"""`python -m logpulse list | datasets verify | day1 | demo`."""
from __future__ import annotations

import argparse
import traceback
from pathlib import Path
from typing import Optional

from .agent import run_dataset
from .config import Config, load_config
from .datasets import is_sample_only, show, verify
from .discover import KNOWN_DATASETS, ROLES, canonical_name, discover, missing
from .formats import FORMATS, preferred_for
from .parse import parse_time_slice
from .report import write_day1


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--raw-dir")
    common.add_argument("--processed-dir")
    common.add_argument("--reports-dir")
    common.add_argument("--config", help="JSON file overriding any Config field")

    parser = argparse.ArgumentParser(prog="logpulse", description="LogPulse Day 1 agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", parents=[common], help="show found and missing datasets")
    data = sub.add_parser("datasets", parents=[common], help="check datasets, write manifest")
    data.add_argument("action", choices=["verify"])
    run = sub.add_parser("day1", parents=[common], help="run the pipeline")
    run.add_argument("--dataset", default="all")
    run.add_argument("--max-lines", type=int, help="default 1,000,000; 0 means no limit")
    run.add_argument("--sample-every", type=int)
    run.add_argument("--time-slice", help="START:END (ISO times, epoch, or line percentages)")
    run.add_argument("--assume-year", type=int)
    run.add_argument("--llm", action="store_true",
                     help="write the narrative with an LLM (sends evidence lines to the API)")
    run.add_argument("--force", action="store_true")
    run.add_argument("--chunk-size", type=int, dest="chunk_rows")
    sub.add_parser("demo", help="end-to-end run on generated SYNTHETIC data")
    full = sub.add_parser("analyze", parents=[common], help="run the multi-agent analysis graph")
    full.add_argument("--dataset", default="all")
    full.add_argument("--force", action="store_true", help="re-parse from raw logs")
    full.add_argument("--llm", action="store_true", help="allow an LLM to polish wording")
    full.add_argument("--ask", help="a question for the Advisor Agent")
    full.add_argument("--max-lines", type=int, help="default 0: every line")
    full.add_argument("--chunk-size", type=int, help="rows per chunk, default 50,000")
    live = sub.add_parser("stream", parents=[common], help="replay held-out data as a stream")
    live.add_argument("--dataset", default="OpenStack")
    live.add_argument("--speed", type=float, default=0.0,
                      help="windows per second (1, 10, 100); 0 = as fast as possible")
    live.add_argument("--limit", type=int, help="stop after this many events")
    ask = sub.add_parser("advisor", parents=[common], help="ask the Advisor questions")
    ask.add_argument("--dataset", default="OpenStack")
    ask.add_argument("--llm", action="store_true", help="let an LLM classify and word")
    ask.add_argument("question", nargs="*", help="without one, an interactive prompt opens")
    return parser


def cmd_advisor(cfg: Config, args: argparse.Namespace) -> int:
    from . import advisor

    store = advisor.Store(cfg.reports_dir, cfg.processed_dir)
    if args.dataset not in store.datasets():
        print(f"{args.dataset} is not analysed. Run: python -m logpulse analyze --dataset {args.dataset}")
        return 1
    context: dict = {}
    questions = [" ".join(args.question)] if args.question else iter(
        lambda: input("\nask> ").strip(), "")
    try:
        for question in questions:
            answer = advisor.ask(question, args.dataset, store, context, use_llm=args.llm)
            context = answer["context"]
            print(f"\nQ: {question}\n{answer['answer']}")
            for c in answer["citations"]:
                print(f"  [{c['artifact']}] {c['ref']}")
            print("trace: " + " | ".join(f"{t['step']}: {t['detail']}" for t in answer["trace"]))
    except (EOFError, KeyboardInterrupt):
        print()
    return 0


def cmd_list(cfg: Config) -> int:
    found = discover(cfg.raw_dir)
    verified = {f.name: f.verified for f in FORMATS}
    print(f"Datasets under {cfg.raw_dir}/\n")
    print(f"{'dataset':<14}{'status':<10}{'role':<11}{'files':>6}{'size MB':>10}  parser")
    for name in KNOWN_DATASETS + sorted(set(found) - set(KNOWN_DATASETS)):
        ds = found.get(name)
        role = ROLES.get(name, "")
        parsers = ", ".join(f"{p}{'' if verified[p] else ' (unverified)'}"
                            for p in preferred_for(name)) or "auto-detect"
        if ds and ds.files:
            size = sum(p.stat().st_size for p in ds.files) / 1e6
            status = "sample" if is_sample_only(ds) else "found"
            print(f"{name:<14}{status:<10}{role:<11}{len(ds.files):>6}{size:>10.1f}  {parsers}")
        elif ds:
            print(f"{name:<14}{'archived':<10}{role:<11}{'':>6}{'':>10}  extract: "
                  f"{', '.join(p.name for p in ds.archives)}")
        else:
            print(f"{name:<14}{'missing':<10}{role:<11}{'':>6}{'':>10}  {parsers}")
    present = len([d for d in found.values() if d.files])
    print(f"\n{present} found, {len(missing(found))} of {len(KNOWN_DATASETS)} known missing. "
          f"Put files in {cfg.raw_dir}/<DatasetName>/")
    return 0


def cmd_day1(cfg: Config, wanted: str) -> int:
    parse_time_slice(cfg.time_slice)  # fail fast on a bad value
    found = discover(cfg.raw_dir)
    if wanted == "all":
        names = [n for n, ds in found.items() if ds.files]
        absent = missing(found)
        if absent:
            print(f"Skipping missing datasets: {', '.join(absent)}")
        if not names:
            print(f"Nothing to analyse: no log files under {cfg.raw_dir}/<DatasetName>/")
            return 0
    else:
        name = canonical_name(wanted)
        if name not in found or not found[name].files:
            print(f"Dataset {name} not found. Put its files in {cfg.raw_dir}/{name}/")
            return 1
        names = [name]
    failed = []
    for name in names:
        try:
            run_dataset(name, cfg)
        except Exception as error:  # one broken dataset must not stop the others
            failed.append(name)
            print(f"[{name}] FAILED: {type(error).__name__}: {error}")
            traceback.print_exc()
    path = write_day1(Path(cfg.reports_dir), missing(found))
    if path:
        print(f"\nCross-dataset summary: {path}")
    if failed:
        print(f"Failed datasets: {', '.join(failed)}")
    return 1 if failed else 0


def cmd_analyze(cfg: Config, args: argparse.Namespace) -> int:
    from .agents.supervisor import run_analysis
    from .state import AnalysisState

    found = discover(cfg.raw_dir)
    cached = {p.parent.name for p in Path(cfg.reports_dir).glob("*/summary.json")}
    if args.dataset == "all":
        names = sorted(n for n in found if found[n].files) or sorted(cached)
    else:
        names = [canonical_name(args.dataset)]
        if names[0] not in cached and not (names[0] in found and found[names[0]].files):
            print(f"Dataset {names[0]} not found. Put its files in {cfg.raw_dir}/{names[0]}/")
            return 1
    failed = []
    for name in names:
        print(f"== analyze {name}")
        state = AnalysisState(name, cfg.raw_dir, cfg.processed_dir, cfg.reports_dir,
                              force=args.force, use_llm=args.llm, question=args.ask,
                              max_lines=args.max_lines or 0,
                              chunk_rows=args.chunk_size or 50_000)
        try:
            state = run_analysis(state)
        except Exception as error:  # one broken dataset must not stop the others
            failed.append(name)
            print(f"[{name}] FAILED: {type(error).__name__}: {error}")
            traceback.print_exc()
            continue
        print(f"trace: {state.reports / 'agent_trace.md'}")
        if state.query:
            print(f"\nQ: {args.ask}\n{state.query.answer}")
    return 1 if failed else 0


def cmd_demo() -> int:
    from .synthetic import write_demo

    raw = Path("data/processed/synthetic_demo_raw")
    write_demo(raw)
    cfg = Config(raw_dir=str(raw), processed_dir="data/processed/synthetic_demo",
                 reports_dir="reports/synthetic_demo", force=True)
    print("SYNTHETIC DEMO: all data below is generated, not real logs.")
    return cmd_day1(cfg, "all")


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "demo":
        return cmd_demo()
    overrides = {k: getattr(args, k, None) for k in
                 ("raw_dir", "processed_dir", "reports_dir", "max_lines", "sample_every",
                  "time_slice", "assume_year", "chunk_rows")}
    overrides["use_llm"] = True if getattr(args, "llm", False) else None
    overrides["force"] = True if getattr(args, "force", False) else None
    try:
        cfg = load_config(args.config, overrides)
        if args.command == "datasets":
            show(verify(cfg.raw_dir))
            return 0
        if args.command == "analyze":
            return cmd_analyze(cfg, args)
        if args.command == "advisor":
            return cmd_advisor(cfg, args)
        if args.command == "stream":
            from .stream import replay

            replay(Path(cfg.reports_dir), Path(cfg.processed_dir), args.dataset, args.speed,
                   args.limit)
            return 0
        return cmd_list(cfg) if args.command == "list" else cmd_day1(cfg, args.dataset)
    except (ValueError, OSError) as error:
        print(f"error: {error}")
        return 2
