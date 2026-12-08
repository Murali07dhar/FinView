import { Link } from "react-router-dom";
import { useApi } from "../api";
import { Card, Loading, Page, SampleBadge, Table, useCanEdit } from "../components/ui";
import { title, when } from "../format";

interface Data {
  company_count: number; period_count: number;
  recently_analysed: { id: number; name: string; at: string }[];
  recently_updated: { company_id: number; company: string; fiscal_year: number; basis: string; version_no: number; data_nature: string; by: string; at: string }[];
  companies: { id: number; name: string; sector: string; is_sample: boolean }[];
  activity: { id: number; at: string; user: string; action: string; company_id: number | null; company: string; detail: string }[];
}

export default function Dashboard() {
  const { data, error } = useApi<Data>("/dashboard");
  const canEdit = useCanEdit();
  return (
    <Page title="Dashboard" actions={canEdit && <Link className="button primary" to="/companies/new">Add company</Link>}>
      {!data ? <Loading error={error} /> : <>
        <div className="stats">
          <div className="stat"><span>Companies tracked</span><strong>{data.company_count}</strong></div>
          <div className="stat"><span>Financial-year datasets</span><strong>{data.period_count}</strong></div>
        </div>
        <div className="grid two">
          <Card title="Recently analysed companies">
            {data.recently_analysed.length === 0 ? <p className="muted">Nothing analysed yet.</p> : (
              <Table><tbody>{data.recently_analysed.map((c) => (
                <tr key={c.id}><td><Link to={`/analysis/${c.id}`}>{c.name}</Link></td><td className="n muted">{when(c.at)}</td></tr>
              ))}</tbody></Table>
            )}
          </Card>
          <Card title="Company profiles" extra={<Link to="/companies">View all</Link>}>
            {data.companies.length === 0 ? <p className="muted">No companies yet.</p> : (
              <div className="scroll"><Table><tbody>{data.companies.map((c) => (
                <tr key={c.id}><td><Link to={`/companies/${c.id}`}>{c.name}</Link> {c.is_sample && <SampleBadge />}</td><td className="muted">{c.sector}</td></tr>
              ))}</tbody></Table></div>
            )}
          </Card>
        </div>
        <Card title="Recently updated financial statements">
          {data.recently_updated.length === 0 ? <p className="muted">No statements entered yet.</p> : (
            <Table><thead><tr><th>Company</th><th>Year</th><th>Basis</th><th>Version</th><th>Nature</th><th>By</th><th>When</th></tr></thead>
              <tbody>{data.recently_updated.map((u, i) => (
                <tr key={i}><td><Link to={`/statements/${u.company_id}`}>{u.company}</Link></td><td>FY{u.fiscal_year}</td><td>{title(u.basis)}</td>
                  <td>{u.version_no}</td><td>{title(u.data_nature)}</td><td>{u.by}</td><td>{when(u.at)}</td></tr>
              ))}</tbody></Table>
          )}
        </Card>
        <Card title="Recent analysis activity">
          {data.activity.length === 0 ? <p className="muted">No activity yet.</p> : (
            <Table compact><tbody>{data.activity.map((a) => (
              <tr key={a.id}><td className="muted">{when(a.at)}</td><td>{title(a.action)}</td>
                <td>{a.company_id ? <Link to={`/companies/${a.company_id}`}>{a.company}</Link> : a.company}</td><td>{a.detail}</td><td className="muted">{a.user}</td></tr>
            ))}</tbody></Table>
          )}
        </Card>
      </>}
    </Page>
  );
}
