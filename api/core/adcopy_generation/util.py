"""광고 카피 생성 유틸리티 함수"""


def calculate_length(text: str, length_type: str = "len") -> int:
    """텍스트 길이를 계산합니다.

    Args:
        text: 길이를 계산할 텍스트
        length_type: 길이 계산 방식 ("len" 또는 "lenb")
            - "len": 문자 수 기준 (공백 포함)
            - "lenb": 바이트 수 기준 (엑셀 LENB 함수 호환)

    Returns:
        int: 계산된 길이

    Note:
        LENB 방식은 엑셀의 LENB 함수를 따릅니다 (cp949 인코딩):
        - 한글, 한자: 2바이트
        - 영문, 숫자, 공백, 일반 특수문자: 1바이트
        - cp949로 인코딩 불가능한 문자는 2바이트로 처리
    """
    if length_type == "len":
        return len(text)
    elif length_type == "lenb":
        try:
            # cp949 인코딩으로 바이트 수 계산 (엑셀 LENB 호환)
            return len(text.encode("cp949"))
        except UnicodeEncodeError:
            # cp949로 인코딩 불가능한 문자는 2바이트로 간주
            byte_count = 0
            for char in text:
                try:
                    byte_count += len(char.encode("cp949"))
                except UnicodeEncodeError:
                    byte_count += 2  # 인코딩 실패 시 2바이트로 처리
            return byte_count
    else:
        raise ValueError(f"Unsupported length_type: {length_type}")


def validate_adcopy_length(adcopy: str, limit: int, length_type: str = "len") -> dict:
    """광고 카피의 길이를 검증합니다.

    Args:
        adcopy: 검증할 광고 카피 텍스트
        limit: 길이 제한
        length_type: 길이 계산 방식 ("len" 또는 "lenb")

    Returns:
        dict: 검증 결과
            - valid: bool - 길이 제한 준수 여부
            - current_length: int - 현재 길이
            - limit: int - 제한 길이
            - exceeded_by: int - 초과한 길이 (준수 시 0)
    """
    current_length = calculate_length(adcopy, length_type)
    is_valid = current_length <= limit

    return {
        "valid": is_valid,
        "current_length": current_length,
        "limit": limit,
        "exceeded_by": max(0, current_length - limit),
    }
