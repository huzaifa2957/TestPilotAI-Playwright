"""Schema-rule test generation entry point (FR6.3, FR6.4).

FR6.4 rule: at least one generation strategy must be enabled. Two strategies exist:
``schema_rules`` (this module) and ``llm`` (optional Prompt 18, ``generator/llm``; called by
the session service because it needs network I/O). Mutation and prioritisation are not
available and raise :class:`ValueError` when enabled. :func:`generate` only produces the
schema-rule cases and returns ``[]`` when only ``llm`` is enabled.

Determinism: each operation draws values from its own ``random.Random(f"{seed}:{key}")``
(string seeds are hashed with SHA-512, stable across processes), so the same seed always
gives the same cases and narrowing the scope does not change other operations' values.
No network access, no database access.
"""

import random
from collections.abc import Iterable, Mapping

from app.models.enums import TestCategory
from app.services.generator.models import SCHEMA_RULES, TestCaseSpec
from app.services.generator.rules import (
    FactoryFor,
    boundary_cases,
    multi_step_cases,
    negative_cases,
    positive_cases,
)
from app.services.generator.values import ValueFactory
from app.services.odg.graph import build_odg
from app.services.odg.inference import infer_dependencies
from app.services.odg.sequences import all_sequences, break_cycles
from app.services.parser.normalizer import NormalizedSpec

LLM = "llm"
KNOWN_STRATEGIES: tuple[str, ...] = (SCHEMA_RULES, LLM, "mutation", "prioritisation")
AVAILABLE_STRATEGIES: frozenset[str] = frozenset({SCHEMA_RULES, LLM})
_PER_OPERATION = {
    TestCategory.POSITIVE: positive_cases,
    TestCategory.NEGATIVE: negative_cases,
    TestCategory.BOUNDARY: boundary_cases,
}

StrategiesInput = Mapping[str, bool] | Iterable[str]


def enabled_strategies(strategies: StrategiesInput) -> set[str]:
    """Validate the strategy selection (FR6.4 rule) and return the enabled names.

    Accepts ``{"schema_rules": True, ...}`` or a list of enabled names.
    """
    if isinstance(strategies, Mapping):
        names = set(strategies)
        enabled = {name for name, on in strategies.items() if on}
    else:
        enabled = names = set(strategies)
    unknown = names - set(KNOWN_STRATEGIES)
    if unknown:
        raise ValueError(f"Unknown generation strategy: {', '.join(sorted(unknown))}")
    if not enabled & AVAILABLE_STRATEGIES:
        raise ValueError(
            "At least one generation strategy must be enabled; "
            "'schema_rules' and 'llm' are available in this phase (FR6.4)"
        )
    unavailable = enabled - AVAILABLE_STRATEGIES
    if unavailable:
        raise ValueError(
            f"Generation strategy not available in this phase: {', '.join(sorted(unavailable))}"
        )
    return enabled


def _categories(categories: Iterable[str | TestCategory] | None) -> list[TestCategory]:
    if categories is None:
        return list(TestCategory)
    chosen: set[TestCategory] = set()
    for c in categories:
        try:
            chosen.add(TestCategory(c))
        except ValueError as exc:
            raise ValueError(f"Unknown test category: {c}") from exc
    return [c for c in TestCategory if c in chosen]


def factory_for(seed: int) -> FactoryFor:
    """Return ``op_key -> fresh ValueFactory`` seeded with ``f"{seed}:{op_key}"``."""
    return lambda op_key: ValueFactory(random.Random(f"{seed}:{op_key}"))


def generate(
    spec: NormalizedSpec,
    operations_scope: Iterable[str] | None = None,
    categories: Iterable[str | TestCategory] | None = None,
    strategies: StrategiesInput = (SCHEMA_RULES,),
    seed: int = 0,
    sequence_ids: Iterable[str] | None = None,
) -> list[TestCaseSpec]:
    """Generate schema-rule test cases for the operations in scope (FR6.3, FR6.4).

    Returns ``[]`` when ``schema_rules`` is not enabled (only ``llm``).

    ``operations_scope``: operation keys (``None`` = all). ``categories``: any of positive,
    negative, boundary, multi_step (``None`` = all). Order: operations in spec order with
    positive -> negative -> boundary, then multi-step cases in sequence order. A multi-step
    case is included when its target operation is in scope; with ``sequence_ids`` (a workflow
    scope, FR6.1) only the sequences with those ids are included instead. Raises ``ValueError`` for an
    invalid strategy selection, an unknown category or an unknown operation key.
    """
    enabled = enabled_strategies(strategies)
    chosen = _categories(categories)
    by_key = {op.key: op for op in spec.operations}
    if operations_scope is None:
        scope = set(by_key)
    else:
        scope = set(operations_scope)
        unknown = scope - set(by_key)
        if unknown:
            raise ValueError(f"Unknown operation: {', '.join(sorted(unknown))}")
    make_factory = factory_for(seed)
    cases: list[TestCaseSpec] = []
    if SCHEMA_RULES not in enabled:
        return cases  # only "llm": its cases come from generator.llm (session service)
    for op in spec.operations:
        if op.key not in scope:
            continue
        for category in chosen:
            rule = _PER_OPERATION.get(category)
            if rule is not None:
                cases.extend(rule(op, make_factory(op.key)))
    if TestCategory.MULTI_STEP in chosen:
        ops = spec.operations
        dag, _ = break_cycles(build_odg(ops, infer_dependencies(ops).dependencies))
        if sequence_ids is not None:
            wanted = set(sequence_ids)
            sequences = [s for s in all_sequences(dag) if s.id in wanted]
        else:
            sequences = [s for s in all_sequences(dag) if s.target in scope]
        cases.extend(multi_step_cases(by_key, sequences, make_factory))
    return cases
