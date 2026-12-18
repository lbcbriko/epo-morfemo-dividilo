# epo-morfemo-dividilo

Morfemodividilo por Esperanto: dividas vortojn en Esperantaj tekstoj en radikojn, prefiksojn, sufiksojn kaj gramatikajn finaĵojn, kaj eligas plurajn kandidatojn laŭ fidindeco.

## Uzado

```bash
python3 radiko.py -i input.txt -o output.txt [-n 8] [-v ./vortaro]
```

- `-i` / `-o`: eniga / eliga dosiero
- `-n`: maksimuma nombro da kandidatoj por ĉiu vorto (defaŭlte 8)
- `-v`: dosierujo de vortaroj (defaŭlte `./vortaro`)

## Eliga formato

`vorto[[solvo1|solvo2|...]]`

- Morfemoj estas apartigitaj per `+`, kandidatoj per `|`, la plej bona solvo unue
- Unuopa solvo ankaŭ estas skribata kiel listo
- Neanalizebla vorto estas skribata kiel `kontroloto`

| Kazo | Eligo |
|---|---|
| unu solvo | `domo[[dom+o]]` |
| leksikigita formo unue | `horloĝo[[horloĝ+o|hor+loĝ+o]]` |
| vera homonimio | `heroino[[heroin+o|hero+in+o]]` |
| divido malsukcesa | `kŝŝŝ[[kontroloto]]` |
| originala x-system literumo konservita | `Vendigxis[[Vend+igx+is|Ven+di+gxis]]` |
| apostrofita artikolo | `l'[[l']]` |

## Trajtoj

- Vortaro bazita sur radikoj el PIV, kun aparta dosiero por aldonaj radikoj
- Subtenas skribon kun supersignoj kaj x-system (`cx/gx/hx/jx/sx/ux`)
- Stata maŝino por gramatikaj finaĵoj: traktas `-o/-a/-e/-i/-u/-j/-n` kaj kunmetan ligovokalon
- Radikoj de propraj nomoj (personaj kaj lokaj) estas nur rezervaj kaj ne influas normalan dividon
- Subtenas apostrofitan artikolon `l'` / `l’`
- Kun kaŝmemoro kaj protekto kontraŭ komplekseco, taŭga por prilabori grandajn tekstojn

## Vortaro

| Dosiero | Enhavo |
|---|---|
| `vortaro/radiko.txt` | ĉefa radikaro el PIV |
| `vortaro/aldonaj-radikoj.txt` | aldonaj radikoj / leksikigitaj kunmetaĵoj |
| `vortaro/propraj-nomoj.txt` | rezerva tabelo de radikoj de propraj nomoj |
| `vortaro/prefikso.txt` / `sufikso.txt` | prefiksoj, sufiksoj |
| `vortaro/tabelvorto.txt` / `vorteto.txt` | tabelvortoj, vortetoj |
| `vortaro/fundamenta-radiko.txt` | markoj de fundamentaj radikoj el PIV |
| `vortaro/vokalo-fina-radiko/`, `kvazaux-*` | limigaj / markaj tabeloj |

## Testado

```bash
python3 tests/test_radiko.py
```

## Permesilo

AGPL-3.0; fontoj kaj permesiloj de eksteraj vortaroj estas notitaj en la kapoj de la koncernaj dosieroj.
```
