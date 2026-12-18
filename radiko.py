#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dividas tekstojn en Esperanto laŭ morfemoj.

Uzado::

    python radiko.py -i input.txt -o output.txt
    python radiko.py -i input.txt -o output.txt --solvoj 3

Eligo (output format)::

    vorto[[solvo1|solvo2|...]]

- 语素之间用 ``+`` 分隔
- 候选解之间用 ``|`` 分隔，**最优解在最前**
- **只有一个解时同样写成列表**（列表长度为 1）——单解与多解格式完全一致
- 无法切分时写 ``kontroloto``，同样占一个列表项

示例::

    domo[[dom+o]]
    horloĝo[[horloĝ+o]]
    ekskurso[[ekskurs+o|eks+kurs+o]]
    heroino[[heroin+o|hero+in+o]]
    kŝŝŝ[[kontroloto]]

切分原则（见 PLANO.md D14）：

1. **切得越少越好**——尊重词汇化。``radiko.txt`` 就是 PIV 词条集，
   所以"少切"等价于"把已词汇化的复合词当作原子单位"。
2. **同分时长匹配优先**——避免 ``kom+pu+ti+lo`` 这类碎切。
3. 真同形异义（如 ``heroino`` = 海洛因 / 女英雄）无法由字符串判定，
   因此保留多个候选解，按上述原则排序后一并输出。
