"""Small fail-closed lexical checks; not a substitute for source/human review."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

_DIGITS = dict(zip("零一二三四五六七八九", range(10))) | {"〇": 0, "两": 2, "俩": 2}
_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "亿": 100000000}
_NUM = r"(?:[-+]?\d[\d,]*(?:\.\d+)?(?:亿|万)?|[零〇一二两俩三四五六七八九十百千万亿]+(?:点[零〇一二三四五六七八九]+)?)"
_UNITS_TEXT = r"%|美元|人民币|欧元|英镑|元|块|倍|个(?:输入|输出|缓存|token|令牌|词元|用户|任务|样本)?|tokens?|milliseconds?|ms|seconds?|秒|分钟|小时|次|件|条|张|岁|人|字节|kb|mb|gb"
_TOKEN = re.compile(
    rf"(?P<pre>百分之|[$€£¥]|USD\s*|CNY\s*|RMB\s*|EUR\s*|GBP\s*)\s*(?P<leading>{_NUM})"
    rf"|(?P<trailing>{_NUM})\s*(?P<unit>{_UNITS_TEXT}|USD|CNY|RMB|EUR|GBP|[×x])"
    r"|(?P<plain>\b\d[\d,]{2,}(?:\.\d+)?\b)", re.I)
_KEY = re.compile(_NUM)
_CURRENCY = {
    "usd": r"\$|\busd\b|美元|美金",
    "cny": r"¥|\bcny\b|\brmb\b|人民币|(?<![美欧日])元|块",
    "eur": r"€|\beur\b|欧元",
    "gbp": r"£|\bgbp\b|英镑",
}
_SCOPE = {
    "input": r"\binput\b|输入",
    "output": r"\boutput\b|输出",
    "cached": r"\bcach(?:e|ed)\b|缓存",
    "estimate": r"\bestimat(?:e|ed|ion)\b|\btheoretical\b|估算|理论|预计",
    "observed": r"\bobserved\b|\bactual(?:ly)? paid\b|\bmeasured\b|实测|实际(?:支付|花费|扣费)",
    "subscription": r"\bsubscription\b|\bper month\b|订阅|包月|每月",
    "list-price": r"\b(?:price|rate) card\b|\bpublished (?:list )?(?:price|rate)\b|标价|价目|公布(?:价|费率)",
}
_NAMED_SCOPE = re.compile(
    r"(?<![\w-])(?:gpt[- ]?\d[\w.-]*|o\d+(?:[- ](?:mini|pro))?|"
    r"(?:deepseek|gemini|claude|llama|qwen)(?:[- ](?:\d[\w.-]*|[rv]\d[\w.-]*|opus|sonnet|haiku|flash|pro))+|"
    r"(?:free|plus|pro|enterprise|team|business|family) (?:tier|plan)|"
    r"(?:免费版|专业版|企业版|团队版|普通版))", re.I)


def _named_scope(text):
    return {re.sub(r"[- ]+", "-", part.casefold()) for part in _NAMED_SCOPE.findall(text)}


_DENOMINATOR = re.compile(
    r"(?:\bper\s+|/\s*|每\s*)(?P<n>[\d,.]+\s*(?:[kmb]\b|thousand\b|million\b|billion\b|万|亿)?|"
    r"thousand\b|million\b|billion\b|[零〇一二两俩三四五六七八九十百千万亿]+)?"
    r"\s*(?:个\s*)?(?:(?:input|output|cached)\s+|输入|输出|缓存)?\s*(?P<u>tokens?\b|令牌|词元|用户|样本|tasks?\b|requests?\b|次|月)", re.I)


def normalize(text) -> str:
    return unicodedata.normalize("NFKC", str(text or "")).strip()


def _number(text: str) -> Decimal:
    text = normalize(text).replace(",", "")
    if not text:
        raise ValueError("empty quantity")
    if text[0] in "0123456789+-":
        scale = _UNITS.get(text[-1], 1) if text[-1] in "万亿" else 1
        return Decimal(text[:-1] if scale != 1 else text) * scale
    integer, _, frac = text.partition("点")
    if all(c in _DIGITS for c in integer):
        value = int("".join(str(_DIGITS[c]) for c in integer))
    else:
        total = group = digit = 0
        for c in integer:
            if c in _DIGITS:
                digit = _DIGITS[c]
            elif _UNITS[c] < 10000:
                group += (digit or 1) * _UNITS[c]
                digit = 0
            else:
                total = (total + group + digit) * _UNITS[c] if c == "亿" else total + (group + digit or 1) * _UNITS[c]
                group = digit = 0
        value = total + group + digit
    return Decimal(str(value) + ("." + "".join(str(_DIGITS[c]) for c in frac) if frac else ""))


def core(text) -> str:
    match = _KEY.search(normalize(text))
    return format(_number(match[0]).normalize(), "f") if match else ""


def tokens(text):
    normalized = normalize(text)
    denominators = [m.span() for m in _DENOMINATOR.finditer(normalized)]
    for match in _TOKEN.finditer(normalized):
        if any(a <= match.start() < b for a, b in denominators):
            continue
        amount = match.group("leading") or match.group("trailing") or match.group("plain")
        # A bare calendar year is context; a quantity such as 2026 元 is not.
        if match.group("plain") and len(amount) == 4 and "1900" <= amount <= "2099":
            continue
        yield match[0], core(amount)


def _flags(patterns, text):
    return {name for name, pattern in patterns.items() if re.search(pattern, text, re.I)}


def _rates(text):
    aliases = {"million": 1000000, "m": 1000000, "thousand": 1000, "k": 1000, "billion": 1000000000, "b": 1000000000,
               "token": "token", "tokens": "token", "令牌": "token", "词元": "token", "tasks": "task", "requests": "request"}
    rates = set()
    for match in _DENOMINATOR.finditer(text):
        raw = (match.group("n") or "").replace(" ", "").lower()
        if raw in aliases:
            amount = Decimal(aliases[raw])
        elif m := re.fullmatch(r"([\d.,]+)(thousand|million|billion|[kmb])", raw):
            amount = Decimal(m[1].replace(",", "")) * aliases[m[2]]
        elif raw:
            amount = _number(raw)
        else:
            amount = Decimal(1)
        u = match.group("u").lower()
        rates.add((amount, aliases.get(u, u)))
    return rates


def _percent(text):
    return "%" in text or "百分之" in text


def labels_estimate(fact, statements):
    return ("estimate" in _flags(_SCOPE, str(fact.get("basis") or ""))
            and all("estimate" in _flags(_SCOPE, line) and "observed" not in _flags(_SCOPE, line)
                    for line in statements))


def supports_direct(fact, quote, statements):
    """The exact captured quote must agree with each displayed quantity context."""
    quote = normalize(quote)
    proposal = normalize(" ".join(str(fact.get(k) or "") for k in ("text", "unit", "basis")))
    value = core(fact["text"])
    reported = {val for _, val in tokens(quote)}
    if not value or (reported != {value} if reported else
                     value not in {core(m[0]) for m in _KEY.finditer(quote)}):
        return False
    currencies = _flags(_CURRENCY, quote)
    rates = _rates(quote)
    context = _flags(_SCOPE, quote)
    names = _named_scope(quote)
    if _named_scope(proposal) - names:
        return False
    if _flags(_CURRENCY, proposal) != currencies or _rates(proposal) != rates or _flags(_SCOPE, proposal) != context:
        return False
    if len(currencies) > 1 or len(rates) > 1 or _percent(proposal) != _percent(quote):
        return False
    for line in statements:
        line = normalize(line)
        # Phrasing can omit output/input in a prose shorthand, but may not
        # substitute another rate, currency, or kind of evidence.
        if (value not in {v for _, v in tokens(line)} or _flags(_CURRENCY, line) != currencies
                or _rates(line) != rates or _percent(line) != _percent(quote)
                or _named_scope(line) != names
                or not _flags(_SCOPE, line) <= context):
            return False
    return True
