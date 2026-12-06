"""Проверка входных данных пакета essdiag: весов наблюдений и порога доли ESS.

Модуль собирает в одном месте все проверки, которые выполняются до расчета эффективного размера выборки.
Расчетные функции модуля essdiag.core сами ничего не проверяют: они получают уже проверенный массив весов
и проверенный порог из функций этого модуля. Благодаря этому любая ошибка во входных данных обнаруживается
один раз, в одном месте, и сопровождается понятным сообщением с указанием места первого некорректного значения.

Связи с другими модулями:
    essdiag.core вызывает proverit_vesa и proverit_porog перед каждым расчетом.
    essdiag.__main__ вызывает razobrat_chislo при чтении CSV-файла и proverit_porog при разборе --threshold,
    а свойство OshibkaVesov.pozitsiya использует, чтобы назвать номер строки файла с плохим весом.

Правила приведения типов:
    Целые и вещественные числа (Python и numpy) принимаются как есть.
    Строки принимаются, если это запись числа: пробелы по краям отбрасываются, единственная десятичная
    запятая заменяется точкой (" 0,5 " читается как 0.5). Пустая строка и строка, не являющаяся числом,
    считаются ошибкой.
    Логические значения True и False отклоняются всегда, хотя Python и numpy умеют превращать их в 1 и 0.
    Логический массив, переданный вместо весов, почти всегда означает ошибку (например, вместо столбца весов
    передан столбец признака "попал в выборку"), а молчаливое превращение в веса 1 и 0 дало бы правдоподобный,
    но бессмысленный результат.
    Комплексные числа, байтовые строки, даты, None и прочие объекты отклоняются.

Иерархия исключений построена через наследование от встроенного ValueError, поэтому код, который по заданию
ожидает именно ValueError, перехватывает все ошибки пакета без изменений:

    ValueError
    └── OshibkaVhodnyhDannyh
        ├── OshibkaVesov
        └── OshibkaPoroga

Классы:
    OshibkaVhodnyhDannyh: общее исключение для любых некорректных входных данных пакета.
    OshibkaVesov: некорректный массив весов, хранит индекс первого плохого значения.
    OshibkaPoroga: некорректный порог доли эффективного размера выборки.

Функции:
    razobrat_chislo: преобразует строку в число с дополнительными проверками.
    proverit_vesa: приводит веса к одномерному массиву numpy и проверяет их.
    proverit_porog: приводит порог к числу и проверяет, что он лежит в отрезке [0, 1].

Пример использования:
    >>> proverit_vesa([1, "2,5", 0])
    array([1. , 2.5, 0. ])
    >>> proverit_porog("0,5")
    0.5
"""

import math
from numbers import Real
from typing import Final

import numpy as np
import numpy.typing as npt

MINIMALNYI_POROG: Final[float] = 0.0
"""Нижняя граница допустимого порога доли ESS (включительно)."""

MAKSIMALNYI_POROG: Final[float] = 1.0
"""Верхняя граница допустимого порога доли ESS (включительно)."""

TREBUEMAYA_RAZMERNOST: Final[int] = 1
"""Число измерений массива весов: веса описывают одну выборку, поэтому один вес приходится на одно наблюдение."""

DESYATICHNAYA_ZAPYATAYA: Final[str] = ","
"""Десятичный разделитель, принятый в русской записи чисел."""

DESYATICHNAYA_TOCHKA: Final[str] = "."
"""Десятичный разделитель, который понимает встроенная функция float."""

CHISLOVYE_VIDY_NUMPY: Final[frozenset[str]] = frozenset({"i", "u", "f"})
"""Виды типов numpy (dtype.kind), которые сразу приводятся к float64: i целые со знаком, u без знака, f вещественные."""

POELEMENTNYE_VIDY_NUMPY: Final[frozenset[str]] = frozenset({"U", "O"})
"""Виды типов numpy, которые разбираются поэлементно: U массив строк, O массив произвольных объектов."""

LOGICHESKII_VID_NUMPY: Final[str] = "b"
"""Вид типа numpy (dtype.kind) для логических значений True и False."""

