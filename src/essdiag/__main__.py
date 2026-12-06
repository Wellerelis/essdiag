#!/usr/bin/env python3
"""Интерфейс командной строки пакета essdiag: проверка весов из CSV-файла без написания кода.

Модуль читает CSV-файл с одним столбцом весов, проводит диагностику вырождения весов функцией
essdiag.core.diagnose_weights, печатает заключение и завершает работу с кодом, который можно проверить
в сценариях оболочки.

Связи с другими модулями:
    essdiag.core: функция diagnose_weights и порог по умолчанию POROG_PO_UMOLCHANIYU.
    essdiag.validation: razobrat_chislo читает числа из ячеек файла, proverit_porog проверяет --threshold,
    а свойство OshibkaVesov.pozitsiya превращается в номер строки файла с плохим весом.

Пример запуска:
    essdiag weights.csv --threshold 0.5
    python -m essdiag weights.csv --threshold 0.5 --podrobno
    essdiag excel_ru.csv --desyatichnaya-zapyataya --json

Формат входного файла:
    Один столбец чисел, по одному весу в строке.
    Первая непустая строка может быть заголовком (например, weight): если она не является числом,
    она пропускается. Нечисловые строки ниже нее считаются ошибкой с указанием номера строки.
    Пустые строки и пустые ячейки в конце строки (висячий разделитель, например "1.0,") пропускаются.
    Значения в кавычках и пробелы по краям допускаются.
    Кодировка UTF-8, допускается метка BOM, которую добавляет Excel.
    Файлы из Excel с русскими настройками (десятичная запятая 0,5 и разделитель ;) читаются с флагом
    --desyatichnaya-zapyataya.

Формат вывода:
    По умолчанию печатается текстовый отчет. С флагом --json печатается один JSON-объект с полями ess,
    ess_fraction, reliable и message (и podrobnosti вместе с флагом --podrobno) без каких-либо других строк,
    чтобы вывод можно было разобрать программно. Сообщения об ошибках ввода в обоих режимах печатаются
    в поток ошибок.

Коды возврата:
    0: веса надежны, доля ESS не ниже порога.
    1: веса ненадежны, доля ESS ниже порога.
    2: ошибка ввода (файл не найден или не читается, неверный формат файла, некорректные веса или порог).
    Это стандартный код ошибки модуля argparse.

Классы:
    VesaIzFaila: веса из CSV-файла вместе с номерами строк, где они записаны.

Функции:
    razobrat_porog: преобразует текст аргумента --threshold в проверенный порог.
    prochitat_vesa: читает веса из CSV-файла с одним столбцом.
    sobrat_podrobnosti: вычисляет подробную сводку по весам.
    oformit_podrobnosti: превращает подробную сводку в текст для печати.
    sozdat_parser: создает анализатор аргументов командной строки.
    diagnostika_iz_komandnoi_stroki: точка входа консольной команды essdiag.
"""

import argparse
import csv
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from essdiag import __version__
from essdiag.core import POROG_PO_UMOLCHANIYU, diagnose_weights
from essdiag.validation import OshibkaPoroga, OshibkaVesov, OshibkaVhodnyhDannyh, proverit_porog, razobrat_chislo

IMYA_PROGRAMMY: Final[str] = "essdiag"
"""Имя программы в справке и сообщениях об ошибках, чтобы при запуске через python -m не появлялось имя __main__.py."""

KOD_NADEZHNO: Final[int] = 0
"""Код возврата, если веса надежны."""

KOD_NENADEZHNO: Final[int] = 1
"""Код возврата, если веса ненадежны."""

KODIROVKA_FAILOV: Final[str] = "utf-8-sig"
"""Кодировка входного файла.

Вариант utf-8-sig читает обычный UTF-8 и дополнительно отбрасывает метку BOM в начале файла, которую добавляет
Excel при сохранении CSV. Без этого первая строка файла не распознавалась бы как число.
"""

REZHIM_CHTENIYA: Final[str] = "r"
"""Режим открытия входного файла: только чтение текста."""

PUSTOI_PEREVOD_STROKI_CSV: Final[str] = ""
"""Значение параметра newline при открытии CSV-файла.

Документация модуля csv требует открывать файл с newline="", чтобы переводы строк внутри значений в кавычках
и окончания строк Windows обрабатывал сам модуль csv.
"""

RAZDELITEL_PO_UMOLCHANIYU: Final[str] = ","
"""Разделитель столбцов CSV по умолчанию."""

