"""Модульные тесты пакета essdiag.

Запуск из корня репозитория (папки с pyproject.toml):

    pytest -q

Вместе с тестами этого файла выполняются примеры из докстрингов модулей пакета (настройка --doctest-modules
в pyproject.toml), поэтому все числовые примеры документации проверяются автоматически.

Тесты сгруппированы по смыслу:
    Обязательные тесты из задания: равномерные веса, единственный ненулевой вес, низкая доля ESS, надежные веса,
    отрицательные веса, пустой массив, некорректный порог, работа командной строки.
    Дополнительные тесты расчета и проверки входных данных: ручной расчет, независимость от масштаба, защита
    от переполнения, NaN и бесконечность, нулевая сумма, неодномерные и нечисловые веса, логические значения,
    строковые записи чисел, индекс первого плохого веса, граничные и строковые значения порога.
    Дополнительные тесты заключения: неизменяемость результата, эффект плана Киша, предупреждения
    об одинаковых весах и о малом ESS, доминирующие наблюдения.
    Дополнительные тесты командной строки: заголовок и подробная сводка, десятичная запятая, висячий
    разделитель, кодировка, номер строки файла в ошибке, вывод JSON, ошибки ввода, отсутствующий файл.

Командная строка проверяется вызовом функции diagnostika_iz_komandnoi_stroki, которую запускают и команда
essdiag, и python -m essdiag. Временные файлы создаются в папке, которую выдает фикстура vremennaya_papka.

Параметры vremennaya_papka (временная папка) и capsys (перехват вывода) являются фикстурами pytest: pytest
находит их по имени, поэтому эти имена повторяются в нескольких тестах и не могут быть изменены.
"""

import dataclasses
import json
import math
from collections.abc import Sequence
from typing import Final

import numpy as np
import numpy.typing as npt
import pytest

from essdiag import OshibkaPoroga, OshibkaVesov, WeightDiagnosis, diagnose_weights, effective_sample_size, ess_fraction
from essdiag.__main__ import (
    KLYUCH_NESUT_POCHTI_VSE,
    KLYUCH_NESUT_POLOVINU,
    KLYUCH_PODROBNOSTI_JSON,
    KOD_NADEZHNO,
    KOD_NENADEZHNO,
    diagnostika_iz_komandnoi_stroki,
    sobrat_podrobnosti,
)
from essdiag.core import MINIMALNYI_ESS, POROG_PO_UMOLCHANIYU
from essdiag.validation import proverit_porog

KOD_OSHIBKI_VVODA: Final[int] = 2
"""Код возврата argparse при ошибке ввода."""

NADEZHNYE_VESA: Final[tuple[float, ...]] = (1.0, 1.2, 0.9, 1.1, 0.8)
"""Слабо различающиеся веса, доля ESS равна 25 / 5.1 / 5, около 0.98."""

VYROZHDENNYE_VESA: Final[tuple[float, ...]] = (100.0, 1.0, 1.0, 1.0, 1.0)
"""Один вес подавляет остальные, доля ESS около 0.22."""

IMYA_VREMENNOI_PAPKI: Final[str] = "dannye"
"""Имя временной папки, которую создает фикстура vremennaya_papka."""

IMYA_TESTOVOGO_FAILA: Final[str] = "weights.csv"
"""Имя CSV-файла, который тесты создают во временной папке."""

IMYA_OTSUTSTVUYUSHCHEGO_FAILA: Final[str] = "net.csv"
"""Имя файла, которого заведомо нет во временной папке."""

RAZDELITEL_PUTI: Final[str] = "/"
"""Разделитель папок в пути к файлу."""

KODIROVKA_TESTOV: Final[str] = "utf-8"
"""Кодировка, в которой тесты записывают тестовые файлы."""

KODIROVKA_WINDOWS: Final[str] = "cp1251"
"""Кодировка Windows-1251 для проверки файла не в UTF-8."""

REZHIM_ZAPISI_TEKSTA: Final[str] = "w"
"""Режим открытия файла для записи текста."""

REZHIM_ZAPISI_BAITOV: Final[str] = "wb"
"""Режим открытия файла для записи байтов."""

KONETS_STROKI: Final[str] = "\n"
"""Символ перевода строки в содержимом тестовых CSV-файлов."""

FLAG_POROGA: Final[str] = "--threshold"
"""Аргумент командной строки для порога доли ESS."""

