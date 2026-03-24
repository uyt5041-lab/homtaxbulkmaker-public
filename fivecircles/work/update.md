# Work Update

이 파일은 현재 작업 업데이트 로그입니다.

## Reset

- 2026-03-04: update 로그를 초기화함.

## 2026-03-05

## Addendum (2026-03-05) - Codex pre-antigravity updates
### Frontend
- 다중 파일 등록/누적조회, 즐겨찾기 토글, 자동선택+행삭제, 자동다운로드 UX를 반영했다. (refs: streamlit_app.py)
- 거래처 추가→저장 흐름과 읽기전용 거래처 표시, 대표품목 기본값/필수 검증을 반영했다. (refs: streamlit_app.py)
### Backend
- 대시보드 집계/즐겨찾기 조회와 수동 거래처 upsert, 발행요청 삭제 API를 추가했다. (refs: app/services/*.py)
- 런처 포트 자동선택/재실행 안정화, 패키징 경로 및 앱 데이터 경로를 보강했다. (refs: run_desktop.py, app/config.py)
### Tests
- 업로드 통합/서비스 스모크/UI 스모크/즐겨찾기/삭제 케이스를 보강했고 전체 통과했다. (refs: tests/test_core.py)
- `python -m pytest` 15 passed, macOS `.app` 빌드 완료를 확인했다. (refs: scripts/build_macos_app.sh)

- `mistakes-arrest` 기준으로 패키징 앱 404 재발 방지 규칙을 `fivecircles/agent/mistakes-arrest.md`에 기록했다.
- 개발 서버 검증과 번들 검증을 분리해야 한다는 교훈을 `fivecircles/test/learn-from-log.md`에 반영했다.
- UI 레이아웃 리팩토링: Streamlit 앱의 레이아웃을 사용자가 인식하기 편하도록 5개의 세션(파란색, 에메랄드, 보라, 앰버, 빨강 테두리)으로 나누고 논리적으로 재배치했다.
- "생성 대기 및 다운로드" 목록의 가로형 배치를 세로형 카드(번호 포함)로 변경했다.
- [Bugfix] Streamlit 내부 컨테이너 DOM 깊이로 인해 매칭에 실패한 요소에 더 포괄적인 CSS `:has(#section-X)` 선택자를 적용하여 색 테두리 미적용 문제를 해결했다.

## Addendum (2026-03-05) - Final MVP stabilization
### UI/UX
- 거래처 검색 필터에 대표자명 검색을 추가했다. (`client_master.ceo_name`)
- 원본 계산서 조회 필터에 대표자명 검색을 추가했다. (`tax_invoice_raw.buyer_ceo_name`, `supplier_ceo_name`)
- 드래그앤드롭 전체창 업로드를 이벤트 포워딩 방식으로 보강해 실제 파일 등록이 동작하도록 수정했다.
- 섹션별 색 테두리를 DOM 폴백 탐색(마커 + 제목 텍스트)로 강제 적용했다.
- 주요 버튼을 파란색으로 통일하고 `삭제` 버튼을 빨간색으로 구분했다.
- 범위 표기 `~`를 `-`로 변경하고, 생성 대기 카드 내 컬럼 정렬을 재배치했다.
- 경고성 업로드 문구는 사용자 친화형 성공 메시지로 정리했다.

### Verification
- 테스트: `PYTHONPATH=. pytest -q` -> `20 passed`
- 빌드: `bash scripts/build_macos_app.sh` -> `Build complete!`
- 산출물: `dist/HometaxBulkMaker.app`

## Addendum (2026-03-05) - UX cleanup follow-up
### UI cleanup
- 종사업장번호를 사용자 노출 화면에서 제거했다.
  - 거래처 검색/선택 카드
  - 즐겨찾기(수동 등록, 발행요청 상위, 원본 금액합계 상위)
  - 신규거래처 추가 폼
- 거래처 선택 시 `manual_add_mode`가 자동 해제되도록 선택 ID 기반 전환 로직을 추가했다.
- 신규거래처 추가 모드에서 `거래처(읽기전용)` 표시를 제거했다.

### Verification
- 테스트: `PYTHONPATH=. pytest -q` -> `20 passed`
- 빌드: `bash scripts/build_macos_app.sh` -> `Build complete!`
- 산출물: `dist/HometaxBulkMaker.app`

## Addendum (2026-03-05) - Final display/polish updates
### Display updates
- 거래처 선택/발행요청 상단 라벨을 `거래처명 - 사업번호 - 대표자명` 형식으로 통일했다.
- 생성 대기 카드 헤더에 대표자명을 추가했다.
- 원본 계산서 보기 표에 `대표자명` 컬럼을 추가했다.

### Editing UX updates
- 생성 대기 카드의 일자/가액을 기본 표시 모드로 두고,
  `✏` 편집 진입 / `✔` 저장 / `✕` 취소 방식으로 변경했다.

### Verification
- 테스트: `PYTHONPATH=/Users/pio/IdeaProjects/hometaxbulkmaker pytest -q` -> `20 passed`
- 빌드: `bash scripts/build_macos_app.sh` -> `Build complete!`
- 산출물: `dist/HometaxBulkMaker.app`

## Addendum (2026-03-05) - Auto download + export history
### UI/UX
- 자동 다운로드를 `parent window + Blob URL` 방식으로 변경해 Desktop/브라우저 동작 안정성을 높였다. (refs: `streamlit_app.py`)
- `생성 히스토리 보기` 섹션을 추가해 생성 파일 목록(시각/형식/건수/합계)을 조회하고 재다운로드할 수 있게 했다. (refs: `streamlit_app.py`)
- 히스토리 조회를 위해 `export_file` + `issue_request` 합계 조인 서비스 함수를 추가했다. (refs: `app/services/dashboard_service.py`)

### Verification
- 테스트: `PYTHONPATH=/Users/pio/IdeaProjects/hometaxbulkmaker .venv/bin/python -m pytest -q` -> `21 passed`

## Addendum (2026-03-05) - Favorites/History table actions + build
### UI/UX
- 등록 현황에서 `오늘 새로 발행 합계` 지표를 제거했다. (refs: `streamlit_app.py`)
- 즐겨찾기 섹션을 테이블 선택 액션으로 개편했다.
  - 검색 결과 테이블에서 선택 후 즐겨찾기 등록
  - 수동 즐겨찾기 테이블에서 선택 후 즐겨찾기 해제
  (refs: `streamlit_app.py`)
- 생성 히스토리 섹션을 테이블 선택 액션으로 개편했다.
  - 선택 1건 다운로드
  - 선택 다건 ZIP 다운로드
  - 선택 히스토리 삭제(파일 삭제 + DB 히스토리 삭제 + issue_request 연결 해제)
  (refs: `streamlit_app.py`, `app/services/dashboard_service.py`)
- 생성 히스토리 삭제 서비스 함수(`delete_export_files`)와 관련 테스트를 추가했다. (refs: `app/services/dashboard_service.py`, `tests/test_core.py`)

### Verification
- 테스트: `.venv/bin/python -m pytest -q` -> `22 passed`
- 빌드: `bash scripts/build_macos_app.sh` -> `Build complete!`
- 산출물: `dist/HometaxBulkMaker.app`

## Addendum (2026-03-05) - MVP final release-ready log
### Final status
- 즐겨찾기 UI를 버튼 기반이 아닌 체크 즉시 반영(등록/해제) 방식으로 최종 조정했다. (refs: `streamlit_app.py`)
- `발행 예정 합계` 문구/섹션 배치(생성 히스토리 → 즐겨찾기 → 원본 계산서)를 최종 확정했다. (refs: `streamlit_app.py`)
- 사용자 확인 기준으로 MVP 범위를 충족했고, 현재 상태를 릴리즈 가능 후보로 확정했다.

### Verification
- 회귀 테스트: `.venv/bin/python -m pytest -q` -> `22 passed`
- 릴리즈 빌드: `bash scripts/build_macos_app.sh` -> `Build complete!`
- 산출물: `dist/HometaxBulkMaker.app`

## Addendum (2026-03-05) - Windows/Android execution kickoff
### Delivery
- Windows 빌드 스크립트를 추가했다.
  - `scripts/build_windows_app.ps1`
  - `scripts/build_windows_app.bat`
- README에 Windows 빌드 방법과 산출물 경로를 추가했다. (refs: `README.md`)
- Android 전환 착수를 위해 Flutter 래퍼 계획 문서/스캐폴드를 추가했다.
  - `fivecircles/architecture/specs/mobile-wrapper-plan.md`
  - `mobile/flutter_wrapper/README.md`

## Addendum (2026-03-09) - Desktop export/runtime stabilization
### Frontend
- 거래처 선택 인덱스 타입 방어와 폼 에러 알림 rerun 구조로 검색/신규추가 인터랙션을 안정화했다. (refs: `streamlit_app.py`)
- 발행 요청 공급가액 입력을 빈칸 시작 텍스트 입력으로 바꿔 첫 클릭 시 `0`이 남지 않게 했다. (refs: `streamlit_app.py`)
### Backend
- 홈텍스 익스포트를 `xlsx 작성 -> xls 변환`으로 바꾸고, 가능 시 LibreOffice 변환을 우선 사용하도록 보강했다. (refs: `app/exporters/hometax_upload.py`, `app/io/excel.py`)
- 데스크톱 런처에 브라우저 세션 종료 후 Streamlit 런타임 자동 종료 감시를 추가했다. (refs: `run_desktop.py`)
### Tests
- `.venv/bin/python -m pytest tests/test_core.py -q` -> `23 passed` (refs: `tests/test_core.py`)
- 패키징 의존성 누락/세션 상태 타입 오류를 `learn-from-log`와 에러로그에 기록했다. (refs: `fivecircles/test/errorlogs/frontend/2026-03-09-streamlit-desktop-runtime-and-export.md`)

## Addendum (2026-03-09) - Desktop startup speed pass 1
### Backend
- 런처에서 Streamlit 모듈 import를 지연시키고, Windows에서는 느린 기존 서버 스캔을 건너뛰도록 조정했다. (refs: `run_desktop.py`)
- 브라우저 health poll 간격/timeout을 줄여 준비 완료 후 오픈 지연을 줄였다. (refs: `run_desktop.py`)
### Tests
- `.venv/bin/python -m pytest tests/test_core.py -q` -> `28 passed`
- `.venv/bin/python -m py_compile run_desktop.py` -> success

## Addendum (2026-03-09) - Desktop startup speed pass 2
### Backend
- 브라우저 오픈 조건을 `health 200` 단독 대기에서 `포트 오픈 또는 health 응답`으로 완화해 초기 체감 대기를 줄였다. (refs: `run_desktop.py`)
### Tests
- `.venv/bin/python -m pytest tests/test_core.py -q` -> `28 passed`
- `.venv/bin/python -m py_compile run_desktop.py` -> success

### Verification
- 회귀 테스트: `.venv/bin/python -m pytest -q` -> `22 passed`
- macOS 빌드: `bash scripts/build_macos_app.sh` -> `Build complete!`
- 참고: Windows 빌드는 macOS 환경이라 실제 실행 검증은 미수행(스크립트/경로만 준비 완료)

## Addendum (2026-03-06) - Android WebView error arrest
### Error fixes
- `ERR_CLEARTEXT_NOT_PERMITTED` 대응:
  - Android Manifest에 `INTERNET`, `usesCleartextTraffic`, `networkSecurityConfig`를 반영했다.
  - `android/app/src/main/res/xml/network_security_config.xml`를 추가했다.
- `ERR_CONNECTION_ABORTED`/무한로딩 대응:
  - `WidgetsBindingObserver` 기반 앱 복귀(`resumed`) 시 WebView 자동 `reload`.
  - main frame 네트워크 에러 감지 시 재연결 오버레이/버튼 노출.
  - 로딩 타임아웃(25초) 감시 추가.

### Verification
- Flutter 정적 점검: `flutter analyze` -> `No issues found`
- Android 빌드: `flutter build apk --release` -> `Built app-release.apk`
- 산출물: `dist/android/HometaxBulkMaker-android-release.apk`

## Addendum (2026-03-06) - Android native offline MVP step-up
### Delivery
- Android 앱을 WebView 래퍼에서 네이티브 오프라인 구조로 전환했다.
  - 로컬 SQLite(`client_master`, `tax_invoice_raw`, `issue_request`, `export_history`)
  - 파일 등록(`.xlsx`) -> 거래처/원본 누적 저장
  - 거래처 검색/선택 + 신규 거래처 추가
  - 발행요청 작성(대표품목/수량/단가/공급가액) + draft 저장
  - 생성 파일 공유 및 히스토리 조회/삭제
- 홈택스 일반/대량 템플릿을 Flutter asset으로 포함하고 템플릿 채움 방식으로 익스포트 변경.
  - 자동 선택: 1-100 일반, 101-1000 일반(대량)
  - 일반 수동 선택 최대 100건, 대량 수동 선택 101-1000건 검증
- 즐겨찾기 기능을 네이티브 앱에 반영했다.
  - 거래처별 즐겨찾기 토글
  - 즐겨찾기만 보기 필터
  - 매출 상위 10 자동 즐겨찾기 반영
  - 원본 계산서 조회 카드 추가(검색 연동)

### Verification
- 정적 점검: `flutter analyze` -> `No issues found`
- 테스트: `flutter test` -> `All tests passed`
- 릴리즈 빌드: `flutter build apk --release` -> `Built app-release.apk`
- 산출물: `dist/android/HometaxBulkMaker-android-release.apk`

## Addendum (2026-03-06) - Android native stabilization step 2
### Delivery
- 거래처 최신값 병합 로직을 `최신일자 + 데이터 품질` 우선으로 보강했다.
  - 기존 버그: date score가 비교결과(-1/0/1)만 가지는 문제를 수정.
  - 개선: 날짜 점수 + 이메일/주소 품질점수 기반으로 최신 후보 선택.
- 익스포트 전 필수 검증을 강화했다.
  - 사업자번호 10자리, 상호/대표/주소, 발행일자 형식, 대표품목, 수량/단가/공급가액 체크.
- 익스포트를 홈택스 템플릿 채움 방식으로 고정하고 자동/수동 형식 선택을 UI에 노출했다.
- 즐겨찾기 기능을 네이티브 앱에 완성했다.
  - 즐겨찾기 토글, 즐겨찾기만 보기, 매출 상위10 일괄 반영.
- 원본 계산서 조회 카드(대표자명 포함 검색 연동)를 추가했다.
- 핵심 로직 테스트를 추가했다.
  - `resolveExportMode`, `dateScoreValue`, `RawInvoiceRow` 후보 선택 우선순위.

### Verification
- 정적 점검: `flutter analyze` -> `No issues found`
- 테스트: `flutter test` -> `5 passed`
- 릴리즈 빌드: `flutter build apk --release` -> `Built app-release.apk`
- 산출물: `dist/android/HometaxBulkMaker-android-release.apk`
