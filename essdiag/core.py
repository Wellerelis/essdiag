"""Расчет эффективного размера выборки (ESS) и диагностика вырождения весов.

Эффективный размер выборки (effective sample size, ESS) показывает, скольким равноправным наблюдениям
эквивалентна выборка из n наблюдений с весами w_1, ..., w_n. Используется формула Киша (Kish, 1965):

    ESS(w) = (w_1 + ... + w_n) ** 2 / (w_1 ** 2 + ... + w_n ** 2)

Свойства формулы, на которые опирается диагностика:
    1 <= ESS(w) <= n для любых корректных весов.
    ESS(w) = n тогда и только тогда, когда все веса одинаковы.
    ESS(w) = 1, если ненулевой вес ровно один.
    ESS(c * w) = ESS(w) для любого c > 0, то есть ESS не зависит от масштаба весов
    (числитель и знаменатель умножаются на c ** 2).

Доля ESS, равная ESS(w) / n, лежит в отрезке [1 / n, 1] и показывает, какая часть выборки реально работает
во взвешенной оценке. Если доля мала, взвешенная оценка опирается на немногие наблюдения с большими весами,
и ее разброс намного больше, чем можно ожидать по номинальному размеру выборки. Такое явление называют
вырождением весов.

Статистический смысл порога:
    Величина n / ESS совпадает с эффектом плана (design effect) Киша для взвешенного среднего: во столько раз
    дисперсия взвешенного среднего больше дисперсии обычного среднего по n наблюдениям при одинаковой
    дисперсии наблюдений. Стандартная ошибка при этом растет в sqrt(n / ESS) раз. Поэтому порог доли ESS
    напрямую задает допустимую потерю точности:

        Доля ESS    n / ESS    Рост стандартной ошибки, раз
        1.0         1          1.00
        0.5         2          1.41 (порог по умолчанию)
        0.25        4          2.00
        0.1         10         3.16

    Если доля ниже порога, точность взвешенной оценки хуже допустимой, и оценка считается статистически
    необоснованной. Связь с дисперсией является приближением: она точна для взвешенного среднего независимых
    наблюдений с одинаковой дисперсией и служит ориентиром для остальных взвешенных оценок.

Связи с другими модулями:
    Все проверки входных данных выполняет essdiag.validation (функции proverit_vesa и proverit_porog),
    этот модуль только считает. Порог по умолчанию, тексты предупреждений и ключи сводки берутся
    из essdiag.constants. Функции модуля экспортирует essdiag.__init__, а программа bin/essdiag вызывает
    diagnose_weights и, при флаге --podrobno, sobrat_podrobnosti и oformit_podrobnosti.

Классы:
    WeightDiagnosis: неизменяемый результат диагностики массива весов.

Функции:
    effective_sample_size: эффективный размер выборки по формуле Киша.
    ess_fraction: доля эффективного размера выборки от числа наблюдений.
    diagnose_weights: полная диагностика весов с заключением о надежности.
    sobrat_podrobnosti: подробная сводка по весам и доминирующим наблюдениям.
    oformit_podrobnosti: подробная сводка в виде текста для печати.

Пример использования:
    >>> diagnoz = diagnose_weights([1.0, 1.0, 1.0, 1.0])
    >>> diagnoz.ess, diagnoz.reliable
    (4.0, True)

Литература:
    Kish L. Survey Sampling. New York: John Wiley & Sons, 1965.
"""

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from essdiag.constants import (
    DOLYA_POCHTI_VSEGO_VESA,
    DOLYA_POLOVINY_VESA,
    DOPUSK_SRAVNENIYA_DOLEI,
    KLYUCH_CHISLO_NABLYUDENII,
    KLYUCH_CHISLO_NULEVYH,
    KLYUCH_MAKSIMALNAYA_DOLYA,
    KLYUCH_NESUT_POCHTI_VSE,
    KLYUCH_NESUT_POLOVINU,
    KLYUCH_SUMMA_VESOV,
    KONETS_STROKI,
    MINIMALNOE_CHISLO_DLYA_SRAVNENIYA,
    MINIMALNYI_ESS,
    POROG_PO_UMOLCHANIYU,
    PREDUPREZHDENIE_MALYI_ESS,
    PREDUPREZHDENIE_ODINAKOVYE_VESA,
)
from essdiag.validation import proverit_porog, proverit_vesa


