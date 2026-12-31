"""Brings words from a script and from speech recognition to one comparable form."""
import re

from num2words import num2words

# Russian numerals change with case: the script says "ста восьми", recognition prints "108", which reads
# back as "сто восемь". Every form is mapped to the basic one. The table covers the common cases only.
_RU_NUM_CANON: dict[str, str] = {}


def _add_num(canon: str, *forms: str) -> None:
    _RU_NUM_CANON[canon] = canon
    for f in forms:
        _RU_NUM_CANON[f] = canon


_add_num("ноль", "нуля", "нулю", "нулём", "нуле")
_add_num("один", "одного", "одному", "одним", "одном", "одна", "одной", "одну", "одно")
_add_num("два", "двух", "двум", "двумя", "две")
_add_num("три", "трёх", "трем", "трём", "тремя", "трех")
_add_num("четыре", "четырёх", "четырех", "четырем", "четырём", "четырьмя")
_add_num("пять", "пяти", "пятью")
_add_num("шесть", "шести", "шестью")
_add_num("семь", "семи", "семью")
_add_num("восемь", "восьми", "восемью")
_add_num("девять", "девяти", "девятью")
_add_num("десять", "десяти", "десятью")
_add_num("одиннадцать", "одиннадцати", "одиннадцатью")
_add_num("двенадцать", "двенадцати", "двенадцатью")
_add_num("тринадцать", "тринадцати", "тринадцатью")
_add_num("четырнадцать", "четырнадцати", "четырнадцатью")
_add_num("пятнадцать", "пятнадцати", "пятнадцатью")
_add_num("шестнадцать", "шестнадцати", "шестнадцатью")
_add_num("семнадцать", "семнадцати", "семнадцатью")
_add_num("восемнадцать", "восемнадцати", "восемнадцатью")
_add_num("девятнадцать", "девятнадцати", "девятнадцатью")
_add_num("двадцать", "двадцати", "двадцатью")
_add_num("тридцать", "тридцати", "тридцатью")
_add_num("сорок", "сорока")
_add_num("пятьдесят", "пятидесяти", "пятьюдесятью")
_add_num("шестьдесят", "шестидесяти", "шестьюдесятью")
_add_num("семьдесят", "семидесяти", "семьюдесятью")
_add_num("восемьдесят", "восьмидесяти", "восемьюдесятью")
_add_num("девяносто", "девяноста")
_add_num("сто", "ста")
_add_num("двести", "двухсот", "двумстам", "двумястами")
_add_num("триста", "трехсот", "трёхсот", "тремстам", "тремястами")
_add_num("четыреста", "четырехсот", "четырёхсот", "четыремстам", "четырьмястами")
_add_num("пятьсот", "пятисот", "пятистам", "пятьюстами")
_add_num("шестьсот", "шестисот", "шестистам", "шестьюстами")
_add_num("семьсот", "семисот", "семистам", "семьюстами")
_add_num("восемьсот", "восьмисот", "восьмистам", "восемьюстами")
_add_num("девятьсот", "девятисот", "девятистам", "девятьюстами")
_add_num("тысяча", "тысячи", "тысяч", "тысяче", "тысячей", "тысячу")
_add_num("миллион", "миллиона", "миллиону", "миллионом", "миллионе", "миллионов")


def norm_words(text: str, lang: str) -> list[str]:
    """Lower case, no punctuation, no "+" stress marks, numbers spelled out: "25" gives "twenty", "five".

    Both alphabets are kept for both languages: a piece of English inside a Russian phrase is exactly
    the kind of leak this tool looks for.
    """
    text = text.lower().replace("ё", "е").replace("+", "").replace("’", "'")
    text = re.sub(r"[^a-zа-я0-9 '-]", " ", text)
    out: list[str] = []
    for raw in text.replace("-", " ").split():
        for part in re.findall(r"\d+|\D+", raw.replace("'", "")):  # recognition is careless with apostrophes
            if part.isdigit():
                spelled = re.split(r"[\s-]+", num2words(int(part), lang=lang).replace("ё", "е"))
                out.extend(w.strip(",") for w in spelled if w.strip(","))
            else:
                out.append(_RU_NUM_CANON.get(part, part) if lang == "ru" else part)
    return out
