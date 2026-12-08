"""Чтение весов наблюдений из CSV-файла с одним столбцом.

Модуль превращает файл в список чисел и при этом запоминает, в какой строке файла записан каждый вес. Номера
строк нужны программе bin/essdiag: если проверка весов найдет, например, отрицательное значение с индексом 3,
пользователь увидит не индекс массива, а номер строки своего файла.

Связи с другими модулями:
    essdiag.validation: razobrat_chislo превращает текст ячейки в число, OshibkaVesov сообщает об ошибке
    формата файла.
    essdiag.constants: кодировка, режим открытия файла, разделители столбцов и подсказка для русского Excel.
    Программа bin/essdiag вызывает prochitat_vesa и передает прочитанные веса в essdiag.diagnose_weights.

Формат входного файла:
    Один столбец чисел, по одному весу в строке.
    Первая непустая строка может быть заголовком (например, weight): если она не является числом,
    она пропускается. Нечисловые строки ниже нее считаются ошибкой с указанием номера строки.
    Пустые строки и пустые ячейки в конце строки (висячий разделитель, например "1.0,") пропускаются.
    Значения в кавычках и пробелы по краям допускаются.
    Кодировка UTF-8, допускается метка BOM, которую добавляет Excel.
    Файлы из Excel с русскими настройками (десятичная запятая 0,5 и разделитель ;) читаются с разделителем ";",
    который программа bin/essdiag выбирает по флагу --desyatichnaya-zapyataya.

Классы:
    VesaIzFaila: веса из CSV-файла вместе с номерами строк, где они записаны.

Функции:
    prochitat_vesa: читает веса из CSV-файла с одним столбцом.

Пример использования (файл weights.csv с заголовком weight и весами 1.0, 1.2, 0.9 в строках 2, 3 и 4):
    vesa_iz_faila = prochitat_vesa("weights.csv")
    vesa_iz_faila.vesa даст [1.0, 1.2, 0.9], а vesa_iz_faila.nomera_strok даст [2, 3, 4].
"""

import csv
from dataclasses import dataclass

from essdiag.constants import (
    CHISLO_YACHEEK_CHISLA_S_ZAPYATOI,
    KODIROVKA_FAILOV,
    OZHIDAEMOE_CHISLO_STOLBTSOV,
    PODSKAZKA_RUSSKII_EXCEL,
    PUSTOI_PEREVOD_STROKI_CSV,
    RAZDELITEL_PO_UMOLCHANIYU,
    RAZDELITEL_RUSSKOGO_EXCEL,
    REZHIM_CHTENIYA,
    ZNAK_MINUS,
)
from essdiag.validation import OshibkaVesov, razobrat_chislo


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


if __name__ == "__main__":
    pass
