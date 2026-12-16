from dictado.transcriber import is_hallucination


def test_known_hallucinations():
    assert is_hallucination("Gracias.")
    assert is_hallucination("  Thanks for watching!  ")


def test_real_text_is_kept():
    assert not is_hallucination("Gracias por el código.")
