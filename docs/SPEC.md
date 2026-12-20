# Flex: product and technical spec

Self-hosted, multi-user web app to track body changes with photos. Each entry has up to 4 photos (front, back, side, and one bonus pose called **Extra** in the UI), a weight and a date. Photos are auto-aligned so a before/after comparison is pixel-comparable, and a vertical timeline on the right lets the user scrub through time and watch the body evolve.

The repo is public on GitHub, so everything must be user agnostic: no hardcoded names, paths or secrets, configuration by environment variables, English only for code, README and UI for now (keep UI strings in one module so i18n can be added later).

## Top priority: alignment quality

The most important feature of Flex is that photos of the same slot line up precisely, so that scrubbing the timeline shows only the body changing and nothing else moving (no jitter in head, feet or shoulders). Every other feature is secondary. When a choice trades alignment quality for convenience, alignment wins.

- **Acceptance bar:** on a test set of photos of the same person shot with a consistent setup, after auto alignment the joints (ankles, knees, hips, shoulders) sit within about 1% of body height of the reference, and there is no visible jump between consecutive entries when scrubbing.
- **Build an alignment lab early:** a CLI (for example `python -m app.align_check <folder>`) that runs detection and alignment on a folder of photos and writes overlay PNGs (reference ghost over each photo, landmarks drawn), a CSV of residuals per photo and a contact sheet. Use it in tests and to tune. Real body photos stay out of git (`testdata/private/` in `.gitignore`); committed tests use synthetic landmarks and openly licensed images only.
- **Align on rigid anchors, never on silhouette overlap.** Use skeleton joints (ankles, knees, hips, shoulders, ears, nose), head and feet. Never optimize mask or silhouette overlap: the body is supposed to change, and an overlap optimizer would hide exactly the changes the user wants to see. Exclude elbows and wrists from the fit (arms move, especially in the bonus photo).
- **Robust fitting:** weighted least squares with outlier rejection (iteratively reweighted or RANSAC) so one bad landmark cannot shift a photo. Weights come from landmark visibility.
- **Reduce landmark jitter:** run the pose model on the full resolution image with its most accurate variant, and average landmarks over a few small crops or scales (test-time augmentation). Keep the detector behind an interface (`PoseDetector`) so another model (RTMW, ViTPose, future models) can be swapped in, and choose by measured residuals in the alignment lab, not by feel.
- **Quality score per photo:** RMS residual of the fit divided by body height. Status: `good`, `review`, `poor` (thresholds in "Display" below: 2% and 4%; poor also means too few landmarks or a rejected fit), `manual` (adjusted by hand). The UI shows "Aligned", "Check alignment" or "Adjusted by hand", and a review queue lists photos that need a look.
- **Consistency across entries:** flag an entry whose anchors move by more than 2.5% of body height against both neighbours (`jump`), and flag a probable change of camera distance or angle (skeleton proportions such as shoulder width to torso length shifting between entries). Hint: "Camera distance or angle looks different".
- **Side view:** detect facing direction (nose against ears) and offer a horizontal flip so every side photo faces the same way as the reference. Use the visible side only (ear, shoulder, hip, knee, ankle).
- **Rendering quality:** always resample once from the original pixels (never compound transforms), bicubic or Lanczos, sub-pixel precision, work from the full or display variant, never from thumbnails.
- **Manual correction is first class.** In the adjust dialog: drag to move, arrow keys (1 px and 5 px steps), numeric fields for scale and rotation, ghost overlay of the reference with adjustable opacity, horizontal guide lines through head top, shoulders, hips, knees and feet that persist across the timeline, a flicker toggle between this photo and the reference, and "re-run auto". Also let the user drag the detected joints (shoulders, hips, ankles) to fix a misdetection: the alignment then recomputes from the corrected landmarks, which is better than nudging the transform alone.
- **The capture protocol is the biggest lever on quality** and belongs in the README as a one page guide: same distance and camera height (lens about chest to navel height, parallel to the floor), same lighting and time of day, tape marks on the floor for the feet, fitted clothing, full body in frame with margin, phone on a tripod or leaned on something stable, with the timer. An in-app capture helper (silhouette overlay, level indicator) is on the roadmap.

## Decisions already made

- **Backend:** Python, FastAPI, SQLAlchemy 2, SQLite (single file in the data volume). Schema managed with Alembic from the start (`render_as_batch` for SQLite). `alembic upgrade head` runs automatically at container start, and `create_all` is not used.
- **Frontend:** React + Vite, served by nginx, which also proxies `/api` to the backend (same origin, so cookies work).
- **Auth:** local accounts (username + password, argon2), session in an httpOnly SameSite=Lax cookie (JWT) for the web app. The same JWT is also accepted as an `Authorization: Bearer` token (the login endpoint can return it on request), so the native app authenticates the same way. Optional OIDC login (authlib), enabled only if `OIDC_ISSUER`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` are set.
- **Sessions slide** (`app/session_refresh.py`): a successful authenticated request whose token has used up half of `SESSION_DAYS` gets a new one, as a new cookie for the web app or in the `X-Flex-Token` header (with `X-Flex-Token-Expires`) for Bearer clients, which store it. A device in use never signs out; one left unused for `SESSION_DAYS` does. The new token keeps the `token_version`, so a revoked session stays revoked. Responses that set or clear the session themselves (login, logout, password change) are left alone.
- **Password reset** without a stored secret: a JWT with `purpose: "reset"`, valid an hour, carrying a fingerprint of the current password hash, so it works once (the reset changes the hash) and dies with any password change. It is sent by email when SMTP is set up (`POST /api/auth/forgot` answers 202 whatever the account, rate limited per client), or created by the admin to hand over (`POST /api/admin/users/{id}/reset-link`). The link is `/reset#token=...`: the token stays in the fragment, out of server and proxy logs. A reset bumps `token_version`.
- **Email** is optional: `SMTP_HOST`, `SMTP_FROM` and `PUBLIC_URL` turn it on. It is the operator's own SMTP server, and only reset links and photo reminders are sent.
- The first registered account becomes admin. The admin has a small admin screen to open or close registration (`ALLOW_REGISTRATION` is only the default, the DB setting wins once set), to delete accounts and to create reset links.
- **Users delete their own account** (`POST /api/auth/me/delete`), confirmed with the password, or with the username for a single sign-on account. When the last admin leaves, the oldest remaining account becomes admin.
- **Alignment:** automatic by pose detection (RTMPose through onnxruntime, see Alignment) with a manual adjustment fallback.
- **Deployment:** docker compose (backend, frontend), one named volume for `/data` (db + photos). The same images can join an existing compose stack (`deploy/compose.shared-example.yml`, `scripts/deploy.ps1`: build locally, copy and `docker load` over SSH; the start, which needs sudo, is typed by the operator).
- **Two clients.** The web app (Docker), desktop first. A native Android app (`mobile/`, see `docs/MOBILE.md`) for the phone: camera with a ghost of the reference, level, reminders, Health Connect. No phone layout or PWA for the web app.

