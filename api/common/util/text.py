import re


def athena_sanitize_text(text):
    """Replace all unsupported characters (anything other than letters, numbers, and underscores) with '_'"""
    sanitized_text = re.sub(r"[^a-zA-Z0-9_]", "_", text)
    return sanitized_text


def slice_to_size(
    text: str,
    max_chars: int | None = None,
    max_bytes: int | None = None,
    ascending: bool = True,
) -> str:
    """
    Slices the given text to a specified maximum number of characters or bytes.

    Args:
        text (str): The input text to be sliced.
        max_chars (int | None, optional): The maximum number of characters the text should have.
            If None, no character limit is applied. Defaults to None.
        max_bytes (int | None, optional): The maximum number of bytes the text should have.
            If None, no byte limit is applied. Defaults to None.
        ascending (bool, optional): If True, slice from the start of the text. Defaults to True.

    Returns:
        str: The sliced text that fits within the specified size limits.
    """
    if max_chars is not None:
        text = text[:max_chars] if ascending else text[-max_chars:]
    if max_bytes is not None:
        text_bytes = text.encode("utf-8")
        text_bytes = text_bytes[:max_bytes] if ascending else text_bytes[-max_bytes:]
        text = text_bytes.decode("utf-8", errors="ignore")
    return text
