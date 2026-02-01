# 라우팅 로직 상세

이 워크플로우는 LangGraph 기반 상태 머신으로 구성되어 있으며, `MadbotState`를 중심으로 흐름이 이어집니다.
핵심 구조는 다음과 같습니다: 입력 준비 -> 작업 분류 -> 전문 경로 실행 -> 결과 전송 -> 히스토리 업데이트.

## 진입 및 준비
- 진입 노드: `prepare_chat`
- `chat_history_buffer` 초기화
- 사용자 입력 검증
- Slack 멘션 제거
- `chat_history`에 사용자 메시지 추가
- 이전 대화 요약(LLM) 생성

## 1차 작업 분류
노드: `classify_task`
- LLM이 사용자 요청을 `TaskType`으로 분류
- 라우팅:
  - `GENERAL_CHAT` -> `general_chat`
  - `GENERAL_SEARCH_CHAT` -> `general_search_chat`
  - `IMAGE_TASK` -> `classify_image_task`
  - `PDF_CONVERSION` -> `pdf_conversion`
  - `SAMSUNGFIRE_REVIEWER` -> `samsungfire_reviewer`
  - `UNKNOWN` 또는 오류 -> `error_handler`

## 2차 이미지 작업 분류
노드: `classify_image_task`
- 이미지 작업 타입과 파라미터 추출
- 업로드 이미지 또는 태그로 대상 이미지 결정
- 제약 적용 (최대 3장, 이미지 필요 여부)
- 라우팅:
  - `TEXT_TO_IMAGE` -> `text_to_image`
  - `IMAGE_TO_IMAGE` -> `image_to_image`
  - `MULTI_IMAGE_TO_IMAGE` -> `multi_image_to_image`
  - `IMAGE_REMOVE_BACKGROUND` -> `image_remove_background`
  - `IMAGE_RESIZE` -> `image_resize`
  - `IMAGE_UPSCALE` -> `image_upscale`
  - 오류 -> `error_handler`

## 이미지 작업 실행
노드:
- `text_to_image`: 텍스트 -> 이미지 생성
- `image_to_image`: 이미지 수정 (투명 PNG 대응 포함)
- `multi_image_to_image`: 2장 이미지 합성(Flux)
- `image_remove_background`: 배경 제거(Pixelcut)
- `image_resize`: 리사이즈(Flux)
- `image_upscale`: 업스케일(Pixelcut)

후속 라우팅:
- 오류 -> `error_handler`
- 리사이즈 필요 -> `image_resize`
- 그 외 -> `send_result`

## 일반 대화 경로
- `general_chat`: Slack 포맷 지시문 포함 응답
- `general_search_chat`: 웹 검색 기반 응답

후속 라우팅:
- 오류 -> `error_handler`
- 그 외 -> `send_result`

## 문서/리뷰 경로
- `pdf_conversion`: PDF 변환 버튼 플로우
- `samsungfire_reviewer`: 심의/리뷰 플로우

후속 라우팅:
- 오류 -> `error_handler`
- 그 외 -> `send_result`

## 결과 전송
노드: `send_result`
- 아래 중 하나 전송:
  - 오류 메시지
  - 이미지 결과(태그 포함)
  - 텍스트 응답(+블록)
- `chat_history_buffer`로 어시스턴트 응답 누적

## 히스토리 저장
노드: `update_chat_history`
- 버퍼의 어시스턴트 메시지를 `chat_history`에 반영
- 워크플로우 종료(`END`)

## 오류 처리
노드: `error_handler`
- 오류 상태 기록
- 로그 출력
- `send_result`로 전송

## 체크포인트
- LangGraph 체크포인터(Postgres)가 `thread_id` 기준 히스토리 복원
