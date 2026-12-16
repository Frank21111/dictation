from dictado.protocol import Command, Phase, Reply, Request, Status


def test_status_roundtrip():
    s = Status(Phase.SPEAKING, "es", "REDRAGON Live Camera", "123")
    assert Status.from_line(s.to_line()) == s


def test_status_without_optional_fields():
    assert Status.from_line("listening") == Status(Phase.LISTENING)


def test_status_rejects_unknown_phase():
    assert Status.from_line("dancing|es|mic") is None


def test_request_roundtrip():
    for r in (Request(Command.START, "es"), Request(Command.STOP), Request(Command.STATUS)):
        assert Request.decode(r.encode()) == r


def test_request_rejects_unknown_command():
    assert Request.decode(b"explode now\n") is None


def test_reply_in_session():
    assert Reply(ok=True, phase="listening").in_session
    assert Reply(ok=True, phase="loading").in_session
    assert not Reply(ok=True, phase="mic_switched").in_session
    assert not Reply(ok=True).in_session  # idle
    assert Reply.decode(Reply(ok=True, phase="speaking", lang="en").encode()).lang == "en"
