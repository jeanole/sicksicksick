"""Field validation, used by the agent before loading a job and by the back-end for early feedback.

Spec section 5, rules: every field value is validated before loading -- required fields
present, length within the template's limit, characters within the font's set, and for
Data Matrix or QR objects, content within the code's capacity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# Field kinds. A text object in an .ezd file can carry plain text or a 2D code.
KIND_TEXT = "text"
KIND_DATAMATRIX = "datamatrix"
KIND_QR = "qr"
KINDS = (KIND_TEXT, KIND_DATAMATRIX, KIND_QR)

# Largest symbol, byte mode. Data Matrix 144x144: 1556 bytes; QR version 40-L: 2953 bytes.
CODE_CAPACITY_BYTES = {KIND_DATAMATRIX: 1556, KIND_QR: 2953}

# Default character set for text objects: printable ASCII plus German umlauts, sharp s,
# degree and diameter signs. The real set depends on the font used in each .ezd layout;
# narrow it per field with `charset` once the layouts are known (open question in section 2).
DEFAULT_TEXT_CHARSET = r"[\x20-\x7EÄÖÜäöüß°Øø]"


@dataclass
class FieldSpec:
    """Constraints for one named text object of a template."""

    name: str
    max_length: Optional[int] = None
    required: bool = True
    kind: str = KIND_TEXT
    # Regex for ONE character; None means the default for the kind.
    charset: Optional[str] = None
    # Fixed width in mm: a longer text is squeezed to it (narrower letters), never cut. None = off.
    fit_mm: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Dict) -> "FieldSpec":
        return cls(
            name=d["name"],
            max_length=d.get("max_length"),
            required=bool(d.get("required", True)),
            kind=d.get("kind") or KIND_TEXT,
            charset=d.get("charset"),
            fit_mm=float(d["fit_mm"]) if d.get("fit_mm") else None,
        )

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "max_length": self.max_length,
            "required": self.required,
            "kind": self.kind,
            "charset": self.charset,
            "fit_mm": self.fit_mm,
        }


@dataclass
class ValidationResult:
    errors: Dict[str, List[str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def add(self, name: str, message: str) -> None:
        self.errors.setdefault(name, []).append(message)


def _charset(pattern: str):
    """The compiled pattern, or None if it is not a valid regular expression (a bad setting must
    show as a field error, not break every job of the template)."""
    try:
        return re.compile(pattern)
    except re.error:
        return None


def validate_fields(
    values: Dict[str, str],
    specs: List[FieldSpec],
    known_objects: Optional[List[str]] = None,
) -> ValidationResult:
    """Check values against their specs.

    known_objects: names of the text objects found in the loaded .ezd file. When given,
    every spec must name an existing object, and no value may target an unknown one.
    """
    result = ValidationResult()
    spec_by_name = {s.name: s for s in specs}

    for name in values:
        if name not in spec_by_name:
            result.add(name, "no such field in the template mapping")

    if known_objects is not None:
        known = set(known_objects)
        for s in specs:
            if s.name not in known:
                result.add(s.name, "text object not found in the .ezd file")

    for s in specs:
        value = values.get(s.name)
        if value is None or value == "":
            if s.required:
                result.add(s.name, "required")
            continue
        if not isinstance(value, str):
            result.add(s.name, "must be a string")
            continue
        if s.max_length is not None and len(value) > s.max_length:
            result.add(s.name, "longer than %d characters" % s.max_length)
        if s.kind not in KINDS:
            result.add(s.name, "unknown field kind %r" % s.kind)
            continue
        if s.kind == KIND_TEXT:
            pattern = _charset(s.charset or DEFAULT_TEXT_CHARSET)
            if pattern is None:
                result.add(s.name, "the field's allowed characters (charset) are not a valid pattern")
                continue
            bad = sorted({c for c in value if not pattern.fullmatch(c)})
            if bad:
                result.add(s.name, "characters not in the font's set: %s" % " ".join(repr(c) for c in bad))
        else:
            if s.charset:
                pattern = _charset(s.charset)
                if pattern is None:
                    result.add(s.name, "the field's allowed characters (charset) are not a valid pattern")
                    continue
                bad = sorted({c for c in value if not pattern.fullmatch(c)})
                if bad:
                    result.add(s.name, "characters not allowed: %s" % " ".join(repr(c) for c in bad))
            size = len(value.encode("utf-8"))
            cap = CODE_CAPACITY_BYTES[s.kind]
            if size > cap:
                result.add(s.name, "%d bytes exceed the %s capacity of %d bytes" % (size, s.kind, cap))
    return result
