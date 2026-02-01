# CLAUDE.md

Claude Code (claude.ai/code)가 작업 시 참고하는 프로젝트 개발 가이드.

## 프로젝트 개요

- **프로젝트명**: Gen AI Platform
- **런타임**: Python 3.11
- **패키지 관리**: uv (modern Python package manager)
- **웹 프레임워크**: FastAPI
- **아키텍처**: 모듈식 마이크로서비스 아키텍처

## 개발 환경 명령어

### 빠른 명령어 (Makefile 사용)
```bash
# 의존성 설치
make install-dev      # 개발 의존성 포함 전체 설치
make install         # 운영 의존성만 설치

# 코드 포맷팅 및 린트
make check           # format + lint 실행
make format          # Black + isort 포맷팅
make lint            # Pre-commit 훅 실행

# 로컬 개발 서버 실행 (DEV 설정)
make local-dev

# 로컬 서버 운영 설정으로 실행
make local-prod

# 운영 서버 실행
make server

# 테스트 실행
make test            # 채팅 프로바이더 테스트

# Docker
make docker-build    # Docker 이미지 빌드
make docker-run      # Docker 컨테이너 실행

# 기타
make setup-hooks     # Pre-commit 훅 설치
make clean          # 캐시 및 임시 파일 정리
make help           # 전체 명령어 확인
```

### 의존성 관리
```bash
# 전체 의존성 설치 (개발 포함)
uv sync

# 운영용 의존성만 설치
uv sync --no-dev

# 락 파일 업데이트
uv lock

# 새 의존성 추가
uv add package-name

# 개발 의존성 추가
uv add --dev package-name
```

### 코드 포맷팅
모든 Python 파일은 Black 포맷팅(120자) 및 isort import 정렬 준수:
```bash
# 수동 포맷팅
uv run black --line-length 120 .
uv run isort --profile black --line-length 120 .

# Pre-commit 훅 (커밋 시 자동 포맷팅)
uv run pre-commit install
uv run pre-commit run --all-files
```

### 애플리케이션 실행
```bash
# 로컬 개발 서버 (DEV 설정)
ENVIRONMENT=DEV uv run python api/main.py

# 로컬 서버 운영 설정
ENVIRONMENT=PROD uv run python api/main.py

# 운영 서버
uv run uvicorn api.main:create_app --host 0.0.0.0 --port 80 --timeout-keep-alive 65
```

### 테스트
```bash
# 채팅 프로바이더 테스트 실행
uv run python api/test/test_chat_providers.py

# 이미지 프로바이더 테스트 실행
uv run python api/test/test_image_providers.py

# 특정 테스트 실행 (중앙집중식 테스트 러너 없음 - 개별 테스트 파일 사용)
uv run python api/test/<test_file>.py
```

## 프로젝트 구조

