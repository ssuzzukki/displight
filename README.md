# Displight

Art-Net（ArtDMX）で送信される DMX 値を受信し、PC 上のウィンドウを仮想照明として発光・制御する Tkinter アプリケーションです。

## 主な特徴

- **単一ソケットで複数灯体を同時制御**: アプリ本体で UDP `6454` を 1 つだけ待ち受け、Universe ごとの最新 DMX 状態（512ch）を各照明ウィンドウへ直接共有します（複数ウィンドウを開いてもポート競合しません）。
- **プラグイン方式で灯体を追加可能**: `src/displight/fixtures/` に Python ファイルを追加するだけで、本体コードを編集せずに新しい灯体種類を認識します。
- **独立ウィンドウ & フルスクリーン対応**: 照明ごとに別ウィンドウが開き、`F11` / `Esc` でフルスクリーン表示を切り替えられます。
- **外部ランタイム依存なし**: Python 標準ライブラリ（`tkinter`, `socket`, `threading` 等）のみで動作し、UI はダークテーマ固定です。

## 動作要件

- Python `3.12.2` 以上
- [uv](https://docs.astral.sh/uv/)

## セットアップと起動

```powershell
uv sync
uv run displight
```

## 使い方

### メイン画面（Displight）

起動すると UDP `0.0.0.0:6454` で Art-Net の待ち受けを開始します。メイン画面は 3 つのタブで構成されています。

- **Fixtures タブ**: 開いている仮想照明の一覧（`ID`, `Type`, `Universe`, `Address`, `Channels`）を表示します。行をダブルクリックまたは `Open` でウィンドウを前面に表示し、`Remove` で閉じます。
- **Monitor タブ**: 指定した `Universe`（`0`〜`32767`）の 512 チャンネルの値を 16 進ではなく 3 桁整数（`000`〜`255`）でリアルタイム表示します。
- **Add タブ**: `Virtual light type`、`Universe`（`0`〜`32767`）、`Start address`（`1`〜`512`）を指定し、`Add virtual light` で照明ウィンドウを追加します。`Reload plugins` で `fixtures/` 配下を再読み込みできます（※ 既に開いている照明ウィンドウには反映されません）。

### 仮想照明ウィンドウ

- **Light タブ**: 灯体の発光表示を行います（約 16ms 間隔で更新）。
- **Settings タブ**: 稼働中の `Universe` と `Start address` を変更して `Apply` で即時反映できます。
- **ショートカット**:
  - `F11`: フルスクリーン表示
  - `Esc`: フルスクリーン解除

### Art-Net 受信仕様

- 待機ポート: UDP `6454`
- 対象パケット: `Art-Net\x00` ヘッダー、OpCode `0x5000`（ArtDMX）
- Universe（Port-Address）計算: `((Net & 0x7F) << 8) | SubUni`

## 同梱の仮想照明プラグイン

| プラグイン名 | ファイル | チャンネル数 | 内容 |
| --- | --- | --- | --- |
| `RGB Template` | [src/displight/fixtures/template.py](src/displight/fixtures/template.py) | 3 | 基本的な RGB 全画面表示（CH1: Red, CH2: Green, CH3: Blue） |
| `RGB OCT` | [src/displight/fixtures/rgboct.py](src/displight/fixtures/rgboct.py) | 26 | 4列×2段の 8 分割 RGB 灯体（CH1〜24: RGB×8, CH25: Master Dimmer, CH26: Strobe 1〜20Hz）。周囲の散乱光（フロスト）表現と短時間フェード補間付き |

## 照明プラグインの追加方法

1. [src/displight/fixtures/template.py](src/displight/fixtures/template.py) をコピーして、`src/displight/fixtures/` 配下に新しい `.py` ファイルを作成します（先頭が `_` のファイルは補助モジュール扱いとなり、プラグイン登録から除外されます）。
2. [src/displight/fixtures/_base.py](src/displight/fixtures/_base.py) の `VirtualLightBase` を継承した `Light` クラスを定義し、以下を設定します。
   - `LIGHT_NAME`: Add タブ等に表示される一意の名前（空不可・重複不可）
   - `CHANNEL_COUNT`: 使用チャンネル数（`1`〜`512`）
   - `DESCRIPTION`: 説明文（任意）
   - `process_channels(self, data, canvas)`: `Start address` から `CHANNEL_COUNT` 個分の DMX 値リスト（`0`〜`255`）を受け取って `tkinter.Canvas` へ描画する処理
   - 必要に応じて `__init__(self)`、`on_create(self, canvas)`、`on_close(self)` をオーバーライド
3. アプリの `Add` タブで `Reload plugins` を押すか、アプリを再起動すると一覧に追加されます。

## ディレクトリ構成

```text
displight/
├─ .gitignore
├─ .python-version
├─ pyproject.toml
├─ README.md
├─ uv.lock
└─ src/
   └─ displight/
      ├─ __init__.py
      ├─ app.py
      └─ fixtures/
         ├─ __init__.py
         ├─ _base.py
         ├─ rgboct.py
         └─ template.py
```
