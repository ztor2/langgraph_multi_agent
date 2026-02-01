# Madbot Workflow Prompt Templates

### 1. chat_history_summary.j2
**용도**: 대화 기록 요약 프롬프트
**사용 노드**: `prepare_chat_node`
**파라미터**:
- `previous_history_str`: 이전 대화 기록 문자열
- `current_user_message`: 현재 사용자 요청 메시지

**설명**:
이전 대화와 현재 요청을 분석하여 작업 분류에 필요한 맥락을 요약합니다.

### 2. task_classification.j2
**용도**: 1차 작업 분류 프롬프트
**사용 노드**: `classify_task_node`
**파라미터**:
- `user_message`: 사용자 메시지
- `chat_history_summary`: 대화 기록 요약 (optional)
- `retry_context`: 재시도 컨텍스트 (optional)

**작업 타입**:
- `image_task`: 이미지 관련 작업
- `pdf_conversion`: PDF 변환 작업
- `general_chat`: 일반 대화
- `general_search_chat`: 검색 기반 대화
- `samsungfire_reviewer`: 삼성화재 심의
- `unknown`: 알 수 없는 작업

### 3. image_task_classification.j2
**용도**: 2차 이미지 작업 분류 프롬프트
**사용 노드**: `route_image_task_node`
**파라미터**:
- `user_message`: 사용자 메시지
- `chat_history_summary`: 대화 기록 요약 (optional)
- `image_tag_list_prompt`: 사용 가능한 이미지 태그 리스트

**이미지 작업 타입**:
- `text_to_image`: 텍스트 → 이미지 생성
- `image_to_image`: 이미지 수정/편집
- `multi_image_to_image`: 복수 이미지 참조 생성
- `image_remove_background`: 배경 제거
- `image_resize`: 리사이징
- `image_upscale`: 업스케일링

**추출 정보**:
- 타겟 이미지 태그 (`target_image_tags`)
- 이미지 크기 (`width`, `height`)
- 생성 개수 (`num_samples`)
- 프로바이더 (`provider`: flux/google/openai)
- 업스케일 배율 (`upscale_option`: 2 또는 4)

## 사용 예시

```python
from jinja2 import Environment, FileSystemLoader
from pathlib import Path

# 템플릿 환경 설정
TEMPLATE_DIR = Path(__file__).parent / "templates"
jinja_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    trim_blocks=True,
    lstrip_blocks=True
)

# 템플릿 렌더링
template = jinja_env.get_template("task_classification.j2")
prompt = template.render(
    user_message="고양이 이미지 만들어줘",
    chat_history_summary="User가 이전에 강아지 이미지를 요청했음"
)
```

## 템플릿 수정 가이드

1. **변수 추가**: 템플릿에 새로운 변수를 추가할 때는 `{{ variable_name }}` 형식 사용
2. **조건문**: `{% if condition %}...{% endif %}` 형식으로 조건부 렌더링
3. **포맷팅**: `trim_blocks=True`, `lstrip_blocks=True` 설정으로 자동 공백 제거
4. **테스트**: 템플릿 수정 후 반드시 워크플로우 테스트 필요

## 참고
- Jinja2 공식 문서: https://jinja.palletsprojects.com/