@dataclass(frozen=True)
class WeightDiagnosis:
    """Неизменяемый результат диагностики массива весов.

    Объект создается функцией diagnose_weights и хранит численные показатели вместе с текстовым заключением.
    Класс объявлен как dataclass(frozen=True): после создания поля нельзя изменить, поэтому результат
    диагностики нельзя случайно испортить в вызывающем коде. Попытка присвоить полю новое значение
    возбуждает dataclasses.FrozenInstanceError. Объект легко превратить в словарь функцией
    dataclasses.asdict для дальнейшей автоматической обработки.

    Attributes:
        ess: Эффективный размер выборки по формуле Киша, значение из отрезка [1, n].
        ess_fraction: Доля эффективного размера выборки от общего числа наблюдений, значение из отрезка [1 / n, 1].
        reliable: Результат сравнения ess_fraction >= threshold.
        message: Текстовое заключение на русском языке с показателями, эффектом плана Киша и предупреждениями.

    Examples:
        >>> diagnoz = diagnose_weights([1.0, 1.0, 1.0, 1.0])
        >>> diagnoz.ess, diagnoz.ess_fraction, diagnoz.reliable
        (4.0, 1.0, True)
    """

    ess: float
    """Эффективный размер выборки (sum w) ** 2 / sum w ** 2."""

    ess_fraction: float
    """Доля ESS от числа наблюдений, значение из отрезка [1 / n, 1]."""

    reliable: bool
    """True, если ess_fraction >= threshold, иначе False."""

    message: str
    """Текстовое заключение о надежности весов на русском языке."""


def _ess_proverennyh_vesov(proverennye_vesa: npt.NDArray[np.float64]) -> float:
    """Вычисляет ESS для массива, уже прошедшего проверку.

    Внутренняя функция без проверок: ее вызывают только публичные функции модуля после
    essdiag.validation.proverit_vesa.

    Перед расчетом веса делятся на максимальный вес. Благодаря независимости ESS от масштаба результат
    от этого не меняется, зато все значения оказываются в отрезке [0, 1]. Это защищает от переполнения при
    очень больших весах (например, 1e200, квадрат которого не помещается в float64) и от потери точности
    при очень маленьких.

    Args:
        proverennye_vesa: Одномерный массив float64 конечных неотрицательных весов с положительной суммой.

    Returns:
        Эффективный размер выборки, значение из отрезка [1, n].

    Examples:
        >>> _ess_proverennyh_vesov(np.array([1.0, 1.0, 0.0]))
        2.0
    """
    normirovannye_vesa = proverennye_vesa / proverennye_vesa.max()
    summa_vesov = float(normirovannye_vesa.sum())
    summa_kvadratov = float(np.square(normirovannye_vesa).sum())
    return summa_vesov**2 / summa_kvadratov


def effective_sample_size(weights: npt.ArrayLike) -> float:
    """Вычисляет эффективный размер выборки (ESS) по формуле Киша.

    Формула ESS(w) = (sum w_i) ** 2 / sum w_i ** 2 дает число равноправных наблюдений, которому по точности
    эквивалентна взвешенная выборка. Чем сильнее веса отличаются друг от друга, тем меньше ESS.

    Результат не зависит от масштаба весов: веса [1, 2, 3] и [10, 20, 30] дают одинаковый ESS. Поэтому функцию
    можно применять как к нормированным весам (сумма равна 1), так и к ненормированным.

    Args:
        weights: Одномерная последовательность конечных неотрицательных весов, хотя бы один из которых больше
            нуля: список, кортеж, range, массив numpy или столбец pandas. Строковые записи чисел (например, "0,5")
            допускаются, логические значения нет.

    Returns:
        Эффективный размер выборки, значение из отрезка [1, n], где n равно числу весов.

    Raises:
        ValueError: Если веса некорректны (точный тип исключения essdiag.validation.OshibkaVesov, наследник
            ValueError): массив пустой или не одномерный, содержит логические значения, строки, не являющиеся
            записью числа, или нечисловые объекты, NaN, бесконечность, отрицательные значения или имеет нулевую
            сумму. Полный перечень проверок приведен в essdiag.validation.proverit_vesa. Если ошибка относится
            к конкретному весу, его индекс доступен в свойстве pozitsiya исключения.

    Examples:
        Равномерные веса: каждое наблюдение работает полностью.

        >>> effective_sample_size([1.0, 1.0, 1.0, 1.0])
        4.0

        Единственный ненулевой вес: работает одно наблюдение.

        >>> effective_sample_size([0.0, 0.0, 5.0, 0.0])
        1.0

        Произвольные веса: (1 + 2 + 3 + 4) ** 2 / (1 + 4 + 9 + 16) = 100 / 30.

        >>> round(effective_sample_size([1, 2, 3, 4]), 4)
        3.3333
    """
    vesa_dlya_ess = proverit_vesa(weights)
    return _ess_proverennyh_vesov(vesa_dlya_ess)


