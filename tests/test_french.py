"""Tests for curated French text processing and translations."""

from __future__ import annotations

import importlib.util
import json
import unittest
from collections.abc import AsyncGenerator
from pathlib import Path
from unittest.mock import patch

from custom_components.tts_proxy.const import (
    CONF_DATE_NORMALIZER_ENABLED,
    CONF_DATE_RENDERER,
    CONF_NUMBER_ALLOW_GROUPED_NUMBERS,
    CONF_NUMBER_NORMALIZER_ENABLED,
    CONF_NUMBER_SPELLOUT_LANGUAGE,
    CONF_OUTPUT_LANGUAGE,
    CONF_TIME_DURATIONS_ENABLED,
    CONF_TIME_NORMALIZER_ENABLED,
    CONF_UNIT_NORMALIZER_ENABLED,
    DATE_INPUT_FORMAT_DMY_DOT,
    DATE_INPUT_FORMAT_DMY_SLASH,
    DATE_INPUT_FORMAT_MDY_SLASH,
    DATE_INPUT_FORMAT_YMD_DASH,
    DATE_RENDERER_CURATED,
    EMOJI_HANDLING_REMOVE,
    EMOJI_HANDLING_SPELLOUT,
    PLACEMENT_LINE_START,
    PLACEMENT_MESSAGE_START,
    PLACEMENT_SENTENCE_START,
    RULE_CASE_SENSITIVE,
    RULE_CONDITION_ENTITY,
    RULE_CONDITION_MAX_AGE,
    RULE_CONDITION_STATE,
    RULE_DISABLED,
    RULE_FIND,
    RULE_MODE,
    RULE_MODE_INSERT,
    RULE_MODE_LITERAL,
    RULE_MODE_REGEX,
    RULE_NAME,
    RULE_PLACEMENTS,
    RULE_REPLACE,
)
from custom_components.tts_proxy.date_normalizer import (
    DateNormalizer,
    default_date_input_formats,
    default_date_renderer,
    parse_date_normalizer,
    supported_date_input_formats,
    supported_date_renderers,
)
from custom_components.tts_proxy.french_number_words import speakable_number_words
from custom_components.tts_proxy.normalizer import NumberNormalizer, normalize_stream
from custom_components.tts_proxy.time_normalizer import (
    TimeNormalizer,
    default_time_locale,
    supported_time_locales,
)
from custom_components.tts_proxy.unit_normalizer import (
    UnitNormalizer,
    supported_unit_locales,
)

HAS_NUM2WORDS = importlib.util.find_spec("num2words") is not None
COMPONENT_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "tts_proxy"

_FRENCH_CARDINALS = {
    -1: "moins un",
    0: "zéro",
    1: "un",
    2: "deux",
    3: "trois",
    5: "cinq",
    7: "sept",
    8: "huit",
    9: "neuf",
    12: "douze",
    13: "treize",
    14: "quatorze",
    15: "quinze",
    17: "dix-sept",
    21: "vingt et un",
    25: "vingt-cinq",
    30: "trente",
    40: "quarante",
    75: "soixante-quinze",
    1234: "mille deux cent trente-quatre",
    1500: "mille cinq cents",
    1981: "mille neuf cent quatre-vingt-un",
    2026: "deux mille vingt-six",
}
_FRENCH_ORDINALS = {
    1: "premier",
    2: "deuxième",
    3: "troisième",
    21: "vingt et unième",
}


def _fake_french_date_number(value: int, language: str, purpose: str) -> str:
    """Return French spellout values used by Date Normalizer tests."""
    assert language == "fr"
    if purpose == "ordinal":
        return _FRENCH_ORDINALS[value]
    return _FRENCH_CARDINALS[value]


def _fake_french_time_number(value: int, language: str, _purpose: str) -> str:
    """Return French spellout values used by Time Normalizer tests."""
    assert language == "fr"
    return _FRENCH_CARDINALS[value]


def _fake_french_number(value: int | str, language: str) -> str:
    """Return French cardinal values used by Number Normalizer tests."""
    assert language.startswith("fr")
    return _FRENCH_CARDINALS[int(value)]


def _fake_french_ordinal(value: int | str, language: str) -> str:
    """Return French ordinal values used by Number Normalizer tests."""
    assert language.startswith("fr")
    return _FRENCH_ORDINALS[int(value)]


