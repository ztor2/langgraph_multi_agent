# Generative AI

## 설치 및 개발 환경 설정

### 1. 의존성 설치
```bash
poetry install --no-root -vvv
```
- pre-commit이 포함 설치

### 2. 코드 포맷팅 및 import 정렬

#### Cursor settings.json 적용 (자동 포맷팅)
- 저장 시 **모든 Python 파일**에 대해 black 포맷터와 isort import 정렬 적용
- **확장 프로그램 설치:**
  - **Black Formatter** (ms-python.black-formatter)
  - **isort** (ms-python.isort)
- Cursor를 껐다가 다시 켜야 설정이 정상 적용됨

#### settings.json 내용:
파일 생성 위치: .vscode/settings.json
```json
{
    "python.defaultInterpreterPath": "./.venv/bin/python", // 가상환경 인터프리터 경로
    "[python]": {
        "editor.defaultFormatter": "ms-python.black-formatter",
        "editor.formatOnSave": true,
        "editor.codeActionsOnSave": {
            "source.organizeImports": "explicit"
        }
    },
    "files.exclude": {
        "**/__pycache__": true,
        "**/*.pyc": true,
        ".venv": true,
        "venv": true
    },
    "black-formatter.args": [
        "--line-length",
        "120"
    ],
    "isort.args": [
        "--profile",
        "black",
        "--line-length",
        "120"
    ],
    "isort.check": true
}
```

#### Pre-commit 사용자 (커밋 시 자동 포맷팅)
```bash
poetry run pre-commit install
poetry run pre-commit run --all-files
```
- poetry run pre-commit install 명령어로 pre-commit ON
- 커밋 시 **모든 Python 파일**에 대해 black/isort가 자동 적용
- poetry run pre-commit run --all-files 명령어는 커밋 없이 전체 파일에 적용할때 사용

### 3. 수동 포맷팅
```bash
poetry run black --line-length 120 .
poetry run isort --profile black --line-length 120 .
```

## 개발 가이드
- 모든 Python 파일은 black/isort로 자동 포맷팅 및 import 정렬
- settings.json에 의해 저장 시 자동 포맷팅/정렬
- pre-commit에 의해 커밋 시 자동 포맷팅/정렬
