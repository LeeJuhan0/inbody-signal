import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMe } from "../App";
import { api, query } from "../api";
import { FACILITY, STAGE } from "../labels";
import type { Profile as ProfileData } from "../types";
import { Avatar, Dot, LoadState, Pager, useLoad } from "../ui";

export function Profile() {
  const me = useMe();
  const userId = useParams().userId ?? me.userId;
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(() => api<ProfileData>("GET", `/users/${userId}${query({ page, size: 12 })}`), [userId, page]);

  return (
    <>
      {data && (
        <>
          <header className="profile-head">
            <Avatar name={data.user.name} size={128} />
            <div className="stack">
              <h2 style={{ fontSize: 22 }}>{data.user.name}</h2>
              <div className="row" style={{ gap: 28 }}>
                <span>
                  <strong>{data.stats.total}</strong> 담당 건
                </span>
                <span>
                  <strong>{data.stats.inProgress}</strong> 진행 중
                </span>
                <span>
                  <strong>{data.stats.won}</strong> 성사
                </span>
              </div>
              {userId === me.userId && me.department && <p className="sub">{me.department}</p>}
            </div>
          </header>
          <div className="tabs">
            <button className="active">담당 기사</button>
          </div>
          <div className="grid3">
            {data.items.map((item) => (
              <div className="tile" key={item.dealId}>
                <Dot tone={item.stage === "closed" ? "lowered" : "now"}>{STAGE[item.stage] ?? item.stage}</Dot>
                <strong>{item.title}</strong>
                <span className="caption" style={{ textAlign: "center" }}>
                  {item.orgName ?? "기관 미확인"} {item.facilityType ? (FACILITY[item.facilityType] ?? "") : ""}
                </span>
              </div>
            ))}
          </div>
          <Pager page={data.page.page} totalPages={data.page.totalPages} onChange={setPage} />
        </>
      )}
      <LoadState error={error} loading={loading && !data} empty={data?.items.length === 0 && "아직 담당한 기사가 없습니다"} onRetry={reload} />
    </>
  );
}