FLAG_PODROBNO: Final[str] = "--podrobno"
"""Аргумент командной строки для подробной сводки."""

FLAG_JSON: Final[str] = "--json"
"""Аргумент командной строки для вывода в формате JSON."""

FLAG_DESYATICHNOI_ZAPYATOI: Final[str] = "--desyatichnaya-zapyataya"
"""Аргумент командной строки для файлов Excel с русскими настройками."""

NACHALO_NADEZHNOGO_ZAKLYUCHENIYA: Final[str] = "Веса надежны"
"""Начало заключения для надежных весов."""

NACHALO_NENADEZHNOGO_ZAKLYUCHENIYA: Final[str] = "Веса ненадежны"
"""Начало заключения для ненадежных весов."""

PREDUPREZHDENIE_ODINAKOVYE_VESA: Final[str] = "все веса одинаковы"
"""Фрагмент предупреждения об одинаковых весах."""

PREDUPREZHDENIE_MALYI_ESS: Final[str] = f"ESS меньше {MINIMALNYI_ESS:g}"
"""Фрагмент предупреждения о малом эффективном размере выборки."""

POLYA_DIAGNOZA: Final[frozenset[str]] = frozenset({"ess", "ess_fraction", "reliable", "message"})
"""Поля результата диагностики, которые требует задание."""


