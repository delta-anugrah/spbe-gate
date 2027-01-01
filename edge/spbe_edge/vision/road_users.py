"""What stood at the gate's loop: a truck, a motorcycle or only people. YOLOX-tiny (Megvii,
Apache-2.0) with its COCO classes, for event_evidence.py; never for the barrier.

The numbers come from recordings of 2026-12-22 and 28, by day and dry: 5 spans with people, 6 with a
truck. The truck filled 0.64 of the picture or more, false trucks 0.03 at most. A person alone
covered 0.8 of what had changed or more, one beside a truck the model missed 0.5 at most. Night,
rain and real motorcycles are unmeasured."""

from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.yolox import YoloxDetector, decode

MODEL = "yolox_tiny.onnx"
SIZE = 416
CONF = 0.3
LARGE = 0.1  # of the picture: a truck or motorcycle at the loop, not one far behind it
COVERS = 0.6  # of what changed in the picture: nothing else is there
Kind = Literal["VEHICLE", "MOTORCYCLE", "PERSON"]
CLASSES: dict[Kind, tuple[int, ...]] = {  # COCO's numbers
    "VEHICLE": (2, 5, 7),  # car, bus, truck
    "MOTORCYCLE": (3,),
    "PERSON": (0,),
}
Shares = dict[Kind, float]  # of the picture, the largest of each kind


class RoadUsers(YoloxDetector):
    name = "yolox-road-users"

    def __init__(self, models: Path) -> None:
        super().__init__(models / MODEL, SIZE, CONF)

    def look(self, img: Image) -> Shares:
        raw, ratio = self._raw(img)
        shares: Shares = {}
        for kind, classes in CLASSES.items():
            one = raw[..., [*range(5), *(5 + c for c in classes)]]
            if boxes := decode(one, SIZE, ratio, CONF):
                largest = max(b.bbox[2] * b.bbox[3] for b in boxes)
                shares[kind] = largest / (img.shape[0] * img.shape[1])
        return shares


def is_vehicle(shares: Shares) -> bool:
    return shares.get("VEHICLE", 0) >= LARGE


def who(looks: Sequence[tuple[Shares, float]]) -> Kind | None:
    """Of pictures of one moment, each with the share of it that changed. None: not sure."""
    if any(is_vehicle(shares) for shares, _ in looks):
        return "VEHICLE"
    alone = [
        max(shares.get("PERSON", 0), shares.get("MOTORCYCLE", 0)) >= COVERS * changed
        for shares, changed in looks
    ]
    if not looks or 2 * sum(alone) < len(looks):
        return None
    rides = any(shares.get("MOTORCYCLE", 0) >= LARGE for shares, _ in looks)
    return "MOTORCYCLE" if rides else "PERSON"
