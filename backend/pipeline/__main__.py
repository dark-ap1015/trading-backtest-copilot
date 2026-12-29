"""Use the AI pipeline from the command line.

    python -m backend.pipeline build-sandbox      prepare the E2B sandbox, once
    python -m backend.pipeline examples           check how Claude reads 15 example strategies
    python -m backend.pipeline try "..." --preset topstep-50k --commission 2.50
"""

import argparse
import json
import sys
import time

from backend.db import SessionLocal
from backend.engine.profiles import all_presets
from backend.engine.trades import Costs
from backend.pipeline import PipelineError
from backend.pipeline.examples import EXAMPLES
from backend.pipeline.llm import Usage
from backend.pipeline.parser import Answer, parse_strategy
from backend.pipeline.run import Job, Progress, check_job, execute
from backend.pipeline.sandbox import build_template
from backend.private_use import data_problem
from backend.settings import settings


def show_usage(usage: Usage) -> None:
    print(f"\nTokens used: {usage.input_tokens:,} in, {usage.output_tokens:,} out")


def examples(_args) -> int:
    usage, wrong = Usage(), 0
    for name, description, accepted in EXAMPLES:
        try:
            parsed = parse_strategy(description, [], usage)
            status, detail = parsed.status, parsed.message
        except PipelineError as e:
            status, detail = "error", str(e)
        ok = status in accepted
        wrong += not ok
        print(f"{'OK   ' if ok else 'WRONG'} {name}: {status}. {detail}")
    print(f"\n{len(EXAMPLES) - wrong} of {len(EXAMPLES)} read as expected")
    show_usage(usage)
    return 1 if wrong else 0


def try_strategy(args) -> int:
    progress = Progress(on_stage=lambda stage: print(f"  {time.strftime('%H:%M:%S')} {stage.replace('_', ' ')}"))
    answers: list[Answer] = []
    while True:
        parsed = parse_strategy(args.description, answers, progress.usage)
        print(f"\n{parsed.message}")
        for item in parsed.unsupported:
            print(f"  Can't test: {item.item}. {item.reason}" + (f" Instead: {item.alternative}" if item.alternative else ""))
        if parsed.status != "needs_answers" or len(answers) >= 12:
            break
        for q in parsed.questions:
            reply = input(f"\n{q.question} ({' / '.join(q.options)}): ").strip()
            answers.append(Answer(question=q.question, answer=reply or "Use a common default"))
    if parsed.status != "ready":
        show_usage(progress.usage)
        return 1

    spec = parsed.spec
    print("\nRules we understood")
    for key, value in spec.model_dump(exclude={"assumptions"}).items():
        if value is not None:
            print(f"  {key}: {value}")
    for assumed in spec.assumptions:
        print(f"  Assumed, {assumed.field}: {assumed.text}")
    if input("\nIs this right? Type yes to run it: ").strip().lower() not in ("y", "yes"):
        return 1

    job = Job(
        spec, all_presets()[args.preset], Costs(commission_cents=round(args.commission * 100)), settings.market_data_source
    )
    with SessionLocal() as db:
        if problem := data_problem(db, job.source):
            raise PipelineError(problem)
    check_job(job)
    done = execute(job, progress)
    if done.result["synthetic"]:
        print("\nSYNTHETIC DATA: random prices. This result means nothing about real trading.")
    shown = {k: v for k, v in done.result.items() if k not in ("trades", "groups", "example_account")}
    print(json.dumps(shown | {"breach": done.result["example_account"]["breach"], "review": done.review}, indent=2))
    if args.show_code:
        print(f"\n{done.code}")
    show_usage(progress.usage)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m backend.pipeline", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(required=True)
    commands.add_parser("build-sandbox").set_defaults(run=lambda _args: build_template() or 0)
    commands.add_parser("examples").set_defaults(run=examples)
    one = commands.add_parser("try")
    one.add_argument("description")
    one.add_argument("--preset", choices=list(all_presets()), required=True)
    one.add_argument("--commission", type=float, required=True, help="dollars per contract, per side")
    one.add_argument("--show-code", action="store_true")
    one.set_defaults(run=try_strategy)
    args = parser.parse_args()
    try:
        return args.run(args)
    except PipelineError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
