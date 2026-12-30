"""Real ONNX models on public-domain portraits; skipped until `make models` has run."""

import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from helpers import FACE_CFG

from spbe_edge.devices.file_source import FileSource
from spbe_edge.vision.face.base import Embedding, FaceEngine, Image
from spbe_edge.vision.face.engine import MINIFASNET, SFACE, YUNET, load_face_engine
from spbe_edge.vision.face.enroll import EnrollError, enroll
from spbe_edge.vision.face.minifasnet import crop_box
from spbe_edge.vision.face.verifier import verify

MODELS = Path(__file__).parents[1] / "models"
ASSETS = Path(__file__).parent / "assets" / "faces"
needs_models = pytest.mark.skipif(
    not (MODELS / YUNET).exists() or not (MODELS / SFACE).exists(), reason="run `make models` first"
)
NO_LIVENESS = FACE_CFG.model_copy(update={"liveness": "none"})


def photo(name: str) -> Image:
    img = cv2.imread(str(ASSETS / name))
    assert img is not None
    return np.asarray(img, np.uint8)


@pytest.fixture(scope="module")
def engine() -> FaceEngine:
    return load_face_engine(NO_LIVENESS, MODELS)


@needs_models
@pytest.mark.parametrize(
    "name", sorted(p.relative_to(ASSETS).as_posix() for p in ASSETS.glob("*/*.jpg"))
)
def test_yunet_finds_the_one_face_with_landmarks_inside_it(engine: FaceEngine, name: str) -> None:
    faces = engine.detector.detect(photo(name))

    assert len(faces) == 1
    x, y, w, h = faces[0].bbox
    lm = faces[0].landmarks
    assert ((lm[:, 0] >= x) & (lm[:, 0] <= x + w) & (lm[:, 1] >= y) & (lm[:, 1] <= y + h)).all()


@needs_models
def test_sface_separates_same_person_from_different_people(engine: FaceEngine) -> None:
    def emb(name: str) -> Embedding:
        img = photo(name)
        return engine.embedder.embed(img, engine.detector.detect(img)[0])

    collins_1, collins_2 = emb("eileen_collins/1.jpg"), emb("eileen_collins/2.jpg")
    armstrong = emb("neil_armstrong/1.jpg")

    assert float(np.linalg.norm(collins_1)) == pytest.approx(1.0, abs=1e-5)
    assert float(collins_1 @ collins_2) > FACE_CFG.match_threshold > float(collins_1 @ armstrong)


@needs_models
@pytest.mark.parametrize(
    "name", sorted(p.relative_to(ASSETS).as_posix() for p in ASSETS.glob("*/*.jpg"))
)
def test_a_portrait_enrolls_sharp_but_not_shaken(engine: FaceEngine, name: str) -> None:
    sharp = np.asarray(cv2.resize(photo(name), None, fx=2, fy=2), np.uint8)
    smear = engine.detector.detect(sharp)[0].bbox[2] // 6  # moved a sixth of the face's width
    blurred = np.asarray(cv2.blur(sharp, (smear, 1)), np.uint8)

    assert len(enroll([sharp] * 3, engine, NO_LIVENESS)) == 3
    with pytest.raises(EnrollError, match="BLUR"):
        enroll([sharp, sharp, blurred], engine, NO_LIVENESS)


@needs_models
async def test_verify_matches_a_person_against_a_template_from_another_photo(
    engine: FaceEngine,
) -> None:
    enrolled = photo("eileen_collins/1.jpg")
    template = engine.embedder.embed(enrolled, engine.detector.detect(enrolled)[0])
    candidates = {"collins": [template], "other": [-template]}
    source = FileSource(ASSETS / "eileen_collins" / "2.jpg")
    cfg = NO_LIVENESS.model_copy(update={"window_frames": 3, "min_votes": 2})

    r = await verify(source, candidates, cfg, time.monotonic() + 10, engine)

    assert (r.reason, r.crew_id) == ("MATCH", "collins")


@pytest.mark.skipif(not (MODELS / MINIFASNET).exists(), reason="run `make models` first")
def test_minifasnet_scores_a_detected_face_between_0_and_1() -> None:
    engine = load_face_engine(FACE_CFG, MODELS)
    img = photo("neil_armstrong/1.jpg")
    assert engine.liveness is not None

    live = engine.liveness.score(img, engine.detector.detect(img)[0])

    assert 0.0 <= live <= 1.0


def test_missing_model_files_name_the_command_that_fetches_them(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make models"):
        load_face_engine(FACE_CFG, tmp_path)


@pytest.mark.parametrize(
    ("size", "bbox", "scale", "box"),
    [
        ((640, 480), (300, 200, 100, 100), 2.7, (215, 115, 485, 385)),  # fits: centred, 270 px
        ((640, 480), (10, 10, 100, 100), 2.7, (0, 0, 270, 270)),  # pushed in from the top-left edge
        ((200, 200), (50, 50, 100, 100), 4.0, (0, 0, 199, 199)),  # scale capped by the image
    ],
)
def test_liveness_crop_box_matches_silent_face_cropping(
    size: tuple[int, int], bbox: tuple[int, int, int, int], scale: float, box: tuple[int, ...]
) -> None:
    assert crop_box(*size, bbox, scale) == box
