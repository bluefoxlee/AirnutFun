# 空氣果 Fun Home Assistant 整合

這是 AirNut Fun 的 Home Assistant 自訂整合，支援區域網路 Socket 通訊、原生 Config Flow／Options Flow，以及舊版 YAML 設定相容性。

目前建議使用 Home Assistant UI 設定；YAML 僅保留給既有安裝與回復使用。

## 2.2.0 重大更新

完整變更與更新注意事項請見 [更新紀錄](CHANGELOG.md)。

- 天氣資料來源改為 [Open-Meteo](https://open-meteo.com/)，使用座標查詢，涵蓋金門與台灣各地。
- 新增整合及 Options Flow 的天氣設定，從舊版「城市代碼」改為「緯度」及「經度」。
- 既有 UI 設定會自動遷移，不必刪除或重新新增整合。舊台北代碼 `101010100` 會轉為台北座標，舊廈門代碼 `101230201` 會轉為金門座標，符合原先以廈門代替金門的設定。
- Open-Meteo 的 WMO 天氣代碼會轉成繁體中文文字及 AirNut 使用的數字天氣狀態。
- AirNut Fun 的 Socket 通訊、感測器、Logo 與特殊顯示時間偏移邏輯維持不變。

更新後請重新啟動 Home Assistant。可到「設定 → 裝置與服務 → 空氣果 Fun → 設定」確認或修改天氣座標。免費 Open-Meteo API 不需 API key，供非商業用途使用，且沒有 uptime 保證。

## 安裝

### Marketplace／HACS

在 Home Assistant 的 Marketplace 搜尋「空氣果 Fun (AirNut Fun)」並安裝，然後重新啟動 Home Assistant。

### 手動安裝

將 `custom_components/airnut` 複製到 Home Assistant 的 `/config/custom_components/airnut`，確認 `manifest.json`、`config_flow.py`、`strings.json` 與 `translations/` 都存在，再重新啟動 Home Assistant。

## 透過 UI 設定

前往「設定 → 裝置與服務 → 新增整合」，搜尋「空氣果 Fun (AirNut Fun)」，輸入：

- AirNut Fun 的區域網路 IP
- 裝置名稱
- 夜間更新開關與開始／結束時間
- 掃描間隔
- 天氣地點緯度及經度（預設金門）
- AirNuts 顯示時間偏移（預設 `+8`）

新增後會建立一個裝置及以下實體：

- 溫度
- 濕度
- 空氣品質（PM2.5）
- 電量
- 天氣

「天氣」實體同時保留給 AirNuts Air 顯示使用，不是 Home Assistant 的完整 `weather` 平台。天氣文字會轉換為繁體中文；AirNuts 裝置收到的數字天氣狀態與特殊顯示時間偏移邏輯維持不變。

Options Flow 可從整合卡片的「設定」修改掃描間隔、天氣座標、夜間更新及顯示時間偏移。

## 從 YAML 遷移

整合仍支援舊版 YAML，但同一個 AirNut 不應同時啟用 YAML 與 UI 設定。兩者同時存在時，YAML 設定優先，Options Flow 的修改不會覆蓋 YAML runtime。

建議順序：

1. 備份 `custom_components/airnut` 與 `configuration.yaml`。
2. 先透過 UI 新增 AirNut Fun，填入目前使用的 IP 與參數。
3. 確認五個實體、AirNuts 顯示與時間偏移正常。
4. 將 `configuration.yaml` 中啟用的 `airnut:` 區塊，以及舊的 `sensor: - platform: airnut` 項目註解或移除。
5. 重新啟動 Home Assistant，之後從整合卡片修改設定。

如果 Home Assistant 顯示「不是從使用者介面設定」，通常代表 `configuration.yaml` 裡仍有啟用的 `airnut:` 區塊。

## 舊版 YAML 範例

下列設定僅供既有安裝相容使用。`weathe_code` 是舊版中國天氣網城市代碼，現行 UI 天氣查詢使用座標。舊版 `101230201` 會按本專案原有用途遷移至金門座標，舊版 `101010100` 會遷移至台北座標。

```yaml
airnut:
  is_night_update: false
  night_start_hour: 0001-01-01 00:00:00
  night_end_hour: 0001-01-01 08:00:00
  weathe_code: 101230201
  display_time_offset: 8

sensor:
  - platform: airnut
    ip: "192.168.1.18"
    type: temperature
  - platform: airnut
    ip: "192.168.1.18"
    type: humidity
  - platform: airnut
    ip: "192.168.1.18"
    type: pm25
  - platform: airnut
    ip: "192.168.1.18"
    type: battery
  - platform: airnut
    ip: "192.168.1.18"
    type: weathe
```

## 回復

如果 UI 遷移後不符合預期，停止或重新啟動 Home Assistant，還原備份的 `custom_components/airnut` 與 `configuration.yaml`，再重新啟動即可。
