"""The plate's number row inside a detector box, levelled. The generic text detector boxes a plate
together with the bumper or a lamp, and the recognizer reads one text line: fed the whole box, or
the number row together with the small expiry row under it, it misreads. The characters are the
tallest run of character-shaped blobs on one (possibly tilted) line; the crop is rotated level
and cut to that line."""

import math

import cv2
import numpy as np
import numpy.typing as npt

from spbe_edge.devices.base import Image

Stats = npt.NDArray[np.int32]  # rows of x, y, w, h, area from connectedComponentsWithStats
MIN_CHARS = 3
MIN_H, MAX_H = 0.15, 0.95  # a character's height as a share of the box's
MIN_W, MAX_W = 0.08, 1.1  # a character's width as a share of its own height ("1" is narrow)
ROW_H = 0.7  # characters of the number row are at least this share of the tallest
OFF_LINE = 0.35  # how far a centre may sit off the fitted line, as a share of the tallest
RUN_W = 4.0  # letters run together: up to this many heights wide (the plate's frame is wider)
MARGIN_X, MARGIN_Y = 0.3, 0.75  # the cut past the row's ends and around its middle line


def number_row(crop: Image) -> Image | None:
    """The levelled number row, or None when no row of MIN_CHARS characters is found."""
    if crop.ndim != 3 or min(crop.shape[:2]) < 8:
        return None
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    best: tuple[Stats, float, int] | None = None
    for polarity in (cv2.THRESH_BINARY_INV, cv2.THRESH_BINARY):  # dark text on white, then on black
        _, bw = cv2.threshold(gray, 0, 255, polarity | cv2.THRESH_OTSU)
        stats = np.asarray(cv2.connectedComponentsWithStats(bw)[2][1:], np.int32)
        found = _row(stats, gray.shape[0])
        if found is not None and (best is None or len(found[0]) > len(best[0])):
            best = found
    return None if best is None else _cut(crop, *best)


def _row(stats: Stats, box_h: int) -> tuple[Stats, float, int] | None:
    w, h = stats[:, 2], stats[:, 3]
    tall = (h >= MIN_H * box_h) & (h <= MAX_H * box_h)
    chars = stats[tall & (w >= MIN_W * h) & (w <= MAX_W * h)]
    if len(chars) < MIN_CHARS:
        return None
    # the row's height is the one most blobs share: a lone taller blob (the plate frame) loses
    hs = chars[:, 3]
    _, ref = max((int(np.count_nonzero((hs >= ROW_H * x) & (hs * ROW_H <= x))), int(x)) for x in hs)
    chars = chars[(hs >= ROW_H * ref) & (hs * ROW_H <= ref)]
    top = int(chars[:, 3].max())
    slope = icept = 0.0
    for _ in range(2):  # fit the line through the centres, drop what sits off it, fit again
        if len(chars) < MIN_CHARS:
            return None
        cx, cy = _centres(chars).T
        slope, icept = np.polyfit(cx, cy, 1)
        chars = chars[np.abs(cy - (slope * cx + icept)) <= OFF_LINE * top]
    if len(chars) < MIN_CHARS:
        return None
    # letters run together ("KXA" as one blob) widen the row but do not steer the line
    runs = stats[tall & (w > MAX_W * h) & (w <= RUN_W * h) & (h >= ROW_H * top) & (h <= 1.2 * top)]
    rx, ry = _centres(runs).T
    runs = runs[np.abs(ry - (slope * rx + icept)) <= OFF_LINE * top]
    return np.concatenate((chars, runs)), float(slope), top


def _cut(crop: Image, chars: Stats, slope: float, top: int) -> Image:
    centres = _centres(chars)
    cx, cy = centres.mean(axis=0)
    turn = cv2.getRotationMatrix2D((float(cx), float(cy)), math.degrees(math.atan(slope)), 1.0)
    level = cv2.warpAffine(crop, turn, crop.shape[1::-1], borderMode=cv2.BORDER_REPLICATE)
    xs, ys = (centres @ turn[:, :2].T + turn[:, 2]).T
    half = chars[:, 2] / 2  # a run of letters reaches half its width past its centre
    x0, x1 = int((xs - half).min() - MARGIN_X * top), int((xs + half).max() + MARGIN_X * top)
    y0, y1 = int(ys.mean() - MARGIN_Y * top), int(ys.mean() + MARGIN_Y * top)
    return np.ascontiguousarray(level[max(y0, 0) : y1, max(x0, 0) : x1])


def _centres(chars: Stats) -> npt.NDArray[np.float64]:
    return np.column_stack((chars[:, 0] + chars[:, 2] / 2, chars[:, 1] + chars[:, 3] / 2))