KLYUCH_CHISLO_OTMECHENNYH: Final[str] = "chislo_otmechennyh"
"""Ключ словаря poisk_otmechennyh: сколько элементов отмечено в маске."""

KLYUCH_PERVYI_INDEKS: Final[str] = "pervyi_indeks"
"""Ключ словаря poisk_otmechennyh: индекс (с нуля) первого отмеченного элемента."""

SOOBSHCHENIE_PUSTAYA_STROKA: Final[str] = "пустая строка не является записью числа"
"""Текст ошибки razobrat_chislo для строки, в которой нет ничего, кроме пробелов."""

SOOBSHCHENIE_PUSTOI_MASSIV: Final[str] = "массив весов пуст, диагностировать нечего"
"""Текст ошибки proverit_vesa для пустого массива весов."""

SOOBSHCHENIE_LOGICHESKII_MASSIV: Final[str] = "веса не могут быть логическими значениями True и False, передайте числа"
"""Текст ошибки proverit_vesa для массива, целиком состоящего из логических значений."""

SOOBSHCHENIE_NULEVAYA_SUMMA: Final[str] = "сумма весов равна нулю, хотя бы один вес должен быть больше нуля"
"""Текст ошибки proverit_vesa для массива, в котором все веса нулевые."""


class OshibkaVhodnyhDannyh(ValueError):
    """Общее исключение для некорректных входных данных пакета essdiag.

    Наследуется от ValueError, поэтому перехват ValueError перехватывает и это исключение, и всех его
    наследников. Отдельный базовый класс позволяет при необходимости отличить ошибки пакета essdiag
    от любых других ValueError в программе пользователя.

    Examples:
        >>> issubclass(OshibkaVhodnyhDannyh, ValueError)
        True
    """


class OshibkaVesov(OshibkaVhodnyhDannyh):
    """Исключение для некорректного массива весов.

    Возбуждается функцией proverit_vesa, а через нее и всеми публичными функциями пакета. Если ошибка связана
    с конкретным значением (отрицательный вес, NaN, строка, не являющаяся числом), исключение хранит индекс
    первого такого значения в приватном атрибуте _pozitsiya, который доступен только для чтения через свойство
    pozitsiya. Интерфейс командной строки использует его, чтобы назвать номер строки CSV-файла.

    Attributes:
        _pozitsiya: Индекс (с нуля) первого некорректного значения или None, если ошибка относится ко всему
            массиву. Снаружи читается через свойство pozitsiya.

    Examples:
        >>> oshibka = OshibkaVesov("вес отрицательный", pozitsiya=2)
        >>> oshibka.pozitsiya
        2
        >>> str(oshibka)
        'вес отрицательный'
        >>> issubclass(OshibkaVesov, ValueError)
        True
    """

    def __init__(self, soobshchenie: str, pozitsiya: int | None = None) -> None:
        """Сохраняет текст ошибки и индекс первого некорректного значения.

        Args:
            soobshchenie: Текст сообщения об ошибке, который вернет str(исключение).
            pozitsiya: Индекс (с нуля) первого некорректного значения в массиве весов или None,
                если ошибка относится ко всему массиву (например, он пустой или не одномерный).

        Examples:
            >>> OshibkaVesov("массив весов пуст").pozitsiya is None
            True
        """
        super().__init__(soobshchenie)
        self._pozitsiya: int | None = pozitsiya

    @property
    def pozitsiya(self) -> int | None:
        """Индекс первого некорректного значения, доступный только для чтения.

        Returns:
            Индекс (с нуля) первого некорректного значения в массиве весов или None,
            если ошибка относится ко всему массиву.

        Examples:
            >>> OshibkaVesov("значение NaN", pozitsiya=0).pozitsiya
            0
        """
        return self._pozitsiya


class OshibkaPoroga(OshibkaVhodnyhDannyh):
    """Исключение для некорректного порога доли ESS.

    Возбуждается функцией proverit_porog, если порог является логическим значением, не является числом
    или записью числа, равен NaN или лежит вне отрезка [0, 1].

    Examples:
        >>> issubclass(OshibkaPoroga, ValueError)
        True
    """


