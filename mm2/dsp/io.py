"""Audio loading: WAV natively, anything else (webm/ogg/mp3...) through ffmpeg."""
import io
import shutil
import subprocess
import warnings
from math import gcd

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly


class AudioDecodeError(Exception):
    pass


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return x
    g = gcd(sr_in, sr_out)
    return resample_poly(x, sr_out // g, sr_in // g)


def _to_float_mono(data: np.ndarray) -> np.ndarray:
    if data.dtype == np.uint8:
        x = (data.astype(np.float64) - 128.0) / 128.0
    elif data.dtype == np.int16:
        x = data.astype(np.float64) / 32768.0
    elif data.dtype == np.int32:
        x = data.astype(np.float64) / 2147483648.0
    else:
        x = data.astype(np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    return x


def _decode_wav(data: bytes, target_sr: int) -> np.ndarray:
    with warnings.catch_warnings():
        # ffmpeg streaming to a pipe writes an unknown-length WAV header; scipy warns but reads it all
        warnings.simplefilter("ignore", wavfile.WavFileWarning)
        sr, arr = wavfile.read(io.BytesIO(data))
    return resample(_to_float_mono(arr), int(sr), target_sr)


def _decode_ffmpeg(data: bytes, target_sr: int) -> np.ndarray:
    if shutil.which("ffmpeg") is None:
        raise AudioDecodeError("not a WAV file and ffmpeg is not installed")
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(target_sr),
         "-f", "wav", "pipe:1"],
        input=data, capture_output=True, timeout=120,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise AudioDecodeError("ffmpeg could not decode the audio")
    return _decode_wav(proc.stdout, target_sr)


def load_audio_bytes(data: bytes, target_sr: int) -> np.ndarray:
    """Decode to mono float64 at target_sr."""
    if not data:
        raise AudioDecodeError("empty upload")
    try:
        return _decode_wav(data, target_sr)
    except Exception:
        return _decode_ffmpeg(data, target_sr)


def load_audio_file(path: str, target_sr: int) -> np.ndarray:
    with open(path, "rb") as fh:
        return load_audio_bytes(fh.read(), target_sr)


def prepare(x: np.ndarray) -> np.ndarray:
    """Remove DC offset and scale to unit peak."""
    x = np.asarray(x, dtype=np.float64)
    if x.size == 0:
        return x
    x = x - x.mean()
    peak = np.max(np.abs(x))
    return x / peak if peak > 1e-9 else x
