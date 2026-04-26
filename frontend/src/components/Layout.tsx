import { FlaskConical, History, Plus } from 'lucide-react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { clsx } from 'clsx';

export default function Layout() {
  const { pathname } = useLocation();
  const isHome = pathname === '/';

  return (
    <div className="min-h-screen flex flex-col bg-hero-glow">
      <header className="border-b border-slate-800/80 bg-slate-950/70 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5 group" aria-label="Home">
            <div className="w-7 h-7 rounded-lg bg-brand-600 flex items-center justify-center group-hover:bg-brand-500 transition-colors">
              <FlaskConical className="w-4 h-4 text-white" />
            </div>
            <span className="font-semibold text-slate-100 tracking-tight">
              ProtocolGen
              <span className="text-brand-400 ml-0.5">AI</span>
            </span>
          </Link>

          <nav className="flex items-center gap-1" aria-label="Primary">
            <Link
              to="/history"
              className={clsx(
                'btn-ghost flex items-center gap-1.5',
                pathname === '/history' && 'text-slate-200 bg-slate-800'
              )}
            >
              <History className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">History</span>
            </Link>
            <Link
              to="/"
              className={clsx(
                'flex items-center gap-1.5 text-sm py-1.5 px-3 rounded-lg transition-colors',
                isHome
                  ? 'bg-slate-800 text-slate-200'
                  : 'bg-brand-600 hover:bg-brand-700 text-white'
              )}
            >
              <Plus className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">New Protocol</span>
              <span className="sm:hidden">New</span>
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-slate-800/80 py-4 mt-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex items-center justify-between gap-3 text-xs text-slate-600">
          <span>Scientific Protocol Generator</span>
          <span className="hidden sm:inline text-slate-700">
            AI-powered experiment planning
          </span>
        </div>
      </footer>
    </div>
  );
}