"""

import argparse
import re
import string
import sys
from typing import Dict, List, Optional, Sequence, Tuple

# 世界语字母（含变音符号）
ESPERANTO_CHARACTERS = string.ascii_letters + 'ĈĜĤĴŜŬĉĝĥĵŝŭ'
_TOKEN_RE = re.compile(
    "[lL]['’]|[" + re.escape(ESPERANTO_CHARACTERS) + ']+|[^'
    + re.escape(ESPERANTO_CHARACTERS) + ']+'
)

# 词性/语法词尾：允许作为独立语素出现的单字母与短尾
GRAMATIKAJ_FINAJHOJ = ('a', 'e', 'i', 'o', 'u', 'oj', 'aj')

# 语法词尾之后的合法状态：一旦进入词尾阶段，只允许再跟 -j / -n 等附加词尾。
#   -o / -a 之后可接 -j（再可接 -n）或 -n；
#   -oj / -aj 之后可接 -n；
#   -e 之后只可接 -n（方向宾格，如 hejmen）；
#   -i / -u / -as / -is / -os / -us 之后不能再接任何成分。
# 例外：-o- 也可充当复合词连接元音
#   （akv+o+melon+o、neĝ+o+blank+aj+n），由枚举状态机区分。
_TERMINALAJ_FINAJHOJ = frozenset({'i', 'u', 'as', 'is', 'os', 'us'})
_OJ_AJ_FINAJHOJ = frozenset({'oj', 'aj'})

# 可作为"词末语法尾"的形态集合，用于排序。
# 末段落在其中者优先，避免把语法尾误吸进后缀：
#   domon 应为 dom+o+n，而非 dom+on（-on- 是后缀）
FINAJHOJ_POR_ORDO = frozenset({
    'a', 'e', 'i', 'o', 'u',
    'oj', 'aj', 'j', 'n',
    'as', 'is', 'os', 'us',
})

# 只能出现在**词末**的附加词尾。
# 若允许它们出现在词中，会产生大量噪声切分（如 ananaso -> a+n+anas+o），
# 而 -j / -n / -as / -is / -os / -us 在世界语中本就严格居于词末。
NUR_FINAJ = frozenset({'j', 'n', 'as', 'is', 'os', 'us'})

# 全部语法词尾（用于打分时把它们与词根/词缀区分开）
_FINAJHOJ_CIUJ = frozenset(GRAMATIKAJ_FINAJHOJ) | frozenset(_TERMINALAJ_FINAJHOJ) | frozenset({'j', 'n'})

# x-system（cx, gx, hx, jx, sx, ux）到带变音符号字母的映射。
# 世界语语料中两种正字法都常见；分析时统一为带变音符号形式，
# 输出仍保留原文拼写（见 _normaligi_kun_mapo / Dividilo.disigi）。
X_SISTEMO = {'c': 'ĉ', 'g': 'ĝ', 'h': 'ĥ', 'j': 'ĵ', 's': 'ŝ', 'u': 'ŭ'}


def _normaligi_kun_mapo(vorto: str) -> Tuple[str, Optional[List[int]]]:
    """把小写化并归一化 x-system 后的词与原文边界对应起来。

    返回 ``(normaligita, limoj)``：

    - ``normaligita`` 是全小写、把 ``cx/gx/hx/jx/sx/ux`` 合并成
      ``ĉ/ĝ/ĥ/ĵ/ŝ/ŭ`` 的字符串；
    - 不含 ``x`` 时无需重映射，``limoj`` 为 ``None``（此时原文字符数
      与归一化字符数相等）；否则 ``limoj[k]`` 是原文中第 ``k`` 个
      归一化字符结束的位置，``limoj[0] == 0``、``limoj[-1] == len(vorto)``。

    这样 ``Sxi`` 归一化为 ``ŝi``，仍可按 ``Sx``/``i`` 还原原文大小写。
    """
    malgranda = vorto.lower()
    if 'x' not in malgranda:
        return malgranda, None
    eligo: List[str] = []
    limoj = [0]
    i = 0
    n = len(malgranda)
    while i < n:
        c = malgranda[i]
        if i + 1 < n and malgranda[i + 1] == 'x' and c in X_SISTEMO:
            eligo.append(X_SISTEMO[c])
            i += 2
        else:
            eligo.append(c)
            i += 1
        limoj.append(i)
    return ''.join(eligo), limoj

# 无法切分时的标记
KONTROLOTO = 'kontroloto'

# 单次切分的安全上限，防止病态输入导致组合爆炸
_MAKSIMUMA_ESPLORO = 4000
_MAKSIMUMA_PROFUNDECO = 64


# ---------------------------------------------------------------------------
# 词表
# ---------------------------------------------------------------------------

class Vortaro:
    """词表容器。

    区分不同角色，以便将来接入约束表；目前仅用 ``morfemoj`` 做切分。
    """

    def __init__(self) -> None:
        self.radikoj: set = set()        # 词根
        self.prefiksoj: set = set()      # 前缀
        self.sufiksoj: set = set()       # 后缀
        self.ceteraj: set = set()        # 表词、小词等
        self.fundamentaj: set = set()    # PIV 基本词根（★）
        self.propraj: set = set()        # 专名/人名/地名词干（后备）

    # -- 加载 ------------------------------------------------------------
    @staticmethod
    def _legi_liston(dosiero: str) -> List[str]:
        """读取词表文件。

        支持两种格式：

        - ``{a,b,c}`` 单行花括号逗号分隔（prefikso/sufikso）
        - 逐行一个条目
        """
        with open(dosiero, 'r', encoding='utf-8') as f:
            teksto = f.read().strip()
        if not teksto:
            return []
        if teksto.startswith('{'):
            return [x.strip() for x in teksto.strip('{}').split(',') if x.strip()]
        return [
            x.strip() for x in teksto.split('\n')
            if x.strip() and not x.strip().startswith('#')
        ]

    def sxargi(self, dosierujo: str) -> 'Vortaro':
        import os

        def p(nomo: str) -> str:
            return os.path.join(dosierujo, nomo)

        self.prefiksoj = set(self._legi_liston(p('prefikso.txt')))
        self.sufiksoj = set(self._legi_liston(p('sufikso.txt')))
        self.radikoj = set(self._legi_liston(p('radiko.txt')))
        # 可选：经独立词典核对的补充词根/词汇化复合词干，与 PIV 主表分开维护
        aldonaj = p('aldonaj-radikoj.txt')
        if os.path.exists(aldonaj):
            self.radikoj |= set(self._legi_liston(aldonaj))
        self.ceteraj = set(self._legi_liston(p('tabelvorto.txt')))
        self.ceteraj |= set(self._legi_liston(p('vorteto.txt')))

        # 可选：专名/人名/地名词干，仅在常规词表切分失败时作为后备启用
        propraj = p('propraj-nomoj.txt')
        if os.path.exists(propraj):
            self.propraj = {
                x.lower() for x in self._legi_liston(propraj) if x
            }

        # 可选：PIV 基本词根（供将来打分使用）
        fundamenta = p('fundamenta-radiko.txt')
        if os.path.exists(fundamenta):
            self.fundamentaj = set(self._legi_liston(fundamenta))

        return self

    def morfemoj(self) -> set:
        """用于切分的全部可识别语素（小写）。

        ``NUR_FINAJ`` 也必须入表，否则 ``domon`` 无法切成 ``dom+o+n``；
        它们的位置限制由 :meth:`Dividilo._enumeri` 保证。
        """
        ĉio = self.radikoj | self.prefiksoj | self.sufiksoj | self.ceteraj
        ĉio |= set(GRAMATIKAJ_FINAJHOJ)
        ĉio |= set(NUR_FINAJ)
        return {x.lower() for x in ĉio if x}

    def funkciaj(self) -> set:
        """"虚词集合（小词表 + 表词表），用于排序时对中部虚词降权。"""
        return {x.lower() for x in self.ceteraj if x}

