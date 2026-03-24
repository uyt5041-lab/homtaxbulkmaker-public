# 홈택스 계산서 거래처 DB 및 벌크 발행 시스템 설계 문서

## 1. 설계 목표

본 설계는 홈택스 다운로드 엑셀을 원본 이력으로 안전하게 적재하고, 거래처 마스터를 정제하여, 신규 계산서 발행을 위한 홈택스 업로드용 벌크 파일을 생성하는 구조를 정의한다.

핵심 원칙은 다음과 같다.

- MVP는 엑셀 업로드와 엑셀 내보내기만으로 100% 동작해야 한다.
- 원본 이력과 발행 요청 데이터를 분리한다.
- 거래처 마스터는 중복 제거된 현재 상태를 유지한다.
- 원본 추적이 가능해야 한다.
- 업로드 양식 변환 로직은 별도 모듈로 고정한다.
- OCR은 코어 로직을 바꾸지 않고 발행 요청을 생성하는 추가 입력 채널로 설계한다.

## 2. 권장 기술 스택

### 2.1 MVP

- Backend/UI: Python + Streamlit
- 데이터 저장소: SQLite
- 엑셀 처리: pandas + openpyxl

### 2.2 확장형

- Backend API: FastAPI
- Frontend: React
- 데이터 저장소: PostgreSQL
- 배치/작업 큐: Celery 또는 RQ

## 3. 논리 아키텍처

```text
[홈택스 다운로드 엑셀]
        |
        v
[Upload Processor]
        |
        +--> [source_file]
        +--> [tax_invoice_raw]
        +--> [client_master merge]
                        |
                        v
                 [client_master]

[사용자 발행 요청 화면]
        |
        v
[issue_request]
        |
        v
[hometax_upload_exporter]
        |
        v
[업로드용 벌크 엑셀]

[향후 스캔/PDF]
        |
        v
[OCR Processor]
        |
        v
[issue_request]
```

## 4. 디렉터리 구조 제안

```text
project/
├── app/
│   ├── ui/
│   ├── services/
│   ├── parsers/
│   ├── exporters/
│   ├── models/
│   └── validators/
├── data/
│   ├── raw_upload/
│   ├── generated/
│   └── app.db
├── tests/
└── docs/
```

## 5. 데이터 모델 설계

### 5.1 `source_file`

원본 업로드 파일 메타데이터를 관리한다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | UUID / INTEGER PK | 파일 식별자 |
| original_name | TEXT | 업로드 원본 파일명 |
| stored_path | TEXT | 저장 경로 |
| file_hash | TEXT | 중복 업로드 판별용 해시 |
| uploaded_at | DATETIME | 업로드 시각 |
| uploaded_by | TEXT | 업로드 사용자 |
| status | TEXT | uploaded, parsed, failed |
| row_count | INTEGER | 원본 행 수 |
| note | TEXT | 오류 또는 메모 |

### 5.2 `tax_invoice_raw`

홈택스 다운로드 원본 행을 가공 전 기준으로 저장한다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | UUID / INTEGER PK | 원본 행 식별자 |
| source_file_id | FK | 업로드 파일 식별자 |
| written_date | DATE | 작성일자 |
| approval_no | TEXT | 승인번호 |
| issue_date | DATE | 발급일자 |
| transmit_date | DATE | 전송일자 |
| supplier_biz_no | TEXT | 공급자사업자등록번호 |
| supplier_branch_no | TEXT | 공급자 종사업장번호 |
| supplier_company_name | TEXT | 공급자 상호 |
| supplier_ceo_name | TEXT | 공급자 대표자명 |
| supplier_address | TEXT | 공급자 주소 |
| buyer_biz_no | TEXT | 공급받는자사업자등록번호 |
| buyer_branch_no | TEXT | 공급받는자 종사업장번호 |
| buyer_company_name | TEXT | 공급받는자 상호 |
| buyer_ceo_name | TEXT | 공급받는자 대표자명 |
| buyer_address | TEXT | 공급받는자 주소 |
| total_amount | NUMERIC | 합계금액 |
| supply_amount | NUMERIC | 공급가액 |
| invoice_category | TEXT | 전자세금계산서 분류 |
| invoice_type | TEXT | 전자세금계산서종류 |
| issue_type | TEXT | 발급유형 |
| remark | TEXT | 비고 |
| receipt_claim_type | TEXT | 영수/청구 구분 |
| supplier_email | TEXT | 공급자 이메일 |
| buyer_email1 | TEXT | 공급받는자 이메일1 |
| buyer_email2 | TEXT | 공급받는자 이메일2 |
| trustee_biz_no | TEXT | 수탁사업자등록번호 |
| trustee_company_name | TEXT | 수탁사업자 상호 |
| created_at | DATETIME | 적재 시각 |

