"""Tests for alexa_mcp.audio.EndOfSpeech with synthetic audio (no microphone)."""

import numpy as np

from alexa_mcp.audio import EndOfSpeech

RATE = 16000
BLOCK = 800  # 50 ms, as record_until_quiet uses


def _blocks(seconds: float, level: float, seed: int = 0) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    n = round(seconds * RATE / BLOCK)
    return [(rng.standard_normal(BLOCK) * level).astype(np.float32) for _ in range(n)]


def _run(det: EndOfSpeech, blocks: list[np.ndarray]) -> int:
    """Feed blocks until the detector stops; return how many were used."""
    for i, b in enumerate(blocks, start=1):
        if det.feed(b):
            return i
    return len(blocks)


def test_stops_after_the_reply_goes_quiet() -> None:
    room, voice = 0.002, 0.1
    blocks = _blocks(0.5, room) + _blocks(2.0, voice, 1) + _blocks(5.0, room, 2)
    det = EndOfSpeech(sample_rate=RATE, quiet_s=1.2)
    used = _run(det, blocks)
    assert det.ended == "quiet"
    assert det.heard
    assert 1.9 <= det.speech_s <= 2.1
    # stopped about 1.2 s after the speech, not at the end of the 7.5 s
    assert used * BLOCK / RATE < 4.0


def test_silence_ends_early_when_nothing_is_said() -> None:
    det = EndOfSpeech(sample_rate=RATE, start_timeout_s=3.0)
    used = _run(det, _blocks(10.0, 0.002))
    assert det.ended == "silence"
    assert not det.heard
    assert used * BLOCK / RATE < 3.5


def test_a_short_pause_inside_the_reply_does_not_end_it() -> None:
    room, voice = 0.002, 0.1
    blocks = (
        _blocks(0.5, room)
        + _blocks(1.0, voice, 1)
        + _blocks(0.6, room, 2)
        + _blocks(1.0, voice, 3)
        + _blocks(3.0, room, 4)
    )
    det = EndOfSpeech(sample_rate=RATE, quiet_s=1.2)
    _run(det, blocks)
    assert det.ended == "quiet"
    assert det.speech_s > 1.9


def test_a_loud_room_raises_the_bar() -> None:
    # a television in the background: steady level that is not the reply
    det = EndOfSpeech(sample_rate=RATE, start_timeout_s=2.0)
    _run(det, _blocks(4.0, 0.03))
    assert det.ended == "silence"
