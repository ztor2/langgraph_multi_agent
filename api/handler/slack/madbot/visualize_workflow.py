import os
import re

from slack_sdk import WebClient

from api.handler.slack.madbot.workflow import MadbotWorkflow

client = WebClient(token=os.getenv("SLACK_BOT_TOKEN"))


def visualize():
    """MadbotWorkflow의 Mermaid 다이어그램 생성 (최신 워크플로우 구조 반영)"""
    # MadbotWorkflow 인스턴스 생성 후 다이어그램 생성
    madbot_workflow = MadbotWorkflow(client=client)
    mermaid_diagram = madbot_workflow.get_mermaid_diagram()

    # &nbsp; 문자열 제거하여 Mermaid 렌더링 오류 수정
    mermaid_diagram = mermaid_diagram.replace("&nbsp;", "")

    # 레이블에 .이 포함된 경우 따옴표로 감싸서 오류 수정
    def quote_labels(match):
        return f'{match.group(1)}"{match.group(2)}"{match.group(3)}'

    mermaid_diagram = re.sub(r"(-.\s)(.*\..*)(\s.->)", quote_labels, mermaid_diagram)

    # 노드 모양 및 주요 노드 스타일링 (조건 분기 노드 등)
    mermaid_diagram = mermaid_diagram.replace("classify_task(classify_task)", "classify_task{classify_task}")
    mermaid_diagram = mermaid_diagram.replace(
        "classify_image_task(classify_image_task)", "classify_image_task{classify_image_task}"
    )

    # 보안을 위한 노드 이름 변경
    mermaid_diagram = mermaid_diagram.replace("samsungfire_validator", "copywriting_validator_1")

    # 그룹별 색상 및 스타일 정의 (최신 노드 반영)
    color_classes = """
	classDef chatGroup fill:#e8f4fd,color:#333,stroke:#1976d2
	classDef imageGroup fill:#fff3e0,color:#333,stroke:#f57c00
	classDef docGroup fill:#f3e5f5,color:#333,stroke:#7b1fa2
	classDef errorGroup fill:#ffebee,color:#b71c1c,stroke:#b71c1c
	classDef resultGroup fill:#e8f5e9,color:#1b5e20,stroke:#1b5e20
"""
    # 노드 분류 (최신 워크플로우 반영)
    node_classifications = """
	general_chat:::chatGroup
	general_search_chat:::chatGroup
	classify_task:::chatGroup
	prepare_chat:::chatGroup
	classify_image_task:::imageGroup
	text_to_image:::imageGroup
	image_to_image:::imageGroup
	multi_image_to_image:::imageGroup
	image_remove_background:::imageGroup
	image_resize:::imageGroup
	image_upscale:::imageGroup
	pdf_conversion:::docGroup
	copywriting_validator_1:::docGroup
	copywriting_validator_2:::docGroup
	error_handler:::errorGroup
	send_result:::resultGroup
	update_chat_history:::resultGroup
"""
    # 클래스 추가
    mermaid_diagram = mermaid_diagram.replace(
        "classDef last fill:#bfb6fc",
        f"classDef last fill:#bfb6fc,color:#333,stroke:#333{color_classes}\n{node_classifications}",
    )

    mermaid_diagram = mermaid_diagram.replace("__start__([<p>__start__</p>])", "__start__([Start])")
    mermaid_diagram = mermaid_diagram.replace("__end__([<p>__end__</p>])", "__end__([End])")

    # 시작/종료 노드 스타일
    mermaid_diagram = re.sub(
        r"classDef first[^\n]*", "classDef first fill:#fff,color:#333,stroke:none", mermaid_diagram
    )
    mermaid_diagram = re.sub(r"classDef last[^\n]*", "classDef last fill:#fff,color:#333,stroke:none", mermaid_diagram)

    # 혹시 남아있을 중복 스타일 정의 제거 (99~100라인 등)
    mermaid_diagram = re.sub(r",color:#333,stroke:#333\s*classDef chatGroup", "\nclassDef chatGroup", mermaid_diagram)

    # Mermaid 파일 저장 (madbot_workflow.mermaid)
    current_dir = os.path.dirname(os.path.abspath(__file__))
    output_filename = os.path.join(current_dir, "madbot_workflow.mermaid")
    with open(output_filename, "w", encoding="utf-8") as f:
        f.write(mermaid_diagram)

    print(
        f"\n워크플로우 다이어그램이 '{output_filename}'에 저장되었습니다.\n'madbot_workflow.mermaid' 파일을 열어 내용 전체를 복사한 후, 아래 사이트에 붙여넣어 확인하세요:"
    )
    print("🔗 https://mermaid.live")


if __name__ == "__main__":
    visualize()
