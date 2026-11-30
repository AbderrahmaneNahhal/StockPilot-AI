// Chaîne JS explicite, compatible avec le flag v des patterns HTML et Pydantic.
export const SKU_PATTERN = "[A-Z0-9][A-Z0-9_\\x2D]{1,63}";
export const SKU_HELP =
  "2 à 64 caractères : lettres, chiffres, tirets (-) et underscores (_). Commencer par une lettre ou un chiffre.";
