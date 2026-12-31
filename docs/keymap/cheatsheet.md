# microBall キーマップ早見表

この早見表は `config/microball.keymap`、物理レイアウト `microball.dtsi`、shield の overlay / conf から自動生成しています。
全レイヤー図は [layers.md](layers.md)、PDF は [generated/cheatsheet.pdf](generated/cheatsheet.pdf)、再生成手順は [README.md](README.md) を見てください。
OS 別レイヤー（#2）は未実装です。共通操作と差分を分けるための置き場は [os-diff.md](os-diff.md) です。

キー数: キーマップ 43 / 物理レイアウト 43。

## レイヤー一覧

| 番号 | レイヤー | 役割 | 入り方 |
|---|---|---|---|
| 0 | `default_win` | Windows 向けベース | 起動時のベース |
| 1 | `default_iPad` | iPad 用の予約。現在は全キー透過 | キーマップ上の明示的な切替なし |
| 2 | `SYMBOLS` | 記号 | `default_win` 位置 38 をホールド（Tap は Space） |
| 3 | `ARROW` | 矢印・編集・仮想デスクトップ | `default_win` 位置 41 をホールド（Tap は かな） |
| 4 | `MOUSE` | マウスクリック | overlay に `automouse-layer` がなく、ドライバ既定は -1 のため自動では入らない |
| 5 | `SCROLL` | トラックボールをスクロールにする | `default_win` 位置 19 をホールド（Tap は K） / コンボ `scroll`（位置 32+31） / このレイヤー中はトラックボールがスクロール（`scroll-layers = <5>`） |
| 6 | `NUM` | 数字と演算記号 | `default_win` 位置 37 をホールド（Tap は 英数） |
| 7 | `FUNCTION` | ファンクションキー | `default_win` 位置 40 をホールド（Tap は Bksp） |
| 8 | `bluetooth` | Bluetooth と bootloader | `default_win` 位置 28 をホールド（Tap は `） |

## default_win の Tap / Hold

| 位置 | Tap | Hold |
|---|---|---|
| 7 | I | Ins |
| 9 | P | C+PrtSc |
| 15 | ▽ | — |
| 16 | - | — |
| 19 | K | Scroll |
| 21 | Enter | — |
| 22 | Z | LShift |
| 27 | : | — |
| 28 | ` | BT |
| 31 | LClk | — |
| 32 | RClk | — |
| 33 | / | RShift |
| 34 | LCtrl | — |
| 35 | Win | — |
| 36 | LAlt | — |
| 37 | 英数 | Num |
| 38 | Space | Sym |
| 39 | LCtrl | — |
| 40 | Bksp | Fn |
| 41 | かな | Arrow |
| 42 | RCtrl | — |

## コンボ

コンボに `layers` 指定がないため、ZMK の既定どおり全レイヤーで有効です。timeout 未指定時は ZMK 既定値です。

| 名前 | 位置 | ベース上のキー | 出力 |
|---|---|---|---|
| `escape` | 0, 1 | Q + W | Esc（全レイヤー） |
| `tab` | 10, 11 | A + S | Tab（全レイヤー） |
| `shift_tab` | 11, 12 | S + D | S+Tab（全レイヤー） |
| `middleClick` | 20, 19 | L + K / Scroll | MB3（全レイヤー） |
| `eq` | 8, 9 | O + P / C+PrtSc | =（全レイヤー） |
| `comma` | 31, 18 | LClk + J | ,（全レイヤー） |
| `dot` | 32, 18 | RClk + J | .（全レイヤー） |
| `return` | 21, 33 | Enter + / / RShift | Enter（全レイヤー） |
| `scroll` | 32, 31 | RClk + LClk | Scroll（全レイヤー） |
| `browserBack` | 31, 30 | LClk + M | MB4（全レイヤー） |
| `nextClick` | 31, 29 | LClk + N | MB5（全レイヤー） |
| `return2` | 9, 21 | P / C+PrtSc + Enter | Enter（全レイヤー） |
| `ctrlZ` | 18, 19 | J + K / Scroll | C+Z（全レイヤー） |
| `ctrlY` | 19, 17 | K / Scroll + H | C+Y（全レイヤー） |

## マクロと特殊 behavior

