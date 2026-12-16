"""DSP regressions use deterministic test signals, not substitute TTS output."""
from __future__ import annotations

import json

import numpy as np
import pytest
import soundfile as sf
from pydantic import ValidationError

from backend import audio


SR = 24_000


def tone(seconds=1, hz=320, amplitude=.25, sr=SR):
    return (amplitude * np.sin(np.arange(round(seconds * sr)) * 2 * np.pi * hz / sr)).astype("float32")


def peak_frequency(x):
    return np.argmax(abs(np.fft.rfft(x))) * SR / len(x)


@pytest.mark.parametrize("bad", [[], [0, 0], [.2, .2], [0, np.inf], [np.nan, 0]])
def test_invalid_audio_never_published(tmp_path, bad):
    path = tmp_path / "bad.wav"
    with pytest.raises(ValueError):
        audio.export_audio(np.asarray(bad), SR, path)
    assert not path.exists()


@pytest.mark.parametrize("fmt,rate,kbps", [
    ("wav", 24000, None), ("mp3", 48000, 192), ("flac", 16000, None), ("ogg", 24000, 80),
    ("ogg", 24000, None), ("ogg", 48000, None), ("mp3", 16000, None),
])
def test_unicode_roundtrip(tmp_path, fmt, rate, kbps):
    path = tmp_path / "Città di 春" / ("esportazione 1." + fmt)
    x = tone()
    result = audio.export_audio(x, SR, path, sample_rate=rate, bitrate=kbps)
    json.dumps(result, allow_nan=False)
    restored, decoded_rate = audio.read_audio(path)
    assert decoded_rate == rate
    assert result["sample_rate"] == rate
    assert result["duration"] == pytest.approx(1, abs=.05)
    assert result["peak_db"] == pytest.approx(-12, abs=1.5)
    assert result["bytes"] == path.stat().st_size > 500
    assert np.isfinite(restored).all()
    assert np.max(abs(restored)) < 1
    if fmt in {"wav", "flac"}:
        assert sf.info(path).subtype == "PCM_24"


def test_decodes_local_video_and_m4a(tmp_path):
    wav = tmp_path / "Sorgente è.wav"
    sf.write(wav, tone(), SR)
    for extension in ("mp4", "m4a"):
        dest = tmp_path / f"clip 休日.{extension}"
        video = ["-f", "lavfi", "-i", "color=s=32x32:d=1", "-c:v", "mpeg4"] if extension == "mp4" else []
        audio._ffmpeg(["-i", str(wav), *video, "-c:a", "aac", str(dest)])
        x, rate = audio.read_audio(dest, 16000)
        assert rate == 16000
        assert len(x) / rate == pytest.approx(1, abs=.06)
        assert .1 < np.max(abs(x)) < .4


def test_invalid_bitrate(tmp_path):
    with pytest.raises(ValueError, match="Bitrate MP3"):
        audio.export_audio(tone(), SR, tmp_path / "bad.mp3", bitrate=320)
    with pytest.raises(ValueError, match="OGG"):
        audio.export_audio(tone(), SR, tmp_path / "bad.ogg", bitrate=192)
    assert not list(tmp_path.iterdir())


def test_no_playlists_or_filter_injection(tmp_path):
    src = tmp_path / "private.wav"
    sf.write(src, tone(), SR)
    playlist = tmp_path / "disguised.wav"
    playlist.write_text("ffconcat version 1.0\nfile 'private.wav'\n", encoding="utf-8")
    with pytest.raises(ValueError):
        audio.read_audio(playlist)
    with pytest.raises(ValidationError):
        audio.apply_effects(tone(), SR, {"bass": "1,amovie=private.wav"})
    with pytest.raises(ValidationError):
        audio.apply_effects(tone(), SR, {"lufs": float("nan")})


def test_reference_trimming_noise_and_source_preservation(tmp_path):
    src, dest = tmp_path / "original.wav", tmp_path / "prepared.wav"
    signal = np.concatenate((tone(.2, amplitude=.0001), tone(), tone(.2, amplitude=.0001)))
    sf.write(src, np.column_stack((signal, signal)), SR)
    original = src.read_bytes()
    stats = audio.analyze(signal, SR)
    assert stats["noise_db"] == pytest.approx(-83, abs=1)
    assert stats["contrast_db"] > 65
    report = audio.prepare_reference([src, src], dest, sr=16000)
    assert report["duration"] == pytest.approx(2.65, abs=.03)
    assert sf.info(dest).channels == 1
    assert src.read_bytes() == original
    with pytest.raises(ValueError):
        audio.prepare_reference([src], src)
    with pytest.raises(ValueError):
        audio.prepare_reference([src], tmp_path / "bad.wav", start=1.1, end=1.0)
    with pytest.raises(FileExistsError):
        audio.export_audio(tone(), SR, src)
    assert src.read_bytes() == original