def ess_fraction(weights: npt.ArrayLike) -> float:
    """Вычисляет долю эффективного размера выборки от числа наблюдений.

    Доля равна ESS(w) / n, где n равно числу весов, включая нулевые. Ее удобно сравнивать с порогом независимо
    от размера выборки: доля 1 означает отсутствие потерь от взвешивания, доля 1 / n означает, что вся оценка
    держится на одном наблюдении.

    Наблюдения с нулевым весом учитываются в n намеренно: нулевой вес означает, что наблюдение было в выборке,
    но взвешивание его полностью отбросило, и эта потеря должна отражаться в доле ESS.

    Args:
        weights: Одномерная последовательность конечных неотрицательных весов, хотя бы один из которых больше
            нуля: список, кортеж, range, массив numpy или столбец pandas. Строковые записи чисел (например, "0,5")
            допускаются, логические значения нет.

    Returns:
        Доля ESS, значение из отрезка [1 / n, 1].

    Raises:
        ValueError: Если веса некорректны (точный тип исключения essdiag.validation.OshibkaVesov), по тем же
            правилам, что и в effective_sample_size.

    Examples:
        >>> ess_fraction([1.0, 1.0, 1.0, 1.0])
        1.0
        >>> ess_fraction([0.0, 0.0, 5.0, 0.0])
        0.25
        >>> round(ess_fraction([1, 2, 3, 4]), 4)
        0.8333
    """
    vesa_dlya_doli = proverit_vesa(weights)
    return _ess_proverennyh_vesov(vesa_dlya_doli) / vesa_dlya_doli.size


