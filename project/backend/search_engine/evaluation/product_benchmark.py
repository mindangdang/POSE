from __future__ import annotations

import asyncio
import csv
import json
import statistics
import time
from pathlib import Path

from project.backend.search_engine.evaluation.metrics import (
    aggregate_metrics,
    personalized_pairwise_accuracy,
    recall_at_k,
)
from project.backend.search_engine.evaluation.product_dataset import (
    DATASET_VERSION,
    cases,
)
from project.backend.search_engine.pipeline import SearchPipeline
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.index import MemoryProductIndex
from project.backend.search_engine.schemas import Preference, SearchRequest
from project.backend.search_engine.sources.product_fixture import fixture_products

OUTPUT = Path(__file__).parent / "results" / "products"
CONFIG_DIR = Path(__file__).parent / "configs"


def mean(values: list[float | None]) -> float | None:
    filtered = [v for v in values if v is not None]
    return statistics.mean(filtered) if filtered else None


async def measure(
    config: PipelineConfig,
    dataset: list[dict],
    natural: bool = False,
    personalization: bool = True,
    affordances: bool = True,
) -> dict:
    corpus = fixture_products()
    if not affordances:
        corpus = [product.model_copy(update={"affordances": []}) for product in corpus]
    pipeline = SearchPipeline(MemoryProductIndex(), config=config, seed_products=corpus)
    ranks, candidates, elapsed, responses = [], [], [], []
    for case in dataset:
        req = (
            SearchRequest(query=case["query"])
            if natural
            else SearchRequest(input_type="structured_intent", intent=case["intent"])
        )
        req.personalization_enabled = personalization
        preferences = [
            Preference.model_validate({**p, "id": f"{case['query_id']}-{i}"})
            for i, p in enumerate(case["preferences"])
        ]
        start = time.perf_counter()
        response = await pipeline.run(req, "synthetic-user", preferences)
        elapsed.append((time.perf_counter() - start) * 1000)
        responses.append(response)
        ranks.append([r.document.document_id for r in response.verified_results])
        candidates.append(response.candidate_ids)
    checked = [
        e
        for r in responses
        for product in [*r.verified_results, *r.unverified_results]
        for e in product.evaluations
    ]
    empty = [
        (case, order)
        for case, order in zip(dataset, ranks)
        if not any(case["relevance_labels"].values())
    ]
    result: dict = {
        "mode": "end_to_end_literal_parser" if natural else "oracle_synthetic_intent",
        "case_count": len(dataset),
        "config": config.model_dump(),
        "ranking": aggregate_metrics(dataset, ranks),
        "candidate_recall": mean(
            [
                recall_at_k(order, case["relevance_labels"], config.candidate_budget)
                for case, order in zip(dataset, candidates)
            ]
        ),
        "candidate_hit_rate": mean(
            [
                float(
                    bool(
                        set(order)
                        & {p for p, grade in c["relevance_labels"].items() if grade > 0}
                    )
                )
                for c, order in zip(dataset, candidates)
                if any(c["relevance_labels"].values())
            ]
        ),
        "per_channel_recall": {
            channel: mean(
                [
                    recall_at_k(
                        response.channel_candidates.get(channel, []),
                        case["relevance_labels"],
                        config.channel_top_k,
                    )
                    for case, response in zip(dataset, responses)
                ]
            )
            for channel in ["lexical", "semantic", "functional", "contextual"]
        },
        "personalized_pairwise_accuracy": personalized_pairwise_accuracy(
            dataset, ranks
        ),
        "personalized_ndcg@5": aggregate_metrics(
            [case for case in dataset if case["preferences"]],
            [rank for case, rank in zip(dataset, ranks) if case["preferences"]],
        )["ndcg@5"],
        "hard_constraint_violation_rate": sum(e.status == "violated" for e in checked)
        / max(1, len(checked)),
        "unknown_constraint_rate": sum(e.status == "unknown" for e in checked)
        / max(1, len(checked)),
        "correct_abstention_rate": sum(not order for _, order in empty) / len(empty)
        if empty
        else None,
        "latency_ms": {
            "p50": statistics.median(elapsed),
            "p95": sorted(elapsed)[max(0, int(0.95 * len(elapsed)) - 1)],
        },
        "failure_rate": sum(r.status == "failed" for r in responses) / len(responses),
        "hashing_fallback_rate": sum(
            any(s.node == "encode_context" and s.status == "fallback" for s in r.trace)
            for r in responses
        )
        / len(responses),
        "models_executed": [],
        "cross_encoder": "unavailable",
        "cost_per_search": None,
        "rankings": {case["query_id"]: rank for case, rank in zip(dataset, ranks)},
    }
    return result


