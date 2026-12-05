from pathlib import Path
import numpy as np
from PIL import Image
from ml.inference.chestmnist import predict_chestmnist

def test_chestmnist_artifact_infers_on_compatible_png(tmp_path):
    path = Path(tmp_path) / "chest.png"
    Image.fromarray(np.zeros((28, 28), dtype=np.uint8)).save(path)
    result = predict_chestmnist(str(path))
    assert result["model_version"] == "chestmnist_cnn_v1"
    assert len(result["labels"]) == 14
    assert all(0 <= row["probability"] <= 1 for row in result["labels"])
