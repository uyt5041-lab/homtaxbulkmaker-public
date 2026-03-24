# Learn From Logs

This document records insights gained from errors to prevent recurrence.

## [2026-01-15] VS Code Task Automation for Interactive CLIs
- **Interactive Shell is Key**: When running tasks that depend on `.zshrc` (aliases, functions, PATH), always use `"shell": { "executable": "/bin/zsh", "args": ["-l", "-i", "-c"] }`.
- **Silent Background Tasks**: To prevent the infinite loading spinner on long-running/interactive tasks:
    1. Set `"isBackground": true`.
    2. Provide a `problemMatcher` with `background` patterns.
    3. Ensure the command produces *some* output at startup (e.g., using `echo`) to trigger the pattern matcher.
- **Group vs Independent**: Using `"group": "..."` in presentation settings will split the terminal pane (Tmux-style). To open in new tabs, omit the `group` property or use unique ones.
- **CLI task invocation**: `code --run-task` is not a standard CLI feature for external terminals; prefer IDE-native keybindings or internal task runner.

## [2026-01-16] Docker build failed due to missing common module
- **Root cause**: Service Dockerfile built an isolated Gradle project without including `:common`, so Gradle could not resolve the module.
- **Prevention**: Standardize Dockerfiles to copy `common/` and add `include 'common'` + `include 'services:<name>'` before running `bootJar`. (refs: fivecircles/test/errorlogs/backend/2026-01-16-spoiler-policy-common-missing.md)

## [2026-01-16] QA docker build failed due to missing Lombok
- **Root cause**: `qa-service` used Lombok annotations without Lombok dependencies in Gradle.
- **Prevention**: Add Lombok `compileOnly` + `annotationProcessor` for services using Lombok. (refs: fivecircles/test/errorlogs/backend/2026-01-16-qa-lombok-missing.md)

## [2026-01-16] QA port mapping mismatch
- **Root cause**: App listened on 8091 while compose mapped `8091:8080`, causing connection resets.
- **Prevention**: Align app port, Dockerfile `EXPOSE`, and compose port mapping. (refs: fivecircles/test/errorlogs/backend/2026-01-16-qa-port-mismatch.md)

## [2026-01-16] MySQL port conflict on bit-ts
- **Root cause**: Host 3306 already bound; compose could not publish MySQL.
- **Prevention**: Use `DB_PORT=3307` for C-only runs and document the default. (refs: fivecircles/test/errorlogs/backend/2026-01-16-mysql-port-conflict.md)
### Mockito unnecessary stubbing in event-service tests
Cause:
- policyServiceClient stubs were added for tests where uptoEpisode was null

Preventive rule:
- Only stub methods exercised in the test path or use lenient() for optional calls
### Spoiler policy port mismatch in docker-compose
Cause:
- compose mapped 8090:8080 while app listens on 8090

Preventive rule:
- Align compose ports with app server.port or add application-docker.yml
### MySQL volume skips init.sql
Cause:
- Existing mysql volume prevents init.sql from creating hometaxbulkmaker_event/hometaxbulkmaker_wiki

Preventive rule:
- Ensure DBs exist before service start or recreate mysql volume
### Flyway history table collision risk
Cause:
- Multiple services share flyway_schema_history in one DB

Preventive rule:
- Set SPRING_FLYWAY_TABLE per service and keep default in application.yml (refs: fivecircles/test/errorlogs/backend/2026-01-20-flyway-history-collision-risk.md)
### Exposure queries missing source_status gate
Cause:
- Event exposure queries did not filter APPROVED only

Preventive rule:
- Apply source_status='APPROVED' + episode_end<=K to all exposure queries and join event for character lists (refs: fivecircles/test/errorlogs/backend/2026-01-20-source-status-gate-missing.md)
### Traversal must expand safe graph
Cause:
- BFS expansion happened without K/APPROVED gating

Preventive rule:
- Join event in relation queries and apply K + APPROVED during traversal (refs: fivecircles/test/errorlogs/backend/2026-01-20-bfs-safe-graph-missing.md)
### PRECEDES direction ambiguity
Cause:
- from/to semantics not fixed, making reverse traversal unclear

Preventive rule:
- Define PRECEDES as from=previous, to=next and use to_event_id for reverse traversal (refs: fivecircles/test/errorlogs/backend/2026-01-20-precedes-direction-ambiguous.md)
### Character-event reverse index missing
Cause:
- event_character lacked character_id->event_id index for timeline queries

