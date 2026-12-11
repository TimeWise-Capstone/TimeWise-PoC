"""Operator-controlled signing configuration for FA2 recovery tokens.

No default key is provided. Missing configuration disables issuance.
Malformed explicit configuration fails closed.

The configured value must be generated securely outside source control.
A valid hexadecimal encoding alone does not establish key entropy.
"""

from __future__ import annotations

from collections.abc import Mapping
import os
import re

from app.application.planning.recovery_proposal_token import (
    RecoveryProposalTokenCodec,
)


RECOVERY_SIGNING_KEY_ENV = "TIMEWISE_RECOVERY_SIGNING_KEY_HEX"

_KEY_PATTERN = re.compile(r"[0-9a-f]{64}")


class RecoveryTokenConfigurationError(RuntimeError):
    """Invalid operator configuration for recovery token signing."""


def load_recovery_token_codec(
    environ: Mapping[str, str] | None = None,
) -> RecoveryProposalTokenCodec | None:
    """Load an explicitly configured 256-bit signing key.

    An absent variable is different from an empty or malformed
    variable. Only the absent case disables issuance normally.

    Never log, return through HTTP, or embed the raw key in source.
    """

    environment = os.environ if environ is None else environ

    value = environment.get(RECOVERY_SIGNING_KEY_ENV)

    if value is None:
        return None

    if (
        type(value) is not str
        or not _KEY_PATTERN.fullmatch(value)
    ):
        raise RecoveryTokenConfigurationError(
            "Recovery signing key configuration is invalid."
        )

    return RecoveryProposalTokenCodec(
        bytes.fromhex(value)
    )
