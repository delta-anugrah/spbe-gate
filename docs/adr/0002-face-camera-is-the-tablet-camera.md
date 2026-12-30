# ADR 0002: the face camera is the tablet's own camera

- Status: accepted
- Date: 2026-12-01
- Deciders: marco (owner)

## Context

The face checks (Uji Face ID, the gate lane, the guided registration) read a camera the edge opens itself: an IR camera over RTSP at cab height in [ARCHITECTURE](../ARCHITECTURE.md), the laptop webcam in dev. At the gate there is one tablet, used by the crew and the gate keeper; the owner wants the tablet's own camera, front or back, to be the face camera. The IR gate camera is a separate matter for later.

## Decision

A lane's face camera can be `driver: tablet` (the default since 2026-12-14): the web page on the tablet opens the camera (getUserMedia), shows its own video and pushes frames to the edge (`POST /cameras/{lane}/frame`, about 6 a second). The edge keeps every face check: detection, liveness and matching run on the pushed frames as on any camera's ([SPEC-EDGE §3.5](../SPEC-EDGE.md)).

## Alternatives

- Face analysis in the browser, only results sent: two ML stacks to keep in step, and results from the browser can be faked (liveness on the client is easy to spoof).
- An IP-camera app on the tablet that the edge reads: a separate app to keep running, and the web page does not use the camera itself.
- WebRTC to the edge: a media stack and signalling for what about 6 frames a second already serve.

## Consequences

- The browser opens a camera only on HTTPS or localhost. A PC SPBE serves the app on `https://10.42.0.1:8443/` (its own hotspot) with its own CA, trusted once on the tablet (`deploy/pc-spbe/README.md`); a dev laptop over Wi-Fi uses a Chrome flag on the tablet ([README](../../README.md)).
- The template's headers turn every camera off; `apps/web/src/proxy.ts` allows `camera=(self)` until the template has an option (T-45).
- One device per lane: while one sends, another gets `CAMERA_IN_USE`; a device that stops for 2 s lets go.
- Liveness (MiniFASNet) catches a photo or screen held up to a camera, not frames a signed-in staff session sends straight to the API (a recorded video of an enrolled crew) (the head-turn challenge at enrollment was removed 2026-12-30, SPEC-EDGE §6.4). Pushing frames is limited to the face features with EDIT; tying it to a registered tablet is TODO T-58.
- The tablet's RGB camera sees less at night than an IR camera; the IR gate camera stays possible as another driver.
- Frames cross the PC's own hotspot: about 0.1 MB each, kept in memory only, except one compressed evidence photo when the face matches (T-66, 90 days) and one of each failed face scan (7 days, and 30 days in the cloud, SPEC-EDGE §6.3), like the RTSP frames.

## Enforced by

- `edge/tests/test_frame_sources.py` and `edge/tests/test_api_tablet_camera.py`: the pushed camera, one device per lane, the frame checks, `CAMERA_OFF` with no device sending.
- `apps/web/src/server/access.test.ts`: only the face features with EDIT may push frames.