def _date_normalizer(locale: str = "fr-FR", **kwargs) -> DateNormalizer:
    """Return an enabled fake French Date Normalizer."""
    return DateNormalizer(
        enabled=True,
        locale=locale,
        renderer=DATE_RENDERER_CURATED,
        input_formats=default_date_input_formats(locale),
        converter=_fake_french_date_number,
        **kwargs,
    )


def _time_normalizer(**kwargs) -> TimeNormalizer:
    """Return an enabled fake French Time Normalizer."""
    return TimeNormalizer(
        enabled=True,
        locale="fr-FR",
        converter=_fake_french_time_number,
        **kwargs,
    )


def _number_normalizer(language: str = "fr", **kwargs) -> NumberNormalizer:
    """Return an enabled fake French Number Normalizer."""
    return NumberNormalizer(
        enabled=True,
        language=language,
        converter=_fake_french_number,
        ordinal_converter=_fake_french_ordinal,
        **kwargs,
    )


async def _chunks(values: list[str]) -> AsyncGenerator[str]:
    """Yield streamed text chunks."""
    for value in values:
        yield value


class FrenchDateNormalizerTests(unittest.TestCase):
    """Curated French Date Renderer behavior."""

    def test_first_day_is_ordinal_and_other_days_are_cardinal(self) -> None:
        self.assertEqual(
            _date_normalizer().normalize(
                "Le 1er mai 2026, le 12/03/2026, le 14/07 et le 2026-12-21."
            ),
            "Le premier mai deux mille vingt-six, le douze mars deux mille "
            "vingt-six, le quatorze juillet et le vingt et un décembre deux mille "
            "vingt-six.",
        )

    def test_month_names_accept_missing_accents_and_guillemets(self) -> None:
        self.assertEqual(
            _date_normalizer().normalize(
                "« 25 décembre » et 2 fevrier 1981, 1ᵉʳ aout."
            ),
            "« vingt-cinq décembre » et deux février mille neuf cent quatre-vingt-un, "
            "premier août.",
        )

    def test_first_day_suffix_is_only_valid_for_french_day_one(self) -> None:
        self.assertEqual(_date_normalizer().normalize("Le 2er mai."), "Le 2er mai.")
        german = DateNormalizer(
            enabled=True,
            locale="de-DE",
            input_formats=default_date_input_formats("de-DE"),
            converter=_fake_french_date_number,
        )
        self.assertEqual(german.normalize("Am 1er Mai."), "Am 1er Mai.")

    def test_standalone_years_skip_french_identifier_and_unit_words(self) -> None:
        normalizer = _date_normalizer(standalone_years_enabled=True)

        self.assertEqual(
            normalizer.normalize(
                "Erreur 2026, modèle 2026, réf 2026, 2026 degrés, en 1981."
            ),
            "Erreur 2026, modèle 2026, réf 2026, 2026 degrés, "
            "en mille neuf cent quatre-vingt-un.",
        )

    def test_regional_defaults(self) -> None:
        self.assertEqual(default_date_renderer("fr-FR"), DATE_RENDERER_CURATED)
        self.assertIn(DATE_INPUT_FORMAT_DMY_SLASH, default_date_input_formats("fr-FR"))
        self.assertNotIn(
            DATE_INPUT_FORMAT_MDY_SLASH, default_date_input_formats("fr-FR")
        )
        self.assertNotIn(
            DATE_INPUT_FORMAT_DMY_SLASH, default_date_input_formats("fr-CA")
        )
        self.assertEqual(
            default_date_input_formats("fr-CA")[0], DATE_INPUT_FORMAT_YMD_DASH
        )
        self.assertIn(DATE_INPUT_FORMAT_DMY_DOT, default_date_input_formats("fr-CH"))

    def test_curated_renderer_is_accepted_for_french(self) -> None:
        with patch(
            "custom_components.tts_proxy.date_normalizer._supported_spellout_languages",
            return_value=("fr",),
        ):
            normalizer = parse_date_normalizer(
                {
                    CONF_DATE_NORMALIZER_ENABLED: True,
                    CONF_OUTPUT_LANGUAGE: "fr-FR",
                    CONF_DATE_RENDERER: DATE_RENDERER_CURATED,
                }
            )

        self.assertEqual(normalizer.locale, "fr-FR")
        self.assertEqual(normalizer.renderer, DATE_RENDERER_CURATED)