## Data model

- **User:** id, username, password_hash (nullable for OIDC), oidc_sub (nullable), weight_unit (kg or lb), is_admin (bool, true for the first registered account), reminder_interval (weekly, biweekly, monthly or off, default monthly), show_bonus (bool, default true), height_cm (nullable, optional profile field, shown in ft/in if the user prefers imperial), email (nullable, unique, lower case, only for reset links and reminders), email_reminders (bool), reminder_emailed_on (date of the last reminder email), token_version (int, bumped on password change or "log out everywhere" to revoke every JWT), created_at.
- **ShareLink:** id, user_id, token (`secrets.token_urlsafe(32)`, unique), kind (compare or timelapse), params (JSON: slot, photo_ids and their file_ids, dates or range, format and seconds for a timelapse, and the look: blur_face, blur_background, even_colours), created_at, expires_at (required), revoked_at (nullable).
- **Entry:** id, user_id, taken_on (date), weight_kg (nullable, always stored in kg), body_fat_pct (nullable, optional, percent), note, phase, and optional measurements:
  - tape in cm: waist, chest, neck, shoulders, hips, abdomen (at the navel), arm left and right, forearm left and right, thigh left and right, calf left and right. `arm_cm` and `thigh_cm` predate left and right and mean "side not specified": no migration guesses a side, the user moves the value;
  - skinfolds in mm (abdominal, suprailiac, thigh), shown as they are, never turned into a body fat percentage;
  - `conditions`: morning_fasted, post_workout or other, so that measurements taken in different conditions are not compared (the trends filter on it).
  - The forms show only the measurements recorded at least once, plus an "Add a measurement" control. Ranges are in `schemas.MEASUREMENT_RANGES`.
- **AccessToken:** id, user_id, name, token_hash (SHA-256), prefix (shown in the list), scopes, created_at, expires_at (nullable), last_used_at (written at most once a minute). Revoking deletes the row.
- **Photo:** id, entry_id, slot (front, back, side, bonus), bonus_label (nullable, unused by the UI), file_id (uuid), width, height, exif_taken_at, landmarks (JSON: `{"model": ..., "points": {name: [x, y, score, spread]}, "edited": [names]}`, x and y normalized to [0, 1), spread = test-time augmentation standard deviation as a fraction of the image height, editable by the user), facing (left, right or null, side slot), align_residual (RMS fit error as a fraction of body height), align_status (pending until detection has run, then good, review, poor or manual), adj_dx, adj_dy, adj_scale, adj_rot, adj_reference_id (manual adjustment and the reference it was made against), flip (bool, side slot), is_reference (bool), and the alignment cache: align_matrix, align_reason, align_stretch, align_flags (see Transforms).
- **AppSetting:** key, value (instance settings such as registration_open, editable by the admin).
- Unique (entry_id, slot). Only one reference per user and slot (and per label for bonus). `bonus_label` is trimmed and compared case-insensitively.
- Deleting a photo, an entry or an account also deletes its files on disk and kills the share links that cover it.

## Photo handling

- Apply EXIF orientation, read the capture date from EXIF (DateTimeOriginal), then re-save as JPEG without metadata. Never keep GPS.
- Support HEIC (pillow-heif).
- Store three variants under `DATA_DIR/photos/<user_id>/`: full (cap 3000 px long side), display (1200 px), thumb (360 px). A new uuid per upload, so responses can use `Cache-Control: private, immutable`.
- Derived later, next to them with the same file id: `mask`, the person outline (grey JPEG at display size) used only for the background blur. It is computed after detection, or in the background for older photos, and deleted with the photo.
- Photos are served only through the API after an ownership check, never as static files.
- The entry date defaults to the EXIF date of the first photo, else today, and the user can always edit it. An endpoint `POST /api/exif` returns the date of an uploaded file so the form can prefill it.

## Alignment (the core of the app)

This section supersedes any older wording elsewhere in this file. Decisions were made on 2026-10-12 after a survey of the available pose models (see "Pose detector choice" below).

### Frames and transforms

