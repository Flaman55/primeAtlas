"""
video_audio.py -- the sound track of a video export.

RecordedAudio takes the calls the live sound takes (emit_audio_tick: `mixer.sample_rate`,
on_frame) and records each advancing tick's tones (audio.tick_tones) with the video frame
they belong to; the export loop sets `frame` before each frame's step. mix() then feeds
them, frame by frame, to the live ToneMixer -- the same queue and voice limits as the
live sound -- each tone starting at the first sample of its frame. The track lasts
exactly the video; a tone still sounding at the end is cut. No device is opened.
"""
import io
import wave

import numpy as np

from primeatlas.visualization.shared.audio import Instruments, ToneMixer, tick_tones


class RecordedAudio:
    def __init__(self, instruments=Instruments(), sample_rate=48000, max_voices=8, max_events=8):
        self.instruments = instruments
        self.mixer = ToneMixer(sample_rate, max_voices, max_events)
        self.frame = 0
        self.events = []    # (frame index, Tone) in submit order

    def on_frame(self, hits=(), *, advancing, tracked_resonance=False):
        """hits are ordered (active-list index, prime) pairs, as for LiveAudio."""
        if not advancing:
            return
        for tone in tick_tones(hits, tracked_resonance, self.instruments, self.mixer.max_events):
            self.events.append((self.frame, tone))

    def mix(self, frame_count, fps):
        """Stereo float32 samples, frame_count * sample_rate // fps of them; video frame k
        covers samples [k * rate // fps, (k + 1) * rate // fps)."""
        rate = self.mixer.sample_rate
        mixer = ToneMixer(rate, self.mixer.max_voices, self.mixer.max_events)
        by_frame = {}
        for frame, tone in self.events:
            by_frame.setdefault(frame, []).append(tone)
        blocks = [np.zeros((0, 2), dtype=np.float32)]
        for k in range(frame_count):
            for tone in by_frame.get(k, ()):
                mixer.submit(tone)
            blocks.append(mixer.render((k + 1) * rate // fps - k * rate // fps))
        return np.concatenate(blocks)

    def wav_bytes(self, frame_count, fps):
        """mix() as a 16-bit stereo WAV file."""
        samples = np.round(self.mix(frame_count, fps) * 32767).astype("<i2")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(self.mixer.sample_rate)
            w.writeframes(samples.tobytes())
        return buffer.getvalue()