def test_join_keeps_interior_silence_and_fades_without_source_edits():
    x = np.concatenate([tone(.3), np.zeros(SR), tone(.3)])
    original = x.copy()
    output = audio.join_segments([x, x], SR, pauses=[.25])
    assert len(output) / SR == pytest.approx(3.45)
    assert np.all(output[len(x)-1:len(x)+SR//4+1] == 0)
    np.testing.assert_array_equal(x, original)


def test_pitch_and_speed_are_independent():
    x = tone(3)
    pitched = audio.apply_effects(x, SR, {"pitch": 12})
    assert peak_frequency(pitched) == pytest.approx(640, abs=5)
    assert len(pitched) / SR == pytest.approx(3, abs=.08)
    sped = audio.apply_effects(x, SR, {"speed": 1.5})
    assert peak_frequency(sped) == pytest.approx(320, abs=5)
    assert len(sped) / SR == pytest.approx(2, abs=.08)
    slow = audio.apply_effects(x, SR, {"speed": .5, "pitch": 12})
    assert peak_frequency(slow) == pytest.approx(640, abs=5)
    assert len(slow) / SR == pytest.approx(6, abs=.2)


def test_effects_and_loudness():
    x = tone(4)
    original = x.copy()
    fx = audio.Effects(
        trim_start=.2, trim_end=3.2, fade_in=.05, fade_out=.05, bass=2, treble=-2,
        denoise=8, deesser=.5, reverb=.15, compressor=3, lufs=-20, limiter=-1,
    )
    y = audio.apply_effects(x, SR, fx)
    assert len(y) / SR == pytest.approx(3, abs=.05)
    assert -24 < audio.analyze(y, SR)["rms_db"] < -16
    assert np.isfinite(y).all()
    protected = audio.apply_effects(x, SR, {"volume": 24, "limiter": -3})
    assert audio.analyze(protected, SR)["peak_db"] <= -3
    normalized = audio.apply_effects(x, SR, {"normalize": True, "limiter": -2})
    assert audio.analyze(normalized, SR)["peak_db"] == pytest.approx(-2, abs=.1)
    np.testing.assert_array_equal(x, original)


def test_mix_solo_mute_gain_timeline_and_trim(tmp_path):
    src = tmp_path / "take.wav"
    sf.write(src, tone(), SR)
    tracks = [
        {"clips": [{"path": src, "start": 2}]},
        {"solo": True, "volume": -6, "clips": [
            {"path": src, "start": .5, "trim_start": .1, "trim_end": .9, "fade_in": .1, "fade_out": .2},
        ]},
        {"mute": True, "clips": [{"path": "missing.wav"}]},
    ]
    solo = audio.mix_tracks(tracks, SR)
    assert len(solo) / SR == pytest.approx(1.3)
    assert np.max(np.abs(solo[:SR//2])) == 0
    assert np.max(np.abs(solo)) == pytest.approx(.125, abs=.002)
    assert np.max(np.abs(solo[-120:])) < .01
    tracks[1]["solo"] = False
    mix = audio.mix_tracks(tracks, SR)
    assert len(mix) == 3 * SR
    assert np.max(np.abs(mix)) == pytest.approx(.25, abs=.002)
    with pytest.raises(ValueError):
        audio.mix_tracks([{"mute": True, "clips": []}], SR)
    with pytest.raises(ValueError, match="RAM"):
        audio.mix_tracks([{"clips": [{"path": src, "start": 10**12}]}], SR)


def test_long_text_respects_sentences_numbers_and_abbreviations():
    sentence = "La dott.ssa Bianchi arriva alle 13.30. Mr. Smith agrees!"
    source = "\n\n".join([sentence] * 500)
    chunks = audio.split_text(source, max_chars=44)
    assert len(chunks) == 1000
    assert " ".join(chunks) == " ".join(source.split())
    assert chunks[:2] == ["La dott.ssa Bianchi arriva alle 13.30.", "Mr. Smith agrees!"]
    assert audio.punctuation_pauses(chunks) == [.22] * 999
    assert audio.split_text("a" * 51, 25) == ["a" * 25, "a" * 25, "a"]
    assert audio.split_text("Ciao! Il dott. Rossi arriva.", 15)[0] == "Ciao!"
    assert audio.split_text("Hello! Mr. Smith would agree.", 14)[0] == "Hello!"
    with pytest.raises(ValueError):
        audio.split_text(" \t \n")


def test_mic_webm_and_mono_source(tmp_path):
    dest = tmp_path / "mic.webm"
    audio._ffmpeg([*audio._pipe_input(SR), "-c:a", "libopus", str(dest)], tone().tobytes())
    data, rate = audio.read_audio(dest, 16000)
    assert rate == 16000
    assert np.max(abs(data)) == pytest.approx(.25, abs=.05)
    one_frame = tmp_path / "stereo.wav"
    sf.write(one_frame, np.array([[.25, .75]]), SR)
    frame, rate = audio.read_audio(one_frame)
    assert frame.tolist() == [.5]
