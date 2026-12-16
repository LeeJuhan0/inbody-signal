from collections import Counter
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth import repository as auth_repository
from app.bids import repository as bids_repository
from app.bids.enums import ProcurementStatus
from app.bids.models import BidNotice
from app.core import clock
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.core.schemas import ListData, PageOut, UserRefOut
from app.organizations import repository as organizations_repository
from app.organizations import utils as organizations_utils
from app.organizations.enums import DepartmentSource
from app.organizations.models import OrganizationDepartment
from app.signals import repository, utils
from app.signals.enums import LoweredReason, Tier
from app.signals.exceptions import OrganizationNotIdentifiedError, SignalNotRestorableError
from app.signals.models import Comment, Signal, SignalMark, TierJudgment
from app.signals.schemas import (
    ChunksOut,
    CommentOut,
    CommentRequest,
    DepartmentOut,
    DepartmentRequest,
    DepartmentUpdateOut,
    FeedData,
    MarksOut,
    PriceRangeOut,
    ProcurementOut,
    RestoreOut,
    SignalCardOut,
    TierCountsOut,
)


def list_feed(session: Session, user_id: UUID, tier: Tier, facility_type: str | None, page: int, size: int) -> FeedData:
    """탭별 건수와 요청한 탭의 카드 한 페이지"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signals = repository.list_analyzed_signals(session, facility_type)
    judged = [(signal, signal.judge_tier(today, now_window_months)) for signal in signals]
    counts = Counter(judgment.tier for _, judgment in judged)
    in_tab = sorted(
        (pair for pair in judged if pair[1].tier == tier),
        key=lambda pair: utils.feed_sort_key(_open_date(pair[0]), pair[0].published_at, pair[0].id),
    )
    on_page = in_tab[(page - 1) * size : page * size]

    signal_ids = [signal.id for signal, _ in on_page]
    comment_counts = repository.count_comments(session, signal_ids)
    marks = {mark.signal_id: mark for mark in repository.list_marks(session, user_id, signal_ids)}
    chunk_texts = {(chunk.signal_id, chunk.slot): chunk.text for chunk in repository.list_chunks(session, signal_ids)}
    analyses = [signal.analysis for signal, _ in on_page if signal.analysis]
    organization_ids = [analysis.organization_id for analysis in analyses if analysis.organization_id]
    departments = organizations_repository.list_departments(session, organization_ids)
    facility_types = [analysis.facility_type for analysis in analyses if analysis.facility_type]
    price_ranges = repository.list_price_ranges(session, facility_types)
    notice_nos = [
        signal.procurement.first_bid_notice_no
        for signal, _ in on_page
        if signal.procurement and signal.procurement.first_bid_notice_no
    ] + [department.source_bid_notice_no for department in departments if department.source_bid_notice_no]
    notices = {notice.bid_notice_no: notice for notice in bids_repository.list_notices(session, notice_nos)}

    items = [
        SignalCardOut(
            id=signal.id,
            title=signal.title,
            publisher=signal.publisher,
            published_at=signal.published_at,
            org_name=signal.analysis.org_name if signal.analysis else None,
            facility_type=signal.analysis.facility_type if signal.analysis else None,
            topic_type=signal.analysis.topic_type if signal.analysis else None,
            tier=judgment.tier,
            tier_reason=judgment.reason,
            lowered_reason=judgment.lowered_reason,
            expected_open_date=_open_date(signal),
            expected_open_text=signal.analysis.expected_open_text if signal.analysis else None,
            budget_stage=signal.analysis.budget_stage if signal.analysis else None,
            budget_amount_krw=signal.analysis.budget_amount_krw if signal.analysis else None,
            days_until_open=_days_until(_open_date(signal), today),
            chunks=_chunks_out(signal.id, chunk_texts),
            procurement=_procurement_out(signal, notices),
            department=_department_out(signal, departments, notices),
            price_range=_price_range_out(signal, price_ranges),
            owner=UserRefOut(user_id=signal.deal.owner_id, name=signal.deal.owner.name) if signal.deal else None,
            comment_count=comment_counts.get(signal.id, 0),
            my_marks=_marks_out(marks.get(signal.id)),
            article_url=signal.article_url,
        )
        for signal, judgment in on_page
    ]
    return FeedData(
        counts=TierCountsOut(now=counts[Tier.NOW], watch=counts[Tier.WATCH], lowered=counts[Tier.LOWERED]),
        items=items,
        page=PageOut(
            page=page, size=size, total_items=len(in_tab), total_pages=utils.total_pages(len(in_tab), size)
        ),
    )



def list_comments(session: Session, user_id: UUID, signal_id: UUID, page: int, size: int) -> ListData[CommentOut]:
    """기사의 댓글 한 페이지"""
    signal = repository.get_signal(session, signal_id)
    comments = repository.list_comments(session, signal.id, (page - 1) * size, size)
    total_items = repository.count_comments(session, [signal.id]).get(signal.id, 0)
    return ListData(
        items=[_comment_out(comment, comment.author.name, user_id) for comment in comments],
        page=PageOut(page=page, size=size, total_items=total_items, total_pages=utils.total_pages(total_items, size)),
    )


def create_comment(session: Session, user_id: UUID, signal_id: UUID, request: CommentRequest) -> CommentOut:
    """로그인 사용자의 댓글 등록"""
    signal = repository.get_signal(session, signal_id)
    author = auth_repository.get_user(session, user_id)
    comment = repository.save_comment(session, signal.id, author.id, request.content)
    return _comment_out(comment, author.name, user_id)


def delete_comment(session: Session, user_id: UUID, comment_id: UUID) -> None:
    """본인 댓글 삭제"""
    comment = repository.get_comment(session, comment_id)
    if comment.author_id != user_id:
        raise ForbiddenError()

    repository.delete_comment(session, comment)
    return None



def restore_signal(session: Session, user_id: UUID, signal_id: UUID) -> RestoreOut:
    """무관으로 내려간 기사를 되돌려 다시 판정"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signal = repository.get_signal_for_update(session, signal_id)
    if signal.judge_tier(today, now_window_months).lowered_reason != LoweredReason.IRRELEVANT:
        raise SignalNotRestorableError()

    repository.save_restore(session, signal, user_id)
    judgment = signal.judge_tier(today, now_window_months)
    return RestoreOut(
        signal_id=signal.id, tier=judgment.tier, tier_reason=judgment.reason, lowered_reason=judgment.lowered_reason
    )



