"""Energía de las estadísticas de Home Assistant. La base de datos arranca antes que nada."""

from datetime import date, timedelta
from types import SimpleNamespace

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.naturgy_energia import energy
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.util import dt as dt_util


async def test_energy_from_statistics(recorder_mock, hass, freezer):
    """Hoy y desde la última factura salen de las estadísticas, por horas."""
    await hass.config.async_set_time_zone("Europe/Madrid")
    freezer.move_to("2026-06-10 12:30:00+00:00")
    start = dt_util.start_of_local_day(date(2026, 6, 1))
    rows = [{"start": start + timedelta(hours=i), "state": i, "sum": i} for i in range(24 * 9 + 14)]
    async_import_statistics(hass, {
        "has_mean": False, "mean_type": StatisticMeanType.NONE, "has_sum": True, "name": None,
        "source": "recorder", "statistic_id": "sensor.out", "unit_class": "energy", "unit_of_measurement": "kWh",
    }, rows)
    await async_wait_recording_done(hass)
    entry = MockConfigEntry(options={"energy": {"grid_export": "sensor.out"}})
    reader = energy.EnergyReader(hass, entry, SimpleNamespace(data=None))
    await reader._async_read_totals()
    reading = reader.reading
    assert reading["hoy"] == {"exportado": 14}
    assert reading["horas"]["exportado"] == [1] * 14 + [0] * 10
    assert reading["desde"] == "2026-06-01"
    assert reading["periodo"]["exportado"] == 24 * 9 + 13
    # Lo que no hay aquí llega del otro servidor, y lo de aquí manda.
    reader.async_set_remote({"ahora": {"solar": 5}, "periodo": {"exportado": 1, "importado": 2}})
    assert reader.reading["periodo"] == {"exportado": 24 * 9 + 13, "importado": 2}
    assert reader.reading["ahora"] == {"solar": 5}
    freezer.tick(timedelta(minutes=6))
    assert reader.reading["ahora"] == {}
    assert reader.reading["periodo"]["importado"] == 2
