#!/usr/bin/env python3
"""EXP-E: Build a temporary Chroma store with one corpus component removed, run two benchmarks.

Inspect ``scripts/build_vector_store.py`` for stock layout:
  - ``hs_codes``          — legacy schedule JSONs under ``data/hs_codes/``
  - ``hs_codes_full``      — extended rows + ``indian_context`` / ``search_text`` (``data/hs_codes_full/``)
  - ``cbic_rulings``       — JSON CBIC advance ruling texts (``data/cbic_rulings/``)

DGFT / trade-language: **not** ingested as its own Chroma collection. The script
``build_indian_trade_language.py`` writes ``data/indian_trade_language.json`` for
analytics; glossary-style retail language for RAG primarily lives inside
``hs_codes_full`` via ``indian_context`` plus ``search_text`` synthesis.

Removal modes:
  - ``cbic``     — skip ``ingest_cbic_rulings`` (collection empty/absent CBIC precedent channel)
  - ``glossary`` — rebuild ``hs_codes_full`` with ``omit_indian_context=True`` (drops indian_context
                   and disables precomposed ``search_text`` so craft register text never enters embeddings)
  - ``dgft``     — informational only in v1 (no DGFT Chroma slice to delete); prints a warning and
                   builds the **stock** store (use for documentation / future hook)

Starts an **ephemeral uvicorn** on ``--ephemeral-port`` with ``VECTOR_STORE_PATH`` set to the temp
store (default). Pass ``--base-url`` explicitly to attach to an already-running server instead.

Example:
  python3 scripts/ablation_corpus.py --remove cbic --ephemeral-port 9417

Stable external server (glossary corpus on disk, uvicorn reused across benchmarks):

  python3 scripts/ablation_corpus.py --remove glossary --prepare-only \\
    --chroma-dir data/eval/_ablation_chroma_no_glossary
  VECTOR_STORE_PATH=$PWD/data/eval/_ablation_chroma_no_glossary \\
    python3 -m uvicorn src.main:app --host 127.0.0.1 --port 8000

  python3 scripts/ablation_corpus.py --benchmark-only \\
    --base-url http://127.0.0.1:8000 \\
    --fixture data/eval/benchmark_india_v1.json \\
    --output data/eval/ablation_corpus_runs/results_ablation_no_glossary_d2c.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import get_settings
from src.rag.vector_store import (
    ingest_cbic_rulings,
    ingest_hs_full_jsons,
    ingest_hs_jsons,
)


def build_ablation_store(persist: Path, remove: str) -> None:
    settings = get_settings()
    hs_dir = settings.data_dir / "hs_codes"
    hs_full_dir = settings.data_dir / "hs_codes_full"
    cbic_dir = settings.data_dir / "cbic_rulings"

    if persist.exists():
        shutil.rmtree(persist)
    persist.mkdir(parents=True, exist_ok=True)

    n_legacy = ingest_hs_jsons(hs_dir, persist, reset=True)
    omit_ctx = remove == "glossary"
    n_full = 0
    if hs_full_dir.is_dir():
        n_full = ingest_hs_full_jsons(
            hs_full_dir,
            persist,
            reset=True,
            omit_indian_context=omit_ctx,
        )
    n_cbic = 0
    if remove != "cbic" and cbic_dir.is_dir():
        n_cbic = ingest_cbic_rulings(cbic_dir, persist, reset=True)

    print(
        json.dumps(
            {
                "persist": str(persist),
                "remove": remove,
                "hs_codes_legacy_docs": n_legacy,
                "hs_codes_full_docs": n_full,
                "cbic_docs": n_cbic,
                "omit_indian_context": omit_ctx,
            },
            indent=2,
        )
    )


def _wait_http(url: str, timeout_sec: float = 120.0) -> None:
    import time
    import urllib.request

    t0 = time.time()
    while time.time() - t0 < timeout_sec:
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError(f"Landed failed to bind at {url} within {timeout_sec}s")


def run_one_benchmark(
    *,
    fixture: Path,
    base_url: str,
    out_path: Path,
    delay: float,
) -> dict[str, object]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "run_benchmark.py"),
        "--system",
        "landed",
        "--base-url",
        base_url,
        "--fixture",
        str(fixture),
        "--delay",
        str(delay),
        "-o",
        str(out_path),
    ]
    subprocess.run(cmd, cwd=str(ROOT), env=env, check=True)
    return json.loads(out_path.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remove", choices=["cbic", "glossary", "dgft"])
    ap.add_argument(
        "--base-url",
        default=None,
        help="Use an existing API (omit to spawn ephemeral uvicorn on --ephemeral-port).",
    )
    ap.add_argument(
        "--ephemeral-port",
        type=int,
        default=9417,
        help="Port for embedded uvicorn when --base-url is not set.",
    )
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument(
        "--fixture-d2c",
        type=Path,
        default=ROOT / "data/eval/benchmark_india_v1.json",
    )
    ap.add_argument(
        "--fixture-atlas",
        type=Path,
        default=ROOT / "data/eval/benchmark_atlas_india_origin.json",
    )
    ap.add_argument(
        "--results-dir",
        type=Path,
        default=ROOT / "data/eval/ablation_corpus_runs",
    )
    ap.add_argument(
        "--chroma-dir",
        type=Path,
        default=None,
        help="Persistent Chroma dir for --prepare-only.",
    )
    ap.add_argument(
        "--prepare-only",
        action="store_true",
        help="Only build ingest into --chroma-dir (no benchmarks). Pair with VECTOR_STORE_PATH on uvicorn.",
    )
    ap.add_argument(
        "--benchmark-only",
        action="store_true",
        help="Only run run_benchmark vs --base-url (no ingest); requires --fixture and --output.",
    )
    ap.add_argument(
        "--fixture",
        type=Path,
        default=None,
        help="Single fixture JSON (requires --benchmark-only and --output).",
    )
    ap.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Benchmark JSON destination (requires --benchmark-only and --fixture).",
    )
    args = ap.parse_args()

    if not args.remove and not args.benchmark_only:
        ap.error("--remove is required unless using --benchmark-only")

    if args.benchmark_only:
        if not args.base_url:
            print("ERROR: --benchmark-only requires --base-url.", file=sys.stderr)
            return 2
        if args.fixture is None or args.output is None:
            print("ERROR: --benchmark-only requires --fixture and --output.", file=sys.stderr)
            return 2
        try:
            run_one_benchmark(
                fixture=args.fixture.resolve(),
                base_url=args.base_url,
                out_path=args.output.resolve(),
                delay=args.delay,
            )
            print(f"[benchmark-only] Saved {args.output}")
        except subprocess.CalledProcessError as e:
            print(f"Benchmark subprocess failed ({e}).", file=sys.stderr)
            return e.returncode or 1
        return 0

    if args.prepare_only:
        if not args.remove:
            print("ERROR: --prepare-only requires --remove.", file=sys.stderr)
            return 2
        if args.chroma_dir is None:
            print("ERROR: --prepare-only requires --chroma-dir.", file=sys.stderr)
            return 2
        ch = args.chroma_dir.resolve()
        build_ablation_store(ch, args.remove)
        print(f"[prepare-only] Chroma stored at {ch} — export VECTOR_STORE_PATH={ch}")
        return 0

    if args.base_url is not None:
        print(
            "ERROR: With --base-url start uvicorn separately (VECTOR_STORE_PATH=...\n)"
            "  Use --prepare-only --chroma-dir ... then:\n"
            "  VECTOR_STORE_PATH=... uvicorn ...\n"
            "  Then run --benchmark-only --fixture ... --output ... repeatedly.",
            file=sys.stderr,
        )
        return 2

    if args.fixture is not None or args.output is not None:
        print("ERROR: --fixture/--output require --benchmark-only.", file=sys.stderr)
        return 2

    if args.remove == "dgft":
        print(
            "[ablation_corpus] No dedicated DGFT vectors in build_vector_store.py — "
            "building STANDARD store as placeholder. Tie DGFT narratives to indian_trade_language.json offline.",
            file=sys.stderr,
        )

    tmp = Path(tempfile.mkdtemp(prefix="landed_ablation_chroma_"))
    persist = tmp / "chroma_db"
    build_ablation_store(persist, args.remove)

    args.results_dir.mkdir(parents=True, exist_ok=True)
    tag = args.remove
    out_d2c = args.results_dir / f"results_ablation_no_{tag}_d2c.json"
    out_atlas = args.results_dir / f"results_ablation_no_{tag}_atlas_india.json"

    base_url: str | None = args.base_url
    proc: subprocess.Popen | None = None
    if args.base_url is None:
        srv_env = os.environ.copy()
        srv_env["VECTOR_STORE_PATH"] = str(persist)
        srv_env["PYTHONPATH"] = str(ROOT)
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "src.main:app",
                "--port",
                str(args.ephemeral_port),
                "--host",
                "127.0.0.1",
            ],
            cwd=str(ROOT),
            env=srv_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        base_url = f"http://127.0.0.1:{args.ephemeral_port}"
        try:
            _wait_http(base_url.rstrip("/") + "/docs")
        except Exception:
            proc.terminate()
            raise

    assert base_url is not None

    try:
        d2c = run_one_benchmark(
            fixture=args.fixture_d2c,
            base_url=base_url,
            out_path=out_d2c,
            delay=args.delay,
        )
        atlas = run_one_benchmark(
            fixture=args.fixture_atlas,
            base_url=base_url,
            out_path=out_atlas,
            delay=args.delay,
        )
    except subprocess.CalledProcessError as e:
        print(f"Benchmark subprocess failed ({e}).", file=sys.stderr)
        return e.returncode or 1
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()

    def pct(doc: dict) -> float:
        return float(doc.get("summary", {}).get("overall", {}).get("pct", 0.0))

    print(
        "\n=== Acc-4 summary ===",
        f"Remove={tag}",
        f"India D2C ({args.fixture_d2c.name}): {pct(d2c):.1f}%",
        f"India CBP ({args.fixture_atlas.name}): {pct(atlas):.1f}%",
        sep="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
