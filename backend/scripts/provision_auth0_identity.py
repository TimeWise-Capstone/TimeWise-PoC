"""Admin CLI: link an Auth0 user to an existing TimeWise student UUID.

This script is the audited provisioning path mandated by S24.6: the
runtime verifier is read-only and will not auto-create an identity
record on first token presentation. An operator runs this script out of
band, after confirming the Auth0 subject belongs to the named student.

Usage:

    python -m scripts.provision_auth0_identity \\
        --issuer https://timewise-prod.us.auth0.com/ \\
        --auth0-subject auth0|65f0abc123... \\
        --student-id 7f3c4e2a-1c48-42d1-9d8e-0a0b77881111

Never pass values from an HTTP request to this script. The subject must
come from the Auth0 Dashboard (Users -> user_id) or an exported Auth0
Management API record, and the student UUID must come from an internal
record owned by the operator.
"""

import argparse
import sys
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database import DatabaseEngineManager
from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.infrastructure.models.student import StudentRecord


EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_CONFLICT = 4


def _normalize_issuer(value: str) -> str:
    stripped = value.strip()
    if not stripped.startswith("https://"):
        raise argparse.ArgumentTypeError(
            "Issuer must be an HTTPS URL."
        )
    if not stripped.endswith("/"):
        raise argparse.ArgumentTypeError(
            "Issuer must end with a trailing slash."
        )
    return stripped


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value.strip())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _parse_subject(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise argparse.ArgumentTypeError(
            "Auth0 subject cannot be empty."
        )
    if len(stripped) > 255:
        raise argparse.ArgumentTypeError(
            "Auth0 subject exceeds 255 characters."
        )
    return stripped


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="provision_auth0_identity",
        description=(
            "Link a verified Auth0 subject to an existing TimeWise "
            "student UUID. Does not create students."
        ),
    )
    parser.add_argument(
        "--issuer",
        required=True,
        type=_normalize_issuer,
        help="Auth0 tenant issuer URL, with trailing slash.",
    )
    parser.add_argument(
        "--auth0-subject",
        required=True,
        type=_parse_subject,
        help="Auth0 user_id (e.g. 'auth0|...' or 'google-oauth2|...').",
    )
    parser.add_argument(
        "--student-id",
        required=True,
        type=_parse_uuid,
        help="Existing TimeWise student UUID to link to.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    engine = DatabaseEngineManager().get_engine()
    with Session(engine) as session:
        student = session.get(StudentRecord, args.student_id)
        if student is None:
            print(
                f"error: no student with id {args.student_id}",
                file=sys.stderr,
            )
            return EXIT_NOT_FOUND

        existing = session.scalar(
            select(ExternalIdentityRecord).where(
                ExternalIdentityRecord.issuer == args.issuer,
                ExternalIdentityRecord.subject == args.auth0_subject,
            )
        )
        if existing is not None:
            if existing.student_id == args.student_id:
                print("ok: identity already linked")
                return EXIT_OK
            print(
                "error: subject already linked to a different student",
                file=sys.stderr,
            )
            return EXIT_CONFLICT

        session.add(
            ExternalIdentityRecord(
                issuer=args.issuer,
                subject=args.auth0_subject,
                student_id=args.student_id,
            )
        )
        session.commit()

    print("ok: identity provisioned")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