Preventive rule:
- Add idx_ec_character_event (character_id, event_id) migration (refs: fivecircles/test/errorlogs/backend/2026-01-20-character-event-index-missing.md)
### V2 event_character insert should not include role
Cause:
- V2 schema lacks event_character.role but mapper attempted role insert

Preventive rule:
- Use role-less insert in V2; add role only after V3 migration (refs: fivecircles/test/errorlogs/backend/2026-01-20-v3-role-column-missing.md)
### MCP tools not exposed in Codex session
Cause:
- MCP collab flag off and local MCP template drifted from ~/.codex/config.toml

Preventive rule:
- Enable collab before session start; keep .mcp.json mirrored; verify .mcp-env.sh is sourced
### Playwright strict mode with duplicate labels
Cause:
- getByText("타임라인") matched both nav and modal tab during dashboard checks

Preventive rule:
- Scope Playwright locators to the modal/section container when labels repeat (refs: fivecircles/test/errorlogs/frontend/2026-01-22-playwright-strict-mode.md)
### Playwright timeline list assertion before data load
Cause:
- Timeline list asserted before /api/event/v2 response completed

Preventive rule:
- Wait for API response and list render before counting items (refs: fivecircles/test/errorlogs/frontend/2026-01-22-playwright-timeline-wait.md)
### Playwright server test 502 due to gateway route not applied
Cause:
- Frontend server returned 502 when gateway/auth changes were not deployed, blocking drama fetch.

Preventive rule:
- Ensure gateway/auth changes are deployed on server before browser tests; redeploy `api-gateway`/`auth-service` then rerun Playwright.
### Playwright runner mismatch
Cause:
- Root run used playwright package without @playwright/test, causing config/test mismatch

Preventive rule:
- Run Playwright from front with @playwright/test or add @playwright/test to root before using root CLI
### Playwright dev login dependency
Cause:
- DevAuth accounts missing on server, causing login-based UI flows to stall

Preventive rule:
- Seed a dedicated test user or use API-seeded submissions for wiki tests
### Playwright strict-mode: timeline causes
Cause:
- Cause summary appeared in both timeline list and detail list

Preventive rule:
- Scope locators to the detail panel section for causes/effects
### Playwright server test uses stale frontend build
Cause:
- Server deployment not updated after frontend changes

Preventive rule:
- Push + deploy frontend before running Playwright against server URL
### Auth flyway checksum mismatch
Cause:
- Applied migration V1 checksum differs from local file

Preventive rule:
- Never modify applied migrations; add new versions or run flyway repair intentionally
- When branch drift exists, verify actual tables/columns before assuming Flyway history reflects schema (refs: fivecircles/test/errorlogs/backend/2026-01-28-auth-flyway-checksum-mismatch.md)
### User-service flyway metadata drift can surface as login 401
Cause:
- `hometaxbulkmaker_user.flyway_schema_history_user` V2 metadata (description/script) drifted from migration file, so `user-service` exited and auth dependency failed.

Preventive rule:
- On login-wide 401, check `gateway -> auth -> user-service` chain first; for Flyway failures, validate checksum + description + script before retrying. (refs: fivecircles/test/errorlogs/backend/2026-02-11-user-service-flyway-checksum-login-401.md)
### Auth email verification send failure (SMTP)
Cause:
- auth-service uses smtp.naver.com with missing/invalid credentials in test env; EMAIL_SEND_FAILURE thrown

Preventive rule:
- Use Mailhog for test env (MAIL_HOST/PORT + disable SMTP auth) or set valid SMTP creds before testing
### Playwright drawer close blocked by backdrop
Cause:
- Modal backdrop intercepted clicks on close button in qa_widgets.spec.js

Preventive rule:
- Close drawers via backdrop or stable selector to avoid overlay pointer interception

## [2026-02-05] MinIO URL deletion logic failure with subdirectories
- **Root cause**: The `delete` logic previously used `lastIndexOf("/") + 1` to extract the object name from the URL, which only worked for flat bucket structures. When subdirectories were introduced (e.g., `dramas/uuid-file.jpg`), it only extracted the filename, missing the directory path, leading to 404 errors on deletion attempts.
- **Prevention**: Use a more robust extraction logic that identifies the start of the object path by finding the bucket name in the URL and taking everything after it (e.g., `fileUrl.substring(fileUrl.indexOf(bucket + "/") + bucket.length() + 1)`).