- **Canonical image frame:** `x_c = x_norm * (width / height)`, `y_c = y_norm`, so every image has height 1 and a width equal to its aspect ratio.
- **Body frame (internal, per slot):** every photo can be mapped to a fixed body frame defined from its own landmarks (mid-ankle at a fixed point near the bottom, head top to mid-ankle span equal to a fixed fraction of the frame height, vertical body axis). This needs no reference photo and no user height.
- **Reference alignment (what the user sees):** the timeline is displayed in the frame of the reference photo of the slot (the user-chosen one, else the earliest). The photo-to-reference transform is fitted directly on landmark pairs (photo landmarks to reference landmarks), which is more precise than going through the body frame. The body frame is used to initialise the robust fit, for sanity checks and for the reference-free mode.
- **Manual adjustment** (`adj_dx`, `adj_dy`, `adj_scale`, `adj_rot`, a similarity about the stage center) is composed after the auto transform and stored with `adj_reference_id`, the reference it was made against. If the reference changes, the adjustment is ignored (not deleted), the photo falls back to its auto status, and switching back to the old reference restores it. The reference itself cannot be adjusted.
- **Transforms are derived data.** The source of truth is landmarks, manual adjustments and the reference choice. The fitted matrix, status, residual, reason, stretch and flags are cached on the photo and recomputed for the whole slot by `realign_slot()` whenever anything in it changes (upload, replace, delete, reference, landmarks). When the rules change (`ALIGNMENT_RULES` in `alignment_service.py`), every slot is refitted once at startup.

### Fit

- Anchors (rigid parts only): head top, neck, nose, ears, eyes, shoulders, hips, knees, ankles, heels, big toes. Never elbows or wrists. Never mask or silhouette overlap.
- **Per-slot anchor sets:** front and back use both sides. Side uses the visible side only (detected from nose against ears), plus the head points. Bonus uses head, shoulders and hips only, and is marked `review` if fewer than 4 anchors are usable.
- **Two-stage fit** (`app/alignment/fit.py`):
  1. Outlier screen: Tukey IRLS against a "similarity + one vertical stretch" model. The stretch absorbs the dominant effect of a change of camera height or tilt, so only real detection errors are rejected (a stance change, like one foot placed elsewhere, is also rejected, which is right). An unconstrained affine was tried first and rejected: fitted on three clustered foot points it extrapolated to absurd stretches and threw away half the body.
  2. Weighted least-squares similarity (Umeyama) on the remaining anchors. Same rule for every photo, so consecutive photos are anchored the same way and the timeline does not jump. Weights = per-joint prior x detector confidence x a factor that halves the weight when the test-time augmentation spread reaches 0.3% of the image height.
- **Perspective is never corrected** (decided with the user on 2026-10-12): the rendered transform is always a similarity, because a perspective or affine warp distorts the body. Perspective is only measured: the stretch of stage 1 is reported, and above 8% the photo gets the hint "Camera distance or angle looks different".
- **Minimum of 4 inlier anchors** for a `good` or `review` status. Fewer means `poor` (a 2 point fit has zero residual and proves nothing).
- **Reject** (fall back to identity, centered, status `poor`) if rotation exceeds about 20 degrees, scale is outside 0.5 to 2, or the points are degenerate.
- **Quality score:** RMS residual of the inliers divided by the reference body height (head top to mid-ankle). `good` up to 2%. Above that, when the stretch exceeds 8% and the stretch model explains the photo (its own residual is under 2%), the status is `review` with the camera hint rather than `poor`: the alignment is as good as it can be without distorting the body. Otherwise `review` up to 4%, `poor` above.
- **Default reference:** the user-chosen one, else the earliest photo. The lab showed that the earliest photo is often the least representative (older phone, setup not yet settled), which inflates every residual. The review screen therefore suggests a reference (from 3 photos): the medoid, the photo whose alignment to all the others has the smallest total residual.

### Display (decided 2026-10-12, after using the app on real histories)

- **Status thresholds**: `good` up to 2% RMS of body height, `review` 2 to 4%, `poor` above (or a failed fit). The 1% acceptance bar stays the lab's target; flagging every photo above 1% put most of a real history in the review queue. The review queue lists only `review` and `poor` photos; camera and jump flags are hints on those photos, never queued on their own.
- **Display frame**: every timeline is shown in a frame of fixed aspect (0.6), cut from the reference's own body: from 12% of the body height above the head top to 6% below the feet, centred on the trunk. The four panels therefore have the same size and the body the same size and height in each; rotation corners mostly fall outside, and any uncovered part shows the neutral stage colour. Exports (compare image, timelapse) use the same frame. The `timeline` response carries it as `frame: [x, y, width, height]`.
- **Extra** has no labels in the UI any more (one Extra timeline per user, as wanted by the user); the API still accepts `bonus_label`.
- **App icon**: Lucide "biceps-flexed" (ISC licence, notice in `frontend/public/LICENSE-lucide.txt`), copied into the repo, never loaded from a CDN.

### Pose detector choice (survey of 2026-10-12)

| Model | Keypoints | Input | Licence | Verdict |
|---|---|---|---|---|
| RTMPose-x body7, Halpe26 | 26 (incl. head top, neck, heels, toes) | 384x288 | Apache 2.0 | **Default.** Highest body AP of the open models that run well on CPU (80.0 on Halpe), and it has exactly the rigid anchors we need (head top and feet). |
| RTMW-x | 133 (COCO-WholeBody) | 384x288 | Apache 2.0 | Possible later swap (more face points for face blur), only if the lab shows no loss. |
| Sapiens2 (Meta, April 2026) | 308 | 1024x768 | Sapiens2 License | **Not used.** Most accurate, but the licence forbids biometric processing and inferring health data, it is not open source, and it needs PyTorch and about 1.6 GB of weights. |
| YOLO pose (Ultralytics) | 17 | | AGPL-3.0 | Not used (licence incompatible with an MIT repo). |

