/**
 * ProtocolPage — displays the full generated protocol with in-line editing
 * and feedback tracking.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { clsx } from 'clsx';
import {
  AlertTriangle,
  ArrowLeft,
  Beaker,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  DollarSign,
  Edit3,
  FlaskConical,
  Loader2,
  Package,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { protocolsApi } from '../api/client';
import SectionFeedbackPanel from '../components/SectionFeedbackPanel';
import type {
  BudgetLine,
  FeedbackEntry,
  MaterialItem,
  ProtocolResponse,
  ProtocolStep,
  TimelinePhase,
  ValidationMetric,
} from '../types/api';

type Tab = 'protocol' | 'budget' | 'timeline' | 'validation';

export default function ProtocolPage() {
  const { protocolId } = useParams<{ protocolId: string }>();
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState<Tab>('protocol');

  const { data: protocol, isLoading } = useQuery({
    queryKey: ['protocol', protocolId],
    queryFn: () => protocolsApi.get(protocolId!),
    enabled: !!protocolId,
    refetchInterval: (query) =>
      query.state.data?.status === 'generating' ? 3000 : false,
  });

  // Derive total weeks from actual phase data so the header badge always agrees
  // with what the Timeline tab shows (max end_week across all phases).
  const derivedTotalWeeks =
    protocol?.timeline && protocol.timeline.length > 0
      ? Math.max(...protocol.timeline.map((p) => p.end_week))
      : protocol?.timeline_total_weeks ?? null;

  // Derive budget total from actual line items so the header badge always agrees
  // with the Budget tab's own sum.
  const derivedBudgetTotal =
    protocol?.budget && protocol.budget.length > 0
      ? protocol.budget.reduce((sum, l) => sum + l.total_cost, 0)
      : protocol?.budget_total ?? null;

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-6 h-6 animate-spin text-brand-400" />
      </div>
    );
  }

  if (!protocol) {
    return (
      <div className="text-center text-slate-400 py-16">Protocol not found.</div>
    );
  }

  if (protocol.status === 'generating') {
    return (
      <div className="max-w-2xl mx-auto">
        <GeneratingState createdAt={protocol.created_at} />
      </div>
    );
  }

  if (protocol.status === 'error') {
    return (
      <div className="max-w-2xl mx-auto phase-card text-center">
        <AlertTriangle className="w-8 h-8 text-red-400 mx-auto mb-3" />
        <p className="text-slate-300 font-medium">Protocol generation failed</p>
        <p className="text-sm text-slate-500 mt-1">Please try again from the workspace.</p>
      </div>
    );
  }

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: 'protocol', label: 'Protocol', icon: <FlaskConical className="w-3.5 h-3.5" /> },
    // Budget and the procurement list (materials) live together — scientists
    // typically scan both in one pass when costing the experiment.
    { id: 'budget', label: 'Budget & Materials', icon: <DollarSign className="w-3.5 h-3.5" /> },
    { id: 'timeline', label: 'Timeline', icon: <Clock className="w-3.5 h-3.5" /> },
    { id: 'validation', label: 'Validation', icon: <TrendingUp className="w-3.5 h-3.5" /> },
  ];

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      {/* Partial-failure banner: when one or more agent nodes failed, the
          protocol is still rendered (other nodes succeeded), but we tell the
          scientist which sections may be incomplete. */}
      {protocol.agent_errors && protocol.agent_errors.length > 0 && (
        <div className="flex gap-3 bg-amber-950/40 border border-amber-800/50 rounded-xl p-4">
          <AlertTriangle className="w-5 h-5 text-amber-400 flex-shrink-0 mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-amber-300 mb-1">
              Partial generation — {protocol.agent_errors.length} agent
              {protocol.agent_errors.length > 1 ? 's' : ''} failed
            </p>
            <ul className="text-xs text-amber-200/80 space-y-0.5">
              {protocol.agent_errors.map((e, i) => (
                <li key={i} className="font-mono break-words">
                  • {e}
                </li>
              ))}
            </ul>
            <p className="text-xs text-amber-400/70 mt-2">
              The remaining sections were generated successfully — review them
              and re-run if needed.
            </p>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex items-start gap-4">
        <Link
          to={`/workspace/${protocol.question_id}`}
          className="mt-1 text-slate-500 hover:text-slate-300 transition-colors"
        >
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div className="flex-1">
          <div className="flex items-center gap-3 flex-wrap">
            {protocol.domain && (
              <span className="tag bg-brand-950 border border-brand-800 text-brand-300">
                {protocol.domain}
              </span>
            )}
            {derivedBudgetTotal != null && derivedBudgetTotal > 0 && (
              <span className="tag bg-slate-800 text-slate-300">
                Est. £{Math.round(derivedBudgetTotal).toLocaleString()}
              </span>
            )}
            {derivedTotalWeeks && (
              <span className="tag bg-slate-800 text-slate-300">
                {derivedTotalWeeks} weeks
              </span>
            )}
          </div>
          {protocol.overview && (
            <p className="mt-2 text-slate-300 text-sm leading-relaxed max-w-3xl">
              {protocol.overview}
            </p>
          )}
          {protocol.hypothesis_restatement && (
            <p className="mt-2 text-slate-500 text-xs font-mono leading-relaxed max-w-3xl">
              H: {protocol.hypothesis_restatement}
            </p>
          )}
        </div>
      </div>

      {/* Tabs — horizontally scrollable on narrow screens so all tabs stay reachable. */}
      <div className="border-b border-slate-800 -mx-4 sm:mx-0">
        <div className="flex gap-0.5 overflow-x-auto px-4 sm:px-0 no-scrollbar">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={clsx(
                'flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors whitespace-nowrap flex-shrink-0',
                activeTab === tab.id
                  ? 'border-brand-500 text-brand-400'
                  : 'border-transparent text-slate-500 hover:text-slate-300'
              )}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab content — fade in on tab change (key forces remount, triggering animation). */}
      <div key={activeTab} className="animate-fade-in">
        {activeTab === 'protocol' && (
          <>
            <ProtocolTab protocol={protocol} />
            <SectionFeedbackPanel
              protocolId={protocol.id}
              section="protocol"
              currentData={protocol.protocol}
              onSaved={() => qc.invalidateQueries({ queryKey: ['protocol', protocolId] })}
            />
          </>
        )}
        {activeTab === 'budget' && (
          <div className="space-y-8">
            {/* High-level rolled-up budget — categories, totals, summary cards. */}
            <section>
              <SectionTitle
                icon={<DollarSign className="w-3.5 h-3.5" />}
                title="Budget Breakdown"
                subtitle="Rolled-up cost estimate by category"
              />
              <BudgetTab lines={protocol.budget} total={derivedBudgetTotal ?? 0} />
              <SectionFeedbackPanel
                protocolId={protocol.id}
                section="budget"
                currentData={protocol.budget}
                onSaved={() => qc.invalidateQueries({ queryKey: ['protocol', protocolId] })}
              />
            </section>

            {/* Detailed procurement list — real catalog #s, supplier prices. */}
            <section>
              <SectionTitle
                icon={<Package className="w-3.5 h-3.5" />}
                title="Procurement List"
                subtitle="Reagents and materials with catalog numbers"
              />
              <MaterialsTab materials={protocol.materials} />
              <SectionFeedbackPanel
                protocolId={protocol.id}
                section="materials"
                currentData={protocol.materials}
                onSaved={() => qc.invalidateQueries({ queryKey: ['protocol', protocolId] })}
              />
            </section>
          </div>
        )}
        {activeTab === 'timeline' && (
          <>
            <TimelineTab phases={protocol.timeline} />
            <SectionFeedbackPanel
              protocolId={protocol.id}
              section="timeline"
              currentData={protocol.timeline}
              onSaved={() => qc.invalidateQueries({ queryKey: ['protocol', protocolId] })}
            />
          </>
        )}
        {activeTab === 'validation' && (
          <>
            <ValidationTab metrics={protocol.validation} />
            <SectionFeedbackPanel
              protocolId={protocol.id}
              section="validation"
              currentData={protocol.validation}
              onSaved={() => qc.invalidateQueries({ queryKey: ['protocol', protocolId] })}
            />
          </>
        )}
      </div>

      {/* Feedback history */}
      {protocol.feedback_history.length > 0 && (
        <FeedbackHistory entries={protocol.feedback_history} />
      )}
    </div>
  );
}

