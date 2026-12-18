# epo-morfemo-dividilo

世界语（Esperanto）语素切分器：把文本中的世界语单词切分为词根、前缀、后缀和语法词尾，并按可信度输出多个候选解。

## 用法

```bash
python3 radiko.py -i input.txt -o output.txt [-n 8] [-v ./vortaro]
```

- `-i` / `-o`：输入、输出文件
- `-n`：每个词最多输出多少个候选解（默认 8）
- `-v`：词表目录（默认 `./vortaro`）

## 输出格式

`词[[解1|解2|...]]`

- 语素之间用 `+` 分隔，候选解之间用 `|` 分隔，最优解在最前
- 单解同样写作列表
- 无法切分时输出 `kontroloto`

| 情况 | 输出 |
|---|---|
| 单一解 | `domo[[dom+o]]` |
| 词汇化词优先 | `horloĝo[[horloĝ+o|hor+loĝ+o]]` |
| 真同形异义 | `heroino[[heroin+o|hero+in+o]]` |
| 切分失败 | `kŝŝŝ[[kontroloto]]` |
| x-system 原拼写保留 | `Vendigxis[[Vend+igx+is|Ven+di+gxis]]` |
| 省略冠词 | `l'[[l']]` |

## 特性

- 词表来自 PIV 词根，另有独立的补充词根表
- 支持带变音符号写法和 x-system 写法（`cx/gx/hx/jx/sx/ux`）
- 语法词尾状态机：处理 `-o/-a/-e/-i/-u/-j/-n` 及复合词连接元音
- 专名/人名/地名词干仅作后备，不影响常规切分
- 支持省略冠词 `l'` / `l’`
- 带缓存和复杂度保护，适合批量处理长文本

## 词表

| 文件 | 内容 |
|---|---|
| `vortaro/radiko.txt` | PIV 主词根表 |
| `vortaro/aldonaj-radikoj.txt` | 补充词根/词汇化词干 |
| `vortaro/propraj-nomoj.txt` | 专名词干后备表 |
| `vortaro/prefikso.txt` / `sufikso.txt` | 前缀、后缀 |
| `vortaro/tabelvorto.txt` / `vorteto.txt` | 表词、小词 |
| `vortaro/fundamenta-radiko.txt` | PIV 基本词根标注 |
| `vortaro/vokalo-fina-radiko/`、`kvazaux-*` | 约束/标注表 |

## 测试与文档

```bash
python3 tests/test_radiko.py
```

设计与路线图见 [PLANO.md](PLANO.md)。

## 许可

AGPL-3.0；外部词表来源与许可见对应文件头。
