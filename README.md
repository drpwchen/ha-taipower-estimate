# 台電電費估算 for Home Assistant（ha-taipower-estimate）

**還沒收到帳單，就知道這期電費大概多少。** 在 Home Assistant 介面點幾下就裝好，不用寫 YAML，
用你家既有的電表 sensor 算出這期（兩個月或一個月）的預估度數、落在哪一級、預估電費。

> 📖 來由與用法：[智慧家庭的電力誤報，與這個電費估算的由來](https://drpwchen.com/posts/smart-home-power-false-alarms/)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![GitHub Release](https://img.shields.io/github/v/release/drpwchen/ha-taipower-estimate)](https://github.com/drpwchen/ha-taipower-estimate/releases)
[![Validate](https://github.com/drpwchen/ha-taipower-estimate/actions/workflows/validate.yml/badge.svg)](https://github.com/drpwchen/ha-taipower-estimate/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 一鍵安裝

[![在 Home Assistant 開啟](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=drpwchen&repository=ha-taipower-estimate&category=integration)

按上面的按鈕 → 在 Home Assistant 裡按 **Install** → 填設定精靈，就完成了。
（2026.11 以上開內建 Marketplace，更舊的版本開 HACS；手動步驟見[安裝](#安裝)。）

唯一的前提：你已經有一個**電表累積度數**的 sensor（單位 kWh、只增不減，例如 Emporia、Shelly、智慧電表整合的 total energy）。
如果你只有「功率（W）」的 sensor，或用的是 Emporia Vue，先看[只有功率 sensor 或用 Emporia Vue](#只有功率-sensor-或用-emporia-vue)，多一步就好。

**需求與費用**：Home Assistant（`hacs.json` 標的最低版本為 2024.12）；不需要 GPU、帳號或 API key，免費。

> 🧋 省了你時間的話，[請我喝杯飲料](https://drpwchen.com/support/)。

## 長這樣

設定精靈（中文介面下全中文；週期中途安裝也行，填「這期已用度數」第一期就準）：

<img src="docs/images/setup-wizard.png" alt="設定精靈：選電表 sensor、電價類別、抄表週期、抄表日" width="560">

裝好後多出七個 sensor（下圖是作者家實際運作中的數字，HA 系統語言設英文時的顯示）：

<img src="docs/images/sensors.png" alt="七個 sensor：預估電費 NT$1,367、預估整期 656 度、已量測 32 天、這期已用 350 度、週期進度 53%、夏月占比、級距電價 2.26" width="560">

這期用了 350 度、過了 32 天 → 外推整期 656 度 → 落在 2.26 元那一級 → 預估 1,367 元。每一步都是一個 sensor，
可以放進儀表板、Energy 面板的電價，或寫成「預估電費超過 N 元就通知」。

## 跟其他台電電費整合不一樣的地方

- **看得到分母。** 「週期已過天數」是獨立的 sensor；分母不到 3 天，預估、電價、電費全部 `unavailable`，不會在抄表日 00:01 因為「一分鐘的用電 × 60 天」跳到最高級。
- **只有一個地方會歸零**：抄表日 00:00（整合用設定裡的抄表日；package 用 `utility_meter` 的 cron）。沒有別的自動化在重設。
- **沒有外部 API、沒有帳密、沒有 cookie。** 只吃你本來就有的電表總累積度數 sensor，所以不會因為台電改網站而壞。
- **費率單一來源**：`tariff/rates.json`，每個數字附台電官方 PDF 連結。台電調價時發新版，Home Assistant 會提示更新，
  不用自己重抄 YAML。

> 授權：[MIT](LICENSE)。費率數字取自台電公開電價表，以台電官方公告為準。這是估算，不是帳單——先看[限制](#限制先讀完再信數字)。

## 安裝

兩種裝法都需要一個**電表累積度數**的 sensor（單位 kWh、只增不減，`state_class: total_increasing`）。
只有功率（W／kW）的 sensor 不能直接用，做法見下一節。

### 只有功率 sensor 或用 Emporia Vue

**先分辨你的 sensor 是哪一種**（開發者工具 → 狀態，看單位）：

| 單位 | 是什麼 | 能不能當來源 |
|---|---|---|
| kWh，一直往上加 | 累積度數 | ✅ 直接用 |
| kWh，但每天／每月歸零（例如 Emporia Vue 的「今日」「本月」） | 一段時間內的度數 | ⚠️ 整合版可用（月版最好），見下 |
| W／kW | 功率（現在用多快） | ❌ 要先用 Integration helper 積成 kWh |
| Wh／MWh | 單位差 1000 倍 | ❌ 先換成 kWh |

設定精靈會擋掉功率與 Wh 的 sensor，並提示該怎麼做，不會讓你裝完才發現度數不對。

**只有功率 sensor：建一個 Integration helper**（做法依 [Integral 官方文件](https://www.home-assistant.io/integrations/integration/)）

1. 設定 → 裝置與服務 → **輔助程式（Helpers）** → 建立輔助程式 → **積分感測器（Integral sensor）**。
2. 填：
   - **輸入感測器**：你的功率 sensor。
   - **積分方法**：來源是「每分鐘平均」或會長時間維持同一個值的功率，選 **left**（官方文件：來源長時間不變時，left 比 trapezoidal 準）；
     來源是連續變動、每幾秒更新的瞬時功率，選 **trapezoidal**。
   - **公制前綴（Metric prefix）**：來源單位是 W 選 **k**（W → kW）；來源已經是 kW 就不選。
   - **時間單位（Time unit）**：**小時（h）**。合起來輸出單位是 kWh。
   - **最大子區間（Max sub-interval）**（選填）：來源沒變化時也定時積分，例如 `00:01:00`。功率很穩定、很少更新的 sensor 建議設。
3. 建好後，在這個整合的設定精靈選**那個 helper**，不要選原本的功率 sensor。

注意：helper 從建立那刻從 0 開始積，所以第一期請在精靈的「這期已用度數」填你從抄表日到現在用了多少度，第一期才準。

**用 Emporia Vue 的人**

Emporia Vue 整合（HACS 的 `emporia_vue`）每個頻道（迴路）各有三個 sensor。下面是照該整合的
[原始碼](https://github.com/magico13/ha-emporia-vue/blob/3e4cd1f0f621be11527171ffcbd64a63ae90e3b8/custom_components/emporia_vue/sensor.py#L116-L128)
（`CurrentVuePowerSensor`，2026-11-18 讀的版本）整理的，並對過作者家實機的數值（`_1min` 約 325–334、`_1mon` 兩分鐘從 239.3299 長到 239.3409，
增量剛好是 330 W × 2 分鐘 ≈ 0.011 kWh）：

| 後綴（舊版實體 ID） | 新版顯示名稱 | 是什麼 | 單位／device class／state class | 當來源？ |
|---|---|---|---|---|
| `_1min` | Power Minute Average | 這一分鐘的平均**功率** | W／`power`／`measurement` | ❌ 是功率，不能直接當來源 |
| `_1d` | Energy Today | 今天用了幾度，每天 00:00 歸零 | kWh／`energy`／`total` | ⚠️ 能用，但每天歸零一次，不建議 |
| `_1mon` | Energy This Month | 這個計費月用了幾度，每月歸零 | kWh／`energy`／`total` | ✅ **選這個** |

（實體 ID 的結尾看你什麼時候裝的：作者家是 `_1min`／`_1d`／`_1mon`；上面原始碼現在給 sensor 的顯示名稱是 `Power Minute Average`／`Energy Today`／`Energy This Month`，
Home Assistant 用顯示名稱產生 ID，所以新裝的結尾可能是 `_power_minute_average`／`_energy_today`／`_energy_this_month`（這是依原始碼推的，作者家沒有新裝的實例可對）。
認單位與「本月」這個意思，不要只看 ID 結尾。精靈是用 `emporia_vue` 的內部編號認的，兩種命名都適用。）

**來源選「本月」那個（`_1mon`／Energy This Month）。**

- 它的 state class 是 `total`（不是 `total_increasing`），而且會歸零：歸零日是你在 Emporia app 設的計費起算日
  （[原始碼](https://github.com/magico13/ha-emporia-vue/blob/3e4cd1f0f621be11527171ffcbd64a63ae90e3b8/custom_components/emporia_vue/__init__.py#L864-L893)：
  取「最近一次的起算日 00:00」，沒有這天就用月底）。**這和你台電的抄表日不用對齊**：本整合只看讀數的增量，不看它哪天歸零。
- 整合版處理歸零的方式：讀數掉到上次的 90% 以下就當成歸零，把新讀數當作新增度數（`cycle.apply_reading`）。所以每個月歸零一次沒問題；
  代價是歸零前後那幾分鐘的度數會漏掉一點點（月版一個月漏一次；日版一個月漏 30 次，所以不選日版）。
  0.2.7 起另有一道檢查：一筆增量（含歸零那一筆）換算成平均功率超過 100 kW、又多於 5 度，就當成來源讀數異常，不計入，
  只把基準改成這一筆，並在 log 記一行 warning。真的歸零之後是從低處慢慢往上爬，不會被擋。
  package 版（`utility_meter`）不會處理歸零，請用只增不減的 sensor。
- 兩個月一期的台電週期，會橫跨兩次 Vue 的月歸零，這是正常的，整合版會把兩段接起來。
- **`_1min` 是功率（W）**，不能直接當來源。真的想用它（例如要更細的積分）才照上面「只有功率 sensor」建 Integration helper：
  積分方法 **left**、前綴 **k**、時間單位 **h**。但已經有 `_1mon` 就不需要，多一層 helper 只會多一個出錯的地方。
- 要選**整戶**的頻道（`1,2,3`，作者家是 `sensor.energy_monitor_123_1mon`；Vue 3 可能是 Mains／Balance 之類的名稱），不是單一迴路；
  單一迴路加起來才是整戶用電。

設定精靈認得 Vue：如果你的 Home Assistant 裡有 `emporia_vue` 的 sensor，精靈會**預設選整戶頻道（`1,2,3`）的 `_1mon`**（只有一個符合才預設，
有好幾個就不猜）；你選了 `_1min` 或 `_1d`，會被擋下並直接寫出同一個迴路的 `_1mon` 該選哪個、已幫你填好。其他單位選錯也會提示，不用猜。

### 方法一：Marketplace／HACS 整合（建議）

最快是用上面的[一鍵安裝](#一鍵安裝)按鈕。要手動加的話：

**Home Assistant 2026.11 以上（內建 Marketplace）**

1. 設定 → **Marketplace** → 右上角 **Add from link**。
2. GitHub link 貼 `drpwchen/ha-taipower-estimate`（或完整網址）→ **Add**。
   第一次用會要求連結 GitHub：畫面給一組代碼，到 GitHub 核准即可，不用在 HA 輸入 GitHub 密碼。
3. 開啟 **Taipower Bill Estimate** → **Install**。裝好通常直接進設定精靈；如果 HA 提示要重啟，照提示重啟。

**Home Assistant 2026.10 以前（HACS）**

1. HACS → 右上角 ⋮ → **Custom repositories** → Repository 填 `https://github.com/drpwchen/ha-taipower-estimate`，
   Type 選 **Integration** → Add。
2. 在 HACS 搜尋 **Taipower Bill Estimate** → Download → 重啟 Home Assistant。
3. 設定 → 裝置與服務 → 新增整合 → **Taipower Bill Estimate**。

設定精靈的欄位：

| 欄位 | 填什麼 |
|---|---|
| 電表總累積度數 sensor | 你的總累積 kWh sensor |
| 電價類別 | 住宅用／住宅以外非營業用／營業用 |
| 抄表週期 | 兩個月一期／每月一期 |
| 抄表日 | 看電費單的「計費期間」起日；該月沒有這天就用月底 |
| 抄表月份 | 兩個月一期才用得到：奇數月（1、3、5…）或偶數月（2、4、6…） |
| 這期已用度數（選填） | 知道從這期抄表日到現在用了多少度就填，第一期就準 |

「這期已用度數」不填也可以：從裝好那一刻開始量，用實測的每日用電外推整期（`partial_cycle` 屬性為 `true`），
不會像 package 版那樣第一期偏掉。之後要改設定：整合頁面 → **設定（選項）**。

台電調價時：發新版後會出現在 設定 → 更新（Marketplace 對手動加入的 repo 每 48 小時檢查一次），更新即可。

**常見卡關**

- **選單裡找不到我的 sensor**：選單只列 device class 是能量（energy）或功率（power）的 sensor。找不到多半是來源沒設好 device class；
  先在 開發者工具 → 狀態 確認它有 `unit_of_measurement` 和 `device_class`，或用上面的 Integration helper 建一個乾淨的 kWh sensor。
- **選了功率 sensor 出現錯誤**：照[上一節](#只有功率-sensor-或用-emporia-vue)建 helper，改選 helper。
- **預估電費是 `unavailable`**：這期才量測不到 3 天（刻意的，見上面「看得到分母」）。填「這期已用度數」可以讓第一期一開始就有數字。
- **抄表日不知道填哪天**：看電費單的「計費期間」起日；兩個月一期再選奇數月或偶數月（計費期間起日落在哪個月）。
- **整合頁左上角的小圖示是空白（icon not available）**：Home Assistant 2026.3 起才會讀整合內附的 `brand/` 圖，
  本整合 0.2.5 開始附圖；更新後重啟 Home Assistant、重新整理頁面。更舊的 Home Assistant 版本沒有這個功能，只是沒圖，不影響計算。

### 方法二：YAML package

需要：Home Assistant（有 `utility_meter` 與 template sensor 的版本，近幾年都有）。

1. 確認 `configuration.yaml` 有啟用 packages：
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
2. 把 [`packages/taipower_estimate.yaml`](packages/taipower_estimate.yaml) 複製到你的 `/config/packages/`。
3. 改兩個地方（或用產生器直接帶參數，見下）：
   - `source:` → 你的電表總累積度數 entity_id
   - `cron:` → 對齊你的抄表日。預設 `0 0 13 1,3,5,7,9,11 *`＝奇數月 13 日 00:00 歸零。看電費單的「計費期間」。
4. 開發者工具 → YAML → 檢查設定，沒錯誤再重啟 Home Assistant（新增 `utility_meter` 通常要重啟；只改 template 可只重新載入 template）。
5. 第一個完整週期之前，`utility_meter` 的 `last_reset` 是它第一次啟動的時間，不是真正的抄表日，預估會偏。**等到第一次 cron 歸零之後的週期才準。**

用產生器（不想手改 YAML 就用這個；需要 Python 3.9+，沒有其他依賴）：

```bash
python tools/gen_package.py --source sensor.my_meter_kwh --cron "0 0 5 2,4,6,8,10,12 *" --out my_package.yaml
python tools/gen_package.py --profile commercial --months 1 --out my_package.yaml   # 營業用、單月
```

要請 AI agent 幫你調成自家情況：把 [`docs/customize-with-agent.md`](docs/customize-with-agent.md) 丟給它。

## 會多出哪些 sensor

| 整合版 entity | package 版 entity | 意義 |
|---|---|---|
| `sensor.taipower_cycle_energy` | `sensor.power_cycle_energy` | 這期已用度數（唯一會歸零的地方）。整合版屬性：`period_start`、`measure_start`、`next_reset`、`partial_cycle` |
| `sensor.taipower_cycle_days` | `sensor.power_cycle_days` | 已量測天數（分母） |
| `sensor.taipower_cycle_progress` | `sensor.power_cycle_progress` | 週期進度 %（這期已過天數 / 60，上限 100） |
| `sensor.taipower_cycle_estimate` | `sensor.power_cycle_estimate` | 預估整期度數＝已用 ÷ 分母 × 60；`confidence` 屬性 low(<7 天)／medium(<21)／high |
| `sensor.taipower_cycle_summer_ratio` | `sensor.power_cycle_summer_ratio` | 這個週期有幾成日子落在夏月 |
| `sensor.taipower_tier_price` | `sensor.power_tier_price` | 以預估度數落在的級距，每度電價（夏月／非夏月依天數加權） |
| `sensor.taipower_cycle_bill` | `sensor.power_cycle_bill` | 預估電費（逐級累進加總，元） |

（單月一期時，上表的 60 換成 30。整合版的 sensor 顯示名稱跟著 HA 的**系統語言**（設定 → 系統 → 一般），
不是個人帳號的介面語言；設定精靈則跟著介面語言。entity_id 固定用上面的英文。）

想在預估電費超過某個數字時通知：條件加 `confidence == 'high'`，通知只在分母夠大時才會說話。

`sensor.taipower_tier_price` 可以填進 Energy 面板電網來源的「電價 entity」，讓 Energy 面板也顯示花費。注意那是「目前級距單價 × 用電」，
不是逐級累進，總額會比 `sensor.taipower_cycle_bill` 高；要看這期電費以 `cycle_bill` 為準。

## 現行費率版本

| 項目 | 內容 |
|---|---|
| 電價 | 表燈(住商)非時間電價（住宅用／住宅以外非營業用／營業用） |
| 實施日 | **2025-10-01**（中華民國 114 年 10 月 1 日起實施；奉經濟部 114 年 9 月 26 日經能字第 11458000380 號函核定） |
| 最後對照官方電價表 | 2026-10-14 |
| 2026-03-27 審議會 | 決議電價不調整，維持平均電價 3.7823 元/度（[經濟部能源署](https://www.moea.gov.tw/MNS/populace/news/News.aspx?kind=1&menu_id=40&news_id=122235)） |
| 2026-09-18 審議會 | 決議暫不調整，10 月起維持現行電價，留待 12 月審議會再議（2026-10-14 對照的官方電價表仍是 114-10-01 實施版） |

住宅用（每月度數分段；**兩個月抄表時各段度數加倍**，台電電價表註記）：

| 每月用電度數 | 夏月 6/1–9/30 | 非夏月 |
|---|---|---|
| 120 度以下 | 1.78 | 1.78 |
| 121–330 | 2.55 | 2.26 |
| 331–500 | 3.80 | 3.13 |
| 501–700 | 5.14 | 4.24 |
| 701–1000 | 6.44 | 5.27 |
| 1001 以上 | 8.86 | 7.03 |

來源（台電官方）：[簡要電價表 PDF](https://www.taipower.com.tw/media/dhuhrppu/%E7%B0%A1%E8%A6%81%E9%9B%BB%E5%83%B9%E8%A1%A8.pdf?mediaDL=true)、
[詳細電價表 PDF](https://www.taipower.com.tw/media/xtofy2yw/%E8%A9%B3%E7%B4%B0%E9%9B%BB%E5%83%B9%E8%A1%A8.pdf?mediaDL=true)、
[電價表頁](https://www.taipower.com.tw/2289/2290/46940/)。完整清單在 `tariff/rates.json`。

## 限制（先讀完再信數字）

- **這是估算，不是帳單。** 預估＝目前平均用電外推到整期，用電不均勻（出國、冷氣突然開）就會偏。
- **只支援非時間電價。** 時間電價（二段式／三段式）、低壓電力、太陽能躉購／淨計量不支援。
- **週期跨夏月（6/1 或 10/1 落在週期中）是近似。** 做法是依天數把夏月／非夏月電價加權混合；台電帳單的逐字算法我在官方電價表裡沒有找到明文，所以跨期那一期可能和帳單有幾元到幾十元差距。完全落在夏月或非夏月的週期，邏輯與官方範例一致（見測試）。
- **不含**：底度（電表容量最低計費）與「當月電費未滿 100 元以 100 元計收」、各種補助或節電獎勵、營業稅處理。
- package 版：來源電表 sensor 暫時 `unavailable` 時，已用度數會被當成 0，預估會偏低，不會變成 unavailable。
  整合版：`unavailable` 期間不更新，等下一個正常讀數時把中間的度數一次補回。
- 整合版：Home Assistant 關機時跨過抄表日，開機後會開新的一期，但停機期間的度數分不出屬於哪一期，
  所以從開機那刻重新量（`partial_cycle: true`）。電表讀數掉到上次的 90% 以下當成換表／電表歸零；小幅下降當成抖動忽略。
- 整合版擋不合理的跳動（0.2.7 起）：兩筆讀數之間的增量換算成平均功率超過 100 kW（且多於 5 度）就不計入、只重設基準，
  例如來源短暫回報 0 幾分鐘後又彈回原讀數、一筆異常大的讀數、單位突然變了。來源改報 Wh／MWh 會自動換算成 kWh；
  改報功率（W／kW）或其他單位時跳過不計，等它報回能量單位。這幾種情況都會在 log 記 warning（歸零也會記）。
  這道檢查擋的是「短時間的大跳動」，有兩個漏洞：被擋那一筆和上一筆之間的真實用量會漏掉（通常幾分鐘）；
  來源掉下去很久才彈回時，最多會漏進「100 kW × 掉下去的時數」度（例如每月歸零的來源在 300 度時掉到 0、3 小時後才彈回，這 300 度會算進去）。
  平均用電持續超過 100 kW 的場所不適用。已經多算進去的度數不會自己減回來：移除整合、重新加入，並填「這期已用度數」。
- 週期固定當 60 天（單月 30 天）外推；實際抄表間隔 59–62 天的誤差沒有修正。
- **整合版已在一台真實運作的 Home Assistant（2026.11.1）上跑過**：用 Marketplace 安裝、設定精靈（週期中途安裝並填入
  「這期已用度數」）、在選項裡換來源電表，七個 sensor 都正常，數字與參考實作一致。==還沒驗證到的==：實際跨過抄表日的
  歸零、和台電實際帳單的比對。整合版另有 HA core 2026.10.4 測試環境（`pytest-homeassistant-custom-component`）的自動測試
  （設定精靈、讀數累積、抄表日歸零、重新載入、改選項）。
- **package 版還沒有在真實運作中的 Home Assistant 上跑過**：測試是把 YAML 裡的 Jinja 模板用模擬的 HA 函式渲染、對照參考實作。
  第一次裝請對照你的電費單。
- `hacs.json` 標的最低版本 2024.12 是依程式用到的 API 推估，沒有在舊版 HA 實測。

## 開發與測試

```bash
pip install pyyaml jinja2
python -m unittest discover -s tests -v   # 計算、週期邏輯、YAML 模板（不需要 Home Assistant）
python tools/gen_package.py --check       # 已 commit 的 YAML、整合內附的 rates.json 與 tariff/rates.json 是否一致
python tools/gen_brand.py                 # 重畫整合品牌圖 brand/icon.png、icon@2x.png（需要 Pillow；原稿 docs/brand/icon.svg）

# 整合在 HA core 裡的測試（Linux／WSL／macOS；HA 不支援 Windows，Python 3.14）
pip install pytest-homeassistant-custom-component
python tools/ha_bluetooth_pins.py > /tmp/bluetooth-pins.txt && pip install -r /tmp/bluetooth-pins.txt   # 藍牙套件對齊 HA 的版本
python -m pytest
```

測試內容：台電官方算例（住宅 8 月 400 度＝1,015 元、非營業用 800 度＝3,067 元）、兩個月加倍級距的手算值、
夏月占比的曆法、分母護欄（不到 3 天全部 unavailable）、YAML 裡的模板渲染結果＝參考實作、
YAML 與 `rates.json` 沒有脫鉤（手改 YAML 會被抓到）；整合版的抄表日排程（奇偶月、月底、跨年）、讀數抖動／換表、來源讀數異常（短暫掉到 0 又彈回、單筆尖峰、執行中換單位）不計入、
停機錯過抄表日、換電表或改排程，以及在 HA core 裡的設定精靈與歸零。計算核心只有一份
（`custom_components/taipower_estimate/calc.py`），package 測試拿它當對照答案。

費率表（上方）是手抄的文件副本，調價時要跟 `tariff/rates.json` 一起改。台電調價時：見 [`tariff/rates.json`](tariff/rates.json) 與上方「現行費率版本」。變更紀錄見 [`CHANGELOG.md`](CHANGELOG.md)。

## Support 支持

如果這個整合幫你省了查電費的時間，歡迎[請我喝杯飲料](https://drpwchen.com/support/) 🧋
