# Localization blank-translation
Rule code L10N_BLANK_TRANSLATION: When the reference is nonblank but a present translated string is empty or whitespace-only, classify as blank translation. A missing key is a different finding. When the source is intentionally empty this check does not flag an empty target. Ask the language owner for text; never invent approval.