# ---------------------------------------------------------------------------
# 切分
# ---------------------------------------------------------------------------

class Dividilo:
    """把单词切成候选语素序列，并按优劣排序。"""

    def __init__(
        self,
        vortaro: set,
        maksimumaj_solvoj: int = 8,
        funkciaj: Optional[set] = None,
        prefiksoj: Optional[set] = None,
        sufiksoj: Optional[set] = None,
        fundamentaj: Optional[set] = None,
        propraj: Optional[set] = None,
    ) -> None:
        self._vortaro = vortaro
        self._maksimumo = maksimumaj_solvoj
        # 以"归一化小写词形"为键缓存最终结果（已排序），大小写与 x-system
        # 变体可共享同一结果；输出时再按原文边界还原大小写。
        self._kaŝmemoro: Dict[str, Tuple[Tuple[str, ...], ...]] = {}
        self._kasxita_kvanto = 0  # 已缓存的词条数
        # 表层词形（保留大小写/拼写）-> 已还原的最终结果，命中时连归一化
        # 和边界映射都省掉——真实语料里绝大多数 token 都是重复出现的。
        self._supraĵa_kaŝmemoro: Dict[str, Tuple[Tuple[str, ...], ...]] = {}
        self._supraĵa_kvanto = 0
        # 虚词/表词（代词、介词、连词、表词等）：它们才是可独立成词的词条；
        # 既用于中部降权，也用于判断"整词优先"是否应当生效。
        self._funkciaj = frozenset(funkciaj) if funkciaj else frozenset()
        # 词缀与 PIV 基本词根标注（只作为同分时的排序依据，不参与枚举）
        self._prefiksoj = frozenset(prefiksoj) if prefiksoj else frozenset()
        self._sufiksoj = frozenset(sufiksoj) if sufiksoj else frozenset()
        self._fundamentaj = frozenset(fundamentaj) if fundamentaj else frozenset()
        # 专名词干只作后备：常规词表能切分的词完全不受影响
        self._propraj = frozenset(propraj) if propraj else frozenset()
        self._vortaro_propraj = self._vortaro | self._propraj
        self._propra_kaŝmemoro: Dict[str, Tuple[Tuple[str, ...], ...]] = {}
        self._propra_kvanto = 0

    # -- 同分时的构词合理性打分 -------------------------------------------
    def _fundamenta_kvanto(self, partoj: Sequence[str]) -> int:
        """基本词根（PIV ★）数量；同分时优先使用基本词根。"""
        return sum(
            1 for p in partoj
            if p in self._fundamentaj and p not in _FINAJHOJ_CIUJ
        )

    def _afiksa_kvanto(self, partoj: Sequence[str]) -> int:
        """按构词位置合法使用的词缀数；同分时优先“词根 + 后缀”分析。

        只在切分里至少有一个非虚词词根时才计分，且后缀必须紧跟词根或
        另一后缀；这样 ``nek+on+at+a`` 这类纯虚词/词缀串不会靠堆词缀
        压过 ``ne+kon+at+a``。
        """
        havas_radikon = any(
            p not in _FINAJHOJ_CIUJ
            and p not in self._prefiksoj
            and p not in self._sufiksoj
            and p not in self._funkciaj
            for p in partoj
        )
        if not havas_radikon:
            return 0
        n = 0
        for idx, p in enumerate(partoj):
            if p in _FINAJHOJ_CIUJ:
                continue
            if (p in self._prefiksoj and p not in self._sufiksoj
                    and idx < len(partoj) - 1):
                n += 1
            elif (p in self._sufiksoj and p not in self._prefiksoj
                  and idx > 0):
                antau = partoj[idx - 1]
                if (antau not in _FINAJHOJ_CIUJ
                        and antau not in self._prefiksoj
                        and (antau in self._sufiksoj or antau not in self._funkciaj)):
                    n += 1
        return n

    # -- 打分 ------------------------------------------------------------
    def _sxlosilo(self, partoj: Sequence[str]) -> tuple:
        """排序键（越小越优）。

        1. **整词命中优先，但仅限可独立成词的虚词/表词** —— 若整个词本身
           就是 ``la``、``kun``、``kaj`` 这类词条，不应被拆开；但词根表
           里也有 ``homo``、``min``、``kapon`` 这类与屈折形式同形的词根，
           光秃秃的词根通常不能独立成词，不能压过 ``hom+o``、``mi+n``。
        2. **末段是纯语法词尾者优先** —— 否则 ``domon`` 会误判为 ``dom+on``
           （``-on-`` 是后缀），而正解是 ``dom+o+n``
        3. **中部不出现小品词** —— ``Mal+ju+nul+o`` 里的 ``ju`` 是虚词，
           用它做中段属于噪声，应让位给 ``Mal+jun+ul+o``。
           词首位置不受罚（``al+port+u``、``mi+a`` 都是合法的）
        4. 语素数量少者优先 —— 尊重词汇化（``horloĝ+o`` 优于 ``hor+loĝ+o``）
        5. 各段长度平方和大者优先 —— 长匹配优先，避免碎切
        6. 同分时基本词根（PIV ★）多者优先 —— 如 ``virino`` 选
           ``vir+in+o`` 而非 ``vi+rin+o``
        7. 同分时按合法位置使用词缀多者优先 —— 如 ``dometo`` 选
           ``dom+et+o`` 而非 ``do+met+o``
        8. 原始拼写作为稳定 tie-break
        """
        fina = partoj[-1].lower() if partoj else ''
        meze_funkciaj = 0
        for p in partoj[1:-1]:
            if p.lower() in self._funkciaj:
                meze_funkciaj += 1
        return (
            0 if (len(partoj) == 1 and partoj[0].lower() in self._funkciaj) else 1,
            0 if fina in FINAJHOJ_POR_ORDO else 1,
            meze_funkciaj,
            len(partoj),
            -sum(len(p) ** 2 for p in partoj),
            -self._fundamenta_kvanto(partoj),
            -self._afiksa_kvanto(partoj),
            tuple(partoj),
        )

    # -- 枚举 ------------------------------------------------------------
    def _enumeri(self, vorto: str, kun_propraj: bool = False) -> List[Tuple[str, ...]]:
        """枚举 ``vorto`` 的全部合法切分（入参须为归一化小写词形）。"""
        rezultoj: List[Tuple[str, ...]] = []
        v = self._vortaro_propraj if kun_propraj else self._vortaro
        funkciaj = self._funkciaj
        limo = _MAKSIMUMA_ESPLORO

        # 单字母词（如 n / j / o）仍是合法的独立词形，保持兼容
        if len(vorto) == 1:
            return [(vorto,)] if vorto in v else []
        # 省略冠词 l' / l’（= la）：作为已知的独立词形保留原文
        if vorto in ("l'", "l’"):
            return [(vorto,)]

        def _funkcia_kun_n(peco: str) -> bool:
            """虚词/表词中可接宾格 -n 的词（代词、表词、数词等）。"""
            return peco in funkciaj and peco[-1:] in ('i', 'u', 'o', 'a', 'e')

        def _funkcia_kun_j(peco: str) -> bool:
            """可接复数 -j 的表词（-iu / -ia 类）。"""
            return peco in funkciaj and peco[-1:] in ('u', 'a')

        def sercxu(resto: str, akumulo: List[str], profundo: int,
                   stato: str = 'normala') -> None:
            if len(rezultoj) >= limo:
                return
            if not resto:
                if akumulo:
                    rezultoj.append(tuple(akumulo))
                return
            if profundo <= 0 or stato == 'fina':
                return
            antaua = akumulo[-1] if akumulo else ''
            # 倒序遍历 = 先试最长的前缀（词汇化优先）
            for i in range(len(resto), 0, -1):
                peco = resto[:i]
                if peco not in v:
                    continue

                nova_stato = stato
                # ---- 语法词尾与 -j / -n 的形态约束 ----
                if peco in _TERMINALAJ_FINAJHOJ:
                    # -i / -u / -as / -is / -os / -us 必须是最后一个语素
                    if stato != 'normala' or i != len(resto):
                        continue
                    nova_stato = 'fina'
                elif peco == 'o':
                    if stato != 'normala':
                        continue
                    # -o 可作名词词尾（后接 -j/-n），也可作复合词连接元音
                    # （akv+o+melono、neĝ+o+blanka），由后续分支区分。
                    nova_stato = 'o'
                elif peco == 'a':
                    if stato != 'normala':
                        continue
                    nova_stato = 'a'        # 之后只可接 -j / -n
                elif peco in _OJ_AJ_FINAJHOJ:
                    if stato != 'normala':
                        continue
                    nova_stato = 'oj_aj'    # 之后只可接 -n
                elif peco == 'e':
                    if stato != 'normala':
                        continue
                    nova_stato = 'e'        # 之后只可接 -n（方向宾格）
                elif peco == 'j':
                    # -j 只可接在 -o/-a 或 -iu/-ia 类表词之后
                    if stato in ('o', 'a'):
                        nova_stato = 'j'    # 之后还可接 -n
                    elif stato == 'normala' and _funkcia_kun_j(antaua):
                        nova_stato = 'j'
                    else:
                        continue
                elif peco == 'n':
                    # -n 只可接在 -o/-a/-oj/-aj/-e/-j 之后，
                    # 或代词/表词/数词之后；不能直接粘在普通词根后
                    # （否则 homo+n、min 这类同形词根会压过正确切分）。
                    if stato in ('o', 'a', 'oj_aj', 'e', 'j'):
                        nova_stato = 'fina'
                    elif stato == 'normala' and _funkcia_kun_n(antaua):
                        nova_stato = 'fina'
                    else:
                        continue
                elif peco in NUR_FINAJ:
                    # 其他 NUR_FINAJ 已由上面的分支处理
                    continue
                elif stato == 'o':
                    # 连接元音 -o- 之后可以继续复合词（词根/前缀/后缀）
                    nova_stato = 'normala'
                elif stato != 'normala':
                    # 已进入词尾阶段，不能再接词根/词缀
                    continue

                akumulo.append(peco)
                sercxu(resto[i:], akumulo, profundo - 1, nova_stato)
                akumulo.pop()
                if len(rezultoj) >= limo:
                    return

        sercxu(vorto, [], _MAKSIMUMA_PROFUNDECO)
        return rezultoj

    # -- 公共接口 --------------------------------------------------------
    def disigi(self, vorto: str) -> Tuple[Tuple[str, ...], ...]:
        """返回该词的候选切分，最优在前；无法切分时返回空元组。

        分析时忽略大小写并统一 x-system；返回的语素仍按原文切片，
        因此 ``Sxi`` 会得到保留原拼写的 ``('Sx', 'i')``。
        """
        if vorto in self._supraĵa_kaŝmemoro:
            return self._supraĵa_kaŝmemoro[vorto]

        normaligita, limoj = _normaligi_kun_mapo(vorto)
        if normaligita in self._kaŝmemoro:
            kandidatoj = self._kaŝmemoro[normaligita]
        else:
            # 去重后排序，保留前 N 个
            unikaj = list(dict.fromkeys(self._enumeri(normaligita)))
            unikaj.sort(key=self._sxlosilo)
            kandidatoj = tuple(unikaj[: self._maksimumo])

            # 缓存有上限，避免长语料把内存吃光
            if self._kasxita_kvanto > 200000:
                self._kaŝmemoro.clear()
                self._kasxita_kvanto = 0
            self._kaŝmemoro[normaligita] = kandidatoj
            self._kasxita_kvanto += 1

        # 常规词表失败时，再尝试专名/人名/地名词干后备；
        # 这样不会改变任何本来可切分词的候选与排序。
        if not kandidatoj and self._propraj:
            if normaligita in self._propra_kaŝmemoro:
                kandidatoj = self._propra_kaŝmemoro[normaligita]
            else:
                unikaj = list(dict.fromkeys(
                    self._enumeri(normaligita, kun_propraj=True)
                ))
                unikaj.sort(key=self._sxlosilo)
                kandidatoj = tuple(unikaj[: self._maksimumo])

                if self._propra_kvanto > 200000:
                    self._propra_kaŝmemoro.clear()
                    self._propra_kvanto = 0
                self._propra_kaŝmemoro[normaligita] = kandidatoj
                self._propra_kvanto += 1

        # 按归一化边界把候选切分映射回原文（保留大小写与 x-system 拼写）
        rezulto = []
        if limoj is None:
            for partoj in kandidatoj:
                orig_partoj = []
                pos = 0
                for p in partoj:
                    fino = pos + len(p)
                    orig_partoj.append(vorto[pos:fino])
                    pos = fino
                rezulto.append(tuple(orig_partoj))
        else:
            for partoj in kandidatoj:
                orig_partoj = []
                pos = 0
                for p in partoj:
                    fino = pos + len(p)
                    orig_partoj.append(vorto[limoj[pos]:limoj[fino]])
                    pos = fino
                rezulto.append(tuple(orig_partoj))
        rezulto = tuple(rezulto)

        if self._supraĵa_kvanto > 200000:
            self._supraĵa_kaŝmemoro.clear()
            self._supraĵa_kvanto = 0
        self._supraĵa_kaŝmemoro[vorto] = rezulto
        self._supraĵa_kvanto += 1
        return rezulto


