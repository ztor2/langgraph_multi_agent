# Madbot 인프라 다이어그램 (LangGraph 기반 Slack Bot)

아래 다이어그램은 `api/handler/slack/madbot/workflow.py`를 중심으로 관련 코드의 의존성을 조사해 정리한 **인프라/서비스 구성도**입니다.

## 인프라 구성도 (Mermaid)

```mermaid
flowchart LR
    %% Clients
    User[사용자] --> Slack[Slack]

    %% Ingress
    Slack -->|Events / App Mention / IM| APIRouter[FastAPI Router]
    APIRouter -->|Background Task| MadbotHandler[Request Handler]

    %% Core workflow
    MadbotHandler -->|Slack SDK| SlackAPI[Slack API]
    MadbotHandler --> Workflow[LangGraph Workflow]

    %% State / Storage
    Workflow <-->|checkpoint| Postgres[(Postgres<br/>LangGraph Checkpointer)]
    MadbotHandler -->|Dedup / EventLog| Postgres

    %% Secrets
    Secrets[AWS Secrets Manager] -->|keys| Config[API Key, Auth Token]
    Config --> Workflow
    Config --> MadbotHandler

    %% LLM routing
    Workflow --> ChatRouter[Chat Provider Router]
    ChatRouter --> OpenAI[OpenAI API]
    ChatRouter --> Google[Google Gemini API]
    ChatRouter --> Anthropic[Anthropic API]

    %% Image routing
    Workflow --> ImageRouter[Image Provider Router]
    ImageRouter --> Flux[Flux via Replicate API]
    ImageRouter --> OpenAIImage[OpenAI Image API]
    ImageRouter --> GoogleImage[Google Image API]

    %% Pixelcut tools
    Workflow --> Pixelcut[Pixelcut API<br/>remove-bg / upscale]

    %% Object storage
    SlackAPI -->|file download| SlackFile[Slack File URL]
    SlackFile -->|upload to S3| S3[(AWS S3)]

    Workflow -->|generated images| S3
    Flux -->|image output| S3
    OpenAIImage -->|image output| S3
    GoogleImage -->|image output| S3
    Pixelcut -->|intermediate + result| S3

    %% Responses
    Workflow -->|messages / blocks| SlackAPI
    SlackAPI --> Slack
    Slack --> User

    %% Styling
    classDef aws fill:#f4a261,stroke:#c2622d,color:#1f1f1f
    classDef postgres fill:#56cfe1,stroke:#1982c4,color:#0b2530
    classDef llm fill:#f28482,stroke:#b23a48,color:#2b1212
    classDef imageapi fill:#90be6d,stroke:#3d7a5a,color:#102015
    classDef workflow fill:#1f4e79,stroke:#173a5d,color:#ffffff

    class Secrets,S3 aws
    class Postgres postgres
    class OpenAI,Google,Anthropic llm
    class Flux,OpenAIImage,GoogleImage,Pixelcut imageapi
    class Workflow workflow
```

## 다이어그램 해설 (핵심 흐름)
- **Slack 이벤트 수신**: Slack → FastAPI `/slack/madbot` 라우터 → `call_madbot` 비동기 실행
- **LangGraph 오케스트레이션**: `MadbotWorkflow`가 작업 분류 및 노드 전이를 담당
- **상태 저장**: LangGraph Checkpointer가 **Postgres**에 대화/이미지 상태를 저장
- **LLM 호출**: `chat_completion` 라우터가 OpenAI / Google / Anthropic 호출
- **이미지 작업**: `image_generation` 라우터 및 Pixelcut(배경 제거/업스케일) 호출
- **파일/이미지 저장**: Slack 파일을 내려받아 **S3**에 업로드, 생성 이미지도 S3에 저장
- **비밀키 관리**: AWS Secrets Manager에서 Slack/DB/AI API 키를 로드

## 근거 코드
- Slack 라우팅: `api/router/slack/madbot/madbot.py`
- 워크플로우: `api/handler/slack/madbot/workflow.py`
- Slack 파일 → S3: `api/handler/slack/madbot/util.py`, `api/common/util/url.py`
- LangGraph 체크포인터: `api/database/client.py`
- Chat/Image Router: `api/core/provider/chat/router.py`, `api/core/provider/image/router.py`
- Flux/Pixelcut 구현: `api/core/provider/image/flux.py`, `api/core/provider/image/pixelcut.py`
- Secrets Manager: `api/common/config/setting.py`, `api/common/util/aws_secret_manager.py`