class FrenchTimeNormalizerTests(unittest.TestCase):
    """Curated French Time Locale behavior."""

    def test_french_hour_notation_uses_feminine_counts(self) -> None:
        self.assertEqual(
            _time_normalizer().normalize("À 13h40, 21 h 01, 1h, 0h30, 12h15 et 14:30."),
            "À treize heures quarante, vingt et une heures une, une heure, "
            "minuit trente, midi quinze et quatorze heures trente.",
        )

    def test_ranges_use_a_as_separator(self) -> None:
        self.assertEqual(
            _time_normalizer().normalize("De 9h à 17h, 13h-15h30 et 08:00 - 12:00."),
            "De neuf heures à dix-sept heures, treize heures à quinze heures trente "
            "et huit heures à midi.",
        )

    def test_durations_render_french_components(self) -> None:
        self.assertEqual(
            _time_normalizer(durations_enabled=True).normalize(
                "Minuteur 1:30h et 01:01:21."
            ),
            "Minuteur une heure trente minutes et une heure une minute "
            "vingt et une secondes.",
        )

    def test_non_clock_tokens_are_left_unchanged(self) -> None:
        text = "48h, 24h/24, 1,5 h, 50 km/h, 5 kWh, 14:30 Uhr, 2:30 pm, 13 heures."

        self.assertEqual(_time_normalizer().normalize(text), text)

    def test_french_locales_are_curated(self) -> None:
        self.assertEqual(default_time_locale("fr_FR"), "fr-FR")
        self.assertEqual(default_time_locale("fr-MC"), "fr")
        self.assertIn("fr-CA", supported_time_locales())


class FrenchUnitNormalizerTests(unittest.TestCase):
    """Curated French Unit Renderer behavior."""

    def test_french_units_follow_french_plural_rule(self) -> None:
        normalizer = UnitNormalizer(enabled=True, locale="fr-FR")

        self.assertEqual(
            normalizer.normalize(
                "1,5 °C, 0°C, 2°C, -1,9 °F, 25 %, 1 kWh, 3 kWh, 50 km/h, 10 A."
            ),
            "1,5 degré, 0 degré, 2 degrés, -1,9 degré Fahrenheit, 25 pour cent, "
            "1 kilowattheure, 3 kilowattheures, 50 kilomètres par heure, 10 ampères.",
        )

    def test_french_byte_symbols_are_case_sensitive_and_french_only(self) -> None:
        self.assertEqual(
            UnitNormalizer(enabled=True, locale="fr-FR").normalize(
                "8 Go, 512 Mo, 4 Ko, 2 mo, 3 GB."
            ),
            "8 gigaoctets, 512 mégaoctets, 4 kilooctets, 2 mo, 3 gigaoctets.",
        )
        self.assertEqual(
            UnitNormalizer(enabled=True, locale="de-DE").normalize("8 Go"),
            "8 Go",
        )

    def test_french_locales_are_offered(self) -> None:
        self.assertIn("fr-BE", supported_unit_locales())


class FrenchNumberNormalizerTests(unittest.TestCase):
    """French-specific Number Normalizer behavior."""

    def test_decimals_read_the_fraction_as_a_number(self) -> None:
        self.assertEqual(
            _number_normalizer().normalize("12,75 ; 1,05 ; -0,5 ; 3.14."),
            "douze virgule soixante-quinze ; un virgule zéro cinq ; "
            "moins zéro virgule cinq ; trois virgule quatorze.",
        )

    def test_regional_french_number_languages_use_french_decimals(self) -> None:
        self.assertEqual(
            _number_normalizer(language="fr_CH").normalize("2,75"),
            "deux virgule soixante-quinze",
        )

    def test_abbreviated_ordinals_are_spelled_out(self) -> None:
        self.assertEqual(
            _number_normalizer().normalize(
                "Au 1er étage, la 1re fois, 1ère, le 2e, les 3es, le 21ᵉ, 2ème."
            ),
            "Au premier étage, la première fois, première, le deuxième, "
            "les troisièmes, le vingt et unième, deuxième.",
        )

    def test_invalid_ordinal_forms_are_left_unchanged(self) -> None:
        text = "2er, 2re, a2e, 3e5, 1e-3, 0e."

        self.assertEqual(_number_normalizer().normalize(text), text)

    def test_ordinals_are_french_only(self) -> None:
        normalizer = NumberNormalizer(
            enabled=True,
            language="en",
            converter=lambda value, _language: f"<{value}>",
            ordinal_converter=_fake_french_ordinal,
        )

        self.assertEqual(normalizer.normalize("2e 1,5"), "2e <1.5>")

    def test_grouped_numbers_use_dot_as_french_group_separator(self) -> None:
        self.assertEqual(
            _number_normalizer(allow_grouped_numbers=True).normalize(
                "1.500 et 1 234,5"
            ),
            "mille cinq cents et mille deux cent trente-quatre virgule cinq",
        )


