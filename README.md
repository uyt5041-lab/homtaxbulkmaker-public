# Hometax Bulk Maker

홈택스 다운로드 엑셀에서 거래처를 정리하고, 발행 요청을 저장한 뒤, 홈택스 업로드용 벌크 엑셀을 만드는 Streamlit MVP 프로젝트입니다.

공개 저장소에는 실데이터 엑셀을 포함하지 않으며, `resources/data/`는 비워 둡니다.

## 실행

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## 실행파일 빌드

macOS에서 앱 번들을 만들려면:

```bash
cd /path/to/homtaxbulkmaker-public
source .venv/bin/activate
bash scripts/build_macos_app.sh
```

빌드 결과:

- `dist/HometaxBulkMaker/HometaxBulkMaker`

Windows에서 exe를 만들려면(Windows PowerShell):

```powershell
cd C:\path\to\hometaxbulkmaker
scripts\build_windows_app.ps1
```

또는:

```bat
scripts\build_windows_app.bat
```

Windows 빌드 결과:

- `dist\HometaxBulkMaker\HometaxBulkMaker.exe`
- `dist\HometaxBulkMaker\` 전체 폴더

중요:

- Windows 실행은 반드시 `dist\HometaxBulkMaker\HometaxBulkMaker.exe`로 해야 합니다.
- PyInstaller `onedir` 빌드는 `_internal` 폴더를 함께 써야 하므로, exe만 따로 복사해서 실행하면 `python314.dll` 로드 오류가 날 수 있습니다.
- Windows 패키징 앱 데이터는 `%LOCALAPPDATA%\HometaxBulkMaker\`를 우선 사용하고, 없으면 `%APPDATA%\HometaxBulkMaker\`를 사용합니다.

## 테스트

```bash
python3 -m pytest
```

## 주요 기능

- 홈택스 `(수정) 계산서 목록조회` 엑셀 업로드
- 원본 이력 저장
- 거래처 마스터 중복 제거 및 갱신
- 거래처 검색 및 발행 요청 저장
- 홈택스 업로드용 벌크 엑셀 생성

## Android 앱 방향

- Flutter 래퍼 기반 진행 문서:
  - [mobile-wrapper-plan.md](fivecircles/architecture/specs/mobile-wrapper-plan.md)
- 초기 스캐폴드 안내:
  - [mobile/flutter_wrapper/README.md](mobile/flutter_wrapper/README.md)

## 익스포트 형식

- `일반`: 1~100건
- `일반`: 한 번에 50건 처리 기준
- `일반(대량)`: 101~1000건
- Streamlit 화면에서 `자동 선택`을 쓰면 1~100건은 일반, 101건 이상은 대량 형식으로 내보냅니다.

## 엑셀 입력 처리

- `.xlsx` 업로드는 그대로 읽습니다.
- `.xls` 업로드는 LibreOffice가 있으면 `.xlsx`로 변환을 먼저 시도합니다.
- LibreOffice가 없으면 `xlrd`로 `.xls` 직접 읽기를 시도합니다.
- 일반 템플릿은 `.xlsx` 변환본 [hometax_invoice_upload_template_standard.xlsx](resources/templates/hometax_invoice_upload_template_standard.xlsx)을 우선 사용합니다.

## 현재 가정

- 홈택스 다운로드 헤더는 문서에 정리한 순서를 따른다.
- 업로드용 벌크 엑셀 컬럼은 현재 기본 매핑으로 구현되어 있으며, 실제 홈택스 업로드 양식 파일을 확보하면 `app/exporters/hometax_upload.py` 기준으로 바로 조정할 수 있다.
- 대량 템플릿 첫 줄 제목에서 `101건 ~ 1000건` 기준을 확인했다.
- 일반 템플릿은 최대 100건이며, 한 번에 50건 처리 기준 경고를 표시하도록 설정했다.
