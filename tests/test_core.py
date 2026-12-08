"""Модульные тесты функций пакета essdiag.

Запуск из корня репозитория (папки с pyproject.toml):

    pytest -q

Программа командной строки bin/essdiag проверяется отдельно, сценарием tests/test_essdiag.sh, который запускает
команду essdiag на настоящих файлах и сверяет коды возврата и вывод. Этот файл проверяет функции пакета
напрямую, через import essdiag, так же, как ими пользовался бы чужой код.

Вместе с тестами этого файла выполняются примеры из докстрингов модулей пакета (настройка --doctest-modules
в pyproject.toml), поэтому все числовые примеры документации проверяются автоматически.

Тесты сгруппированы по смыслу:
    Обязательные тесты из задания: равномерные веса, единственный ненулевой вес, низкая доля ESS, надежные веса,
    отрицательные веса, пустой массив, некорректный порог. Обязательные тесты работы командной строки лежат
    в tests/test_essdiag.sh.
    Дополнительные тесты расчета и проверки входных данных: ручной расчет, независимость от масштаба, защита
    от переполнения, NaN и бесконечность, нулевая сумма, неодномерные и нечисловые веса, логические значения,
    строковые записи чисел, индекс первого плохого веса, граничные и строковые значения порога.
    Дополнительные тесты заключения: неизменяемость результата, эффект плана Киша, предупреждения
    об одинаковых весах и о малом ESS, доминирующие наблюдения в подробной сводке.
"""

import dataclasses
import math
from typing import Final

import numpy as np
import numpy.typing as npt
import pytest

import essdiag

NADEZHNYE_VESA: Final[tuple[float, ...]] = (1.0, 1.2, 0.9, 1.1, 0.8)
"""Слабо различающиеся веса, доля ESS равна 25 / 5.1 / 5, около 0.98."""

VYROZHDENNYE_VESA: Final[tuple[float, ...]] = (100.0, 1.0, 1.0, 1.0, 1.0)
"""Один вес подавляет остальные, доля ESS около 0.22."""

NACHALO_NADEZHNOGO_ZAKLYUCHENIYA: Final[str] = "Веса надежны"
"""Начало заключения для надежных весов."""

NACHALO_NENADEZHNOGO_ZAKLYUCHENIYA: Final[str] = "Веса ненадежны"
"""Начало заключения для ненадежных весов."""

PREDUPREZHDENIE_ODINAKOVYE_VESA: Final[str] = "все веса одинаковы"
"""Фрагмент предупреждения об одинаковых весах."""

PREDUPREZHDENIE_MALYI_ESS: Final[str] = f"ESS меньше {essdiag.constants.MINIMALNYI_ESS:g}"
"""Фрагмент предупреждения о малом эффективном размере выборки."""

POLYA_DIAGNOZA: Final[frozenset[str]] = frozenset({"ess", "ess_fraction", "reliable", "message"})
"""Поля результата диагностики, которые требует задание."""


def test_ravnomernye_vesa() -> None:
    """Проверяет равномерные веса: ESS равен числу наблюдений, доля 1, веса надежны.

    Восемь одинаковых весов 2.5 дают ESS = 64 / 8 = 8 независимо от значения самого веса.
    """
    ravnye_vesa = [2.5] * 8
    assert essdiag.effective_sample_size(ravnye_vesa) == pytest.approx(8.0)
    assert essdiag.ess_fraction(ravnye_vesa) == pytest.approx(1.0)
    assert essdiag.diagnose_weights(ravnye_vesa).reliable


def test_edinstvennyi_nenulevoi_ves() -> None:
    """Проверяет единственный ненулевой вес: ESS = 1, доля 1 / n, веса ненадежны.

    Из пяти весов ненулевой только один, поэтому вся оценка держится на одном наблюдении.
    """
    odin_nenulevoi = [0.0, 0.0, 0.0, 7.0, 0.0]
    assert essdiag.effective_sample_size(odin_nenulevoi) == pytest.approx(1.0)
    assert essdiag.ess_fraction(odin_nenulevoi) == pytest.approx(1 / 5)
    assert not essdiag.diagnose_weights(odin_nenulevoi).reliable


