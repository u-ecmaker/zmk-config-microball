# zmk-config-microball

microBall 向け ZMK 設定です。キー割り当ては `config/microball.keymap` が原本です。

## キーマップを見る

- [早見表](docs/keymap/cheatsheet.md)
- [全レイヤー図](docs/keymap/layers.md)
- [早見表 PDF](docs/keymap/generated/cheatsheet.pdf)
- [全レイヤー PDF](docs/keymap/generated/layers.pdf)
- [図の生成手順と原本の説明](docs/keymap/README.md)

図と早見表は設定ファイルから生成します。更新する場合は `SOURCE_DATE_EPOCH=0 python3 scripts/generate_keymap_docs.py` を実行してください。
