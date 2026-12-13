import asyncio
import os

import numpy as np
import scipy.io.wavfile as wav
import sounddevice as sd

from .playback_meter import play_with_meter


def input_device() -> int | None:
    """Microphone to record from: ALEXA_AUDIO_DEVICE (a sounddevice index), else the system default."""
    value = os.getenv("ALEXA_AUDIO_DEVICE", "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def play_audio_file(file_path: str, device: int | None = None) -> None:
    """Plays a WAV file using sounddevice (with live RMS metering)."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Audio file not found: {file_path}")

    sample_rate, data = wav.read(file_path)
    play_with_meter(data, sample_rate, device=device, blocking=True)


async def record_audio(duration: float, sample_rate: int = 16000, device: int | None = None) -> np.ndarray:
    """Record audio for a specific duration.

    Returns:
        numpy array of audio data.

    """
    # Create an Event to signal recording finished if we were using a callback,
    # but for fixed duration sd.rec is fine.

    # sd.rec is non-blocking, so we sleep.
    recording = sd.rec(
        int(duration * sample_rate),
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
        device=device if device is not None else input_device(),
    )

    # We await the duration logic.
    # Since sd.wait() is blocking, we wrap it or just sleep.
    # Ideally standard sd.wait() blocks the thread. In async, we might want to run
    # this in executor if it blocks heavily, but for short durations
    # asyncio.sleep might desync.
    # Let's use sounddevice's blocking wait in a thread to be safe.

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, sd.wait)

    return recording.flatten()


class EndOfSpeech:
    """Decide from short blocks of samples when Alexa has finished replying.

    The first ``calibrate_s`` seconds set the room's noise floor. A block is speech when its level is well above
    that floor (``ratio`` times, and at least ``min_level``). Once speech has been heard, ``quiet_s`` seconds back
    near the floor end the recording ("quiet"); if nothing is heard within ``start_timeout_s`` it ends as
    "silence". Pure arithmetic on numpy blocks, so it is tested without a microphone.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        quiet_s: float = 1.2,
        start_timeout_s: float = 6.0,
        calibrate_s: float = 0.3,
        ratio: float = 3.0,
        min_level: float = 0.008,
    ) -> None:
        self.sample_rate = sample_rate
        self.quiet_s = quiet_s
        self.start_timeout_s = start_timeout_s
        self.calibrate_s = calibrate_s
        self.ratio = ratio
        self.min_level = min_level
        self.elapsed = 0.0
        self.floor: float | None = None
        self.heard = False
        self.quiet = 0.0
        self.speech_s = 0.0
        self.ended: str | None = None
        self._calibration: list[float] = []

    def feed(self, block: np.ndarray) -> bool:
        """Take the next block; True once the recording should stop."""
        if self.ended is not None:
            return True
        n = len(block)
        dt = n / self.sample_rate
        self.elapsed += dt
        level = float(np.sqrt(np.mean(np.square(block, dtype=np.float64)))) if n else 0.0
        if self.floor is None:
            self._calibration.append(level)
            if self.elapsed >= self.calibrate_s:
                self.floor = float(np.median(self._calibration))
            return False
        if level > max(self.floor * self.ratio, self.min_level):
            self.heard = True
            self.quiet = 0.0
            self.speech_s += dt
        elif self.heard:
            self.quiet += dt
        if self.heard and self.quiet >= self.quiet_s:
            self.ended = "quiet"
        elif not self.heard and self.elapsed >= self.start_timeout_s:
            self.ended = "silence"
        return self.ended is not None


async def record_until_quiet(
    max_s: float,
    sample_rate: int = 16000,
    device: int | None = None,
    detector: EndOfSpeech | None = None,
) -> tuple[np.ndarray, EndOfSpeech]:
    """Record until Alexa stops talking (see EndOfSpeech), or ``max_s`` seconds at most.

    Returns the audio and the detector; ``detector.ended`` is "quiet", "silence", or None when ``max_s`` cut it off.
    """
    det = detector or EndOfSpeech(sample_rate=sample_rate)
    blocks: list[np.ndarray] = []
    loop = asyncio.get_running_loop()
    done = asyncio.Event()

    def on_block(indata: np.ndarray, frames: int, time_info: object, status: object) -> None:
        block = indata[:, 0].copy()
        blocks.append(block)
        if det.feed(block):
            loop.call_soon_threadsafe(done.set)

    with sd.InputStream(
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
        device=device if device is not None else input_device(),
        blocksize=int(sample_rate * 0.05),
        callback=on_block,
    ):
        try:
            await asyncio.wait_for(done.wait(), timeout=max_s)
        except TimeoutError:
            pass
    audio = np.concatenate(blocks) if blocks else np.zeros(0, dtype=np.float32)
    return audio, det


def save_wav(file_path: str, data: np.ndarray, sample_rate: int = 16000) -> None:
    """Save numpy audio data to WAV file."""
    wav.write(file_path, sample_rate, data)
