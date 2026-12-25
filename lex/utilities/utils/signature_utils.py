"""PEP 649-safe callable signature inspection helpers.

On Python 3.14+, PEP 649 defers annotation evaluation until introspection even
without ``from __future__ import annotations``. Calling ``inspect.signature``
with the default ``Format.VALUE`` raises ``NameError`` whenever a parameter or
return annotation references an unimported ``TYPE_CHECKING`` symbol or forward
model name, even when the caller only inspects parameter names or arity.

Using Python 3.14's built-in ``annotationlib.Format.FORWARDREF`` preserves full
parameter metadata while wrapping unresolved names in ``ForwardRef`` objects
instead of raising ``NameError``.
"""

from __future__ import annotations

import inspect
from typing import Any

try:
    import annotationlib as _annotationlib
except ImportError:  # pragma: no cover - Python < 3.14
    _annotationlib = None  # type: ignore[assignment]


def safe_signature(obj: Any, *, follow_wrapped: bool = True) -> inspect.Signature:
    """Return ``inspect.signature(obj)`` without raising ``NameError`` on PEP 649 forward refs."""
    if _annotationlib is not None:
        return inspect.signature(
            obj,
            follow_wrapped=follow_wrapped,
            annotation_format=_annotationlib.Format.FORWARDREF,
        )
    return inspect.signature(obj, follow_wrapped=follow_wrapped)
