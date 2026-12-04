"""visualization/shared/video_audio.py: the sound of a video export.

Criteria (video export, criteria 8, 10, 11):
  A. RecordedAudio takes the same calls as the live sound (emit_audio_tick): an advancing
     tick records the tones the live sound would submit (the chime first, then at most
     8 hits, same instruments); a call that does not advance records nothing.
  B. Each tone starts at the first sample of the video frame it was recorded in; before
     it the track is silent.
  C. The mix keeps the live limits: 8 queued tones per frame, 8 voices; it equals the
     live mixer fed the same tones frame by frame.
  D. The track lasts exactly the video (frames * sample_rate / fps samples, any fps);
     a tone still sounding at the end is cut.
  E. The same recording mixes to the same samples every time; WAV bytes too.

Usage:
    python unitTests/test_video_audio.py
"""
import io
from pathlib import Path
import sys
import unittest
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve")]

from primeatlas.visualization.shared.audio import (  # noqa: E402
    Instruments, LiveAudio, ToneMixer, resonance_chime_params, ring_hit_params,
)
from primeatlas.visualization.shared.video_audio import RecordedAudio  # noqa: E402
from primeatlas.visualization.rings.ring.ring_hud import emit_audio_tick  # noqa: E402


class FakeStream:
    def __init__(self, **kwargs):
        pass

    def start(self):
        pass

    def close(self):
        pass


def _live_submits(hits, resonance, instruments):
    live = LiveAudio(instruments, stream_factory=FakeStream)
    live.start()
    live.on_frame(hits, advancing=True, tracked_resonance=resonance)
    tones = []
    while not live.mixer.pending.empty():
        tones.append(live.mixer.pending.get_nowait())
    live.close()
    return tones


class Records(unittest.TestCase):

    def test_same_tones_as_live(self):
        instruments = Instruments("bell", "square", "choir")
        hits = [(i, p) for i, p in enumerate((2, 3, 5, 7, 11, 13, 17, 19, 23, 29))]
        rec = RecordedAudio(instruments)
        rec.frame = 4
        rec.on_frame(iter(hits), advancing=True, tracked_resonance=True)
        tones = [tone for frame, tone in rec.events]
        self.assertEqual(tones[0], resonance_chime_params(instruments), "the chime first")
        self.assertEqual(tones[1:], [ring_hit_params(i, p, instruments) for i, p in hits[:8]])
        self.assertEqual({frame for frame, _ in rec.events}, {4})
        live = _live_submits(iter(hits), True, instruments)
        self.assertEqual(live, tones[:len(live)], "the live queue keeps the first 8 of them")

    def test_not_advancing_records_nothing(self):
        rec = RecordedAudio(Instruments())
        rec.on_frame([(0, 2)], advancing=False)
        self.assertEqual(rec.events, [])

    def test_emit_audio_tick_drives_it(self):
        rec = RecordedAudio(Instruments())
        rec.frame = 2
        emit_audio_tick(rec, np.array([2, 3, 5]), np.array([True, False, True]),
                        {"to_resonance": 1}, True)
        self.assertEqual([tone.frequency for _, tone in rec.events],
                         [ring_hit_params(0, 2).frequency, ring_hit_params(2, 5).frequency])


class Mixes(unittest.TestCase):

    def test_tone_starts_at_its_frame(self):
        rec = RecordedAudio(Instruments())
        rec.frame = 3
        rec.on_frame([(5, 13)], advancing=True)
        track = rec.mix(frame_count=10, fps=30)
        start = 3 * 48000 // 30
        self.assertFalse(track[:start].any(), "silent before its frame")
        self.assertTrue(track[start:start + 100].any(), "sounds from its frame on")

    def test_equals_live_mixer_frame_by_frame(self):
        rec = RecordedAudio(Instruments())
        for frame in (0, 0, 1, 5):
            rec.frame = frame
            rec.on_frame([(i, p) for i, p in enumerate((2, 3, 5, 7, 11, 13, 17, 19, 23, 29))],
                         advancing=True, tracked_resonance=True)
        fps, frames = 25, 12
        mixer = ToneMixer(48000, 8, 8)
        expected = []
        for k in range(frames):
            for frame, tone in rec.events:
                if frame == k:
                    mixer.submit(tone)
            expected.append(mixer.render((k + 1) * 48000 // fps - k * 48000 // fps))
        np.testing.assert_array_equal(rec.mix(frames, fps), np.concatenate(expected))

    def test_length_and_cut(self):
        for fps, frames in ((30, 90), (7, 10), (60, 1), (24, 0)):
            rec = RecordedAudio(Instruments())
            rec.on_frame([(0, 2)], advancing=True, tracked_resonance=True)  # 6 s chime
            track = rec.mix(frames, fps)
            self.assertEqual(track.shape, (frames * 48000 // fps, 2), (fps, frames))
            self.assertEqual(track.dtype, np.float32)

    def test_same_recording_same_samples(self):
        rec = RecordedAudio(Instruments("sawtooth", "bell", "choir"))
        for frame in range(0, 30, 3):
            rec.frame = frame
            rec.on_frame([(frame % 7, 11)], advancing=True, tracked_resonance=frame == 9)
        first, second = rec.mix(30, 30), rec.mix(30, 30)
        np.testing.assert_array_equal(first, second)
        self.assertEqual(rec.wav_bytes(30, 30), rec.wav_bytes(30, 30))
        with wave.open(io.BytesIO(rec.wav_bytes(30, 30))) as w:
            self.assertEqual((w.getnchannels(), w.getframerate(), w.getnframes()),
                             (2, 48000, 30 * 48000 // 30))


if __name__ == "__main__":
    unittest.main()