```
gen_ai/
├── api/                          # API 레이어 (메인 디렉토리)
│   ├── main.py                  # FastAPI 애플리케이션 엔트리포인트
│   ├── handler/                 # 요청 처리 핸들러
│   │   ├── slack/              # Slack 봇 핸들러
│   │   │   ├── adcopy_generation/   # 광고 카피 생성 핸들러
│   │   │   ├── adcopy_review/       # 광고 카피 리뷰 핸들러
│   │   │   ├── document_processing/ # 문서 처리 핸들러
│   │   │   ├── madbot/              # 매도비/개발도비 핸들러
│   │   │   │   ├── workflow.py     # LangGraph 워크플로우
│   │   │   │   ├── schema.py       # State 및 응답 스키마
│   │   │   │   ├── utils.py        # 유틸리티 함수
│   │   │   │   └── madbot.py       # 메인 핸들러
│   │   │   └── report_comment/      # 리포트 코멘트 핸들러
│   │   └── web/                # 웹 API 핸들러
│   │       ├── adcopy_generation.py # 광고 카피 생성 핸들러
│   │       ├── adcopy_review.py     # 광고 카피 리뷰 핸들러
│   │       ├── image_editor.py      # 이미지 편집 핸들러
│   │       ├── odbc.py              # ODBC 핸들러
│   │       ├── scraper.py           # 웹 스크래핑 핸들러
│   │       ├── video_generator.py   # 비디오 생성 핸들러
│   │       └── schema.py            # 웹 핸들러 공통 스키마
│   ├── router/                 # FastAPI 라우터
│   │   ├── index.py            # 메인 라우터 (헬스체크)
│   │   ├── slack/
│   │   │   └── madbot/
│   │   │       └── madbot.py
│   │   └── web/                # 웹 API 라우터
│   │       ├── adcopy_generation.py
│   │       ├── adcopy_review.py
│   │       ├── auth.py
│   │       ├── get_project_name.py
│   │       ├── image_editor.py
│   │       ├── odbc.py
│   │       ├── scraper.py
│   │       └── video_generator.py
│   ├── test/                   # 테스트 파일
│   ├── core/                   # 핵심 기능
│   │   ├── provider/          # API 프로바이더 라우터
│   │   │   ├── chat/         # 텍스트 생성 API 프로바이더 라우터
│   │   │   │   ├── router.py          # 채팅 프로바이더 라우터
│   │   │   │   ├── anthropic.py       # Claude API
│   │   │   │   ├── google.py          # Gemini API
│   │   │   │   ├── openai.py          # OpenAI API
│   │   │   │   └── schema.py          # 통합 응답 스키마
│   │   │   └── image/        # 이미지 생성 API 프로바이더 라우터
│   │   │       ├── router.py          # 이미지 프로바이더 라우터
│   │   │       ├── flux.py            # Flux 이미지 생성
│   │   │       ├── google.py          # Google Imagen
│   │   │       ├── openai.py          # DALL-E
│   │   │       ├── veo.py             # Google Veo
│   │   │       ├── pixelcut.py        # Pixelcut 이미지 편집
│   │   │       ├── schema.py          # 통합 응답 스키마
│   │   │       └── util.py            # 유틸리티 함수
│   │   ├── adcopy_generation/  # 광고 카피 생성
│   │   │   ├── generator.py
│   │   │   ├── tool.py
│   │   │   ├── example.py
│   │   │   ├── schema.py
│   │   │   └── config.py
│   │   ├── adcopy_review/     # 광고 카피 리뷰
│   │   │   ├── denps/                 # DENPS 심의 리뷰
│   │   │   ├── healthfood/            # 건강기능식품 리뷰
│   │   │   └── samsungfire/           # 삼성화재 리뷰
│   │   ├── report_comment/    # AI 리포트 코멘트
│   │   │   ├── samsungfire/           # 삼성화재 리포트
│   │   │   │   ├── agent/            # LangGraph 에이전트
│   │   │   │   ├── data/             # 데이터 파일
│   │   │   │   └── prompt/           # 프롬프트 템플릿
│   │   │   │       ├── D1_10/
│   │   │   │       ├── D1_15/
│   │   │   │       └── D4/
│   │   │   └── samsunglife/           # 삼성생명 리포트
│   │   │       └── prompt/
│   │   ├── document_processing/ # 문서 처리
│   │   └── prompt/            # 프롬프트 템플릿
│   ├── common/                 # 공통 유틸리티
│   │   ├── config/            # 설정 관리
│   │   │   └── setting.py
│   │   ├── context/           # 요청 컨텍스트
│   │   │   └── request_context.py
│   │   ├── error/             # 예외 처리
│   │   │   └── exception.py
│   │   ├── job/               # 백그라운드 작업
│   │   │   ├── db_checker/
│   │   │   └── webpage_checker/
│   │   ├── schema/            # 공통 스키마
│   │   └── util/              # 유틸리티 함수
│   │       ├── logger.py              # 로깅 유틸리티
│   │       ├── dropbox.py             # Dropbox 파일 관리
│   │       ├── file.py                # 파일 처리 유틸리티
│   │       ├── spreadsheet.py         # Google Sheets 연동
│   │       ├── image.py               # 이미지 처리 유틸리티
│   │       ├── aws_s3_athena.py       # AWS S3 & Athena 유틸리티
│   │       ├── aws_parameter_store.py # AWS Parameter Store
│   │       ├── aws_secret_manager.py  # AWS Secrets Manager
│   │       ├── text.py                # 텍스트 처리 유틸리티
│   │       ├── timezone.py            # 타임존 변환 유틸리티
│   │       ├── upstage_ocr.py         # Upstage OCR API
│   │       ├── hashed_scraper.py      # 해시 기반 웹 스크래퍼
│   │       └── url.py                 # URL 요청 및 처리
│   ├── database/               # 데이터베이스 클라이언트
│   │   ├── client.py
│   │   ├── sql/               # SQL 스크립트
│   │   │   └── create_adcopy_feedback_table.sql  # 광고 카피 피드백 테이블
│   │   └── faiss_index/       # FAISS 벡터 인덱스
│   │       └── healthfood_guide/
│   ├── middleware/             # FastAPI 미들웨어
│   └── _archived/              # 아카이브된 모듈
│       └── core/
│           ├── customer_db/
│           ├── media_generation/      # 레거시 미디어 생성
│           ├── prompt/
│           ├── retriever/
│           └── tool_calling_agent/
├── pyproject.toml             # 프로젝트 설정 및 의존성
├── uv.lock                    # 의존성 락 파일
├── Makefile                   # 개발 명령어
├── CLAUDE.md                  # AI 개발 가이드
└── README.md                  # 프로젝트 문서
```

