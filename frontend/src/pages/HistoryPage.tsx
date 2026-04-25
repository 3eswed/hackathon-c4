import { useQuery } from '@tanstack/react-query';
import { clsx } from 'clsx';
import {
  ArrowRight,
  Clock,
  DollarSign,
  FlaskConical,
  Loader2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { questionsApi } from '../api/client';
import type { QuestionResponse } from '../types/api';

export default function HistoryPage() {
  const { data: questions, isLoading } = useQuery({
    queryKey: ['questions'],
    queryFn: () => questionsApi.list(0, 50),
  });

  if (isLoading) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-6 h-6 animate-spin text-brand-400" />
      </div>
    );
  }

  if (!questions?.length) {
    return (
      <div className="text-center py-16">
        <FlaskConical className="w-10 h-10 text-slate-700 mx-auto mb-3" />
        <p className="text-slate-500">No hypotheses yet.</p>
        <Link to="/" className="btn-primary inline-flex mt-4 text-sm">
          Start your first experiment
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-3">
      <h1 className="text-xl font-semibold text-slate-200 mb-6">Hypothesis History</h1>
      {questions.map((q) => (
        <QuestionCard key={q.id} question={q} />
      ))}
    </div>
  );
}

function QuestionCard({ question }: { question: QuestionResponse }) {
  const statusColor: Record<string, string> = {
    analyzed: 'text-emerald-400',
    analyzing: 'text-amber-400 animate-pulse',
    error: 'text-red-400',
  };

  return (
    <Link
      to={`/workspace/${question.id}`}
      className="phase-card block hover:border-slate-700 transition-colors group"
    >
      <div className="flex items-start gap-3">
        <div className="w-8 h-8 rounded-lg bg-brand-600/20 border border-brand-600/30 flex items-center justify-center flex-shrink-0">
          <FlaskConical className="w-4 h-4 text-brand-400" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm text-slate-300 line-clamp-2 leading-relaxed group-hover:text-slate-200 transition-colors">
            {question.text}
          </p>
          <div className="flex items-center gap-3 mt-2 flex-wrap">
            {question.analysis.domain && (
              <span className="tag bg-slate-800 text-slate-400">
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
            <span className="text-xs text-slate-600">
              {new Date(question.created_at).toLocaleDateString()}
            </span>
          </div>
        </div>
        <ArrowRight className="w-4 h-4 text-slate-600 flex-shrink-0 group-hover:text-slate-400 transition-colors mt-1" />
      </div>
    </Link>
  );
}
