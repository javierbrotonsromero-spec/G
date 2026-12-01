"""Original relaxing background music, synthesized from scratch (no samples,
no third-party recordings -> no copyright claims).

ambient(duration, seed) -> mono float array at 44.1 kHz, peak ~1.0:
  * warm pads: detuned triangle/sine stacks of maj9 / m9 / maj7 / 6sus chords,
    slow attack and release, gently low-passed
  * soft celesta-like bells playing a sparse arpeggio over the chords
  * long diffuse reverb (convolution with a decaying noise tail)
Tempo 72 bpm, 2 bars per chord. Fades in/out briefly so the Short loops."""
import numpy as np

SR = 44100
# C major-ish progression, voiced low-mid (MIDI note numbers)
CHORDS = [
    [48, 55, 59, 62, 64],      # Cmaj9  (C G B D E)
    [45, 52, 55, 59, 60],      # Am9    (A E G B C)
    [41, 48, 52, 55, 57],      # Fmaj7/9 (F C E G A)
    [43, 50, 52, 55, 60],      # G6sus  (G D E G C)
]


def _hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def _lp_fft(x, cutoff, slope=2.0):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1.0 / np.sqrt(1 + (f / cutoff) ** (2 * slope))
    return np.fft.irfft(X, len(x))


def _reverb(x, seconds=3.2, mix=0.45, seed=0):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t * 6.9 / seconds)
    ir = _lp_fft(ir, 3500, 1.5)
    ir[: int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))
    ir /= np.sqrt((ir ** 2).sum())
    m = len(x) + n
    L = 1 << int(np.ceil(np.log2(m)))
    wet = np.fft.irfft(np.fft.rfft(x, L) * np.fft.rfft(ir, L), L)[: len(x)]
    wet *= np.abs(x).max() / (np.abs(wet).max() + 1e-9)
    return (1 - mix) * x + mix * wet


def ambient(duration, seed=0, bpm=72.0):
    rng = np.random.default_rng(seed)
    n = int(duration * SR) + SR
    t = np.arange(n) / SR
    beat = 60.0 / bpm
    bar = 4 * beat
    chord_len = 2 * bar
    pad = np.zeros(n)
    bells = np.zeros(n)
    k = 0
    start = 0.0
    while start < duration + 0.5:
        notes = CHORDS[k % len(CHORDS)]
        i0 = int(start * SR)
        L = int((chord_len + 1.5) * SR)                 # overlap into the next chord
        tt = np.arange(L) / SR
        env = np.minimum(1, tt / 1.2) * np.clip((chord_len + 1.5 - tt) / 1.5, 0, 1)
        seg = np.zeros(L)
        for nn in notes:
            f = _hz(nn)
            for det in (-0.07, 0.0, 0.07):              # cents-ish detune -> warmth
                ff = f * 2 ** (det / 12)
                ph = rng.uniform(0, 2 * np.pi)
                tri = 2 / np.pi * np.arcsin(np.sin(2 * np.pi * ff * tt + ph))
                seg += (0.55 * tri + 0.45 * np.sin(2 * np.pi * ff * tt + ph)) / 3
        seg *= env / len(notes)
        j = min(n, i0 + L)
        pad[i0:j] += seg[: j - i0]
        # bells: a sparse arpeggio, one note every half beat with gaps
        arp = [notes[2] + 12, notes[3] + 12, notes[4] + 12, notes[1] + 24, notes[4] + 12, notes[3] + 12]
        for q in range(int(chord_len / (beat / 2))):
            if rng.random() < 0.35:
                continue
            tb = start + q * beat / 2 + rng.uniform(-0.01, 0.01)
            nb = arp[q % len(arp)]
            ib = max(0, int(tb * SR))
            Lb = int(2.2 * SR)
            tb_ = np.arange(Lb) / SR
            f = _hz(nb)
            bell = (np.sin(2 * np.pi * f * tb_) + 0.25 * np.sin(2 * np.pi * 2.0 * f * tb_)
                    * np.exp(-tb_ * 3) + 0.08 * np.sin(2 * np.pi * 3.01 * f * tb_) * np.exp(-tb_ * 6))
            bell *= np.exp(-tb_ * 1.6) * np.minimum(1, tb_ / 0.004) * rng.uniform(0.55, 0.9)
            jb = min(n, ib + Lb)
            if ib < n:
                bells[ib:jb] += bell[: jb - ib]
        start += chord_len
        k += 1
    pad = _lp_fft(pad, 1400, 1.5)
    bells = _lp_fft(bells, 5000, 1.0)
    mixd = pad / (np.abs(pad).max() + 1e-9) * 0.8 + bells / (np.abs(bells).max() + 1e-9) * 0.28
    mixd = _reverb(mixd, 3.5, 0.5, seed)
    mixd = mixd[: int(duration * SR)]
    # short fades so the loop point is clean
    fi, fo = int(0.25 * SR), int(0.6 * SR)
    mixd[:fi] *= np.linspace(0, 1, fi)
    mixd[-fo:] *= np.linspace(1, 0, fo)
    return mixd / (np.abs(mixd).max() + 1e-9)
