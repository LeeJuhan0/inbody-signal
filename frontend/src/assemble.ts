import { api } from "./api";
import type { Chunks, Procurement, SignalCard, SignalCore, UserRef, WatchPoint } from "./types";

type Items<T> = { items: T[] };
type DepartmentRef = { name: string; phone: string | null; noticeNo: string | null };
type Departments = { organizationId: string; facilityType: string; userInput: DepartmentRef | null; pastNotice: DepartmentRef | null };
type Notice = { noticeNo: string; title: string; noticeUrl: string | null };

const EMPTY_CHUNKS: Chunks = { budgetAmount: null, budgetStage: null, need: null, timeline: null, summary: null };
const NOT_FOUND: Procurement = { status: "notFound", firstNoticeDate: null, noticeTitle: null, noticeUrl: null, orgNoticeCount: 0 };

const list = async <T>(path: string, key: string, values: (string | null)[]): Promise<T[]> => {
  const search = new URLSearchParams();
  for (const value of new Set(values)) if (value !== null) search.append(key, value);
  return search.size === 0 ? [] : (await api<Items<T>>("GET", `${path}?${search}`)).items;
};

const departmentKey = (signal: SignalCore) => (signal.organizationId ? `${signal.organizationId}:${signal.facilityType ?? ""}` : null);

/** 피드가 준 기사에 댓글, 사례, 영업, 조달, 기관 도메인의 값을 붙여 카드로 만든다. 부서는 담당자 입력, 기사 문장, 과거 공고 순이다. */
export async function withExtras(signals: SignalCore[]): Promise<SignalCard[]> {
  const ids = signals.map((signal) => signal.id);
  const [counts, chunks, ranges, owners, procurements, departments] = await Promise.all([
    list<{ signalId: string; count: number }>("/comments/counts", "signalIds", ids),
    list<{ signalId: string; chunks: Chunks }>("/cases/chunks", "signalIds", ids),
    list<{ facilityType: string; minKrw: number; maxKrw: number; caseCount: number }>(
      "/cases/price-ranges",
      "facilityTypes",
      signals.map((signal) => signal.facilityType),
    ),
    list<{ signalId: string; owner: UserRef }>("/deals/owners", "signalIds", ids),
    list<Procurement & { signalId: string }>("/bids/procurements", "signalIds", ids),
    list<Departments>("/organizations/departments", "keys", signals.map(departmentKey)),
  ]);
  const departmentOf = (signal: SignalCore) => departments.find((item) => `${item.organizationId}:${item.facilityType}` === departmentKey(signal));
  const fromNotice = (signal: SignalCore) => {
    const found = departmentOf(signal);
    return found?.userInput || signal.articleDepartment ? null : (found?.pastNotice ?? null);
  };
  const notices = await list<Notice>(
    "/bids/notices",
    "noticeNos",
    signals.map((signal) => fromNotice(signal)?.noticeNo ?? null),
  );

  return signals.map((signal) => {
    const typed = departmentOf(signal)?.userInput;
    const past = fromNotice(signal);
    const notice = notices.find((item) => item.noticeNo === past?.noticeNo);
    return {
      ...signal,
      commentCount: counts.find((item) => item.signalId === signal.id)?.count ?? 0,
      chunks: chunks.find((item) => item.signalId === signal.id)?.chunks ?? EMPTY_CHUNKS,
      priceRange: ranges.find((item) => item.facilityType === signal.facilityType) ?? null,
      owner: owners.find((item) => item.signalId === signal.id)?.owner ?? null,
      procurement: procurements.find((item) => item.signalId === signal.id) ?? NOT_FOUND,
      department: typed
        ? { name: typed.name, source: "userInput", evidence: null, phone: typed.phone, sourceUrl: null }
        : signal.articleDepartment
          ? { name: signal.articleDepartment.name, source: "article", evidence: signal.articleDepartment.evidence, phone: null, sourceUrl: null }
          : past
            ? { name: past.name, source: "pastNotice", evidence: notice?.title ?? null, phone: past.phone, sourceUrl: notice?.noticeUrl ?? null }
            : { name: null, source: "unknown", evidence: null, phone: null, sourceUrl: null },
    };
  });
}

/** 유심히 볼 부분. 빈 칸과 음성 이웃은 사례 도메인이, 무관 판정은 피드의 판정이 알린다. */
export const watchPointsOf = (signal: SignalCore, points: WatchPoint[]): WatchPoint[] =>
  signal.loweredReason === "irrelevant" ? [...points, { type: "irrelevant", slot: null, message: "주제 유형이 기타입니다." }] : points;