def test_nizkaya_dolya_ess() -> None:
    """Проверяет низкую долю ESS: вырожденные веса признаются ненадежными.

    Доля ESS для весов VYROZHDENNYE_VESA около 0.22, это ниже порога по умолчанию 0.5, и заключение начинается
    со слов о ненадежности.
    """
    diagnoz_vyrozhdennyh = essdiag.diagnose_weights(VYROZHDENNYE_VESA)
    assert diagnoz_vyrozhdennyh.ess_fraction < essdiag.constants.POROG_PO_UMOLCHANIYU
    assert not diagnoz_vyrozhdennyh.reliable
    assert diagnoz_vyrozhdennyh.message.startswith(NACHALO_NENADEZHNOGO_ZAKLYUCHENIYA)


def test_nadezhnye_vesa() -> None:
    """Проверяет надежные веса: слабо различающиеся веса проходят порог.

    Для весов NADEZHNYE_VESA доля ESS равна 25 / 5.1 / 5, около 0.98.
    """
    diagnoz_nadezhnyh = essdiag.diagnose_weights(NADEZHNYE_VESA)
    assert diagnoz_nadezhnyh.ess_fraction == pytest.approx(25 / 5.1 / 5)
    assert diagnoz_nadezhnyh.reliable
    assert diagnoz_nadezhnyh.message.startswith(NACHALO_NADEZHNOGO_ZAKLYUCHENIYA)


def test_otritsatelnye_vesa() -> None:
    """Проверяет отрицательные веса: возбуждается ValueError, точнее OshibkaVesov.

    Исключение перехватывается и как ValueError (требование задания), и как собственный класс пакета.
    """
    with pytest.raises(ValueError, match="отрицательными"):
        essdiag.effective_sample_size([1.0, -0.5, 2.0])
    with pytest.raises(essdiag.OshibkaVesov):
        essdiag.diagnose_weights([1.0, -0.5, 2.0])


def test_pustoi_massiv() -> None:
    """Проверяет пустой массив: все три публичные функции возбуждают ValueError.

    Функции перебираются по кортежу, сообщение об ошибке должно говорить о пустом массиве.
    """
    for funktsiya in (essdiag.effective_sample_size, essdiag.ess_fraction, essdiag.diagnose_weights):
        with pytest.raises(ValueError, match="пуст"):
            funktsiya([])


@pytest.mark.parametrize("plohoi_porog", [-0.01, 1.01, math.nan, math.inf])
def test_nekorrektnyi_porog(plohoi_porog: float) -> None:
    """Проверяет некорректный порог: вне отрезка [0, 1], NaN и бесконечность вызывают ValueError.

    Args:
        plohoi_porog: Значение порога, которое должно быть отклонено.
    """
    with pytest.raises(ValueError, match="порог"):
        essdiag.diagnose_weights(NADEZHNYE_VESA, threshold=plohoi_porog)
    with pytest.raises(essdiag.OshibkaPoroga):
        essdiag.diagnose_weights(NADEZHNYE_VESA, threshold=plohoi_porog)


def test_proizvolnyi_massiv_vruchnuyu() -> None:
    """Проверяет произвольный массив по ручному расчету: 10 ** 2 / 30 = 10 / 3.

    Для весов [1, 2, 3, 4] сумма равна 10, сумма квадратов 30, доля ESS (10 / 3) / 4.
    """
    proizvolnye_vesa = [1.0, 2.0, 3.0, 4.0]
    assert essdiag.effective_sample_size(proizvolnye_vesa) == pytest.approx(10 / 3)
    assert essdiag.ess_fraction(proizvolnye_vesa) == pytest.approx(10 / 3 / 4)


