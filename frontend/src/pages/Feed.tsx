import { useState } from "react";
import { api, query } from "../api";
import { FACILITY, TIER } from "../labels";
import { ClusterCard } from "../SignalCard";
import { withExtras } from "../assemble";
import type { Feed as FeedData, SignalCore, Tier } from "../types";
import { LoadState, Pager, useLoad } from "../ui";

export function Feed() {
  const [tier, setTier] = useState<Tier>("now");
  const [facilityType, setFacilityType] = useState("");
  const [page, setPage] = useState(1);
  const [mergeSource, setMergeSource] = useState<string | null>(null);
  const { data, error, loading, reload } = useLoad(async (): Promise<FeedData> => {
    const feed = await api<FeedData<SignalCore>>("GET", `/signals${query({ tier, facilityType, page, size: 10 })}`);
    return { ...feed, items: await withExtras(feed.items) };
  }, [tier, facilityType, page]);

  return (
    <>
      <header className="page-head spread">
        <div>
          <h1>피드</h1>
          <p className="sub">수집된 시그널을 지금 움직일 시점인지에 따라 나눠 보여 줍니다</p>
        </div>
        <select
          className="select"
          style={{ width: 200 }}
          value={facilityType}
          aria-label="시설 유형"
          onChange={(event) => {
            setFacilityType(event.target.value);
            setPage(1);
          }}
        >
          <option value="">모든 시설 유형</option>
          {Object.entries(FACILITY).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </header>
      <div className="tabs" role="tablist">
        {(Object.keys(TIER) as Tier[]).map((value) => (
          <button
            key={value}
            role="tab"
            aria-selected={tier === value}
            className={tier === value ? "active" : ""}
            onClick={() => {
              setTier(value);
              setPage(1);
            }}
          >
            {TIER[value]} {data?.counts[value] ?? ""}
          </button>
        ))}
      </div>
      {mergeSource && (
        <p className="box row" role="status">
          묶을 상대 카드에서 "여기에 묶기"를 누르세요. 다른 탭이나 페이지의 카드도 고를 수 있습니다.
          <button className="link" onClick={() => setMergeSource(null)}>
            취소
          </button>
        </p>
      )}
      {data?.items.map((signal) => (
        <ClusterCard key={signal.id} signal={signal} onChanged={reload} mergeSource={mergeSource} onMergeSource={setMergeSource} />
      ))}
      <LoadState error={error} loading={loading && !data} empty={data?.items.length === 0 && "이 단계에 해당하는 기사가 없습니다"} onRetry={reload} />
      {data && <Pager page={data.page.page} totalPages={data.page.totalPages} onChange={setPage} />}
    </>
  );
}
