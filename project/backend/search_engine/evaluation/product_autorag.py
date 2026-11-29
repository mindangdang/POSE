"""Official Legacy Evaluator trial, isolated from API dependencies.

Run with .venv-autorag/bin/python -m project.backend.search_engine.evaluation.product_autorag.
"""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path

from project.backend.search_engine.evaluation.product_dataset import (
    DATASET_VERSION,
    cases,
)
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.representation import product_text
from project.backend.search_engine.sources.product_fixture import fixture_products

ROOT = Path(__file__).parent
AUTORAG_COMMIT = "c652f59c8ba3c7cbb677fc16538e84c13a63ff86"


def main() -> None:
    import pandas as pd
    import yaml
    from autorag.evaluator import Evaluator
    from autorag.deploy.base import extract_best_config

    run_dir = ROOT / "autorag_runs" / DATASET_VERSION
    run_dir.mkdir(parents=True, exist_ok=True)
    corpus = fixture_products()
    dataset = [
        case
        for case in cases()
        if case["split"] == "development" and any(case["relevance_labels"].values())
    ]
    corpus_path, qa_path = run_dir / "corpus.parquet", run_dir / "qa.parquet"
    pd.DataFrame(
        [
            {
                "doc_id": p.product_id,
                "contents": product_text(p),
                "path": p.source_evidence[0],
                "metadata": {"category": p.category, "source": "synthetic_fixture"},
            }
            for p in corpus
        ]
    ).to_parquet(corpus_path, index=False)
    pd.DataFrame(
        [
            {
                "qid": c["query_id"],
                "query": c["query"],
                "retrieval_gt": [
                    [pid] for pid, grade in c["relevance_labels"].items() if grade > 0
                ],
                "generation_gt": [
                    p.title
                    for p in corpus
                    if c["relevance_labels"].get(p.product_id, 0) > 0
                ],
            }
            for c in dataset
        ]
    ).to_parquet(qa_path, index=False)
    (run_dir / "context.jsonl").write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in dataset)
    )
    config_path = ROOT / "configs" / "product_autorag.yaml"
    evaluator = Evaluator(
        qa_data_path=str(qa_path),
        corpus_data_path=str(corpus_path),
        project_dir=str(run_dir / "trial"),
    )
    evaluator.start_trial(str(config_path))
    trial_dirs = sorted(
        (run_dir / "trial").glob("[0-9]*"), key=lambda path: int(path.name)
    )
    latest_trial = trial_dirs[-1]
    best_path = latest_trial / "best.yaml"
    extract_best_config(str(latest_trial), str(best_path))
    summaries = sorted(latest_trial.glob("**/summary.csv"))
    report = {
        "status": "executed",
        "version": importlib.metadata.version("AutoRAG"),
        "upstream_commit": AUTORAG_COMMIT,
        "dataset": DATASET_VERSION,
        "split": "development",
        "qa_count": len(dataset),
        "corpus_size": len(corpus),
        "models_executed": [],
        "module": "official BM25 porter_stemmer",
        "context_sidecar_consumed_by_autorag": False,
        "summaries": {
            str(p.relative_to(run_dir)): pd.read_csv(p).to_dict(orient="records")
            for p in summaries
        },
        "runtime_transfer": "candidate depth only; POSE fusion/context experiments run in its own harness",
    }
    if best_path.exists():
        best = yaml.safe_load(best_path.read_text())
        report["best"] = best

        # Only shared candidate-depth semantics are transferred. Do not relabel POSE's
        # lexical implementation as AutoRAG's stemmed BM25 or transfer its metric scores.
        def top_k(value):
            if isinstance(value, dict):
                if isinstance(value.get("top_k"), int):
                    return value["top_k"]
                for child in value.values():
                    found = top_k(child)
                    if found:
                        return found
            if isinstance(value, list):
                for child in value:
                    found = top_k(child)
                    if found:
                        return found
            return None

        depth = top_k(best)
        if depth:
            base = PipelineConfig.load(str(ROOT / "configs" / "product_selected.json"))
            converted = base.model_copy(
                update={
                    "channel_top_k": depth,
                    "evaluation_dataset": DATASET_VERSION,
                    "selection_split": "development",
                }
            )
            (ROOT / "configs" / "product_autorag_runtime.json").write_text(
                converted.model_dump_json(indent=2)
            )
            report["runtime_config"] = "product_autorag_runtime.json"
    output = ROOT / "results" / "products" / "autorag_report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    print(f"Actual AutoRAG report: {output}")


if __name__ == "__main__":
    main()
