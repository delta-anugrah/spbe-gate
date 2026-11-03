"""Export Silent-Face-Anti-Spoofing's two MiniFASNet models (Apache-2.0) into one fused ONNX.

Run by `make models` (torch only lives in that throwaway uv environment).

Writes edge/models/minifasnet_fused.onnx. Inputs `crop_2_7` and `crop_4_0`: (1, 3, 80, 80) BGR
crops of the face box scaled 2.7x and 4.0x, raw 0..255 pixels (the repo does not divide by 255).
Output `live`: (1,) mean of both models' softmax for class 1 (real face), as in the repo's test.py.
"""

import hashlib
import sys
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
import torch.nn.functional as F
from minifasnet_arch import (  # vendored, reviewed copy of the repo's model code
    MiniFASNetV1SE,
    MiniFASNetV2,
)

REPO = (
    "https://raw.githubusercontent.com/minivision-ai/Silent-Face-Anti-Spoofing/"
    "b6d5f04ad78778917853b25c778acef6d5626d15"
)
FILES = {  # weights only; loaded with weights_only=True (tensors, no pickled code)
    "resources/anti_spoof_models/2.7_80x80_MiniFASNetV2.pth": (
        "a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0"
    ),
    "resources/anti_spoof_models/4_0_0_80x80_MiniFASNetV1SE.pth": (
        "84ee1d37d96894d5e82de5a57df044ef80a58be2b218b5ed7cdfd875ec2f5990"
    ),
}
OUT = Path(__file__).resolve().parents[2] / "edge" / "models" / "minifasnet_fused.onnx"


def fetch(rel: str, workdir: Path) -> Path:
    path = workdir / Path(rel).name
    urllib.request.urlretrieve(f"{REPO}/{rel}", path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != FILES[rel]:
        sys.exit(f"checksum mismatch: {rel}")
    return path


def load(factory: Callable[..., torch.nn.Module], weights: Path) -> torch.nn.Module:
    model = factory(conv6_kernel=(5, 5))  # (80 + 15) // 16, the repo's get_kernel for 80x80 input
    state = torch.load(weights, map_location="cpu", weights_only=True)
    model.load_state_dict({k.removeprefix("module."): v for k, v in state.items()})
    return model.eval()


class Fused(torch.nn.Module):
    def __init__(self, v2: torch.nn.Module, v1se: torch.nn.Module) -> None:
        super().__init__()
        self.v2, self.v1se = v2, v1se

    def forward(self, crop_2_7: torch.Tensor, crop_4_0: torch.Tensor) -> torch.Tensor:
        live = F.softmax(self.v2(crop_2_7), dim=1) + F.softmax(self.v1se(crop_4_0), dim=1)
        return live[:, 1] / 2


def main() -> None:
    if OUT.exists():
        print(f"ok        {OUT.name}")
        return
    with tempfile.TemporaryDirectory() as tmp:
        v2_weights, v1se_weights = (fetch(rel, Path(tmp)) for rel in FILES)
        # eval() the wrapper too: export restores its mode, which would flip BatchNorm to train
        fused = Fused(load(MiniFASNetV2, v2_weights), load(MiniFASNetV1SE, v1se_weights)).eval()

    sample = (torch.rand(1, 3, 80, 80) * 255, torch.rand(1, 3, 80, 80) * 255)
    OUT.parent.mkdir(exist_ok=True)
    part = OUT.with_suffix(".part")
    torch.onnx.export(
        fused,
        sample,
        part,
        input_names=["crop_2_7", "crop_4_0"],
        output_names=["live"],
        opset_version=17,
        dynamo=False,
    )
    with torch.no_grad():
        expected = fused(*sample).numpy()
    session = ort.InferenceSession(part, providers=["CPUExecutionProvider"])
    got = session.run(None, {"crop_2_7": sample[0].numpy(), "crop_4_0": sample[1].numpy()})[0]
    if not np.allclose(expected, got, atol=1e-4):
        sys.exit(f"onnx output {got} differs from torch {expected}")
    part.replace(OUT)
    print(f"export    {OUT.name}")


if __name__ == "__main__":
    main()
