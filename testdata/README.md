# Test data

- `private/`: real body photos used to tune and check alignment with the alignment lab.
  **Never committed** (ignored by git). Keep them on your machine only.
  Suggested layout: one folder per slot (`front/`, `back/`, `side/`, `bonus/`), files named
  with the capture date (`2026-10-12.jpg`) so the lab can order them.
- `public/`: openly licensed or generated images that committed tests may use. Record the
  source and licence of each file in `public/SOURCES.md`.

Committed tests should prefer synthetic landmarks over images.
