"""Unit normalization for the TTS Proxy integration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from .const import (
    CONF_NUMBER_ALLOW_GROUPED_NUMBERS,
    CONF_NUMBER_SPELLOUT_LANGUAGE,
    CONF_OUTPUT_LANGUAGE,
    CONF_UNIT_LOCALE,
    CONF_UNIT_NORMALIZER_ENABLED,
)
from .numeric_text import (
    ParsedNumericText,
    has_numeric_prefix_boundary,
    looks_like_ambiguous_grouped_number,
    numeric_text_re,
    parse_numeric_text,
)

_CURATED_UNIT_LOCALES = (
    "de",
    "de-AT",
    "de-CH",
    "de-DE",
    "en",
    "en-AU",
    "en-CA",
    "en-GB",
    "en-IE",
    "en-NZ",
    "en-US",
    "en-ZA",
    "fr",
    "fr-BE",
    "fr-CA",
    "fr-CH",
    "fr-FR",
    "fr-LU",
)
_GENERIC_UNIT_LOCALES = (
    "es",
    "es-ES",
    "it",
    "it-IT",
    "nl",
    "nl-NL",
    "pl",
    "pl-PL",
    "pt",
    "pt-BR",
    "pt-PT",
    "ru",
    "ru-RU",
    "tr",
    "tr-TR",
)


@dataclass(frozen=True, slots=True)
class UnitAlias:
    """A supported written unit alias."""

    text: str
    key: str
    ignore_case: bool = True
    language: str = ""


@dataclass(frozen=True, slots=True)
class UnitForms:
    """Spoken unit forms for singular and plural numeric values."""

    singular: str
    plural: str | None = None

    def for_singular(self, singular: bool) -> str:
        """Return the form for a numeric text."""
        if singular:
            return self.singular
        return self.plural or self.singular


_UNIT_ALIASES = (
    UnitAlias("Mbit/s", "megabit_per_second"),
    UnitAlias("km/h", "kilometer_per_hour"),
    UnitAlias("kmh", "kilometer_per_hour"),
    UnitAlias("kWh", "kilowatt_hour"),
    UnitAlias("hPa", "hectopascal"),
    UnitAlias("mbar", "millibar"),
    UnitAlias("m/s", "meter_per_second"),
    UnitAlias("mA", "milliampere"),
    UnitAlias("Wh", "watt_hour"),
    UnitAlias("kW", "kilowatt"),
    UnitAlias("KB", "kilobyte"),
    UnitAlias("MB", "megabyte"),
    UnitAlias("GB", "gigabyte"),
    UnitAlias("°C", "celsius"),
    UnitAlias("°F", "fahrenheit"),
    UnitAlias("bar", "bar"),
    UnitAlias("km", "kilometer"),
    UnitAlias("lx", "lux"),
    UnitAlias("lm", "lumen"),
    UnitAlias("W", "watt"),
    UnitAlias("V", "volt", ignore_case=False),
    UnitAlias("A", "ampere", ignore_case=False),
    UnitAlias("B", "byte", ignore_case=False),
    UnitAlias("%", "percent", ignore_case=False),
    # French byte symbols are case-sensitive so `mo` or `go` stay ordinary words.
    UnitAlias("Ko", "kilobyte", ignore_case=False, language="fr"),
    UnitAlias("Mo", "megabyte", ignore_case=False, language="fr"),
    UnitAlias("Go", "gigabyte", ignore_case=False, language="fr"),
)


def _unit_alias_pattern(alias: UnitAlias) -> str:
    """Return the regex pattern for one unit alias."""
    escaped = re.escape(alias.text)
    if alias.ignore_case:
        return f"(?i:{escaped})"
    return escaped


@dataclass(frozen=True, slots=True)
class _UnitMatcher:
    """Compiled unit detection for one set of written unit aliases."""

    unit_re: re.Pattern[str]
    grouped_unit_re: re.Pattern[str]
    exact_aliases: dict[str, str]
    casefold_aliases: dict[str, str]

    def key(self, unit_text: str) -> str | None:
        """Return the canonical unit key for written unit text."""
        return self.exact_aliases.get(unit_text) or self.casefold_aliases.get(
            unit_text.casefold()
        )


def _build_unit_matcher(aliases: tuple[UnitAlias, ...]) -> _UnitMatcher:
    """Compile the number-plus-unit regexes and lookup tables for aliases."""
    unit_pattern = "|".join(
        _unit_alias_pattern(alias)
        for alias in sorted(aliases, key=lambda alias: len(alias.text), reverse=True)
    )

    def compile_unit_re(allow_grouped_numbers: bool) -> re.Pattern[str]:
        number = numeric_text_re(allow_grouped_numbers=allow_grouped_numbers).pattern
        return re.compile(
            rf"(?P<number>{number})\s*(?P<unit>{unit_pattern})(?![\w/])"
        )

    return _UnitMatcher(
        unit_re=compile_unit_re(False),
        grouped_unit_re=compile_unit_re(True),
        exact_aliases={alias.text: alias.key for alias in aliases},
        casefold_aliases={
            alias.text.casefold(): alias.key for alias in aliases if alias.ignore_case
        },
    )


_SHARED_UNIT_ALIASES = tuple(alias for alias in _UNIT_ALIASES if not alias.language)
_DEFAULT_UNIT_MATCHER = _build_unit_matcher(_SHARED_UNIT_ALIASES)
_LANGUAGE_UNIT_MATCHERS = {
    language: _build_unit_matcher(
        (
            *_SHARED_UNIT_ALIASES,
            *(alias for alias in _UNIT_ALIASES if alias.language == language),
        )
    )
    for language in {alias.language for alias in _UNIT_ALIASES if alias.language}
}

_GERMAN_UNIT_FORMS = {
    "percent": UnitForms("Prozent"),
    "watt": UnitForms("Watt"),
    "kilowatt": UnitForms("Kilowatt"),
    "watt_hour": UnitForms("Wattstunde", "Wattstunden"),
    "kilowatt_hour": UnitForms("Kilowattstunde", "Kilowattstunden"),
    "volt": UnitForms("Volt"),
    "ampere": UnitForms("Ampere"),
    "milliampere": UnitForms("Milliampere"),
    "kilometer": UnitForms("Kilometer"),
    "kilometer_per_hour": UnitForms("Kilometer pro Stunde"),
    "meter_per_second": UnitForms("Meter pro Sekunde"),
    "hectopascal": UnitForms("Hektopascal"),
    "millibar": UnitForms("Millibar"),
    "bar": UnitForms("Bar"),
    "lux": UnitForms("Lux"),
    "lumen": UnitForms("Lumen"),
    "byte": UnitForms("Byte"),
    "kilobyte": UnitForms("Kilobyte"),
    "megabyte": UnitForms("Megabyte"),
    "gigabyte": UnitForms("Gigabyte"),
    "megabit_per_second": UnitForms("Megabit pro Sekunde"),
}
_ENGLISH_UNIT_FORMS = {
    "percent": UnitForms("percent"),
    "watt": UnitForms("watt", "watts"),
    "kilowatt": UnitForms("kilowatt", "kilowatts"),
    "watt_hour": UnitForms("watt hour", "watt hours"),
    "kilowatt_hour": UnitForms("kilowatt hour", "kilowatt hours"),
    "volt": UnitForms("volt", "volts"),
    "ampere": UnitForms("ampere", "amperes"),
    "milliampere": UnitForms("milliampere", "milliamperes"),
    "kilometer": UnitForms("kilometer", "kilometers"),
    "kilometer_per_hour": UnitForms("kilometer per hour", "kilometers per hour"),
    "meter_per_second": UnitForms("meter per second", "meters per second"),
    "hectopascal": UnitForms("hectopascal", "hectopascals"),
    "millibar": UnitForms("millibar", "millibars"),
    "bar": UnitForms("bar", "bars"),
    "lux": UnitForms("lux"),
    "lumen": UnitForms("lumen", "lumens"),
    "byte": UnitForms("byte", "bytes"),
    "kilobyte": UnitForms("kilobyte", "kilobytes"),
    "megabyte": UnitForms("megabyte", "megabytes"),
    "gigabyte": UnitForms("gigabyte", "gigabytes"),
    "megabit_per_second": UnitForms("megabit per second", "megabits per second"),
}
_FRENCH_UNIT_FORMS = {
    "percent": UnitForms("pour cent"),
    "watt": UnitForms("watt", "watts"),
    "kilowatt": UnitForms("kilowatt", "kilowatts"),
    "watt_hour": UnitForms("wattheure", "wattheures"),
    "kilowatt_hour": UnitForms("kilowattheure", "kilowattheures"),
    "volt": UnitForms("volt", "volts"),
    "ampere": UnitForms("ampère", "ampères"),
    "milliampere": UnitForms("milliampère", "milliampères"),
    "kilometer": UnitForms("kilomètre", "kilomètres"),
    "kilometer_per_hour": UnitForms("kilomètre par heure", "kilomètres par heure"),
    "meter_per_second": UnitForms("mètre par seconde", "mètres par seconde"),
    "hectopascal": UnitForms("hectopascal", "hectopascals"),
    "millibar": UnitForms("millibar", "millibars"),
    "bar": UnitForms("bar", "bars"),
    "lux": UnitForms("lux"),
    "lumen": UnitForms("lumen", "lumens"),
    "byte": UnitForms("octet", "octets"),
    "kilobyte": UnitForms("kilooctet", "kilooctets"),
    "megabyte": UnitForms("mégaoctet", "mégaoctets"),
    "gigabyte": UnitForms("gigaoctet", "gigaoctets"),
    "megabit_per_second": UnitForms("mégabit par seconde", "mégabits par seconde"),
}
_UNIT_FORMS_BY_LANGUAGE = {
    "de": _GERMAN_UNIT_FORMS,
    "en": _ENGLISH_UNIT_FORMS,
    "fr": _FRENCH_UNIT_FORMS,
}
_GENERIC_UNIT_FORMS = _ENGLISH_UNIT_FORMS


class UnitNormalizationError(ValueError):
    """Raised when Unit Normalizer configuration is invalid."""


@dataclass(frozen=True, slots=True)
class UnitNormalizer:
    """A configured Unit Normalizer."""

    enabled: bool = False
    locale: str = ""
    allow_grouped_numbers: bool = False
    number_locale_hint: str = ""

    def normalize(self, text: str) -> str:
        """Replace supported unit symbols with spoken unit text."""
        if not self.enabled or not self.locale:
            return text

        matcher = _unit_matcher(self.locale)
        unit_re = (
            matcher.grouped_unit_re if self.allow_grouped_numbers else matcher.unit_re
        )
        return unit_re.sub(self._replace_match, text)

    def _replace_match(self, match: re.Match[str]) -> str:
        """Replace one eligible number-plus-unit match."""
        number_text = match.group("number")
        unit_text = match.group("unit")
        if not has_numeric_prefix_boundary(match.string, match.start("number")):
            return match.group(0)
        if (
            not self.allow_grouped_numbers
            and looks_like_ambiguous_grouped_number(number_text)
        ):
            return match.group(0)

        parsed = parse_numeric_text(
            number_text,
            allow_grouped_numbers=self.allow_grouped_numbers,
            locale_hint=self.number_locale_hint or self.locale,
        )
        if parsed is None:
            return match.group(0)

        unit_key = _unit_matcher(self.locale).key(unit_text)
        if unit_key is None:
            return match.group(0)

        return f"{number_text} {_unit_spoken_text(unit_key, self.locale, parsed)}"


def parse_unit_normalizer(raw_config: Mapping[str, Any]) -> UnitNormalizer:
    """Parse Unit Normalizer configuration."""
    output_language = str(raw_config.get(CONF_OUTPUT_LANGUAGE, "") or "")
    locale = _normalize_locale(
        str(raw_config.get(CONF_UNIT_LOCALE) or default_unit_locale(output_language))
    )
    enabled = bool(raw_config.get(CONF_UNIT_NORMALIZER_ENABLED, False))
    if enabled and not locale:
        raise UnitNormalizationError("Unit Locale is required")
    number_language = str(raw_config.get(CONF_NUMBER_SPELLOUT_LANGUAGE, "") or "")
    return UnitNormalizer(
        enabled=enabled,
        locale=locale,
        allow_grouped_numbers=bool(
            raw_config.get(CONF_NUMBER_ALLOW_GROUPED_NUMBERS, False)
        ),
        number_locale_hint=_numeric_locale_hint(
            number_language,
            locale,
            output_language,
        ),
    )


def default_unit_locale(output_language: str = "") -> str:
    """Return the best Unit Locale default."""
    return _normalize_locale(output_language)


def supported_unit_locales(output_languages: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Return Unit Locales offered in the config flow."""
    locales = {
        *_CURATED_UNIT_LOCALES,
        *_GENERIC_UNIT_LOCALES,
        *(
            normalized
            for output_language in output_languages
            if (normalized := _normalize_locale(output_language))
        ),
    }
    return tuple(sorted(locales))


