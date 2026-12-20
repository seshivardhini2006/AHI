"""Exception hierarchy for the AHI hydraulic foundation."""

from __future__ import annotations

from collections.abc import Sequence


class AhiError(Exception):
    """Base class for all AHI errors."""


class ValidationError(AhiError, ValueError):
    """Raised when an engineering or domain input violates a validation rule."""

    def __init__(self, message: str, *, code: str = "validation_error") -> None:
        super().__init__(message)
        self.code = code


class NetworkValidationError(ValidationError):
    """Raised when a network definition is structurally or topologically invalid."""


class OutsideOperatingEnvelopeError(ValidationError):
    """Raised when a flow or speed is outside a pump's validated operating envelope."""


class SimulationError(AhiError):
    """Raised when a hydraulic simulation cannot be executed or is non-physical."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "simulation_error",
        warnings: Sequence[str] = (),
    ) -> None:
        super().__init__(message)
        self.code = code
        self.warnings = tuple(warnings)


class UnsupportedModelError(ValidationError):
    """Raised when a requested model feature is outside the validated Stage 2 scope."""