# ---------------------------------------------------------------------------
# 分词
# ---------------------------------------------------------------------------

def esperanto_tokenize(text: str) -> List[str]:
    """按"字母/非字母"边界把文本切成词与非词片段。"""
    if not text:
        return ['']
    # 正则的 C 层实现替代逐字符 Python 循环 + 字符串拼接
    # （旧实现是长语料上的主要耗时点之一）。
    return _TOKEN_RE.findall(text)


def formatigi(kandidatoj: Sequence[Sequence[str]]) -> str:
    """把候选切分格式化为统一的标注内容。

    单解与多解使用同一格式：永远是"用 ``|`` 分隔的列表"，
    每个解内部用 ``+`` 分隔语素。
    """
    if not kandidatoj:
        return KONTROLOTO
    return '|'.join('+'.join(partoj) for partoj in kandidatoj)


def prilabori_tekston(teksto: str, dividilo: Dividilo) -> str:
    """对整段文本加注，返回带 ``[[...]]`` 标注的字符串。"""
    eroj = esperanto_tokenize(teksto)
    eligo: List[str] = []
    for ero in eroj:
        if not ero:
            continue
        # 非字母开头的片段（标点、空格、数字）原样输出
        if ero[0] not in ESPERANTO_CHARACTERS:
            eligo.append(ero)
            continue
        kandidatoj = dividilo.disigi(ero)
        eligo.append(ero + '[[' + formatigi(kandidatoj) + ']]')
    return ''.join(eligo)