def _unit_spoken_text(
    unit_key: str,
    locale: str,
    parsed_number: ParsedNumericText,
) -> str:
    """Return spoken text for one unit symbol."""
    language = _language_from_locale(locale)
    singular = (
        _is_french_singular(parsed_number)
        if language == "fr"
        else _is_singular(parsed_number)
    )

    if unit_key == "celsius":
        if language == "de":
            return "Grad"
        if language == "fr":
            return _french_degree_word(singular)
        if language == "en" and _normal_temperature_scale(locale) == "celsius":
            return _degree_word(singular)
        return f"{_degree_word(singular)} Celsius"
    if unit_key == "fahrenheit":
        if language == "de":
            return "Grad Fahrenheit"
        if language == "fr":
            return f"{_french_degree_word(singular)} Fahrenheit"
        if language == "en" and _normal_temperature_scale(locale) == "fahrenheit":
            return _degree_word(singular)
        return f"{_degree_word(singular)} Fahrenheit"

    forms = _unit_forms_for_locale(locale).get(unit_key)
    if forms is None:
        return unit_key
    return forms.for_singular(singular)


def _unit_forms_for_locale(locale: str) -> dict[str, UnitForms]:
    """Return spoken unit forms for a locale."""
    return _UNIT_FORMS_BY_LANGUAGE.get(
        _language_from_locale(locale),
        _GENERIC_UNIT_FORMS,
    )


