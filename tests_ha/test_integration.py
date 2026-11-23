"""config flow、sensor 建立、讀數累積、抄表日歸零、重啟還原、選項修改。

跑法：.venv 裝 pytest-homeassistant-custom-component 後 `python -m pytest`（見 README「開發與測試」）。
"""
from datetime import datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.taipower_estimate.const import DOMAIN

SRC = "sensor.meter_total"
DATA = {"source": SRC, "profile": "residential", "months": 2, "reading_day": 13, "reading_parity": "odd"}


@pytest.fixture
async def tz(hass: HomeAssistant):
    await hass.config.async_set_time_zone("Asia/Taipei")


def local(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=dt_util.get_default_time_zone())


async def setup_entry(hass, data=None, options=None) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="台電電費估算", data=data or DATA, options=options or {},
                            unique_id=(data or DATA)["source"])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def val(hass, key):
    return hass.states.get(f"sensor.taipower_{key}").state


async def test_config_flow_creates_entry(hass: HomeAssistant, tz) -> None:
    hass.states.async_set(SRC, "1000", {"unit_of_measurement": "kWh", "device_class": "energy"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"source": SRC, "profile": "commercial", "months": "1", "reading_day": 5.0,
         "reading_parity": "odd", "initial_used": 42},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"source": SRC, "profile": "commercial", "months": 1, "reading_day": 5,
                              "reading_parity": "odd", "initial_used": 42.0}
    await hass.async_block_till_done()
    assert hass.states.get("sensor.taipower_cycle_energy").state == "42.0"

    # 同一個電表 sensor 不能設定兩次
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    again = await hass.config_entries.flow.async_configure(
        again["flow_id"],
        {"source": SRC, "profile": "residential", "months": "2", "reading_day": 13, "reading_parity": "odd"},
    )
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "already_configured"


