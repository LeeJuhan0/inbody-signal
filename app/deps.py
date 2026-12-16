from fastapi import Request


def get_trace_id(request: Request) -> str:
    """요청 단위 traceId 조회"""
    return request.state.trace_id
