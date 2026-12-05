"""Local AI Voice Intelligence Service
- Speech Recognition: faster-whisper (Whisper Small) using D:\\WhisperModels\\huggingface
- Audio Decoding: PyAV (av) to 16kHz mono float32 without external ffmpeg binary
- Clinical Extraction: Local Ollama gemma3:4b with strict JSON schema, negation & uncertainty preservation
- VRAM Management: Sequential GPU/CPU lock so Whisper and Gemma do not exceed 6 GB RTX 4050 VRAM
"""
from __future__ import annotations

import gc
import io
import json
import logging
import os
import re
import threading
import urllib.request
from typing import Any, Dict, List, Optional

import av
import numpy as np
import torch
from pydantic import BaseModel, Field

logger = logging.getLogger("anvaya.voice")

HF_CACHE_DIR = os.environ.get("ANVAYA_WHISPER_CACHE", r"D:\WhisperModels\huggingface")
WHISPER_MODEL_ID = os.environ.get("ANVAYA_WHISPER_MODEL", "Systran/faster-whisper-small")
OLLAMA_URL = os.environ.get("ANVAYA_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.environ.get("ANVAYA_OLLAMA_MODEL", "gemma3:4b")

_GPU_LOCK = threading.Lock()
_WHISPER_INSTANCE: Any = None


class VitalExtraction(BaseModel):
    heart_rate: Optional[float] = None
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    temperature: Optional[float] = None
    spo2: Optional[float] = None
    respiratory_rate: Optional[float] = None


class SOAPDraft(BaseModel):
    subjective: str = ""
    objective: str = ""
    assessment: str = ""
    plan: str = ""


class ClinicalExtractionSchema(BaseModel):
    patient_reported: Dict[str, Any] = Field(
        default_factory=lambda: {
            "symptoms": [],
            "negated_symptoms": [],
            "symptom_duration": None,
            "medical_history": [],
            "allergies_mentioned": [],
            "current_medications_mentioned": [],
        }
    )
    clinician_observed: Dict[str, Any] = Field(
        default_factory=lambda: {
            "vital_signs": VitalExtraction().model_dump(),
            "physical_findings": [],
            "laboratory_mentions": [],
        }
    )
    clinician_assessment: Dict[str, Any] = Field(
        default_factory=lambda: {
            "assessment_statements": [],
            "uncertain_possibilities": [],
            "treatment_plan": [],
            "follow_up_recommendations": [],
            "dates_mentioned": [],
        }
    )
    ai_interpretation: Dict[str, Any] = Field(
        default_factory=lambda: {
            "soap_draft": SOAPDraft().model_dump(),
            "clinical_summary": "",
            "missing_information": [],
            "contradictions_noted": [],
            "uncertainty_notes": "AI-generated draft from transcript; clinician verification required.",
        }
    )


def _get_whisper_model():
    global _WHISPER_INSTANCE
    if _WHISPER_INSTANCE is not None:
        return _WHISPER_INSTANCE
    os.environ["HF_HOME"] = HF_CACHE_DIR
    from faster_whisper import WhisperModel

    use_cuda = torch.cuda.is_available()
    device = "cuda" if use_cuda else "cpu"
    compute_type = "float16" if use_cuda else "int8"
    try:
        _WHISPER_INSTANCE = WhisperModel(
            WHISPER_MODEL_ID,
            device=device,
            compute_type=compute_type,
            download_root=HF_CACHE_DIR,
            local_files_only=True,
        )
    except Exception as exc:
        logger.warning("CUDA/local Whisper load fallback to CPU/default: %s", exc)
        _WHISPER_INSTANCE = WhisperModel(
            WHISPER_MODEL_ID,
            device="cpu",
            compute_type="int8",
            download_root=HF_CACHE_DIR,
        )
    return _WHISPER_INSTANCE


def release_whisper_vram() -> None:
    """Releases Whisper from VRAM before invoking Gemma 3 4B on 6 GB GPU."""
    global _WHISPER_INSTANCE
    if _WHISPER_INSTANCE is not None:
        _WHISPER_INSTANCE = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def decode_audio_bytes_to_16k(audio_bytes: bytes) -> np.ndarray:
    """Decodes WAV, WebM, OGG, MP3, or M4A audio bytes into 16 kHz mono float32 PCM using PyAV."""
    container = av.open(io.BytesIO(audio_bytes))
    resampler = av.audio.resampler.AudioResampler(format="fltp", layout="mono", rate=16000)
    chunks: List[np.ndarray] = []
    for frame in container.decode(audio=0):
        for resampled in resampler.resample(frame):
            arr = resampled.to_ndarray()
            chunks.append(arr.reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)


def _assign_speaker_heuristic(text: str, prev_speaker: str) -> tuple[str, float, str]:
    lower = text.lower()
    if any(k in lower for k in ["i have", "my pain", "i feel", "since yesterday", "i am taking", "mujhe", "mala"]):
        return "Patient", 0.55, "First-person symptom phrasing (single-mic heuristic; verify speaker)."
    if any(k in lower for k in ["bp is", "blood pressure", "heart rate", "spo2", "auscultation", "prescribe", "order ", "admit", "follow up"]):
        return "Doctor", 0.60, "Clinical examination/order phrasing (single-mic heuristic; verify speaker)."
    return "Unknown", 0.30, "Single-microphone audio cannot reliably separate speakers without voice enrollment."


def deduplicate_segments(existing_text: str, new_segments: List[Dict[str, Any]]) -> tuple[str, List[Dict[str, Any]]]:
    """Reconciles overlapping-window transcription segments without duplicating trailing phrases."""
    merged = existing_text.strip()
    accepted: List[Dict[str, Any]] = []
    for seg in new_segments:
        txt = seg.get("text", "").strip()
        if not txt:
            continue
        if merged:
            tail_words = merged.lower().split()[-6:]
            new_words = txt.lower().split()
            overlap = 0
            for k in range(min(len(tail_words), len(new_words)), 0, -1):
                if tail_words[-k:] == new_words[:k]:
                    overlap = k
                    break
            if overlap > 0:
                txt = " ".join(txt.split()[overlap:]).strip()
        if txt:
            merged = f"{merged} {txt}".strip()
            seg_copy = dict(seg)
            seg_copy["text"] = txt
            accepted.append(seg_copy)
    return merged, accepted


def transcribe_audio_bytes(
    audio_bytes: bytes,
    language: str = "auto",
    previous_transcript: str = "",
) -> Dict[str, Any]:
    """Transcribes audio bytes locally via faster-whisper Small on RTX 4050 / CPU."""
    waveform = decode_audio_bytes_to_16k(audio_bytes)
    if waveform.size == 0:
        raise ValueError("Audio stream contained no decodable samples.")

    lang_arg = None if language in ("auto", "", "hinglish") else language.split("-")[0]
    if waveform.size < 8000 or float(np.sqrt(np.mean(waveform ** 2))) < 0.001:
        return {"transcript": previous_transcript, "new_segments": [], "quality": "NO_SPEECH",
                "detected_language": lang_arg or "unknown", "model_used": WHISPER_MODEL_ID,
                "diarization_limitation": "Speaker identity is unverified."}

    with _GPU_LOCK:
        model = _get_whisper_model()
        segments_iter, info = model.transcribe(
            waveform,
            language=lang_arg,
            beam_size=5,
            vad_filter=True,
            vad_parameters={"min_speech_duration_ms": 250},
            condition_on_previous_text=False,
            temperature=0.0,
            hallucination_silence_threshold=1.0,
            word_timestamps=True,
        )
        segments: List[Dict[str, Any]] = []
        for seg in segments_iter:
            txt = seg.text.strip()
            if not txt:
                continue
            reliable = seg.avg_logprob >= -0.85 and seg.no_speech_prob < 0.6 and seg.compression_ratio <= 2.4
            if lang_arg is None and getattr(info, "language_probability", 0) < 0.75:
                reliable = False
            segments.append({
                "start": round(float(seg.start), 2),
                "end": round(float(seg.end), 2),
                "text": txt,
                "speaker": "Unknown",
                "quality": "RELIABLE" if reliable else "LOW_CONFIDENCE",
            })

    merged_text, accepted = deduplicate_segments(previous_transcript, segments)
    return {
        "transcript": merged_text,
        "new_segments": accepted,
        "quality": "NO_SPEECH" if not accepted else (
            "LOW_CONFIDENCE" if any(row["quality"] != "RELIABLE" for row in accepted) else "RELIABLE"
        ),
        "detected_language": getattr(info, "language", language),
        "language_probability": round(float(getattr(info, "language_probability", 0.0)), 3),
        "model_used": WHISPER_MODEL_ID,
        "diarization_limitation": (
            "Single-microphone clinical room audio has inherent speaker-separation limits; "
            "unattributed turns are marked Unknown and require clinician review."
        ),
    }


def _deterministic_clinical_fallback(transcript: str) -> Dict[str, Any]:
    """Negation-aware fallback parser when Ollama is unavailable or returns invalid JSON."""
    lower = transcript.lower()
    vitals: Dict[str, Optional[float]] = {
        "heart_rate": None, "systolic_bp": None, "diastolic_bp": None,
        "temperature": None, "spo2": None, "respiratory_rate": None,
    }
    hr_m = re.search(r"(?:heart rate|hr|pulse)\s*(?:is|of|:)?\s*(\d{2,3})", lower)
    if hr_m:
        vitals["heart_rate"] = float(hr_m.group(1))
    bp_m = re.search(r"(?:bp|blood pressure)\s*(?:is|of|:)?\s*(\d{2,3})\s*/\s*(\d{2,3})", lower)
    if bp_m:
        vitals["systolic_bp"] = float(bp_m.group(1))
        vitals["diastolic_bp"] = float(bp_m.group(2))
    spo2_m = re.search(r"(?:spo2|oxygen|saturation)\s*(?:is|of|:)?\s*(\d{2,3})", lower)
    if spo2_m:
        vitals["spo2"] = float(spo2_m.group(1))
    temp_m = re.search(r"(?:temp|temperature|fever)\s*(?:is|of|:)?\s*(\d{2,3}(?:\.\d)?)", lower)
    if temp_m:
        vitals["temperature"] = float(temp_m.group(1))
    rr_m = re.search(r"(?:respiratory rate|rr)\s*(?:is|of|:)?\s*(\d{1,2})", lower)
    if rr_m:
        vitals["respiratory_rate"] = float(rr_m.group(1))

    symptoms, negated = [], []
    for sym in ["fever", "chest pain", "cough", "shortness of breath", "dyspnea", "headache", "nausea", "dizziness"]:
        if re.search(rf"(?:denies|no|without|negative for)\s+{sym}", lower):
            negated.append(sym)
        elif sym in lower:
            symptoms.append(sym)

    payload = ClinicalExtractionSchema(
        patient_reported={
            "symptoms": symptoms,
            "negated_symptoms": negated,
            "symptom_duration": None,
            "medical_history": [],
            "allergies_mentioned": [],
            "current_medications_mentioned": [],
        },
        clinician_observed={
            "vital_signs": vitals,
            "physical_findings": [],
            "laboratory_mentions": [],
        },
        ai_interpretation={
            "soap_draft": {
                "subjective": f"Symptoms: {', '.join(symptoms) if symptoms else 'See transcript'}. Negated: {', '.join(negated) if negated else 'None documented'}.",
                "objective": f"Extracted vitals: {', '.join(f'{k}={v}' for k, v in vitals.items() if v is not None) or 'None stated in transcript.'}",
                "assessment": "Pending physician review of transcript.",
                "plan": "Pending clinician approval.",
            },
            "clinical_summary": transcript[:400],
            "missing_information": ["Verify allergies, vitals, and clinician assessment before committing."],
            "contradictions_noted": [],
            "uncertainty_notes": "Extracted using deterministic negation-aware parser (LLM fallback). Clinician review required.",
        },
    ).model_dump()
    payload["extraction_engine"] = "deterministic_fallback"
    return payload


def extract_clinical_structure(transcript: str) -> Dict[str, Any]:
    """Extracts structured clinical JSON using local Ollama gemma3:4b with strict schema validation."""
    if not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    # Free Whisper VRAM before invoking Gemma on 6 GB GPU
    with _GPU_LOCK:
        release_whisper_vram()

    system_prompt = (
        "You are a clinical documentation assistant. Extract ONLY facts explicitly stated in the transcript into strict JSON. "
        "NEVER invent vitals, lab values, diagnoses, medications, dosages, or dates. "
        "Preserve negation (e.g., 'denies chest pain' goes into negated_symptoms, NEVER symptoms). "
        "Preserve uncertainty (e.g., 'possible infection' goes into uncertain_possibilities, NEVER confirmed). "
        "Return ONLY valid JSON matching keys: patient_reported, clinician_observed, clinician_assessment, ai_interpretation."
    )
    user_prompt = (
        f"Transcript:\n{transcript}\n\n"
        "Return JSON with exact top-level keys:\n"
        '{"patient_reported":{"symptoms":[],"negated_symptoms":[],"symptom_duration":null,"medical_history":[],"allergies_mentioned":[],"current_medications_mentioned":[]},'
        '"clinician_observed":{"vital_signs":{"heart_rate":null,"systolic_bp":null,"diastolic_bp":null,"temperature":null,"spo2":null,"respiratory_rate":null},"physical_findings":[],"laboratory_mentions":[]},'
        '"clinician_assessment":{"assessment_statements":[],"uncertain_possibilities":[],"treatment_plan":[],"follow_up_recommendations":[],"dates_mentioned":[]},'
        '"ai_interpretation":{"soap_draft":{"subjective":"","objective":"","assessment":"","plan":""},"clinical_summary":"","missing_information":[],"contradictions_noted":[],"uncertainty_notes":""}}'
    )

    body = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 4096},
    }).encode("utf-8")

    try:
        req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = raw.get("message", {}).get("content", "")
        parsed = json.loads(content)
        validated = ClinicalExtractionSchema.model_validate(parsed).model_dump()
        validated["extraction_engine"] = f"ollama:{OLLAMA_MODEL}"
        return validated
    except Exception as exc:
        logger.warning("Ollama clinical extraction unavailable/invalid (%s); using deterministic fallback.", exc)
        return _deterministic_clinical_fallback(transcript)