def razobrat_chislo(tekst: str) -> float:
    """Преобразует строку в число с дополнительными проверками.

    Перед вызовом float строка очищается от пробельных символов по краям, а единственная десятичная запятая
    заменяется точкой, если точки в строке нет. Так корректно читаются записи вида "0,5" и " 12 ". Строка,
    в которой есть и запятая, и точка (например, "1,000.5"), не исправляется и считается ошибкой: угадывать,
    какой из знаков является разделителем разрядов, было бы опасно.

    Args:
        tekst: Строковая запись числа, например "0,5", " 12 " или "1e-3".

    Returns:
        Число типа float. Записи "nan" и "inf" тоже являются числами для float; такие значения отклоняются
        позже, при проверке весов или порога.

    Raises:
        ValueError: Если строка пустая или не является записью числа. Текст сообщения на русском языке
            и содержит исходную строку.

    Examples:
        >>> razobrat_chislo(" 0,5 ")
        0.5
        >>> razobrat_chislo("1e-3")
        0.001
        >>> razobrat_chislo("пять")
        Traceback (most recent call last):
            ...
        ValueError: значение 'пять' не является записью числа
    """
    ochishchennyi_tekst = tekst.strip()
    if not ochishchennyi_tekst:
        raise ValueError(SOOBSHCHENIE_PUSTAYA_STROKA)
    odna_zapyataya_bez_tochki = ochishchennyi_tekst.count(DESYATICHNAYA_ZAPYATAYA) == 1 \
        and DESYATICHNAYA_TOCHKA not in ochishchennyi_tekst
    tekst_s_tochkoi = ochishchennyi_tekst
    if odna_zapyataya_bez_tochki:
        tekst_s_tochkoi = ochishchennyi_tekst.replace(DESYATICHNAYA_ZAPYATAYA, DESYATICHNAYA_TOCHKA)
    try:
        return float(tekst_s_tochkoi)
    except ValueError:
        raise ValueError(f"значение {tekst!r} не является записью числа") from None


def _privesti_element(element: object, indeks_elementa: int) -> float:
    """Приводит один элемент массива весов к числу.

    Внутренняя функция для поэлементного разбора массивов строк и смешанных списков. Логические значения
    отклоняются раньше проверки на число, так как bool в Python является подклассом int и иначе прошел бы как
    вес 0 или 1. Обычные int и float проверяются раньше абстрактного класса numbers.Real: проверка конкретных
    типов в несколько раз быстрее, а списки из миллионов чисел встречаются на практике.

    Args:
        element: Элемент массива весов любого типа.
        indeks_elementa: Индекс элемента (с нуля), нужен для сообщения об ошибке и свойства pozitsiya.

    Returns:
        Значение элемента как число типа float.

    Raises:
        OshibkaVesov: Если элемент логический, является строкой, не являющейся записью числа,
            или имеет нечисловой тип (например, None или список).

    Examples:
        >>> _privesti_element("2,5", 0)
        2.5
        >>> _privesti_element(None, 4)
        Traceback (most recent call last):
            ...
        essdiag.validation.OshibkaVesov: значение None типа NoneType не является числом, индекс 4
    """
    if isinstance(element, bool | np.bool_):
        raise OshibkaVesov(f"логическое значение {element!r} не может быть весом, индекс {indeks_elementa}",
                           indeks_elementa)
    if isinstance(element, int | float):
        return float(element)
    if isinstance(element, str):
        try:
            return razobrat_chislo(element)
        except ValueError as oshibka_stroki:
            raise OshibkaVesov(f"{oshibka_stroki}, индекс {indeks_elementa}", indeks_elementa) from oshibka_stroki
    if isinstance(element, Real):
        return float(element)
    raise OshibkaVesov(f"значение {element!r} типа {type(element).__name__} не является числом, "
                       f"индекс {indeks_elementa}", indeks_elementa)


