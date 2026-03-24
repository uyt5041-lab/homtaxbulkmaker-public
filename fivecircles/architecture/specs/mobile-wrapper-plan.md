# Mobile Wrapper Plan (Android First)

## Goal
- Keep MVP core (`app/` + DB/export logic) unchanged.
- Provide Android app shell for upload/search/request/export workflow access.

## Strategy
1. Keep desktop app as main authoring tool.
2. Add Android wrapper app with Flutter.
3. Mobile app connects to hosted web endpoint (or future FastAPI backend).

## Phase 1 (Fast Path)
- Build Flutter app with single WebView screen.
- Open hosted HometaxBulkMaker URL.
- Handle file picker + download permissions on Android.

## Phase 2 (Stable Path)
- Split backend service (FastAPI) from Streamlit UI.
- Mobile app calls API for:
  - client search
  - issue request create/update/delete
  - export generation/download
- Keep Streamlit as admin/internal console.

## Deliverables
- `mobile/flutter_wrapper/` scaffold
- Android debug build (`apk`) for internal test
- Release checklist (signing / permission / file download test)

## Risks
- WebView file upload/download behavior can vary by Android vendor ROM.
- If offline mode is required, API + local cache design is needed.