def update_department(
    session: Session, user_id: UUID, signal_id: UUID, request: DepartmentRequest
) -> DepartmentUpdateOut:
    """담당자가 확인한 부서를 기관과 시설 유형에 저장"""
    signal = repository.get_signal_for_update(session, signal_id)
    if signal.analysis is None or signal.analysis.organization_id is None:
        raise OrganizationNotIdentifiedError()

    facility_type = signal.analysis.facility_type or organizations_utils.COMMON_FACILITY_TYPE
    department = organizations_repository.save_user_department(
        session, signal.analysis.organization_id, facility_type, request.name, request.phone, user_id
    )
    return DepartmentUpdateOut(signal_id=signal.id, department=_department_out(signal, [department], {}))


def _comment_out(comment: Comment, author_name: str, user_id: UUID) -> CommentOut:
    """댓글 응답과 내 것 여부"""
    return CommentOut(
        comment_id=comment.id,
        author=UserRefOut(user_id=comment.author_id, name=author_name),
        content=comment.content,
        created_at=comment.created_at,
        mine=comment.author_id == user_id,
    )


def _open_date(signal: Signal) -> date | None:
    """분석이 읽은 예상 개소일"""
    return signal.analysis.expected_open_date if signal.analysis else None


def _days_until(open_date: date | None, today: date) -> int | None:
    """오늘부터 예상 개소일까지 남은 날"""
    return (open_date - today).days if open_date else None


def _chunks_out(signal_id: UUID, chunk_texts: dict[tuple[UUID | None, str], str]) -> ChunksOut:
    """기사 한 건의 칸별 청크 문장"""
    return ChunksOut(
        budget_amount=chunk_texts.get((signal_id, "budget_amount")),
        budget_stage=chunk_texts.get((signal_id, "budget_stage")),
        need=chunk_texts.get((signal_id, "need")),
        timeline=chunk_texts.get((signal_id, "timeline")),
        summary=chunk_texts.get((signal_id, "summary")),
    )


def _procurement_out(signal: Signal, notices: dict[str, BidNotice]) -> ProcurementOut:
    """조달 대조 요약, 없으면 미확인"""
    procurement = signal.procurement
    if procurement is None:
        return ProcurementOut(
            status=ProcurementStatus.NOT_FOUND,
            first_notice_date=None,
            notice_title=None,
            notice_url=None,
            org_notice_count=0,
        )
    notice = notices.get(procurement.first_bid_notice_no or "")
    return ProcurementOut(
        status=procurement.status,
        first_notice_date=procurement.first_notice_date,
        notice_title=notice.title if notice else None,
        notice_url=notice.notice_url if notice else None,
        org_notice_count=procurement.org_notice_count,
    )


def _marks_out(mark: SignalMark | None) -> MarksOut:
    """내 표시, 없으면 둘 다 꺼짐"""
    return MarksOut(liked=mark.liked if mark else False, saved=mark.saved if mark else False)


def _department_out(
    signal: Signal, departments: list[OrganizationDepartment], notices: dict[str, BidNotice]
) -> DepartmentOut:
    """담당자 입력, 기사 문장, 과거 공고 순 부서"""
    analysis = signal.analysis
    organization_id = analysis.organization_id if analysis else None
    facility_type = analysis.facility_type if analysis else None
    typed = organizations_utils.pick_department(departments, organization_id, facility_type, DepartmentSource.USER_INPUT)
    if typed is not None:
        return DepartmentOut(
            name=typed.dept_name, source="userInput", evidence=None, phone=typed.dept_phone, source_url=None
        )
    if analysis is not None and analysis.dept_name:
        return DepartmentOut(
            name=analysis.dept_name, source="article", evidence=analysis.dept_evidence, phone=None, source_url=None
        )
    past = organizations_utils.pick_department(departments, organization_id, facility_type, DepartmentSource.PAST_NOTICE)
    if past is not None:
        notice = notices.get(past.source_bid_notice_no or "")
        return DepartmentOut(
            name=past.dept_name,
            source="pastNotice",
            evidence=notice.title if notice else None,
            phone=past.dept_phone,
            source_url=notice.notice_url if notice else None,
        )
    return DepartmentOut(name=None, source="unknown", evidence=None, phone=None, source_url=None)


def _price_range_out(signal: Signal, price_ranges: dict[str, tuple[int, int, int]]) -> PriceRangeOut | None:
    """기사의 시설 유형에 해당하는 금액 범위"""
    facility_type = signal.analysis.facility_type if signal.analysis else None
    if facility_type not in price_ranges:
        return None
    low, high, count = price_ranges[facility_type]
    return PriceRangeOut(min_krw=low, max_krw=high, case_count=count)
