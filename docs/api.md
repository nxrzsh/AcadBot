# API

Everything the web frontend does goes through this API, so you can build your own site on it. Run with `FRONTEND_ENABLED=false` if you only want the API. Interactive documentation with every field is served at `/api/docs` (the raw description is at `/api/openapi.json`); this page is the map.

## Signing in

1. `POST /api/auth/login` with JSON `{"login_id": "S100", "password": "..."}` returns `{"access_token": "...", "token_type": "bearer", "must_change_password": false}`.
2. Send the token on every other request as `Authorization: Bearer <token>`. It lasts `JWT_EXPIRE_MINUTES` (default 8 hours). Keep it in memory or `sessionStorage` rather than in a cookie or `localStorage`.
3. If `must_change_password` is true, the only things the account can do are `POST /api/auth/change-password` (`{"current_password", "new_password"}`) and signing in again. Every other endpoint answers `403` with the detail `must_change_password`.
4. A password reset or change signs the account out everywhere: older tokens answer `401`.
5. Too many failed sign-ins answer `429` with a `Retry-After` header (seconds).

Roles are read from the database on every request, so turning an account off or changing its role takes effect immediately.

## Errors

Errors are JSON `{"detail": "..."}`. The detail is written to be shown to a person. Validation errors (`422`) carry a list of problems instead. Rate limits answer `429` with `Retry-After`. Request bodies over `MAX_REQUEST_BYTES` answer `413`.

## Before sign-in

1. `GET /api/health`: `{"status": "ok"}` for monitoring.
2. `GET /api/setup/status` and `POST /api/setup`: first-run setup. `POST /api/setup` needs the `X-Setup-Token` header and creates the institute and the first administrator; it works once.
3. `GET /api/institute`: name, type, term label, whether there is a logo, and the look chosen for each side (`staff_font` and `student_font`, each `plain` or `pixel`). `GET /api/institute/logo`: the logo image.
4. `GET /api/titles?institute_type=school|university|institute`: suggested staff titles.
5. `POST /api/staff-signup` (`login_id`, `name`, `title`, `password`): asks for a staff account. `202` when the request is kept; `403` while the administrator has sign-up switched off (`staff_signup_enabled` in `GET /api/institute`); `409` if the login ID is taken or already asked for; `429` with `Retry-After` when one address asks too often or too many requests are waiting. The request is not an account: it works only once an administrator approves it.

## The signed-in person

1. `GET /api/me`: who you are and your role.
2. Students: `GET /api/me/section` (class, section, subjects and their teachers) and `GET /api/me/attendance` (per subject and overall, with the percentage and the classes you can still miss or must attend, all worked out by the server).
3. Staff: `GET /api/me/assignments` and `GET /api/me/uploads`.

## Chat (students)

1. `POST /api/chat` with `{"message": "..."}` (1 to 2000 characters) returns `{"reply", "question_seq", "reply_seq", "sources"}`. `sources` is a list of `{"n", "title", "page"}` for the documents the answer cites (`[n]` in the reply); `page` is null for formats without pages. The answer comes back whole, not streamed.
2. `409`: the student already has a question in flight. `429` with `Retry-After`: over `CHAT_MAX_PER_MINUTE`. `503`: no AI provider is configured. `502`: the provider failed; the detail is a plain sentence and never contains the provider's own error text.
3. A question and its answer are saved only after the provider answers, so a failed question leaves no trace.
4. `GET /api/chat/history?limit=20&before=<seq>` returns `{"messages": [...], "has_more": true}` (each message has `seq`, `role`, `content`, `sources` and `created_at`): the latest 20 messages (oldest first) when `before` is omitted, or the 20 before that sequence number. Use the first message's `seq` as the next `before`. `DELETE /api/chat/history` clears it (`204`, or `409` while a question is in flight).

## Administrator

Everything under `/api/admin/...` and the structure endpoints need an administrator.