class FrenchStreamingTests(unittest.IsolatedAsyncioTestCase):
    """French tokens split across streamed chunks."""

    async def test_french_clock_time_can_span_chunks(self) -> None:
        output = [
            chunk
            async for chunk in normalize_stream(
                _chunks(["Rendez-vous à 13", "h40 demain. Ensuite le 1", "er mai."]),
                [],
                number_normalizer=_number_normalizer(),
                date_normalizer=_date_normalizer(),
                time_normalizer=_time_normalizer(),
            )
        ]

        self.assertEqual(
            "".join(output),
            "Rendez-vous à treize heures quarante demain. Ensuite le premier mai.",
        )


class FrenchSpeakableNumberWordsTests(unittest.TestCase):
    """French number words are rewritten where espeak-ng mispronounces them."""

    def test_quatre_vingt_followed_by_a_unit_is_respelled(self) -> None:
        cases = {
            "quatre-vingt-deux": "quatre-vingts deux",
            "quatre-vingt-neuf": "quatre-vingts neuf",
            "quatre-vingt-onze": "quatre-vingts onze",
            "mille neuf cent quatre-vingt-onze": "mille neuf cent quatre-vingts onze",
            "cent quatre-vingt-huit mille": "cent quatre-vingts huit mille",
            "quatre-vingt-deuxième": "quatre-vingts deuxième",
            "quatre-vingt-neuvième": "quatre-vingts neuvième",
            "quatre-vingt-onzième": "quatre-vingts onzième",
        }
        for words, expected in cases.items():
            with self.subTest(words=words):
                self.assertEqual(speakable_number_words(words, "fr"), expected)

    def test_forms_read_correctly_stay_untouched(self) -> None:
        for words in (
            "quatre-vingts",
            "quatre-vingt-un",
            "quatre-vingt-unième",
            "quatre-vingt-dix-sept",
            "quatre-vingt-douze",
            "quatre-vingt-seize",
            "quatre-vingt mille",
            "vingt-deux",
            "soixante-deux",
            "vingtième",
            "millième",
            "deuxième",
        ):
            with self.subTest(words=words):
                self.assertEqual(speakable_number_words(words, "fr"), words)

    def test_ordinals_ending_in_ntieme_keep_their_t_sound(self) -> None:
        cases = {
            "centième": "centhième",
            "trentième": "trenthième",
            "soixantième": "soixanthième",
            "cent quarantième": "cent quaranthième",
        }
        for words, expected in cases.items():
            with self.subTest(words=words):
                self.assertEqual(speakable_number_words(words, "fr"), expected)

    def test_plural_ordinals_lose_their_plural_mark(self) -> None:
        cases = {
            "quatre-vingtsième": "quatre-vingtième",
            "deux centsième": "deux centhième",
            "deux millionsième": "deux millionième",
            "trois milliardsième": "trois milliardième",
        }
        for words, expected in cases.items():
            with self.subTest(words=words):
                self.assertEqual(speakable_number_words(words, "fr"), expected)

    def test_every_french_variant_is_adjusted(self) -> None:
        for language in ("fr", "fr_CH", "fr-BE", "FR_ca"):
            with self.subTest(language=language):
                self.assertEqual(
                    speakable_number_words("quatre-vingt-deux", language),
                    "quatre-vingts deux",
                )

    def test_other_languages_are_left_untouched(self) -> None:
        for language in ("", "de", "en", "es", "frr"):
            with self.subTest(language=language):
                self.assertEqual(
                    speakable_number_words("quatre-vingt-deux", language),
                    "quatre-vingt-deux",
                )


