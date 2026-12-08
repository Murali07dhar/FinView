import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, query, useApi } from "../api";
import { Card, ConfirmDelete, Loading, Page, SampleBadge, Table, useCanEdit, useIsAdmin } from "../components/ui";
import type { ClassificationLists, Company } from "../types";

interface List { companies: Company[]; industries: string[]; sectors: string[] }

export default function Companies() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [industry, setIndustry] = useState("");
  const [sector, setSector] = useState("");
  const [subIndustry, setSubIndustry] = useState("");
  const [listing, setListing] = useState("");
  const lists = useApi<ClassificationLists>("/classification").data;
  const [doomed, setDoomed] = useState<Company>();
  const canEdit = useCanEdit();
  const isAdmin = useIsAdmin();
  const [archived, setArchived] = useState(false);
  const [error2, setError2] = useState("");
  useEffect(() => { const t = setTimeout(() => setTerm(q), 250); return () => clearTimeout(t); }, [q]);
  const { data, error, reload } = useApi<List>(`/companies${query({ q: term, industry, sector, sub_industry: subIndustry, listing_status: listing, archived: archived ? "true" : "" })}`);
  const [options, setOptions] = useState<List>();
  useEffect(() => { if (data) setOptions(data); }, [data]);
  const list = data ?? options;
  return (
    <Page title="Companies" actions={canEdit && <Link className="button primary" to="/companies/new">Add company</Link>}>
      <div className="filters">
        <input type="search" placeholder="Search name, ticker, sub-industry or segment" aria-label="Search companies" value={q} onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Industry" value={industry} onChange={(e) => setIndustry(e.target.value)}>
          <option value="">All industries</option>{options?.industries.map((x) => <option key={x}>{x}</option>)}
        </select>
        <select aria-label="Sector" value={sector} onChange={(e) => setSector(e.target.value)}>
          <option value="">All sectors</option>{options?.sectors.map((x) => <option key={x}>{x}</option>)}
        </select>
        <select aria-label="Sub-industry" value={subIndustry} onChange={(e) => setSubIndustry(e.target.value)}>
          <option value="">All sub-industries</option>{lists && Object.entries(lists.sub_industry_groups).map(([g, items]) => <optgroup key={g} label={g}>{items.map((x) => <option key={x}>{x}</option>)}</optgroup>)}
        </select>
        <select aria-label="Listing status" value={listing} onChange={(e) => setListing(e.target.value)}>
          <option value="">Any listing status</option>{lists && Object.entries(lists.listing_statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {isAdmin && <label className="inline"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Show archived companies</label>}
      </div>
      {!list ? <Loading error={error} /> : (
        <Card>
          {archived && <p className="muted">Archived companies are hidden from everyone else. Their statements, versions, analysis history and audit trail are kept; restoring one makes it visible again.</p>}
          {error2 && <p className="error-text" role="alert">{error2}</p>}
          {list.companies.length === 0 ? <p className="muted">{archived ? "No archived companies." : "No companies match."}</p> : (
            <Table>
              <thead><tr><th>Company</th><th>Industry</th><th>Sector</th><th>Country</th><th>Currency</th><th>Basis</th><th>Years</th><th></th></tr></thead>
              <tbody>{list.companies.map((c) => (
                <tr key={c.id}>
                  <td><Link to={`/companies/${c.id}`}>{c.name}</Link> {c.ticker && <span className="muted">{c.ticker}</span>} {c.is_sample && <SampleBadge />}</td>
                  <td>{c.industry}</td><td>{c.sector}</td><td>{c.country}</td><td>{c.currency}</td><td>{c.reporting_basis}</td>
                  <td>{c.years[c.reporting_basis].length}</td>
                  <td className="n nowrap">{archived
                    ? <button className="link" onClick={() => api(`/companies/${c.id}/restore`, "POST").then(reload, (e: Error) => setError2(e.message))}>Restore</button>
                    : canEdit && <><Link to={`/companies/${c.id}/edit`}>Edit</Link>{isAdmin && <> <button className="link danger-text" onClick={() => setDoomed(c)}>Archive</button></>}</>}</td>
                </tr>
              ))}</tbody>
            </Table>
          )}
        </Card>
      )}
      {doomed && <ConfirmDelete title="Archive company" expected={doomed.name} action="Archive company" onClose={() => setDoomed(undefined)}
        warning="The company is hidden from the application. Nothing is deleted: its statements, versions, market data, analysis history and audit trail are kept, and an administrator can restore it."
        onConfirm={async () => { await api(`/companies/${doomed.id}`, "DELETE", { confirm_name: doomed.name }); setDoomed(undefined); reload(); }} />}
    </Page>
  );
}