def test_nezavisimost_ot_masshtaba() -> None:
    """Проверяет, что умножение всех весов на положительную константу не меняет ESS.

    Множители перебираются по кортежу от 1e-6 до 1e6.
    """
    iskhodnye_vesa = [0.3, 1.7, 2.2, 0.1, 5.0]
    iskhodnyi_ess = essdiag.effective_sample_size(iskhodnye_vesa)
    for mnozhitel in (1e-6, 0.5, 3.0, 1e6):
        masshtabirovannye = [ves * mnozhitel for ves in iskhodnye_vesa]
        assert essdiag.effective_sample_size(masshtabirovannye) == pytest.approx(iskhodnyi_ess)


def test_ochen_bolshie_vesa() -> None:
    """Проверяет защиту от переполнения: веса порядка 1e200, квадрат которых не помещается в float64.

    Без деления на максимальный вес сумма квадратов стала бы бесконечностью, а ESS нулем.
    """
    assert essdiag.effective_sample_size([1e200, 1e200]) == pytest.approx(2.0)


@pytest.mark.parametrize("plohoe_znachenie", [math.nan, math.inf])
def test_nan_i_beskonechnost(plohoe_znachenie: float) -> None:
    """Проверяет, что NaN и бесконечность среди весов вызывают ValueError.

    Args:
        plohoe_znachenie: Некорректное значение, которое ставится среди обычных весов.
    """
    with pytest.raises(ValueError, match="NaN или бесконечность"):
        essdiag.effective_sample_size([1.0, plohoe_znachenie, 2.0])


def test_nulevaya_summa() -> None:
    """Проверяет, что все нулевые веса (нулевая сумма) вызывают ValueError.

    При нулевой сумме формула ESS содержит деление на ноль, поэтому такие веса отклоняются заранее.
    """
    with pytest.raises(ValueError, match="сумма весов равна нулю"):
        essdiag.ess_fraction([0.0, 0.0, 0.0])


@pytest.mark.parametrize("ne_vesa", [5.0, [[1.0, 2.0], [3.0, 4.0]], ["a", "b"], [1.0, None]])
def test_neodnomernye_i_nechislovye_vesa(ne_vesa: npt.ArrayLike) -> None:
    """Проверяет, что число, матрица, строки и None вместо весов вызывают OshibkaVesov.

    Args:
        ne_vesa: Объект, который не является одномерной последовательностью чисел.
    """
    with pytest.raises(essdiag.OshibkaVesov):
        essdiag.effective_sample_size(ne_vesa)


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
    with pytest.raises(essdiag.OshibkaVesov, match="логическ") as oshibka_logicheskaya:
        essdiag.effective_sample_size(logicheskie_vesa)
    assert oshibka_logicheskaya.value.pozitsiya == ozhidaemaya_pozitsiya


def test_strokovye_zapisi_chisel() -> None:
    """Проверяет, что строки с пробелами и десятичной запятой читаются как числа, а нечисловая строка нет.

    Ошибка для строки "abc" должна указывать ее индекс в списке.
    """
    s_probelami_i_zapyatoi = essdiag.effective_sample_size([" 1 ", "2,0", 1.0, "1e0"])
    obychnye_chisla = essdiag.effective_sample_size([1.0, 2.0, 1.0, 1.0])
    assert s_probelami_i_zapyatoi == pytest.approx(obychnye_chisla)
    stroki_s_oshibkoi = ["1", "abc", "2"]
    with pytest.raises(essdiag.OshibkaVesov, match="не является записью") as oshibka:
        essdiag.effective_sample_size(stroki_s_oshibkoi)
    assert oshibka.value.pozitsiya == stroki_s_oshibkoi.index("abc")


def test_pozitsiya_pervogo_plohogo_vesa() -> None:
    """Проверяет, что ошибка называет число плохих весов и индекс первого из них.

    В списке два отрицательных веса, первый с индексом 2; отдельно проверяется индекс NaN.
    """
    s_otritsatelnymi = [1.0, 2.0, -3.0, -4.0]
    with pytest.raises(essdiag.OshibkaVesov, match="значений: 2, первое") as oshibka_otritsatelnaya:
        essdiag.effective_sample_size(s_otritsatelnymi)
    assert oshibka_otritsatelnaya.value.pozitsiya == s_otritsatelnymi.index(-3.0)
    with pytest.raises(essdiag.OshibkaVesov) as oshibka_nan:
        essdiag.effective_sample_size([1.0, math.nan])
    assert oshibka_nan.value.pozitsiya == 1


