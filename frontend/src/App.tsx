import { createContext, useContext, useEffect, useState } from "react";
import { Link, NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api, logout, refresh } from "./api";
import { Admin } from "./pages/Admin";
import { CaseDetail } from "./pages/CaseDetail";
import { Deals } from "./pages/Deals";
import { Feed } from "./pages/Feed";
import { Inquiry } from "./pages/Inquiry";
import { Login } from "./pages/Login";
import { Profile } from "./pages/Profile";
import { Submit } from "./pages/Submit";
import type { Me } from "./types";
import { Avatar } from "./ui";

const MeContext = createContext<Me | null>(null);
export const useMe = (): Me => useContext(MeContext)!;

const ICONS: Record<string, string> = {
  feed: "M5 4h14v16H5zM9 14h6v6H9z",
  submit: "M12 5v14M5 12h14",
  deals: "M4 7h16M4 12h16M4 17h16",
  inquiry: "M5 5h14v10H10l-4 4v-4H5z",
  profile: "M12 12a4 4 0 100-8 4 4 0 000 8zM5 20c0-4 3-6 7-6s7 2 7 6z",
  admin: "M5 20V11M10 20V5M15 20v-7M20 20V8",
};

function NavItem({ to, icon, label }: { to: string; icon: string; label: string }) {
  return (
    <NavLink to={to} end={to === "/"} className={({ isActive }) => `item${isActive ? " active" : ""}`}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" aria-hidden>
        <path d={ICONS[icon]} />
      </svg>
      <span>{label}</span>
    </NavLink>
  );
}

export function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const navigate = useNavigate();

  const loadMe = () =>
    api<Me>("GET", "/me")
      .then(setMe)
      .catch(() => setMe(null));

  useEffect(() => {
    void refresh().then((signedIn) => (signedIn ? loadMe() : setMe(null)));
    const onSignedOut = () => setMe(null);
    window.addEventListener("signed-out", onSignedOut);
    return () => window.removeEventListener("signed-out", onSignedOut);
  }, []);

  if (me === undefined) return <div className="empty">불러오는 중입니다</div>;
  if (me === null) return <Login onSignedIn={loadMe} />;

  const signOut = async () => {
    await logout();
    setMe(null);
    navigate("/");
  };

  return (
    <MeContext.Provider value={me}>
      <div className="app">
        <nav className="nav" aria-label="주 메뉴">
          <Link to="/" className="brand">
            InBody Signal
          </Link>
          <NavItem to="/" icon="feed" label="피드" />
          <NavItem to="/submit" icon="submit" label="기사 넣기" />
          <NavItem to="/deals" icon="deals" label="영업 진행" />
          <NavItem to="/inquiry" icon="inquiry" label="문의하기" />
          <NavItem to="/profile" icon="profile" label="프로필" />
          {me.role === "admin" && <NavItem to="/admin" icon="admin" label="관리자" />}
          <div className="me row">
            <Avatar name={me.name} size={28} />
            <span className="grow">{me.name}</span>
            <span>
              <button className="link quiet" onClick={signOut}>
                로그아웃
              </button>
            </span>
          </div>
        </nav>
        <main className="main">
          <Routes>
            <Route path="/" element={<Feed />} />
            <Route path="/submit" element={<Submit />} />
            <Route path="/deals" element={<Deals />} />
            <Route path="/inquiry" element={<Inquiry />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/users/:userId" element={<Profile />} />
            <Route path="/cases/:caseId" element={<CaseDetail />} />
            <Route path="/admin" element={me.role === "admin" ? <Admin /> : <Navigate to="/" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </MeContext.Provider>
  );
}
