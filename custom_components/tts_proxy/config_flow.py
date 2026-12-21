"""Config flow for the TTS Proxy integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import websocket_api
from homeassistant.components.tts import TextToSpeechEntity
from homeassistant.components.tts.helper import get_engine_instance
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section as form_section
from homeassistant.helpers import selector

from .config import form_defaults, merged_entry_config, serializable_config
from .const import (
    CONF_DATE_INPUT_FORMATS,
    CONF_DATE_LOCALE,
    CONF_DATE_NORMALIZER_ENABLED,
    CONF_DATE_RENDERER,
    CONF_DATE_STANDALONE_YEAR_MAX,
    CONF_DATE_STANDALONE_YEAR_MIN,
    CONF_DATE_STANDALONE_YEARS_ENABLED,
    CONF_EMOJI_HANDLING,
    CONF_EMOJI_LANGUAGE,
    CONF_EMOJI_NORMALIZER_ENABLED,
    CONF_MARKDOWN_CLEANUP_ENABLED,
    CONF_MARKDOWN_REMOVE_CODE_BLOCKS,
    CONF_MARKDOWN_REMOVE_DIVIDER_LINES,
    CONF_MARKDOWN_REMOVE_PLAIN_URLS,
    CONF_MARKDOWN_STRIP_BLOCKQUOTES,
    CONF_MARKDOWN_STRIP_EMPHASIS,
    CONF_MARKDOWN_STRIP_HEADINGS,
    CONF_MARKDOWN_STRIP_IMAGES,
    CONF_MARKDOWN_STRIP_INLINE_CODE,
    CONF_MARKDOWN_STRIP_LINKS,
    CONF_MARKDOWN_STRIP_LIST_MARKERS,
    CONF_MARKDOWN_STRIP_STRIKETHROUGH,
    CONF_MARKDOWN_STRIP_TABLES,
    CONF_MAX_BUFFER_CHARS,
    CONF_NUMBER_ALLOW_GROUPED_NUMBERS,
    CONF_NUMBER_NORMALIZER_ENABLED,
    CONF_NUMBER_SEPARATE_GERMAN_WORD_PARTS,
    CONF_NUMBER_SPELLOUT_LANGUAGE,
    CONF_OUTPUT_LANGUAGE,
    CONF_PREVIEW_TEXT,
    CONF_REPLACEMENT_RULES,
    CONF_SAFETY_TAIL_CHARS,
    CONF_TARGET_TTS_ENTITY,
    CONF_TEXT_CLEANUP_REPLACE_LINE_BREAKS,
    CONF_TIME_CLOCK_TIMES_ENABLED,
    CONF_TIME_DURATIONS_ENABLED,
    CONF_TIME_LOCALE,
    CONF_TIME_NORMALIZER_ENABLED,
    CONF_TIME_RANGES_ENABLED,
    CONF_UNIT_LOCALE,
    CONF_UNIT_NORMALIZER_ENABLED,
    DEFAULT_DATE_STANDALONE_YEAR_MAX,
    DEFAULT_DATE_STANDALONE_YEAR_MIN,
    DEFAULT_MAX_BUFFER_CHARS,
    DEFAULT_NAME,
    DEFAULT_SAFETY_TAIL_CHARS,
    DOMAIN,
    EMOJI_HANDLING_REMOVE,
    EMOJI_HANDLING_SPELLOUT,
    MAX_PREVIEW_TEXT_CHARS,
    PLACEMENT_LINE_START,
    PLACEMENT_MESSAGE_START,
    PLACEMENT_SENTENCE_START,
    PREVIEW_NAME,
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
    SECTION_DATES,
    SECTION_EMOJI,
    SECTION_GENERAL,
    SECTION_MARKDOWN,
    SECTION_NUMBERS,
    SECTION_REPLACEMENTS,
    SECTION_STREAMING,
    SECTION_TEXT_CLEANUP,
    SECTION_TIME,
    SECTION_UNITS,
)
from .date_normalizer import (
    DateNormalizationError,
    default_date_input_formats,
    default_date_locale,
    default_date_renderer,
    supported_date_input_formats,
    supported_date_locales,
    supported_date_renderers,
)
from .emoji_normalizer import (
    EmojiNormalizationError,
    async_prepare_emoji_config,
    async_supported_emoji_languages,
    default_emoji_language,
)
from .form_data import flatten_config_sections
from .normalizer import (
    NumberNormalizationError,
    RuleValidationError,
    normalize_text_from_raw_config,
    supported_number_spellout_languages,
)
from .preview import preview_event_payload
from .rules import EntityStateReport
from .time_normalizer import (
    TimeNormalizationError,
    default_time_locale,
    supported_time_locales,
)
from .unit_normalizer import (
    UnitNormalizationError,
    default_unit_locale,
    supported_unit_locales,
)

# Translation keys resolved by the frontend under `selector.<key>` in strings.json.
TRANSLATION_KEY_DATE_INPUT_FORMAT = "date_input_format"
TRANSLATION_KEY_DATE_RENDERER = "date_renderer"
TRANSLATION_KEY_EMOJI_HANDLING = "emoji_handling"
TRANSLATION_KEY_RULE_MODE = "rule_mode"
TRANSLATION_KEY_RULE_PLACEMENT = "rule_placement"
TRANSLATION_KEY_TEXT_PROCESSING_RULES = "text_processing_rules"


class TtsProxyConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for TTS Proxy."""

    VERSION = 1
    _partial_config: dict[str, Any]

    @staticmethod
    async def async_setup_preview(hass: HomeAssistant) -> None:
        """Set up the Normalization Preview websocket API."""
        websocket_api.async_register_command(hass, ws_start_preview)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = _validate_target_tts_entity(self.hass, user_input)
            if not errors:
                self._partial_config = dict(user_input)
                return await self.async_step_details()

        return self.async_show_form(
            step_id="user",
            data_schema=_target_entity_schema(user_input),
            errors=errors,
        )

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Collect Output Language and rule details."""
        errors: dict[str, str] = {}
        partial_config = getattr(self, "_partial_config", {})
        emoji_languages = list(await async_supported_emoji_languages(self.hass))

        if user_input is not None:
            data = {**partial_config, **user_input}
            await async_prepare_emoji_config(self.hass, data)
            errors = _validate_details(self.hass, data)
            if not errors:
                stored_data = serializable_config(data)
                return self.async_create_entry(
                    title=stored_data[CONF_NAME],
                    data=stored_data,
                )

        return self.async_show_form(
            step_id="details",
            data_schema=_details_schema(
                self.hass,
                partial_config[CONF_TARGET_TTS_ENTITY],
                user_input,
                emoji_languages=emoji_languages,
            ),
            errors=errors,
            preview=PREVIEW_NAME,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> TtsProxyOptionsFlow:
        """Create the options flow."""
        return TtsProxyOptionsFlow(config_entry)


class TtsProxyOptionsFlow(config_entries.OptionsFlow):
    """Handle TTS Proxy options."""

    def __init__(self, entry: config_entries.ConfigEntry) -> None:
        """Initialize the options flow."""
        self._entry = entry
        self._partial_config: dict[str, Any] = {}

    @staticmethod
    async def async_setup_preview(hass: HomeAssistant) -> None:
        """Set up the Normalization Preview websocket API."""
        websocket_api.async_register_command(hass, ws_start_preview)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage display name and Target TTS Entity options."""
        current = merged_entry_config(self._entry)
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = _validate_target_tts_entity(self.hass, user_input)
            if not errors:
                self._partial_config = {
                    **current,
                    **user_input,
                }
                return await self.async_step_details()

        return self.async_show_form(
            step_id="init",
            data_schema=_target_entity_schema(
                current if user_input is None else user_input
            ),
            errors=errors,
        )

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage Output Language, rules, and buffer options."""
        partial_config = self._partial_config or merged_entry_config(self._entry)
        errors: dict[str, str] = {}
        emoji_languages = list(await async_supported_emoji_languages(self.hass))

        if user_input is not None:
            data = {**partial_config, **user_input}
            await async_prepare_emoji_config(self.hass, data)
            errors = _validate_details(self.hass, data)
            if not errors:
                options = serializable_config(data)
                return self.async_create_entry(title=options[CONF_NAME], data=options)

        return self.async_show_form(
            step_id="details",
            data_schema=_details_schema(
                self.hass,
                partial_config[CONF_TARGET_TTS_ENTITY],
                partial_config if user_input is None else user_input,
                emoji_languages=emoji_languages,
            ),
            errors=errors,
            preview=PREVIEW_NAME,
        )


def _target_entity_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Build the display name and Target TTS Entity schema."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
            ): selector.TextSelector(),
            vol.Required(
                CONF_TARGET_TTS_ENTITY,
                default=defaults.get(CONF_TARGET_TTS_ENTITY),
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(filter={"domain": "tts"})
            ),
        }
    )


def _details_schema(
    hass: HomeAssistant,
    target_tts_entity: str,
    defaults: dict[str, Any] | None = None,
    *,
    emoji_languages: list[str],
) -> vol.Schema:
    """Build the Output Language, Text Processing Rules, and buffer schema."""
    defaults = form_defaults(defaults)
    languages = _supported_languages(hass, target_tts_entity)
    language_default = defaults.get(CONF_OUTPUT_LANGUAGE)
    if language_default not in languages:
        language_default = languages[0] if languages else ""

    number_languages = list(supported_number_spellout_languages())
    number_language_default = _default_number_spellout_language(
        defaults,
        language_default,
        number_languages,
    )
    date_locales = list(supported_date_locales())
    date_locale_default = _default_date_locale(
        defaults,
        language_default,
        number_language_default,
        date_locales,
    )
    date_renderer_default = defaults.get(
        CONF_DATE_RENDERER,
        default_date_renderer(date_locale_default),
    )
    date_input_formats_default = defaults.get(
        CONF_DATE_INPUT_FORMATS,
        list(default_date_input_formats(date_locale_default)),
    )
    emoji_language_default = _default_emoji_language(
        defaults,
        language_default,
        emoji_languages,
    )
    unit_locales = list(supported_unit_locales(tuple(languages)))
    unit_locale_default = _default_unit_locale(
        defaults,
        language_default,
        unit_locales,
    )
    time_locales = list(supported_time_locales())
    time_locale_default = _default_time_locale(
        defaults,
        language_default,
        time_locales,
    )

    return vol.Schema(
        {
            vol.Required(SECTION_GENERAL): _general_section_schema(
                languages,
                language_default,
                defaults,
            ),
            vol.Required(SECTION_REPLACEMENTS): _replacement_rules_section_schema(
                defaults
            ),
            vol.Required(SECTION_MARKDOWN): _markdown_section_schema(defaults),
            vol.Required(SECTION_TEXT_CLEANUP): _text_cleanup_section_schema(defaults),
            vol.Required(SECTION_EMOJI): _emoji_section_schema(
                emoji_languages,
                emoji_language_default,
                defaults,
            ),
            vol.Required(SECTION_DATES): _date_section_schema(
                date_locales,
                date_locale_default,
                date_renderer_default,
                date_input_formats_default,
                defaults,
            ),
            vol.Required(SECTION_TIME): _time_section_schema(
                time_locales,
                time_locale_default,
                defaults,
            ),
            vol.Required(SECTION_UNITS): _unit_section_schema(
                unit_locales,
                unit_locale_default,
                defaults,
            ),
            vol.Required(SECTION_NUMBERS): _number_section_schema(
                number_languages,
                number_language_default,
                defaults,
            ),
            vol.Required(SECTION_STREAMING): _streaming_section_schema(defaults),
            vol.Optional(
                CONF_PREVIEW_TEXT,
                default=defaults.get(CONF_PREVIEW_TEXT, ""),
            ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        }
    )


def _validate_target_tts_entity(
    hass: HomeAssistant,
    user_input: dict[str, Any],
) -> dict[str, str]:
    """Validate the selected Target TTS Entity."""
    errors: dict[str, str] = {}
    target_tts_entity = user_input.get(CONF_TARGET_TTS_ENTITY)
    if not target_tts_entity or _get_target_tts_entity(hass, target_tts_entity) is None:
        errors[CONF_TARGET_TTS_ENTITY] = "invalid_target_tts_entity"
    return errors


def _general_section_schema(
    languages: list[str],
    language_default: str,
    defaults: dict[str, Any],
) -> Any:
    """Return the General section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Required(
                    CONF_OUTPUT_LANGUAGE,
                    default=language_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=languages,
                        mode="dropdown",
                        sort=True,
                    )
                ),
            }
        ),
        {"collapsed": True},
    )


