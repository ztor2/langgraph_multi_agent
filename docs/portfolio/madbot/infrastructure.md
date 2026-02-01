# 인프라 개요

이 워크플로우는 Slack 대화, LLM 호출, 이미지 생성, 상태 저장을 지원하는 프로덕션급 인프라에 의존합니다.

## 현재(프로덕션) 의존성
- Slack API: 메시지 전송, 스레드, 파일 업로드
- LangGraph: 오케스트레이션 및 상태 전이
- Postgres: 체크포인트 저장
- S3: 생성 이미지 및 업로드 파일 저장
- AWS Secrets Manager: API 키/자격 증명
- 외부 AI 제공자:
  - OpenAI (대화 + 이미지)
  - Google (대화 + 이미지)
  - Flux (Replicate)
  - Pixelcut (배경 제거, 업스케일)

## 데모/포트폴리오용 대체안
- 전송 채널: 간단한 웹 UI 또는 REST API
- 저장소:
  - 메모리 체크포인트(LangGraph `MemorySaver`)
  - 필요 시 SQLite
- 이미지 저장:
  - 로컬 파일시스템 + 정적 서빙
- 시크릿:
  - `.env` + `dotenv`
- 로그:
  - 파일 로그(`./logs/app.log`)

## 데모 최소 구성 예시
- FastAPI `/chat`, `/upload`
- 로컬 이미지 저장 경로 `./data/images`
- 세션별 메모리 히스토리
- LLM 1종 + 이미지 모델 1종만 사용