async def test_accumulates_and_extrapolates(hass: HomeAssistant, tz, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(local(2026, 7, 13, 0, 0))
    hass.states.async_set(SRC, "8000")
    await setup_entry(hass)
    states = {k: hass.states.get(f"sensor.taipower_{k}") for k in
              ("cycle_energy", "cycle_days", "cycle_progress", "cycle_estimate",
               "cycle_summer_ratio", "tier_price", "cycle_bill")}
    assert all(states.values()), states
    assert val(hass, "cycle_energy") == "0.0"
    assert val(hass, "cycle_estimate") == "unavailable"           # 分母 0 天

    freezer.move_to(local(2026, 8, 2, 0, 0))                      # 第 20 天
    hass.states.async_set(SRC, "8270")                           # 用了 270 度
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "270.0"
    assert float(val(hass, "cycle_days")) == 20.0
    assert val(hass, "cycle_estimate") == "810"                  # 270/20×60
    assert float(val(hass, "cycle_summer_ratio")) == 1.0
    assert float(val(hass, "tier_price")) == 3.80
    assert val(hass, "cycle_bill") == "2068"                     # 1.78×240 + 2.55×420 + 3.80×150 = 2068.2
    assert hass.states.get("sensor.taipower_cycle_bill").attributes["state_class"] == "total"  # 長期統計
    est = hass.states.get("sensor.taipower_cycle_estimate")
    assert est.attributes["confidence"] == "medium"
    assert hass.states.get("sensor.taipower_cycle_energy").attributes["partial_cycle"] is False


async def test_unavailable_source_is_ignored(hass: HomeAssistant, tz, freezer) -> None:
    freezer.move_to(local(2026, 11, 13, 0, 0))
    hass.states.async_set(SRC, "100")
    await setup_entry(hass)
    for v in ("unavailable", "unknown", "garbage", "103"):
        hass.states.async_set(SRC, v)
        await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "3.0"                    # 停電期間的度數在下一個讀數補回


async def test_resets_on_reading_day(hass: HomeAssistant, tz, freezer) -> None:
    freezer.move_to(local(2026, 9, 13, 0, 0))
    hass.states.async_set(SRC, "8000")
    await setup_entry(hass)
    freezer.move_to(local(2026, 11, 12, 23, 0))
    hass.states.async_set(SRC, "8700")
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "700.0"

    freezer.move_to(local(2026, 11, 13, 0, 0) + timedelta(seconds=1))
    async_fire_time_changed(hass, local(2026, 11, 13, 0, 0) + timedelta(seconds=1))
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "0.0"
    attrs = hass.states.get("sensor.taipower_cycle_energy").attributes
    assert attrs["period_start"].startswith("2026-11-13T00:00:00")
    assert attrs["next_reset"].startswith("2027-01-13T00:00:00")

    hass.states.async_set(SRC, "8705")
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "5.0"                    # 歸零當下的讀數 8700 是新基準


async def test_state_survives_reload(hass: HomeAssistant, tz, freezer) -> None:
    freezer.move_to(local(2026, 11, 13, 0, 0))
    hass.states.async_set(SRC, "100")
    entry = await setup_entry(hass)
    freezer.tick(timedelta(days=1))                              # 讀數要隔一段時間（同一瞬間跳 50 度會被當成異常）
    hass.states.async_set(SRC, "150")
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "50.0"
    freezer.tick(timedelta(hours=2))
    hass.states.async_set(SRC, "160")                            # 停機時電表持續走 → 差值補回
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "60.0"


async def test_options_change_profile(hass: HomeAssistant, tz, freezer) -> None:
    freezer.move_to(local(2026, 7, 1, 0, 0))
    hass.states.async_set(SRC, "0")
    entry = await setup_entry(hass, data={**DATA, "months": 1, "reading_day": 1})
    freezer.move_to(local(2026, 7, 11, 0, 0))
    hass.states.async_set(SRC, "140")
    await hass.async_block_till_done()
    assert val(hass, "cycle_bill") == "1091"                     # 住宅單月 420 度：1.78×120 + 2.55×210 + 3.80×90 = 1091.1

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"source": SRC, "profile": "commercial", "months": "1", "reading_day": 1, "reading_parity": "odd"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "140.0"                  # 換類別不影響已量到的度數
    assert val(hass, "cycle_estimate") == "420"
    assert val(hass, "cycle_bill") == "1233"                     # 2.71×330 + 3.76×90 = 1232.7


async def test_remove_entry_deletes_storage(hass: HomeAssistant, tz, hass_storage) -> None:
    hass.states.async_set(SRC, "100")
    entry = await setup_entry(hass)
    await hass.async_block_till_done()
    key = f"{DOMAIN}.{entry.entry_id}"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert key in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


# ---- 來源讀數異常：不合理的跳動不能灌進已用度數（GitHub issue #1）----

KWH = {"unit_of_measurement": "kWh", "device_class": "energy"}


async def feed(hass, freezer, readings, attrs=KWH, step=timedelta(minutes=5)):
    """每隔 step 送一筆來源讀數（第一筆在目前時間；之前要先 setup_entry）。"""
    for v in readings:
        freezer.tick(step)
        hass.states.async_set(SRC, str(v), attrs)
        await hass.async_block_till_done()


async def test_brief_drop_to_zero_then_back_is_not_counted(hass: HomeAssistant, tz, freezer, caplog) -> None:
    # 來源短暫回報 0、5 分鐘後彈回原水位：舊版把整個累積讀數 87,431.2 加進去
    freezer.move_to(local(2026, 11, 23, 2, 40))
    hass.states.async_set(SRC, "87430", KWH)
    await setup_entry(hass)
    await feed(hass, freezer, [87431, 0, 87431.2, 87431.5])
    # 87430→87431 計 1；掉到 0 當歸零（加 0）；彈回 87431.2 換算幾十萬 kW → 不計、重設基準；之後 +0.3
    assert val(hass, "cycle_energy") == "1.3"
    assert "not counted" in caplog.text


async def test_brief_drop_to_half_then_back_is_not_counted(hass: HomeAssistant, tz, freezer) -> None:
    # 掉到 50000（< 90%）再彈回：舊版一樣算成 87,432.2
    freezer.move_to(local(2026, 11, 23, 2, 40))
    hass.states.async_set(SRC, "87430", KWH)
    await setup_entry(hass)
    await feed(hass, freezer, [87431, 50000, 87431.2, 87431.5])
    assert val(hass, "cycle_energy") == "1.3"


async def test_single_upward_spike_is_not_counted(hass: HomeAssistant, tz, freezer) -> None:
    # 一筆向上的壞讀數、下一筆掉回正常：舊版加了尖峰再把掉回當換表，共 87,435
    freezer.move_to(local(2026, 11, 23, 2, 40))
    hass.states.async_set(SRC, "50", KWH)
    await setup_entry(hass)
    await feed(hass, freezer, [50.05, 87434.9, 50.1, 50.2])
    # 計 0.05；尖峰不計；掉回 50.1 當歸零但 50.1 度在 5 分鐘內＝601 kW → 也不計；50.1→50.2 計 0.1
    assert val(hass, "cycle_energy") == "0.15"


async def test_unit_change_is_converted_or_skipped(hass: HomeAssistant, tz, freezer, caplog) -> None:
    freezer.move_to(local(2026, 11, 23, 2, 40))
    hass.states.async_set(SRC, "87.3", KWH)
    await setup_entry(hass)
    await feed(hass, freezer, [87.4])
    # 來源改報 Wh：87434.9 Wh＝87.4349 kWh → 只多 0.0349（舊版把 87347.5 整段加進去）
    await feed(hass, freezer, [87434.9], attrs={"unit_of_measurement": "Wh", "device_class": "energy"})
    assert val(hass, "cycle_energy") == "0.135"
    # 功率單位不是電表讀數：跳過、記 warning，基準不動
    await feed(hass, freezer, [850, 900], attrs={"unit_of_measurement": "W", "device_class": "power"})
    assert val(hass, "cycle_energy") == "0.135"
    assert caplog.text.count("unit 'W'") == 1                       # 同一個單位只警告一次
    await feed(hass, freezer, [87.5])                               # 換回 kWh：87.4349 → 87.5
    assert val(hass, "cycle_energy") == "0.2"


async def test_upgrade_from_save_without_last_time(hass: HomeAssistant, tz, freezer, hass_storage) -> None:
    # 0.2.7 以前的存檔沒有 last_time：讀得進來，升級重開後的第一筆照常計入，之後有上限
    freezer.move_to(local(2026, 11, 23, 9, 0))
    hass_storage[f"{DOMAIN}.old_entry"] = {
        "version": 1, "minor_version": 1, "key": f"{DOMAIN}.old_entry",
        "data": {"period_start": "2026-11-13T00:00:00+08:00", "measure_start": "2026-11-13T00:00:00+08:00",
                 "used": 100.0, "last_value": 8100.0, "schedule_sig": "2/13/odd", "source": SRC},
    }
    hass.states.async_set(SRC, "8102", KWH)
    entry = MockConfigEntry(domain=DOMAIN, title="台電電費估算", data=DATA, entry_id="old_entry", unique_id=SRC)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert val(hass, "cycle_energy") == "102.0"                      # 停機期間的 2 度補回
    await feed(hass, freezer, [0, 8102.5])                           # 掉到 0 再彈回：彈回那筆不計
    assert val(hass, "cycle_energy") == "102.0"
    await feed(hass, freezer, [8103])
    assert val(hass, "cycle_energy") == "102.5"


FORM = {"profile": "residential", "months": "2", "reading_day": 13, "reading_parity": "odd"}


@pytest.mark.parametrize(
    ("attrs", "error"),
    [
        ({"unit_of_measurement": "W", "device_class": "power"}, "source_is_power"),
        ({"unit_of_measurement": "kW"}, "source_is_power"),                  # 沒標 device_class 也靠單位擋
        ({"unit_of_measurement": "Wh", "device_class": "energy"}, "source_not_kwh"),
    ],
)
async def test_config_flow_rejects_unusable_source(hass: HomeAssistant, tz, attrs, error) -> None:
    hass.states.async_set("sensor.vue_1min", "850", attrs)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": "sensor.vue_1min", **FORM})
    assert result["type"] is FlowResultType.FORM                  # 留在表單，不建立 entry
    assert result["errors"] == {"source": error}
    assert not hass.config_entries.async_entries(DOMAIN)

    # 改選 kWh 累積 sensor 就能過
    hass.states.async_set(SRC, "1000", {"unit_of_measurement": "kWh", "device_class": "energy"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": SRC, **FORM})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options_flow_rejects_power_source(hass: HomeAssistant, tz, freezer) -> None:
    freezer.move_to(local(2026, 7, 13, 0, 0))
    hass.states.async_set(SRC, "8000", {"unit_of_measurement": "kWh", "device_class": "energy"})
    entry = await setup_entry(hass)
    hass.states.async_set("sensor.vue_1min", "850", {"unit_of_measurement": "W", "device_class": "power"})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"source": "sensor.vue_1min", **FORM})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"source": "source_is_power"}
    assert entry.options == {}                                    # 沒存進去


