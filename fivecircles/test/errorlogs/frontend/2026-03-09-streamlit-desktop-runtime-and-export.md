Timestamp: 2026-03-09 03:30 KST

Context
- Windows 패키징 실행과 Streamlit 데스크톱 폼 입력/저장 흐름에서 런타임 오류가 연속으로 발생했다.

Issue
- `No module named 'xlwt'`로 패키징 앱 익스포트가 실패했다.
- `selected_client_index`가 문자열로 남아 `'>=' not supported between instances of 'str' and 'int'`가 발생했다.
- 발행 요청 폼 검증 에러 후 거래처 검색/신규거래처 추가 인터랙션이 불안정해졌다.

Resolution
- PyInstaller spec/Windows 빌드 스크립트에 `xlrd`, `xlwt` hidden import와 metadata 포함을 추가했다.
- `selected_client_index`를 렌더 직전마다 정수로 정규화하는 방어 코드를 넣었다.
- 섹션 3 알림을 세션 메시지 + rerun 방식으로 바꿔 폼 내부 error 렌더가 UI 상태를 잡아먹지 않게 했다.

Prevention
- 패키지 의존성을 추가하면 `requirements`, PyInstaller spec, Windows 빌드 스크립트를 같이 점검한다.
- Streamlit `session_state`로 위젯 key를 재사용할 때는 타입을 신뢰하지 말고 비교 전에 정규화한다.