def diagnose_weights(weights: npt.ArrayLike, threshold: float = POROG_PO_UMOLCHANIYU) -> WeightDiagnosis:
    """Проводит полную диагностику весов и формирует заключение.

    Функция вычисляет эффективный размер выборки и его долю, сравнивает долю с порогом и составляет текстовое
    заключение. Веса признаются надежными, если ess_fraction >= threshold. Заключение содержит эффект плана
    Киша n / ESS и рост стандартной ошибки взвешенного среднего sqrt(n / ESS) по сравнению с равными весами
    (см. документацию модуля), чтобы вывод о надежности был понятен количественно.

    Дополнительно в заключение добавляются предупреждения в двух особых случаях. На значение поля reliable
    они не влияют:
        Все веса одинаковы. Формула Киша не зависит от масштаба, поэтому одинаковые веса всегда дают ESS = n
        и максимальную надежность, каким бы ни было их общее значение. Если веса получены каким-либо
        оценщиком, такая картина может означать, что оценщик выродился и выдает константу.
        ESS меньше MINIMALNYI_ESS (10). Доля ESS может быть высокой, но оценка все равно опирается на слишком
        малое число эффективных наблюдений.

    Args:
        weights: Одномерная последовательность конечных неотрицательных весов, хотя бы один из которых больше
            нуля: список, кортеж, range, массив numpy или столбец pandas. Строковые записи чисел (например, "0,5")
            допускаются, логические значения нет.
        threshold: Минимальная доля ESS, при которой веса считаются надежными. Должна лежать в отрезке [0, 1].
            По умолчанию 0.5, что соответствует росту стандартной ошибки взвешенного среднего не более чем
            примерно в 1.41 раза.

    Returns:
        Неизменяемый объект WeightDiagnosis с полями ess, ess_fraction, reliable и message.

    Raises:
        ValueError: Если порог некорректен: вне отрезка [0, 1], равен NaN, является логическим значением или
            не является числом (точный тип essdiag.validation.OshibkaPoroga). Если веса некорректны по правилам
            effective_sample_size (точный тип essdiag.validation.OshibkaVesov). Порог проверяется первым.

    Examples:
        Веса без вырождения:

        >>> diagnoz = diagnose_weights([1.0, 1.2, 0.9, 1.1, 0.8])
        >>> diagnoz.reliable
        True
        >>> round(diagnoz.ess_fraction, 3)
        0.98

        Один вес подавляет остальные:

        >>> diagnoz = diagnose_weights([100.0, 1.0, 1.0, 1.0, 1.0])
        >>> diagnoz.reliable
        False
        >>> print(diagnoz.message)  # doctest: +NORMALIZE_WHITESPACE
        Веса ненадежны: ESS = 1.08, число наблюдений 5, доля ESS 21.6%, это ниже порога 50.0%. Эффект плана
        Киша n/ESS = 4.62: стандартная ошибка взвешенного среднего примерно в 2.15 раза больше, чем при равных
        весах, а порог допускает не более 1.41 раза. Оценка фактически опирается лишь на малую часть выборки
        (около 1 из 5). Внимание: ESS меньше 10, оценка опирается на слишком малое число эффективных наблюдений
        независимо от равномерности весов (вывод о надежности сделан только по доле ESS).

        Порог задается пользователем:

        >>> diagnose_weights([100.0, 1.0, 1.0, 1.0, 1.0], threshold=0.2).reliable
        True
    """
    porog = proverit_porog(threshold)
    vesa_dlya_diagnoza = proverit_vesa(weights)
    chislo_nablyudenii = vesa_dlya_diagnoza.size
    znachenie_ess = _ess_proverennyh_vesov(vesa_dlya_diagnoza)
    dolya_ess = znachenie_ess / chislo_nablyudenii
    nadezhno = dolya_ess >= porog
    effekt_plana = chislo_nablyudenii / znachenie_ess
    opisanie_pokazatelei = f"ESS = {znachenie_ess:.2f}, число наблюдений {chislo_nablyudenii}, " \
        f"доля ESS {dolya_ess:.1%}"
    opisanie_tochnosti = f"Эффект плана Киша n/ESS = {effekt_plana:.2f}: стандартная ошибка взвешенного среднего " \
        f"примерно в {math.sqrt(effekt_plana):.2f} раза больше, чем при равных весах"
    if nadezhno:
        zaklyuchenie = f"Веса надежны: {opisanie_pokazatelei}, это не ниже порога {porog:.1%}. {opisanie_tochnosti}."
    else:
        zaklyuchenie = f"Веса ненадежны: {opisanie_pokazatelei}, это ниже порога {porog:.1%}. " \
            f"{opisanie_tochnosti}, а порог допускает не более {math.sqrt(1 / porog):.2f} раза. " \
            f"Оценка фактически опирается лишь на малую часть выборки " \
            f"(около {znachenie_ess:.0f} из {chislo_nablyudenii})."
    vse_vesa_odinakovy = vesa_dlya_diagnoza.min() == vesa_dlya_diagnoza.max()
    if chislo_nablyudenii >= MINIMALNOE_CHISLO_DLYA_SRAVNENIYA and vse_vesa_odinakovy:
        zaklyuchenie += PREDUPREZHDENIE_ODINAKOVYE_VESA
    if znachenie_ess < MINIMALNYI_ESS:
        zaklyuchenie += PREDUPREZHDENIE_MALYI_ESS
    return WeightDiagnosis(ess=znachenie_ess, ess_fraction=dolya_ess, reliable=nadezhno, message=zaklyuchenie)


