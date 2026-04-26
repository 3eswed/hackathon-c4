import { useQuery } from '@tanstack/react-query';
import { clsx } from 'clsx';
import {
  ArrowRight,
  FlaskConical,
  Search as SearchIcon,
  X,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { questionsApi } from '../api/client';
import type { QuestionResponse } from '../types/api';

export default function HistoryPage() {
  const { data: questions, isLoading } = useQuery({
    queryKey: ['questions'],
    queryFn: () => questionsApi.list(0, 50),
  });
  const [filter, setFilter] = useState('');

  const filtered = useMemo(() => {
    if (!questions) return [];
    const q = filter.trim().toLowerCase();
    if (!q) return questions;
    return questions.filter((x) => {
      return (
        x.text.toLowerCase().includes(q) ||
        x.analysis.domain?.toLowerCase().includes(q) ||
        x.analysis.subdomain?.toLowerCase().includes(q) ||
        x.analysis.keywords.some((k) => k.toLowerCase().includes(q))
      );
    });
  }, [questions, filter]);

  if (isLoading) {
    return (
      <div className="max-w-3xl mx-auto space-y-3">
        <div className="h-7 w-56 bg-slate-100 rounded animate-pulse mb-6" />
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="phase-card animate-pulse">
            <div className="flex items-start gap-3">
              <div className="w-8 h-8 rounded-lg bg-slate-100 flex-shrink-0" />
              <div className="flex-1 space-y-2">
                <div className="h-3 bg-slate-100 rounded w-full" />
                <div className="h-3 bg-slate-100 rounded w-4/5" />
                <div className="flex gap-2 mt-3">
                  <div className="h-4 bg-slate-100 rounded w-20" />
                  <div className="h-4 bg-slate-100 rounded w-16" />
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    );
  }

  if (!questions?.length) {
    return (
      <div className="text-center py-16 max-w-md mx-auto">
        <div className="w-14 h-14 mx-auto mb-4 rounded-2xl bg-slate-50 border border-slate-200 flex items-center justify-center">
          <FlaskConical className="w-7 h-7 text-slate-400" />
        </div>
        <h2 className="text-lg font-semibold text-slate-900 mb-1">No hypotheses yet</h2>
        <p className="text-sm text-slate-500 mb-5">
          Start by entering a hypothesis. Your runs will appear here so you can
          review, compare or re-open them later.
        </p>
        <Link to="/" className="btn-primary inline-flex text-sm">
          Start your first experiment
          <ArrowRight className="w-4 h-4 ml-1.5" />
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-3 animate-fade-in">
      <div className="flex items-center justify-between gap-3 mb-2 flex-wrap">
        <h1 className="text-xl font-semibold text-slate-900">
          Hypothesis history
          <span className="text-slate-400 ml-2 text-sm font-normal tabular-nums">
            ({questions.length})
          </span>
        </h1>
        <div className="relative w-full sm:w-72">
          <SearchIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by text, domain, keyword…"
            className="input-field pl-9 pr-9 py-2 text-sm"
          />
          {filter && (
            <button
              onClick={() => setFilter('')}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 p-1"
              aria-label="Clear filter"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="phase-card text-center py-10">
          <p className="text-sm text-slate-500">
            No hypotheses match{' '}
            <span className="text-slate-900 font-mono">"{filter}"</span>.
          </p>
        </div>
      ) : (
        filtered.map((q) => <QuestionCard key={q.id} question={q} />)
      )}
    </div>
  );
}

function QuestionCard({ question }: { question: QuestionResponse }) {
  const statusColor: Record<string, string> = {
    analyzed: 'text-emerald-700',
    analyzing: 'text-amber-600 animate-pulse',
    error: 'text-red-600',
  };

  return (
    <Link
      to={`/workspace/${question.id}`}
      className="phase-card block hover:border-slate-300 hover:shadow-md transition-all group"
    >
      <div className="flex items-start gap-3">
        <div className="w-8 h-8 rounded-lg bg-slate-100 border border-slate-200 flex items-center justify-center flex-shrink-0">
          <FlaskConical className="w-4 h-4 text-slate-700" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm text-slate-700 leading-relaxed group-hover:text-slate-900 transition-colors">
            {question.text}
          </p>
          <div className="flex items-center gap-3 mt-2 flex-wrap">
            {question.analysis.domain && (
              <span className="tag bg-slate-100 text-slate-700 border border-slate-200">
                {question.analysis.domain}
              </span>
            )}
            <span
              className={clsx(
                'text-xs font-medium capitalize',
                statusColor[question.status] ?? 'text-slate-500'
              )}
            >
              {question.status}
            </span>
            <span className="text-xs text-slate-400">
              {new Date(question.created_at).toLocaleDateString()}
            </span>
          </div>
        </div>
        <ArrowRight className="w-4 h-4 text-slate-300 flex-shrink-0 group-hover:text-slate-700 transition-colors mt-1" />
      </div>
    </Link>
  );
}
