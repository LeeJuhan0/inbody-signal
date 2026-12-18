export type Tier = "now" | "watch" | "lowered";
export type Page = { page: number; size: number; totalItems: number; totalPages: number };
export type UserRef = { userId: string; name: string };
export type Me = { userId: string; name: string; role: "member" | "admin"; department: string | null };

export type Chunks = Record<"budgetAmount" | "budgetStage" | "need" | "timeline" | "summary", string | null>;
export type Procurement = {
  status: "alreadyOrdered" | "noticePosted" | "otherNoticeSameOrg" | "notFound";
  firstNoticeDate: string | null;
  noticeTitle: string | null;
  noticeUrl: string | null;
  orgNoticeCount: number;
};
export type Department = {
  name: string | null;
  source: "userInput" | "article" | "pastNotice" | "unknown";
  evidence: string | null;
  phone: string | null;
  sourceUrl: string | null;
};
export type SimilarCase = {
  caseId: string;
  title: string;
  orgName: string;
  publishedAt: string;
  outcome: string;
  noticeDate: string | null;
  leadDays: number | null;
  budgetKrw: number | null;
};
export type SignalCore = {
  id: string;
  title: string;
  publisher: string | null;
  publishedAt: string;
  orgName: string | null;
  facilityType: string | null;
  topicType: string | null;
  tier: Tier;
  tierReason: string;
  loweredReason: string | null;
  expectedOpenDate: string | null;
  expectedOpenText: string | null;
  budgetStage: number | null;
  budgetAmountKrw: number | null;
  daysUntilOpen: number | null;
  organizationId: string | null;
  articleDepartment: { name: string; evidence: string | null } | null;
  articleUrl: string;
  overridden: boolean;
  duplicates: { signalId: string; title: string; publisher: string | null; publishedAt: string }[];
};
export type SignalCard = SignalCore & {
  chunks: Chunks;
  procurement: Procurement;
  department: Department;
  priceRange: { minKrw: number; maxKrw: number; caseCount: number } | null;
  owner: UserRef | null;
  commentCount: number;
};
export type SignalDetail = SignalCore & { evidenceSentence: string | null; keywords: string[] };
export type WatchPoint = { type: string; slot: string | null; message: string };
export type Similar = { similarCases: SimilarCase[]; watchPoints: WatchPoint[] };
export type Feed<T = SignalCard> = { items: T[]; page: Page; counts: Record<Tier, number> };
export type Comment = { commentId: string; author: UserRef; content: string; createdAt: string; mine: boolean };
export type Analysis = {
  signalId: string;
  status: "analyzing" | "done" | "failed";
  signal: SignalDetail | null;
  error: { code: string; message: string } | null;
};

export type DealResult = {
  inbodyWon: boolean;
  orgPurchased: "yes" | "no" | "unknown";
  purchaseRoute: string;
  bidNoticeNo: string | null;
  contractAmountKrw: number | null;
  note: string | null;
  recordedAt: string;
};
export type Deal = {
  dealId: string;
  signal: { signalId: string; title: string; orgName: string | null; articleUrl: string };
  owner: UserRef;
  targetProduct: string | null;
  stage: string;
  meeting: { scheduled: boolean; at: string | null };
  contact: { name: string | null; email: string | null; phone: string | null } | null;
  contactVisible: boolean;
  result: DealResult | null;
  version: number;
  updatedAt: string;
};
export type Profile = {
  user: UserRef;
  stats: { total: number; inProgress: number; won: number };
  items: { signalId: string; dealId: string; title: string; orgName: string | null; facilityType: string | null; stage: string }[];
  page: Page;
};
export type Case = {
  caseId: string;
  title: string;
  publisher: string | null;
  publishedAt: string;
  orgName: string;
  outcome: string;
  articleUrl: string;
  body: string | null;
  highlights: { slot: string; start: number; end: number }[];
  result: { noticeNo: string; noticeTitle: string | null; noticeDate: string | null; budgetKrw: number | null; winnerType: string | null } | null;
  notes: string[];
};

export type Ratio = { value: number | null; count: number; total: number };
export type Period = { from: string; to: string };
export type Overview = {
  period: Period;
  statsUpdatedAt: string | null;
  collectedCount: number;
  tierCounts: Record<Tier, number>;
  claimedCount: number;
  closedCount: number;
  openInquiryCount: number;
  wonCount: number;
  contractAmountKrw: number;
};
export type RepRow = {
  userId: string;
  name: string;
  claimedCount: number;
  openCount: number;
  closedCount: number;
  wonCount: number;
  medianDaysToClaim: number | null;
  medianDaysToClose: number | null;
  medianLeadDays: number | null;
  staleCount: number;
  contractAmountKrw: number;
};
export type Reps = { period: Period; staleDays: number; rows: RepRow[] };
export type RepDeals = {
  user: UserRef;
  items: {
    dealId: string;
    signalTitle: string;
    orgName: string | null;
    publishedAt: string;
    claimedAt: string;
    stageDates: Record<string, string | null>;
    closedAt: string | null;
    noticeDate: string | null;
    leadDays: number | null;
    result: { inbodyWon: boolean; orgPurchased: string; purchaseRoute: string } | null;
    contractAmountKrw: number | null;
  }[];
  page: Page;
};
export type Impact = {
  leadTime: { medianLeadDays: number | null; dealsBeforeNotice: Ratio };
  screening: { loweredCount: number; estimatedMinutesSaved: number; formula: string; assumptions: { minutesPerArticle: number } };
  revenue: { wonCount: number; contractAmountKrw: number; byMonth: { month: string; wonCount: number; contractAmountKrw: number }[] };
};
export type Ingest = {
  windowHours: number;
  succeededCount: number;
  perHalfHour: number;
  avgLatencyMs: number | null;
  failures: { signalId: string; title: string; articleUrl: string; reason: string | null; attemptCount: number; failedAt: string }[];
  recent: { signalId: string; title: string; latencyMs: number | null; finishedAt: string }[];
};

export type Evaluation = {
  sampleSize: number;
  lowSample: boolean;
  ruleFilter: {
    loweredPrecision: Ratio;
    missedPreArticles: { count: number; caseIds: string[] };
    procurementMatch: { positiveFound: Ratio; postOpeningAlreadyOrdered: Ratio };
    restoreCount: number;
  };
  clustering: { autoCount: number; mergeCount: number; splitCount: number };
  similarity: {
    runs: { evaluatedAt: string; nTrain: number; nTest: number; accuracy: number | null; positivePrecision: number | null; positiveRecall: number | null }[];
  };
  dataset: { total: number; byLabel: { positive: number; negative: number; irrelevant: number }; fedBackRows: number };
};
export type RuleErrors = {
  items: { errorType: string; caseId: string; title: string; expected: string; actual: string; reason: string }[];
  page: Page;
};
export type InquiryItem = {
  inquiryId: string;
  type: "bug" | "suggestion" | "other";
  title: string;
  authorName: string;
  createdAt: string;
  status: "open" | "answered";
  version: number;
};
export type InquiryDetail = Omit<InquiryItem, "authorName"> & {
  content: string;
  author: UserRef;
  adminNote: string | null;
  answeredAt: string | null;
  answeredBy: UserRef | null;
};