권장 인덱스:

- `idx_tax_invoice_raw_source_file_id`
- `idx_tax_invoice_raw_buyer_biz_no_branch`
- `idx_tax_invoice_raw_approval_no`

### 5.3 `client_master`

중복 제거 후 현재 거래처 기준 정보를 유지한다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | UUID / INTEGER PK | 거래처 식별자 |
| biz_no | TEXT | 사업자등록번호 |
| branch_no | TEXT NULL | 종사업장번호 |
| company_name | TEXT | 상호 |
| ceo_name | TEXT | 대표자명 |
| address | TEXT | 주소 |
| email1 | TEXT | 이메일1 |
| email2 | TEXT | 이메일2 |
| last_seen_at | DATETIME | 원본 이력에서 마지막 확인 시각 |
| last_used_date | DATE | 최근 거래일 |
| status | TEXT | active, inactive |
| created_at | DATETIME | 생성 시각 |
| updated_at | DATETIME | 갱신 시각 |
| source_raw_id | FK | 대표값 선정 기준이 된 원본 행 |

유니크 키:

- `(biz_no, branch_no)`

`branch_no`가 없는 경우를 위해 구현에서는 빈 문자열 정규화 또는 nullable unique 전략 중 하나를 선택한다.

### 5.4 `client_master_change_log` 선택 테이블

거래처 대표 정보가 바뀔 때 추적이 필요하면 별도 이력 테이블을 둔다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | PK | 변경 이력 식별자 |
| client_id | FK | 거래처 식별자 |
| field_name | TEXT | 변경 컬럼명 |
| old_value | TEXT | 이전 값 |
| new_value | TEXT | 신규 값 |
| changed_at | DATETIME | 변경 시각 |
| source_raw_id | FK | 변경 근거 원본 행 |

### 5.5 `issue_request`

신규 발행 대상 문서를 관리한다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | UUID / INTEGER PK | 발행 요청 식별자 |
| client_id | FK | 거래처 식별자 |
| issue_date | DATE | 발행일자 |
| invoice_type | TEXT | 계산서 종류 |
| receipt_claim_type | TEXT | 영수/청구 |
| supply_amount | NUMERIC | 공급가액 |
| tax_amount | NUMERIC | 세액 |
| total_amount | NUMERIC | 합계금액 |
| item_name | TEXT | 대표 품목 |
| remark | TEXT | 비고 |
| source_type | TEXT | manual, scan, import |
| source_file_id | FK NULL | 입력 원본 파일 식별자 |
| extracted_json | JSON/TEXT NULL | OCR 또는 외부 입력 후보값 원문 |
| status | TEXT | draft, exported, issued, error |
| exported_file_id | FK NULL | 생성 파일 식별자 |
| error_message | TEXT NULL | 생성 또는 검증 실패 사유 |
| created_at | DATETIME | 생성 시각 |
| updated_at | DATETIME | 갱신 시각 |

설계 메모:

- MVP에서는 `source_type=manual`만 사용한다.
- `source_file_id`, `extracted_json`은 NULL 허용으로 두고 향후 OCR 플러그인 연결 지점으로 사용한다.
- 향후 OCR 검수 플로우 도입 시 `status=needs_review`를 추가할 수 있도록 enum 확장 가능하게 구현한다.

### 5.6 `export_file`

