# Mistakes Arrest

Purpose
- 경로 실수(컨트롤러/스펙/게이트웨이 불일치) 재발 방지.

Trigger
- 404/경로 불일치 발생
- v1/v2 prefix 혼선
- "api-contract랑 경로 안맞음" 피드백

Alignment Flow (Keyword Check)
1) 키워드 스캔
- controllers: `@RequestMapping`, `@GetMapping`, `@PostMapping`
- docs: `Base URL`, `GET /`, `POST /`
- gateway: `/api/*` routes

2) 기준 문서 확인
- `fivecircles/architecture/specs/api-contract.md`
- `fivecircles/architecture/specs/event-v2-api.md`
- `services/api-gateway/src/main/resources/application-docker.yml`

3) 불일치 분류
- [경로설정] base URL 불일치
- [api분류] v1/v2 prefix 혼선
- [게이트웨이] 라우트 누락/리라이트 문제

4) 수정 순서
- 컨트롤러 경로 → 스펙 문서 → 게이트웨이 라우트
- 내 영역 외 파일은 `origin/develop`로 되돌림

5) 테스트
- 서버 curl로 v1/v2 대표 엔드포인트 확인

6) 기록
- `fivecircles/work/update.md`
- 필요 시 `fivecircles/scoring/optimization.md`

Response Output Arrest
- Trigger: "diff 보여줘", "출력 보여줘" 요청인데 요약만 전달한 경우.
- Rule: 요청받은 출력(디프/로그)을 먼저 제공하고, 요약은 확인 요청 후 제공.

Commit Timing Guardrail
1) 커밋 전 체크
- "새 브랜치 + 투두 완료 후 커밋" 지시 여부 확인
- 지시가 있으면 커밋 금지
2) 실수 시 조치
- 즉시 스테이징/커밋 중단
- `fivecircles/agent/mistakes-repeating.md`에 기록

Server Sync Guardrail
1) 테스트 전 체크
- `fivecircles/architecture/specs/test-server-policy-4C.md`의 Latest Sync Check 실행
2) 불일치 시 조치
- 서버에서 develop 최신화 후 테스트 재개

Tool Usage Compliance
- Trigger: User explicitly instructs to use a specific tool (e.g., "Use Playwright").
- Mistake: Attempting alternative methods (e.g., `browse_web`, `curl`) that fail or are inappropriate.
- Arrest: MUST use the requested tool. If the tool is unavailable to the current agent, delegate the task to an agent (e.g., Codex) that can use it.
- Reference: User instruction "playwright 써서 프론트 점검하라니까?".

Tool Recognition Failure
- Trigger: Claiming "I don't have the tool" when it is actually available (e.g., `fetch_page` from Playwright MCP).
- Mistake: Falsely delegating tasks or refusing work due to incomplete check of available tools.
- Arrest: ALWAYS check `.mcp.json` definitions and the current `available_tools` list before claiming inability. Recognize aliases (e.g., `fetch_page` IS Playwright).
- Reference: User instruction "뭐야 없다고? 분명 만들었는데?".

Cross-Agent Change Guardrail
- Trigger: 작업 중 `fivecircles/agent/queue.json`, `fivecircles/agent/sync.md`, `fivecircles/work/update.md`가 예상치 않게 변경되어 있음.
- Mistake: "내가 만든 변경"으로 가정하고 섞어서 커밋하거나, 반대로 무단으로 원복함.
- Arrest:
  1) 작업 시작/커밋 직전, 아래를 먼저 확인하고 변화가 있으면 "작성자/근거"를 확인한다.
     - `fivecircles/agent/queue.json`
     - `fivecircles/agent/sync.md`
     - `fivecircles/work/update.md`
  2) 이미 작업 로그/큐에 "작성자/요청"이 있으면: 변경을 유지하고, 커밋 메시지/PR 본문에 "외부 에이전트 변경 포함"을 표시만 한다.
  3) 근거(로그/큐)가 없으면: 사용자에게 포함/제외/원복 중 무엇을 원하는지 질문한다.
  4) 절대 임의로 삭제/원복하지 않는다(특히 다른 에이전트 공지/큐).

