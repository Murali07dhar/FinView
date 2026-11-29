import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import { AppContext, CompanyPicker, Loading, Page } from "./components/ui";
import Analysis from "./pages/Analysis";
import Companies from "./pages/Companies";
import CompanyForm from "./pages/CompanyForm";
import CompanyOverview from "./pages/CompanyOverview";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Report from "./pages/Report";
import Settings from "./pages/Settings";
import Statements from "./pages/Statements";
import type { Meta, User } from "./types";

const NAV: [string, string][] = [["/", "Dashboard"], ["/companies", "Companies"], ["/companies/new", "Add Company"],
  ["/statements", "Financial Statements"], ["/analysis", "Financial Analysis"], ["/reports", "Reports"], ["/settings", "Settings"]];

export default function App() {
  const [user, setUser] = useState<User | null>();
  const [meta, setMeta] = useState<Meta>();
  const [error, setError] = useState("");
  const { pathname } = useLocation();

  useEffect(() => {
    api<User>("/auth/me").then(setUser, () => setUser(null));
    const out = () => setUser(null);
    window.addEventListener("signed-out", out);
    return () => window.removeEventListener("signed-out", out);
  }, []);
  useEffect(() => { if (user) api<Meta>("/meta").then(setMeta, (e: Error) => setError(e.message)); }, [user]);
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);

  if (user === undefined) return <Loading />;
  if (user === null) return <Login onSignedIn={setUser} />;
  if (!meta) return <Loading error={error} />;

  const active = (to: string) =>
    to === "/" ? pathname === "/" : to === "/companies/new" ? pathname === to
      : pathname.startsWith(to) && pathname !== "/companies/new";

  return (
    <AppContext.Provider value={{ user, meta }}>
      <div className="shell">
        <aside className="sidebar no-print">
          <div className="brand">FinLens<small>Financial analysis</small></div>
          <nav>
            {NAV.filter(([to]) => !(to === "/companies/new" && user.role === "viewer")).map(([to, label]) => (
              <NavLink key={to} to={to} className={() => (active(to) ? "on" : "")}>{label}</NavLink>
            ))}
          </nav>
          <div className="who">
            <span>{user.name}<small>{user.role}</small></span>
            <button onClick={() => api("/auth/logout", "POST").finally(() => setUser(null))}>Sign out</button>
          </div>
        </aside>
        <main>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/companies" element={<Companies />} />
            <Route path="/companies/new" element={<CompanyForm />} />
            <Route path="/companies/:id" element={<CompanyOverview />} />
            <Route path="/companies/:id/edit" element={<CompanyForm />} />
            <Route path="/statements" element={<CompanyPicker section="statements" title="Financial Statements" />} />
            <Route path="/statements/:id" element={<Statements />} />
            <Route path="/analysis" element={<CompanyPicker section="analysis" title="Financial Analysis" />} />
            <Route path="/analysis/:id" element={<Analysis />} />
            <Route path="/reports" element={<CompanyPicker section="reports" title="Reports" />} />
            <Route path="/reports/:id" element={<Report />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Page title="Page not found"><p>This page does not exist.</p></Page>} />
          </Routes>
        </main>
      </div>
    </AppContext.Provider>
  );
}