def _replacement_rules_section_schema(defaults: dict[str, Any]) -> Any:
    """Return the Text Processing Rules section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_REPLACEMENT_RULES,
                    default=defaults.get(CONF_REPLACEMENT_RULES, []),
                ): selector.ObjectSelector(
                    selector.ObjectSelectorConfig(
                        multiple=True,
                        label_field=RULE_NAME,
                        description_field=RULE_FIND,
                        translation_key=TRANSLATION_KEY_TEXT_PROCESSING_RULES,
                        fields={
                            RULE_NAME: {
                                "label": "Name",
                                "required": False,
                                "selector": selector.TextSelector(),
                            },
                            RULE_DISABLED: {
                                "label": "Disabled",
                                "required": False,
                                "selector": selector.BooleanSelector(),
                            },
                            RULE_MODE: {
                                "label": "Mode (default: literal)",
                                "required": False,
                                "selector": selector.SelectSelector(
                                    selector.SelectSelectorConfig(
                                        options=[
                                            {
                                                "value": RULE_MODE_LITERAL,
                                                "label": "Literal replacement",
                                            },
                                            {
                                                "value": RULE_MODE_REGEX,
                                                "label": "Regex replacement",
                                            },
                                            {
                                                "value": RULE_MODE_INSERT,
                                                "label": "Insert text",
                                            },
                                        ],
                                        translation_key=TRANSLATION_KEY_RULE_MODE,
                                    )
                                ),
                            },
                            RULE_FIND: {
                                "label": "Find (literal/regex only)",
                                "required": False,
                                "selector": selector.TextSelector(),
                            },
                            RULE_REPLACE: {
                                "label": "Replacement / insertion text (spaces are preserved)",
                                "required": False,
                                "selector": selector.TextSelector(
                                    selector.TextSelectorConfig(multiline=True)
                                ),
                            },
                            RULE_PLACEMENTS: {
                                "label": "Insertion placements (insert mode only)",
                                "required": False,
                                "selector": selector.SelectSelector(
                                    selector.SelectSelectorConfig(
                                        multiple=True,
                                        options=[
                                            {
                                                "value": PLACEMENT_MESSAGE_START,
                                                "label": "Message start",
                                            },
                                            {
                                                "value": PLACEMENT_LINE_START,
                                                "label": "Line starts",
                                            },
                                            {
                                                "value": PLACEMENT_SENTENCE_START,
                                                "label": "Sentence starts",
                                            },
                                        ],
                                        translation_key=TRANSLATION_KEY_RULE_PLACEMENT,
                                    )
                                ),
                            },
                            RULE_CONDITION_ENTITY: {
                                "label": "Condition entity (optional)",
                                "required": False,
                                "selector": selector.EntitySelector(),
                            },
                            RULE_CONDITION_STATE: {
                                "label": "Activating state (raw HA state, e.g. on or below_horizon)",
                                "required": False,
                                "selector": selector.TextSelector(),
                            },
                            RULE_CONDITION_MAX_AGE: {
                                "label": "Maximum report age (seconds, optional)",
                                "required": False,
                                "selector": selector.NumberSelector(
                                    selector.NumberSelectorConfig(
                                        min=1, step=1, mode="box"
                                    )
                                ),
                            },
                            RULE_CASE_SENSITIVE: {
                                "label": "Case-sensitive replacement (literal/regex only)",
                                "required": False,
                                "selector": selector.BooleanSelector(),
                            },
                        },
                    )
                ),
            }
        ),
        {"collapsed": True},
    )


def _markdown_section_schema(defaults: dict[str, Any]) -> Any:
    """Return the Markdown Cleanup section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_MARKDOWN_CLEANUP_ENABLED,
                    default=defaults.get(CONF_MARKDOWN_CLEANUP_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_EMPHASIS,
                    default=defaults.get(CONF_MARKDOWN_STRIP_EMPHASIS, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_HEADINGS,
                    default=defaults.get(CONF_MARKDOWN_STRIP_HEADINGS, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_LIST_MARKERS,
                    default=defaults.get(CONF_MARKDOWN_STRIP_LIST_MARKERS, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_TABLES,
                    default=defaults.get(CONF_MARKDOWN_STRIP_TABLES, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_LINKS,
                    default=defaults.get(CONF_MARKDOWN_STRIP_LINKS, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_REMOVE_PLAIN_URLS,
                    default=defaults.get(CONF_MARKDOWN_REMOVE_PLAIN_URLS, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_INLINE_CODE,
                    default=defaults.get(CONF_MARKDOWN_STRIP_INLINE_CODE, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_REMOVE_CODE_BLOCKS,
                    default=defaults.get(CONF_MARKDOWN_REMOVE_CODE_BLOCKS, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_BLOCKQUOTES,
                    default=defaults.get(CONF_MARKDOWN_STRIP_BLOCKQUOTES, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_REMOVE_DIVIDER_LINES,
                    default=defaults.get(CONF_MARKDOWN_REMOVE_DIVIDER_LINES, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_STRIKETHROUGH,
                    default=defaults.get(CONF_MARKDOWN_STRIP_STRIKETHROUGH, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_MARKDOWN_STRIP_IMAGES,
                    default=defaults.get(CONF_MARKDOWN_STRIP_IMAGES, True),
                ): selector.BooleanSelector(),
            }
        ),
        {"collapsed": True},
    )


def _text_cleanup_section_schema(defaults: dict[str, Any]) -> Any:
    """Return the Text Cleanup section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_TEXT_CLEANUP_REPLACE_LINE_BREAKS,
                    default=defaults.get(
                        CONF_TEXT_CLEANUP_REPLACE_LINE_BREAKS,
                        False,
                    ),
                ): selector.BooleanSelector(),
            }
        ),
        {"collapsed": True},
    )


def _emoji_section_schema(
    emoji_languages: list[str],
    emoji_language_default: str,
    defaults: dict[str, Any],
) -> Any:
    """Return the Emoji Normalizer section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_EMOJI_NORMALIZER_ENABLED,
                    default=defaults.get(CONF_EMOJI_NORMALIZER_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_EMOJI_HANDLING,
                    default=defaults.get(CONF_EMOJI_HANDLING, EMOJI_HANDLING_SPELLOUT),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=_emoji_handling_options(),
                        mode="dropdown",
                        translation_key=TRANSLATION_KEY_EMOJI_HANDLING,
                    )
                ),
                vol.Optional(
                    CONF_EMOJI_LANGUAGE,
                    default=emoji_language_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=emoji_languages,
                        mode="dropdown",
                        sort=True,
                    )
                ),
            }
        ),
        {"collapsed": True},
    )


def _date_section_schema(
    date_locales: list[str],
    date_locale_default: str,
    date_renderer_default: str,
    date_input_formats_default: list[str],
    defaults: dict[str, Any],
) -> Any:
    """Return the Date Normalizer section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_DATE_NORMALIZER_ENABLED,
                    default=defaults.get(CONF_DATE_NORMALIZER_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_DATE_LOCALE,
                    default=date_locale_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=date_locales,
                        mode="dropdown",
                        sort=True,
                    )
                ),
                vol.Optional(
                    CONF_DATE_RENDERER,
                    default=date_renderer_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=_date_renderer_options(),
                        mode="dropdown",
                        translation_key=TRANSLATION_KEY_DATE_RENDERER,
                    )
                ),
                vol.Optional(
                    CONF_DATE_INPUT_FORMATS,
                    default=date_input_formats_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=_date_input_format_options(),
                        multiple=True,
                        mode="list",
                        translation_key=TRANSLATION_KEY_DATE_INPUT_FORMAT,
                    )
                ),
                vol.Optional(
                    CONF_DATE_STANDALONE_YEARS_ENABLED,
                    default=defaults.get(CONF_DATE_STANDALONE_YEARS_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_DATE_STANDALONE_YEAR_MIN,
                    default=defaults.get(
                        CONF_DATE_STANDALONE_YEAR_MIN,
                        DEFAULT_DATE_STANDALONE_YEAR_MIN,
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=0, max=9999, mode="box")
                ),
                vol.Optional(
                    CONF_DATE_STANDALONE_YEAR_MAX,
                    default=defaults.get(
                        CONF_DATE_STANDALONE_YEAR_MAX,
                        DEFAULT_DATE_STANDALONE_YEAR_MAX,
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=0, max=9999, mode="box")
                ),
            }
        ),
        {"collapsed": True},
    )


def _number_section_schema(
    number_languages: list[str],
    number_language_default: str,
    defaults: dict[str, Any],
) -> Any:
    """Return the Number Normalizer section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_NUMBER_NORMALIZER_ENABLED,
                    default=defaults.get(CONF_NUMBER_NORMALIZER_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_NUMBER_ALLOW_GROUPED_NUMBERS,
                    default=defaults.get(CONF_NUMBER_ALLOW_GROUPED_NUMBERS, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_NUMBER_SEPARATE_GERMAN_WORD_PARTS,
                    default=defaults.get(CONF_NUMBER_SEPARATE_GERMAN_WORD_PARTS, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_NUMBER_SPELLOUT_LANGUAGE,
                    default=number_language_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=number_languages,
                        mode="dropdown",
                        sort=True,
                    )
                ),
            }
        ),
        {"collapsed": True},
    )


def _unit_section_schema(
    unit_locales: list[str],
    unit_locale_default: str,
    defaults: dict[str, Any],
) -> Any:
    """Return the Unit Normalizer section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_UNIT_NORMALIZER_ENABLED,
                    default=defaults.get(CONF_UNIT_NORMALIZER_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_UNIT_LOCALE,
                    default=unit_locale_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=unit_locales,
                        mode="dropdown",
                        sort=True,
                    )
                ),
            }
        ),
        {"collapsed": True},
    )


def _time_section_schema(
    time_locales: list[str],
    time_locale_default: str,
    defaults: dict[str, Any],
) -> Any:
    """Return the Time Normalizer section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_TIME_NORMALIZER_ENABLED,
                    default=defaults.get(CONF_TIME_NORMALIZER_ENABLED, False),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_TIME_LOCALE,
                    default=time_locale_default,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=time_locales,
                        mode="dropdown",
                        sort=True,
                    )
                ),
                vol.Optional(
                    CONF_TIME_RANGES_ENABLED,
                    default=defaults.get(CONF_TIME_RANGES_ENABLED, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_TIME_CLOCK_TIMES_ENABLED,
                    default=defaults.get(CONF_TIME_CLOCK_TIMES_ENABLED, True),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_TIME_DURATIONS_ENABLED,
                    default=defaults.get(CONF_TIME_DURATIONS_ENABLED, False),
                ): selector.BooleanSelector(),
            }
        ),
        {"collapsed": True},
    )