def poisk_otmechennyh(maska: npt.NDArray[np.bool_]) -> dict[str, int]:
    """Считает отмеченные элементы логической маски и находит первый из них.

    Функция не обращается к элементам по индексу: число отмеченных элементов считает np.count_nonzero,
    а индекс первого отмеченного находит np.argmax, который для логического массива возвращает позицию
    первого значения True. Поэтому функция безопасна и для маски без отмеченных элементов.

    Args:
        maska: Логический массив, в котором True отмечает некорректные значения.

    Returns:
        Словарь с двумя ключами: KLYUCH_CHISLO_OTMECHENNYH хранит число значений True, KLYUCH_PERVYI_INDEKS
        хранит индекс (с нуля) первого из них. Если отмеченных элементов нет, число равно 0, а индекс 0.

    Examples:
        >>> poisk_otmechennyh(np.array([False, True, False, True]))
        {'chislo_otmechennyh': 2, 'pervyi_indeks': 1}
    """
    return {
        KLYUCH_CHISLO_OTMECHENNYH: int(np.count_nonzero(maska)),
        KLYUCH_PERVYI_INDEKS: int(np.argmax(maska)),
    }


def proverit_vesa(vesa: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Приводит веса к одномерному массиву numpy и проверяет их.

    Функция принимает список, кортеж, range, массив numpy, столбец pandas и любые другие объекты, которые numpy
    умеет превратить в массив, приводит значения к типу float64 по правилам, описанным в документации модуля,
    и последовательно выполняет проверки. Порядок проверок выбран так, чтобы сообщение об ошибке описывало
    самую первую и самую грубую проблему: сначала форма массива, затем типы значений, затем сами значения,
    затем сумма.

    Нулевые веса допустимы: наблюдение с нулевым весом просто не участвует во взвешенной оценке, но
    по-прежнему учитывается в общем числе наблюдений. Недопустимо только, чтобы нулевыми были все веса сразу,
    так как тогда формула эффективного размера выборки содержит деление на ноль.

    Объекты, умеющие сами отдавать массив numpy (массивы numpy, столбцы pandas), преобразуются напрямую,
    без перебора элементов, поэтому миллионы весов проверяются за доли секунды. Обычные списки и кортежи
    сначала разбираются как массив объектов, чтобы логические значения среди чисел не превратились молча
    в 1 и 0.

    Args:
        vesa: Веса наблюдений. Ожидается одномерная последовательность конечных неотрицательных чисел
            (или строковых записей чисел), хотя бы одно из которых больше нуля.

    Returns:
        Новый одномерный массив типа float64 с теми же значениями. Исходный объект пользователя не изменяется.

    Raises:
        OshibkaVesov: Если выполняется хотя бы одно из условий (в скобках указано, заполняется ли свойство
            pozitsiya): массив не одномерный (нет); массив пустой (нет); массив логических значений (нет)
            или логическое значение среди прочих (да); строка, не являющаяся записью числа, или значение
            нечислового типа (да); массив комплексных чисел, байтовых строк, дат (нет); среди весов есть
            NaN или бесконечность (да); среди весов есть отрицательные значения (да); сумма весов равна нулю,
            то есть все веса нулевые (нет).

    Examples:
        >>> proverit_vesa([1, "2", " 3,5 "])
        array([1. , 2. , 3.5])
        >>> proverit_vesa([1.0, 2.0, -3.0, -4.0])
        Traceback (most recent call last):
            ...
        essdiag.validation.OshibkaVesov: веса не могут быть отрицательными, найдено отрицательных значений: 2, \
первое с индексом 2
        >>> proverit_vesa([1, True])
        Traceback (most recent call last):
            ...
        essdiag.validation.OshibkaVesov: логическое значение True не может быть весом, индекс 1
    """
    iskhodnyi_massiv = np.asarray(vesa) if hasattr(vesa, "__array__") else np.asarray(vesa, dtype=object)
    if iskhodnyi_massiv.ndim != TREBUEMAYA_RAZMERNOST:
        raise OshibkaVesov(f"веса должны быть одномерной последовательностью, "
                           f"получен объект размерности {iskhodnyi_massiv.ndim}")
    if iskhodnyi_massiv.size == 0:
        raise OshibkaVesov(SOOBSHCHENIE_PUSTOI_MASSIV)
    vid_massiva = iskhodnyi_massiv.dtype.kind
    if vid_massiva == LOGICHESKII_VID_NUMPY:
        raise OshibkaVesov(SOOBSHCHENIE_LOGICHESKII_MASSIV)
    if vid_massiva in CHISLOVYE_VIDY_NUMPY:
        massiv_vesov = iskhodnyi_massiv.astype(np.float64)
    elif vid_massiva in POELEMENTNYE_VIDY_NUMPY:
        privedennye_znacheniya = [
            _privesti_element(syroe_znachenie, indeks_znacheniya)
            for indeks_znacheniya, syroe_znachenie in enumerate(iskhodnyi_massiv.tolist())
        ]
        massiv_vesov = np.array(privedennye_znacheniya, dtype=np.float64)
    else:
        raise OshibkaVesov(f"веса должны быть вещественными числами, получен массив типа {iskhodnyi_massiv.dtype}")
    nekonechnye = ~np.isfinite(massiv_vesov)
    if np.any(nekonechnye):
        svodka_nekonechnyh = poisk_otmechennyh(nekonechnye)
        raise OshibkaVesov(f"веса должны быть конечными числами, найдено значений NaN или бесконечность: "
                           f"{svodka_nekonechnyh[KLYUCH_CHISLO_OTMECHENNYH]}, "
                           f"первое с индексом {svodka_nekonechnyh[KLYUCH_PERVYI_INDEKS]}",
                           svodka_nekonechnyh[KLYUCH_PERVYI_INDEKS])
    otritsatelnye = massiv_vesov < 0
    if np.any(otritsatelnye):
        svodka_otritsatelnyh = poisk_otmechennyh(otritsatelnye)
        raise OshibkaVesov(f"веса не могут быть отрицательными, найдено отрицательных значений: "
                           f"{svodka_otritsatelnyh[KLYUCH_CHISLO_OTMECHENNYH]}, "
                           f"первое с индексом {svodka_otritsatelnyh[KLYUCH_PERVYI_INDEKS]}",
                           svodka_otritsatelnyh[KLYUCH_PERVYI_INDEKS])
    if not np.any(massiv_vesov > 0):
        raise OshibkaVesov(SOOBSHCHENIE_NULEVAYA_SUMMA)
    return massiv_vesov


def proverit_porog(porog: float | str) -> float:
    """Приводит порог к числу и проверяет, что он лежит в отрезке [0, 1].

    Порог задает минимальную долю эффективного размера выборки от общего числа наблюдений, при которой веса
    считаются надежными. Доля ESS по построению лежит в отрезке (0, 1], поэтому порог вне отрезка [0, 1]
    не имеет смысла и считается ошибкой пользователя.

    Граничные значения допустимы. Порог 0 означает, что любые корректные веса признаются надежными.
    Порог 1 означает, что надежными признаются только веса, у которых ESS совпадает с числом наблюдений,
    то есть все веса одинаковы.

    Args:
        porog: Порог доли ESS: число или строковая запись числа по тем же правилам, что в razobrat_chislo
            (например, "0,5"). Логические значения не допускаются.

    Returns:
        Тот же порог, приведенный к float.

    Raises:
        OshibkaPoroga: Если порог является логическим значением, не является числом или записью числа,
            равен NaN или лежит вне отрезка [0, 1].

    Examples:
        >>> proverit_porog(1)
        1.0
        >>> proverit_porog("0,7")
        0.7
        >>> proverit_porog(1.5)
        Traceback (most recent call last):
            ...
        essdiag.validation.OshibkaPoroga: порог должен лежать в отрезке [0.0, 1.0], получено: 1.5
    """
    if isinstance(porog, bool | np.bool_):
        raise OshibkaPoroga(f"порог не может быть логическим значением, получено: {porog}")
    try:
        chislovoi_porog = razobrat_chislo(porog) if isinstance(porog, str) else float(porog)
    except (TypeError, ValueError) as oshibka_privedeniya:
        raise OshibkaPoroga(f"порог должен быть числом, получено: {porog!r}") from oshibka_privedeniya
    if math.isnan(chislovoi_porog) or not MINIMALNYI_POROG <= chislovoi_porog <= MAKSIMALNYI_POROG:
        raise OshibkaPoroga(f"порог должен лежать в отрезке [{MINIMALNYI_POROG}, {MAKSIMALNYI_POROG}], "
                            f"получено: {chislovoi_porog}")
    return chislovoi_porog