def test_granichnye_poroga() -> None:
    """Проверяет граничные пороги 0 и 1 и равенство доли порогу.

    При пороге 0 надежны любые веса, при пороге 1 только одинаковые, а при доле, в точности равной порогу
    (веса [1, 1, 0, 0] дают долю 0.5), веса признаются надежными.
    """
    assert essdiag.diagnose_weights(VYROZHDENNYE_VESA, threshold=0.0).reliable
    assert essdiag.diagnose_weights([1.0, 1.0, 1.0], threshold=1.0).reliable
    assert essdiag.diagnose_weights([1.0, 1.0, 0.0, 0.0], threshold=0.5).reliable


def test_porog_strokoi_i_logicheskim_znacheniem() -> None:
    """Проверяет, что порог можно задать строкой с десятичной запятой, но не логическим значением.

    Строка " 0,5 " читается как 0.5, а True отклоняется, хотя Python умеет превращать его в 1.
    """
    assert essdiag.validation.proverit_porog(" 0,5 ") == pytest.approx(0.5)
    with pytest.raises(essdiag.OshibkaPoroga, match="логическим"):
        essdiag.diagnose_weights(NADEZHNYE_VESA, threshold=True)


def test_diagnoz_neizmenyaem() -> None:
    """Проверяет состав и неизменяемость результата WeightDiagnosis.

    У результата ровно четыре поля из задания, а попытка изменить поле возбуждает FrozenInstanceError.
    """
    neizmenyaemyi_diagnoz = essdiag.diagnose_weights(NADEZHNYE_VESA)
    assert isinstance(neizmenyaemyi_diagnoz, essdiag.WeightDiagnosis)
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
    soobshchenie = essdiag.diagnose_weights([1.0, 1.0, 0.0, 0.0]).message
    assert "n/ESS = 2.00" in soobshchenie
    assert "1.41 раза" in soobshchenie


def test_preduprezhdenie_ob_odinakovyh_vesah() -> None:
    """Проверяет предупреждение об одинаковых весах: оно есть для двух равных весов и отсутствует иначе.

    Для одного веса и для различающихся весов предупреждения быть не должно.
    """
    soobshchenie_odinakovyh = essdiag.diagnose_weights([3.0, 3.0]).message
    soobshchenie_odnogo = essdiag.diagnose_weights([3.0]).message
    soobshchenie_raznyh = essdiag.diagnose_weights(NADEZHNYE_VESA).message
    assert PREDUPREZHDENIE_ODINAKOVYE_VESA in soobshchenie_odinakovyh
    assert PREDUPREZHDENIE_ODINAKOVYE_VESA not in soobshchenie_odnogo
    assert PREDUPREZHDENIE_ODINAKOVYE_VESA not in soobshchenie_raznyh


def test_preduprezhdenie_o_malom_ess() -> None:
    """Проверяет предупреждение о малом ESS: оно есть при ESS меньше 10 и отсутствует при большой выборке.

    Пятьдесят равномерно растущих весов от 1 до 2 дают ESS около 48, поэтому предупреждений нет.
    """
    soobshchenie_maloi = essdiag.diagnose_weights(NADEZHNYE_VESA).message
    diagnoz_bolshoi_vyborki = essdiag.diagnose_weights(np.linspace(1.0, 2.0, 50))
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
    svodka = essdiag.core.sobrat_podrobnosti(massiv_dlya_svodki)
    assert svodka[essdiag.constants.KLYUCH_NESUT_POLOVINU] == nesut_50
    assert svodka[essdiag.constants.KLYUCH_NESUT_POCHTI_VSE] == nesut_90


