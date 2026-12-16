"""Tests for speaker assignment and stereo export independent of model weights."""
import numpy as np
import soundfile as sf

from backend.diarization import label_words
from backend.separation import read_stereo, write_track


def test_speaker_assignment_groups_adjacent_words_only():
    words = [{"text": "Prima", "timestamp": (0.0, 0.3)},
             {"text": "battuta.", "timestamp": (0.3, 0.8)},
             {"text": "Risposta!", "timestamp": (0.87, 1.24)},
             {"text": "Ancora.", "timestamp": (2.5, 2.9)}]
    turns = [{"start": 0.0, "end": 0.81, "speaker": 1},
             {"start": 0.85, "end": 1.6, "speaker": 2}]
    lines = label_words(words, turns, 3.0)
    assert [row["speaker"] for row in lines] == [1, 2, None]
    assert [row["text"] for row in lines] == ["Prima battuta.", "Risposta!", "Ancora."]


def test_stereo_write_keeps_channel_balance_and_bounds(tmp_path):
    alternating = np.sin(np.arange(4800) / 12).astype("float32")
    data = np.column_stack((2 * alternating, alternating))
    path = tmp_path / "ambiente à.wav"
    stats = write_track(path, data, 48000)
    samples = read_stereo(path)
    assert stats["channels"] == 2 and sf.info(path).subtype == "PCM_24"
    assert np.abs(samples).max() < 1
    assert np.allclose(samples[:, 0], 2 * samples[:, 1], atol=1e-6)
