"""Comandos de consola: `python -m rigor.cli create-admin` o `reset-password`."""

import argparse
import sys
from collections.abc import Sequence
from getpass import getpass

from rigor.application.access.passwords import ResetPasswordFromConsole
from rigor.application.access.setup import CreateAdministratorFromConsole
from rigor.bootstrap import AccessServices, Container, build_access_services, build_container
from rigor.config import load_settings
from rigor.domain.errors import DomainError
from rigor.logs import configure_logging


def main(arguments: Sequence[str] | None = None) -> None:
    options = _parse(arguments)
    settings = load_settings()
    configure_logging(settings.log_level)
    container = build_container(settings)
    try:
        services = build_access_services(settings, container)
        if options.command == "create-admin":
            _create_administrator(container, services, options.name, options.email)
        else:
            _reset_password(container, services, options.email)
    except DomainError as error:
        sys.exit(f"Error: {error}")
    finally:
        container.close()


def _parse(arguments: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="rigor.cli", description="Administración de Rigor")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="crea el primer administrador")
    create.add_argument("--name", required=True)
    create.add_argument("--email", required=True)
    reset = commands.add_parser("reset-password", help="cambia la contraseña de una cuenta")
    reset.add_argument("--email", required=True)
    return parser.parse_args(arguments)


def _create_administrator(
    container: Container, services: AccessServices, name: str, email: str
) -> None:
    create = CreateAdministratorFromConsole(container.open_unit_of_work, services.passwords)
    create(name=name, email=email, password=_ask_password())
    sys.stdout.write("Administrador creado.\n")


def _reset_password(container: Container, services: AccessServices, email: str) -> None:
    reset = ResetPasswordFromConsole(container.open_unit_of_work, services.password_replacement)
    reset(email=email, password=_ask_password())
    sys.stdout.write("Contraseña cambiada. Se cerraron todas las sesiones de la cuenta.\n")


def _ask_password() -> str:
    # No se acepta como argumento: quedaría en el historial de la consola.
    password = getpass("Contraseña: ")
    if getpass("Repetir contraseña: ") != password:
        sys.exit("Error: las contraseñas no coinciden")
    return password


if __name__ == "__main__":
    main()
