# smarthome

SwitchBot ハブ3 のセンサー値（温度・湿度・照度）を Mackerel のサービスメトリクスとして送信する CLI。
将来的にアラートルール設定や他の API 連携サブコマンドを足せる構成にしている。

## 必要環境

- Python 3.12+
- [uv](https://github.com/astral-sh/uv)

## セットアップ

```sh
uv sync
cp .env.example .env  # 値を埋める
```

## 環境変数

| 変数 | 必須 | 既定 | 用途 |
|---|---|---|---|
| `SWITCHBOT_TOKEN` | ✅ | — | SwitchBot API トークン |
| `SWITCHBOT_SECRET` | ✅ | — | HMAC 署名用シークレット |
| `SWITCHBOT_HUB3_DEVICE_IDS` | ✅ | — | 対象デバイス ID（カンマ区切り） |
| `MACKEREL_API_KEY` | ✅ | — | Mackerel API キー |
| `MACKEREL_SERVICE_NAME` | ✅ | — | 送信先サービス名 |
| `SWITCHBOT_CIRCULATOR_DEVICE_ID` | — | — | 設定すると `smarthome run` が温度アラートに合わせてサーキュレーターをON/OFFする |
| `SMARTHOME_LOG_LEVEL` | — | `INFO` | ログレベル |
| `SMARTHOME_HTTP_TIMEOUT` | — | `10` | HTTP タイムアウト（秒） |
| `SMARTHOME_RUN_INTERVAL` | — | `60` | `run` のループ間隔（秒） |

## 使い方

ワンショット実行（cron / systemd timer 向け）:

```sh
uv run smarthome metrics push
```

常駐実行（Docker / systemd service 向け）:

```sh
uv run smarthome run --interval 60
```

サーキュレーターを手動操作:

```sh
uv run smarthome circulator on   # SWITCHBOT_CIRCULATOR_DEVICE_ID か --device-id を使う
uv run smarthome circulator off
```

温度アラート連動（`run` で有効化）:

`SWITCHBOT_CIRCULATOR_DEVICE_ID` を設定して `smarthome run` を起動すると、各サイクルで Mackerel の open アラート (`GET /api/v0/alerts`) を確認し、metric 名に `temperature` を含む CRITICAL/WARNING があればサーキュレーターを ON、無くなれば OFF にします（エッジトリガ：状態が変わったときだけAPIを叩きます）。

デバイスID 一覧の取得（`SWITCHBOT_HUB3_DEVICE_IDS` の値を確認するときに使う）:

```sh
uv run smarthome devices list
uv run smarthome devices list --type 'Hub 3'
uv run smarthome devices list --type 'Hub 3' --json | jq -r '.[].device_id' | paste -sd, -
```

## メトリクス命名規則

```
switchbot.hub3.<device_label>.<field>
```

- `<device_label>`: SwitchBot 上の `deviceName` を slug 化（`[a-z0-9_]` 以外は `_`、衝突時は `_<deviceId 末尾4桁>` を付与）
- `<field>`: `temperature` / `humidity` / `lightLevel`

## cron 例

```
*/5 * * * * cd /opt/smarthome && /usr/local/bin/uv run smarthome metrics push >> /var/log/smarthome.log 2>&1
```

## systemd service 例

```ini
[Unit]
Description=SwitchBot to Mackerel metrics forwarder
After=network-online.target

[Service]
Type=simple
EnvironmentFile=/etc/smarthome.env
WorkingDirectory=/opt/smarthome
ExecStart=/usr/local/bin/uv run smarthome run
Restart=on-failure
RestartSec=10s

[Install]
WantedBy=multi-user.target
```

## 終了コード

- `0`: 成功
- `1`: 設定エラー
- `2`: SwitchBot API エラー
- `3`: Mackerel API エラー

## テスト

```sh
uv run pytest
```
