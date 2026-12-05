"""Real PyTorch ChestMNIST inference + Grad-CAM explainability service."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import torch
from PIL import Image

from ml.training.train_chestmnist import ChestMNISTResNet, LABELS

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS_PATH = ROOT / "models" / "chestmnist_cnn_v1.pt"
META_PATH = ROOT / "metadata" / "chestmnist_cnn_v1.json"


@lru_cache(maxsize=1)
def load_chestmnist_model() -> tuple[ChestMNISTResNet, list[str], str]:
    if not WEIGHTS_PATH.exists():
        raise FileNotFoundError(f"ChestMNIST weights not found at {WEIGHTS_PATH}")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ckpt = torch.load(WEIGHTS_PATH, map_location=dev, weights_only=True)
    labels = ckpt.get("labels", LABELS)
    model = ChestMNISTResNet(len(labels))
    model.load_state_dict(ckpt["state_dict"])
    model.to(dev).eval()
    return model, labels, dev


def get_chestmnist_metadata() -> dict:
    if META_PATH.exists():
        return json.loads(META_PATH.read_text(encoding="utf-8"))
    return {"model_name": "chestmnist_cnn", "labels": LABELS, "research_only": True}


def _generate_gradcam(
    model: ChestMNISTResNet,
    tensor: torch.Tensor,
    target_idx: int,
    orig_img: Image.Image,
    heatmap_out_path: str,
) -> Optional[str]:
    activations = []
    gradients = []

    def fwd_hook(_mod, _inp, out):
        activations.append(out.detach())

    def bwd_hook(_mod, _gin, gout):
        gradients.append(gout[0].detach())

    h1 = model.layer3.register_forward_hook(fwd_hook)
    h2 = model.layer3.register_full_backward_hook(bwd_hook)
    try:
        model.zero_grad()
        logits = model(tensor)
        logits[0, target_idx].backward()
        if not activations or not gradients:
            return None
        act = activations[0][0]
        grad = gradients[0][0]
        weights = grad.mean(dim=(1, 2), keepdim=True)
        cam = torch.relu((weights * act).sum(dim=0)).cpu().numpy()
        if cam.max() > 0:
            cam = cam / cam.max()
        cam_uint8 = (cam * 255).astype(np.uint8)
        cam_img = Image.fromarray(cam_uint8, mode="L").resize((224, 224), Image.BILINEAR)
        cam_arr = np.asarray(cam_img, dtype=np.float32) / 255.0

        base = orig_img.convert("RGB").resize((224, 224), Image.BILINEAR)
        base_arr = np.asarray(base, dtype=np.float32)

        # Red-Amber-Blue heatmap overlay
        heat = np.zeros_like(base_arr)
        heat[:, :, 0] = np.clip(cam_arr * 255.0, 0, 255)
        heat[:, :, 1] = np.clip((1.0 - np.abs(cam_arr - 0.5) * 2.0) * 180.0, 0, 255)
        heat[:, :, 2] = np.clip((1.0 - cam_arr) * 120.0, 0, 255)

        blended = np.clip(0.60 * base_arr + 0.40 * heat, 0, 255).astype(np.uint8)
        os.makedirs(os.path.dirname(heatmap_out_path), exist_ok=True)
        Image.fromarray(blended).save(heatmap_out_path, format="PNG")
        return heatmap_out_path
    finally:
        h1.remove()
        h2.remove()


def analyze_chest_xray(
    image_path: str,
    study_type: str,
    body_region: str,
    heatmap_out_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Runs real ChestMNIST CNN inference on chest X-ray images; never fabricates predictions for unsupported modalities."""
    st_upper = (study_type or "").upper()
    region_lower = (body_region or "").lower()
    ext = Path(image_path).suffix.lower()

    if st_upper != "XRAY" or ("chest" not in region_lower and "thorax" not in region_lower and "lung" not in region_lower):
        return {
            "status": "NOT_SUPPORTED",
            "message": f"Automated ChestMNIST model only supports Chest X-Ray (XRAY) studies. {study_type} ({body_region}) requires radiologist review.",
            "findings_detected": [],
            "probabilities": {},
            "confidence_score": None,
            "model_architecture": "ChestMNISTResNet-v1.0.0",
            "heatmap_generated": False,
            "disclaimer": "No automated model prediction generated for non-Chest-X-ray modality.",
        }

    if ext == ".dcm":
        return {
            "status": "UNSUPPORTED_FORMAT",
            "message": "Raw DICOM pixel decoding is not enabled for the 28x28 PNG/JPEG ChestMNIST prototype. Persisted for radiologist review.",
            "findings_detected": [],
            "probabilities": {},
            "confidence_score": None,
            "model_architecture": "ChestMNISTResNet-v1.0.0",
            "heatmap_generated": False,
            "disclaimer": "Educational ChestMNIST model accepts PNG/JPEG images only.",
        }

    model, labels, dev = load_chestmnist_model()
    orig_img = Image.open(image_path).convert("L")
    resized = orig_img.resize((28, 28), Image.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    tensor = torch.tensor(arr[None, None, :, :], dtype=torch.float32, device=dev)

    with torch.no_grad():
        probs = torch.sigmoid(model(tensor))[0].cpu().numpy()

    prob_map = {label: round(float(probs[i]), 4) for i, label in enumerate(labels)}
    ranked = sorted(prob_map.items(), key=lambda kv: kv[1], reverse=True)
    detected = [
        {"label": label, "probability": score, "flagged": score >= 0.5}
        for label, score in ranked
        if score >= 0.35
    ][:5]

    top_label, top_score = ranked[0]
    top_idx = labels.index(top_label)
    saved_heatmap = None
    if heatmap_out_path:
        saved_heatmap = _generate_gradcam(model, tensor, top_idx, orig_img, heatmap_out_path)

    meta = get_chestmnist_metadata()
    return {
        "status": "COMPLETED",
        "message": (
            f"ChestMNIST Residual CNN evaluated 14 thoracic labels. Highest signal: {top_label.replace('_', ' ').title()} ({top_score:.1%})."
        ),
        "top_finding": top_label,
        "confidence_score": top_score,
        "findings_detected": detected,
        "probabilities": prob_map,
        "model_architecture": meta.get("architecture", "ChestMNISTResNet"),
        "model_version": meta.get("model_version", "1.0.0"),
        "macro_auroc": meta.get("macro_auroc"),
        "heatmap_generated": bool(saved_heatmap),
        "heatmap_path": saved_heatmap,
        "disclaimer": (
            "Educational ChestMNIST (28x28) research prototype. Not clinically validated for diagnostic use; radiologist verification required."
        ),
    }