벌크 파일 생성 결과를 기록한다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | UUID / INTEGER PK | 생성 파일 식별자 |
| file_name | TEXT | 생성 파일명 |
| stored_path | TEXT | 저장 경로 |
| row_count | INTEGER | 포함 건수 |
| created_at | DATETIME | 생성 시각 |
| created_by | TEXT | 생성 사용자 |
| status | TEXT | generated, downloaded, failed |

## 6. 파서 설계

### 6.1 `hometax_download_parser`

역할:

- 홈택스 다운로드 엑셀 파일 읽기
- 컬럼명 정규화
- 데이터 형변환
- 원본 행 저장용 레코드 생성

세부 규칙:

- 헤더에 공백, 줄바꿈, 중복 컬럼명이 있으면 내부 표준 이름으로 매핑한다.
- 사업자번호는 숫자만 남기고 저장한다.
- 날짜는 `YYYY-MM-DD` 형태로 파싱한다.
- 금액은 정수 또는 소수 없는 숫자로 정규화한다.
- 빈 셀은 `NULL` 또는 빈 문자열 정책 중 하나로 일관 처리한다.

### 6.2 컬럼 매핑 예시

| 원본 컬럼 | 내부 컬럼 |
| --- | --- |
| 작성일자 | written_date |
| 승인번호 | approval_no |
| 발급일자 | issue_date |
| 전송일자 | transmit_date |
| 공급받는자사업자등록번호 | buyer_biz_no |
| 종사업장번호(공급받는자) | buyer_branch_no |
| 상호(공급받는자) | buyer_company_name |
| 대표자명(공급받는자) | buyer_ceo_name |
| 주소(공급받는자) | buyer_address |
| 공급받는자 이메일1 | buyer_email1 |
| 공급받는자 이메일2 | buyer_email2 |

동일 명칭 컬럼이 공급자/공급받는자로 반복되므로 파서에서 순서 기반 또는 사전 정의 인덱스 기반 매핑이 필요하다.

## 7. 거래처 병합 설계

### 7.1 병합 키

- 기본 키: `buyer_biz_no`
- 확장 키: `buyer_biz_no + buyer_branch_no`

운영 정책:

- 종사업장번호가 의미 있게 사용되는 거래처 집합이면 복합 키를 기본 사용한다.
- 종사업장번호가 대부분 비어 있으면 빈 값을 표준값으로 정규화한다.

### 7.2 대표 레코드 선정 규칙

같은 거래처 키에 여러 원본 레코드가 존재할 때 우선순위는 다음과 같다.

1. `transmit_date` 최신
2. `issue_date` 최신
3. 이메일이 하나라도 존재하는 행 우선
4. 주소 길이가 더 긴 행 우선
5. 마지막으로 적재된 행 우선

### 7.3 갱신 정책

- 기존 마스터에 값이 비어 있으면 새 값으로 채운다.
- 새 값이 더 최신이며 정보 품질이 높으면 갱신한다.
- 변경 발생 시 선택적으로 `client_master_change_log`에 남긴다.
- `last_seen_at`, `last_used_date`, `updated_at`는 병합 시 항상 갱신한다.

## 8. 발행 요청 및 업로드 파일 설계

### 8.1 발행 요청 입력 항목

- 거래처 선택
- 발행일자
- 공급가액
- 세액
- 영수/청구 구분
- 계산서 종류
- 대표 품목
- 비고
- source_type 기본값 `manual`

### 8.2 금액 계산 규칙

- 기본 규칙: `세액 = 공급가액 * 0.1`
- `합계금액 = 공급가액 + 세액`
- 예외 입력 허용 여부는 운영 정책으로 결정한다.

### 8.3 `hometax_upload_exporter`

역할:

- `issue_request`를 조회한다.
- 홈택스 업로드 양식 컬럼에 맞춘 DataFrame을 생성한다.
- 엑셀 파일로 저장한다.
- `export_file` 및 `issue_request.status`를 갱신한다.

검증 규칙:

