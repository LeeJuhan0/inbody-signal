export const TIER: Record<string, string> = { now: "지금 연락", watch: "지켜보기", lowered: "보류" };
export const LOWERED: Record<string, string> = { irrelevant: "무관", alreadyOrdered: "이미 발주됨", postOpening: "사후 기사", held: "담당자 보류" };
export const TOPIC: Record<string, string> = { planning: "계획/조성", opening: "개소 알림", operating: "운영/이용", other: "기타" };
export const FACILITY: Record<string, string> = {
  healingForest: "치유의숲",
  forestHealingCenter: "산림치유원",
  healthLifeCenter: "건강생활지원센터",
  residentHealthCenter: "주민건강센터",
  fitnessCertCenter: "체력인증센터",
  publicHealthCenter: "보건소",
  healthcareCenter: "헬스케어센터",
  welfareCenter: "복지관",
  hospital: "병원",
  university: "대학",
  other: "기타",
};
export const BUDGET_STAGE = ["언급 없음", "계획 단계", "편성/공모 신청", "확보/확정"];
export const PROCUREMENT: Record<string, string> = {
  alreadyOrdered: "이미 발주됨",
  noticePosted: "공고 게시됨",
  otherNoticeSameOrg: "같은 기관의 다른 공고",
  notFound: "입찰공고 미확인",
};
export const DEPARTMENT_SOURCE: Record<string, string> = {
  userInput: "담당자가 적은 부서",
  article: "기사에 나온 부서",
  pastNotice: "과거 공고의 부서",
  unknown: "부서 미확인",
};
export const STAGES = ["assigned", "contacted", "meeting", "quoted", "awaitingOrder", "closed"] as const;
export const STAGE: Record<string, string> = {
  assigned: "담당 지정",
  contacted: "접촉",
  meeting: "미팅",
  quoted: "제안/견적",
  awaitingOrder: "발주 대기",
  closed: "종결",
};
export const OUTCOME: Record<string, string> = {
  ordered: "발주됨",
  postOpening: "사후 기사",
  noNotice: "공고 미확인",
  itemMismatch: "품목 불일치",
  irrelevant: "무관",
};
export const PURCHASE_ROUTE: Record<string, string> = { bid: "입찰", privateContract: "수의계약", mall: "쇼핑몰", none: "구매 없음", unknown: "모름" };
export const ORG_PURCHASED: Record<string, string> = { yes: "구매함", no: "구매 없음", unknown: "모름" };
export const WINNER: Record<string, string> = {
  inbody: "인바디",
  otherBrandConfirmed: "타사",
  otherVendorBrandUnknown: "다른 업체(브랜드 모름)",
  failedBid: "유찰",
};
export const INQUIRY_TYPE: Record<string, string> = { bug: "오류 신고", suggestion: "기능 제안", other: "기타" };
export const INQUIRY_STATUS: Record<string, string> = { open: "미처리", answered: "처리됨" };
export const CHUNK: Record<string, string> = { budgetAmount: "사업비", budgetStage: "예산 단계", need: "수요", timeline: "시기", summary: "요약" };
export const RULE_ERROR: Record<string, string> = {
  missedPreArticle: "놓친 사전 기사",
  wronglyKept: "잘못 남긴 기사",
  procurementMiss: "발주 이력 확인 누락",
};

export function krw(amount: number | null | undefined): string {
  if (amount === null || amount === undefined) return "없음";
  if (amount >= 100_000_000) return `${(amount / 100_000_000).toFixed(amount % 100_000_000 ? 1 : 0)}억 원`;
  if (amount >= 10_000) return `${Math.round(amount / 10_000).toLocaleString("ko-KR")}만 원`;
  return `${amount.toLocaleString("ko-KR")}원`;
}

export function ago(iso: string): string {
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "방금";
  if (minutes < 60) return `${minutes}분 전`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}시간 전`;
  return `${Math.floor(minutes / 1440)}일 전`;
}

export function daysAgo(date: string): string {
  const days = Math.floor((Date.now() - new Date(`${date}T00:00:00+09:00`).getTime()) / 86_400_000);
  return days <= 0 ? "오늘" : `${days}일 전`;
}

export const dateTime = (iso: string): string =>
  new Date(iso).toLocaleString("ko-KR", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });

export const percent = (value: number | null): string => (value === null ? "없음" : `${Math.round(value * 100)}%`);