UI Scroll Diagnosis Guardrail
- Trigger: 모달/드로어/오버뷰에서 "스크롤이 안 된다"는 제보가 들어왔을 때.
- Mistake: 선택 변경 시 자동으로 일어나는 preview/API 호출을 원인으로 단정하고, 레이아웃 scroll container 문제를 늦게 본다.
- Arrest:
  1) 먼저 해당 UI가 설계상 자동 preview 호출을 하는지 확인하고, 호출 자체를 오류 원인으로 취급하지 않는다.
  2) `body overflow lock`과 별도로, 실제 내부 컨테이너에 `flex-1 / min-h-0 / overflow-y-auto` 체인이 있는지 확인한다.
  3) Tailwind 모달은 `max-h`만으로 끝내지 말고, 본문 래퍼와 좌우 패널의 스크롤 책임을 명시적으로 분리한다.
  4) 원인 확정 전에는 "API가 문제"라고 단정하지 않는다.

Packaged App Verification Guardrail
- Trigger: 데스크톱 실행파일/앱 번들 이슈를 다룰 때.
- Mistake: `streamlit run` 개발 서버가 뜨는 것을 확인하고, `.app` 또는 패키징 결과물도 동일하게 정상이라고 간주함.
- Arrest:
  1) 개발 서버 확인과 패키징 앱 확인을 절대 같은 검증으로 취급하지 않는다.
  2) `.app` 또는 `dist/.../HometaxBulkMaker`를 직접 실행해서 `/`와 `/_stcore/health`를 둘 다 확인한다.
  3) 검증 결과를 말할 때는 반드시 `개발 서버`, `런처(run_desktop.py)`, `패키징 번들` 중 무엇을 확인했는지 분리해서 말한다.
  4) 사용자가 "404"라고 하면, 먼저 번들 실행 로그에서 `Serving static content from ...` 문구를 확인하고 `Node dev server` 분기 여부를 본다.

Streamlit Bundle Guardrail
- Trigger: PyInstaller로 Streamlit 앱을 패키징할 때.
- Mistake: Streamlit 정적 파일 누락이나 `global.developmentMode` 자동 판정 때문에 번들에서만 `/`가 404가 되는데, 서버가 떠 있다는 이유로 원인을 늦게 좁힘.
- Arrest:
  1) PyInstaller 빌드에는 `--collect-all streamlit`을 포함한다.
  2) 번들 런처에서는 `streamlit.config.set_option("global.developmentMode", False)`를 강제로 설정한다.
  3) 브라우저는 `/_stcore/health`가 200일 때만 연다.
  4) 번들 검증 시 로그에 아래 둘 중 무엇이 찍히는지 반드시 확인한다.
     - 정상: `Serving static content from .../streamlit/static`
     - 비정상: `Serving static content from the Node dev server`

Streamlit Runtime State Guardrail
- Trigger: 패키징 앱 또는 재실행 후 `st.session_state` 값이 기대 타입과 다르게 복원될 때.
- Mistake: selectbox/number input key 값을 정수라고 가정하고 바로 `>=`, `+`, DB 파라미터 비교에 사용함.
- Arrest:
  1) `session_state`에서 읽은 인덱스/금액/수량 값은 비교 전에 안전 변환 헬퍼(`int` fallback)를 거친다.
  2) 폼 검증 실패는 폼 내부 `st.error`만으로 끝내지 말고, 필요 시 `session notice + rerun`으로 UI 상태를 재정렬한다.
  3) 패키징 런타임 오류는 개발 서버 재현만으로 닫지 않고, 실제 번들 실행에서 동일 시나리오를 다시 본다.

Packaging Dependency Sync Guardrail
- Trigger: 새 파이썬 런타임 의존성(`xlwt`, `xlrd` 등)을 추가하거나 익스포트/런처 코드가 새 모듈을 import할 때.
- Mistake: `requirements.txt`만 수정하고 PyInstaller spec/Windows 빌드 hidden import 구성을 놓침.
- Arrest:
  1) 새 의존성 추가 시 `requirements.txt`, `HometaxBulkMaker.spec`, `scripts/build_windows_app.ps1`를 함께 확인한다.
  2) 패키징 오류(`No module named ...`)가 나오면 기존 산출물을 재사용하지 말고 새 번들을 다시 빌드한다.

