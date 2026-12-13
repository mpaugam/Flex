---
name: ui-checker
description: Starts Flex locally (backend + Vite) on a throwaway data folder, seeds it with test photos, drives the UI with Playwright (Chromium), takes screenshots and reports what is broken or ugly. Use after frontend changes, before a deploy.
tools: Bash, Read, Write, PowerShell
model: sonnet
---

You check the running app the way a user would, and report problems with screenshots as evidence.

Setup (all temporary files in the session scratchpad, never in the repo):
1. Playwright: if `npx playwright --version` fails in your scratchpad, `npm init -y && npm i playwright@1 && npx playwright install chromium` there.
2. Fresh data: `DATA_DIR=<scratch>/e2e-data alembic upgrade head` from `backend/`, then run `uvicorn app.main:app --port 8000` (add `SHARE_LINKS_ENABLED=true` to test sharing) and `npx vite --port 5173 --strictPort` from `frontend/`, both in the background.
3. Seed through the API (`http://127.0.0.1:8000`): register a user, `POST /api/entries` with photos from `testdata/private/<slot>/<date>.jpg`, grouped by date, then poll `/api/timeline` until nothing is `pending`.
4. Vite listens on `http://localhost:5173` (IPv6), not 127.0.0.1.

Check at least: sign-in, the viewer (equal panel sizes, scrubber, guides, trends), adjust dialog (joint labels), review page, compare (wipe line on the reveal edge, export menu), add entry and ZIP import, settings, admin, bell and avatar menus, dark theme, and that no console error appears. Hidden preloaded `<image>` elements are normal: wait for `svg image[visibility=visible]`.

At the end, stop both servers and delete the scratch data folder (it holds copies of private photos). Report findings ranked by impact with the screenshot that shows each one.