| 名前 | 内容 | 使用箇所 |
|---|---|---|
| `to_layer_0` | レイヤー 0 へ移動、引数のキーを送る、MACRO_PLACEHOLDER を送る。bindings: `&to 0 &macro_param_1to1 &kp MACRO_PLACEHOLDER` | 現行レイヤーからは未使用 |
| `rdp_switch` | LCTRL+LALT を押す、HOME をタップ、LCTRL+LALT を離す。bindings: `&macro_press &kp LCTRL &kp LALT &macro_pause_for_release &macro_tap &kp HOME &macro_pause_for_release &macro_release &kp LCTRL &kp LALT` | ARROW |
| `rdp_prev_desktop` | LGUI+LCTRL を押す、LEFT_ARROW をタップ、LGUI+LCTRL を離す。bindings: `&macro_press &kp LGUI &kp LCTRL &macro_pause_for_release &macro_tap &kp LEFT_ARROW &macro_pause_for_release &macro_release &kp LGUI &kp LCTRL` | ARROW |
| `rdp_next_desktop` | LGUI+LCTRL を押す、RIGHT_ARROW をタップ、LGUI+LCTRL を離す。bindings: `&macro_press &kp LGUI &kp LCTRL &macro_pause_for_release &macro_tap &kp RIGHT_ARROW &macro_pause_for_release &macro_release &kp LGUI &kp LCTRL` | ARROW |
| `lt_to_layer_0` | hold で `&mo`、tap で `to_layer_0`。tapping-term 200 ms | 現行レイヤーからは未使用 |
| `&mt` | flavor `balanced`、`quick-tap-ms = 0` | I/Ins、P/C+PrtSc、Z/LShift、//RShift |
| `&lt` | 標準の layer-tap | Space/Sym、かな/Arrow、Bksp/Fn、英数/Num、K/Scroll、Grave/BT |

## エンコーダ

- 左エンコーダ: 左 overlay で 有効。
- 右エンコーダ: dtsi で disabled。右 overlay では有効化していない。
- キーマップの `sensor-bindings`:
  - `default_win`: `&scroll_up_down`
  - `ARROW`: `&inc_dec_kp LC(PAGE_UP) LC(PAGE_DOWN)`
- `default_win` の `&scroll_up_down` はホイール上下。`ARROW` の encoder は Ctrl+PageUp / Ctrl+PageDown。
- `config/microball.json` の sensors は両方 `enabled: false` で、左 overlay の実態と一致しません。図の原本には使いません。

## トラックボール

- 右手側 PMW3610。ポインタ移動はベースレイヤーでも動作します。
- CPI: 400、向き 180 度: 有効、scroll tick: 16。
- `scroll-layers = <5>`。SCROLL レイヤー中はボール操作がスクロールになります。
- overlay に `automouse-layer` はありません。Yu1812/zmk-pmw3610-driver の binding 既定は `-1` で、自動マウスレイヤーは無効です。
- `CONFIG_PMW3610_AUTOMOUSE_TIMEOUT_MS=700` は設定されていますが、automouse-layer が無効な間は使われません。
- クリックは default_win の LClk / RClk、コンボの MB3 / MB4 / MB5、MOUSE レイヤーの MB1〜MB5 です。
- MOUSE レイヤーへ入るキー操作は、現行キーマップと overlay からは見つかりません。

## 自動解析できないこと・補足

- keymap-drawer は `#define MOUSE 4` などのマクロ展開後のレイヤー名を数字にします。生成時にキーマップ上のノード名へ戻しています。
- マクロの内部手順、エンコーダ、トラックボール、automouse は keymap-drawer の対象外です。生成スクリプトが keymap / overlay / conf から補っています。
- `default_iPad` は全キー `&trans` の予約レイヤーです。OS 切替や iPad 固有操作は #2 の範囲で、この生成物では実装しません。
- 実機のトラックボール向き、エンコーダ方向、コンボの押しやすさは図だけでは確定できません。
- ZMK Studio で実機側の配列を変えている場合、この図は Git 上の `.keymap` を表します。
- dtsi 位置 41（かな / Arrow）は `<&key_physical_attrs 100 100 763 350 (-1000) 0 350>` で、回転原点 X が 0 です。他の回転親指キーは原点がキー左上です。このまま描くとキーが N の位置へ移動するため、図の生成時だけ原点を `(763, 350)` にしています。firmware の dtsi は変更していません。

再生成: `SOURCE_DATE_EPOCH=0 python3 scripts/generate_keymap_docs.py`
