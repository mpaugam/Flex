# Contributing

Thanks for helping. Flex is small and opinionated; a short issue before a large change saves everyone time.

## Ground rules

`CLAUDE.md` lists the rules every change follows. The ones that matter most:
- **Alignment quality comes first.** Alignment uses rigid skeleton anchors only, never the silhouette, and never warps a photo. Changes to it come with alignment lab numbers before and after.
- **Privacy.** No third-party calls at runtime, no analytics, no CDN. Every query is scoped to the current user.
- **No real photos** in the repo, tests or issues. Use synthetic images (`tests/images.py`) or the mannequin (`scripts/demo/mannequin.py`).
- **English** for code, comments, docs and UI; UI strings live in `frontend/src/strings.ts`.
- **Schema changes** go through an Alembic migration, reviewed by hand.

## Setting up

See **Development** in the README. In short: the backend in `backend/` (Python 3.12, `pytest`), the web app in `frontend/` (Node 24, `npm`), the Android app in `mobile/` (Android Studio).

Demo data without real photos:

```sh
python scripts/demo/mannequin.py demo          # 12 sessions of a synthetic mannequin
python scripts/demo/seed.py demo               # into a running server (account demo)
```

## Before opening a pull request

```sh
cd backend && ruff check . ../scripts && ruff format --check . ../scripts && pytest
cd frontend && npm run lint && npm test && npx playwright test
cd mobile && ./gradlew assembleDebug testDebugUnitTest lint      # if you touched the app
```

- Keep pull requests focused, and describe what changes for the user.
- Add an entry under **Unreleased** in `CHANGELOG.md` for anything a user would notice.
- Write files with LF line ends.

## Releases

Maintainers bump the version in `backend/app/__init__.py`, `backend/pyproject.toml`, `frontend/package.json` and `mobile/app/build.gradle.kts`, move **Unreleased** to the new version in `CHANGELOG.md`, and push a `vX.Y.Z` tag. The release workflow publishes the images and the GitHub release.