RAZDELITEL_RUSSKOGO_EXCEL: Final[str] = ";"
"""Разделитель столбцов CSV в Excel с русскими настройками, где запятая занята под десятичный разделитель."""

ZNAK_MINUS: Final[str] = "-"
"""Знак минуса, допустимый в начале целой части числа."""

KONETS_STROKI: Final[str] = "\n"
"""Символ перевода строки для сборки многострочного текста."""

OZHIDAEMOE_CHISLO_STOLBTSOV: Final[int] = 1
"""Число столбцов, которое должно быть в каждой строке входного файла."""

CHISLO_YACHEEK_CHISLA_S_ZAPYATOI: Final[int] = 2
"""Число ячеек, на которое запятая разбивает число вида 0,5."""

DOLYA_POLOVINY_VESA: Final[float] = 0.5
"""Доля суммарного веса для первого показателя сводки о доминирующих наблюдениях."""

DOLYA_POCHTI_VSEGO_VESA: Final[float] = 0.9
"""Доля суммарного веса для второго показателя сводки о доминирующих наблюдениях."""

DOPUSK_SRAVNENIYA_DOLEI: Final[float] = 1e-9
"""Допуск при сравнении накопленной доли веса с целевой долей.

Сумма вещественных чисел накапливает ошибку округления: например, девять весов 0.1 из десяти дают накопленную
долю 0.8999999999999999, а не ровно 0.9. Без допуска сводка ошибочно сообщила бы, что 90% суммарного веса несут
10 наблюдений, а не 9.
"""

KLYUCH_CHISLO_NABLYUDENII: Final[str] = "chislo_nablyudenii"
"""Ключ сводки: общее число весов, включая нулевые."""

KLYUCH_SUMMA_VESOV: Final[str] = "summa_vesov"
"""Ключ сводки: сумма всех весов."""

KLYUCH_MAKSIMALNAYA_DOLYA: Final[str] = "maksimalnaya_dolya_vesa"
"""Ключ сводки: доля наибольшего веса в сумме весов, от 0 до 1."""

KLYUCH_CHISLO_NULEVYH: Final[str] = "chislo_nulevyh_vesov"
"""Ключ сводки: число нулевых весов."""

KLYUCH_NESUT_POLOVINU: Final[str] = "nesut_50_protsentov_vesa"
"""Ключ сводки: наименьшее число наблюдений, несущих 50% суммарного веса."""

KLYUCH_NESUT_POCHTI_VSE: Final[str] = "nesut_90_protsentov_vesa"
"""Ключ сводки: наименьшее число наблюдений, несущих 90% суммарного веса."""

KLYUCH_PODROBNOSTI_JSON: Final[str] = "podrobnosti"
"""Ключ JSON-вывода, под которым лежит сводка при флаге --podrobno."""

OTSTUP_JSON: Final[int] = 2
"""Число пробелов в отступе JSON-вывода."""

OPISANIE_PROGRAMMY: Final[str] = "Диагностика вырождения весов в статистических оценках: " \
    "эффективный размер выборки (ESS) для весов наблюдений из CSV-файла с одним столбцом."
"""Описание программы в начале справки --help."""

EPILOG_SPRAVKI: Final[str] = "Коды возврата: 0, если веса надежны, 1, если ненадежны, 2 при ошибке ввода. " \
    "Веса взвешивают выборку, а essdiag взвешивает веса, кто взвесит essdiag, науке пока неизвестно."
"""Эпилог справки --help: коды возврата и немного юмора."""

STROKA_HODA_RABOTY: Final[str] = "Взвешиваю веса на весах, гири откалиброваны по Кишу..."
"""Строка, которую программа печатает перед расчетом."""

ITOG_NADEZHNO: Final[str] = "Можно взвешивать спокойно, выборка не похудела."
"""Финальная строка вывода, если веса надежны."""

ITOG_NENADEZHNO: Final[str] = "Выборка худеет на глазах, без пересмотра весов дальше нельзя."
"""Финальная строка вывода, если веса ненадежны."""

PODSKAZKA_RUSSKII_EXCEL: Final[str] = ", похоже на десятичную запятую: для файлов Excel с русскими настройками " \
    "добавьте флаг --desyatichnaya-zapyataya"
"""Подсказка к ошибке формата, если строка файла похожа на строку из русского Excel."""