1. Institute: `GET` and `PATCH /api/admin/institute` (including `staff_font` and `student_font`), `PUT /api/admin/institute/logo` (multipart field `file`).
2. AI provider: `GET` and `PUT /api/admin/ai`, `GET /api/admin/ai/providers`, `POST /api/admin/ai/test`. The key is write-only; reads return only its last four characters.
3. Structure: `/api/levels`, `/api/sections`, `/api/subjects` (list, create, rename or edit, delete). A level with sections, a section with students or assignments, and a subject with assignments or attendance cannot be deleted; the error says what is in the way.
4. Staff: `/api/admin/users` (list, create, `PATCH` to edit or turn off, `POST /{id}/reset-password`). `GET /api/admin/staff-signups` lists requests waiting; `POST /api/admin/staff-signups/{id}/approve` creates a teaching-staff account with the password the person chose; `DELETE /api/admin/staff-signups/{id}` declines. Turn the sign-up form on or off with `staff_signup_enabled` in `PATCH /api/admin/institute`. `/api/assignments` (list, create, delete) links a staff member to a section and subject. `POST /api/assignments/bulk` (`staff_id`, `section_ids`, `subject_ids`) creates every section-and-subject pair in one go, all or nothing (at most 500 pairs); it answers `{created, already_existed}`.
5. Students: `POST /api/admin/imports/preview` and `/confirm` (multipart `file`; confirm also needs the `file_sha256` returned by preview, and the identical file). `GET /api/admin/students?q=&section_id=&limit=&offset=` and `DELETE /api/admin/students/{id}?confirm=<student id>`.
6. Uploads: `GET /api/admin/uploads?uploader_id=&section_id=&subject_id=&kind=&since=&until=&limit=&offset=`. `kind` is `attendance` or `document`; both kinds are listed together, newest first. Document rows add `title`, `scope`, `status`, `error`, `page_count`, `chunk_count` and, once removed, `removed_at`, `removed_by_name` and `removed_reason` (`removed` or `replaced`). Staff have the same list for their own uploads at `GET /api/me/uploads`.

## Attendance (staff and administrators)

1. `POST /api/attendance/preview` is multipart with `file`, `section_id`, `subject_id` and optionally `as_of` (a date). It writes nothing and returns how many rows would be saved, which would be skipped and why.
2. `POST /api/attendance/confirm` takes the same fields plus the `file_sha256` from the preview, and saves. Staff are limited to their assigned sections and subjects; administrators can use any.

## Documents (staff and administrators)

1. `POST /api/documents` is multipart with `file`, `scope` (`institute` or `section`), `section_id` and `subject_id` (section scope only; the subject is a label) and optionally `title`. It answers `202` at once; the file is read in the background. Staff may use only their assigned sections, and `institute` only while the administrator allows it (`403` otherwise). `413`: too large; `422`: not readable (scanned, encrypted, damaged, or an unsupported type), with a plain sentence.
2. `GET /api/documents` lists the caller's own live documents (`total`, `items`, and `max_file_bytes`, the size limit in force). `GET /api/documents/{id}` shows one, with `status` (`processing`, `ready` or `failed`) and `error`. Poll it until it leaves `processing`.
3. `DELETE /api/documents/{id}` removes it from answers at once (`204`). Staff can remove only their own; someone else's document is `404`. Administrators can remove any.
4. Uploading the same file name for the same section (or institute-wide) replaces the earlier document.

## Unanswered questions (staff and administrators)

1. `GET /api/unanswered?section_id=&limit=&offset=` returns `{"total", "items"}`, each item `{"id", "asked_on", "section_id", "section_label", "question", "times_asked"}`, most asked first. Staff see the sections they are assigned to; administrators see all, including questions whose section is hidden because it has fewer than 5 students (`section_id` null).
2. `DELETE /api/unanswered/{id}` dismisses one (`204`; `404` outside your scope).
3. Nothing in these records identifies the student.

## Connecting your own website

1. Set `FRONTEND_ENABLED=false` and add your site's address to `CORS_ORIGINS`.
2. Your site calls `POST /api/auth/login` and keeps the token for the visit.
3. For a chat widget, the student-facing calls are `/api/me`, `/api/me/section`, `/api/me/attendance` and `/api/chat`. Never put an administrator's token in a public page.
4. Show the `detail` of an error to the person; it is meant to be read.
