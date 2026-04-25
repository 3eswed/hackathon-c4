import { FlaskConical, History, Plus } from 'lucide-react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { clsx } from 'clsx';

export default function Layout() {
  const { pathname } = useLocation();

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-slate-800 bg-slate-950/80 backdrop-blur sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5 group">
            <div className="w-7 h-7 rounded-lg bg-brand-600 flex items-center justify-center">
              <FlaskConical className="w-4 h-4 text-white" />
            </div>
            <span className="font-semibold text-slate-100 tracking-tight">
              ProtocolGen
              <span className="text-brand-400 ml-0.5">AI</span>
            </span>
          </Link>

          <nav className="flex items-center gap-1">
            <Link
              to="/history"
              className={clsx(
                'btn-ghost flex items-center gap-1.5',
                pathname === '/history' && 'text-slate-200 bg-slate-800'
              )}
            >
              <History className="w-3.5 h-3.5" />
              History
            </Link>
            <Link to="/" className="btn-primary flex items-center gap-1.5 text-sm py-1.5 px-3">
              <Plus className="w-3.5 h-3.5" />
              New Protocol
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-slate-800 py-4">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 text-xs text-slate-600 text-center">
          Scientific Protocol Generator &mdash; AI-powered experiment planning
        </div>
      </footer>
    </div>
  );
}