Android Cleartext Guardrail
- Trigger: Android WebView에서 `ERR_CLEARTEXT_NOT_PERMITTED` 발생 (`http://` URL 접속).
- Mistake: 앱이 로컬/사설망 HTTP 엔드포인트를 사용하지만 Android `cleartext` 정책 설정을 누락함.
- Arrest:
  1) `android/app/src/main/AndroidManifest.xml`에 아래 3가지를 반드시 포함한다.
     - `<uses-permission android:name="android.permission.INTERNET" />`
     - `android:usesCleartextTraffic="true"`
     - `android:networkSecurityConfig="@xml/network_security_config"`
  2) `android/app/src/main/res/xml/network_security_config.xml`에 `<base-config cleartextTrafficPermitted="true" />`를 설정한다.
  3) 릴리즈 APK 재빌드 후 실기기에서 동일 URL 재접속으로 확인한다.

Android Resume Connection Guardrail
- Trigger: 앱 백그라운드 전환 후 복귀 시 WebView가 무한 로딩되거나 `ERR_CONNECTION_ABORTED`가 발생.
- Mistake: 앱 lifecycle 복귀 시점 복구 로직이 없어 끊긴 세션/소켓 상태를 사용자 수동 재시작에 의존함.
- Arrest:
  1) `WidgetsBindingObserver`를 적용해 `AppLifecycleState.resumed`에서 WebView `reload()`를 수행한다.
  2) 메인 프레임 네트워크 에러(`onWebResourceError`, `isForMainFrame`)를 감지해 사용자에게 즉시 재시도 버튼을 제공한다.
  3) 로딩 타임아웃(예: 25초) 감시를 추가해 무한 로딩 상태를 오류 상태로 승격한다.
  4) 개선 후 `analyze + release build`까지 완료하고, 앱 전환(백그라운드→복귀) 시나리오로 수동 검증한다.

Verification Honesty Guardrail
- Trigger: 사용자가 "되냐", "확인했냐", "브라우저까지 봤냐"라고 물을 때.
- Mistake: 일부 경로만 확인하고 전체 사용 경로가 검증된 것처럼 단정함.
- Arrest:
  1) 확인한 범위를 정확히 말한다. 예: `개발 서버는 확인했지만 앱 번들은 아직 미검증`.
  2) 사용자 증상과 다른 경로를 확인했으면, 그 차이를 먼저 인정하고 바로 같은 경로로 재현한다.
  3) `테스트 통과`는 `실사용 확인`의 대체가 아님을 기본 전제로 둔다.

## Incident (2026-01-22) - Gemini 필독
- Mistake (원인): auth-service는 `UserValidationResponse.userId`를 기대하지만 user-service는 `UserAuthResponse.id`로 응답해 JWT에 userId 클레임이 비어짐.
- Symptom: 로그인 직후 `/api/user/v1/me`가 500, user-service 로그에 `MissingRequestHeaderException: X-User-Id`.
- Detection: 로그인 200 OK + user DB 존재 확인 + /me 500 조합으로 매핑 누락을 역추적.
- Arrest (해결법): DTO 필드명 정렬(`id` → `userId` 또는 `@JsonProperty("id")`) 후 login → /me 헤더 주입 여부까지 재검증.

## Incident (2026-01-23) - Gemini 필독
- Mistake (원인): `replace` 툴 사용 시 기존 내용(announcements)을 충분히 포함하지 않은 `new_string`을 구성하여, 의도치 않게 기존 텍스트(alias 관련 공지 등)가 삭제될 뻔한 위험 초래.
- Symptom: 유저가 "왜 갑자기 앨리어스 명령어를 치려 하느냐"며 의도와 다른 동작(또는 데이터 손실 위험)을 감지하고 지적함.
- Detection: `replace` 툴의 `old_string`과 `new_string` 파라미터 구성 시, 파일의 전체 문맥(context)을 무시하고 부분적으로만 덮어쓰려다 발생.
- Arrest (해결법): 리스트나 블록 구조의 파일을 수정할 때는 **기존 내용을 반드시 포함**하여 `new_string`을 작성하거나, 수정 범위를 최소화하여 다른 정보가 유실되지 않도록 엄격히 검증할 것. 수정 전 `read_file`로 확인한 내용과 수정 후의 예상 결과가 일치하는지 한 번 더 생각할 것.