- Top-down pipeline: person detector (YOLOX from the same OpenMMLab model zoo, Apache 2.0) then pose model, both as ONNX models run with onnxruntime on CPU. No PyTorch, no mmcv.
- We write our own thin ONNX wrapper (preprocessing, SimCC decoding) instead of depending on `rtmlib`, which downloads models at runtime (a third-party call) and has no recent release. Model files are downloaded at Docker build time from pinned URLs and verified by SHA-256. Verify the Halpe26 keypoint order against the mmpose config before use.
- **Precision tricks**, each kept only if it improves residuals in the alignment lab: tight crop on the detected person from the full resolution image, test-time augmentation (horizontal flip, 2 or 3 crop scales, small shifts), averaging in the original image frame.
- Everything stays behind the `PoseDetector` interface. A detector returns named keypoints (`{"name": [x, y, score]}`), never model-specific indices, so models can be swapped and compared.

### Alignment lab results (2026-10-12)

`python -m app.align_check <folder>` on two private sets: 35 photos of one person (4 slots, 12 sessions over 3.5 years, 3 rooms, 2 phones, camera height not controlled) and 111 photos of a second person (31 sessions over 3 years). Aggregate numbers only; the photos stay out of git.

- **Algorithm error alone** (`--self-test`: each photo re-shot virtually with a known random similarity and JPEG re-encode, then aligned back): median 0.02 to 0.04% of body height depending on the slot, worst 0.5%. The detector and the fit are 25 to 50 times inside the 1% bar.
- **Detector jitter** (test-time augmentation spread): about 0.1% of the image height per keypoint.
- **Real series, medoid reference**: median residual 0.7 to 1.1% depending on the slot; sessions shot in one consistent setup are all under 1% (acceptance bar met). Median jump between consecutive entries: 0.6 to 1.4%, which includes the real body change between sessions.
- **What remains is the capture setup**: between setups the vertical stretch reaches 10 to 20% (legs over upper body ratio from 0.69 to 0.81 for the same person). No similarity can absorb that, and correcting it would distort the body. Hence the capture guide and the camera hint.
- **Second set, with the 2% / 4% thresholds:** 95 of 111 photos `good`, the rest `review` or `poor`, mostly sessions with a different camera height.
- Tried and dropped: restricting the side fit to the joints of the visible side only (no gain, slightly worse). The self-test pads the canvas, because a cropped re-shot made the model invent feet and inflated the error.
- Weightings compared (default, uniform, torso-heavy): within 0.1% of each other once the two-stage fit was in place, so the default prior is kept.
- Detector settings kept: antialiased crop from the full resolution image, sub-bin SimCC refinement, second pass on a box rebuilt from the keypoints, test-time augmentation (2 paddings x 3 shifts x flip). About 2 s per photo on a desktop CPU, run in a background task after the upload.
- Preprocessing detail checked against each model's `pipeline.json`: RTMPose expects RGB input (`to_rgb: true`), YOLOX expects BGR. A widely used wrapper feeds BGR to RTMPose; we do not.

### Rendering

- The API returns, per photo, an SVG matrix `[a, b, c, d, e, f]` in canonical units plus the reference aspect ratio. The frontend renders with an inline SVG, `viewBox "0 0 refAspect 1"`, one `<image>` per photo with `transform="matrix(...)"`. This avoids any pixel conversion and makes scrubbing instant (preload the display variants).
- Keep the numpy alignment code pure (no ONNX or image imports) so it is unit testable. Test: apply a known similarity plus noise and outliers to synthetic landmarks and check that it is recovered.

### Optional user height

The landmarks already carry the relative scale, so height is not needed for alignment and the app must work without it. If the user provides height_cm, use it only for:

- A sanity check: the head top to ankle span in the photo should be a plausible fraction of the height, which helps reject bad pose detections.
- Future real-world measurements (cm per pixel, shoulder width, waist estimate) and BMI display. Landmarks are not the floor, so any cm per pixel estimate needs a calibration constant and must be labeled approximate.

The reference-free mode (display in the body frame) does not need height and can be offered to every user.

Known limit: this corrects scale, rotation and translation, not true perspective (camera distance and height changes alter foreshortening). Mitigate with the capture guide and the camera-change hint. A homography or affine fit could be a later step, but it risks distorting the body.

Pose detection is optional at runtime: if the model is missing or fails, store no landmarks, mark the photo `poor` and let the user adjust by hand.

## API sketch