- 거래처 사업자번호 누락 시 생성 불가
- 필수 날짜 누락 시 생성 불가
- 금액 음수 또는 비정상 값 차단
- 영수/청구 값 허용 목록 검증
- 이메일 누락은 정책상 경고로 처리 가능
- 실패 시 `issue_request.error_message`에 사유를 기록

### 8.4 상태 전이 설계

MVP 상태 전이는 다음과 같다.

```text
draft -> exported -> issued
draft -> error
```

향후 OCR 도입 시 다음 상태를 추가한다.

```text
scan input -> needs_review -> draft
```

## 9. UI 흐름 설계

MVP UI는 Streamlit 단일 화면 구성을 기본으로 한다. 사용자는 화면 이동 없이 업로드, 거래처 검색, 발행 요청 작성, 파일 생성, 다운로드를 끝낼 수 있어야 한다.

### 9.1 업로드 화면

- 파일 선택
- 업로드 실행
- 파싱 결과 요약 표시
- 신규 거래처 수, 변경 의심 수, 오류 수 표시

### 9.2 거래처 화면

- 거래처 검색
- 거래처 상세 조회
- 변경 의심 항목 확인
- 상태값 active/inactive 전환

### 9.3 발행 화면

- 거래처 선택
- 발행 요청 입력
- 미리보기
- 벌크 파일 생성
- 생성 완료 후 같은 화면에서 다운로드 제공

### 9.4 이력 화면

- 업로드 파일 이력 조회
- 생성 파일 이력 조회
- 발행 요청 상태 조회

### 9.5 단일 화면 레이아웃 제안

한 화면을 다음 섹션으로 나눈다.

1. 좌측 상단: 홈택스 다운로드 엑셀 업로드
2. 좌측 하단: 업로드 결과와 신규/변경 의심 거래처 요약
3. 중앙: 거래처 검색 및 상세 선택
4. 우측 상단: 발행 요청 입력 폼
5. 우측 하단: 생성 대기 목록, 파일 생성 버튼, 다운로드 영역

### 9.6 OCR 확장 연결점

- 향후 스캔 이미지 또는 PDF 업로드 영역을 같은 화면에 추가할 수 있다.
- OCR 결과는 바로 발행하지 않고 후보값 확인 후 `issue_request`에 저장한다.
- exporter와 거래처 마스터 병합 로직은 변경하지 않는다.

## 10. 검증 및 오류 처리 설계

### 10.1 업로드 시

- 필수 헤더 누락
- 엑셀 파일 손상
- 지원하지 않는 시트 구조
- 중복 업로드 파일 감지

### 10.2 발행 파일 생성 시

- 거래처 필수 정보 누락
- 금액 누락 또는 형식 오류
- 업로드 양식 필수 컬럼 누락

오류는 사용자 메시지와 내부 로그를 모두 남긴다.

## 11. 보안 및 운영 설계

- 원본 파일은 삭제 대신 보관을 기본 정책으로 한다.
- 사업자번호 및 이메일은 업무 데이터이므로 접근 권한이 필요하다.
- SQLite 사용 시 파일 백업 정책을 마련한다.
- PostgreSQL 전환 시 애플리케이션 레이어는 ORM 또는 Repository 패턴으로 DB 의존성을 낮춘다.

## 12. 테스트 설계

### 12.1 단위 테스트

- 사업자번호 정규화
- 컬럼명 매핑
- 금액 계산
- 거래처 병합 우선순위

### 12.2 통합 테스트

- 샘플 원본 파일 업로드 후 `tax_invoice_raw` 적재
- `client_master` 생성 및 갱신
- `issue_request` 생성 후 업로드 파일 생성

### 12.3 회귀 테스트

- 기존 홈택스 양식과 다른 샘플 헤더 입력 시 파서 동작 확인
- 동일 파일 재업로드 시 중복 방지 확인

## 13. 향후 확장 포인트

- OCR 입력 채널 추가
- `needs_review` 상태와 검수 UI 추가
- 업로드 결과 파일 반영 및 발행 성공/실패 자동 상태 업데이트
- 월별 자동 발행 템플릿
- 정기 거래처 스케줄링
- 이메일 검증 강화
- 멀티유저 권한 관리