@dataclass(frozen=True)
class VesaIzFaila:
    """Веса из CSV-файла вместе с номерами строк, где они записаны.

    Номера строк нужны, чтобы ошибку в конкретном весе (например, отрицательное значение с индексом 3) можно
    было показать пользователю как номер строки файла, а не как индекс массива.

    Attributes:
        vesa: Веса в порядке следования в файле.
        nomera_strok: Номер строки файла (с единицы) для каждого веса, той же длины, что и vesa.

    Examples:
        >>> VesaIzFaila(vesa=[1.0, 2.0], nomera_strok=[2, 3]).nomera_strok
        [2, 3]
    """

    vesa: list[float]
    """Веса в порядке следования в файле."""

    nomera_strok: list[int]
    """Номер строки файла (с единицы) для каждого веса."""


def razobrat_porog(tekst_poroga: str) -> float:
    """Преобразует текст аргумента --threshold в проверенный порог.

    Функция передается в параметр type аргумента argparse. Проверку выполняет essdiag.validation.proverit_porog
    (она же принимает запись с десятичной запятой, например 0,7), а эта функция лишь превращает ее исключение
    в argparse.ArgumentTypeError, чтобы argparse показал понятное сообщение и завершил программу с кодом 2.

    Args:
        tekst_poroga: Значение аргумента в том виде, в каком его ввел пользователь.

    Returns:
        Порог из отрезка [0, 1].

    Raises:
        argparse.ArgumentTypeError: Если текст не является числом или число вне отрезка [0, 1].

    Examples:
        >>> razobrat_porog("0,7")
        0.7
    """
    try:
        return proverit_porog(tekst_poroga)
    except OshibkaPoroga as oshibka_poroga:
        raise argparse.ArgumentTypeError(f"{oshibka_poroga}, доля не может быть больше целого и меньше ничего, "
                                         "даже если очень хочется") from oshibka_poroga


def _pokhozhe_na_russkii_excel(yacheiki_stroki: list[str]) -> bool:
    """Проверяет, похожа ли строка файла на строку из русского Excel.

    Excel с русскими настройками пишет числа с десятичной запятой (0,5) и разделяет столбцы точкой с запятой
    (0,5;). Без флага --desyatichnaya-zapyataya такая строка разбивается запятой на две ячейки. Строка считается
    похожей на русский Excel, если в какой-либо ячейке есть точка с запятой или если ячеек две и обе состоят
    только из цифр. Тогда в сообщение об ошибке стоит добавить подсказку про флаг.

    Args:
        yacheiki_stroki: Ячейки одной строки файла без пробелов по краям.

    Returns:
        True, если строка похожа на строку из русского Excel, иначе False.

    Examples:
        >>> _pokhozhe_na_russkii_excel(["0", "5"])
        True
        >>> _pokhozhe_na_russkii_excel(["0", "9;"])
        True
        >>> _pokhozhe_na_russkii_excel(["1", "0.5"])
        False
    """
    if any(RAZDELITEL_RUSSKOGO_EXCEL in soderzhimoe_yacheiki for soderzhimoe_yacheiki in yacheiki_stroki):
        return True
    return len(yacheiki_stroki) == CHISLO_YACHEEK_CHISLA_S_ZAPYATOI \
        and all(chast_chisla.lstrip(ZNAK_MINUS).isdigit() for chast_chisla in yacheiki_stroki)