- Auth: `POST /api/auth/register`, `/login`, `/logout`, `/logout-all`, `GET /api/auth/me`, `GET /api/auth/config` (registration_open, oidc_enabled, share_links_enabled, password_reset_email), `PATCH /api/auth/me` (unit, reminder interval, height, email, email reminders), `POST /api/auth/password`, `POST /api/auth/forgot` and `/reset`, `POST /api/auth/me/delete`, OIDC login and callback.
- `POST /api/exif`
- `GET /api/entries`, `GET /api/entries/{id}`, `POST /api/entries` (multipart: taken_on, weight, unit, body_fat, note, bonus_label, front, back, side, bonus), `PATCH` and `DELETE /api/entries/{id}`
- `PUT /api/entries/{id}/photos/{slot}`, `DELETE /api/photos/{id}`
- `GET /api/photos/{id}/img?size=thumb|display|full|mask`
- `PATCH` and `DELETE /api/photos/{id}/adjust` (body `{dx, dy, scale, rot}`: stage units, i.e. fractions of the stage height, and degrees clockwise; scale and rotate about the stage center, then shift; stored with the current reference, 400 on the reference itself).
- `POST` and `DELETE /api/photos/{id}/reference` (choose the reference of the photo's timeline, or go back to the default).
- `PUT /api/photos/{id}/landmarks` (body `{points: {name: [x, y]}}`, normalized; corrected joints get score 1 and are listed in `edited`; the slot is refitted).
- `POST /api/photos/{id}/realign` (202: run detection again in the background, dropping corrected joints).
- `GET /api/alignment/review` (photos with status review or poor, or with consistency flags, newest first, with reason, flags and thumbnail URL).
- `GET /api/timeline/slots` (the timelines that exist: one per slot and one per bonus label, with photo counts).
- `GET /api/timeline?slot=front&label=` returns `ref_aspect`, `reference_id`, `reference_is_chosen`, `suggested_reference_id` (the medoid, from 3 photos) and items with entry id, date, weight, body fat, aspect, `matrix` (SVG order, manual adjustment included), align status, residual, reason, flags (`camera`, `jump`), `mirrored`, `is_reference`, `adjust` (when it applies) and image URLs. It only reads the alignment cache (`align_matrix`, `align_reason`, `align_stretch`, `align_flags` on Photo), which `realign_slot()` refreshes whenever anything in the slot changes (about 10 ms per photo).
- `GET /api/export` (the backup ZIP, see Backup and restore), `GET /api/health` (status and version), `GET /api/reminders/status` (due, last_entry_on, next_due_on, usual_hour), `GET /api/reminders/calendar.ics` (the reminder as a recurring event: from the next due day at the usual hour, else 10:00, every interval, with a 15 minute alarm)
- `POST /api/imports/restore` (multipart `file`, 202 with a job) and `GET /api/imports/restore/{id}` (progress, counts, what was skipped).
- `GET /api/entries?from=&to=` (inclusive dates, both optional).
- `GET /api/trends.json?from=&to=&conditions=`: one row per entry (oldest first) with `values` (only the measures it has), `change_since_previous` (against the latest earlier entry of the range with that measure) and `change_since_first` (against the first one of the range). Always kg, %, cm and mm, whatever the user's units; no smoothing. With `conditions`, only entries taken in those conditions count.
- `GET`, `POST` and `DELETE /api/auth/tokens`: personal access tokens (see Security and privacy). `POST` takes `{name, scopes, expires_in_days}` and is the only answer that carries the token.
- `GET /api/export/grid.png?entries=&slots=front,back,side&max_width=1600`: a row per slot, a column per session (1 to 12, by entry id or ISO date, mixed; oldest first). Each photo aligned in its timeline and cut to its display frame, an empty cell where a session has no photo of that slot, and under each column the date, weight, waist and conditions. The image is at most `max_width` wide (400 to 4000) and its photos at most that high, so it stays cheap to read as an image. It takes the look.
- Admin: list accounts, delete an account (with its files), create a reset link, open or close registration, list database snapshots.
- Every export below takes the **look**: `blur_face`, `blur_background`, `even_colours` (query parameters, or fields of the JSON body), off by default. The web app's export menu starts from the viewer's toggles.
- `GET /api/export/compare.png?a=&b=`: before/after image; `GET /api/export/sheet.png?ids=`: contact sheet of 2 to 120 photos of one timeline (photo ids, or `dates=` entry ids or ISO dates with `slot=`; rendered oldest first; `columns=` 1 to 12 makes a long sheet, else one row up to 6 photos, then balanced rows). Both are a "sheet", designed like the app:
  - every photo the same size in the timeline's display frame, with rounded corners, and corners the photo doesn't cover filled with a soft neutral taken from its own tones;
  - a caption band of the same height under each, in Inter (bundled, SIL OFL): the date in semibold, weight and body fat, and from the second photo on, the weight change since the first as a pill;
  - the same white margin on every side, an incomplete last row centred;
  - a footer with the slot, the number of sessions and the date range on the left, the Flex wordmark on the right.
- `GET /api/export/social.png?a=&b=&format=story|post`: a before/after card for Instagram, 1080x1920 (story) or 1080x1350 (post), on a dark gradient: "My progress", the weight change as the headline (else the number of days), the date range, the two aligned photos with Before and After tags and their dates, up to three stat tiles (weight, body fat, waist changes, else days) and the Flex name. Same slot required; oldest first whatever the order. A story keeps its content between the bands Instagram covers (220 px at the top, 280 px at the bottom). It takes the look. The Flex logo (light variant) sits at the bottom right.
- Animated card: `POST /api/export/timelapse` with `card: "story" | "post"` renders every frame in the card's layout (`render.social_frame`): the same header (the change over the range), one big aligned photo, its date and numbers, a progress bar through the sessions and the logo. The first session lasts twice the time per photo, the last five times. MP4 is what Instagram takes; GIF works too.
- `POST /api/export/timelapse` (slot, range, format gif or mp4, `seconds` per photo, default 0.5, and the look) as a background job, with a status endpoint and a cached result. Frames are rendered server side with Pillow by applying the same alignment matrix (use the inverse matrix with `Image.transform` AFFINE, output canvas = reference aspect at a fixed height such as 1080). MP4 needs ffmpeg in the backend image; it is written at 10 fps, each photo repeated to last its time. Every frame has the same caption band and the Flex wordmark at its bottom right (`app/assets/wordmark.png`).
- Share links: `POST`, `GET` and `DELETE /api/shares` (create, list, revoke), and public read-only `GET /api/public/shares/{token}` plus its images (see Security and privacy).

## Archive import (ZIP)

Requested on 2026-10-12, for users who arrive with a photo history.

- `POST /api/imports` (multipart `file`): the archive is streamed to `DATA_DIR/imports/<user_id>/` with a size cap (`MAX_IMPORT_MB`, default 2048), then checked before anything is read: at most `MAX_IMPORT_FILES` photos (default 1000), image extensions only, `__MACOSX` and hidden files ignored, each member under `MAX_UPLOAD_MB`, and a compression ratio above 200 refused (zip bombs). Member names are never used as paths on disk. Every photo is then processed exactly like an upload (EXIF date, metadata stripped, variants) and detected, in a background task; `GET /api/imports/{batch}` is polled.
- **The user sorts every photo by hand**: the sorting screen shows one photo at a time with four buttons, Front, Back, Side, Extra (keys 1 to 4), plus Skip (0) and Previous. The app never guesses the slot (decided with the user: "it is not for the app to decide"). The date comes from EXIF; without one, the previous photo's date is offered and must be confirmed. One label applies to every Extra photo of the import.
- `POST /api/imports/{batch}/commit` turns the choices into entries grouped by date. A photo joins an existing entry of that date when its slot is free; otherwise it stays in the import and is reported as a conflict, to be sorted again. The files are moved, not copied (same `file_id`), and the landmarks detected at import are reused. Skipped photos are deleted.
- Unfinished imports are listed (`GET /api/imports`) and can be resumed (choices are kept in the browser) or discarded (`DELETE /api/imports/{batch}`); they are forgotten after 7 days.
- The UI says **Extra** for the bonus slot (the user's word); the API and the database keep `bonus`.

## Backup and restore

Requested on 2026-10-13: a backup a user can keep anywhere and restore on any server.

- The data export (`GET /api/export`) is the backup: every photo at full size under `photos/`, `entries.csv` for people, and `flex-backup.json` for Flex (format `flex-backup`, version 1): the profile, then every entry with its numbers, phase and note, and per photo its file, slot, label, capture time, joints (detected and corrected), whether it is the reference, and its manual adjustment with the file of the reference it was made against.
- Restore (`app/restore.py`) runs in a thread, one commit per entry. It merges: the n-th entry of a day matches the n-th existing entry of that day, else it is created; existing numbers and photos are kept, and only empty fields and free slots are filled, so restoring twice changes nothing. The profile (units, reminder, height) only applies to an account without entries. A restored reference stays one only if its timeline has none. Joints come from the backup, so the alignment is back without running the pose model; a photo without valid joints is detected again.
- The full size of a Flex backup is already a clean JPEG (no metadata, sRGB, at most 3000 px): it is kept byte for byte, so a backup and restore cycle loses nothing. Anything else goes through the normal upload pipeline.
- The manifest is validated field by field (numbers in range, known slots and phases, joints with the stored shape) and file names are checked (no absolute paths, no `..`). Size limits are those of imports; the upload goes through `/api/imports` for the web server's large body limit.
- Cloud drives: the web app downloads the ZIP; the Android app saves it, or reads it back, through the system file picker, which reaches Google Drive and other cloud drives without Flex talking to them. For a whole instance, a scheduled copy of the data folder (with its daily database snapshots) to any storage, for example with rclone, is the operator's choice (README).

## UI

Photos first: on a 16:9 desktop screen, the date, the four photos and the details card fit without scrolling. The photo size is computed from the space left once the card below is measured.

**Home (viewer)**
- **Title row:** the date, the phase chip, "Session n of N". On the right, "Compare this", **Play**, and icon toggles with tooltips: Ghost, Even colours, Blur background, Guides, and Focus mode. The display toggles are remembered in the browser.
- **Play** (or Space): goes through every session, oldest first, and stops on the newest; started on the newest, it starts over from the oldest. Three speeds (1.5, 0.8 and 0.4 s per session) while playing. The next photos are loaded ahead.
- **Focus mode:** the browser's full screen shows the viewer alone (no header, no details card), the photos as large as possible, the weight and body fat in the title row, and the trend chart across the whole width under the photos. Escape leaves it.
- **Status badge:** a small, quiet chip at the bottom left of a photo that needs a look or was adjusted by hand; nothing when the alignment is good.
- **Photos:** one panel per slot present in the history, all the same size, each in its timeline's display frame.
  - On hover, a panel shows Replace, Adjust and Delete (that photo only, after a confirmation; the session keeps its other photos and its measurements); an empty panel offers "Add photo" for the current session.
  - Under each panel, one grey line: the framing hint ("Framing matches the reference", or what differed), the full text on hover.
  - The mouse wheel over the photos moves through the dates.
- **Details card, under the photos:**
  - Left: weight and body fat as the main values, each with its change; tape measurements on a quieter, italic line; the "change since first entry / previous" switch; at the end of the tiles, one pill split in two: Edit (pencil) on top, Delete session (bin) under it.
  - Right: the trend chart, always visible, with a switch between the measures that have data, phase bands, and the current session highlighted. Clicking a point jumps to that session.
  - Edit opens the form in the card, full width:
    - weight, body fat and **Active phase** (the phase running at this session: keeping it changes nothing, another value starts a phase here);
    - then the tape measurements, on a second row.
  - **Delete session** (the bin): a confirmation names the date, then the session, its photos and measurements go for good (`DELETE /api/entries/{id}`) and the viewer shows the newest session left. The Android app has the same split pill.
- **Right side:** the timeline scrubber, like Google Photos.
  - One accent-coloured marker per session, placed proportionally to time, with phase bands beside the rail and month and year labels.
  - A draggable thumb that snaps to the nearest session; click a tick to jump; keyboard up and down also work.
  - It stays in view while the page scrolls.
- **Compare this:** marks the current session. Scrub to another date and press "Compare with" to open Compare on those two dates (`/compare?slot=&a=&b=`, entry ids, on the first slot with a photo on both).
- **Extra photos:** an eye inside the "Extra" label hides the panel, which folds into a narrow dashed column at the same place, with a crossed eye to show it again. It is a per-user setting (show_bonus); hiding never deletes anything.

**Other screens**
- **Header:** Home, Compare and Review (a pill navigation), Add entry, the reminder bell, and a round avatar menu (Settings, Admin for admins, Sign out).
- **Compare:** before and after cards with their numbers, a change card, and the photo with a wipe, blend or difference view.
- **Export menu** (Compare):
  - Checkboxes, which start from the viewer's toggles: blur face, blur background, even colours.
  - Before/after image; contact sheet (tick any dates on thumbnails, A and B preselected, shareable); year in review; timelapse (MP4 or GIF, time per photo); share link (choose an expiry).
- **Add entry:** four drop zones (Front, Back, Side, Extra), weight, body fat, note, date prefilled from EXIF, and a link to the ZIP import.
- **Adjust dialog:** see "Manual correction is first class" in Top priority, the single source for its features.
- **Settings:**
  - kg or lb, theme (system, light, dark), height;
  - photo reminder frequency (weekly, biweekly, monthly by default, or off);
  - change password, sign out everywhere;
  - active share links (revoke), export of all data.
- **Reminder bell:** a small badge when a new session is due, plus the usual capture hour.
  - Due means today is past the last session plus the chosen interval (7 days, 14 days, or the same day next month).
  - With no sessions yet, the bell invites the user to add the first one.
  - The state is derived from the data; only the setting is stored. The Android app turns it into a local notification.

### Phone

The web app is desktop first and has no phone layout: on a phone, the native Android app does the job (one slot at a time, swipe, camera with a ghost, level). See `docs/MOBILE.md`.

### Design direction

Sober, clean, modern. The photos are the content, the interface stays out of the way.

- **Background:** white with a subtle light gray dotted grid (CSS radial-gradient dots, about 1px dots every 20 to 24px, very low contrast). Cards, tiles and panels sit on top as tonal surfaces (a light cool gray, no border), the same Material 3 container roles as the Android app (`mobile/.../ui/theme/Theme.kt`).
- **Palette:** neutrals only (white, a few cool grays, near-black text). One accent, Flex blue (#2f5bea, #8199ff in dark), for the active tick, the thumb, primary buttons, section titles and a tonal container (avatar, selected toggles). Changes show as neutral pills (arrow and size), never green or red. Define everything as CSS variables (tokens) and ship a light and a dark theme from the start (follow prefers-color-scheme, with a manual toggle in settings). In dark mode the dotted grid uses slightly lighter dots on a near-black background, with the same restraint.
- **Type:** Inter, self-hosted through the npm package (no third-party font request, for privacy), tabular numerals for dates and weights. The date is the largest text on screen, the weight sits right under it in a lighter gray.
- **Shape:** tonal layers instead of borders and shadows, generous radius (20px tiles, 24px cards, 28px dialogs), pill buttons and pill segmented controls with a raised white segment for the choice, lots of whitespace, no heavy gradients or decorative icons.
- **Timeline scrubber:** minimal hairline rail, small ticks, month and year labels in small gray text, a small round thumb with a subtle ring.
- **Motion:** short and subtle (150 to 200 ms), none while scrubbing so photo changes feel instant.
- **Photos:** displayed on a plain white or very light gray stage with rounded corners, no frames. Keep the same stage size for every photo so alignment changes are what the eye sees.
- **Icon:** Lucide "biceps-flexed" as logo and favicon.

## Tracking and analysis (0.8)

- **Tape measurements** on entries (waist, chest, arm, thigh), stored in cm, shown in cm with kg and in inches with lb. Edited with weight and body fat in the viewer; in Trends and the CSV export.
- **Phases** (bulk, cut, maintain, recovery): an entry can start one, which runs until the next start. A chip beside the date, bands beside the scrubber rail and behind the Trends chart.
- **Framing hints** per timeline item (`framing: [{code, value}]`, `app/alignment/framing.py`), against the reference: farther or closer (scale beyond 10%), tilted (beyond 3 degrees), left or right (hips beyond 8% of the width), proportions (stretch beyond 8%), head or feet at the edge. Shown under each photo.
- **Ghost** (viewer): the previous photo of each timeline at 35% over the current one. **Difference** (compare): the second photo with `mix-blend-mode: difference`.
- **Reminder**: `usual_hour` from the capture times of the last photos (median, when most are within two hours of it).
- **Import**: a photo without EXIF date takes the date written in its file or folder name.
- **Year in review**: `GET /api/export/recap.png?year=&slot=`: the first and last photo of the year as a sheet, the title and date range, stat tiles (sessions, weight, body fat, waist changes), an area chart of the weight with its first and last values, and the wordmark. Contact sheets can be shared (`photo_ids` on a compare share link).
- **Reminders by email** (`app/notify.py`): once an hour, from 9:00 server time, users with an email and email reminders on, whose session is due, get one email per due period (`reminder_emailed_on`). A failed send is retried the next hour. **Calendar**: the .ics event above, and a Google Calendar link built by the web app (the user opens it; Flex sends nothing to Google).
- **Database snapshots**: daily SQLite online backup in `DATA_DIR/backups`, `BACKUP_KEEP` kept, listed for the admin. A deleted account's rows stay in the snapshots until they rotate out.
- **Even colours** (`app/colour.py`): each photo's background colour is the median of the wall, above hip height, outside the person's box (the floor is left out: its share changes with the framing). `colour_stats` caches it per photo; `colour_gain` in the timeline gives per-channel gains towards one common target, the front reference's background, so all slots and sessions match. Gains are clamped to 0.5 to 2. The viewer applies them with an SVG colour matrix, exports with Pillow. Changing the measure bumps `COLOUR_RULES`, and the stored stats are recomputed at startup.
- **Background blur** (`app/segmentation.py`): U^2-Net "human seg" (Apache 2.0, onnxruntime) on a crop around the person found by the pose model, about 0.5 s per photo. The viewer draws the sharp photo through the mask over a blurred copy (SVG mask and feGaussianBlur); exports compose with Pillow and compute a missing mask on the spot, or refuse rather than export an unblurred room. Never used for alignment.
- **Exports apply the look**: colours first, then background blur, then face blur. Public contact sheets are cached on disk, keyed by everything that changes their pixels.
- Not done on purpose: body measurements estimated from landmarks and height. Joint centres give skeletal distances, which do not change with muscle or fat.

## Security and privacy

- Body photos are sensitive: self-hosted only, no third-party calls, no analytics.
- **Share links** are optional and off by default (`SHARE_LINKS_ENABLED=false`). When enabled, a user creates a read-only link for one specific comparison, contact sheet or timelapse, with a mandatory expiry (for example 1 day, 7 days, 30 days) and the ability to revoke it. Unguessable token, public endpoints serve only the photos covered by that link, show no username or account info, send noindex and no-store headers, and are rate limited. Revoking or deleting the source entry kills the link.
- **Face blur** (optional per export, compare image, timelapse and share link): use the stored face landmarks (head top, nose, eyes, ears, plus mouth if the detector has it) to build a face region, expanded generously (more upward, to cover the forehead and hair), and apply a strong blur or pixelation on the source image before alignment and rendering. For share links, serve only the blurred variant (generated server side and cached), so the unblurred photo never leaves. If a photo has no landmarks at all (detection failed), refuse the blurred export with a clear message instead of risking an unblurred face. If landmarks exist but the face points are not visible (face outside the frame), there is nothing to blur. The README must say blur is not a guarantee of anonymity (body features, tattoos, background).
- **Personal access tokens** for scripts and assistants: `flexpat_` and 256 random bits, shown once, stored as a SHA-256. Created, named and revoked in Settings, with an optional expiry. Sent as `Authorization: Bearer`.
  - Denied by default: `get_current_user` refuses them, so an endpoint accepts them only by asking for a scope (`deps.read_user`, `deps.measurements_writer`).
  - `read`: entries, timelines, photo images, the PNG exports (compare, social, sheet, recap, grid) and `trends.json`. Not the backup ZIP.
  - `measurements:write`: `PATCH /api/entries/{id}` without the date, and `POST /api/entries` without photos.
  - Never: photo upload or deletion, alignment, account, tokens, share links, imports, admin.
  - Unknown or expired tokens are limited per client like logins (10 per 15 minutes); a valid one to 600 requests a minute. They do not slide like sessions.
- Secret key from `SECRET_KEY`, else generated once and persisted in the data volume (mode 600).
- onnxruntime telemetry is disabled (`ORT_DISABLE_TELEMETRY=1` in the image, and set again before onnxruntime is imported).
- `COOKIE_SECURE` for HTTPS deployments, `MAX_UPLOAD_MB` limit, validate image types with Pillow (not by extension), images above 120 megapixels refused from the header before decoding, per-user ownership checks on every query.
- **Client address for rate limits:** nginx sends the backend exactly one `X-Forwarded-For` address, its own view of the client (never what the client wrote). Behind another reverse proxy, `FLEX_TRUSTED_PROXY` names it and nginx takes the client address from that proxy only. The in-memory limiters keep at most 10,000 keys.
- **Share links pin the shared files:** a link stores the file ids it covers; replacing one of those photos ends the link instead of publishing a photo the user never shared. Face blur never silently skips a face: unsure face points fall back to a box above the shoulders, or around any face point in the frame.
- Document that the app should sit behind a reverse proxy with HTTPS, and that login rate limiting is minimal.

## Repo hygiene

README (features, quick start with docker compose, env vars table, deployment, capture guide, backup and restore, limits), CHANGELOG, SECURITY, CONTRIBUTING, `.env.example`, `.gitignore` (data, models, photos, node_modules, .env, Android build outputs and signing files), LICENSE (MIT).

- **Tests:** pytest for the backend; vitest for the frontend helpers; Playwright end-to-end tests of the main flows against the real API (`frontend/e2e`, fixtures from the mannequin); Android build and lint. All run in CI.
- **Demo data:** `scripts/demo/mannequin.py` renders a synthetic mannequin series (no real person) that the real pose model detects; `scripts/demo/seed.py` loads it into a server. README screenshots come from it.
- **Releases:** a `vX.Y.Z` tag publishes the images to GitHub Container Registry (`ghcr.io/<owner>/flex-backend` and `flex-frontend`, amd64 and arm64) and a GitHub release with the CHANGELOG section and the Android APK (signed when the signing secrets exist).

## Status

Done:
- the web app (viewer, alignment and review, compare, exports and share links, import, tracking and analysis, admin);
- the Android app (first version, see `docs/MOBILE.md`).

What is next is in `docs/TODO.md`.

## Roadmap (later)

- Real-world measurements from the optional height (see Optional user height).
- Scene registration as a cross-check of the skeleton fit. When the capture protocol is followed (tripod, tape marks), matching background features (SIFT with RANSAC, body masked out) could give a sub-pixel camera alignment. Lab only, never a replacement for the skeleton fit.
- Android: see "Next" in `docs/MOBILE.md`.
