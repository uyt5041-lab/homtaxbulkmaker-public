# Flutter Android (Native Offline MVP)

HometaxBulkMaker의 Android 네이티브 오프라인 MVP 앱입니다.

기능:
- 홈텍스 다운로드 엑셀(`.xlsx`) 등록
- 거래처 DB 저장/검색/선택
- 수량/단가 입력 기반 발행요청 저장
- 홈텍스 업로드용 `.xlsx` 생성 및 공유 (일반/대량 템플릿 기반)

## 1) Flutter 설치
- macOS: `brew install --cask flutter`
- 설치 확인: `flutter --version`

## 2) Android 프로젝트 초기화 (최초 1회)
`mobile/flutter_wrapper`에서 실행:

```bash
flutter create --platforms=android .
```

이 명령은 `android/` 등 플랫폼 파일을 생성합니다.

## 3) 의존성 설치
```bash
flutter pub get
```

## 4) 실행
```bash
flutter run -d android
```

## 5) APK 빌드
```bash
flutter build apk --release
```

APK 경로:
- `build/app/outputs/flutter-apk/app-release.apk`

## 기본 동작
- 오프라인 로컬 SQLite 기반
- 파일 등록 → 거래처/원본 누적 저장
- 발행요청 draft 저장
- 생성 파일 공유
- 익스포트 형식
  - 자동: 1-100건 일반 / 101-1000건 일반(대량)
  - 일반 수동 선택 시 최대 100건
  - 일반(대량) 수동 선택 시 101-1000건

## 주의사항
- `.xls`는 모바일에서 직접 파싱이 불안정하므로 `.xlsx` 변환 후 등록을 권장합니다.