// ── Tab: Protocol Steps ───────────────────────────────────────────────────────

function ProtocolTab({ protocol }: { protocol: ProtocolResponse }) {
  const steps = protocol.protocol?.steps ?? [];
  const safety = protocol.protocol?.safety_precautions ?? [];
  const phases = protocol.timeline ?? [];

  // Map each protocol step to a timeline phase by proportional position so
  // step-level durations always agree with the Timeline tab.
  const stepPhaseMap = new Map<number, { start: number; end: number; phase: string }>();
  if (steps.length > 0 && phases.length > 0) {
    const totalWeeks = Math.max(...phases.map((p) => p.end_week));
    steps.forEach((step, i) => {
      const stepStart = Math.round(((i) / steps.length) * totalWeeks) + 1;
      const stepEnd = Math.max(
        stepStart,
        Math.round(((i + 1) / steps.length) * totalWeeks),
      );
      const phase = phases.find(
        (p) => stepStart >= p.start_week && stepStart <= p.end_week,
      ) ?? phases[0];
      stepPhaseMap.set(step.step_number, {
        start: stepStart,
        end: stepEnd,
        phase: phase?.name ?? '',
      });
    });
  }

  return (
    <div className="space-y-4">
      {safety.length > 0 && (
        <div className="flex gap-3 bg-amber-950/40 border border-amber-800/40 rounded-xl p-4">
          <ShieldAlert className="w-5 h-5 text-amber-400 flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-amber-300 mb-1">Safety Precautions</p>
            <ul className="text-sm text-amber-200/70 space-y-1">
              {safety.map((s, i) => (
                <li key={i} className="flex gap-2">
                  <span className="text-amber-600">•</span> {s}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {steps.map((step) => (
        <ProtocolStepCard
          key={step.step_number}
          step={step}
          phaseInfo={stepPhaseMap.get(step.step_number)}
        />
      ))}

      {protocol.protocol?.references_used && protocol.protocol.references_used.length > 0 && (
        <div className="phase-card">
          <p className="section-header flex items-center gap-2">
            <BookOpen className="w-3 h-3" /> Protocol References
          </p>
          <ul className="text-sm text-slate-400 space-y-1">
            {protocol.protocol.references_used.map((r, i) => (
              <li key={i} className="flex gap-2">
                <span className="text-slate-600">[{i + 1}]</span> {r}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ProtocolStepCard({
  step,
  phaseInfo,
}: {
  step: ProtocolStep;
  phaseInfo?: { start: number; end: number; phase: string };
}) {
  const [open, setOpen] = useState(true);

  // Prefer the timeline-derived range so this card agrees with the Timeline tab.
  const durationLabel = phaseInfo
    ? phaseInfo.start === phaseInfo.end
      ? `Wk ${phaseInfo.start}`
      : `Wk ${phaseInfo.start}–${phaseInfo.end}`
    : step.duration;

  return (
    <div className="phase-card">
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-start gap-3 text-left"
      >
        <span className="w-6 h-6 rounded-md bg-brand-600/20 border border-brand-600/30 text-brand-400 text-xs font-bold flex items-center justify-center flex-shrink-0 mt-0.5">
          {step.step_number}
        </span>
        <div className="flex-1">
          <span className="font-medium text-slate-200 text-sm">{step.title}</span>
          {durationLabel && (
            <span className="ml-2 tag bg-slate-800 text-slate-400">{durationLabel}</span>
          )}
          {phaseInfo?.phase && (
            <span className="ml-1 text-xs text-slate-600">· {phaseInfo.phase}</span>
          )}
        </div>
        {open ? (
          <ChevronDown className="w-4 h-4 text-slate-500 flex-shrink-0" />
        ) : (
          <ChevronRight className="w-4 h-4 text-slate-500 flex-shrink-0" />
        )}
      </button>

      {open && (
        <div className="mt-3 ml-9 space-y-3">
          <p className="text-sm text-slate-300 leading-relaxed">{step.description}</p>

          {step.materials_needed.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 mb-1">Materials needed</p>
              <div className="flex flex-wrap gap-1.5">
                {step.materials_needed.map((m) => (
                  <span key={m} className="tag bg-slate-800 text-slate-400">{m}</span>
                ))}
              </div>
            </div>
          )}

          {step.critical_notes.length > 0 && (
            <div className="bg-red-950/30 border border-red-800/30 rounded-lg p-2.5">
              <p className="text-xs font-medium text-red-400 mb-1">Critical Notes</p>
              {step.critical_notes.map((n, i) => (
                <p key={i} className="text-xs text-red-300/70 flex gap-2">
                  <span className="text-red-700">!</span> {n}
                </p>
              ))}
            </div>
          )}

          {step.expected_outcome && (
            <p className="text-xs text-emerald-400/70 flex gap-2">
              <CheckCircle2 className="w-3 h-3 mt-0.5 flex-shrink-0" />
              {step.expected_outcome}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

// ── Tab: Materials ────────────────────────────────────────────────────────────

function MaterialsTab({
  materials,
}: {
  materials: MaterialItem[];
}) {
  const hasLiveData = materials.some(m => m.notes?.startsWith('[Web-verified]'));
  const hasAiData = materials.some(m => m.notes?.includes('⚠'));

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <p className="text-sm text-slate-400">{materials.length} items</p>
        <div className="flex items-center gap-3 text-xs">
          {hasLiveData && (
            <span className="flex items-center gap-1.5 text-emerald-400">
              <span className="bg-emerald-900/50 border border-emerald-700/50 px-1.5 py-0.5 rounded">✓ Live</span>
              Real-time supplier data
            </span>
          )}
          {hasAiData && (
            <span className="flex items-center gap-1.5 text-amber-400">
              <span className="bg-amber-900/40 border border-amber-700/50 px-1.5 py-0.5 rounded">⚠ AI</span>
              From AI training — verify before ordering
            </span>
          )}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800">
              <th className="text-left py-2 px-3 text-slate-500 font-medium text-xs uppercase tracking-wider">
                Reagent / Material
              </th>
              <th className="text-left py-2 px-3 text-slate-500 font-medium text-xs uppercase tracking-wider">
                Catalog #
              </th>
              <th className="text-left py-2 px-3 text-slate-500 font-medium text-xs uppercase tracking-wider">
                Supplier
              </th>
              <th className="text-left py-2 px-3 text-slate-500 font-medium text-xs uppercase tracking-wider">
                Quantity
              </th>
              <th className="text-right py-2 px-3 text-slate-500 font-medium text-xs uppercase tracking-wider">
                Cost
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/50">
            {materials.map((m, i) => {
              const isWebVerified = m.notes?.startsWith('[Web-verified]');
              const needsVerify = m.notes?.includes('⚠');
              const cleanNotes = m.notes
                ?.replace('[Web-verified]', '')
                .replace(/⚠ Catalog # from AI training data — verify at supplier before ordering\.?\s*/g, '')
                .trim();
              return (
                <tr key={i} className="hover:bg-slate-800/30 transition-colors">
                  <td className="py-2.5 px-3">
                    <div className="flex items-start gap-2">
                      <div>
                        <div className="text-slate-200 font-medium">{m.name}</div>
                        {cleanNotes && (
                          <div className="text-xs text-slate-500 mt-0.5">{cleanNotes}</div>
                        )}
                      </div>
                      {isWebVerified && (
                        <span className="shrink-0 text-xs bg-emerald-900/50 text-emerald-400 border border-emerald-700/50 px-1.5 py-0.5 rounded font-medium">
                          ✓ Live
                        </span>
                      )}
                      {needsVerify && !isWebVerified && (
                        <span
                          title="Catalog number sourced from AI training data — verify before ordering"
                          className="shrink-0 text-xs bg-amber-900/40 text-amber-400 border border-amber-700/50 px-1.5 py-0.5 rounded font-medium cursor-help"
                        >
                          ⚠ AI
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-2.5 px-3">
                    {m.catalog_number ? (
                      m.url ? (
                        <a
                          href={m.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="font-mono text-brand-400 hover:text-brand-300 text-xs"
                        >
                          {m.catalog_number}
                        </a>
                      ) : (
                        <span className="font-mono text-slate-400 text-xs">
                          {m.catalog_number}
                        </span>
                      )
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-slate-400">{m.supplier ?? '—'}</td>
                  <td className="py-2.5 px-3 text-slate-400">{m.quantity}</td>
                  <td className="py-2.5 px-3 text-right">
                    {m.total_price != null ? (
                      <span className="text-slate-200">£{m.total_price.toFixed(2)}</span>
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── Tab: Budget ───────────────────────────────────────────────────────────────

function BudgetTab({
  lines,
  total,
}: {
  lines: BudgetLine[];
  total: number;
}) {
  const byCategory = lines.reduce(
    (acc, l) => {
      if (!acc[l.category]) acc[l.category] = [];
      acc[l.category].push(l);
      return acc;
    },
    {} as Record<string, BudgetLine[]>
  );

  return (
    <div className="space-y-4">
      {/* Summary cards — stack on mobile, three columns on tablet+. */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
        <div className="phase-card text-center !p-4">
          <div className="text-2xl font-bold text-slate-100 tabular-nums">
            £{total.toLocaleString()}
          </div>
          <div className="text-xs text-slate-500 mt-1">Total Estimated</div>
        </div>
        <div className="phase-card text-center !p-4">
          <div className="text-2xl font-bold text-slate-100 tabular-nums">
            {Object.keys(byCategory).length}
          </div>
          <div className="text-xs text-slate-500 mt-1">Budget Categories</div>
        </div>
        <div className="phase-card text-center !p-4">
          <div className="text-2xl font-bold text-slate-100 tabular-nums">
            {lines.length}
          </div>
          <div className="text-xs text-slate-500 mt-1">Line Items</div>
        </div>
      </div>

      {/* Line items by category */}
      {Object.entries(byCategory).map(([cat, catLines]) => (
        <div key={cat} className="phase-card">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-medium text-slate-200">{cat}</h3>
            <span className="text-sm text-slate-400">
              £{catLines.reduce((s, l) => s + l.total_cost, 0).toLocaleString()}
            </span>
          </div>
          <div className="space-y-2">
            {catLines.map((l, i) => (
              <div
                key={i}
                className="flex items-start justify-between gap-4 text-sm py-1.5 border-b border-slate-800/50 last:border-0"
              >
                <div className="flex-1">
                  <span className="text-slate-300">{l.description}</span>
                  {l.notes && (
                    <span className="text-slate-600 text-xs ml-2">{l.notes}</span>
                  )}
                </div>
                <div className="text-right flex-shrink-0">
                  <span className="text-slate-400">
                    {l.quantity} {l.unit} × £{l.unit_cost.toFixed(2)}
                  </span>
                  <div className="font-medium text-slate-200">
                    £{l.total_cost.toFixed(2)}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Tab: Timeline ─────────────────────────────────────────────────────────────

function TimelineTab({ phases }: { phases: TimelinePhase[] }) {
  const maxWeek = Math.max(...phases.map((p) => p.end_week), 1);

  return (
    <div className="space-y-3">
      {phases.map((phase) => {
        const startPct = ((phase.start_week - 1) / maxWeek) * 100;
        const widthPct = ((phase.end_week - phase.start_week + 1) / maxWeek) * 100;

        return (
          <div key={phase.phase_number} className="phase-card">
            <div className="flex items-center gap-3 mb-3">
              <span className="w-6 h-6 rounded-md bg-brand-600/20 border border-brand-600/30 text-brand-400 text-xs font-bold flex items-center justify-center flex-shrink-0">
                {phase.phase_number}
              </span>
              <div className="flex-1">
                <span className="font-medium text-slate-200">{phase.name}</span>
                <span className="ml-2 tag bg-slate-800 text-slate-400">{phase.duration}</span>
                <span className="ml-1 text-xs text-slate-600">
                  Wk {phase.start_week}–{phase.end_week}
                </span>
              </div>
            </div>

            {/* Gantt bar */}
            <div className="relative h-2 bg-slate-800 rounded-full mb-3">
              <div
                className="absolute top-0 h-full bg-brand-600 rounded-full"
                style={{ left: `${startPct}%`, width: `${widthPct}%` }}
              />
            </div>

            <div className="grid grid-cols-2 gap-4 text-sm">
              {phase.tasks.length > 0 && (
                <div>
                  <p className="text-xs text-slate-500 mb-1">Tasks</p>
                  <ul className="space-y-1">
                    {phase.tasks.map((t, i) => (
                      <li key={i} className="text-slate-400 flex gap-2 text-xs">
                        <span className="text-slate-600">•</span> {t}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {phase.deliverables.length > 0 && (
                <div>
                  <p className="text-xs text-slate-500 mb-1">Deliverables</p>
                  <ul className="space-y-1">
                    {phase.deliverables.map((d, i) => (
                      <li key={i} className="text-emerald-400/70 flex gap-2 text-xs">
                        <CheckCircle2 className="w-3 h-3 mt-0.5 flex-shrink-0" /> {d}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {phase.dependencies.length > 0 && (
              <p className="text-xs text-slate-600 mt-2">
                Depends on: Phases {phase.dependencies.join(', ')}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}

// ── Tab: Validation ───────────────────────────────────────────────────────────

function ValidationTab({ metrics }: { metrics: ValidationMetric[] }) {
  return (
    <div className="space-y-4">
      {metrics.map((m, i) => (
        <div key={i} className="phase-card space-y-3">
          <h3 className="font-medium text-slate-200">{m.metric_name}</h3>

          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <p className="text-xs text-slate-500 mb-1">Method</p>
              <p className="text-slate-300">{m.method}</p>
            </div>
            {m.statistical_test && (
              <div>
                <p className="text-xs text-slate-500 mb-1">Statistical Test</p>
                <p className="text-slate-300">{m.statistical_test}</p>
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="bg-emerald-950/30 border border-emerald-800/30 rounded-lg p-3 text-sm">
              <p className="text-xs text-emerald-500 mb-1">Success</p>
              <p className="text-emerald-300">{m.success_threshold}</p>
            </div>
            <div className="bg-red-950/30 border border-red-800/30 rounded-lg p-3 text-sm">
              <p className="text-xs text-red-500 mb-1">Failure</p>
              <p className="text-red-300">{m.failure_threshold}</p>
            </div>
          </div>

          {m.sample_size_justification && (
            <div className="text-xs text-slate-500">
              <span className="text-slate-600">Sample size: </span>
              {m.sample_size_justification}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// ── Feedback History ──────────────────────────────────────────────────────────

function FeedbackHistory({ entries }: { entries: FeedbackEntry[] }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="phase-card">
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between"
      >
        <div className="flex items-center gap-2">
          <Edit3 className="w-4 h-4 text-slate-400" />
          <span className="font-medium text-slate-300 text-sm">
            Change History ({entries.length})
          </span>
        </div>
        {open ? (
          <ChevronDown className="w-4 h-4 text-slate-500" />
        ) : (
          <ChevronRight className="w-4 h-4 text-slate-500" />
        )}
      </button>

      {open && (
        <div className="mt-4 space-y-2">
          {entries.map((e, i) => (
            <div
              key={i}
              className="bg-slate-800/50 rounded-lg p-3 text-sm border border-slate-700/50"
            >
              <div className="flex items-center gap-2 mb-1">
                <span className="tag bg-slate-700 text-slate-300 capitalize">
                  {e.section}
                </span>
                <span className="text-xs text-slate-600">
                  {new Date(e.created_at).toLocaleDateString()}
                </span>
              </div>
              <p className="text-slate-400">
                <span className="text-slate-500">Reason: </span>
                {e.reason}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// Small in-tab section header used inside the merged Budget & Materials tab
// to clearly label the two sub-sections that share the page.
function SectionTitle({
  icon,
  title,
  subtitle,
}: {
  icon: React.ReactNode;
  title: string;
  subtitle?: string;
}) {
  return (
    <div className="flex items-baseline gap-2 mb-3">
      <span className="text-brand-400 self-center">{icon}</span>
      <h3 className="text-sm font-semibold text-slate-200 tracking-tight">
        {title}
      </h3>
      {subtitle && (
        <span className="text-xs text-slate-600">— {subtitle}</span>
      )}
    </div>
  );
}

// ── Generating state — live multi-agent progress ─────────────────────────────
//
// The backend's LangGraph runs nodes sequentially: biologist → chemist →
// timeline → budget → validator. We don't get fine-grained progress events
// from the graph (the protocol document is only updated on completion or
// error), so we simulate a believable per-stage progress using elapsed time
// since `created_at`. The stage durations below are tuned from observed runs;
// when generation finishes early, the parent component re-renders with the
// full protocol so this component never "overshoots" visibly.

interface AgentStage {
  id: string;
  agent: string;
  role: string;
  activity: string;
  icon: React.ReactNode;
  weightSec: number;
}

const AGENT_STAGES: AgentStage[] = [
  {
    id: 'biologist',
    agent: 'Biologist',
    role: 'Protocol design',
    activity: 'Drafting experimental steps grounded in published methods',
    icon: <FlaskConical className="w-4 h-4" />,
    weightSec: 14,
  },
  {
    id: 'chemist',
    agent: 'Chemist',
    role: 'Materials sourcing',
    activity: 'Resolving reagents to live catalog numbers and prices',
    icon: <Beaker className="w-4 h-4" />,
    weightSec: 16,
  },
  {
    id: 'timeline',
    agent: 'Timeline Planner',
    role: 'Scheduling',
    activity: 'Sequencing phases, tasks and milestones',
    icon: <Clock className="w-4 h-4" />,
    weightSec: 7,
  },
  {
    id: 'budget',
    agent: 'Budget Analyst',
    role: 'Cost estimation',
    activity: 'Building line-item budget across categories',
    icon: <DollarSign className="w-4 h-4" />,
    weightSec: 7,
  },
  {
    id: 'validator',
    agent: 'Statistician & Validator',
    role: 'QC',
    activity: 'Defining success metrics and validating consistency',
    icon: <ShieldCheck className="w-4 h-4" />,
    weightSec: 6,
  },
];

const TOTAL_DURATION_SEC = AGENT_STAGES.reduce((s, x) => s + x.weightSec, 0);

function GeneratingState({ createdAt }: { createdAt: string }) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, []);

  const elapsedMs = Math.max(0, now - new Date(createdAt).getTime());
  const elapsedSec = elapsedMs / 1000;

  // Cap visible progress at 95% — the last 5% is reserved for "final assembly"
  // so the bar never sits at 100% while we're still polling.
  const overallPct = Math.min(95, (elapsedSec / TOTAL_DURATION_SEC) * 95);

  // Determine which stage is currently active by walking cumulative weights.
  let cumulative = 0;
  let activeIdx = AGENT_STAGES.length - 1;
  for (let i = 0; i < AGENT_STAGES.length; i++) {
    cumulative += AGENT_STAGES[i].weightSec;
    if (elapsedSec < cumulative) {
      activeIdx = i;
      break;
    }
  }

  const remaining = Math.max(0, TOTAL_DURATION_SEC - elapsedSec);
  const elapsedLabel = formatDuration(elapsedSec);
  const remainingLabel = remaining < 1 ? 'finalising' : `~${Math.ceil(remaining)}s left`;

  return (
    <div className="phase-card animate-fade-in">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 mb-5">
        <div className="flex items-center gap-3 min-w-0">
          <div className="relative w-10 h-10 flex-shrink-0">
            <div className="absolute inset-0 rounded-full bg-brand-600/20 animate-ping" />
            <div className="absolute inset-0 rounded-full bg-brand-600/40 flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-brand-300" />
            </div>
          </div>
          <div className="min-w-0">
            <h2 className="font-semibold text-slate-100 tracking-tight truncate">
              Generating your protocol
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Multi-agent pipeline · runs sequentially
            </p>
          </div>
        </div>
        <div className="text-right flex-shrink-0">
          <div className="text-sm font-mono text-slate-300 tabular-nums">
            {elapsedLabel}
          </div>
          <div className="text-[10px] uppercase tracking-wider text-slate-600 mt-0.5">
            {remainingLabel}
          </div>
        </div>
      </div>

      {/* Overall progress bar */}
      <div className="relative h-1.5 bg-slate-800 rounded-full overflow-hidden mb-6">
        <div
          className="absolute inset-y-0 left-0 bg-gradient-to-r from-brand-600 via-brand-500 to-brand-400 rounded-full transition-all duration-700 ease-out"
          style={{ width: `${overallPct}%` }}
        />
        {/* Shimmer overlay for liveness */}
        <div
          className="absolute inset-y-0 w-24 bg-gradient-to-r from-transparent via-white/10 to-transparent animate-shimmer"
          style={{ left: `${Math.max(0, overallPct - 10)}%` }}
        />
      </div>

      {/* Stage list */}
      <ol className="space-y-2.5">
        {AGENT_STAGES.map((stage, i) => {
          const status: 'done' | 'active' | 'pending' =
            i < activeIdx ? 'done' : i === activeIdx ? 'active' : 'pending';
          return <StageRow key={stage.id} stage={stage} status={status} />;
        })}
      </ol>

      <p className="text-xs text-slate-600 mt-6 text-center">
        This typically takes 30–60 seconds. You can leave this tab — we'll keep generating in the background.
      </p>
    </div>
  );
}

function StageRow({
  stage,
  status,
}: {
  stage: AgentStage;
  status: 'done' | 'active' | 'pending';
}) {
  return (
    <li
      className={clsx(
        'flex items-start gap-3 rounded-lg px-3 py-2.5 border transition-all duration-300',
        status === 'done' && 'bg-emerald-950/20 border-emerald-900/40',
        status === 'active' && 'bg-brand-950/30 border-brand-800/50',
        status === 'pending' && 'bg-slate-900/40 border-slate-800/50 opacity-60',
      )}
    >
      <div
        className={clsx(
          'w-7 h-7 rounded-md flex items-center justify-center flex-shrink-0 mt-0.5 border transition-colors',
          status === 'done' && 'bg-emerald-500/20 border-emerald-600/40 text-emerald-400',
          status === 'active' && 'bg-brand-600/20 border-brand-600/50 text-brand-300',
          status === 'pending' && 'bg-slate-800 border-slate-700 text-slate-500',
        )}
      >
        {status === 'done' ? (
          <CheckCircle2 className="w-4 h-4" />
        ) : status === 'active' ? (
          <Loader2 className="w-4 h-4 animate-spin" />
        ) : (
          stage.icon
        )}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span
            className={clsx(
              'text-sm font-medium',
              status === 'done' && 'text-emerald-300',
              status === 'active' && 'text-slate-100',
              status === 'pending' && 'text-slate-400',
            )}
          >
            {stage.agent}
          </span>
          <span className="text-[10px] uppercase tracking-wider text-slate-600">
            {stage.role}
          </span>
        </div>
        <p
          className={clsx(
            'text-xs mt-0.5 leading-relaxed transition-colors',
            status === 'done' && 'text-emerald-400/60',
            status === 'active' && 'text-slate-300',
            status === 'pending' && 'text-slate-600',
          )}
        >
          {status === 'done' ? 'Complete' : stage.activity}
          {status === 'active' && (
            <span className="inline-block ml-1 animate-pulse">…</span>
          )}
        </p>
      </div>
    </li>
  );
}

function formatDuration(sec: number): string {
  const total = Math.floor(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}
