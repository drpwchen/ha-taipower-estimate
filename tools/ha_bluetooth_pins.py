"""印出已安裝的 Home Assistant 自己釘的藍牙套件版本（pip requirements 格式）。

跑 tests_ha 用：HA core 只透過 home-assistant-bluetooth 要求 `habluetooth>=4.0`，pip 會裝到最新版；
新版拿掉測試外掛要 patch 的函式，整組測試在 setup 就失敗。實際運行的 HA 裝的是這份清單裡的版本。

用法：python tools/ha_bluetooth_pins.py > bluetooth-pins.txt && pip install -r bluetooth-pins.txt
"""
import importlib.util
import json
from pathlib import Path

ha = Path(importlib.util.find_spec("homeassistant").origin).parent
manifest = json.loads((ha / "components" / "bluetooth" / "manifest.json").read_text(encoding="utf-8"))
print("\n".join(manifest["requirements"]))
