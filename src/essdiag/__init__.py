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
    __version__: версия пакета.

Модули:
    essdiag.core: расчет ESS и диагностика.
    essdiag.validation: проверка весов и порога, исключения.
    essdiag.__main__: интерфейс командной строки (essdiag и python -m essdiag).

Связи между модулями:
    __init__ только собирает публичный интерфейс из core и validation. core считает и формирует заключение,
    validation проверяет все входные данные, __main__ читает CSV-файл и вызывает diagnose_weights.

Пример использования:
    >>> import essdiag
    >>> essdiag.effective_sample_size([1.0, 1.0, 1.0, 1.0])
    4.0
    >>> essdiag.diagnose_weights([1.0, 0.0, 0.0, 0.0]).reliable
    False
"""

from typing import Final

from essdiag.core import WeightDiagnosis, diagnose_weights, effective_sample_size, ess_fraction
from essdiag.validation import OshibkaPoroga, OshibkaVesov, OshibkaVhodnyhDannyh

__version__: Final[str] = "0.1.0"
"""Версия пакета: единственное место, где она записана; pyproject.toml читает ее отсюда при сборке."""

__all__: Final[list[str]] = [
    "OshibkaPoroga",
    "OshibkaVesov",
    "OshibkaVhodnyhDannyh",
    "WeightDiagnosis",
    "__version__",
    "diagnose_weights",
    "effective_sample_size",
    "ess_fraction",
]
"""Публичный интерфейс пакета: имена, которые импортирует from essdiag import *."""