# ---- Emporia Vue：entity registry 認出 platform emporia_vue，建議同迴路的 `_1mon` ----

def add_vue_channel(hass, channel, name, scales=("instant", "1D", "1MON"), disabled=()):
    """照 emporia_vue 原始碼的命名建一個迴路：每個迴路一個 device，三個 sensor（`_1min`／`_1d`／`_1mon`）。"""
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    cfg = MockConfigEntry(domain="emporia_vue", title="Emporia Vue")
    cfg.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=cfg.entry_id,
                                                 identifiers={("emporia_vue", f"123456-{channel}")})
    ids = {}
    for scale in scales:
        suffix = {"instant": "1min", "1D": "1d", "1MON": "1mon"}[scale]
        e = er.async_get(hass).async_get_or_create(
            "sensor", "emporia_vue", f"sensor.emporia_vue.{scale}.123456-{channel}",
            config_entry=cfg, device_id=dev.id, suggested_object_id=f"{name}_{suffix}",
            disabled_by=er.RegistryEntryDisabler.USER if scale in disabled else None)
        ids[suffix] = e.entity_id
    return ids


async def test_vue_power_sensor_points_to_same_circuit_month(hass: HomeAssistant, tz) -> None:
    vue = add_vue_channel(hass, "1,2,3", "energy_monitor_123")
    other = add_vue_channel(hass, "7", "dryer")                       # 別的迴路不能被推薦
    hass.states.async_set(vue["1min"], "330", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set(vue["1mon"], "239.3", {"unit_of_measurement": "kWh", "device_class": "energy"})
    assert vue["1mon"] == "sensor.energy_monitor_123_1mon" and other["1mon"] != vue["1mon"]

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": vue["1min"], **FORM})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"source": "source_vue_power"}
    assert result["description_placeholders"]["suggestion"] == "sensor.energy_monitor_123_1mon"
    assert source_default(result) == "sensor.energy_monitor_123_1mon"   # 重新顯示的表單已改填建議

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": vue["1mon"], **FORM})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["source"] == "sensor.energy_monitor_123_1mon"


async def test_vue_day_sensor_is_steered_to_month(hass: HomeAssistant, tz) -> None:
    vue = add_vue_channel(hass, "1,2,3", "energy_monitor_123")
    hass.states.async_set(vue["1d"], "5.1", {"unit_of_measurement": "kWh", "device_class": "energy"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": vue["1d"], **FORM})
    assert result["errors"] == {"source": "source_vue_day"}
    assert result["description_placeholders"]["suggestion"] == vue["1mon"]
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_vue_without_enabled_month_falls_back_to_generic_power_error(hass: HomeAssistant, tz) -> None:
    vue = add_vue_channel(hass, "1,2,3", "energy_monitor_123", disabled=("1MON",))
    hass.states.async_set(vue["1min"], "330", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set(vue["1d"], "5.1", {"unit_of_measurement": "kWh", "device_class": "energy"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": vue["1min"], **FORM})
    assert result["errors"] == {"source": "source_is_power"}          # 找不到可推薦的 `_1mon`，不亂指
    assert result["description_placeholders"]["suggestion"] == ""
    # 每日版在沒有月版可推薦時照舊放行（可用，只是漏較多）
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": vue["1d"], **FORM})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_vue_month_sensor_is_accepted_as_is(hass: HomeAssistant, tz) -> None:
    vue = add_vue_channel(hass, "1,2,3", "energy_monitor_123")
    hass.states.async_set(vue["1mon"], "239.3", {"unit_of_measurement": "kWh", "device_class": "energy",
                                                 "state_class": "total"})   # emporia_vue 的月版是 total，不是 total_increasing
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": vue["1mon"], **FORM})
    assert result["type"] is FlowResultType.CREATE_ENTRY


def source_default(result):
    """表單裡「來源」欄位目前的預設值（沒有預設就是 None）。"""
    import voluptuous as vol
    key = next(k for k in result["data_schema"].schema if k == "source")
    return None if key.default is vol.UNDEFINED else key.default()


async def test_wizard_defaults_to_whole_home_month_sensor(hass: HomeAssistant, tz) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert source_default(result) is None                              # 沒有 Vue：不預設
    hass.config_entries.flow.async_abort(result["flow_id"])

    add_vue_channel(hass, "7", "dryer")
    add_vue_channel(hass, "8", "oven")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert source_default(result) is None                              # 只有分路、有兩個：不猜
    hass.config_entries.flow.async_abort(result["flow_id"])

    add_vue_channel(hass, "1,2,3", "energy_monitor_123")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert source_default(result) == "sensor.energy_monitor_123_1mon"  # 整戶頻道唯一 → 預設它


async def test_options_flow_steers_vue_power_to_month(hass: HomeAssistant, tz, freezer) -> None:
    freezer.move_to(local(2026, 7, 13, 0, 0))
    vue = add_vue_channel(hass, "1,2,3", "energy_monitor_123")
    hass.states.async_set(vue["1mon"], "8000", {"unit_of_measurement": "kWh", "device_class": "energy"})
    hass.states.async_set(vue["1min"], "330", {"unit_of_measurement": "W", "device_class": "power"})
    entry = await setup_entry(hass, {**DATA, "source": vue["1mon"]})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"source": vue["1min"], **FORM})
    assert result["errors"] == {"source": "source_vue_power"}
    assert result["description_placeholders"]["suggestion"] == vue["1mon"]
    assert entry.options == {}
