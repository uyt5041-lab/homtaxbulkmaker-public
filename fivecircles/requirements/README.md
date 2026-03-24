# Requirements Space

이 폴더는 “요구사항을 쓰고, 논쟁하고, 확정하는” 공간입니다.

**메인 요구사항 소스**: `requiremnet-origin-*` 파일 세트

설명:
- 이 레포에서 요구사항의 기준은 `requiremnet-origin-*` 프리픽스를 가진 문서들입니다.
- Notion Teamspace `HometaxBulkMaker`는 협업용 업스트림 공간이며, 실제 작업 기준은 레포 안의 `requiremnet-origin-*` 문서를 따릅니다.

## 파일 역할
- current.md: 분석 전 요구사항(작업용)
- decisions.md: 분석 후 결정된 사항(확정 기록)
- requirement-origin-.md: 메인 요구사항 SoT
- requirement-origin-ui-mvp.md: UI/UX 관련 요구사항 SoT
- debates/: 불명확/충돌 사항에 대한 논쟁 기록(질문/가설/결론)

## Debate 규칙(추천)
1) 모순/불명확을 발견하면 debates/에 파일을 만든다.
2) 각 주장에는 근거와 영향 범위를 적는다.
3) 결론이 나면 decisions.md에 “확정”으로 옮기고, 필요 시 `requirement-origin-*` 문서를 갱신한다.