def sobrat_podrobnosti(vesa_dlya_svodki: npt.NDArray[np.float64]) -> dict[str, float]:
    """Вычисляет подробную сводку по весам для флага --podrobno.

    Сводка показывает, откуда берется низкая доля ESS. Если максимальная доля одного веса велика или половину
    суммарного веса несут единицы наблюдений, результат держится на немногих доминирующих наблюдениях. Если
    велико число нулевых весов, значительная часть выборки отброшена взвешиванием.

    Число наблюдений, несущих заданную долю суммарного веса, вычисляется так: веса сортируются по убыванию,
    накапливаются, и берется наименьшее число первых весов, сумма которых достигает нужной доли (с допуском
    DOPUSK_SRAVNENIYA_DOLEI на ошибку округления).

    Args:
        vesa_dlya_svodki: Проверенный одномерный массив весов с положительной суммой.

    Returns:
        Словарь с шестью ключами: KLYUCH_CHISLO_NABLYUDENII (общее число весов), KLYUCH_SUMMA_VESOV (сумма весов),
        KLYUCH_MAKSIMALNAYA_DOLYA (доля наибольшего веса), KLYUCH_CHISLO_NULEVYH (число нулевых весов),
        KLYUCH_NESUT_POLOVINU и KLYUCH_NESUT_POCHTI_VSE (сколько наблюдений несут 50% и 90% суммарного веса).
        Числа наблюдений хранятся как целые числа, доли и сумма как вещественные.

    Examples:
        >>> svodka = sobrat_podrobnosti(np.array([3.0, 1.0, 0.0]))
        >>> svodka[KLYUCH_NESUT_POLOVINU], svodka[KLYUCH_NESUT_POCHTI_VSE]
        (1, 2)
    """
    obshchaya_summa = float(vesa_dlya_svodki.sum())
    po_ubyvaniyu = np.sort(vesa_dlya_svodki)[::-1]
    nakoplennye_doli: npt.NDArray[np.float64] = np.cumsum(po_ubyvaniyu) / obshchaya_summa
    nesut_polovinu = int(np.searchsorted(nakoplennye_doli, DOLYA_POLOVINY_VESA - DOPUSK_SRAVNENIYA_DOLEI)) + 1
    nesut_pochti_vse = int(np.searchsorted(nakoplennye_doli, DOLYA_POCHTI_VSEGO_VESA - DOPUSK_SRAVNENIYA_DOLEI)) + 1
    return {
        KLYUCH_CHISLO_NABLYUDENII: int(vesa_dlya_svodki.size),
        KLYUCH_SUMMA_VESOV: obshchaya_summa,
        KLYUCH_MAKSIMALNAYA_DOLYA: float(vesa_dlya_svodki.max()) / obshchaya_summa,
        KLYUCH_CHISLO_NULEVYH: int(np.count_nonzero(vesa_dlya_svodki == 0)),
        KLYUCH_NESUT_POLOVINU: nesut_polovinu,
        KLYUCH_NESUT_POCHTI_VSE: nesut_pochti_vse,
    }


def oformit_podrobnosti(svodka: dict[str, float]) -> str:
    """Превращает подробную сводку в текст для печати.

    Args:
        svodka: Словарь, вычисленный функцией sobrat_podrobnosti.

    Returns:
        Шесть строк вида "название: значение", соединенных переводом строки. Числа наблюдений печатаются как
        целые числа, сумма весов в кратком формате, доля наибольшего веса в процентах.

    Examples:
        >>> svodka_primera = sobrat_podrobnosti(np.array([3.0, 1.0, 0.0]))
        >>> tekst_primera = oformit_podrobnosti(svodka_primera)
        >>> print(tekst_primera)
        Число наблюдений: 3
        Сумма весов: 4
        Максимальная доля одного веса: 75.0%
        Нулевых весов: 1
        Наблюдений, несущих 50% суммарного веса: 1 из 3
        Наблюдений, несущих 90% суммарного веса: 2 из 3
    """
    vsego = int(svodka[KLYUCH_CHISLO_NABLYUDENII])
    stroki_svodki = (
        f"Число наблюдений: {vsego}",
        f"Сумма весов: {svodka[KLYUCH_SUMMA_VESOV]:g}",
        f"Максимальная доля одного веса: {svodka[KLYUCH_MAKSIMALNAYA_DOLYA]:.1%}",
        f"Нулевых весов: {int(svodka[KLYUCH_CHISLO_NULEVYH])}",
        f"Наблюдений, несущих 50% суммарного веса: {int(svodka[KLYUCH_NESUT_POLOVINU])} из {vsego}",
        f"Наблюдений, несущих 90% суммарного веса: {int(svodka[KLYUCH_NESUT_POCHTI_VSE])} из {vsego}",
    )
    return KONETS_STROKI.join(stroki_svodki)


if __name__ == "__main__":
    pass