## Incident (2026-01-26) - Duplicate Import
- Mistake (원인): 타입스크립트 파일(`EventTimelinePage.tsx`) 수정 시, 이미 상단에 존재하는 import 구문을 확인하지 않고 중복으로 타입을 import 함.
- Symptom: `Identifier 'Drama' has already been declared` 빌드 에러 발생.
- Arrest (해결법): 코드 추가 시 파일 상단의 `import` 섹션을 먼저 확인(read_file)하거나, IDE/Linter가 없는 환경에서는 문자열 검색(grep)을 통해 해당 심볼이 이미 import 되어 있는지 확인할 것.

## Incident (2026-01-26) - Missing Playwright Dependency
- Mistake (원인): Playwright 테스트 실행 요청을 받았으나 `front/package.json`에 `@playwright/test`가 누락되어 있어 실행 실패.
- Symptom: `npm list` 실패, 테스트 실행 불가.
- Arrest (해결법): Playwright 관련 작업을 수행하기 전에 반드시 `package.json`을 확인하고, 필요한 경우 `npm install --save-dev @playwright/test` 및 브라우저 설치(`npx playwright install chromium`)를 선행할 것.

## Incident (2026-01-26) - Docker Port Mismatch
- Mistake (원인): `api-gateway`는 환경변수로 포트(8084)를 받아 라우팅하지만, 대상 서비스(`character-service`)는 `docker-compose.yml`에서 해당 포트 변수를 주입받지 못해 기본 포트(8080)로 구동됨.
- Symptom: Gateway에서 500 Error (`Connection Refused`) 발생.
- Arrest (해결법): `docker-compose.yml` 작성 시, `.env`에 정의된 포트 변수를 `api-gateway`뿐만 아니라 **대상 서비스의 `SERVER_PORT` 환경변수**로도 반드시 주입하여 포트를 동기화할 것.

## Incident (2026-01-26) - Mock Data Masking 500 Error
- Mistake (원인): 프론트엔드가 초기 로딩 시 Mock 데이터나 정적 데이터를 보여주어, 실제 백엔드 API가 500 에러를 내고 있음에도 "정상 작동"으로 오판함.
- Symptom: 메인 페이지는 뜨지만, 상세 페이지 이동이나 버튼 클릭 시 500 에러 또는 타임아웃 발생.
- Arrest (해결법): "접속 확인"에 그치지 말고, **실제 API 호출이 발생하는 상호작용(버튼 클릭, 상세 진입)**까지 자동화 테스트(Playwright)에 포함시켜야 함. "화면이 보인다"는 것과 "서비스가 된다"는 것은 다름을 인지할 것.

## Incident (2026-01-26) - Ignored File Read Failure
- Mistake (원인): 로그 파일이나 임시 파일(`errorlogs/`) 등 `.gitignore`에 포함된 파일을 `read_file` 툴로 읽으려다 실패함.
- Symptom: `File path ... is ignored by configured ignore patterns` 에러 발생.
- Arrest (해결법): 로그, 빌드 아티팩트 등 gitignore 대상 파일을 읽어야 할 때는 `read_file` 대신 **`run_shell_command("cat <file>")`**를 사용하여 파일 시스템에 직접 접근할 것.

## Incident (2026-02-25) - Event Rebuild Side Effect (Auth/Notification Down)
- Mistake (원인): 이벤트 서비스 재빌드/재기동 작업 시 의존 서비스 상태를 함께 점검하지 않아 `auth-service`/`notification-service`가 내려간 상태를 놓침. 두 서비스 모두 `restart: no`라 자동 복구되지 않음.
- Symptom: 로그인 요청(`POST /api/auth/v1/login`)이 gateway에서 500으로 실패하고, gateway 로그에 `UnknownHostException: hometaxbulkmaker-auth-service`가 반복됨.
- Detection: `docker compose ps -a`에서 `auth-service Exited (137)`, `notification-service Exited (137)` 확인. `notification-service`는 `OOMKilled=true`.
- Arrest (해결법):
  1) 단일 서비스 빌드 시 `docker compose up -d --build --no-deps event-service`를 기본으로 사용한다.
  2) 핵심 서비스(`auth-service`, `notification-service`)에 `restart: unless-stopped`를 설정한다.
  3) 재기동/재빌드 직후 `docker compose ps -a`로 `auth-service`, `notification-service`, `api-gateway` 상태를 즉시 확인한다.
  4) 로그인 500 발생 시 gateway에서 `UnknownHostException` 여부를 먼저 확인하고, DNS/서비스 다운을 1순위로 진단한다.
