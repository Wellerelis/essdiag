# essdiag

**Программная диагностика вырождения весов в статистических оценках.**
**Weight degeneracy diagnostics for statistical estimates.**

[Русская версия](#русская-версия) | [English version](#english-version)

---

## Русская версия

### Кратко

`essdiag` отвечает на один практический вопрос: можно ли доверять оценке,
посчитанной по взвешенной выборке, или веса выродились, то есть настолько
неравномерны, что результат держится на малом числе доминирующих
наблюдений. Пакет вычисляет эффективный размер выборки (ESS) по формуле
Киша, сравнивает его долю от числа наблюдений с порогом, переводит эту долю
в потерю точности (эффект плана Киша) и выдает понятное заключение.

* Работает из Python (функции и неизменяемый результат с полями `ess`,
  `ess_fraction`, `reliable`, `message`) и из командной строки по CSV-файлу,
  без написания кода.
* Отклоняет некорректные данные (пустой массив, отрицательные веса, NaN,
  бесконечность, нулевая сумма, порог вне `[0, 1]`) с понятной ошибкой и
  указанием места, а не выдает молча неверный результат.
* Единственная зависимость: `numpy`.

### Что такое эффективный размер выборки

Пусть есть `n` наблюдений с неотрицательными весами `w_1, ..., w_n`.
Эффективный размер выборки (Kish, 1965) равен

```
ESS(w) = (w_1 + ... + w_n)^2 / (w_1^2 + ... + w_n^2)
```

и показывает, скольким равноправным наблюдениям по точности эквивалентна
взвешенная выборка. Доля ESS, равная `ESS(w) / n`, показывает, какая часть
выборки реально работает во взвешенной оценке.

| Свойство | Пояснение |
|---|---|
| `1 <= ESS(w) <= n` | ESS не бывает меньше одного и больше числа наблюдений |
| `ESS(w) = n` | только если все веса одинаковы |
| `ESS(w) = 1` | если ненулевой вес ровно один |
| `ESS(c * w) = ESS(w)` при `c > 0` | ESS не зависит от масштаба весов |

Разбор примеров (все числа воспроизводятся кодом ниже):

| Веса | Расчет | ESS | Доля ESS |
|---|---|---|---|
| `[1, 1, 1, 1]` | `4^2 / 4` | 4.0 | 1.00 |
| `[0, 0, 5, 0]` | `5^2 / 25` | 1.0 | 0.25 |
| `[1, 2, 3, 4]` | `10^2 / 30` | 3.3333 | 0.8333 |

### Статистический смысл порога

Величина `n / ESS` совпадает с эффектом плана (design effect) Киша для
взвешенного среднего: во столько раз дисперсия взвешенного среднего больше,
чем у обычного среднего по `n` наблюдениям. Стандартная ошибка растет в
`sqrt(n / ESS)` раз. Поэтому порог доли ESS задает допустимую потерю
точности:

| Доля ESS | `n / ESS` | Рост стандартной ошибки, раз |
|---|---|---|
| 1.0 | 1 | 1.00 |
| 0.5 | 2 | 1.41 (порог по умолчанию) |
| 0.25 | 4 | 2.00 |
| 0.1 | 10 | 3.16 |

Если доля ESS ниже порога, точность взвешенной оценки хуже допустимой, и
оценка считается статистически необоснованной. Связь с дисперсией точна для
взвешенного среднего независимых наблюдений с одинаковой дисперсией и служит
ориентиром для остальных взвешенных оценок.

Заключение дополнительно предупреждает о двух особых случаях (на поле
`reliable` предупреждения не влияют):

* **все веса одинаковы**: ESS не зависит от масштаба, поэтому одинаковые
  веса всегда дают `ESS = n`; если веса получены оценщиком, он мог
  выродиться в константу;
* **ESS меньше 10**: доля может быть высокой, но оценка опирается на
  слишком малое число эффективных наблюдений.

### Установка

Требуется Python 3.10 или новее. Рекомендуется виртуальное окружение:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

Установка готового пакета из релиза на GitHub (собирать ничего не нужно,
`numpy` поставится автоматически):

```bash
pip install https://github.com/Wellerelis/essdiag/releases/download/v0.2.0/essdiag-0.2.0-py3-none-any.whl
```

Тот же файл `essdiag-0.2.0-py3-none-any.whl` и архив исходников
`essdiag-0.2.0.tar.gz` можно скачать вручную со страницы релиза
[v0.2.0](https://github.com/Wellerelis/essdiag/releases/tag/v0.2.0) и поставить
командой `pip install essdiag-0.2.0-py3-none-any.whl`.

Установка из исходников:

```bash
git clone https://github.com/Wellerelis/essdiag.git
cd essdiag
pip install .                    # обычная установка
pip install -e ".[test]"         # режим разработки вместе с pytest
```

После установки в окружении появляются пакет `essdiag` (для `import essdiag`)
и команда `essdiag` (это файл `bin/essdiag` из репозитория).

### Использование из Python

```python
>>> import essdiag
>>> essdiag.effective_sample_size([1.0, 1.0, 1.0, 1.0])
4.0
>>> essdiag.effective_sample_size([0, 0, 5, 0])
1.0
>>> round(essdiag.ess_fraction([1, 2, 3, 4]), 4)
0.8333
>>> diagnoz = essdiag.diagnose_weights([100.0, 1.0, 1.0, 1.0, 1.0])
>>> diagnoz.reliable
False
>>> round(diagnoz.ess, 4), round(diagnoz.ess_fraction, 4)
(1.0812, 0.2162)
>>> print(diagnoz.message)
Веса ненадежны: ESS = 1.08, число наблюдений 5, доля ESS 21.6%, это ниже порога 50.0%. Эффект плана Киша n/ESS = 4.62: стандартная ошибка взвешенного среднего примерно в 2.15 раза больше, чем при равных весах, а порог допускает не более 1.41 раза. Оценка фактически опирается лишь на малую часть выборки (около 1 из 5). Внимание: ESS меньше 10, оценка опирается на слишком малое число эффективных наблюдений независимо от равномерности весов (вывод о надежности сделан только по доле ESS).
>>> essdiag.diagnose_weights([100.0, 1.0, 1.0, 1.0, 1.0], threshold=0.2).reliable
True
```

Результат `WeightDiagnosis` является неизменяемым датаклассом, поэтому его
легко передать дальше для автоматической обработки:

```python
>>> import dataclasses
>>> sorted(dataclasses.asdict(diagnoz))
['ess', 'ess_fraction', 'message', 'reliable']
```

### Входные данные и ошибки

Веса принимаются в виде списка, кортежа, `range`, массива numpy или столбца
pandas. Правила приведения типов:

* целые и вещественные числа принимаются как есть;
* строки принимаются, если это запись числа: пробелы по краям отбрасываются,
  десятичная запятая читается как точка (`" 2,5 "` означает 2.5);
* логические значения `True` и `False` отклоняются: столбец признака,
  случайно переданный вместо весов, не превратится молча в веса 1 и 0.

```python
>>> essdiag.effective_sample_size(["1", " 2,5 "])
1.6896551724137927
```

Все ошибки во входных данных возбуждают `ValueError`. Точнее, это
исключения пакета, наследники `ValueError`. Если ошибка относится к
конкретному весу, его индекс доступен в свойстве `pozitsiya`:

```python
>>> try:
...     essdiag.effective_sample_size([1.0, 2.0, -3.0])
... except ValueError as oshibka:
...     print(type(oshibka).__name__, oshibka, oshibka.pozitsiya)
OshibkaVesov веса не могут быть отрицательными, найдено отрицательных значений: 1, первое с индексом 2 2
```

| Ситуация | Исключение | `pozitsiya` |
|---|---|---|
| пустой массив весов | `OshibkaVesov` | нет |
| отрицательные веса | `OshibkaVesov` | индекс первого |
| NaN или бесконечность среди весов | `OshibkaVesov` | индекс первого |
| нулевая сумма весов | `OshibkaVesov` | нет |
| логические значения | `OshibkaVesov` | индекс, если значение среди чисел |
| строка, не являющаяся числом, или нечисловой объект | `OshibkaVesov` | индекс |
| массив не одномерный | `OshibkaVesov` | нет |
| порог вне `[0, 1]`, NaN или логическое значение | `OshibkaPoroga` | нет |

### Использование из командной строки

После установки программа запускается командой `essdiag`. Это файл
`bin/essdiag` из репозитория: pip копирует его в папку `bin` виртуального
окружения, поэтому команда доступна из любой папки.

```bash
essdiag input.csv --threshold 0.5
```

| Аргумент | Назначение |
|---|---|
| `input.csv` | CSV-файл с одним столбцом весов |
| `--threshold` | порог доли ESS из отрезка `[0, 1]`, по умолчанию 0.5 |
| `--desyatichnaya-zapyataya` | файл из Excel с русскими настройками: числа `0,5` и разделитель `;` |
| `--podrobno` | дополнительно вывести сводку по весам и доминирующим наблюдениям |
| `--json` | вывести результат одним JSON-объектом |
| `--version` | показать версию программы |
| `-h`, `--help` | показать справку |

Формат входного файла: один столбец чисел, по одному весу в строке. Первая
непустая строка может быть заголовком (например, `weight`). Пустые строки и
пустые ячейки в конце строки (`1.0,`) пропускаются, значения в кавычках и
пробелы по краям допускаются. Кодировка UTF-8 (метка BOM из Excel
допускается; файл в другой кодировке дает понятную ошибку с советом
пересохранить его как «CSV UTF-8»).

Пример с надежными весами (`nadezhnye.csv`, заголовок `weight` и 12 весов
1.0, 1.2, 0.9, 1.1, 0.8, 1.0, 1.3, 0.7, 1.0, 1.1, 0.9, 1.0):

```console
$ essdiag nadezhnye.csv
Взвешиваю веса на весах, гири откалиброваны по Кишу...
ESS: 11.7073
Доля ESS: 0.9756
Порог: 0.5
Веса надежны: ESS = 11.71, число наблюдений 12, доля ESS 97.6%, это не ниже порога 50.0%. Эффект плана Киша n/ESS = 1.03: стандартная ошибка взвешенного среднего примерно в 1.01 раза больше, чем при равных весах.
Можно взвешивать спокойно, выборка не похудела.
$ echo $?
0
```

Пример с вырожденными весами (`vyrozhdennye.csv` с весами 100, 1, 1, 1, 1) и
сводкой о доминирующих наблюдениях:

```console
$ essdiag vyrozhdennye.csv --podrobno
Взвешиваю веса на весах, гири откалиброваны по Кишу...
ESS: 1.0812
Доля ESS: 0.2162
Порог: 0.5
Число наблюдений: 5
Сумма весов: 104
Максимальная доля одного веса: 96.2%
Нулевых весов: 0
Наблюдений, несущих 50% суммарного веса: 1 из 5
Наблюдений, несущих 90% суммарного веса: 1 из 5
Веса ненадежны: ESS = 1.08, число наблюдений 5, доля ESS 21.6%, это ниже порога 50.0%. Эффект плана Киша n/ESS = 4.62: стандартная ошибка взвешенного среднего примерно в 2.15 раза больше, чем при равных весах, а порог допускает не более 1.41 раза. Оценка фактически опирается лишь на малую часть выборки (около 1 из 5). Внимание: ESS меньше 10, оценка опирается на слишком малое число эффективных наблюдений независимо от равномерности весов (вывод о надежности сделан только по доле ESS).
Выборка худеет на глазах, без пересмотра весов дальше нельзя.
$ echo $?
1
```

Файл, сохраненный Excel с русскими настройками (строки вида `0,9;`),
читается с флагом `--desyatichnaya-zapyataya`. Без флага программа
завершится с ошибкой и подскажет, какой флаг добавить:

```console
$ essdiag excel_ru.csv --desyatichnaya-zapyataya
Взвешиваю веса на весах, гири откалиброваны по Кишу...
ESS: 11.8033
Доля ESS: 0.9836
Порог: 0.5
Веса надежны: ESS = 11.80, число наблюдений 12, доля ESS 98.4%, это не ниже порога 50.0%. Эффект плана Киша n/ESS = 1.02: стандартная ошибка взвешенного среднего примерно в 1.01 раза больше, чем при равных весах.
Можно взвешивать спокойно, выборка не похудела.
```

Машиночитаемый вывод для сценариев и других программ:

```console
$ essdiag nadezhnye.csv --json
{
  "ess": 11.70731707317073,
  "ess_fraction": 0.9756097560975608,
  "reliable": true,
  "message": "Веса надежны: ESS = 11.71, число наблюдений 12, доля ESS 97.6%, это не ниже порога 50.0%. Эффект плана Киша n/ESS = 1.03: стандартная ошибка взвешенного среднего примерно в 1.01 раза больше, чем при равных весах."
}
```

С флагом `--podrobno` в JSON добавляется объект `podrobnosti` со сводкой.

Если ошибка относится к конкретному весу, сообщение называет номер строки
файла (`minus.csv`: заголовок `weight` и веса 1, 2, -5):

```console
$ essdiag minus.csv
Взвешиваю веса на весах, гири откалиброваны по Кишу...
usage: essdiag [-h] [--threshold THRESHOLD] [--desyatichnaya-zapyataya]
               [--podrobno] [--json] [--version]
               input.csv
essdiag: error: веса не могут быть отрицательными, найдено отрицательных значений: 1, первое с индексом 2 (строка 4 файла minus.csv), с такими весами даже весы бессильны
$ echo $?
2
```

Коды возврата:

| Код | Значение |
|---|---|
| 0 | веса надежны: доля ESS не ниже порога |
| 1 | веса ненадежны: доля ESS ниже порога |
| 2 | ошибка ввода: нет файла, неверный формат, некорректные веса или порог |

Код возврата позволяет остановить дальнейший анализ, если веса ненадежны:

```bash
essdiag weights.csv && python analiz.py
```

### Публичный интерфейс

| Объект | Описание |
|---|---|
| `effective_sample_size(weights) -> float` | эффективный размер выборки |
| `ess_fraction(weights) -> float` | доля ESS от числа наблюдений |
| `diagnose_weights(weights, threshold=0.5) -> WeightDiagnosis` | полная диагностика с заключением |
| `WeightDiagnosis` | неизменяемый результат: `ess`, `ess_fraction`, `reliable`, `message` |
| `OshibkaVhodnyhDannyh` | общее исключение пакета, наследник `ValueError` |
| `OshibkaVesov` | некорректные веса, свойство `pozitsiya` |
| `OshibkaPoroga` | некорректный порог |
| `essdiag.core.sobrat_podrobnosti(vesa) -> dict` | подробная сводка по весам (флаг `--podrobno`) |
| `essdiag.reader.prochitat_vesa(put) -> VesaIzFaila` | веса из CSV-файла с номерами строк |
| `essdiag.constants` | все константы: порог по умолчанию, тексты, коды возврата |

Все это доступно после одной строки `import essdiag`, например
`essdiag.constants.POROG_PO_UMOLCHANIYU`.

Подробная документация каждой функции и класса находится в докстрингах:

```python
help(essdiag.diagnose_weights)
```

### Структура пакета

```
essdiag/
├── bin/
│   └── essdiag              программа командной строки, "лицо" проекта
├── essdiag/                 пакет
│   ├── __init__.py          публичный интерфейс, import essdiag
│   ├── constants.py         все константы пакета и программы
│   ├── validation.py        проверка весов и порога, исключения
│   ├── core.py              расчет ESS, WeightDiagnosis, diagnose_weights, подробная сводка
│   ├── reader.py            чтение весов из CSV-файла с номерами строк
│   └── py.typed             маркер наличия аннотаций типов
├── tests/
│   ├── test_essdiag.sh      тест программы essdiag из командной строки
│   └── test_core.py         модульные тесты функций пакета (pytest)
├── pyproject.toml           метаданные, зависимости, настройки ruff, pyright, pytest
├── README.md                этот файл
├── LICENSE                  лицензия MIT
└── .gitignore               служебные файлы, которые не попадают в git
```

Программа `bin/essdiag` подключает пакет одной строкой `import essdiag`:
разбирает аргументы, читает файл через `essdiag.reader`, вызывает
`essdiag.diagnose_weights` и печатает результат. Сам пакет ничего не знает
о командной строке. Внутри пакета модуль `constants` ничего не импортирует,
`validation` проверяет все входные данные, а `core` и `reader` опираются на
него, поэтому каждая ошибка обнаруживается в одном месте и сопровождается
понятным сообщением.

### Разработка

Все команды выполняются из корня репозитория (папки с `pyproject.toml`):

```bash
pip install -e ".[dev]"          # пакет и команда essdiag, pytest, ruff, pyright, build, twine
bash tests/test_essdiag.sh       # тест программы essdiag из командной строки
pytest -q                        # тесты функций пакета и примеры из докстрингов
ruff check .                     # стиль, PEP8, строка до 120 символов, полнота документации, включая bin/essdiag
pyright                          # проверка типов пакета и тестов в режиме strict
python -m build                  # сборка sdist и wheel в папку dist/ для релиза
```

Набор `test` (`pip install -e ".[test]"`) ставит только pytest и нужен,
чтобы просто запустить тесты. pyright проверяет только файлы с расширением
`.py`, поэтому `bin/essdiag` для него проверяется копией с расширением:
`cp bin/essdiag /tmp/essdiag_bin.py && pyright /tmp/essdiag_bin.py`.

Документация написана в стиле Google: у каждого модуля развернутое описание
с примером использования, у каждой функции, метода и свойства разделы
`Args`, `Returns`, `Raises` и `Examples`, у каждой константы свое описание.
`ruff check` проверяет, что разделы `Args` перечисляют все параметры, а
`pytest -q` выполняет все примеры из докстрингов как тесты. Автоформатер
`ruff format` в проекте не используется: длинные строки переносятся обратным
слешем, а форматер заменил бы такие переносы скобками.

### Литература

1. Kish L. Survey Sampling. New York: John Wiley & Sons, 1965.
2. Python Packaging User Guide. URL: https://packaging.python.org/

### Лицензия

MIT, см. файл [LICENSE](LICENSE).

---

## English version

### Summary

`essdiag` answers one practical question: can an estimate computed from a
weighted sample be trusted, or have the weights degenerated, so that the
result rests on a few dominant observations? The package computes Kish's
effective sample size (ESS), compares its fraction of the number of
observations with a threshold, translates the fraction into a loss of
precision (Kish's design effect) and returns a plain-language verdict (in
Russian). It works from Python and from the command line. The only
dependency is `numpy`.

### Effective sample size and the threshold

For `n` observations with non-negative weights `w_1, ..., w_n`, Kish's
effective sample size is

```
ESS(w) = (w_1 + ... + w_n)^2 / (w_1^2 + ... + w_n^2)
```

Key properties: `1 <= ESS(w) <= n`; `ESS(w) = n` only for equal weights;
`ESS(w) = 1` for a single non-zero weight; `ESS(c * w) = ESS(w)` for any
`c > 0`. The ratio `n / ESS` is Kish's design effect for the weighted mean,
so the standard error grows by `sqrt(n / ESS)`. Weights are reported as
reliable when `ess_fraction >= threshold`; the default threshold 0.5 allows
the standard error to grow by at most `sqrt(2)`, about 1.41 times. The
verdict also warns when all weights are equal and when ESS is below 10.

### Installation

Python 3.10 or newer is required.

```bash
pip install https://github.com/Wellerelis/essdiag/releases/download/v0.2.0/essdiag-0.2.0-py3-none-any.whl
```

The wheel and the source archive are attached to the
[v0.2.0 release](https://github.com/Wellerelis/essdiag/releases/tag/v0.2.0).
From source: `git clone https://github.com/Wellerelis/essdiag.git`, then
`pip install .` in the cloned folder. Installation provides the `essdiag`
package and the `essdiag` command (the `bin/essdiag` script).

### Python usage

```python
>>> import essdiag
>>> essdiag.effective_sample_size([1, 2, 3, 4])
3.3333333333333335
>>> result = essdiag.diagnose_weights([100.0, 1.0, 1.0, 1.0, 1.0])
>>> result.reliable
False
>>> round(result.ess_fraction, 4)
0.2162
```

`WeightDiagnosis` is an immutable dataclass with the fields `ess`,
`ess_fraction`, `reliable` and `message`. Weights may be given as lists,
tuples, numpy arrays or pandas columns; numeric strings (including a
decimal comma) are accepted, booleans are rejected. Every invalid input
(empty array, negative weights, NaN or infinity, zero sum, threshold outside
`[0, 1]`) raises `ValueError`; the exact classes are `OshibkaVesov` (invalid
weights, with the index of the first bad value in `pozitsiya`) and
`OshibkaPoroga` (invalid threshold), both subclasses of
`OshibkaVhodnyhDannyh`, which subclasses `ValueError`.

### Command-line usage

```bash
essdiag input.csv --threshold 0.5
```

The input is a CSV file with one column of weights; an optional header line,
blank lines and trailing empty cells are skipped.
`--desyatichnaya-zapyataya` ("decimal comma") reads files saved by Excel
with Russian locale settings (`0,5` numbers, `;` separator). `--podrobno`
("in detail") additionally prints the number of observations, the sum of
weights, the largest single-weight share, the number of zero weights and how
many observations carry 50% and 90% of the total weight. `--json` prints a
single JSON object. Errors in a particular weight report its line number in
the file.

| Exit code | Meaning |
|---|---|
| 0 | weights are reliable |
| 1 | weights are unreliable |
| 2 | input error (missing file, bad format, invalid weights or threshold) |

### Development

```bash
pip install -e ".[dev]"
bash tests/test_essdiag.sh
pytest -q
ruff check . && pyright
python -m build
```

### References

1. Kish L. Survey Sampling. New York: John Wiley & Sons, 1965.

### License

MIT, see [LICENSE](LICENSE).
