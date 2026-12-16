"""Keypress latency: the CLI, mics, protocol and config must not import heavy modules."""

import subprocess
import sys

import pytest

HEAVY = ("numpy", "faster_whisper", "ctranslate2", "onnxruntime")


@pytest.mark.parametrize("module", ["dictado.cli", "dictado.mics", "dictado.protocol", "dictado.config"])
def test_light_modules_stay_light(module):
    code = f"import sys, {module}; print(','.join(m for m in {HEAVY!r} if m in sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "", f"{module} imports heavy modules: {out}"
