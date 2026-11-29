import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, query, useApi } from "../api";
import { Card, ConfirmDelete, Loading, Page, SampleBadge, Table, useCanEdit } from "../components/ui";
import type { Company } from "../types";

interface List { companies: Company[]; industries: string[]; sectors: string[] }

export default function Companies() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [industry, setIndustry] = useState("");
  const [sector, setSector] = useState("");
  const [doomed, setDoomed] = useState<Company>();
  const canEdit = useCanEdit();
  useEffect(() => { const t = setTimeout(() => setTerm(q), 250); return () => clearTimeout(t); }, [q]);
  const { data, error, reload } = useApi<List>(`/companies${query({ q: term, industry, sector })}`);
  const [options, setOptions] = useState<List>();
  useEffect(() => { if (data) setOptions(data); }, [data]);
  const list = data ?? options;
  return (
    <Page title="Companies" actions={canEdit && <Link className="button primary" to="/companies/new">Add company</Link>}>
      <div className="filters">
        <input type="search" placeholder="Search name or ticker" aria-label="Search companies" value={q} onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Industry" value={industry} onChange={(e) => setIndustry(e.target.value)}>
          <option value="">All industries</option>{options?.industries.map((x) => <option key={x}>{x}</option>)}
        </select>
        <select aria-label="Sector" value={sector} onChange={(e) => setSector(e.target.value)}>
          <option value="">All sectors</option>{options?.sectors.map((x) => <option key={x}>{x}</option>)}
        </select>
      </div>
      {!list ? <Loading error={error} /> : (
        <Card>
          {list.companies.length === 0 ? <p className="muted">No companies match.</p> : (
            <Table>
              <thead><tr><th>Company</th><th>Industry</th><th>Sector</th><th>Country</th><th>Currency</th><th>Basis</th><th>Years</th><th></th></tr></thead>
              <tbody>{list.companies.map((c) => (
                <tr key={c.id}>
                  <td><Link to={`/companies/${c.id}`}>{c.name}</Link> {c.ticker && <span className="muted">{c.ticker}</span>} {c.is_sample && <SampleBadge />}</td>
                  <td>{c.industry}</td><td>{c.sector}</td><td>{c.country}</td><td>{c.currency}</td><td>{c.reporting_basis}</td>
                  <td>{c.years[c.reporting_basis].length}</td>
                  <td className="n nowrap">{canEdit && <><Link to={`/companies/${c.id}/edit`}>Edit</Link> <button className="link danger-text" onClick={() => setDoomed(c)}>Delete</button></>}</td>
                </tr>
              ))}</tbody>
            </Table>
          )}
        </Card>
      )}
      {doomed && <ConfirmDelete title="Delete company" expected={doomed.name} onClose={() => setDoomed(undefined)}
        warning="This permanently removes the company with all its statements, versions, market data and analysis history."
        onConfirm={async () => { await api(`/companies/${doomed.id}`, "DELETE", { confirm_name: doomed.name }); setDoomed(undefined); reload(); }} />}
    </Page>
  );
}
