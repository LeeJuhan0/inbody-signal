from uuid import UUID, uuid7


def new_id() -> UUID:
    """시간순 UUID v7 식별자 생성"""
    return uuid7()
