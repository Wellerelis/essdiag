#!/usr/bin/env bash
#
# Тест программы essdiag из командной строки.
#
# Сценарий создает во временной папке CSV-файлы с разными весами, запускает на каждом установленную команду
# essdiag (файл bin/essdiag пакета) и сверяет код возврата и текст вывода с ожидаемыми. Так проверяется
# программа целиком, в том виде, в каком ее запускает пользователь: разбор аргументов, чтение файла, диагностика
# и печать результата.
#
# Запуск из корня репозитория после установки пакета (pip install -e . или pip install essdiag-*.whl):
#
#     bash tests/test_essdiag.sh
#
# Коды возврата программы essdiag: 0, если веса надежны, 1, если ненадежны, 2 при ошибке ввода.
# Коды возврата самого сценария: 0, если все проверки пройдены, 1, если хотя бы одна провалена, 2, если команда
# essdiag не найдена.
#
# Проверки идут группами:
#     обязательные из задания: надежные и ненадежные веса, порог по умолчанию;
#     формат файла: заголовок, пустые строки, десятичная запятая, висячий разделитель, кодировка;
#     вывод: подробная сводка, JSON, справка, версия;
#     ошибки ввода: плохой порог, лишний столбец, нечисловое значение, пустой файл, отрицательный вес,
#     отсутствующий файл, папка вместо файла.
#
# Временная папка удаляется при выходе из сценария, даже если проверка оборвалась.

set -u

KOMANDA="essdiag"
PAPKA=$(mktemp -d)
trap 'rm -rf "$PAPKA"' EXIT
PROIDENO=0
PROVALENO=0

proverit() {
    local opisanie="$1"
    local ozhidaemyi_kod="$2"
    local ozhidaemyi_tekst="$3"
    shift 3
    local vyvod
    local kod
    vyvod=$("$KOMANDA" "$@" 2>&1)
    kod=$?
    if [ "$kod" -eq "$ozhidaemyi_kod" ] && grep -qF -- "$ozhidaemyi_tekst" <<< "$vyvod"; then
        PROIDENO=$((PROIDENO + 1))
        echo "ок      $opisanie"
    else
        PROVALENO=$((PROVALENO + 1))
        echo "ПРОВАЛ  $opisanie: код $kod при ожидаемом $ozhidaemyi_kod, искали текст \"$ozhidaemyi_tekst\""
        echo "        ${vyvod//$'\n'/$'\n        '}"
    fi
}

proverit_json() {
    local opisanie="$1"
    local ozhidaemyi_kod="$2"
    local ozhidaemyi_tekst="$3"
    shift 3
    local vyvod
    local kod
    vyvod=$("$KOMANDA" "$@" 2>/dev/null)
    kod=$?
    if [ "$kod" -eq "$ozhidaemyi_kod" ] && grep -qF -- "$ozhidaemyi_tekst" <<< "$vyvod" \
        && python3 -c "import json, sys; json.load(sys.stdin)" <<< "$vyvod" 2>/dev/null; then
        PROIDENO=$((PROIDENO + 1))
        echo "ок      $opisanie"
    else
        PROVALENO=$((PROVALENO + 1))
        echo "ПРОВАЛ  $opisanie: код $kod при ожидаемом $ozhidaemyi_kod, вывод не JSON или без \"$ozhidaemyi_tekst\""
        echo "        ${vyvod//$'\n'/$'\n        '}"
    fi
}

if ! command -v "$KOMANDA" > /dev/null; then
    echo "Команда $KOMANDA не найдена: сначала установите пакет, например pip install -e ."
    exit 2
fi

printf 'weight\n1.0\n1.2\n0.9\n1.1\n0.8\n' > "$PAPKA/nadezhnye.csv"
printf '100\n1\n1\n1\n1\n' > "$PAPKA/vyrozhdennye.csv"
printf 'weight\n3\n\n1\n0\n' > "$PAPKA/s_zagolovkom.csv"
printf 'вес;\n0,5;\n1,2;\n0,9;\n' > "$PAPKA/excel_ru.csv"
printf '0,5\n1,2\n' > "$PAPKA/chislo_s_zapyatoi.csv"
printf '1.0,\n2.0,\n1.5,\n' > "$PAPKA/visyachii_razdelitel.csv"
printf '\342\345\361\n1\n2\n' > "$PAPKA/windows_1251.csv"
printf 'weight\n1\n\n-2\n' > "$PAPKA/minus_v_chetvertoi_stroke.csv"
printf '1,2\n3,4\n' > "$PAPKA/dva_stolbtsa.csv"
printf 'weight\n1\nabc\n' > "$PAPKA/ne_chislo.csv"
printf 'weight\n' > "$PAPKA/tolko_zagolovok.csv"
printf '1\n-2\n' > "$PAPKA/otritsatelnyi.csv"

