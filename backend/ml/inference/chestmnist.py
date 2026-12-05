"""Local ChestMNIST research-model inference for validated PNG/JPEG chest radiographs only."""
from pathlib import Path
import json
import numpy as np
import torch
from PIL import Image
from ml.training.train_chestmnist import ChestMNISTResNet

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / "models" / "chestmnist_cnn_v1.pt"
METADATA = ROOT / "metadata" / "chestmnist_cnn_v1.json"
_model = None

def preprocess_image(path: str):
    image = Image.open(path).convert("L").resize((28, 28))
    array = np.asarray(image, dtype=np.float32) / 255.0
    return torch.from_numpy(array).unsqueeze(0).unsqueeze(0)

def predict_chestmnist(path: str):
    global _model
    if not WEIGHTS.exists() or not METADATA.exists():
        raise FileNotFoundError("ChestMNIST research artifact is not installed.")
    metadata = json.loads(METADATA.read_text())
    if _model is None:
        checkpoint = torch.load(WEIGHTS, map_location="cpu", weights_only=True)
        _model = ChestMNISTResNet(); _model.load_state_dict(checkpoint["state_dict"]); _model.eval()
    with torch.no_grad(): probabilities = torch.sigmoid(_model(preprocess_image(path))).squeeze(0).tolist()
    labels = [{"label": label, "probability": round(float(probability), 6)} for label, probability in zip(metadata["labels"], probabilities)]
    return {"model_version": "chestmnist_cnn_v1", "dataset": "ChestMNIST", "labels": labels,
            "limitations": "Research-only 28Ã—28 ChestMNIST model. Output is not a diagnosis and requires radiologist review."}

