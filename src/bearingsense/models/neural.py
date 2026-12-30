"""Sequence networks on window features or spectrograms."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor, nn

from bearingsense.models.base import LifeModel, Run
from bearingsense.models.classical import MIN_LIFE_S, log_target
from bearingsense.models.inputs import base_series, tabular

Array = NDArray[np.float64]
Architecture = Literal["gru", "tcn", "cnn"]

LOG_LIFE_CENTRE: Final = 8.0
LOG_LIFE_SCALE: Final = 1.5
MAX_LOG_LIFE: Final = 11.0


@dataclass(frozen=True, slots=True)
class NetworkConfig:
    """Architecture and training budget."""

    architecture: Architecture = "gru"
    hidden: int = 48
    dropout: float = 0.3
    history: int = 64
    stride: int = 4
    steps: int = 600
    batch: int = 128
    learning_rate: float = 2e-3
    weight_decay: float = 1e-2
    input_noise: float = 0.1
    seed: int = 0


class CausalConv(nn.Module):
    """Dilated residual convolution that never looks ahead."""

    def __init__(self, channels: int, dilation: int, dropout: float) -> None:
        """Build one block."""
        super().__init__()
        self.padding = 2 * dilation
        self.convolution = nn.Conv1d(channels, channels, 3, dilation=dilation)
        self.normalise = nn.GroupNorm(1, channels)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: Tensor) -> Tensor:
        """Apply the block to ``(batch, channels, time)``."""
        padded = nn.functional.pad(x, (self.padding, 0))
        out: Tensor = self.dropout(nn.functional.gelu(self.convolution(padded)))
        result: Tensor = self.normalise(x + out)
        return result


class LifeNetwork(nn.Module):
    """Encode a history of windows and predict the scaled log remaining life."""

    def __init__(self, inputs: int, config: NetworkConfig) -> None:
        """Build the encoder named by the configuration."""
        super().__init__()
        self.architecture = config.architecture
        hidden = config.hidden
        self.project = nn.Sequential(nn.Linear(inputs, hidden), nn.Dropout(config.dropout))
        if config.architecture == "gru":
            self.encoder: nn.Module = nn.GRU(hidden, hidden, batch_first=True)
        else:
            self.encoder = nn.Sequential(
                *(CausalConv(hidden, 2**level, config.dropout) for level in range(5))
            )
        self.head = nn.Sequential(
            nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(config.dropout), nn.Linear(hidden, 1)
        )

    def forward(self, x: Tensor) -> Tensor:
        """Map ``(batch, history, inputs)`` to one value per sequence."""
        hidden = self.project(x)
        if self.architecture == "gru":
            encoded, _ = self.encoder(hidden)
            last = encoded[:, -1]
        else:
            last = self.encoder(hidden.transpose(1, 2))[:, :, -1]
        result: Tensor = self.head(last).squeeze(-1)
        return result


class SpectrogramNetwork(nn.Module):
    """2D CNN over (time, frequency) of both axes, plus age and wear context."""

    def __init__(self, context: int, config: NetworkConfig) -> None:
        """Build three convolution stages and the head."""
        super().__init__()
        width = max(config.hidden // 2, 8)
        stages: list[nn.Module] = []
        channels = 2
        for level in range(3):
            out = width * 2**level
            stages += [
                nn.Conv2d(channels, out, 3, stride=2, padding=1),
                nn.GroupNorm(1, out),
                nn.GELU(),
                nn.Dropout2d(config.dropout / 2),
            ]
            channels = out
        self.encoder = nn.Sequential(*stages, nn.AdaptiveAvgPool2d(1), nn.Flatten())
        self.context = context
        self.head = nn.Sequential(
            nn.Linear(channels + context, config.hidden),
            nn.GELU(),
            nn.Dropout(config.dropout),
            nn.Linear(config.hidden, 1),
        )

    def forward(self, x: Tensor) -> Tensor:
        """Split spectrogram and context columns, encode, and predict."""
        image, context = x[..., : -self.context], x[:, -1, -self.context :]
        batch, history, width = image.shape
        encoded = self.encoder(image.reshape(batch, history, 2, width // 2).transpose(1, 2))
        result: Tensor = self.head(torch.cat([encoded, context], dim=1)).squeeze(-1)
        return result


CONTEXT_COLUMNS: Final = (
    "log_age", "log_since_onset", "wear_detected", "indicator", "indicator_peak", "speed", "load",
)  # fmt: skip


def network_inputs(run: Run, spectrogram: bool) -> Array:
    """Per-window inputs: smoothed features or spectrogram bands, then context."""
    table, names = tabular(run)
    context = table[:, [names.index(name) for name in CONTEXT_COLUMNS]]
    if spectrogram:
        bands = [c for c in run.features.columns if c.startswith("band_")]
        if not bands:
            raise ValueError("Spectrogram bands are missing from the feature table")
        return np.concatenate([run.features.select(bands).to_numpy(), context], axis=1)
    return np.concatenate([base_series(run)[0], context], axis=1)


def history_index(length: int, history: int, stride: int) -> NDArray[np.int64]:
    """Row numbers of each window's trailing history; the start repeats the first row."""
    offsets = np.arange(history - 1, -1, -1) * stride
    return np.maximum(np.arange(length)[:, None] - offsets[None, :], 0)


