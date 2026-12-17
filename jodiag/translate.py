"""Exact normalized display translations only. Unknown labels are preserved."""
import unicodedata
def key(text):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",text.casefold()) if not unicodedata.combining(c)).split())

class Translator:
    def __init__(self, mapping):
        self.mapping = {}
        for original, translated in mapping.items():
            k = key(original)
            if k in self.mapping and self.mapping[k] != translated:
                raise ValueError("Conflicting translation")
            self.mapping[k] = translated
    def translate(self, original):
        return self.mapping.get(key(original),original)