echo "Обязательные проверки из задания"
proverit "надежные веса дают код 0" 0 "Веса надежны" "$PAPKA/nadezhnye.csv" --threshold 0.5
proverit "ESS надежных весов равен 25 / 5.1" 0 "ESS: 4.9020" "$PAPKA/nadezhnye.csv" --threshold 0.5
proverit "вырожденные веса дают код 1" 1 "Веса ненадежны" "$PAPKA/vyrozhdennye.csv"
proverit "без --threshold берется порог 0.5" 1 "Порог: 0.5" "$PAPKA/vyrozhdennye.csv"

echo "Формат файла"
proverit "заголовок и пустая строка пропускаются" 1 "Число наблюдений: 3" \
    "$PAPKA/s_zagolovkom.csv" --threshold 0.6 --podrobno
proverit "файл русского Excel читается с флагом" 0 "Веса надежны" \
    "$PAPKA/excel_ru.csv" --desyatichnaya-zapyataya
proverit "файл русского Excel без флага дает подсказку" 2 "--desyatichnaya-zapyataya" "$PAPKA/excel_ru.csv"
proverit "число с запятой без флага дает подсказку" 2 "--desyatichnaya-zapyataya" \
    "$PAPKA/chislo_s_zapyatoi.csv"
proverit "висячий разделитель не считается столбцом" 0 "Веса надежны" "$PAPKA/visyachii_razdelitel.csv"
proverit "файл не в UTF-8 отклоняется" 2 "UTF-8" "$PAPKA/windows_1251.csv"
proverit "ошибка называет строку файла" 2 "(строка 4 файла" "$PAPKA/minus_v_chetvertoi_stroke.csv"

echo "Вывод"
proverit "подробная сводка о доминирующих наблюдениях" 1 "Наблюдений, несущих 50% суммарного веса: 1 из 3" \
    "$PAPKA/s_zagolovkom.csv" --threshold 0.6 --podrobno
proverit "порог с десятичной запятой" 0 "Порог: 0.7" "$PAPKA/nadezhnye.csv" --threshold 0,7
proverit_json "JSON без лишних строк" 1 "\"reliable\": false" "$PAPKA/vyrozhdennye.csv" --json
proverit_json "JSON с подробной сводкой" 1 "\"podrobnosti\"" "$PAPKA/vyrozhdennye.csv" --json --podrobno
proverit "справка --help" 0 "input.csv" --help
proverit "версия --version" 0 "essdiag " --version

echo "Ошибки ввода"
proverit "порог больше 1" 2 "порог должен лежать в отрезке" "$PAPKA/nadezhnye.csv" --threshold 1.5
proverit "порог не число" 2 "порог должен быть числом" "$PAPKA/nadezhnye.csv" --threshold polovina
proverit "два столбца" 2 "ожидался один столбец" "$PAPKA/dva_stolbtsa.csv"
proverit "нечисловое значение не в первой строке" 2 "не является записью числа" "$PAPKA/ne_chislo.csv"
proverit "в файле только заголовок" 2 "массив весов пуст" "$PAPKA/tolko_zagolovok.csv"
proverit "отрицательный вес" 2 "отрицательными" "$PAPKA/otritsatelnyi.csv"
proverit "файла нет" 2 "файл не найден" "$PAPKA/net.csv"
proverit "папка вместо файла" 2 "файл не найден" "$PAPKA"

echo
echo "Пройдено проверок: $PROIDENO, провалено: $PROVALENO"
if [ "$PROVALENO" -ne 0 ]; then
    exit 1
fi
echo "Весы откалиброваны, essdiag взвешивает честно."
