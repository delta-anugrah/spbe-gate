from datetime import UTC, datetime

import numpy as np

from spbe_edge.vision.face.drafts import TTL_S, FaceDrafts
from spbe_edge.vision.face.enroll import Template


def test_a_face_draft_is_taken_once_given_back_on_failure_and_expires() -> None:
    now = [0.0]
    drafts = FaceDrafts(clock=lambda: now[0])
    templates = [Template(np.zeros(128, np.float32), 0.9)]
    consent_at = datetime.now(UTC)
    first, second = drafts.put(templates, consent_at), drafts.put(templates, consent_at)

    draft = drafts.take(first)
    assert first != second and draft is not None
    assert (draft.templates, draft.consent_at) == (templates, consent_at)
    assert drafts.take(first) is None  # one crew per captured face

    drafts.back(first, draft)  # saving the crew failed: fix the form, no new capture
    assert drafts.take(first) is not None

    now[0] = TTL_S + 1
    assert drafts.take(second) is None  # an abandoned registration leaves nothing behind