def _unit_matcher(locale: str) -> _UnitMatcher:
    """Return unit detection including the locale's language-specific aliases."""
    return _LANGUAGE_UNIT_MATCHERS.get(
        _language_from_locale(locale),
        _DEFAULT_UNIT_MATCHER,
    )


def _degree_word(singular: bool) -> str:
    """Return singular or plural English degree text."""
    return "degree" if singular else "degrees"


def _french_degree_word(singular: bool) -> str:
    """Return singular or plural French degree text."""
    return "degré" if singular else "degrés"


def _normal_temperature_scale(locale: str) -> str:
    """Return the locale's everyday temperature scale."""
    return "fahrenheit" if _normalize_locale(locale) == "en-US" else "celsius"


def _is_singular(parsed_number: ParsedNumericText) -> bool:
    """Return if the numeric text has singular unit value."""
    if parsed_number.value is None:
        return False
    try:
        return abs(Decimal(str(parsed_number.value))) == Decimal(1)
    except InvalidOperation:
        return False


def _is_french_singular(parsed_number: ParsedNumericText) -> bool:
    """Return if French grammar keeps the unit singular (absolute value below 2)."""
    if parsed_number.value is None:
        return False
    try:
        return abs(Decimal(str(parsed_number.value))) < 2
    except InvalidOperation:
        return False


def _numeric_locale_hint(
    number_language: str,
    unit_locale: str,
    output_language: str,
) -> str:
    """Return the best locale hint for ambiguous grouped numbers."""
    return (
        str(number_language or "").strip()
        or str(unit_locale or "").strip()
        or str(output_language or "").strip()
    )


def _language_from_locale(locale: str) -> str:
    """Return the language part of a locale."""
    return _normalize_locale(locale).split("-", 1)[0]


def _normalize_locale(locale: str) -> str:
    """Return a normalized locale string."""
    parts = [part for part in str(locale or "").replace("_", "-").split("-") if part]
    if not parts:
        return ""
    language = parts[0].lower()
    if len(parts) == 1:
        return language
    return "-".join(
        [
            language,
            *(part.upper() if len(part) == 2 else part for part in parts[1:]),
        ]
    )
