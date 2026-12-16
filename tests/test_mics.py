from pathlib import Path

from dictado.mics import Mic, choose, parse_sources

FIXTURE = (Path(__file__).parent / "fixtures" / "pactl_sources.txt").read_text()
CAMERA = "alsa_input.usb-Sonix_Technology_Co.__Ltd._REDRAGON_Live_Camera_Audio_SN0001-02.analog-stereo"


def test_parse_skips_monitors_and_cleans_labels():
    mics = parse_sources(FIXTURE)
    labels = [m.label for m in mics]
    assert labels == ["Family 17h (Models 00h-0fh) HD Controller", "REDRAGON Live Camera", "USB Device"]
    assert all(not m.source.endswith(".monitor") for m in mics)


def test_choose_priority():
    mics = parse_sources(FIXTURE)
    usb = mics[2].source
    assert choose(mics, saved=usb, preferred="camera", system_default="").source == usb  # saved wins
    assert choose(mics, saved="", preferred="camera", system_default=usb).source == CAMERA  # then preferred
    assert choose(mics, saved="", preferred="", system_default=usb).source == usb  # then system default
    assert choose(mics, saved="gone", preferred="nope", system_default="gone") == mics[0]  # then first


def test_choose_without_mics():
    assert choose([], "", "", "") == Mic("@DEFAULT_SOURCE@", "Default")