## 아키텍처 개요

### 애플리케이션 구조
- **FastAPI 애플리케이션**: `api/main.py`
- **모듈식 핵심 서비스**: `api/core/` 모듈의 도메인별 기능
- **공통 인프라**: `api/common/`의 공유 유틸, 설정, 스키마
- **API 레이어**: `api/handler/` 및 `api/router/`의 FastAPI 라우터 및 핸들러

### 주요 아키텍처 패턴

#### 요청 컨텍스트 시스템
애플리케이션은 요청 생명주기 추적 및 로깅용 상관 ID 제공하는 요청 컨텍스트 시스템(`api/common/context/request_context.py`) 사용. 모든 미들웨어 레이어가 이 컨텍스트에 참여.

#### 오류 처리
`api/common/error/exception.py`의 `GenAIError` 기반 커스텀 예외 계층:
- `ClientError` (400): 클라이언트 측 오류
- `ServerError` (500): 서버 측 오류
모든 예외는 자동 오류 로깅 및 스택 트레이스 캡처 포함.

#### 로깅 인프라
포괄적 로깅 시스템(`api/common/util/logger.py`):
- 핵심 함수 데코레이터 (`@log_core("module_name")`)
- 요청 상관관계 추적
- 파일 및 콘솔 로깅
- 미들웨어 기반 API 로깅

#### 설정 관리
`api/common/config/setting.py` 사용한 환경 기반 설정:
- AWS Secrets Manager 통합
- 환경별 설정 (DEV/PROD)
- 다중 데이터베이스 연결 관리

### 핵심 모듈

#### 프로바이더 아키텍처 (`api/core/provider/`)
통합 프로바이더 아키텍처로 채팅 및 이미지 생성 API 관리:

**채팅 프로바이더 (`api/core/provider/chat/`)**
- **라우터**: `chat_completion()` 함수로 OpenAI, Anthropic, Google 라우팅
- **프로바이더 모듈**: 각 제공자별 입력 리뷰, 오류 매핑, 응답 포맷팅
  - `anthropic.py`: Claude API (Claude 3.5 Sonnet, Claude 3 Opus 등)
  - `google.py`: Gemini API (Gemini 2.0 Flash, Gemini 1.5 Pro 등)
  - `openai.py`: OpenAI API (GPT-4o, GPT-4o mini, o1 시리즈 등)
- **스키마**: 모든 제공자용 통합 `ChatResponse` 스키마
- **기능**: 구조화된 출력, 추론, 웹 검색, 이미지 입력, 채팅 기록 지원

**이미지 생성 프로바이더 (`api/core/provider/image/`)**
- **프로바이더 모듈**:
  - `flux.py`: Flux 이미지 생성
  - `google.py`: Google Imagen 3
  - `openai.py`: DALL-E 3
  - `veo.py`: Google Veo 비디오 생성
  - `pixelcut.py`: Pixelcut 이미지 편집 (배경 제거, 업스케일)
- **동적 라우팅**: `router.py`의 설정 기반 프로바이더 선택
- **통합 스키마**: `ImageResponse` 표준 응답 포맷
  - 필드: `image_url`, `image_idx`, `model`, `prompt`, `metadata` (optional)
  - 사용법: `from api.core.provider.image import ImageResponse`
