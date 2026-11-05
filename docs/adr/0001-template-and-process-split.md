# ADR 0001: project-template, FastAPI for processing only

- Status: accepted
- Date: 2026-11-04
- Deciders: vickiazwar001

## Context

The repo grew its own layout (a tablet app built into FastAPI's static files, one Python API for pages, data and processing). The team's other projects use delta-anugrah/project-template, with its checks, CI and Claude layer.

## Decision

The repo follows project-template v0.4.0 (component web, `.copier-answers.yml`). FastAPI (`edge/`) keeps only the processing: cameras, ANPR, faces, the gate lanes and sync. Pages and data live in Next.js (`apps/web`), with SQL straight to the edge's Postgres; Alembic (`edge/migrations/`) keeps owning the schema. The central dashboard becomes a second app under `apps/` (M10).

## Alternatives

- Keep the custom layout: no shared checks or template updates, and two ways of working across the team's repos.
- Move everything to Next.js: the vision models (OpenCV, onnxruntime, PaddleOCR) and the device drivers need Python.
- A Next.js ORM with its own migrations: two owners of one schema; Alembic already has the migrations.

## Consequences

- `make check` and CI follow the template; the Python services keep their tooling (`project.mk`, `.github/workflows/python.yml`).
- The data routes (companies, vehicles, documents, Proses, logbook) are the web app's (`apps/web/src/server`); crews stay with the face processing, as they carry the encrypted face templates (`FACE_TEMPLATE_KEY`, the face model, the face drafts); `apps/web` forwards the rest of /api to FastAPI.
- Plate rules stay in one place: the web app asks the processing service (`GET /api/anpr/plate`) for the form the ANPR reads.
- Template-owned files change only upstream; on Windows some template tests fail (T-4).

## Enforced by

`make check` (template checks), `make test-edge` and `make test-web-db`; `.template-owned`; the split is in `CLAUDE.md` (Conventions).
