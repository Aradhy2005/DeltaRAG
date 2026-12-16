import re
import unicodedata

# Keep complete path and qualified identifiers alongside their searchable parts.
TECHNICAL = re.compile(r"\w+(?:(?:[./\\-]|::)\w+)*")


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for match in TECHNICAL.finditer(unicodedata.normalize("NFC", text)):
        original = match.group().replace("\\", "/")
        forms = [original.casefold()]
        for segment in re.findall(r"\w+", original):
            forms.append(segment.casefold())
            forms.extend(_subwords(segment))
        tokens.extend(dict.fromkeys(forms))
    return tokens


def _subwords(segment: str) -> list[str]:
    starts = [0]
    for index in range(1, len(segment)):
        previous, char = segment[index - 1], segment[index]
        if char.isupper() and (
            previous.islower()
            or previous.isdigit()
            or (previous.isupper() and index + 1 < len(segment) and segment[index + 1].islower())
        ):
            starts.append(index)
    return [
        piece.casefold()
        for start, end in zip(starts, [*starts[1:], len(segment)], strict=True)
        for piece in segment[start:end].split("_")
        if piece
    ]
