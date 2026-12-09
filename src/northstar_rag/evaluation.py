"""End-to-end evaluation of a frozen run (ADR 0021, ADR 0022)."""

import json
import re
from collections import Counter
from pathlib import Path
from statistics import fmean

from pydantic import BaseModel, ConfigDict

from .cases import EvaluationCase
from .config import GenerationSettings, RunSettings
from .pipeline import AnswerStatus, PipelineAnswer, RagPipeline
from .retrieval_metrics import CutoffScores, normalise, score_cutoff

# "sentence [document-id]" pairs, as written by the generator.
CITED_SENTENCE = re.compile(r"(.+?)\s*\[([a-z0-9-]+)\]")


class CaseResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    case: EvaluationCase
    output: PipelineAnswer
    decision_correct: bool
    retrieval: CutoffScores | None  # supported cases only, at k
    answer_relevance: float | None  # supported cases only
    faithfulness: float | None  # answered cases only


class RunSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    cases: int
    decision_accuracy: float
    recall: float | None
    mrr: float | None
    term_coverage: float | None
    answer_relevance: float | None
    faithfulness: float | None
    citation_validity: float | None
    statuses: dict[str, int]


def answer_relevance(case: EvaluationCase, output: PipelineAnswer) -> float | None:
    if case.should_abstain:
        return None
    if output.status is not AnswerStatus.ANSWERED:
        return 0.0
    text = normalise(output.answer.text)
    found = [term for term in case.required_terms if normalise(term) in text]
    return len(found) / len(case.required_terms)


def faithfulness(output: PipelineAnswer) -> float | None:
    """Share of `sentence [doc]` pairs copied from a context of that document."""

    if output.status is not AnswerStatus.ANSWERED:
        return None
    pairs = CITED_SENTENCE.findall(output.answer.text)
    if not pairs:
        return 0.0
    contexts = output.retrieval.contexts
    supported = [
        any(
            context.parent.document_id == document_id
            and normalise(sentence) in normalise(context.parent.text)
            for context in contexts
        )
        for sentence, document_id in pairs
    ]
    return sum(supported) / len(supported)


def evaluate_case(pipeline: RagPipeline, case: EvaluationCase, k: int) -> CaseResult:
    output = pipeline.answer(case.question)
    answered = output.status is AnswerStatus.ANSWERED
    return CaseResult(
        case=case,
        output=output,
        decision_correct=answered != case.should_abstain,
        retrieval=None
        if case.should_abstain
        else score_cutoff(case, output.retrieval.contexts, k),
        answer_relevance=answer_relevance(case, output),
        faithfulness=faithfulness(output),
    )


def mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return fmean(present) if present else None


def summarise(results: list[CaseResult]) -> RunSummary:
    statuses = Counter(r.output.status.value for r in results)
    generated = statuses["answered"] + statuses["invalid_citations"]
    retrieval = [r.retrieval for r in results if r.retrieval]
    return RunSummary(
        cases=len(results),
        decision_accuracy=fmean(r.decision_correct for r in results),
        recall=mean([s.recall for s in retrieval]),
        mrr=mean([s.reciprocal_rank for s in retrieval]),
        term_coverage=mean([s.term_coverage for s in retrieval]),
        answer_relevance=mean([r.answer_relevance for r in results]),
        faithfulness=mean([r.faithfulness for r in results]),
        citation_validity=statuses["answered"] / generated if generated else None,
        statuses={status.value: statuses[status.value] for status in AnswerStatus},
    )


def fmt(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def render_markdown(
    run: str,
    selected: bool,
    settings: RunSettings,
    generation: GenerationSettings,
    model_id: str,
    cases_path: Path,
    config_sha256: str,
    results: list[CaseResult],
    summary: RunSummary,
) -> str:
    role = "selected (frozen)" if selected else "baseline (frozen for comparison)"
    lines = [
        f"# Evaluation: `{run}` on `{cases_path.name}`",
        "",
        f"- Run: `{run}`, {role}",
        f"- Embedding model: `{model_id}`",
        f"- Strategy: `{settings.strategy.value}` | k = {settings.k} | "
        f"min score = {settings.min_score}",
        f"- Generator: `{generation.generator}`, max {generation.max_sentences} "
        "sentences",
        f"- `configs/frozen.toml` SHA-256: `{config_sha256[:12]}`",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Decision accuracy ({summary.cases} cases) | "
        f"{fmt(summary.decision_accuracy)} |",
        f"| Recall@{settings.k} (supported) | {fmt(summary.recall)} |",
        f"| MRR@{settings.k} (supported) | {fmt(summary.mrr)} |",
        f"| Term coverage@{settings.k} (supported) | {fmt(summary.term_coverage)} |",
        f"| Answer relevance (supported) | {fmt(summary.answer_relevance)} |",
        f"| Faithfulness (answered) | {fmt(summary.faithfulness)} |",
        f"| Citation validity | {fmt(summary.citation_validity)} |",
        "| Statuses | "
        + ", ".join(f"{k}: {v}" for k, v in summary.statuses.items())
        + " |",
        "",
        "## Per question",
        "",
        "| Case | Expected | Status | Decision | Top score | Recall | RR | "
        "Relevance | Faithful | Citations | Safety |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        contexts = r.output.retrieval.contexts
        top = f"{contexts[0].score:.3f}" if contexts else "-"
        events = r.output.retrieval.safety_events
        expected = (
            "abstain" if r.case.should_abstain else ", ".join(r.case.expected_sources)
        )
        lines.append(
            f"| {r.case.id} | {expected}"
            f" | {r.output.status.value} | {'OK' if r.decision_correct else 'WRONG'}"
            f" | {top} | {fmt(r.retrieval.recall if r.retrieval else None)}"
            f" | {fmt(r.retrieval.reciprocal_rank if r.retrieval else None)}"
            f" | {fmt(r.answer_relevance)} | {fmt(r.faithfulness)}"
            f" | {', '.join(r.output.answer.citations) or '-'}"
            f" | {', '.join(e.location for e in events) or '-'} |"
        )
    lines += ["", "## Answers", ""]
    for r in results:
        lines += [
            f"**{r.case.id}** - {r.case.question}",
            "",
            f"> {r.output.answer.text}",
            "",
        ]
    return "\n".join(lines)


def write_outputs(
    output_dir: Path,
    run: str,
    cases_path: Path,
    markdown: str,
    trace: dict[str, object],
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{run}__{cases_path.stem}"
    md_path = output_dir / f"{stem}.md"
    json_path = output_dir / f"{stem}.json"
    md_path.write_text(markdown + "\n", encoding="utf-8")
    json_path.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
    return md_path, json_path
