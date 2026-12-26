"""La integración completa dentro de Home Assistant, con un radar simulado."""

from datetime import timedelta

import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.radar_granizo import radar
from custom_components.radar_granizo.const import DOMAIN, VERSION, WEB_URL

from .simulator import publish

LAT, LON = -34.6177, -68.3301
HOME = radar.to_km(LAT, LON)
OPTIONS = {"latitude": LAT, "longitude": LON, "radius": 30, "probability": 50}
NOW = "2026-12-17 02:00:10+00:00"


@pytest.fixture(autouse=True)
def http_ok(hass, monkeypatch):
    async def fast(_):
        return None

    monkeypatch.setattr("custom_components.radar_granizo.coordinator.asyncio.sleep", fast)


def serve(mock, files):
    mock.clear_requests()
    for path, body in files.items():
        mock.get(WEB_URL + path, content=body)


async def setup(hass, mock, options=OPTIONS, **storm):
    serve(mock, publish(dt_util.utcnow().replace(second=0, microsecond=0), HOME, **storm))
    entry = MockConfigEntry(domain=DOMAIN, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def st(hass, entity):
    return hass.states.get(entity).state


@pytest.mark.freeze_time(NOW)
async def test_storm_coming(hass, aioclient_mock):
    entry = await setup(hass, aioclient_mock)
    assert st(hass, "sensor.radar_granizo_estado") == "viene"
    assert st(hass, "binary_sensor.radar_granizo_viene_hacia_casa") == "on"
    assert 25 < float(st(hass, "sensor.radar_granizo_distancia")) < 40
    assert st(hass, "sensor.radar_granizo_direccion") == "O"
    assert st(hass, "sensor.radar_granizo_rumbo") == "E"
    assert float(st(hass, "sensor.radar_granizo_velocidad")) == pytest.approx(36, abs=6)
    assert 35 < float(st(hass, "sensor.radar_granizo_llegada")) < 65
    assert entry.runtime_data._clutter is not None and entry.runtime_data._clutter.any()
    assert len(entry.runtime_data.frames["dbz"]) == 31


@pytest.mark.freeze_time(NOW)
async def test_radius_changes_without_download(hass, aioclient_mock):
    await setup(hass, aioclient_mock, speed=(-0.6, 0.0), start=(-50.0, 0.0))  # se aleja
    assert st(hass, "sensor.radar_granizo_estado") == "lejos"
    assert st(hass, "binary_sensor.radar_granizo_en_radio") == "off"
    calls = aioclient_mock.call_count
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.radar_granizo_radio", "value": 60}, blocking=True
    )
    await hass.async_block_till_done()
    assert st(hass, "number.radar_granizo_radio") == "60.0"
    assert st(hass, "binary_sensor.radar_granizo_en_radio") == "on"
    assert st(hass, "binary_sensor.radar_granizo_viene_hacia_casa") == "off"
    assert aioclient_mock.call_count == calls


@pytest.mark.freeze_time(NOW)
async def test_clear_sky(hass, aioclient_mock):
    await setup(hass, aioclient_mock, peak=0)
    # Nunca tiene que decir "Seguro".
    for key in ("en_radio", "viene_hacia_casa"):
        assert "device_class" not in hass.states.get(f"binary_sensor.radar_granizo_{key}").attributes
    assert st(hass, "sensor.radar_granizo_estado") == "sin_granizo"
    assert st(hass, "sensor.radar_granizo_distancia") == "unknown"
    assert st(hass, "binary_sensor.radar_granizo_en_radio") == "off"


@pytest.mark.parametrize("failure", ["offline", "frozen"])
async def test_never_says_safe_without_data(hass, aioclient_mock, freezer, failure):
    """Si el radar se cae o se congela, las alertas no quedan en "sin peligro"."""
    freezer.move_to(NOW)
    await setup(hass, aioclient_mock, peak=0)
    if failure == "offline":
        aioclient_mock.clear_requests()
        aioclient_mock.get(WEB_URL + "file_list.json", exc=aiohttp.ClientError)
    for _ in range(12):
        freezer.tick(timedelta(minutes=2, seconds=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert st(hass, "binary_sensor.radar_granizo_en_radio") == "unavailable"
    assert st(hass, "binary_sensor.radar_granizo_viene_hacia_casa") == "unavailable"
    assert st(hass, "sensor.radar_granizo_estado") == "sin_datos"
    assert st(hass, "binary_sensor.radar_granizo_radar_sin_datos") == "on"


async def test_retry_when_site_down(hass, aioclient_mock):
    aioclient_mock.get(WEB_URL + "file_list.json", status=500)
    entry = MockConfigEntry(domain=DOMAIN, options=OPTIONS)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.freeze_time(NOW)
async def test_config_flow(hass, aioclient_mock):
    serve(aioclient_mock, publish(dt_util.utcnow().replace(second=0), HOME, peak=0, minutes=10, old=False))
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    data = {"location": {"latitude": -34.6, "longitude": -58.4}, "radius": 30, "probability": 50}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    assert flow["errors"] == {"location": "outside"}
    data["location"] = {"latitude": LAT, "longitude": LON}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    assert flow["type"] == "create_entry"
    await hass.async_block_till_done(wait_background_tasks=True)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    opts = await hass.config_entries.options.async_init(entry.entry_id)
    data["radius"] = 45
    await hass.config_entries.options.async_configure(opts["flow_id"], data)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.options["radius"] == 45
    assert st(hass, "number.radar_granizo_radio") == "45.0"


@pytest.mark.freeze_time(NOW)
async def test_card_api(hass, aioclient_mock, hass_ws_client, hass_client, hass_client_no_auth):
    await setup(hass, aioclient_mock)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "radar_granizo/subscribe"})
    assert (await ws.receive_json())["success"]
    event = (await ws.receive_json())["event"]
    assert event["status"] == "viene" and event["cells"][0]["track"]
    url = f"/api/radar_granizo/granizo/{event['frames']['granizo'][-1]}.png"
    assert (await (await hass_client()).get(url)).status == 200
    assert (await (await hass_client_no_auth()).get(url)).status == 401
    client = await hass_client()
    assert (await client.get("/api/radar_granizo/granizo/xx.png")).status == 400
    assert (await client.get(f"/{DOMAIN}/{VERSION}/radar-granizo-card.js")).status == 200


