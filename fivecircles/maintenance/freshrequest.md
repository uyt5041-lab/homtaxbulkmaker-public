# Fresh Request Handling (Maintenance Stage)

- Any new request triggers a fresh requirements analysis.
- Re-enter the full cycle (analysis → design → implementation → test → maintenance) with specs as the baseline.
- Align work items in `work/` with the latest specs and implementation rules.
- This file represents the maintenance stage; implementation work happens under `work/` and then returns here.

## Active Maintenance Requests (2025-12-22)
- Dual-role support: LOSER and FINDER can coexist for a user; role additions are add-only and driven by actions (lost/found creation).
- Bonus scope confirmed: Favorites + Photo upload (both implemented; verify specs and endpoints stay aligned).
- 추가기능: OCR로 계산서(이미지/PDF) 인식 후 신규 거래처 자동 등록.
- 추가기능: 수기 계산서 사진 OCR 인식 후 발행요청 일괄 저장.
- 추가기능: 클라우드에서 사진을 수신해 OCR 입력 채널로 연결.
