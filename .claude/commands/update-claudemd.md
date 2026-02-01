---
description: 프로젝트 최신 구조를 분석하여 CLAUDE.md 파일을 자동으로 업데이트
allowed-tools: Read, Write, Bash, Glob, Grep
---

CLAUDE.md 파일을 프로젝트의 실제 최신 구조를 반영하여 자동으로 업데이트한다.

## 작업 수행 과정:

1. **프로젝트 구조 스캔**
   - Backend (api/) 디렉터리 구조 분석
   - Frontend (web/src/) 디렉터리 구조 분석
   - 패키지 설정 파일 확인 (package.json, pyproject.toml)

2. **현재 CLAUDE.md 파일 분석**
   - 기존 구조와 실제 구조 비교
   - 새로 추가된 디렉터리/파일 식별
   - 변경/삭제된 구조 파악

3. **의존성 정보 업데이트**
   - Backend: pyproject.toml에서 최신 의존성 버전 추출
   - Frontend: package.json에서 최신 의존성 버전 추출
   - 새로 추가된 라이브러리 반영

4. **디렉터리 구조 자동 생성**
   ```bash
   # Backend 구조 스캔
   find api/ -type d -maxdepth 3 | sort

   # Frontend 구조 스캔
   find web/src/ -type d -maxdepth 3 | sort

   # 핵심 파일 확인
   find . -name "*.py" -o -name "*.tsx" -o -name "*.ts" | grep -E "(main\.py|layout\.tsx|router|handler|provider)" | head -20
   ```

5. **CLAUDE.md 구조 업데이트**
   - 프로젝트 개요 섹션: 최신 기술 스택 반영
   - Backend 구조: 실제 디렉터리 트리로 업데이트
   - Frontend 구조: 실제 디렉터리 트리로 업데이트
   - 의존성 버전 정보 최신화
   - 새로운 기능/모듈에 대한 설명 추가

6. **검증 및 백업**
   - 기존 CLAUDE.md를 CLAUDE.md.backup으로 백업
   - 새로운 내용으로 CLAUDE.md 업데이트
   - 변경사항 요약 출력

## 자동 분석 항목:

### Backend 분석
- **새로운 모듈**: core/provider/, core/image_editor/ 등
- **API 라우터**: router/ 디렉터리의 새로운 엔드포인트
- **핸들러**: handler/ 디렉터리의 비즈니스 로직
- **의존성**: pyproject.toml의 최신 패키지 버전

### Frontend 분석
- **페이지 구조**: app/ 디렉터리의 라우팅 구조
- **컴포넌트**: components/ 디렉터리의 새로운 컴포넌트
- **유틸리티**: lib/ 디렉터리의 헬퍼 함수들
- **타입 정의**: types/ 디렉터리의 TypeScript 인터페이스
- **컨텍스트**: contexts/ 디렉터리의 React 컨텍스트

### 자동 감지 기능
- 아카이브된 페이지 (_archived/) 식별
- 새로 추가된 세션 관리 기능 (components/session/)
- Provider 패턴 구조 (core/provider/)
- 최신 패키지 버전 정보

! mkdir -p .claude/backup
! cp CLAUDE.md .claude/backup/CLAUDE_$(date '+%Y%m%d_%H%M%S').md

현재 프로젝트의 실제 구조를 정확히 스캔하고 분석하여 CLAUDE.md 파일을 최신 상태로 업데이트하라.