async def run() -> dict:
    dataset = cases()
    # Grouped splits are fixed before running experiments. Select only on development.
    configurations = {
        "B0_raw_lexical": PipelineConfig(
            context_strategy="query_only",
            channel_weights={"lexical": 1},
            utility_enabled=False,
        ),
        "B3_structured_dense": PipelineConfig(
            context_strategy="fusion",
            preference_mass=0,
            channel_weights={"semantic": 1},
            utility_enabled=False,
        ),
        "B4_context_concatenation": PipelineConfig(
            context_strategy="concatenation",
            channel_weights={"semantic": 1},
            utility_enabled=False,
        ),
        "B5_context_fusion": PipelineConfig(
            context_strategy="fusion",
            channel_weights={"semantic": 1},
            utility_enabled=False,
        ),
        "B7_multi_vector": PipelineConfig(utility_enabled=False),
        "B8_multi_vector_utility": PipelineConfig(),
    }
    development = [case for case in dataset if case["split"] == "development"]
    trials = {
        name: await measure(config, development)
        for name, config in configurations.items()
    }
    selected = max(
        trials, key=lambda name: (trials[name]["ranking"]["ndcg@5"] or 0, -len(name))
    )
    selected_config = configurations[selected].model_copy(
        update={"evaluation_dataset": DATASET_VERSION, "selection_split": "development"}
    )
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    (CONFIG_DIR / "product_selected.json").write_text(
        selected_config.model_dump_json(indent=2)
    )
    test = [case for case in dataset if case["split"] == "test"]
    report = {
        "dataset": DATASET_VERSION,
        "label_source": "synthetic_fixture_not_human_reviewed",
        "corpus_size": len(fixture_products()),
        "case_count": len(dataset),
        "development_trials": trials,
        "selected_configuration": selected,
        "held_out_test": await measure(selected_config, test),
        "fixture_regression_all_cases": await measure(
            configurations["B8_multi_vector_utility"], dataset
        ),
        "development_ablations": {
            "preference_off": await measure(
                PipelineConfig(), development, personalization=False
            ),
            "affordance_off": await measure(
                PipelineConfig(), development, affordances=False
            ),
            "small_union_top2": await measure(
                PipelineConfig(channel_top_k=2), development
            ),
            "exact_full_corpus_reference": await measure(
                PipelineConfig(channel_top_k=len(fixture_products())), development
            ),
        },
        "end_to_end": await measure(selected_config, test, natural=True),
        "unavailable": {
            "B1_llm_rewrite_lexical": "No configured real LLM",
            "B2_llm_rewrite_dense": "No configured real LLM/encoder",
            "B6_multimodal": "No image vectors in this corpus; channel correctness is tested with labeled test vectors only",
            "B9_autorag": "See autorag trial report; BM25 does not imply multimodal optimization",
            "B10_learned_tower": "No user judgments or trained checkpoint",
            "exact_vs_ann": "All active indexes are exact; no ANN enabled",
        },
        "limitations": [
            "Not human judgments or actual user quality.",
            "Unjudged items treated as irrelevant.",
            "Small bilingual synthetic corpus; no production latency or cost claim.",
            "No feedback history, so temporal leakage is not evaluated.",
        ],
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2)
    )
    with (OUTPUT / "metrics.csv").open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["baseline", "split", "candidate_recall", "ndcg@5", "p50_ms", "p95_ms"]
        )
        for name, trial in trials.items():
            writer.writerow(
                [
                    name,
                    "development",
                    trial["candidate_recall"],
                    trial["ranking"]["ndcg@5"],
                    trial["latency_ms"]["p50"],
                    trial["latency_ms"]["p95"],
                ]
            )
    return report


def main() -> None:
    report = asyncio.run(run())
    print(
        json.dumps(
            {
                key: report[key]
                for key in ["dataset", "case_count", "selected_configuration"]
            },
            indent=2,
        )
    )
    print(json.dumps(report["fixture_regression_all_cases"]["ranking"], indent=2))
    print(f"Report: {OUTPUT / 'report.json'}")


if __name__ == "__main__":
    main()