def pick_device(name: str = "auto") -> torch.device:
    """Return the requested device, or the GPU when there is one."""
    if name == "auto":
        name = "cuda" if torch.cuda.is_available() else "cpu"
    return torch.device(name)


class SequenceModel(LifeModel):
    """Trains a network on random moments, drawing bearings with equal probability."""

    def __init__(self, config: NetworkConfig | None = None, device: str = "auto") -> None:
        """Keep the configuration; the network is created in :meth:`fit`."""
        self.config = config or NetworkConfig()
        self.name = self.config.architecture
        self.device = pick_device(device)

    def _build(self, inputs: int) -> nn.Module:
        if self.config.architecture == "cnn":
            return SpectrogramNetwork(len(CONTEXT_COLUMNS), self.config)
        return LifeNetwork(inputs, self.config)

    def _raw_inputs(self, run: Run) -> Array:
        return network_inputs(run, self.config.architecture == "cnn")

    def fit(self, runs: Sequence[Run]) -> None:
        """Train with AdamW, one-cycle schedule and mixed precision on the GPU."""
        config = self.config
        torch.manual_seed(config.seed)
        rng = np.random.default_rng(config.seed)
        raw = [self._raw_inputs(run) for run in runs]
        stacked = np.concatenate(raw)
        self.mean, self.std = stacked.mean(axis=0), stacked.std(axis=0) + 1e-3
        offsets = np.cumsum([0, *(len(values) for values in raw)])
        lengths = np.diff(offsets)
        table = torch.as_tensor(
            (stacked - self.mean) / self.std, dtype=torch.float32, device=self.device
        )
        goal = np.concatenate([log_target(run) for run in runs])
        target = torch.as_tensor(
            (goal - LOG_LIFE_CENTRE) / LOG_LIFE_SCALE, dtype=torch.float32, device=self.device
        )
        network = self._build(stacked.shape[1]).to(self.device)
        optimiser = torch.optim.AdamW(
            network.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
        )
        schedule = torch.optim.lr_scheduler.OneCycleLR(
            optimiser, config.learning_rate, total_steps=config.steps
        )
        back = np.arange(config.history - 1, -1, -1) * config.stride
        network.train()
        for _ in range(config.steps):
            bearing = rng.integers(0, len(runs), config.batch)
            moment = (rng.random(config.batch) * lengths[bearing]).astype(np.int64)
            rows = np.maximum(moment[:, None] - back, 0) + offsets[bearing][:, None]
            batch = table[torch.as_tensor(rows, device=self.device)]
            batch = batch + config.input_noise * torch.randn_like(batch)
            truth = target[torch.as_tensor(moment + offsets[bearing], device=self.device)]
            with torch.autocast(
                self.device.type, dtype=torch.bfloat16, enabled=self.device.type == "cuda"
            ):
                predicted = network(batch)
            loss = nn.functional.smooth_l1_loss(predicted.float(), truth)
            optimiser.zero_grad(set_to_none=True)
            loss.backward()  # type: ignore[no-untyped-call]
            nn.utils.clip_grad_norm_(network.parameters(), 1.0)
            optimiser.step()
            schedule.step()
        self.network = network.eval()

    def write(self, folder: Path, key: str) -> dict[str, Any]:
        """Save the weights and return what :meth:`read` needs."""
        torch.save(self.network.state_dict(), folder / f"{key}.pt")
        np.savez(folder / f"{key}.npz", mean=self.mean, std=self.std)
        return {"kind": "network", "key": key, "config": asdict(self.config)}

    @classmethod
    def read(cls, folder: Path, meta: dict[str, Any], device: str = "auto") -> SequenceModel:
        """Restore a network; weights only, so no code is loaded."""
        model = cls(NetworkConfig(**meta["config"]), device)
        with np.load(folder / f"{meta['key']}.npz", allow_pickle=False) as arrays:
            model.mean, model.std = arrays["mean"], arrays["std"]
        network = model._build(len(model.mean)).to(model.device)
        weights = torch.load(
            folder / f"{meta['key']}.pt", map_location=model.device, weights_only=True
        )
        network.load_state_dict(weights)
        model.network = network.eval()
        return model

    def _forward(self, run: Run) -> Array:
        values = (self._raw_inputs(run) - self.mean) / self.std
        table = torch.as_tensor(values, dtype=torch.float32, device=self.device)
        rows = history_index(len(run), self.config.history, self.config.stride)
        index = torch.as_tensor(rows, device=self.device)
        with torch.inference_mode():
            parts = [self.network(table[part]).float().cpu() for part in torch.split(index, 1024)]
        scaled = torch.cat(parts).numpy().astype(np.float64)
        return np.minimum(scaled * LOG_LIFE_SCALE + LOG_LIFE_CENTRE, MAX_LOG_LIFE)

    def predict(self, run: Run) -> Array:
        """Predict the remaining life at every window."""
        return np.maximum(np.exp(self._forward(run)), MIN_LIFE_S)

    def sample(self, run: Run, draws: int = 50) -> Array:
        """Monte-Carlo dropout: ``(draws, windows)`` predictions with dropout active."""
        torch.manual_seed(self.config.seed)
        self.network.train()
        try:
            draws_log = np.stack([self._forward(run) for _ in range(draws)])
        finally:
            self.network.eval()
        return np.maximum(np.exp(draws_log), MIN_LIFE_S)
