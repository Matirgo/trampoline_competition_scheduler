import pytest

from trampoline_scheduler.encoding import fix_mojibake


def broken(text):
    """How TrampOnline's export garbles text: UTF-8 bytes shown as Windows-1252."""
    out = []
    for byte in text.encode("utf-8"):
        try:
            out.append(bytes([byte]).decode("cp1252"))
        except UnicodeDecodeError:
            out.append(chr(byte))  # The five bytes Windows-1252 leaves undefined.
    return "".join(out)


@pytest.mark.parametrize("char", list("áéíóúÁÉÍÓÚ"))
def test_every_irish_fada_is_repaired(char):
    assert fix_mojibake(broken(f"Se{char}n")) == f"Se{char}n"


@pytest.mark.parametrize("text", [
    "Müller", "Ñuñez", "Straße", "Ó Súilleabháin", "Déjà vu",
    "O’Brien", "“Quoted”", "Smith – Jones",
])
def test_other_accents_and_punctuation_are_repaired(text):
    assert fix_mojibake(broken(text)) == text


def test_text_with_correct_and_broken_accents_is_repaired():
    assert fix_mojibake("Zoë " + broken("Ó Brádaigh")) == "Zoë Ó Brádaigh"


@pytest.mark.parametrize("text", ["Plain Name", "Ãngel", "Café", ""])
def test_text_that_is_not_broken_is_unchanged(text):
    assert fix_mojibake(text) == text


@pytest.mark.parametrize("value", [None, 3, 4.5, float("nan")])
def test_non_text_values_pass_through(value):
    result = fix_mojibake(value)
    assert result is value or (result != result and value != value)