- **확장성**: 새 프로바이더 추가 시 설정만 업데이트
- **유틸리티**: `util.py` - 이미지 처리 헬퍼 함수
- **템플릿**: `templates/` - 이미지 생성 프롬프트 템플릿

#### 광고 카피 생성 및 리뷰 (`api/core/adcopy_generation/`, `api/core/adcopy_review/`)
마케팅 카피 콘텐츠 생성 및 리뷰 시스템:

**광고 카피 생성** (`adcopy_generation/`):
- **핵심 기능**:
  - 멀티 모델 지원: OpenAI (GPT-4o, o1), Anthropic (Claude 3.5 Sonnet), Google (Gemini)
  - 단일 모델 선택 방식 (프론트엔드에서 1개 모델 선택)
  - 배열 기반 JSON 응답 (`{"adcopies": ["카피1", "카피2", ...]}`
  - 글자수 제한 기능 (5-200자, 선택사항)
  - 생성 개수 제어 (1-15개, 기본값: 5개)
  - URL 기반 웹페이지 크롤링 및 컨텍스트 추가
  - 프로젝트별 예제 카피 참조 (Google Sheets 연동)

- **피드백 시스템** (PostgreSQL 기반):
  - `adcopy_feedback` 테이블: Like/Dislike 피드백 저장
  - MD5 해시 기반 중복 방지 및 빠른 검색
  - 피드백 타입: `like` (좋은 카피), `dislike` (나쁜 카피), `neutral` (중립)
  - 생성 컨텍스트 메타데이터 저장 (provider, prompt)
  - 프로젝트별 피드백 조회 및 통계 분석

- **모듈 구조**:
  - `generator.py`: 카피 생성 핵심 로직, 피드백 CRUD 함수
  - `schema.py`: 요청/응답 Pydantic 모델
    - `AdcopyRequest`: 생성 요청 (text_input, url_input, project_name, num_copies, provider, length_limit)
    - `AdcopyGenerationResponse`: LLM 출력 스키마 (adcopies 배열)
    - `AdcopyLikeModel`, `AdcopyDislikeModel`: 피드백 모델
  - `tool.py`: 파인튜닝 모델 카피 생성 도구 (레거시)
  - `example.py`: 광고주별 카피 예제 데이터 (레거시)
  - `config.py`: 응답 포맷 및 설정
  - `util.py`: 유틸리티 함수
  - `templates/`: Jinja2 프롬프트 템플릿

- **API 엔드포인트** (`/matomation/copywriting`):
  - `POST /generate_adcopy`: 광고 카피 생성
  - `POST /update_adcopy_like`: Like 카피 저장
  - `POST /update_adcopy_dislike`: Dislike 카피 저장 (사유 포함)
  - `GET /get_adcopy_feedback`: 프로젝트별 Like/Dislike 카피 조회
  - `DELETE /delete_adcopy`: 카피 피드백 삭제

**광고 카피 리뷰** (`adcopy_review/`):
- `denps/`: DENPS 심의 리뷰 (OCR 기반 PDF 처리)
- `samsungfire/`: 삼성화재 광고 심의 리뷰
- 참고: 건강기능식품 리뷰는 `api/_archived/healthfood/`에 아카이브됨 (FAISS 기반 RAG)

#### 리포트 코멘트 (`api/core/report_comment/`)
클라이언트별 AI 기반 리포트 코멘트 자동 생성 시스템:

- **삼성화재** (`samsungfire/`):
  - `agent/`: LangGraph 기반 ReAct 에이전트
    - `agent_d1.py`: D1 리포트용 에이전트 (D1_10, D1_15)
    - `agent_d4.py`: D4 리포트용 에이전트
    - SQL 쿼리 실행 → 데이터 변환 → LLM 코멘트 생성 → 검토 → 정제
    - 병렬 처리로 다중 보험 상품 동시 분석
  - `generator.py`: 리포트 생성 오케스트레이션
  - `prep.py`: 데이터 전처리 및 검증 (최신 업데이트: 2025-11-03)
  - `prompt/`: 리포트 타입별 프롬프트 템플릿
    - `D1_10/`: D1 10일 리포트 프롬프트
    - `D1_15/`: D1 15일 리포트 프롬프트
    - `D4/`: D4 리포트 프롬프트
  - `data/`: 리포트 생성용 메타데이터
  - `config.py`: 보험 단가, 메트릭 계산 공식 등 설정 (최신 업데이트: 2025-11-03)

- **삼성생명** (`samsunglife/`):
  - `agent.py`: 생명보험 리포트 에이전트
  - `generator.py`: 리포트 생성 로직
  - `prep.py`: 데이터 준비 및 검증
  - `prompt/`: 생명보험 전용 프롬프트 템플릿
    - `generate_comment_sa.txt`: 생명보험 코멘트 생성 프롬프트
    - `sql_tool.txt`: SQL 도구 프롬프트
  - `config.py`: 생명보험 메트릭 설정

#### 문서 처리 (`api/core/document_processing/`)
다양한 형식의 문서에서 텍스트 추출 및 파싱:
- `extractor.py`: PDF, PPTX, XLSX, 이미지 등 멀티 포맷 텍스트 추출
- Upstage OCR API 연동으로 고정밀 텍스트 인식

#### 프롬프트 라이브러리 (`api/core/prompt/`)
재사용 가능한 프롬프트 템플릿 모음:
- `copy.py`: 광고 카피 생성용 프롬프트
- `campaigns.py`: 캠페인 관련 프롬프트
- `image.py`: 이미지 생성/편집 프롬프트
- `media_review.py`: 미디어 리뷰 프롬프트
- `samsungfire_guide.py`: 삼성화재 심의 가이드라인
- `samsung_guide.py`: 일반 삼성 가이드라인
- `everyday.py`: 일상 대화용 프롬프트

#### Slack 봇 핸들러 (`api/handler/slack/`)
Slack 이벤트 기반 비즈니스 로직 처리:
- **madbot/**: 매도비 LangGraph 워크플로우
  - 멀티턴 대화, 이미지 생성/편집, 크리에이티브 업데이트 등
  - 상태 관리 및 체크포인트 기반 대화 이력 추적
  - `templates/`: Jinja2 프롬프트 템플릿
- **adcopy_generation/**: 광고 카피 생성 요청 처리
- **adcopy_review/**: 광고 카피 심의 요청 처리
  - `denps.py`: DENPS 심의 핸들러
  - `samsungfire.py`: 삼성화재 심의 핸들러
  - `samsungsec.py`: 삼성증권 심의 핸들러
- **document_processing/**: 문서 업로드 및 처리
- **report_comment/**: 리포트 코멘트 생성 요청 처리

#### 공통 유틸리티 (`api/common/util/`)
범용 헬퍼 함수 및 외부 서비스 연동:
- **AWS 연동**:
  - `aws_s3_athena.py`: S3 파일 관리 및 Athena 쿼리
  - `aws_parameter_store.py`: Parameter Store 설정 조회
  - `aws_secret_manager.py`: Secrets Manager 비밀 관리
- **파일 처리**:
  - `file.py`: 파일 읽기/쓰기/변환
  - `image.py`: 이미지 리사이징, 포맷 변환, 압축
  - `dropbox.py`: Dropbox API 파일 업로드/다운로드
- **데이터 처리**:
  - `spreadsheet.py`: Google Sheets 읽기/쓰기
  - `text.py`: 텍스트 정규화, 파싱
  - `timezone.py`: 타임존 변환
- **API 연동**:
  - `url.py`: HTTP 요청, 웹페이지 크롤링
  - `upstage_ocr.py`: Upstage OCR API
  - `hashed_scraper.py`: 해시 기반 웹 스크래퍼
- **로깅**: `logger.py` - 구조화된 로깅, 실행 시간 추적, 예외 처리

### 데이터베이스 아키텍처
용도별 다중 데이터베이스 설정:
- **공통 데이터베이스** (메인 애플리케이션 데이터)
  - 이벤트 로그, 사용자 인증 등
- **삼성화재/생명 데이터베이스** (클라이언트별)
  - 리포트 데이터, 광고 성과 지표
- **카피라이팅 데이터베이스** (PostgreSQL)
  - `adcopy_feedback` 테이블: 광고 카피 피드백 시스템
  - `adcopy_preset` 테이블: 카피 생성 프리셋 설정
  - `copywriting_history` 테이블: 카피 생성 이력
  - SQL 스키마:
    - `api/database/sql/create_adcopy_feedback_table.sql`
    - `api/database/sql/create_adcopy_preset_table.sql`

`api/database/client.py`를 통한 자동 연결 풀링으로 데이터베이스 연결 관리.

### 백그라운드 작업
APScheduler 기반 백그라운드 작업 시스템(`api/common/job/`):
- **check_website_status**: 30분마다 웹사이트 상태 모니터링
- **drop_old_tables_samsungfire**: 3일마다 오전 3시 (3일 이상 지난 테이블 삭제)
- **drop_old_tables_samsunglife**: 3일마다 오전 3시
- **delete_old_event_log**: 3일마다 오전 3시 (7일 지난 로그 삭제)

### 미들웨어 스택 (순서대로)
1. **LoggingMiddleware**: 요청 로깅 및 컨텍스트 설정
2. **ErrorLoggingMiddleware**: 예외 처리 및 오류 로깅
3. **APILoggingMiddleware**: API 요청/응답 로깅
4. **CORSMiddleware**: 교차 출처 리소스 공유

## API 엔드포인트

### Slack 봇 API
- `/slack/madbot` - Madbot (매도비/개발도비) 워크플로우

### 웹 API (/matomation)
- `/matomation/athena` - Athena 서비스
- `/matomation/copywriting` - 광고 카피 생성
  - `POST /generate_adcopy` - 광고 카피 생성
  - `POST /update_adcopy_like` - Like 카피 저장
  - `POST /update_adcopy_dislike` - Dislike 카피 저장
  - `GET /get_adcopy_feedback` - 프로젝트별 카피 조회
  - `DELETE /delete_adcopy` - 카피 피드백 삭제
- `/matomation/media-review` - 광고 카피 리뷰
- `/matomation/crawler` - 웹 스크래핑
- `/matomation/image-to-creative` - 이미지 편집
- `/matomation/campaign` - 캠페인 매칭
- `/matomation/video-generator` - 비디오 생성
- `/matomation/auth` - 인증

## 주요 의존성

### AI/ML 프레임워크
- `anthropic` (~0.55.0) - Claude API
- `google-genai` (>=1.23.0) - Google Gemini API
- `google-generativeai` (>=0.8.5) - Google AI
- `openai` (>=2.6.0) - OpenAI API (GPT-4o, o1 등)
- `langchain-openai` (>=0.2.0, <1.0.0) - OpenAI LangChain
- `langchain-experimental` (~0.3.4)
- `langgraph` (~0.2.61) - Agent 워크플로우
- `langgraph-checkpoint-postgres` (>=2.0.23) - LangGraph PostgreSQL 체크포인트
- `langchainhub` (~0.1.21)

### 웹 프레임워크
- `fastapi` (~0.115.11)
- `uvicorn` (~0.32.1)
- `gunicorn` (~21.2.0)
- `python-multipart` (~0.0.12)
- `httptools` (~0.6.4)
- `uvloop` (~0.21.0)
- `watchfiles` (~1.0.3)

### 데이터베이스
- `motor` (~3.6.0) - MongoDB async driver
- `psycopg2-binary` (~2.9.10) - PostgreSQL
- `psycopg[binary]` (>=3.2.9) - PostgreSQL v3
- `sqlmodel` (>=0.0.24) - SQL ORM
- `SQLAlchemy-Utils` (~0.41.2)

### AWS & 클라우드
- `boto3` (~1.35.93) - AWS SDK
- `s3fs` (~2024.12.0) - S3 파일시스템

### 스케줄링 & 백그라운드 작업
- `APScheduler` (~3.11.0)

### 문서 처리
- `pypdf` (~4.3.1) - PDF 처리
- `pymupdf` (>=1.26.3) - MuPDF 바인딩
- `pdf2image` (>=1.17.0) - PDF to 이미지
- `openpyxl` (~3.1.5) - Excel 처리
- `pyxlsb` (~1.0.10) - Excel binary
- `xlrd` (~2.0.1) - Excel 읽기

### 이미지 & 비디오 처리
- `opencv-python-headless` (>=4.11.0.86)
- `replicate` (~1.0.0) - Replicate API
- `matplotlib` (~3.10.0)
- `playwright` (>=1.55.0) - 브라우저 자동화
- `pillow` (>=11.3.0) - 이미지 처리

### Slack
- `slack-sdk` (~3.34.0)

### 검색 & RAG
- `faiss-cpu` (~1.9.0.post1) - 벡터 검색
- `duckduckgo-search` (~4.5.0)
- `tavily-python` (~0.3.9) - 웹 검색
- `wikipedia` (~1.4.0)
- `wolframalpha` (~5.1.3)

### 기타
- `gspread` (~6.1.4) - Google Sheets
- `dropbox` (~11.36.2) - Dropbox API
- `streamlit` (~1.41.1) - 대시보드
- `aiofiles` (>=24.1.0) - 비동기 파일 I/O
- `google-auth` (>=2.40.3) - Google 인증
- `python-jose[cryptography]` (>=3.5.0) - JWT 인증
- `DateTime` (>=5.5) - 날짜/시간 처리
- `tabulate` (~0.9.0) - 테이블 포맷팅
- `typer` (~0.9.4) - CLI 툴
- `pathlib` (~1.0.1) - 경로 처리
- `numexpr` (~2.10.2) - 수치 표현식 평가
- `grpcio-status` (~1.62.3) - gRPC 상태
- `setuptools` (>=80.9.0) - Python 패키지 빌드 도구
- `jinja2` (>=3.1.0, <4.0.0) - 템플릿 엔진

### 개발 도구
- `black` (>=25.1.0) - 코드 포맷터
- `isort` (>=6.0.1) - Import 정렬
- `pre-commit` (~4.1.0) - Git hooks
- `ipykernel` (~6.29.5) - Jupyter 커널

## 개발 가이드라인

### 코드 스타일
- 줄 길이: 120자
- isort import 정렬과 Black 포맷터
- Pre-commit 훅으로 자동 포맷팅 강제

### 테스트
- 개별 테스트 파일 (중앙집중식 테스트 러너 없음)
- `api/test/`에 테스트 파일 위치
- `test_chat_providers.py`의 채팅 프로바이더 테스트
- `test_image_providers.py`의 이미지 프로바이더 테스트

### 환경 설정
- **개발(DEV)**:
  - `ENVIRONMENT=DEV` 설정
  - Slack Bot: 개발도비
  - API Docs: /docs, /redoc 활성화
  - Domain: gen-ai-dev.madup.com

- **운영(PROD)**:
  - `ENVIRONMENT=PROD` 설정
  - Slack Bot: 매도비
  - API Docs: 비활성화
  - Domain: gen-ai.madup.com

- AWS Secrets Manager 키는 `{environment}/{service}/{category}/{type}` 패턴

## 디버깅 가이드

### 로그 확인
```bash
# 애플리케이션 로그
tail -f logs/gen_ai.log

# 오류 로그만 필터링
grep ERROR logs/gen_ai.log

# 특정 요청 ID 추적
grep "request_id=xxx" logs/gen_ai.log
```

### 데이터베이스 연결
```python
# 데이터베이스 클라이언트 확인
from api.database.client import get_database_client

# 특정 데이터베이스 연결
client = get_database_client("common")  # 또는 "samsungfire", "samsunglife", "copywriting"
```

### 프로바이더 테스트
```bash
# 채팅 프로바이더 테스트
uv run python api/test/test_chat_providers.py

# 이미지 프로바이더 테스트
uv run python api/test/test_image_providers.py
```

## 배포

### Docker
```bash
# 이미지 빌드
make docker-build

# 컨테이너 실행
make docker-run
```

### 운영 서버
```bash
# uvicorn으로 직접 실행
make server

# 또는
uv run uvicorn api.main:create_app --host 0.0.0.0 --port 80 --timeout-keep-alive 65
```

## 문서 및 리소스

- **API 문서** (개발 환경): http://gen-ai-dev.madup.com/docs
- **ReDoc** (개발 환경): http://gen-ai-dev.madup.com/redoc
- **운영 도메인**: https://gen-ai.madup.com
- **개발 도메인**: https://gen-ai-dev.madup.com