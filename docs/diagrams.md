# 다이어그램

## 워크플로우 플로우차트

```mermaid
flowchart LR
    Start([Start]) --> prepare_chat[prepare_chat]
    prepare_chat --> classify_task{classify_task}

    classify_task -- "GENERAL_CHAT" --> general_chat[general_chat]
    classify_task -- "GENERAL_SEARCH_CHAT" --> general_search_chat[general_search_chat]
    classify_task -- "IMAGE_TASK" --> classify_image_task{classify_image_task}
    classify_task -- "PDF_CONVERSION" --> pdf_conversion[pdf_conversion]
    classify_task -- "SAMSUNGFIRE_REVIEWER" --> samsungfire_reviewer[samsungfire_reviewer]
    classify_task -- "UNKNOWN / error" --> error_handler[error_handler]

    classify_image_task -- "error" --> error_handler
    classify_image_task -- "TEXT_TO_IMAGE" --> text_to_image[text_to_image]
    classify_image_task -- "IMAGE_TO_IMAGE" --> image_to_image[image_to_image]
    classify_image_task -- "MULTI_IMAGE_TO_IMAGE" --> multi_image_to_image[multi_image_to_image]
    classify_image_task -- "IMAGE_REMOVE_BACKGROUND" --> image_remove_background[image_remove_background]
    classify_image_task -- "IMAGE_RESIZE" --> image_resize[image_resize]
    classify_image_task -- "IMAGE_UPSCALE" --> image_upscale[image_upscale]

    text_to_image -- "error" --> error_handler
    text_to_image -- "resize" --> image_resize
    text_to_image -- "continue" --> send_result[send_result]

    image_to_image -- "error" --> error_handler
    image_to_image -- "resize" --> image_resize
    image_to_image -- "continue" --> send_result

    multi_image_to_image -- "error" --> error_handler
    multi_image_to_image -- "resize" --> image_resize
    multi_image_to_image -- "continue" --> send_result

    image_remove_background -- "error" --> error_handler
    image_remove_background -- "resize" --> image_resize
    image_remove_background -- "continue" --> send_result

    image_upscale -- "error" --> error_handler
    image_upscale -- "resize" --> image_resize
    image_upscale -- "continue" --> send_result

    image_resize -- "error" --> error_handler
    image_resize -- "continue" --> send_result

    general_chat -- "error" --> error_handler
    general_chat -- "continue" --> send_result

    general_search_chat -- "error" --> error_handler
    general_search_chat -- "continue" --> send_result

    pdf_conversion -- "error" --> error_handler
    pdf_conversion -- "continue" --> send_result

    samsungfire_reviewer -- "error" --> error_handler
    samsungfire_reviewer -- "continue" --> send_result

    error_handler --> send_result
    send_result --> update_chat_history[update_chat_history]
    update_chat_history --> End([End])
```

## 시퀀스 다이어그램 (이미지 작업)

```mermaid
sequenceDiagram
    participant User as 사용자
    participant Slack as Slack
    participant Workflow as Workflow
    participant LLM as LLM
    participant ImageProvider as ImageProvider
    participant S3 as S3

    사용자->>Slack: 메시지 + 이미지 업로드
    Slack->>Workflow: 이벤트 전달
    Workflow->>LLM: 작업 분류
    LLM-->>Workflow: TaskType + ImageTaskType
    Workflow->>ImageProvider: 이미지 생성/수정
    ImageProvider->>S3: 결과 저장
    S3-->>ImageProvider: URL 반환
    ImageProvider-->>Workflow: 결과 URL
    Workflow-->>Slack: 결과 메시지/태그
    Slack-->>사용자: 최종 응답
```