@pytest.mark.freeze_time(NOW)
async def test_unload(hass, aioclient_mock):
    entry = await setup(hass, aioclient_mock)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.freeze_time(NOW)
async def test_two_storms_main_is_the_one_coming(hass, aioclient_mock):
    """Una cerca que se aleja y otra más lejos que viene: los datos son de la que viene."""
    await setup(hass, aioclient_mock, speed=(-0.6, 0.0), start=(0.0, 22.0), extra=[((0.6, 0.0), (-40.0, 0.0))])
    assert st(hass, "sensor.radar_granizo_estado") == "viene"
    assert st(hass, "sensor.radar_granizo_direccion") == "O"
    assert st(hass, "sensor.radar_granizo_rumbo") == "E"
    assert float(st(hass, "sensor.radar_granizo_distancia")) > 25
    assert st(hass, "sensor.radar_granizo_tormentas_en_radio") == "1"
    event = hass.states.get("event.radar_granizo_aviso")
    assert event.attributes["event_type"] == "viene"
    assert event.attributes["direccion"] == "O"


async def test_one_alert_per_storm(hass, aioclient_mock, freezer):
    """El aviso sale una vez por tormenta, y otra vez si aparece una nueva que viene."""
    freezer.move_to(NOW)
    await setup(hass, aioclient_mock)
    first = hass.states.get("event.radar_granizo_aviso").attributes["celula"]
    fired = []
    hass.bus.async_listen(
        "state_changed",
        lambda e: e.data["entity_id"] == "event.radar_granizo_aviso"
        and fired.append(e.data["new_state"].attributes.get("celula")),
    )

    async def tick(minute, extra=()):
        freezer.tick(timedelta(minutes=2))
        # La primera sigue su camino hacia el este; `extra` son tormentas nuevas.
        serve(aioclient_mock, publish(
            dt_util.utcnow().replace(second=0, microsecond=0), HOME,
            start=(-40.0 + 0.6 * minute, 0.0), minutes=0, old=False, extra=extra,
        ))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    for m in (2, 4, 6):  # la misma tormenta sigue viniendo: no se repite
        await tick(m)
    assert fired == []
    for m in range(8, 26, 2):  # aparece otra desde el norte, que baja
        await tick(m, extra=[((0.0, 0.6), (5.0, -50.0 + 0.6 * (m - 8)))])
    assert len(fired) == 1 and fired[0] != first


async def test_restart_does_not_repeat_alert(hass, aioclient_mock, freezer):
    """Reiniciar (o actualizar) con una tormenta en camino no vuelve a avisar de la misma."""
    freezer.move_to(NOW)
    entry = await setup(hass, aioclient_mock)
    first = hass.states.get("event.radar_granizo_aviso")
    assert first.attributes["event_type"] == "viene"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=2))
    serve(aioclient_mock, publish(dt_util.utcnow().replace(second=0, microsecond=0), HOME, start=(-38.8, 0.0)))
    fired = []
    hass.bus.async_listen(
        "state_changed",
        lambda e: e.data["entity_id"] == "event.radar_granizo_aviso"
        and e.data["new_state"] is not None
        and e.data["new_state"].state not in ("unknown", "unavailable", first.state)
        and fired.append(e.data["new_state"].attributes.get("celula")),
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.radar_granizo_estado").state == "viene"
    assert fired == []


async def test_recovers_after_outage(hass, aioclient_mock, freezer):
    """Después de un corte del radar, vuelve sola en cuanto hay imágenes nuevas."""
    freezer.move_to(NOW)
    await setup(hass, aioclient_mock, peak=0)
    aioclient_mock.clear_requests()
    aioclient_mock.get(WEB_URL + "file_list.json", exc=aiohttp.ClientError)
    for _ in range(12):
        freezer.tick(timedelta(minutes=2, seconds=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert st(hass, "sensor.radar_granizo_estado") == "sin_datos"
    serve(aioclient_mock, publish(dt_util.utcnow().replace(second=0, microsecond=0), HOME, peak=0, minutes=10, old=False))
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert st(hass, "sensor.radar_granizo_estado") == "sin_granizo"
    assert st(hass, "binary_sensor.radar_granizo_radar_sin_datos") == "off"