## [2026-02-11] Login 401 can be downstream dependency failure
- **Root cause**: Login 401 on gateway was caused by `user-service` startup failure (Flyway checksum mismatch), not by wrong passwords.
- **Prevention**: For auth failures, validate dependency chain in order: gateway policy -> auth-service logs -> user-service health/Flyway status before rotating credentials. (refs: fivecircles/test/errorlogs/backend/2026-02-11-user-service-flyway-checksum-login-401.md)

## [2026-02-11] API wrapper mismatch can break Notification fetch
- **Root cause**: `apiClient.handleResponse` assumed all success responses follow `{result:'SUCCESS', data:...}` wrapper, but notification list endpoint returned raw page JSON.
- **Prevention**: Response parser must support both wrapped and raw JSON success contracts; keep HTTP status as primary error gate.

## [2026-02-11] ProductionQ override UI must tolerate optional strict predicate list
- **Root cause**: `ProductionQSection` override placeholder called `.join()` on optional `strict_must.predicateCodeAnyOf`, causing runtime crash for keyword-only strict templates.
- **Prevention**: UI placeholders/read paths for optional template fields must always use null-safe access (`?.` + fallback).
### Timeline sort priority must separate CAUSE/FOCUS/EFFECT
Cause:
- Single priority function treated CAUSE and EFFECT equally, FOCUS always last

Preventive rule:
- When sorting tagged timeline items, assign distinct sort priorities per tag (CAUSE<FOCUS<EFFECT) and keep dedup priority separate (FOCUS always wins)
### Docker build context must include runtime taxonomy resources
Cause:
- `processResources` loaded taxonomy JSON from `scripts/ops/...`, but docker build copied only service/common sources so the resource was silently omitted from `app.jar`

Preventive rule:
- If a Spring resource comes from outside `src/main/resources`, Dockerfile must copy that path and Gradle should fail fast when the file is missing (refs: fivecircles/test/errorlogs/backend/2026-03-03-taxonomy-dashboard-docker-resource-missing.md)
### Taxonomy overview modal scroll failures are usually layout, not preview API
Cause:
- Taxonomy dashboard opens preview requests on node/axis change by design; the actual modal scroll failure came from broken height inheritance in the Tailwind container chain.

Preventive rule:
- For modal scroll bugs, check `body overflow lock` and inner `flex-1 / min-h-0 / overflow-y-auto` layout before blaming preview/event API calls. (refs: fivecircles/test/errorlogs/frontend/2026-03-03-taxonomy-overview-modal-scroll-lock-layout.md)

## [2026-03-05] Streamlit packaged app 404 is not the same as dev server success
- **Root cause**: `streamlit run streamlit_app.py` 개발 서버는 정상이어도, PyInstaller 번들 안에서는 Streamlit이 `global.developmentMode=True`로 잘못 판단해 `/`를 Node dev server 경로로 처리할 수 있다.
- **Symptom**: `/_stcore/health`는 200인데 `/`는 404, 로그에는 `Serving static content from the Node dev server`가 출력된다.
- **Prevention**:
  1. 번들 검증은 개발 서버 검증과 분리한다.
  2. 런처에서 `streamlit.config.set_option("global.developmentMode", False)`를 명시한다.
  3. PyInstaller에는 `--collect-all streamlit`을 포함한다.
  4. 번들 실행 후 `/`와 `/_stcore/health`를 둘 다 확인한다.

## [2026-03-05] Do not report bundle success from a dev-server-only check
- **Root cause**: 브라우저와 Playwright로 `streamlit run` 경로를 확인한 뒤, 사용자가 겪는 `.app` 404와 동일하게 해결된 것처럼 표현했다.
- **Symptom**: 사용자는 여전히 404를 보고 있는데, 응답은 "된다" 쪽으로 전달되어 신뢰를 깎는다.
- **Prevention**:
  1. `개발 서버`, `run_desktop.py`, `PyInstaller onedir`, `.app 번들`을 구분해서 보고한다.
  2. 확인한 범위를 먼저 말하고, 미확인 경로는 미확인이라고 명시한다.
  3. 사용자가 보고한 증상 경로를 우선 재현한 뒤 결론을 말한다.

## [2026-03-05] Streamlit UI smoke tests do not replace real packaged-app validation
- **Root cause**: pytest와 AppTest, Playwright로 UI/서비스 흐름을 확인했지만, 패키징 런타임의 정적 파일 경로와 config 분기 문제는 별도였다.
- **Symptom**: 테스트는 모두 통과해도 실제 `.app`은 404 또는 무반응일 수 있다.
- **Prevention**:
  1. 패키징 이슈가 포함된 작업은 `테스트 통과`와 별개로 `실제 번들 실행 검증` 단계를 둔다.
  2. macOS 앱 작업은 최소한 `dist/.../HometaxBulkMaker` 실행과 HTTP 응답 확인까지 포함한다.