def prochitat_vesa(put_k_failu: str, razdelitel: str = RAZDELITEL_PO_UMOLCHANIYU) -> VesaIzFaila:
    """Читает веса из CSV-файла с одним столбцом.

    Файл открывается встроенной функцией open и разбирается модулем csv, поэтому значения в кавычках
    (например, "0.5") читаются корректно. Каждое значение преобразуется функцией
    essdiag.validation.razobrat_chislo, которая отбрасывает пробелы по краям и понимает десятичную запятую.
    Пустые строки и пустые ячейки в конце строки пропускаются. Первая непустая строка, которая не является
    числом, считается заголовком. Значения NaN и бесконечность читаются как числа, а отклоняются позже,
    при проверке весов, с указанием номера строки.

    Args:
        put_k_failu: Путь к CSV-файлу.
        razdelitel: Разделитель столбцов: "," по умолчанию или ";" для файлов Excel с русскими настройками.

    Returns:
        Объект VesaIzFaila с весами и номерами строк файла, где они записаны. Список весов может оказаться
        пустым, если в файле нет ни одного числа: такой случай отклоняется дальше, при проверке весов.

    Raises:
        OshibkaVesov: Если в какой-либо строке больше одного непустого столбца или если нечисловое значение
            встретилось не в первой непустой строке. Для строки вида 0,5 без нужного флага сообщение содержит
            подсказку про --desyatichnaya-zapyataya.
        FileNotFoundError: Если файла по указанному пути нет.
        IsADirectoryError: Если по указанному пути лежит папка, а не файл.
        OSError: Если файл не удалось открыть или прочитать по другой причине (например, нет прав).
        UnicodeDecodeError: Если файл не в кодировке UTF-8.
    """
    prochitannye_vesa: list[float] = []
    spisok_nomerov_strok: list[int] = []
    zagolovok_vozmozhen = True
    with open(put_k_failu, REZHIM_CHTENIYA, encoding=KODIROVKA_FAILOV, newline=PUSTOI_PEREVOD_STROKI_CSV) as potok:
        chitatel = csv.reader(potok, delimiter=razdelitel)
        for stroka in chitatel:
            vse_yacheiki = [syraya_yacheika.strip() for syraya_yacheika in stroka]
            dlina_bez_hvosta = max((nomer + 1 for nomer, tekst in enumerate(vse_yacheiki) if tekst), default=0)
            yacheiki = vse_yacheiki[:dlina_bez_hvosta]
            if not yacheiki:
                continue
            if len(yacheiki) != OZHIDAEMOE_CHISLO_STOLBTSOV:
                podskazka = PODSKAZKA_RUSSKII_EXCEL if _pokhozhe_na_russkii_excel(yacheiki) else ""
                raise OshibkaVesov(f"строка {chitatel.line_num}: ожидался один столбец, "
                                   f"найдено столбцов: {len(yacheiki)}{podskazka}")
            edinstvennaya_yacheika = yacheiki[0]
            try:
                prochitannye_vesa.append(razobrat_chislo(edinstvennaya_yacheika))
            except ValueError as oshibka_chisla:
                if not zagolovok_vozmozhen:
                    raise OshibkaVesov(f"строка {chitatel.line_num}: {oshibka_chisla}") from None
            else:
                spisok_nomerov_strok.append(chitatel.line_num)
            zagolovok_vozmozhen = False
    return VesaIzFaila(vesa=prochitannye_vesa, nomera_strok=spisok_nomerov_strok)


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


def sozdat_parser() -> argparse.ArgumentParser:
    """Создает анализатор аргументов командной строки программы essdiag.

    Аргумент input.csv и флаг --threshold заданы условием курсовой работы, остальные флаги добавлены сверх него
    и названы транслитом. Справка -h выводится на русском языке, поэтому стандартный флаг справки argparse
    отключен (add_help=False) и добавлен заново с русским описанием.

    Returns:
        Настроенный объект argparse.ArgumentParser с аргументами input.csv, --threshold,
        --desyatichnaya-zapyataya, --podrobno, --json, --version и -h.

    Examples:
        >>> sozdat_parser().parse_args(["weights.csv", "--threshold", "0,6"]).threshold
        0.6
    """
    analizator = argparse.ArgumentParser(prog=IMYA_PROGRAMMY, description=OPISANIE_PROGRAMMY, epilog=EPILOG_SPRAVKI,
                                     add_help=False)
    analizator.add_argument("-h", "--help", action="help", help="показать эту справку и выйти")
    analizator.add_argument("fail_vesov", metavar="input.csv",
                        help="CSV-файл с одним столбцом весов, заголовок необязателен")
    analizator.add_argument("--threshold", type=razobrat_porog, default=POROG_PO_UMOLCHANIYU,
                        help="порог доли ESS из отрезка [0, 1], по умолчанию %(default)s")
    analizator.add_argument("--desyatichnaya-zapyataya", action="store_true",
                        help="файл из Excel с русскими настройками: числа вида 0,5 и разделитель столбцов ;")
    analizator.add_argument("--podrobno", action="store_true",
                        help="дополнительно вывести сводку по весам и доминирующим наблюдениям")
    analizator.add_argument("--json", dest="v_formate_json", action="store_true",
                        help="вывести результат одним JSON-объектом для программной обработки")
    analizator.add_argument("--version", action="version", version=f"%(prog)s {__version__}",
                        help="показать версию программы и выйти")
    return analizator


