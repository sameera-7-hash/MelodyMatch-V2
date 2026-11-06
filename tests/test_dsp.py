import numpy as np
import pytest

from mm2.config import Config
from mm2.dsp.fft import fft_radix2, ifft_radix2
from mm2.dsp.salience import melody_f0
from mm2.dsp.windows import frame_signal, hamming, hann
from mm2.dsp.yin import yin_f0
from mm2.melody.contour import hz_to_midi
from mm2.synth import _tone

CFG = Config()


def cents(f, ref):
    return 1200.0 * np.log2(f / ref)


# ---------------------------------------------------------------- FFT / windows
@pytest.mark.parametrize("n", [1, 2, 8, 64, 1024])
def test_fft_matches_numpy(n):
    x = np.random.default_rng(n).normal(size=n) + 1j * np.random.default_rng(n + 1).normal(size=n)
    assert np.allclose(fft_radix2(x), np.fft.fft(x), atol=1e-9)


def test_ifft_roundtrip():
    x = np.random.default_rng(0).normal(size=256)
    assert np.allclose(ifft_radix2(fft_radix2(x)).real, x, atol=1e-9)


def test_fft_rejects_non_power_of_two():
    with pytest.raises(ValueError):
        fft_radix2(np.ones(12))


def test_window_properties():
    assert np.isclose(hann(1024).sum(), 512.0)            # periodic Hann sums to N/2
    assert np.isclose(hann(65, periodic=False)[0], 0.0)
    assert np.isclose(hamming(65, periodic=False)[0], 0.08)
    assert np.allclose(hann(65, periodic=False), hann(65, periodic=False)[::-1])


def test_frame_signal_shapes_and_content():
    x = np.arange(10.0)
    f = frame_signal(x, 4, 3)
    assert f.shape == (3, 4)
    assert np.array_equal(f[1], [3, 4, 5, 6])
    assert np.array_equal(f[2], [6, 7, 8, 9])


# ---------------------------------------------------------------- YIN
@pytest.mark.parametrize("freq", [100.0, 150.0, 261.63, 440.0, 880.0])
def test_yin_pure_tone_accuracy(freq):
    t = np.arange(int(1.0 * CFG.sr)) / CFG.sr
    x = np.sin(2 * np.pi * freq * t)
    f0, voiced, _, _ = yin_f0(x, CFG)
    assert voiced[5:-10].mean() > 0.95
    assert abs(cents(np.median(f0[voiced]), freq)) < 10.0


def test_yin_no_octave_error_when_fundamental_is_weak():
    # strong 2nd/3rd harmonic, weak fundamental: the perceived pitch is still 200 Hz
    t = np.arange(CFG.sr) / CFG.sr
    x = 0.3 * np.sin(2 * np.pi * 200 * t) + np.sin(2 * np.pi * 400 * t) + 0.8 * np.sin(2 * np.pi * 600 * t)
    f0, voiced, _, _ = yin_f0(x, CFG)
    assert abs(cents(np.median(f0[voiced]), 200.0)) < 15.0


def test_yin_silence_and_noise_are_unvoiced():
    assert yin_f0(np.zeros(CFG.sr), CFG)[1].mean() == 0.0
    noise = np.random.default_rng(0).normal(size=CFG.sr)
    assert yin_f0(noise, CFG)[1].mean() < 0.2


# ---------------------------------------------------------------- salience (polyphonic)
def test_salience_finds_melody_over_chord_pad():
    sr = CFG.sr
    notes = [(67, 0.5), (69, 0.5), (72, 0.5), (71, 0.5), (67, 0.5), (64, 0.5)]
    mel, truth = [], []
    for m, d in notes:
        n = int(d * sr)
        mel.append(_tone(np.full(n, float(m)), sr, (1, .5, .33, .25)))
        truth += [m] * int(d * sr / CFG.sal_hop)
    mel = np.concatenate(mel)
    pad = sum(_tone(np.full(len(mel), float(b)), sr, (1, .5, .3)) for b in (48, 52, 55)) * 0.35
    f0, voiced, fps = melody_f0(mel + pad, CFG)
    m = hz_to_midi(f0)
    n = min(len(m), len(truth))
    err = np.abs(m[:n] - np.array(truth[:n]))
    assert (err < 0.75).mean() > 0.85        # >85% of frames within 75 cents of the true melody note
