# Madbot Workflow (LangGraph)

```mermaid
flowchart LR
    Start([Start]) --> prepare_chat[prepare_chat]
    prepare_chat --> classify_task{classify_task}

    classify_task -- "GENERAL_CHAT" --> general_chat[general_chat]
    classify_task -- "GENERAL_SEARCH_CHAT" --> general_search_chat[general_search_chat]
    classify_task -- "IMAGE_TASK" --> classify_image_task{classify_image_task}
    classify_task -- "PDF_CONVERSION" --> pdf_conversion[pdf_conversion]
    classify_task -- "AD_REVIEWER" --> ad_reviewer[ad_reviewer]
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

    ad_reviewer -- "error" --> error_handler
    ad_reviewer -- "continue" --> send_result

    error_handler --> send_result
    send_result --> update_chat_history[update_chat_history]
    update_chat_history --> End([End])

    subgraph S1["Chat Prep + Routing"]
        prepare_chat
        classify_task
        general_chat
        general_search_chat
    end

    subgraph S2["Image Tasks"]
        classify_image_task
        text_to_image
        image_to_image
        multi_image_to_image
        image_remove_background
        image_resize
        image_upscale
    end

    subgraph S3["Doc / Review"]
        pdf_conversion
        ad_reviewer
    end

    subgraph S4["Results + Errors"]
        error_handler
        send_result
        update_chat_history
    end

    classDef chatGroup fill:#e8f4fd,stroke:#1976d2,color:#333;
    classDef imageGroup fill:#fff3e0,stroke:#f57c00,color:#333;
    classDef docGroup fill:#f3e5f5,stroke:#7b1fa2,color:#333;
    classDef errorGroup fill:#ffebee,stroke:#b71c1c,color:#b71c1c;
    classDef resultGroup fill:#e8f5e9,stroke:#1b5e20,color:#1b5e20;
    classDef startEnd fill:#fff,stroke:#999,color:#333;

    class prepare_chat,classify_task,general_chat,general_search_chat chatGroup;
    class classify_image_task,text_to_image,image_to_image,multi_image_to_image,image_remove_background,image_resize,image_upscale imageGroup;
    class pdf_conversion,ad_reviewer docGroup;
    class error_handler errorGroup;
    class send_result,update_chat_history resultGroup;
    class Start,End startEnd;
```
