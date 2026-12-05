"""Train a research-only 14-label ChestMNIST Residual CNN with val checkpointing and full test evaluation."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support, roc_auc_score
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "DATASETS" / "chestmnist.npz"
OUT = Path(__file__).resolve().parents[1]

LABELS = [
    "atelectasis",
    "cardiomegaly",
    "effusion",
    "infiltration",
    "mass",
    "nodule",
    "pneumonia",
    "pneumothorax",
    "consolidation",
    "edema",
    "emphysema",
    "fibrosis",
    "pleural_thickening",
    "hernia",
]


class ResidualBlock(nn.Module):
    def __init__(self, in_ch: int, out_ch: int, stride: int = 1):
        super().__init__()
        self.conv1 = nn.Conv2d(in_ch, out_ch, 3, stride=stride, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(out_ch)
        self.conv2 = nn.Conv2d(out_ch, out_ch, 3, stride=1, padding=1, bias=False)
        self.bn2 = nn.BatchNorm2d(out_ch)
        self.relu = nn.ReLU(inplace=True)
        self.shortcut = (
            nn.Sequential(
                nn.Conv2d(in_ch, out_ch, 1, stride=stride, bias=False),
                nn.BatchNorm2d(out_ch),
            )
            if stride != 1 or in_ch != out_ch
            else nn.Identity()
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out = self.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        out = self.relu(out + self.shortcut(x))
        return out


class ChestMNISTResNet(nn.Module):
    def __init__(self, num_classes: int = 14):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(1, 32, 3, padding=1, bias=False),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
        )
        self.layer1 = ResidualBlock(32, 32, stride=1)
        self.layer2 = ResidualBlock(32, 64, stride=2)
        self.layer3 = ResidualBlock(64, 128, stride=2)
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.drop = nn.Dropout(0.2)
        self.fc = nn.Linear(128, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.stem(x)
        x = self.layer1(x)
        x = self.layer2(x)
        x = self.layer3(x)
        x = self.pool(x).flatten(1)
        return self.fc(self.drop(x))


def _evaluate(model: nn.Module, images: np.ndarray, labels: np.ndarray, dev: str) -> tuple[dict, float, float]:
    model.eval()
    tx = torch.tensor(images[:, None] / 255.0, dtype=torch.float32)
    probs = []
    with torch.no_grad():
        for (a,) in DataLoader(TensorDataset(tx), batch_size=512):
            probs.append(torch.sigmoid(model(a.to(dev))).cpu())
    p = torch.cat(probs).numpy()
    metrics = {}
    aurocs = []
    f1s = []
    for i, name in enumerate(LABELS):
        y_true = labels[:, i]
        y_pred = (p[:, i] >= 0.5).astype(int)
        auroc = float(roc_auc_score(y_true, p[:, i]))
        pr, re, f1, _ = precision_recall_fscore_support(y_true, y_pred, zero_division=0, average="binary")
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
        metrics[name] = {
            "auroc": round(auroc, 4),
            "precision": round(float(pr), 4),
            "recall": round(float(re), 4),
            "f1": round(float(f1), 4),
            "confusion_matrix": {"tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn)},
        }
        aurocs.append(auroc)
        f1s.append(float(f1))
    return metrics, round(float(np.mean(aurocs)), 4), round(float(np.mean(f1s)), 4)


def main(epochs: int = 10) -> None:
    torch.manual_seed(42)
    np.random.seed(42)
    d = np.load(DATA)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = ChestMNISTResNet(len(LABELS)).to(dev)

    x_train = torch.tensor(d["train_images"][:, None] / 255.0, dtype=torch.float32)
    y_train = torch.tensor(d["train_labels"], dtype=torch.float32)
    pos_counts = y_train.sum(0).clamp(min=1.0)
    pos_weight = torch.clamp((len(y_train) - pos_counts) / pos_counts, max=15.0).to(dev)

    optimizer = torch.optim.AdamW(model.parameters(), lr=1.5e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)

    best_val_auroc = -1.0
    best_state = None

    for epoch in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        for a, b in DataLoader(TensorDataset(x_train, y_train), batch_size=256, shuffle=True):
            optimizer.zero_grad()
            loss = criterion(model(a.to(dev)), b.to(dev))
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item())
        scheduler.step()
        _, val_macro_auroc, val_macro_f1 = _evaluate(model, d["val_images"], d["val_labels"], dev)
        print(f"Epoch {epoch}/{epochs} loss={total_loss:.3f} val_macro_auroc={val_macro_auroc} val_macro_f1={val_macro_f1}")
        if val_macro_auroc > best_val_auroc:
            best_val_auroc = val_macro_auroc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)

    test_metrics, test_macro_auroc, test_macro_f1 = _evaluate(model, d["test_images"], d["test_labels"], dev)
    OUT.joinpath("models").mkdir(parents=True, exist_ok=True)
    OUT.joinpath("metadata").mkdir(parents=True, exist_ok=True)

    torch.save(
        {
            "state_dict": model.cpu().state_dict(),
            "labels": LABELS,
            "version": "1.0.0",
            "architecture": "ChestMNISTResNet",
            "input_size": 28,
        },
        OUT / "models" / "chestmnist_cnn_v1.pt",
    )
    meta = {
        "model_name": "chestmnist_cnn",
        "model_version": "1.0.0",
        "architecture": "ChestMNISTResNet (3-stage 2D Residual CNN)",
        "training_date": date.today().isoformat(),
        "device_used": dev,
        "epochs": epochs,
        "dataset": "ChestMNIST (MedMNIST v2, 28x28 grayscale)",
        "dataset_splits": {
            "train": int(len(d["train_images"])),
            "val": int(len(d["val_images"])),
            "test": int(len(d["test_images"])),
        },
        "labels": LABELS,
        "macro_auroc": test_macro_auroc,
        "macro_f1": test_macro_f1,
        "best_val_macro_auroc": best_val_auroc,
        "metrics": test_metrics,
        "research_only": True,
        "limitations": (
            "Trained on 28x28 downsampled educational ChestMNIST images (NIH ChestX-ray14 subset). "
            "Not suitable for autonomous clinical diagnosis; physician/radiologist review required."
        ),
    }
    (OUT / "metadata" / "chestmnist_cnn_v1.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Saved ChestMNISTResNet: test_macro_auroc={test_macro_auroc}, test_macro_f1={test_macro_f1}")


if __name__ == "__main__":
    main()