def _streaming_section_schema(defaults: dict[str, Any]) -> Any:
    """Return the Streaming section schema."""
    return form_section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_SAFETY_TAIL_CHARS,
                    default=defaults.get(
                        CONF_SAFETY_TAIL_CHARS, DEFAULT_SAFETY_TAIL_CHARS
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=0, max=1024, mode="box")
                ),
                vol.Optional(
                    CONF_MAX_BUFFER_CHARS,
                    default=defaults.get(
                        CONF_MAX_BUFFER_CHARS,
                        DEFAULT_MAX_BUFFER_CHARS,
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=1, max=10000, mode="box")
                ),
            }
        ),
        {"collapsed": True},
    )


def _date_input_format_options() -> list[dict[str, str]]:
    """Return Date Input Format selector options."""
    labels = {
        "ymd_dash": "YYYY-MM-DD",
        "dmy_dot": "DD.MM.YYYY",
        "dmy_dot_no_year": "DD.MM.",
        "dmy_dot_spaced": "DD. MM. YYYY",
        "dmy_dot_spaced_no_year": "DD. MM.",
        "dmy_month_name": "DD[.] Month Name [YYYY]",
        "dmy_slash": "DD/MM/YYYY",
        "dmy_slash_no_year": "DD/MM",
        "mdy_month_name": "Month Name DD[,] [YYYY]",
        "mdy_slash": "MM/DD/YYYY",
        "mdy_slash_no_year": "MM/DD",
    }
    return [
        {"value": value, "label": labels[value]}
        for value in supported_date_input_formats()
    ]