def diagnostika_iz_komandnoi_stroki(argumenty_stroki: Sequence[str] | None = None) -> int:
    """Точка входа консольной команды essdiag.

    Разбирает аргументы, читает веса из файла, проводит диагностику и печатает результат: в текстовом режиме
    ESS, долю ESS, порог, при флаге --podrobno подробную сводку, затем заключение; в режиме --json один
    JSON-объект. Все ошибки ввода выводятся через argparse.ArgumentParser.error, который печатает сообщение
    в поток ошибок и завершает программу с кодом 2. Если ошибка относится к конкретному весу, сообщение
    называет номер строки файла.

    Функция нужна потому, что консольная команда, которую создает pip install, обязана вызывать функцию пакета
    (раздел [project.scripts] в pyproject.toml). Тот же вызов выполняет и python -m essdiag.

    Args:
        argumenty_stroki: Аргументы командной строки без имени программы. Если не переданы, берутся
            из командной строки запуска. Параметр позволяет вызывать функцию из тестов без запуска
            отдельного процесса.

    Returns:
        KOD_NADEZHNO (0), если веса надежны, KOD_NENADEZHNO (1), если ненадежны.

    Raises:
        SystemExit: С кодом 2 при любой ошибке ввода, с кодом 0 после вывода --help или --version.
    """
    parser = sozdat_parser()
    argumenty = parser.parse_args(argumenty_stroki)
    put_k_vesam: str = argumenty.fail_vesov
    porog: float = argumenty.threshold
    vybrannyi_razdelitel = RAZDELITEL_RUSSKOGO_EXCEL if argumenty.desyatichnaya_zapyataya else RAZDELITEL_PO_UMOLCHANIYU
    try:
        vesa_iz_faila = prochitat_vesa(put_k_vesam, vybrannyi_razdelitel)
    except (FileNotFoundError, IsADirectoryError):
        parser.error(f"файл не найден: {put_k_vesam}, взвешивать пустоту essdiag пока не научился")
    except OshibkaVesov as oshibka_formata:
        parser.error(f"{put_k_vesam}, {oshibka_formata}, а essdiag ест только аккуратные столбики")
    except UnicodeDecodeError:
        parser.error(f"файл {put_k_vesam} не в кодировке UTF-8, пересохраните его в UTF-8 (в Excel: CSV UTF-8), "
                     "кириллица в других кодировках essdiag не по зубам")
    except OSError as oshibka_chteniya:
        parser.error(f"не удалось прочитать {put_k_vesam}: {oshibka_chteniya}, файл явно что-то скрывает")
    massiv_vesov = np.array(vesa_iz_faila.vesa, dtype=np.float64)
    if not argumenty.v_formate_json:
        print(STROKA_HODA_RABOTY)
    try:
        diagnoz = diagnose_weights(massiv_vesov, porog)
    except OshibkaVhodnyhDannyh as oshibka_vesov:
        nomer_v_massive = oshibka_vesov.pozitsiya if isinstance(oshibka_vesov, OshibkaVesov) else None
        mesto_v_faile = ""
        if nomer_v_massive is not None and 0 <= nomer_v_massive < len(vesa_iz_faila.nomera_strok):
            mesto_v_faile = f" (строка {vesa_iz_faila.nomera_strok[nomer_v_massive]} файла {put_k_vesam})"
        parser.error(f"{oshibka_vesov}{mesto_v_faile}, с такими весами даже весы бессильны")
    podrobnosti = sobrat_podrobnosti(massiv_vesov) if argumenty.podrobno else None
    if argumenty.v_formate_json:
        rezultat: dict[str, object] = dict(asdict(diagnoz))
        if podrobnosti is not None:
            rezultat[KLYUCH_PODROBNOSTI_JSON] = podrobnosti
        tekst_json = json.dumps(rezultat, ensure_ascii=False, indent=OTSTUP_JSON)
        print(tekst_json)
    else:
        print(f"ESS: {diagnoz.ess:.4f}")
        print(f"Доля ESS: {diagnoz.ess_fraction:.4f}")
        print(f"Порог: {porog}")
        if podrobnosti is not None:
            tekst_svodki = oformit_podrobnosti(podrobnosti)
            print(tekst_svodki)
        print(diagnoz.message)
        itogovaya_stroka = ITOG_NADEZHNO if diagnoz.reliable else ITOG_NENADEZHNO
        print(itogovaya_stroka)
    return KOD_NADEZHNO if diagnoz.reliable else KOD_NENADEZHNO


if __name__ == "__main__":
    raise SystemExit(diagnostika_iz_komandnoi_stroki())
