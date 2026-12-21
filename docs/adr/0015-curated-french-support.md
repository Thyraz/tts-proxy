# Curated French Support

French is curated alongside German and English in the Date, Time, Unit, and Number Normalizers, for the `fr`, `fr-BE`, `fr-CA`, `fr-CH`, `fr-FR`, and `fr-LU` locales. The configuration UI ships a complete French translation.

## Dates

The curated French Date Renderer speaks the first day of a month as an ordinal (`premier mai`) and every other day as a cardinal (`douze mars`), followed by the lowercase month name and the cardinal year. Month-Name Dates accept French month names with or without accents (`fevrier`, `aout`, `decembre`) and the abbreviated first-day ordinal `1er` or `1ᵉʳ`; the suffix is rejected for other days and other languages. Default Date Input Formats follow regional usage: `DD/MM/YYYY` in France, Belgium, and Luxembourg; additionally `DD.MM.YYYY` in Switzerland; ISO `YYYY-MM-DD` first and no slash formats in Canada, where slash order is ambiguous. French guillemets count as Date Boundaries, and Standalone Year Detection skips French identifier and unit words such as `erreur`, `modèle`, `réf`, and `degrés`.

Date rendering uses the plain `fr` num2words converter for every French locale, because the regional converters produce incorrect year forms such as `mille neuf cents huitante`.

## Times

French uses 24-hour clock times, so `am`/`pm` and `Uhr` markers are rejected. Besides colon notation, the French Time Locale recognizes the usual `13h40`, `13 h 40`, and `13h` notation, and `-` or `à` as Time Range markers. Hours and minutes agree with the feminine noun `heure` (`vingt et une heures une`); `0h` and `12h` are spoken as `minuit` and `midi`. Because `3h` reads the same as a time of day or an elapsed time, the `h` notation is handled by Clock Time Detection without guessing. Durations use `heure`, `minute`, and `seconde` with French plurals.

## Units

The curated French Unit Renderer uses French unit names (`kilowattheure`, `pour cent`, `octet`) and the French plural rule: a unit stays singular when the absolute value is below two (`1,5 degré`, `0 degré`). The French byte symbols `Ko`, `Mo`, and `Go` are case-sensitive aliases enabled only for French locales, so `mo` or `go` in other text and other languages stay unchanged.

## Numbers

French decimals read the fractional part as a whole number (`12,75` -> `douze virgule soixante-quinze`), speaking each leading fractional zero (`1,05` -> `un virgule zéro cinq`), instead of num2words' digit-by-digit fraction. Abbreviated French ordinals such as `1er`, `1re`, `2e`, `3ème`, `21ᵉ`, and their plurals are spelled out before cardinal spellout; malformed forms such as `2er` stay unchanged. Both behaviors apply to every French Number Spellout Language, including `fr_CH` and `fr_BE`. For Grouped Number Detection, French uses `.` as the ambiguous thousands separator because `,` is its decimal separator.

## Speakable French Number Words

num2words writes French numbers in their correct written form, but espeak-ng, the phonemizer behind Piper and other local TTS engines, mispronounces some of those forms, while it reads the same values correctly from digits. It sounds the final `t` of `vingt` in `quatre-vingt-deux` to `quatre-vingt-neuf` and `quatre-vingt-onze` (`/katʁvɛ̃tdø/`), and reads every ordinal ending in `-ntième`, such as `centième`, `trentième`, or `soixantième`, with `/sjɛm/` as in `-tion`. num2words also keeps a plural mark in some ordinals (`quatre-vingtsième`, `deux centsième`, `deux millionsième`).

Every num2words-backed spellout for a French language, in the Date, Time, and Number Normalizers alike, therefore goes through one speech-oriented rewrite:

- the plural mark is removed from ordinals (`quatre-vingtième`);
- `quatre-vingt-` followed by `deux` to `neuf` or `onze`, or by their ordinals, becomes `quatre-vingts` followed by a separate word (`quatre-vingts deux`), which espeak-ng reads without the `t` and without the `z` liaison a hyphenated plural would add before a vowel;
- `-ntième` becomes `-nthième` (`centhième`), because French always reads `th` as `t`.

Forms that espeak-ng already reads correctly stay untouched: `quatre-vingts`, `quatre-vingt-un`, `quatre-vingt-dix` to `quatre-vingt-dix-neuf`, `quatre-vingt-douze` to `quatre-vingt-seize`, and every other tens word, where the `t` of `vingt-deux` or `soixante-deux` is expected. With the rewrite, the phonemes of every cardinal from 0 to 3000 match the phonemes espeak-ng produces from the digits, except `cinq cent`, which espeak-ng reads `/sɛ̃ sɑ̃/` from words and `/sɛ̃k sɑ̃/` from digits; both pronunciations are in use, so it is left as is.

The rewritten forms deviate from written French on purpose: the output is meant to be heard, not read. They follow ordinary French reading rules, so engines that do not use espeak-ng pronounce them correctly as well. Text that was already written in words before normalization is not changed.

## UI translation

Select options and Text Processing Rule fields use Home Assistant `translation_key` lookups, so their labels are translated in English, German, and French. The Home Assistant frontend does not yet forward translations into the dialog that edits one Text Processing Rule, so option labels inside that dialog fall back to the English labels defined in the config flow; field names there are translated.