def _date_renderer_options() -> list[dict[str, str]]:
    """Return Date Renderer selector options."""
    labels = {
        "curated": "Curated German/English/French",
        "numeric_fallback": "Numeric fallback",
    }
    return [
        {"value": value, "label": labels[value]} for value in supported_date_renderers()
    ]


def _emoji_handling_options() -> list[dict[str, str]]:
    """Return Emoji Handling selector options."""
    return [
        {"value": EMOJI_HANDLING_SPELLOUT, "label": "Spell out emoji"},
        {"value": EMOJI_HANDLING_REMOVE, "label": "Remove emoji"},
    ]


def _validate_details(
    hass: HomeAssistant,
    user_input: dict[str, Any],
) -> dict[str, str]:
    """Validate Output Language, rules, and buffer settings."""
    errors: dict[str, str] = {}
    try:
        config = serializable_config(user_input)
    except RuleValidationError:
        errors[CONF_REPLACEMENT_RULES] = "invalid_rule"
        return errors
    except DateNormalizationError:
        errors[CONF_DATE_LOCALE] = "invalid_date_normalizer"
        return errors
    except EmojiNormalizationError:
        errors[CONF_EMOJI_LANGUAGE] = "invalid_emoji_normalizer"
        return errors
    except UnitNormalizationError:
        errors[CONF_UNIT_LOCALE] = "invalid_unit_normalizer"
        return errors
    except TimeNormalizationError:
        errors[CONF_TIME_LOCALE] = "invalid_time_normalizer"
        return errors
    except NumberNormalizationError:
        errors[CONF_NUMBER_SPELLOUT_LANGUAGE] = "invalid_number_normalizer"
        return errors
    except ValueError:
        errors["base"] = "invalid_buffer_config"
        return errors

    target_entity = _get_target_tts_entity(hass, config[CONF_TARGET_TTS_ENTITY])
    if target_entity is None:
        errors[CONF_TARGET_TTS_ENTITY] = "invalid_target_tts_entity"
        return errors

    if config[CONF_OUTPUT_LANGUAGE] not in target_entity.supported_languages:
        errors[CONF_OUTPUT_LANGUAGE] = "unsupported_output_language"

    return errors


