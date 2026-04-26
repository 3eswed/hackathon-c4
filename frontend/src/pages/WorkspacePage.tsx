/**
 * WorkspacePage — orchestrates Phases 1 → 2 → 3 in a single view.
 * Poll question status until analyzed, then allow search + protocol generation.
 */
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FlaskConical,
  Loader2,
  Search,
  Sparkles,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { protocolsApi, questionsApi, searchApi } from '../api/client';
import NoveltyBadge from '../components/NoveltyBadge';
import type { SearchResponse } from '../types/api';
import { clsx } from 'clsx';

export default function WorkspacePage() {
  const { questionId } = useParams<{ questionId: string }>();
  const navigate = useNavigate();

  const [searchResult, setSearchResult] = useState<SearchResponse | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const autoSearchFired = useRef(false);

  const { data: question, isLoading: qLoading } = useQuery({
    queryKey: ['question', questionId],
    queryFn: () => questionsApi.get(questionId!),
    enabled: !!questionId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'analyzing' ? 2000 : false;
    },
  });

  const isAnalyzing = !question || question.status === 'analyzing';
  const isAnalyzed = question?.status === 'analyzed';

  const searchMutation = useMutation({
    mutationFn: () => searchApi.run(questionId!),
    onSuccess: (data) => {
      setSearchResult(data);
      setSearchError(null);
    },
    onError: (err: Error) => setSearchError(err.message),
  });

  useEffect(() => {
    if (isAnalyzed && !autoSearchFired.current && !searchResult) {
      autoSearchFired.current = true;
      searchMutation.mutate();
    }
  }, [isAnalyzed]);

  const generateMutation = useMutation({
    mutationFn: () =>
      protocolsApi.generate(questionId!, searchResult?.id),
    onSuccess: (data) => {
      navigate(`/protocol/${data.id}`);
    },
  });

  const analysis = question?.analysis;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* Question header */}
      <div className="phase-card">
        <p className="section-header">Your Hypothesis</p>
        {qLoading || !question ? (
          <div className="space-y-2 animate-pulse">
            <div className="h-3 bg-slate-100 rounded w-full" />
            <div className="h-3 bg-slate-100 rounded w-11/12" />
            <div className="h-3 bg-slate-100 rounded w-3/4" />
          </div>
        ) : (
          <p className="text-slate-700 leading-relaxed">{question.text}</p>
        )}
      </div>

      {/* Phase 1: Analysis */}
      <PhaseBlock
        number={1}
        title="Hypothesis Analysis"
        icon={<FlaskConical className="w-4 h-4" />}
        status={isAnalyzing ? 'running' : 'done'}
      >
        {isAnalyzing ? (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin text-slate-700" />
            Analyzing your hypothesis…
          </div>
        ) : analysis ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 text-sm">
            <AnalysisField label="Domain" value={analysis.domain} />
            <AnalysisField label="Subdomain" value={analysis.subdomain} />
            <AnalysisField label="Subject / Organism" value={analysis.organism_or_subject ?? '—'} />
            <AnalysisField label="Intervention" value={analysis.intervention} />
            <AnalysisField label="Primary Measurement" value={analysis.measurement} />
            <AnalysisField
              label="Complexity"
              value={
                <span className="flex items-center gap-1.5">
                  <ComplexityBar score={analysis.complexity_score} />
                  <span className="text-slate-700">{(analysis.complexity_score * 10).toFixed(1)}/10</span>
                </span>
              }
            />
            {analysis.keywords.length > 0 && (
              <div className="sm:col-span-2">
                <span className="text-slate-500 text-xs uppercase tracking-wider">Keywords</span>
                <div className="flex flex-wrap gap-1.5 mt-1.5">
                  {analysis.keywords.map((k) => (
                    <span key={k} className="tag bg-slate-100 text-slate-700 border border-slate-200">
                      {k}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {analysis.techniques.length > 0 && (
              <div className="sm:col-span-2">
                <span className="text-slate-500 text-xs uppercase tracking-wider">Techniques</span>
                <div className="flex flex-wrap gap-1.5 mt-1.5">
                  {analysis.techniques.map((t) => (
                    <span key={t} className="tag bg-brand-50 border border-brand-200 text-brand-700">
                      {t}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {analysis.safety_flags.length > 0 && (
              <div className="sm:col-span-2">
                <span className="text-slate-500 text-xs uppercase tracking-wider">Safety Flags</span>
                <div className="flex flex-wrap gap-1.5 mt-1.5">
                  {analysis.safety_flags.map((f) => (
                    <span key={f} className="tag bg-amber-50 border border-amber-200 text-amber-700">
                      {f}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : null}
      </PhaseBlock>

      {/* Phase 2: Literature Search */}
      <PhaseBlock
        number={2}
        title="Literature Novelty Check"
        icon={<Search className="w-4 h-4" />}
        status={
          searchResult ? 'done' : searchMutation.isPending ? 'running' : 'pending'
        }
        disabled={!isAnalyzed}
      >
        {!searchResult && !searchMutation.isPending && searchError && (
          <div className="flex flex-col gap-3">
            <div className="flex items-start gap-2 bg-red-50 border border-red-200 rounded-lg p-3">
              <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
              <div className="flex-1">
                <p className="text-sm text-red-700">{searchError}</p>
                <p className="text-xs text-red-600/80 mt-0.5">
                  You can retry, or skip ahead to generate without literature context.
                </p>
              </div>
            </div>
            <button
              onClick={() => searchMutation.mutate()}
              className="btn-secondary w-fit flex items-center gap-2 text-sm"
            >
              <Search className="w-4 h-4" />
              Retry literature check
            </button>
          </div>
        )}

        {searchMutation.isPending && (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin text-slate-700" />
            Scanning literature (semantic + fuzzy + LLM reranking)…
          </div>
        )}

        {searchResult && (
          <div className="space-y-4">
            <div className="flex items-start gap-3">
              <div className="flex-1">
                <NoveltyBadge signal={searchResult.novelty_signal} large />
                <p className="mt-3 text-sm text-slate-600 leading-relaxed">
                  {searchResult.novelty_explanation}
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Search completed in {searchResult.search_duration_ms}ms
                  {searchResult.cached && ' (cached)'}
                </p>
              </div>
            </div>

            {searchResult.references.length > 0 && (
              <div>
                <p className="section-header">Relevant References</p>
                <div className="space-y-2">
                  {searchResult.references.map((ref, i) => (
                    <div
                      key={i}
                      className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-sm"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1">
                          {ref.url ? (
                            <a
                              href={ref.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="font-medium text-slate-900 hover:text-brand-600 transition-colors"
                            >
                              {ref.title}
                            </a>
                          ) : (
                            <span className="font-medium text-slate-900">{ref.title}</span>
                          )}
                          {ref.authors.length > 0 && (
                            <p className="text-slate-500 text-xs mt-0.5">
                              {ref.authors.slice(0, 3).join(', ')}
                              {ref.authors.length > 3 && ' et al.'}
                              {ref.year && ` · ${ref.year}`}
                            </p>
                          )}
                          {ref.abstract && (
                            <p className="text-slate-600 text-xs mt-1.5 leading-relaxed">
                              {ref.abstract}
                            </p>
                          )}
                        </div>
                        <div className="flex-shrink-0 flex flex-col items-end gap-1">
                          <span className="tag bg-slate-200 text-slate-700">
                            {Math.round(ref.relevance_score * 100)}%
                          </span>
                          <span className="text-xs text-slate-400">{ref.source}</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </PhaseBlock>

      {/* Phase 3: Generate Protocol */}
      <PhaseBlock
        number={3}
        title="Generate Protocol"
        icon={<Sparkles className="w-4 h-4" />}
        status={generateMutation.isPending ? 'running' : 'pending'}
        disabled={!isAnalyzed || searchMutation.isPending || (!searchResult && !searchMutation.isError)}
      >
        <div className="space-y-3">
          <p className="text-sm text-slate-600">
            Launch the multi-agent pipeline (Designer, Sourcing, Scheduler, Estimator,
            Validator) to generate your complete experiment protocol.
          </p>
          {isAnalyzed && searchMutation.isPending && (
            <p className="text-xs text-slate-500 flex items-center gap-1.5">
              <Loader2 className="w-3 h-3 animate-spin" />
              Waiting for literature check to complete…
            </p>
          )}
          {searchResult?.novelty_signal === 'exact_match_found' && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800">
              An exact match was found in literature. The agent will use the existing protocol as a
              reference and help you differentiate your experiment.
            </div>
          )}
          <button
            onClick={() => generateMutation.mutate()}
            disabled={!isAnalyzed || generateMutation.isPending}
            className="btn-primary flex items-center gap-2"
          >
            {generateMutation.isPending ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Generating (takes 30–60s)…
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate full protocol
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
          {generateMutation.isError && (
            <div className="flex items-start gap-2 bg-red-50 border border-red-200 rounded-lg p-3">
              <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
              <p className="text-sm text-red-700">
                {(generateMutation.error as Error).message}
              </p>
            </div>
          )}
        </div>
      </PhaseBlock>
    </div>
  );
}

// ── Sub-components ─────────────────────────────────────────────────────────────

function PhaseBlock({
  number,
  title,
  icon,
  status,
  disabled = false,
  children,
}: {
  number: number;
  title: string;
  icon: React.ReactNode;
  status: 'pending' | 'running' | 'done';
  disabled?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <div
      className={clsx(
        'phase-card transition-opacity',
        disabled && 'opacity-50 pointer-events-none'
      )}
    >
      <div className="flex items-center gap-3 mb-4">
        <div
          className={clsx(
            'w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 border',
            status === 'done'
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : status === 'running'
              ? 'bg-slate-900 text-white border-slate-900 animate-pulse'
              : 'bg-white text-slate-400 border-slate-200'
          )}
        >
          {status === 'done' ? <CheckCircle2 className="w-4 h-4" /> : number}
        </div>
        <div className="flex items-center gap-2">
          <span className={clsx('text-slate-400', status === 'running' && 'text-slate-900')}>
            {icon}
          </span>
          <h2 className="font-semibold text-slate-900">{title}</h2>
        </div>
        {status === 'running' && (
          <Clock className="w-3.5 h-3.5 text-slate-400 animate-spin ml-auto" />
        )}
      </div>
      {children}
    </div>
  );
}

function AnalysisField({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div>
      <span className="text-xs text-slate-500 uppercase tracking-wider">{label}</span>
      <div className="text-slate-800 mt-0.5">{value}</div>
    </div>
  );
}

function ComplexityBar({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  const color =
    score < 0.4 ? 'bg-emerald-500' : score < 0.7 ? 'bg-amber-500' : 'bg-red-500';
  return (
    <div className="w-24 h-1.5 bg-slate-200 rounded-full overflow-hidden">
      <div className={clsx('h-full rounded-full', color)} style={{ width: `${pct}%` }} />
    </div>
  );
}
