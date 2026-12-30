# キーマップ図と早見表

Git 上の現行設定から、人が見る図と AI が読める早見表を生成します。ファームの動作は変えません。

## 見る場所

- 早見表: [cheatsheet.md](cheatsheet.md)
- 全レイヤー図: [layers.md](layers.md)
- 早見表 PDF: [generated/cheatsheet.pdf](generated/cheatsheet.pdf)
- 全レイヤー PDF: [generated/layers.pdf](generated/layers.pdf)
- コンボ PDF: [generated/combos.pdf](generated/combos.pdf)
- OS 別差分の置き場（#2 未実装）: [os-diff.md](os-diff.md)

## 原本

| 用途 | ファイル | 扱い |
|---|---|---|
| キー割り当て、コンボ、マクロ、sensor-bindings | `config/microball.keymap` | 原本 |
| 物理キー座標 | `config/boards/shields/Test/microball.dtsi` | 原本 |
| トラックボール | `microball_R.overlay` / `microball_R.conf` | 原本 |
| エンコーダ有無 | `microball_L.overlay` / `microball_R.overlay` | 原本 |
| `config/microball.json` と `config/microball/config/microball.json` | 同一内容 | キー数は 43 で一致するが、座標が dtsi と異なり、encoder の `enabled: false` も左 overlay と一致しない。図の原本には使わない |

`#define MOUSE 4` などのため、keymap-drawer 単体ではレイヤー名が `4` / `5` / `6` になります。生成スクリプトがキーマップ上のノード名 `MOUSE` / `SCROLL` / `NUM` に戻します。

## 再生成

Python 3.12 以降を使います。

```sh
python3 -m pip install -r scripts/requirements-keymap-docs.txt
# Debian / Ubuntu の例
sudo apt-get install -y librsvg2-bin fonts-noto-cjk
SOURCE_DATE_EPOCH=0 python3 scripts/generate_keymap_docs.py
```

`SOURCE_DATE_EPOCH=0` は PDF を同じ入力から同じバイト列にするための指定です。スクリプト側でも未設定なら `0` を使います。

固定バージョン:

- keymap-drawer 0.23.0
- weasyprint 66.0
- PDF 化の SVG 変換は `rsvg-convert`（librsvg2-bin）

生成物が古いかどうかは次で確認します。

```sh
python3 scripts/generate_keymap_docs.py --check
```

GitHub Actions の `keymap-docs` ワークフローも同じ `--check` を実行します。キーマップや生成スクリプトを変えたら、先に再生成してからコミットしてください。

## ツール選定

Issue の希望どおり keymap-drawer を先に検証しました。

- ZMK の `.keymap` を直接パースできる
- Tap/Hold、コンボ、レイヤー名を図にできる
- `dts_layout` で ZMK の物理レイアウトを読める
- 出力 SVG を GitHub 上で表示できる

keymap-drawer だけでは、マクロ内部、エンコーダ、トラックボール、JSON の可否、`#define` によるレイヤー名崩れを十分に扱えないため、生成スクリプトで補っています。

## 自動解析の範囲

できること:

- 各レイヤーのキー配置
- Tap / Hold
- コンボ位置と出力
- レイヤー移動
- 図用の凡例短縮

スクリプトが設定ファイルから補うこと:

- マクロの要約
- エンコーダの sensor-bindings と左右の有効状態
- トラックボールの scroll-layers、automouse の有無、CPI など

明示している未対応・未確認:

- 実機での打鍵感、コンボ成功率、トラックボール向き
- ZMK Studio で実機側だけ変えた配列
- OS 別レイヤーと OS 差分表（#2）
- MOUSE レイヤーへ入る操作。現行キーマップと overlay からは見つからない

## 公開情報

生成物にはキーマップと shield 設定だけを載せます。個人情報、会話ログ、端末固有パスは入れません。