## [2026-03-05] Streamlit custom CSS DOM selector fragility
- **Root cause**: Tried applying colored borders to `st.container()` using strict CSS hierarchy (`div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > div#section-1)`). Streamlit's internal generated HTML depth changes depending on content and versions, breaking the strict child selector.
- **Symptom**: Custom styles applied via `unsafe_allow_html=True` failed silently.
- **Prevention**: Use a more robust selector targeting the unique ID directly anywhere inside the container: `div[data-testid="stVerticalBlockBorderWrapper"]:has(#section-1)`.

## [2026-03-06] Android WebView cleartext policy blocks local HTTP
- **Root cause**: Android 앱이 `http://` 엔드포인트를 로드하지만 Manifest/network security cleartext 허용 설정이 없어 정책 차단됨.
- **Symptom**: 앱에서 `ERR_CLEARTEXT_NOT_PERMITTED` 표시.
- **Prevention**:
  1. `AndroidManifest.xml`에 `INTERNET`, `usesCleartextTraffic`, `networkSecurityConfig`를 함께 선언한다.
  2. `res/xml/network_security_config.xml`에 `cleartextTrafficPermitted=true`를 명시한다.
  3. APK 재빌드 후 실기기에서 동일 URL 재검증한다.

## [2026-03-06] Android app resume can cause aborted WebView session
- **Root cause**: 백그라운드 전환 후 복귀 시 WebView 연결이 끊겨도 lifecycle 복구/timeout 처리가 없어 화면이 무한 로딩으로 남음.
- **Symptom**: 앱 복귀 직후 `ERR_CONNECTION_ABORTED` 또는 무한 로딩.
- **Prevention**:
  1. `WidgetsBindingObserver`로 `resumed` 상태에서 WebView `reload()`를 자동 수행한다.
  2. `onWebResourceError`에서 main frame 에러를 감지해 즉시 재시도 UI를 노출한다.
  3. 로딩 타임아웃을 두고 장시간 로딩을 오류 상태로 전환한다.

## [2026-03-09] Streamlit packaged app dependency changes need bundle sync
- **Root cause**: 익스포트 로직에 `xlwt`/`xlrd`를 추가했지만, PyInstaller spec과 Windows 빌드 스크립트에 hidden import와 metadata 반영이 누락될 수 있었다.
- **Symptom**: 패키징된 Windows 앱에서 `No module named 'xlwt'`로 익스포트 실패.
- **Prevention**:
  1. 새 런타임 의존성을 추가하면 `requirements.txt`, `HometaxBulkMaker.spec`, `scripts/build_windows_app.ps1`를 함께 점검한다.
  2. 패키징 이슈는 소스 실행 테스트와 분리해 새 빌드 산출물로 확인한다.

## [2026-03-09] Streamlit widget state types must be normalized before numeric logic
- **Root cause**: `st.session_state.selected_client_index`가 패키징/세션 복원 경로에서 문자열로 남을 수 있는데, 숫자 비교 전에 정규화하지 않았다.
- **Symptom**: `'>=' not supported between instances of 'str' and 'int'` 예외로 거래처 선택 섹션 렌더 실패.
- **Prevention**:
  1. `session_state`에서 읽은 인덱스/수량/금액 값은 비교 전에 `int(...)` 안전 변환 헬퍼를 거친다.
  2. 폼 검증 에러는 폼 내부 즉시 렌더보다 `session notice + rerun` 구조를 우선 고려한다. (refs: `fivecircles/test/errorlogs/frontend/2026-03-09-streamlit-desktop-runtime-and-export.md`)

## [2026-03-09] Desktop launcher startup delay is often in the launcher, not just Streamlit render
- **Root cause**: 런처가 시작 시점에 무거운 Streamlit import, 광범위한 포트 스캔, 느린 browser health poll을 같이 수행하면 브라우저 오픈까지 체감 지연이 커진다.
- **Symptom**: 앱 실행 후 브라우저가 뜨기까지 오래 기다리게 되고, 특히 Windows에서 더 답답하게 느껴진다.
- **Prevention**:
  1. Streamlit 모듈 import는 `main()` 안으로 늦춘다.
  2. Windows에서는 `lsof` 기반 기존 서버 정리/재사용 스캔을 최소화한다.
  3. health poll timeout과 간격을 낮춰 준비 완료 즉시 브라우저를 연다.