def prilabori_dosieron(enigo: str, eligo: str, dividilo: Dividilo) -> None:
    with open(enigo, 'r', encoding='utf-8') as f:
        teksto = f.read()
    rezulto = prilabori_tekston(teksto, dividilo)
    with open(eligo, 'w', encoding='utf-8') as f:
        f.write(rezulto)


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------

def _argumentoj(argv: Sequence[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description='Dividas tekstojn en Esperanto laŭ morfemoj.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            'Elformato / 输出格式:\n'
            '  vorto[[solvo1|solvo2|...]]\n'
            '  语素用 "+" 分隔，候选解用 "|" 分隔且最优在前；\n'
            '  单解即列表长度为 1，与多解格式一致；无法切分为 kontroloto。\n'
        ),
    )
    p.add_argument('-i', '--enigo', default='input.txt', help='输入文件（默认 input.txt）')
    p.add_argument('-o', '--eligo', default='output.txt', help='输出文件（默认 output.txt）')
    p.add_argument('-v', '--vortaro', default='./vortaro', help='词表目录（默认 ./vortaro）')
    p.add_argument(
        '-n', '--solvoj', type=int, default=8,
        help='每个词最多输出多少个候选解（默认 8；1 = 仅最优解）',
    )
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ag = _argumentoj(sys.argv[1:] if argv is None else argv)
    if ag.solvoj < 1:
        print('eraro: --solvoj devas esti >= 1', file=sys.stderr)
        return 2

    vortaro = Vortaro().sxargi(ag.vortaro)
    dividilo = Dividilo(
        vortaro.morfemoj(),
        maksimumaj_solvoj=ag.solvoj,
        funkciaj=vortaro.funkciaj(),
        prefiksoj=vortaro.prefiksoj,
        sufiksoj=vortaro.sufiksoj,
        fundamentaj=vortaro.fundamentaj,
        propraj=vortaro.propraj,
    )
    prilabori_dosieron(ag.enigo, ag.eligo, dividilo)
    return 0


if __name__ == '__main__':
    sys.exit(main())

# Maljunulo| — |Ho|, |kompreneble|. |Bonvolu| |sidiĝi|. ( |Al| |la| |knabino|. ) Alportu akvon, infano, purigu la glason antaŭe.
