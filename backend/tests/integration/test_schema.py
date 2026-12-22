from alembic import command

from .conftest import alembic_config


def test_migrations_match_the_models(empty_template: str) -> None:
    command.check(alembic_config(empty_template))


def test_migrations_can_be_reversed(empty_template: str) -> None:
    command.downgrade(alembic_config(empty_template), "base")
    command.upgrade(alembic_config(empty_template), "head")
