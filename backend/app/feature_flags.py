import argparse
from collections.abc import Callable
from enum import StrEnum
import sys

from fastapi import Depends, HTTPException, status
from sqlmodel import Session, select

from app.database import engine, get_session
from app.models import User, UserFeatureFlag, utc_now
from app.security import get_current_user


class FeatureFlag(StrEnum):
    """Chaves centralizadas de feature flags por usuário."""

    PLUGGY_SYNC = "pluggy_sync"


def is_feature_enabled(session: Session, user_id: int | None, flag: FeatureFlag | str) -> bool:
    """Retorna True se a flag estiver explicitamente habilitada para `user_id`."""
    if user_id is None:
        return False
    row = session.exec(
        select(UserFeatureFlag).where(
            UserFeatureFlag.user_id == user_id,
            UserFeatureFlag.flag_key == str(flag),
        )
    ).first()
    return bool(row and row.enabled)


def set_feature_flag(
    session: Session,
    user_id: int,
    flag: FeatureFlag | str,
    enabled: bool,
) -> UserFeatureFlag:
    """Cria ou atualiza o estado de uma feature flag para `user_id`."""
    flag_key = str(flag)
    now = utc_now()
    row = session.exec(
        select(UserFeatureFlag).where(
            UserFeatureFlag.user_id == user_id,
            UserFeatureFlag.flag_key == flag_key,
        )
    ).first()

    if row is None:
        row = UserFeatureFlag(
            user_id=user_id,
            flag_key=flag_key,
            enabled=enabled,
            created_at=now,
            updated_at=now,
        )
    else:
        row.enabled = enabled
        row.updated_at = now

    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def list_user_flags(session: Session, user_id: int) -> dict[str, bool]:
    """Lista todas as flags definidas no enum com seu status atual para o usuário."""
    rows = session.exec(
        select(UserFeatureFlag).where(UserFeatureFlag.user_id == user_id)
    ).all()
    stored = {row.flag_key: row.enabled for row in rows}
    return {flag.value: bool(stored.get(flag.value, False)) for flag in FeatureFlag}


def require_feature(flag: FeatureFlag) -> Callable[..., User]:
    """Dependência FastAPI que exige a feature flag habilitada na borda da rota."""

    def _dependency(
        session: Session = Depends(get_session),
        current_user: User = Depends(get_current_user),
    ) -> User:
        if not is_feature_enabled(session, current_user.id, flag):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Feature '{flag.value}' is not enabled for this user",
            )
        return current_user

    return _dependency


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.feature_flags",
        description="Manage per-user Finrott feature flags.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    valid_flags = [flag.value for flag in FeatureFlag]

    for action in ("enable", "disable"):
        sub = subparsers.add_parser(action, help=f"{action.capitalize()} a feature flag for a user")
        sub.add_argument("email", help="User email address")
        sub.add_argument("flag", choices=valid_flags, help="Feature flag key")

    list_parser = subparsers.add_parser("list", help="List feature flags for a user")
    list_parser.add_argument("email", help="User email address")

    return parser


def main(argv: list[str] | None = None, *, db_engine: object | None = None) -> int:
    """CLI para habilitar, desabilitar ou consultar flags de um usuário por e-mail."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    normalized_email = args.email.strip().lower()
    target_engine = db_engine if db_engine is not None else engine

    with Session(target_engine) as session:
        user = session.exec(select(User).where(User.email == normalized_email)).first()
        if user is None or user.id is None:
            print(f"User not found: {normalized_email}", file=sys.stderr)
            return 1

        if args.command == "list":
            flags = list_user_flags(session, user.id)
            for key, enabled in flags.items():
                state = "enabled" if enabled else "disabled"
                print(f"{key}: {state}")
            return 0

        enabled_value = args.command == "enable"
        flag = FeatureFlag(args.flag)
        set_feature_flag(session, user.id, flag, enabled_value)
        state = "enabled" if enabled_value else "disabled"
        print(f"{flag.value} {state} for {normalized_email} (user_id={user.id})")
        return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