@unittest.skipUnless(HAS_NUM2WORDS, "num2words is not installed")
class FrenchPipelineTests(unittest.TestCase):
    """End-to-end French processing with the real num2words backend."""

    def test_complete_french_pipeline(self) -> None:
        from custom_components.tts_proxy.normalizer import (
            normalize_text_from_raw_config,
        )

        raw_config = {
            CONF_OUTPUT_LANGUAGE: "fr-FR",
            CONF_DATE_NORMALIZER_ENABLED: True,
            CONF_TIME_NORMALIZER_ENABLED: True,
            CONF_TIME_DURATIONS_ENABLED: True,
            CONF_UNIT_NORMALIZER_ENABLED: True,
            CONF_NUMBER_NORMALIZER_ENABLED: True,
            CONF_NUMBER_SPELLOUT_LANGUAGE: "fr",
            CONF_NUMBER_ALLOW_GROUPED_NUMBERS: True,
        }

        self.assertEqual(
            normalize_text_from_raw_config(
                "Le 1er mai 2026 à 13h40, il fera 21,5 °C au 2e étage "
                "et la consommation sera de 1 250 kWh.",
                raw_config,
            ),
            "Le premier mai deux mille vingt-six à treize heures quarante, "
            "il fera vingt et un virgule cinq degrés au deuxième étage et la "
            "consommation sera de mille deux cent cinquante kilowattheures.",
        )

    def test_spelled_out_numbers_are_adjusted_for_speech(self) -> None:
        from custom_components.tts_proxy.normalizer import (
            normalize_text_from_raw_config,
        )

        raw_config = {
            CONF_OUTPUT_LANGUAGE: "fr-FR",
            CONF_DATE_NORMALIZER_ENABLED: True,
            CONF_TIME_NORMALIZER_ENABLED: True,
            CONF_TIME_DURATIONS_ENABLED: True,
            CONF_UNIT_NORMALIZER_ENABLED: True,
            CONF_NUMBER_NORMALIZER_ENABLED: True,
            CONF_NUMBER_SPELLOUT_LANGUAGE: "fr",
        }

        self.assertEqual(
            normalize_text_from_raw_config(
                "Le 12/03/1991, 82 visiteurs ont fêté le 100e anniversaire ; "
                "batterie à 91 %, 80e place, 81 ans, 97,5 km.",
                raw_config,
            ),
            "Le douze mars mille neuf cent quatre-vingts onze, quatre-vingts deux "
            "visiteurs ont fêté le centhième anniversaire ; batterie à "
            "quatre-vingts onze pour cent, quatre-vingtième place, "
            "quatre-vingt-un ans, quatre-vingt-dix-sept virgule cinq kilomètres.",
        )


class TranslationTests(unittest.TestCase):
    """Translation files stay complete and consistent with selector values."""

    @staticmethod
    def _load(name: str) -> dict:
        return json.loads((COMPONENT_DIR / name).read_text(encoding="utf-8"))

    @classmethod
    def _key_paths(cls, data: dict, prefix: str = "") -> set[str]:
        paths: set[str] = set()
        for key, value in data.items():
            path = f"{prefix}{key}"
            paths.add(path)
            if isinstance(value, dict):
                paths |= cls._key_paths(value, f"{path}.")
        return paths

    def test_every_translation_matches_strings_json_keys(self) -> None:
        expected = self._key_paths(self._load("strings.json"))
        for language in ("en", "de", "fr"):
            with self.subTest(language=language):
                self.assertEqual(
                    self._key_paths(self._load(f"translations/{language}.json")),
                    expected,
                )

    def test_english_translation_mirrors_strings_json(self) -> None:
        self.assertEqual(self._load("translations/en.json"), self._load("strings.json"))

    def test_selector_translations_cover_every_option(self) -> None:
        selectors = self._load("strings.json")["selector"]
        expected_options = {
            "date_input_format": set(supported_date_input_formats()),
            "date_renderer": set(supported_date_renderers()),
            "emoji_handling": {EMOJI_HANDLING_SPELLOUT, EMOJI_HANDLING_REMOVE},
            "rule_mode": {RULE_MODE_LITERAL, RULE_MODE_REGEX, RULE_MODE_INSERT},
            "rule_placement": {
                PLACEMENT_MESSAGE_START,
                PLACEMENT_LINE_START,
                PLACEMENT_SENTENCE_START,
            },
        }
        for key, options in expected_options.items():
            with self.subTest(selector=key):
                self.assertEqual(set(selectors[key]["options"]), options)

        self.assertEqual(
            set(selectors["text_processing_rules"]["fields"]),
            {
                RULE_NAME,
                RULE_DISABLED,
                RULE_MODE,
                RULE_FIND,
                RULE_REPLACE,
                RULE_PLACEMENTS,
                RULE_CONDITION_ENTITY,
                RULE_CONDITION_STATE,
                RULE_CONDITION_MAX_AGE,
                RULE_CASE_SENSITIVE,
            },
        )


if __name__ == "__main__":
    unittest.main()
