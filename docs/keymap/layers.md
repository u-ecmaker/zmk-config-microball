# microBall 全レイヤー図

物理配置は `config/boards/shields/Test/microball.dtsi`、割り当ては `config/microball.keymap` から生成しています。
dtsi の右親指キー（位置 41）は回転原点 `rx` が `0` のため、そのまま描くと N キーに重なります。図では他の親指キーと同じく原点をキー左上に合わせています。firmware の dtsi は変更していません。
早見表は [cheatsheet.md](cheatsheet.md) です。コンボはレイヤー図に重ねず、[generated/combos.svg](generated/combos.svg) に分けています。

- 全レイヤー: [generated/layers.svg](generated/layers.svg) / [generated/layers.pdf](generated/layers.pdf)
- コンボ: [generated/combos.svg](generated/combos.svg) / [generated/combos.pdf](generated/combos.pdf)

## 0: default_win

![default_win レイヤー](generated/layers/default_win.svg)

## 1: default_iPad

![default_iPad レイヤー](generated/layers/default_iPad.svg)

## 2: SYMBOLS

![SYMBOLS レイヤー](generated/layers/SYMBOLS.svg)

## 3: ARROW

![ARROW レイヤー](generated/layers/ARROW.svg)

## 4: MOUSE

![MOUSE レイヤー](generated/layers/MOUSE.svg)

## 5: SCROLL

![SCROLL レイヤー](generated/layers/SCROLL.svg)

## 6: NUM

![NUM レイヤー](generated/layers/NUM.svg)

## 7: FUNCTION

![FUNCTION レイヤー](generated/layers/FUNCTION.svg)

## 8: bluetooth

![bluetooth レイヤー](generated/layers/bluetooth.svg)

## コンボ

![コンボ位置](generated/combos.svg)

各コンボ図の赤いキーが同時押しの対象です。位置番号と出力は早見表を見てください。