@pytest.fixture
def vremennaya_papka(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Создает пустую временную папку для файлов одного теста.

    Папку создает и после тестов удаляет сам pytest, а фикстура отдает путь к ней строкой, чтобы тесты работали
    с файлами через встроенную функцию open, как и сама программа.

    Args:
        tmp_path_factory: Стандартная фикстура pytest, которая создает временные папки.

    Returns:
        Путь к новой пустой временной папке.
    """
    return str(tmp_path_factory.mktemp(IMYA_VREMENNOI_PAPKI))


def sozdat_csv(papka: str, soderzhimoe: str) -> str:
    """Создает CSV-файл с заданным содержимым во временной папке.

    Args:
        papka: Путь к временной папке теста.
        soderzhimoe: Полный текст файла.

    Returns:
        Путь к созданному файлу IMYA_TESTOVOGO_FAILA.
    """
    put_k_csv = f"{papka}{RAZDELITEL_PUTI}{IMYA_TESTOVOGO_FAILA}"
    with open(put_k_csv, REZHIM_ZAPISI_TEKSTA, encoding=KODIROVKA_TESTOV) as potok_zapisi:
        potok_zapisi.write(soderzhimoe)
    return put_k_csv


def vesa_v_tekst(nabor_vesov: Sequence[float]) -> str:
    """Превращает веса в текст CSV-файла, по одному весу в строке.

    Args:
        nabor_vesov: Веса для записи в файл.

    Returns:
        Текст файла без заголовка.
    """
    return KONETS_STROKI.join(str(odin_ves) for odin_ves in nabor_vesov)


def test_ravnomernye_vesa() -> None:
    """Проверяет равномерные веса: ESS равен числу наблюдений, доля 1, веса надежны.

    Восемь одинаковых весов 2.5 дают ESS = 64 / 8 = 8 независимо от значения самого веса.
    """
    ravnye_vesa = [2.5] * 8
    assert effective_sample_size(ravnye_vesa) == pytest.approx(8.0)
    assert ess_fraction(ravnye_vesa) == pytest.approx(1.0)
    assert diagnose_weights(ravnye_vesa).reliable


def test_edinstvennyi_nenulevoi_ves() -> None:
    """Проверяет единственный ненулевой вес: ESS = 1, доля 1 / n, веса ненадежны.

    Из пяти весов ненулевой только один, поэтому вся оценка держится на одном наблюдении.
    """
    odin_nenulevoi = [0.0, 0.0, 0.0, 7.0, 0.0]
    assert effective_sample_size(odin_nenulevoi) == pytest.approx(1.0)
    assert ess_fraction(odin_nenulevoi) == pytest.approx(1 / 5)
    assert not diagnose_weights(odin_nenulevoi).reliable


def test_nizkaya_dolya_ess() -> None:
    """Проверяет низкую долю ESS: вырожденные веса признаются ненадежными.

    Доля ESS для весов VYROZHDENNYE_VESA около 0.22, это ниже порога по умолчанию 0.5, и заключение начинается
    со слов о ненадежности.
    """
    diagnoz_vyrozhdennyh = diagnose_weights(VYROZHDENNYE_VESA)
    assert diagnoz_vyrozhdennyh.ess_fraction < POROG_PO_UMOLCHANIYU
    assert not diagnoz_vyrozhdennyh.reliable
    assert diagnoz_vyrozhdennyh.message.startswith(NACHALO_NENADEZHNOGO_ZAKLYUCHENIYA)


def test_nadezhnye_vesa() -> None:
    """Проверяет надежные веса: слабо различающиеся веса проходят порог.

    Для весов NADEZHNYE_VESA доля ESS равна 25 / 5.1 / 5, около 0.98.
    """
    diagnoz_nadezhnyh = diagnose_weights(NADEZHNYE_VESA)
    assert diagnoz_nadezhnyh.ess_fraction == pytest.approx(25 / 5.1 / 5)
    assert diagnoz_nadezhnyh.reliable
    assert diagnoz_nadezhnyh.message.startswith(NACHALO_NADEZHNOGO_ZAKLYUCHENIYA)


def test_otritsatelnye_vesa() -> None:
    """Проверяет отрицательные веса: возбуждается ValueError, точнее OshibkaVesov.

    Исключение перехватывается и как ValueError (требование задания), и как собственный класс пакета.
    """
    with pytest.raises(ValueError, match="отрицательными"):
        effective_sample_size([1.0, -0.5, 2.0])
    with pytest.raises(OshibkaVesov):
        diagnose_weights([1.0, -0.5, 2.0])


def test_pustoi_massiv() -> None:
    """Проверяет пустой массив: все три публичные функции возбуждают ValueError.

    Функции перебираются по кортежу, сообщение об ошибке должно говорить о пустом массиве.
    """
    for funktsiya in (effective_sample_size, ess_fraction, diagnose_weights):
        with pytest.raises(ValueError, match="пуст"):
            funktsiya([])


@pytest.mark.parametrize("plohoi_porog", [-0.01, 1.01, math.nan, math.inf])
def test_nekorrektnyi_porog(plohoi_porog: float) -> None:
    """Проверяет некорректный порог: вне отрезка [0, 1], NaN и бесконечность вызывают ValueError.

    Args:
        plohoi_porog: Значение порога, которое должно быть отклонено.
    """
    with pytest.raises(ValueError, match="порог"):
        diagnose_weights(NADEZHNYE_VESA, threshold=plohoi_porog)
    with pytest.raises(OshibkaPoroga):
        diagnose_weights(NADEZHNYE_VESA, threshold=plohoi_porog)


def test_komandnaya_stroka_nadezhnye_vesa(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет работу командной строки для надежных весов: заключение напечатано, код возврата 0.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    soderzhimoe_nadezhnyh = vesa_v_tekst(NADEZHNYE_VESA)
    fail_nadezhnyh = sozdat_csv(vremennaya_papka, soderzhimoe_nadezhnyh)
    kod_nadezhnyh = diagnostika_iz_komandnoi_stroki([fail_nadezhnyh, FLAG_POROGA, "0.5"])
    vyvod_nadezhnyh = capsys.readouterr().out
    assert kod_nadezhnyh == KOD_NADEZHNO
    assert NACHALO_NADEZHNOGO_ZAKLYUCHENIYA in vyvod_nadezhnyh
    assert "ESS: 4.9020" in vyvod_nadezhnyh


def test_komandnaya_stroka_nenadezhnye_vesa(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет работу командной строки для ненадежных весов: код возврата 1.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    soderzhimoe_vyrozhdennyh = vesa_v_tekst(VYROZHDENNYE_VESA)
    fail_vyrozhdennyh = sozdat_csv(vremennaya_papka, soderzhimoe_vyrozhdennyh)
    kod_vyrozhdennyh = diagnostika_iz_komandnoi_stroki([fail_vyrozhdennyh])
    assert kod_vyrozhdennyh == KOD_NENADEZHNO
    assert NACHALO_NENADEZHNOGO_ZAKLYUCHENIYA in capsys.readouterr().out


def test_proizvolnyi_massiv_vruchnuyu() -> None:
    """Проверяет произвольный массив по ручному расчету: 10 ** 2 / 30 = 10 / 3.

    Для весов [1, 2, 3, 4] сумма равна 10, сумма квадратов 30, доля ESS (10 / 3) / 4.
    """
    proizvolnye_vesa = [1.0, 2.0, 3.0, 4.0]
    assert effective_sample_size(proizvolnye_vesa) == pytest.approx(10 / 3)
    assert ess_fraction(proizvolnye_vesa) == pytest.approx(10 / 3 / 4)


def test_nezavisimost_ot_masshtaba() -> None:
    """Проверяет, что умножение всех весов на положительную константу не меняет ESS.

    Множители перебираются по кортежу от 1e-6 до 1e6.
    """
    iskhodnye_vesa = [0.3, 1.7, 2.2, 0.1, 5.0]
    iskhodnyi_ess = effective_sample_size(iskhodnye_vesa)
    for mnozhitel in (1e-6, 0.5, 3.0, 1e6):
        masshtabirovannye = [ves * mnozhitel for ves in iskhodnye_vesa]
        assert effective_sample_size(masshtabirovannye) == pytest.approx(iskhodnyi_ess)


def test_ochen_bolshie_vesa() -> None:
    """Проверяет защиту от переполнения: веса порядка 1e200, квадрат которых не помещается в float64.

    Без деления на максимальный вес сумма квадратов стала бы бесконечностью, а ESS нулем.
    """
    assert effective_sample_size([1e200, 1e200]) == pytest.approx(2.0)


@pytest.mark.parametrize("plohoe_znachenie", [math.nan, math.inf])
def test_nan_i_beskonechnost(plohoe_znachenie: float) -> None:
    """Проверяет, что NaN и бесконечность среди весов вызывают ValueError.

    Args:
        plohoe_znachenie: Некорректное значение, которое ставится среди обычных весов.
    """
    with pytest.raises(ValueError, match="NaN или бесконечность"):
        effective_sample_size([1.0, plohoe_znachenie, 2.0])


def test_nulevaya_summa() -> None:
    """Проверяет, что все нулевые веса (нулевая сумма) вызывают ValueError.

    При нулевой сумме формула ESS содержит деление на ноль, поэтому такие веса отклоняются заранее.
    """
    with pytest.raises(ValueError, match="сумма весов равна нулю"):
        ess_fraction([0.0, 0.0, 0.0])


@pytest.mark.parametrize("ne_vesa", [5.0, [[1.0, 2.0], [3.0, 4.0]], ["a", "b"], [1.0, None]])
def test_neodnomernye_i_nechislovye_vesa(ne_vesa: npt.ArrayLike) -> None:
    """Проверяет, что число, матрица, строки и None вместо весов вызывают OshibkaVesov.

    Args:
        ne_vesa: Объект, который не является одномерной последовательностью чисел.
    """
    with pytest.raises(OshibkaVesov):
        effective_sample_size(ne_vesa)


@pytest.mark.parametrize(
    ("logicheskie_vesa", "ozhidaemaya_pozitsiya"),
    [(np.array([True, False, True]), None), ([1.0, True, 2.0], 1), ([1.0, np.True_], 1)],
)
def test_logicheskie_vesa_otkloneny(logicheskie_vesa: npt.ArrayLike, ozhidaemaya_pozitsiya: int | None) -> None:
    """Проверяет, что логические значения не превращаются молча в веса 1 и 0.

    Args:
        logicheskie_vesa: Массив логических значений или список чисел с логическим значением внутри.
        ozhidaemaya_pozitsiya: Ожидаемый индекс в свойстве pozitsiya исключения или None для целого
            логического массива.
    """
    with pytest.raises(OshibkaVesov, match="логическ") as oshibka_logicheskaya:
        effective_sample_size(logicheskie_vesa)
    assert oshibka_logicheskaya.value.pozitsiya == ozhidaemaya_pozitsiya


def test_strokovye_zapisi_chisel() -> None:
    """Проверяет, что строки с пробелами и десятичной запятой читаются как числа, а нечисловая строка нет.

    Ошибка для строки "abc" должна указывать ее индекс в списке.
    """
    s_probelami_i_zapyatoi = effective_sample_size([" 1 ", "2,0", 1.0, "1e0"])
    obychnye_chisla = effective_sample_size([1.0, 2.0, 1.0, 1.0])
    assert s_probelami_i_zapyatoi == pytest.approx(obychnye_chisla)
    stroki_s_oshibkoi = ["1", "abc", "2"]
    with pytest.raises(OshibkaVesov, match="не является записью") as oshibka:
        effective_sample_size(stroki_s_oshibkoi)
    assert oshibka.value.pozitsiya == stroki_s_oshibkoi.index("abc")


def test_pozitsiya_pervogo_plohogo_vesa() -> None:
    """Проверяет, что ошибка называет число плохих весов и индекс первого из них.

    В списке два отрицательных веса, первый с индексом 2; отдельно проверяется индекс NaN.
    """
    s_otritsatelnymi = [1.0, 2.0, -3.0, -4.0]
    with pytest.raises(OshibkaVesov, match="значений: 2, первое") as oshibka_otritsatelnaya:
        effective_sample_size(s_otritsatelnymi)
    assert oshibka_otritsatelnaya.value.pozitsiya == s_otritsatelnymi.index(-3.0)
    with pytest.raises(OshibkaVesov) as oshibka_nan:
        effective_sample_size([1.0, math.nan])
    assert oshibka_nan.value.pozitsiya == 1


def test_granichnye_poroga() -> None:
    """Проверяет граничные пороги 0 и 1 и равенство доли порогу.

    При пороге 0 надежны любые веса, при пороге 1 только одинаковые, а при доле, в точности равной порогу
    (веса [1, 1, 0, 0] дают долю 0.5), веса признаются надежными.
    """
    assert diagnose_weights(VYROZHDENNYE_VESA, threshold=0.0).reliable
    assert diagnose_weights([1.0, 1.0, 1.0], threshold=1.0).reliable
    assert diagnose_weights([1.0, 1.0, 0.0, 0.0], threshold=0.5).reliable


def test_porog_strokoi_i_logicheskim_znacheniem() -> None:
    """Проверяет, что порог можно задать строкой с десятичной запятой, но не логическим значением.

    Строка " 0,5 " читается как 0.5, а True отклоняется, хотя Python умеет превращать его в 1.
    """
    assert proverit_porog(" 0,5 ") == pytest.approx(0.5)
    with pytest.raises(OshibkaPoroga, match="логическим"):
        diagnose_weights(NADEZHNYE_VESA, threshold=True)


def test_diagnoz_neizmenyaem() -> None:
    """Проверяет состав и неизменяемость результата WeightDiagnosis.

    У результата ровно четыре поля из задания, а попытка изменить поле возбуждает FrozenInstanceError.
    """
    neizmenyaemyi_diagnoz = diagnose_weights(NADEZHNYE_VESA)
    assert isinstance(neizmenyaemyi_diagnoz, WeightDiagnosis)
    imena_polei = {pole.name for pole in dataclasses.fields(neizmenyaemyi_diagnoz)}
    assert imena_polei == POLYA_DIAGNOZA
    imya_polya = "reliable"
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(neizmenyaemyi_diagnoz, imya_polya, False)


def test_effekt_plana_v_zaklyuchenii() -> None:
    """Проверяет, что заключение содержит эффект плана Киша и рост стандартной ошибки.

    Для весов [1, 1, 0, 0] доля ESS равна 0.5, эффект плана n / ESS равен 2, а стандартная ошибка растет
    в sqrt(2), то есть примерно в 1.41 раза.
    """
    soobshchenie = diagnose_weights([1.0, 1.0, 0.0, 0.0]).message
    assert "n/ESS = 2.00" in soobshchenie
    assert "1.41 раза" in soobshchenie


def test_preduprezhdenie_ob_odinakovyh_vesah() -> None:
    """Проверяет предупреждение об одинаковых весах: оно есть для двух равных весов и отсутствует иначе.

    Для одного веса и для различающихся весов предупреждения быть не должно.
    """
    soobshchenie_odinakovyh = diagnose_weights([3.0, 3.0]).message
    soobshchenie_odnogo = diagnose_weights([3.0]).message
    soobshchenie_raznyh = diagnose_weights(NADEZHNYE_VESA).message
    assert PREDUPREZHDENIE_ODINAKOVYE_VESA in soobshchenie_odinakovyh
    assert PREDUPREZHDENIE_ODINAKOVYE_VESA not in soobshchenie_odnogo
    assert PREDUPREZHDENIE_ODINAKOVYE_VESA not in soobshchenie_raznyh


def test_preduprezhdenie_o_malom_ess() -> None:
    """Проверяет предупреждение о малом ESS: оно есть при ESS меньше 10 и отсутствует при большой выборке.

    Пятьдесят равномерно растущих весов от 1 до 2 дают ESS около 48, поэтому предупреждений нет.
    """
    soobshchenie_maloi = diagnose_weights(NADEZHNYE_VESA).message
    diagnoz_bolshoi_vyborki = diagnose_weights(np.linspace(1.0, 2.0, 50))
    assert PREDUPREZHDENIE_MALYI_ESS in soobshchenie_maloi
    assert diagnoz_bolshoi_vyborki.reliable
    assert PREDUPREZHDENIE_MALYI_ESS not in diagnoz_bolshoi_vyborki.message
    assert "Внимание" not in diagnoz_bolshoi_vyborki.message


@pytest.mark.parametrize(
    ("vesa_dlya_svodki", "nesut_50", "nesut_90"),
    [([0.1] * 10, 5, 9), ([1 / 3] * 30, 15, 27), ([100.0, 1.0, 1.0, 1.0, 1.0], 1, 1), ([3.0, 1.0, 0.0], 1, 2)],
)
def test_dominiruyushchie_nablyudeniya(vesa_dlya_svodki: list[float], nesut_50: int, nesut_90: int) -> None:
    """Проверяет число наблюдений, несущих 50% и 90% суммарного веса, без ошибок округления.

    Args:
        vesa_dlya_svodki: Веса для сводки.
        nesut_50: Ожидаемое число наблюдений, несущих 50% суммарного веса.
        nesut_90: Ожидаемое число наблюдений, несущих 90% суммарного веса.
    """
    massiv_dlya_svodki = np.array(vesa_dlya_svodki)
    svodka = sobrat_podrobnosti(massiv_dlya_svodki)
    assert svodka[KLYUCH_NESUT_POLOVINU] == nesut_50
    assert svodka[KLYUCH_NESUT_POCHTI_VSE] == nesut_90


def test_komandnaya_stroka_zagolovok_i_podrobno(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что командная строка пропускает заголовок и пустые строки и печатает сводку.

    Для весов [3, 1, 0] доля ESS равна 16 / 10 / 3, около 0.533, поэтому при пороге 0.6 веса признаются
    ненадежными.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    fail_s_zagolovkom = sozdat_csv(vremennaya_papka, "weight\n3\n\n1\n0\n")
    kod_so_svodkoi = diagnostika_iz_komandnoi_stroki([fail_s_zagolovkom, FLAG_POROGA, "0.6", FLAG_PODROBNO])
    vyvod_so_svodkoi = capsys.readouterr().out
    assert kod_so_svodkoi == KOD_NENADEZHNO
    assert "Число наблюдений: 3" in vyvod_so_svodkoi
    assert "Максимальная доля одного веса: 75.0%" in vyvod_so_svodkoi
    assert "50% суммарного веса: 1 из 3" in vyvod_so_svodkoi


def test_komandnaya_stroka_desyatichnaya_zapyataya(vremennaya_papka: str,
                                                   capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что файл русского Excel читается с флагом, а без флага ошибка подсказывает этот флаг.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    fail_excel = sozdat_csv(vremennaya_papka, "вес;\n0,5;\n1,2;\n0,9;\n")
    kod_excel = diagnostika_iz_komandnoi_stroki([fail_excel, FLAG_DESYATICHNOI_ZAPYATOI])
    assert kod_excel == KOD_NADEZHNO
    capsys.readouterr()
    for tekst_bez_flaga in ("0,5\n1,2\n", "вес;\n0,9;\n1,1;\n"):
        fail_bez_flaga = sozdat_csv(vremennaya_papka, tekst_bez_flaga)
        with pytest.raises(SystemExit) as vyhod_bez_flaga:
            diagnostika_iz_komandnoi_stroki([fail_bez_flaga])
        assert vyhod_bez_flaga.value.code == KOD_OSHIBKI_VVODA
        assert FLAG_DESYATICHNOI_ZAPYATOI in capsys.readouterr().err


def test_komandnaya_stroka_visyachii_razdelitel(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что пустые ячейки в конце строки (1.0,) не считаются вторым столбцом.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    fail_s_razdelitelem = sozdat_csv(vremennaya_papka, "1.0,\n2.0,\n1.5,\n")
    kod_s_razdelitelem = diagnostika_iz_komandnoi_stroki([fail_s_razdelitelem])
    assert kod_s_razdelitelem == KOD_NADEZHNO
    assert "ESS:" in capsys.readouterr().out


def test_komandnaya_stroka_kodirovka(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что файл не в UTF-8 дает понятную ошибку с кодом 2.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    fail_windows = f"{vremennaya_papka}{RAZDELITEL_PUTI}{IMYA_TESTOVOGO_FAILA}"
    baity_windows = "вес\n1\n2\n".encode(KODIROVKA_WINDOWS)
    with open(fail_windows, REZHIM_ZAPISI_BAITOV) as potok_baitov:
        potok_baitov.write(baity_windows)
    with pytest.raises(SystemExit) as vyhod_kodirovki:
        diagnostika_iz_komandnoi_stroki([fail_windows])
    assert vyhod_kodirovki.value.code == KOD_OSHIBKI_VVODA
    assert "UTF-8" in capsys.readouterr().err


def test_komandnaya_stroka_nomer_stroki_v_oshibke(vremennaya_papka: str,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что ошибка в весе называет номер строки файла, а не индекс массива.

    Отрицательный вес -2 стоит в четвертой строке файла (после заголовка, первого веса и пустой строки).

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    fail_s_minusom = sozdat_csv(vremennaya_papka, "weight\n1\n\n-2\n")
    with pytest.raises(SystemExit):
        diagnostika_iz_komandnoi_stroki([fail_s_minusom])
    assert "(строка 4 файла" in capsys.readouterr().err


def test_komandnaya_stroka_json(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что с флагом --json вывод является одним корректным JSON-объектом.

    Без --podrobno в объекте ровно четыре поля из задания, с --podrobno добавляется сводка.

    Args:
        vremennaya_papka: Временная папка теста.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    soderzhimoe_dlya_json = vesa_v_tekst(VYROZHDENNYE_VESA)
    fail_dlya_json = sozdat_csv(vremennaya_papka, soderzhimoe_dlya_json)
    kod_json = diagnostika_iz_komandnoi_stroki([fail_dlya_json, FLAG_JSON])
    rezultat_json = json.loads(capsys.readouterr().out)
    assert kod_json == KOD_NENADEZHNO
    assert set(rezultat_json) == POLYA_DIAGNOZA
    assert rezultat_json["reliable"] is False
    diagnostika_iz_komandnoi_stroki([fail_dlya_json, FLAG_JSON, FLAG_PODROBNO])
    s_podrobnostyami = json.loads(capsys.readouterr().out)
    assert s_podrobnostyami[KLYUCH_PODROBNOSTI_JSON][KLYUCH_NESUT_POLOVINU] == 1


@pytest.mark.parametrize(
    ("tekst_faila", "dop_argumenty"),
    [
        ("1\n2\n", [FLAG_POROGA, "1.5"]),
        ("1\n2\n", [FLAG_POROGA, "polovina"]),
        ("1,2\n3,4\n", []),
        ("weight\n1\nabc\n", []),
        ("weight\n", []),
        ("1\n-2\n", []),
    ],
)
def test_komandnaya_stroka_oshibka_vvoda(vremennaya_papka: str, tekst_faila: str, dop_argumenty: list[str]) -> None:
    """Проверяет, что ошибки ввода (порог, формат файла, плохие веса) завершают программу с кодом 2.

    Args:
        vremennaya_papka: Временная папка теста.
        tekst_faila: Содержимое CSV-файла.
        dop_argumenty: Дополнительные аргументы командной строки после имени файла.
    """
    fail_s_oshibkoi = sozdat_csv(vremennaya_papka, tekst_faila)
    with pytest.raises(SystemExit) as vyhod_oshibki:
        diagnostika_iz_komandnoi_stroki([fail_s_oshibkoi, *dop_argumenty])
    assert vyhod_oshibki.value.code == KOD_OSHIBKI_VVODA


def test_komandnaya_stroka_net_faila(vremennaya_papka: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет, что отсутствующий файл и папка вместо файла завершают программу с кодом 2.

    Args:
        vremennaya_papka: Временная папка теста; она же передается как путь к папке вместо файла.
        capsys: Фикстура pytest для перехвата вывода программы.
    """
    put_bez_faila = f"{vremennaya_papka}{RAZDELITEL_PUTI}{IMYA_OTSUTSTVUYUSHCHEGO_FAILA}"
    for nevernyi_put in (put_bez_faila, vremennaya_papka):
        with pytest.raises(SystemExit) as vyhod_bez_faila:
            diagnostika_iz_komandnoi_stroki([nevernyi_put])
        assert vyhod_bez_faila.value.code == KOD_OSHIBKI_VVODA
        assert "файл не найден" in capsys.readouterr().err
