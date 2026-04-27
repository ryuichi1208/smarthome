from __future__ import annotations

import sys

import typer
from pydantic import ValidationError

from smarthome.config import Settings
from smarthome.logging import configure_logging, get_logger
from smarthome.mackerel.client import MackerelAPIError
from smarthome.switchbot.client import SwitchBotAPIError

EXIT_OK = 0
EXIT_CONFIG_ERROR = 1
EXIT_SWITCHBOT_ERROR = 2
EXIT_MACKEREL_ERROR = 3

app = typer.Typer(
    add_completion=False,
    help="SwitchBot Hub3 → Mackerel metrics forwarder.",
)
metrics_app = typer.Typer(help="Metric-related commands.")
app.add_typer(metrics_app, name="metrics")
devices_app = typer.Typer(help="SwitchBot device commands.")
app.add_typer(devices_app, name="devices")
dashboards_app = typer.Typer(help="Mackerel dashboard commands.")
app.add_typer(dashboards_app, name="dashboards")
circulator_app = typer.Typer(help="SwitchBot circulator commands.")
app.add_typer(circulator_app, name="circulator")

log = get_logger(__name__)


def _load_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        configure_logging("INFO")
        log.error("config.invalid", errors=exc.errors())
        raise typer.Exit(code=EXIT_CONFIG_ERROR) from exc


@metrics_app.command("push")
def metrics_push() -> None:
    """Fetch SwitchBot Hub3 sensor values once and post them to Mackerel."""
    settings = _load_settings()
    configure_logging(settings.log_level)

    from smarthome.commands.metrics_push import MetricsPushError, execute_push

    try:
        execute_push(settings)
    except SwitchBotAPIError as exc:
        log.error("metrics_push.switchbot_failed", error=str(exc))
        raise typer.Exit(code=EXIT_SWITCHBOT_ERROR) from exc
    except MackerelAPIError as exc:
        log.error("metrics_push.mackerel_failed", error=str(exc))
        raise typer.Exit(code=EXIT_MACKEREL_ERROR) from exc
    except MetricsPushError as exc:
        log.error("metrics_push.failed", error=str(exc))
        raise typer.Exit(code=EXIT_SWITCHBOT_ERROR) from exc


@devices_app.command("list")
def devices_list(
    device_type: str | None = typer.Option(
        None,
        "--type",
        help="Filter by SwitchBot device type (e.g. 'Hub 3', 'Plug Mini (JP)').",
    ),
    as_json: bool = typer.Option(
        False,
        "--json",
        help="Print as JSON instead of a human-readable table.",
    ),
) -> None:
    """List SwitchBot devices visible from the configured account."""
    settings = _load_settings()
    configure_logging(settings.log_level)

    from smarthome.commands.devices_list import execute_devices_list

    try:
        output = execute_devices_list(settings, device_type=device_type, as_json=as_json)
    except SwitchBotAPIError as exc:
        log.error("devices_list.switchbot_failed", error=str(exc))
        raise typer.Exit(code=EXIT_SWITCHBOT_ERROR) from exc

    typer.echo(output)


@dashboards_app.command("apply")
def dashboards_apply(
    name: str = typer.Option(
        "SwitchBot Hub3",
        "--name",
        help="Dashboard title.",
    ),
    url_path: str = typer.Option(
        "smarthome-hub3",
        "--url-path",
        help="Dashboard urlPath (used to upsert).",
    ),
) -> None:
    """Create or update the SwitchBot Hub3 dashboard in Mackerel."""
    settings = _load_settings()
    configure_logging(settings.log_level)

    from smarthome.commands.dashboards_apply import execute_dashboards_apply

    try:
        outcome = execute_dashboards_apply(
            settings, name=name, url_path=url_path
        )
    except SwitchBotAPIError as exc:
        log.error("dashboards_apply.switchbot_failed", error=str(exc))
        raise typer.Exit(code=EXIT_SWITCHBOT_ERROR) from exc
    except MackerelAPIError as exc:
        log.error("dashboards_apply.mackerel_failed", error=str(exc))
        raise typer.Exit(code=EXIT_MACKEREL_ERROR) from exc

    typer.echo(
        f"{outcome.action} dashboard id={outcome.dashboard_id} urlPath={outcome.url_path} widgets={outcome.widget_count}"
    )


@circulator_app.command("on")
def circulator_on(
    device_id: str | None = typer.Option(
        None, "--device-id", help="Override SWITCHBOT_CIRCULATOR_DEVICE_ID."
    ),
) -> None:
    """Turn the SwitchBot circulator on."""
    _run_circulator(command="turnOn", device_id=device_id)


@circulator_app.command("off")
def circulator_off(
    device_id: str | None = typer.Option(
        None, "--device-id", help="Override SWITCHBOT_CIRCULATOR_DEVICE_ID."
    ),
) -> None:
    """Turn the SwitchBot circulator off."""
    _run_circulator(command="turnOff", device_id=device_id)


def _run_circulator(*, command: str, device_id: str | None) -> None:
    settings = _load_settings()
    configure_logging(settings.log_level)

    from smarthome.commands.circulator import execute_circulator_command

    try:
        execute_circulator_command(settings, command=command, device_id=device_id)
    except ValueError as exc:
        log.error("circulator.config_error", error=str(exc))
        raise typer.Exit(code=EXIT_CONFIG_ERROR) from exc
    except SwitchBotAPIError as exc:
        log.error("circulator.switchbot_failed", error=str(exc), command=command)
        raise typer.Exit(code=EXIT_SWITCHBOT_ERROR) from exc

    typer.echo(f"circulator command sent: {command}")


@app.command("run")
def run(
    interval: float | None = typer.Option(
        None,
        "--interval",
        help="Loop interval in seconds (defaults to SMARTHOME_RUN_INTERVAL).",
    ),
) -> None:
    """Run the metrics forwarder in a loop until interrupted."""
    settings = _load_settings()
    configure_logging(settings.log_level)

    effective_interval = interval if interval is not None else settings.run_interval

    from smarthome.commands.run import execute_run

    execute_run(settings, effective_interval)


def main() -> None:
    sys.exit(app())


if __name__ == "__main__":
    main()