def _supported_languages(hass: HomeAssistant, entity_id: str) -> list[str]:
    """Return supported languages for a valid Target TTS Entity."""
    target_entity = _get_target_tts_entity(hass, entity_id)
    if target_entity is None:
        return []
    return list(target_entity.supported_languages or [])


def _default_number_spellout_language(
    defaults: dict[str, Any],
    output_language: str,
    number_languages: list[str],
) -> str:
    """Return the best default Number Spellout Language."""
    configured = defaults.get(CONF_NUMBER_SPELLOUT_LANGUAGE)
    if configured in number_languages:
        return configured

    normalized_output = str(output_language or "").replace("-", "_")
    for candidate in (normalized_output, normalized_output[:2]):
        if candidate in number_languages:
            return candidate

    return number_languages[0] if number_languages else ""


def _default_emoji_language(
    defaults: dict[str, Any],
    output_language: str,
    emoji_languages: list[str],
) -> str:
    """Return an Emoji Language default present in selector options."""
    configured = defaults.get(CONF_EMOJI_LANGUAGE)
    if configured in emoji_languages:
        return configured
    return default_emoji_language(output_language, emoji_languages)


def _default_date_locale(
    defaults: dict[str, Any],
    output_language: str,
    number_language: str,
    date_locales: list[str],
) -> str:
    """Return a Date Locale default present in selector options."""
    candidates = (
        defaults.get(CONF_DATE_LOCALE),
        default_date_locale(output_language, number_language),
        default_date_locale("", number_language),
    )
    for candidate in candidates:
        if candidate in date_locales:
            return candidate
    return date_locales[0] if date_locales else ""


