"""essdiag: программная диагностика вырождения весов в статистических оценках.

Пакет отвечает на один практический вопрос: можно ли доверять оценке, посчитанной по взвешенной выборке, или веса
выродились, то есть настолько неравномерны, что результат держится на малом числе доминирующих наблюдений.
Для ответа используется эффективный размер выборки (ESS) по формуле Киша:

    ESS(w) = (sum w_i) ** 2 / sum w_i ** 2

и его доля от числа наблюдений, которая сравнивается с порогом (по умолчанию 0.5). Порог задает допустимую потерю
точности: при доле ESS, равной 0.5, стандартная ошибка взвешенного среднего растет примерно в 1.41 раза
по сравнению с равными весами (эффект плана Киша, подробнее в документации модуля essdiag.core).

Публичный интерфейс:
    effective_sample_size(weights) -> float: эффективный размер выборки.
    ess_fraction(weights) -> float: доля ESS от числа наблюдений.
    diagnose_weights(weights, threshold=0.5) -> WeightDiagnosis: полная диагностика с заключением о надежности.
    WeightDiagnosis: неизменяемый результат диагностики с полями ess, ess_fraction, reliable и message.
    OshibkaVhodnyhDannyh, OshibkaVesov, OshibkaPoroga: исключения пакета, наследники ValueError. У OshibkaVesov
    есть свойство pozitsiya с индексом первого некорректного веса.
    constants, validation, core, reader: модули пакета, доступные после import essdiag как essdiag.constants
    и так далее.
    __version__: версия пакета.

Модули:
    essdiag.constants: все константы пакета и программы bin/essdiag.
    essdiag.validation: проверка весов и порога, исключения.
    essdiag.core: расчет ESS, диагностика и подробная сводка по весам.
    essdiag.reader: чтение весов из CSV-файла с номерами строк.

Связи между модулями:
    constants ничего не импортирует из пакета, остальные модули берут значения из него. validation проверяет все
    входные данные, core считает и формирует заключение, вызывая validation, reader читает файл и тоже опирается
    на validation. __init__ только собирает публичный интерфейс. Программа командной строки лежит вне пакета,
    в файле bin/essdiag: она делает import essdiag и обращается ко всему через это имя.

Пример использования:
    >>> import essdiag
    >>> essdiag.effective_sample_size([1.0, 1.0, 1.0, 1.0])
    4.0
    >>> essdiag.diagnose_weights([1.0, 0.0, 0.0, 0.0]).reliable
    False
    >>> essdiag.constants.POROG_PO_UMOLCHANIYU
    0.5
"""

from typing import Final

from essdiag import constants, core, reader, validation
from essdiag.core import WeightDiagnosis, diagnose_weights, effective_sample_size, ess_fraction
from essdiag.validation import OshibkaPoroga, OshibkaVesov, OshibkaVhodnyhDannyh

__version__: Final[str] = constants.VERSIYA_PAKETA
"""Версия пакета, взятая из essdiag.constants.VERSIYA_PAKETA, где она записана единственный раз."""

__all__: Final[list[str]] = [
    "OshibkaPoroga",
    "OshibkaVesov",
    "OshibkaVhodnyhDannyh",
    "WeightDiagnosis",
    "__version__",
    "constants",
    "core",
    "diagnose_weights",
    "effective_sample_size",
    "ess_fraction",
    "reader",
    "validation",
]
"""Публичный интерфейс пакета: имена, которые импортирует from essdiag import *."""


if __name__ == "__main__":
    pass
