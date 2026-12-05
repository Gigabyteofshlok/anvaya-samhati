from app.services.voice_service import deduplicate_segments


def test_silence_skips_whisper(monkeypatch):
    import numpy as np
    from app.services import voice_service

    def unexpected_model_load():
        raise AssertionError("Silence must not reach Whisper")

    monkeypatch.setattr(voice_service, "decode_audio_bytes_to_16k", lambda _: np.zeros(48000))
    monkeypatch.setattr(voice_service, "_get_whisper_model", unexpected_model_load)
    result = voice_service.transcribe_audio_bytes(b"", previous_transcript="Earlier speech")
    assert result["quality"] == "NO_SPEECH"
    assert result["transcript"] == "Earlier speech"
    assert not result["new_segments"]


def test_streaming_overlap_is_removed_and_order_preserved():
    merged, segments = deduplicate_segments(
        "patient has chest pain",
        [
            {"start": 3.0, "end": 5.0, "text": "chest pain since yesterday"},
            {"start": 5.0, "end": 7.0, "text": "and mild cough"},
        ],
    )
    assert merged == "patient has chest pain since yesterday and mild cough"
    assert [row["text"] for row in segments] == ["since yesterday", "and mild cough"]


def test_empty_or_duplicate_audio_windows_do_not_create_segments():
    merged, segments = deduplicate_segments("", [{"text": ""}, {"text": "   "}])
    assert merged == ""
    assert segments == []
