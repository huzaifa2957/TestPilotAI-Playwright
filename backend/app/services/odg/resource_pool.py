"""Runtime resource pool: values produced at runtime (IDs, tokens) reused later (FR5.4).

Rule (FR5.4): tokens and other secrets are masked when displayed. Every displayed value goes
through :mod:`app.core.masking` (CON-9, SEC-4, SEC-5). The pool lives only inside a test
session; it is never persisted (the runtime pool endpoint is Prompt 11).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import networkx as nx

from app.core import clock, masking
from app.services.odg.inference import TOKEN_FIELD_NAMES, snake_name
from app.services.odg.sequences import POOL_PREFIX, SequenceBinding, pool_key

_MISSING = object()


class UnresolvedBinding(Exception):
    """A binding's pool key is malformed or has no captured value yet."""


@dataclass
class PoolEntry:
    """One stored value with its provenance."""

    value: Any
    secret: bool
    producer_operation: str | None
    captured_at: datetime


def _is_secret_name(field: str) -> bool:
    leaf = field.rsplit(".", 1)[-1]
    return snake_name(leaf) in TOKEN_FIELD_NAMES or leaf.lower() in masking.SENSITIVE_KEYS


def _extract(document: Any, path: str) -> Any:
    """Value at a producer-field path: ``id``, ``data.id``, ``[].id``, ``items[].id``.

    ``[]`` takes the first array item. Returns ``_MISSING`` when the path does not exist.
    """
    current = document
    for part in path.split("."):
        name, is_array = (part[:-2], True) if part.endswith("[]") else (part, False)
        if name:
            if not isinstance(current, dict) or name not in current:
                return _MISSING
            current = current[name]
        if is_array:
            if not isinstance(current, list) or not current:
                return _MISSING
            current = current[0]
    return current


class ResourcePool:
    """Stores runtime values by ``<resource>.<field>`` key and resolves sequence bindings."""

    def __init__(self, graph: nx.DiGraph) -> None:
        """Create an empty pool for the ODG ``graph`` (used to know what to capture)."""
        self._graph = graph
        self._entries: dict[str, PoolEntry] = {}

    @staticmethod
    def _key(resource: str, field: str) -> str:
        return f"{resource}.{field}"

    def put(
        self, resource: str, field: str, value: Any, secret: bool = False,
        producer_operation: str | None = None,
    ) -> None:
        """Store ``value`` (overwriting any earlier one). Token-like fields are always secret."""
        self._entries[self._key(resource, field)] = PoolEntry(
            value=value,
            secret=secret or _is_secret_name(field),
            producer_operation=producer_operation,
            captured_at=clock.utcnow(),
        )

    def get(self, resource: str, field: str) -> Any:
        """The latest value of ``resource.field``; raises :class:`UnresolvedBinding` if absent."""
        return self._lookup(self._key(resource, field))

    def has(self, resource: str, field: str) -> bool:
        """True when ``resource.field`` has a captured value."""
        return self._key(resource, field) in self._entries

    def _lookup(self, key: str) -> Any:
        entry = self._entries.get(key)
        if entry is None:
            raise UnresolvedBinding(f"No value in the resource pool for {key}")
        return entry.value

    def resolve(self, binding: SequenceBinding | dict[str, Any] | str) -> Any:
        """Value for a binding (model, dict with ``source``, or a ``"pool:x.y"`` string).

        Raises:
            UnresolvedBinding: malformed source or no captured value.
        """
        if isinstance(binding, SequenceBinding):
            source = binding.source
        elif isinstance(binding, dict):
            source = binding.get("source")
        else:
            source = binding
        if not isinstance(source, str) or not source.startswith(POOL_PREFIX):
            raise UnresolvedBinding(f"Malformed binding source: {source!r}")
        key = source[len(POOL_PREFIX):]
        resource, _, field = key.partition(".")
        if not resource or not field:
            raise UnresolvedBinding(f"Malformed binding source: {source!r}")
        return self._lookup(key)

    def capture_from_response(self, operation: str, response_json: Any) -> list[str]:
        """Store every producer field of ``operation`` used by an outgoing ODG edge.

        Token fields (auth bindings) are stored with ``secret=True``. Fields missing from the
        response are skipped. Returns the captured keys, sorted.
        """
        if operation not in self._graph:
            return []
        captured: set[str] = set()
        for succ in sorted(self._graph.successors(operation)):
            data = self._graph.edges[operation, succ]
            for binding in data.get("bindings") or [data]:
                producer_field = str(binding.get("producer_field") or "")
                value = _extract(response_json, producer_field)
                if value is _MISSING or value is None:
                    continue
                key = pool_key(self._graph, operation, binding)
                if key in captured:
                    continue
                resource, _, field = key.partition(".")
                self.put(
                    resource, field, value, secret=binding.get("kind") == "auth",
                    producer_operation=operation,
                )
                captured.add(key)
        return sorted(captured)

    def snapshot(self, masked: bool = True) -> list[dict[str, Any]]:
        """All entries sorted by key; secret values masked via ``masking.mask_value`` (FR5.4)."""
        rows = []
        for key in sorted(self._entries):
            entry = self._entries[key]
            value = entry.value
            if masked and entry.secret:
                value = masking.mask_value(str(value))
            rows.append({
                "key": key,
                "value": value,
                "secret": entry.secret,
                "producer_operation": entry.producer_operation,
                "captured_at": entry.captured_at.isoformat(),
            })
        return rows
