"""Budgeted context assembly.

The builder decides which app context is relevant to a question, keeps it
compact and records what could not be retrieved. It never fabricates missing
context: unavailable information becomes an explicit note.
"""

import json
from dataclasses import dataclass, field

from app.core.errors import ApiError
from app.engines.assistant.context.dataset_context import DatasetContextBuilder
from app.engines.assistant.context.experiment_context import ExperimentContextBuilder

# Keywords that make ML context worth including (kept intentionally small).
_ML_KEYWORDS = (
    "model",
    " ml ",
    "ml ",
    "experiment",
    "train",
    "algorithm",
    "target",
    "accuracy",
    "f1",
    "r2",
    "r²",
    "metric",
    "classif",
    "regress",
    "predict",
    "feature",
    "xgboost",
    "forest",
    "neighbor",
    "svm",
    "gpu",
)


def mentions_ml(question: str) -> bool:
    lowered = f" {question.lower()} "
    return any(keyword in lowered for keyword in _ML_KEYWORDS)


@dataclass
class ContextBundle:
    text: str
    dataset_id: str | None = None
    dataset_name: str | None = None
    notes: list[str] = field(default_factory=list)


class ContextBuilder:
    def __init__(
        self,
        dataset_context: DatasetContextBuilder,
        experiment_context: ExperimentContextBuilder,
        max_chars: int = 12_000,
    ) -> None:
        self._datasets = dataset_context
        self._experiments = experiment_context
        self._max_chars = max_chars

    def build(self, dataset_id: str | None, question: str) -> ContextBundle:
        sections: list[str] = []
        notes: list[str] = []
        dataset_name: str | None = None

        if dataset_id:
            try:
                summary = self._datasets.summary(dataset_id)
                dataset_name = str(summary["name"])
                sections.append(
                    "### Active dataset (metadata only; use tools for statistics)\n"
                    + json.dumps(summary, ensure_ascii=False)
                )
            except ApiError as exc:
                notes.append(f"The active dataset {dataset_id} is unavailable: {exc.message}")
            except Exception as exc:  # noqa: BLE001 - context assembly must degrade, not crash
                notes.append(
                    f"The active dataset {dataset_id} could not be loaded "
                    f"({exc.__class__.__name__})."
                )

        if mentions_ml(question):
            try:
                experiments = self._experiments.summary(dataset_id)
                if experiments:
                    sections.append(
                        "### Stored ML experiments (summaries; use tools for metrics)\n"
                        + json.dumps(experiments, ensure_ascii=False)
                    )
                else:
                    notes.append(
                        "No ML experiments are stored"
                        + (" for this dataset." if dataset_id else ".")
                    )
            except Exception as exc:  # noqa: BLE001 - context assembly must degrade, not crash
                notes.append(
                    f"ML experiments could not be listed ({exc.__class__.__name__})."
                )

        text = "\n\n".join(sections)
        if len(text) > self._max_chars:
            text = text[: self._max_chars] + "\n[context truncated to fit the budget]"
        if notes:
            text += "\n\n### Context notes\n" + "\n".join(f"- {note}" for note in notes)
        return ContextBundle(
            text=text, dataset_id=dataset_id, dataset_name=dataset_name, notes=notes
        )
