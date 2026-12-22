# ADR 0004: ANPR cameras are set on a web page, their passwords sealed by the edge

- Status: accepted
- Date: 2026-12-15
- Deciders: marco (owner)

## Context

Each lane's plate camera sat in the edge's YAML config as `anpr_camera`, an RTSP address with the login in plain text. The owner wants the gate's CCTV (Hikvision, read over RTSP) added, changed and removed by a Developer from the web app, used by the gate right away, like the RFID readers (ADR 0003). An RTSP login is a secret: it opens the camera.

## Decision

The cameras live in `anpr_cameras` (edge migration 0011), one per lane, edited on the Kamera ANPR tab of the Developer-only Perangkat page. The edge reads the table every 5 s (`edge/spbe_edge/devices/anpr_cameras.py`), builds the Hikvision address (stream channel 101 or 102) and closes a stream whose address changed; a lane with no camera there keeps the config's `anpr_camera`.

The password goes from the page to the web server's route `PUT /api/anpr-cameras/{id}/password`, which passes it on to the edge (`PUT /api/anpr-secrets/{code}`) without storing it and audits `ANPR_CAMERA_PASSWORD_SET` without it. The edge seals it with AES-256-GCM under a key derived from `FACE_TEMPLATE_KEY` by HKDF, the row id as associated data (`edge/spbe_edge/devices/secrets.py`). The web server never holds the key, never stores the password and never reads it back; an empty password on the form keeps the one stored.

## Alternatives

- The web server encrypts the password: it would need the key too, a second place to guard it.
- A new env key for device secrets: one more secret to install and back up on every PC SPBE; HKDF gives a separate key from the one already there, and neither key opens the other's data.
- Keep the login in the config: written by the setup script in plain text, and a change needs an edge restart.

## Consequences

- A PC SPBE whose `FACE_TEMPLATE_KEY` changes must have its camera passwords set again; the edge logs which camera's password no longer opens.
- The edge keeps working offline from the centre: the cameras are in its own database.
- The status endpoint opens each enabled camera's stream, which then stays open; since 2026-12-17 the plate read opens every lane's stream at startup anyway.
- Since 2026-12-21 the plate read fetches a still picture over ISAPI (`http://<host>:80/ISAPI/Streaming/channels/101/picture?videoResolutionWidth=1920&videoResolutionHeight=1080`, HTTP port 80; without the size the camera answered 640x360, HTTP digest with the same login) for every table camera that has a password, and falls back to the RTSP stream when the fetch fails (since 2026-12-22 in the same try, for the local read and Claude alike; a failed picture rests the camera `REST_S` 10 s, stream only, and `keep_warm` fetches one picture every `WARM_S` 60 s from the 5 s reload loop); the live view and evidence frames keep the stream. The camera's port 80 must be reachable from the PC SPBE; it is fixed at 80 until `anpr_cameras` gets a column.

## Enforced by

- `edge/tests/test_anpr_cameras.py`: the edge uses what the table holds, follows its changes and closes the old stream; a camera with a password gives its lane the picture source.
- `edge/tests/test_snapshot.py` and `edge/tests/test_anpr_service.py`: pictures signed in by digest, and the fallback to the stream.
- `edge/tests/test_api_anpr_cameras.py` and `edge/tests/test_device_secrets.py`: the password is sealed, bound to its row, never sent back.
- `apps/web/src/server/anpr-cameras.int.test.ts` and `apps/web/src/server/access.test.ts`: only a Developer sets cameras and their passwords.
