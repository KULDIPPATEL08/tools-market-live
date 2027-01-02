import { useQuery } from '@tanstack/react-query';
import { NavLink } from 'react-router-dom';
import { api } from '../services/api';

const poll = { refetchInterval: 30000, refetchIntervalInBackground: false, retry: 1 };
const panel = "rounded-2xl border border-white/10 bg-zinc-900/80 p-5";
export function OverviewDashboard() {
  const metrics = useQuery({ ...poll, queryKey: ['metrics'], queryFn: () => api.getOverviewMetrics() });
  const records = useQuery({ ...poll, queryKey: ['recent-records'], queryFn: () => api.getRecords({ limit: 8, sort_by: 'recent' }) });
  const sources = useQuery({ ...poll, queryKey: ['sources-summary'], queryFn: () => api.getSources() });
  const gaps = useQuery({ ...poll, queryKey: ['gaps-summary'], queryFn: () => api.getGaps() });
  const projects = useQuery({ ...poll, queryKey: ['research-projects-overview'], queryFn: () => api.getProjects() });
  const feeds = [metrics, records, sources, gaps, projects];
  const busy = feeds.some(q => q.isFetching);
  const failed = ['metrics', 'records', 'sources', 'gaps', 'projects'].filter((_, i) => feeds[i]?.isError);
  const updated = Math.min(...feeds.map(q => q.dataUpdatedAt));
  return <div className="space-y-5 text-zinc-100">
    <div className="rounded-3xl bg-gradient-to-br from-emerald-950 to-zinc-900 border border-emerald-200/20 p-6 sm:p-9">
      <p className="text-xs tracking-widest uppercase text-emerald-200">Scoutboard Intelligence</p>
      <h1 className="font-serif text-4xl sm:text-5xl my-4 tracking-tight">Research overview</h1>
      <div className="flex flex-wrap items-center gap-4">
        <button className="rounded-full px-5 py-2 bg-emerald-100 text-emerald-950 disabled:opacity-60" disabled={busy}
          onClick={() => feeds.forEach(q => void q.refetch())}>{busy ? 'Refreshing…' : 'Refresh now'}</button>
        <span className="text-sm text-zinc-300">Checks every 30 seconds while open {updated > 0 && ' · Oldest result ' + new Date(updated).toLocaleTimeString()}</span>
      </div>
      {failed.length > 0 && <p role="alert" className="mt-3 text-amber-200">Could not refresh {failed.join(', ')}. Previously loaded values may be stale.</p>}
      {feeds.some(q => q.fetchStatus === 'paused') && <p role="status">Offline. Updates paused.</p>}
    </div>
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      {([['Indexed records', metrics.data?.total_records, '/discover'], ['Active sources', metrics.data?.active_sources, '/sources'],
        ['Research gaps', gaps.data?.length, '/gaps'], ['Projects', projects.data?.length, '/research']] as const).map(([label,value,path]) =>
        <NavLink key={path} to={path} className={panel+' hover:border-emerald-300'}>
          <span className="text-sm text-zinc-300">{label} ↗</span><strong className="block text-3xl mt-2 tabular-nums">{value?.toLocaleString() ?? '—'}</strong>
        </NavLink>)}
    </div>
    <div className="grid lg:grid-cols-3 gap-5">
      <section className={panel+' lg:col-span-2 min-w-0'}>
        <h2 className="text-xl mb-4">Latest records</h2>
        {records.data?.length === 0 && <NavLink to="/collection">No records yet. View collection jobs →</NavLink>}
        {records.data?.map(r => <article key={r.id} className="border-t border-white/10 py-4 break-words">
          <div className="text-xs text-emerald-200">{r.category} · {new Date(r.collected_at).toLocaleString()}</div>
          <h3 className="font-medium text-lg my-1">{/^https?:\/\//i.test(r.original_url || '') ?
            <a href={r.original_url} target="_blank" rel="noopener noreferrer" className="hover:underline">{r.title} ↗</a> : r.title}</h3>
          <p className="text-sm text-zinc-400 line-clamp-2">{r.description}</p>
        </article>)}
      </section>
      <div className="space-y-5 min-w-0">
        <section className={panel}><h2 className="text-xl">Sources</h2>
          {sources.data?.length === 0 && <p>No sources configured.</p>}
          {sources.data?.slice(0,6).map(s => <div className="my-4 break-words" key={s.id}>{s.name}
            <p className="text-sm text-zinc-400">{s.type} · {s.records_count ?? '—'} records</p></div>)}
          <NavLink className="text-emerald-200" to="/sources">Manage sources →</NavLink>
        </section>
        <section className={panel}><h2 className="text-xl">Research gaps</h2>
          {gaps.data?.length === 0 && <p>No gaps recorded.</p>}
          {gaps.data?.slice(0,4).map(g => <p className="my-4 break-words" key={g.id}>{g.title}</p>)}
          <NavLink className="text-emerald-200" to="/gaps">Review gaps →</NavLink>
        </section>
      </div>
    </div>
  </div>;
}