def _default_unit_locale(
    defaults: dict[str, Any],
    output_language: str,
    unit_locales: list[str],
) -> str:
    """Return a Unit Locale default present in selector options."""
    configured = default_unit_locale(str(defaults.get(CONF_UNIT_LOCALE, "") or ""))
    candidates = (
        configured,
        default_unit_locale(output_language),
    )
    for candidate in candidates:
        if candidate in unit_locales:
            return candidate
    return unit_locales[0] if unit_locales else ""


def _default_time_locale(
    defaults: dict[str, Any],
    output_language: str,
    time_locales: list[str],
) -> str:
    """Return a Time Locale default present in selector options."""
    configured = default_time_locale(str(defaults.get(CONF_TIME_LOCALE, "") or ""))
    candidates = (
        configured,
        default_time_locale(output_language),
        "en",
    )
    for candidate in candidates:
        if candidate in time_locales:
            return candidate
    return time_locales[0] if time_locales else ""


def _get_target_tts_entity(
    hass: HomeAssistant,
    entity_id: str,
) -> TextToSpeechEntity | None:
    """Return a valid non-proxy Target TTS Entity."""
    entity = get_engine_instance(hass, entity_id)
    if not isinstance(entity, TextToSpeechEntity):
        return None

    platform = getattr(entity, "platform", None)
    if getattr(platform, "domain", None) == DOMAIN:
        return None

    return entity


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{PREVIEW_NAME}/start_preview",
        vol.Required("flow_id"): str,
        vol.Required("flow_type"): vol.Any("config_flow", "options_flow"),
        vol.Required("user_input"): dict,
    }
)
@websocket_api.async_response
async def ws_start_preview(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Generate a Normalization Preview for current form values."""
    user_input = flatten_config_sections(dict(msg["user_input"]))
    preview_text = str(user_input.get(CONF_PREVIEW_TEXT, "") or "")
    if len(preview_text) > MAX_PREVIEW_TEXT_CHARS:
        _send_preview_input_error(
            connection,
            msg,
            {
                CONF_PREVIEW_TEXT: (
                    f"Preview input must be {MAX_PREVIEW_TEXT_CHARS} characters or less"
                )
            },
        )
        return

    try:
        await async_prepare_emoji_config(hass, user_input)
        entity_states = {
            state.entity_id: EntityStateReport(state.state, state.last_reported)
            for state in hass.states.async_all()
        }
        normalized = normalize_text_from_raw_config(
            preview_text,
            user_input,
            entity_states=entity_states,
        )
    except (
        DateNormalizationError,
        EmojiNormalizationError,
        NumberNormalizationError,
        RuleValidationError,
        TimeNormalizationError,
        UnitNormalizationError,
        ValueError,
    ) as err:
        _send_preview_input_error(connection, msg, {"base": str(err)})
        return

    connection.send_result(msg["id"])
    connection.send_message(
        websocket_api.event_message(
            msg["id"],
            preview_event_payload(preview_text, normalized),
        )
    )
    connection.subscriptions[msg["id"]] = lambda: None


@callback
def _send_preview_input_error(
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    errors: dict[str, str],
) -> None:
    """Send preview validation errors."""
    connection.send_message(
        {
            "id": msg["id"],
            "type": websocket_api.TYPE_RESULT,
            "success": False,
            "error": {
                "code": "invalid_user_input",
                "message": errors,
            },
        }
    )
