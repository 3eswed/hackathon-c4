/**
 * ProtocolPage — displays the full generated protocol with in-line editing
 * and feedback tracking.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { clsx } from 'clsx';
import { AnimatePresence, motion } from 'framer-motion';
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
  Save,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  TrendingUp,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { protocolsApi } from '../api/client';
import SectionFeedbackPanel from '../components/SectionFeedbackPanel';
import type {
  BudgetLine,
  FeedbackEntry,
  MaterialItem,
  ProtocolResponse,
  ProtocolStep,
  Requirement,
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

  // Derive the cost-table rows once at the page level so the header badge and
  // the Budget & Materials table share the same source of truth (and so the
  // user's per-row opt-ins persist when they switch tabs).
  const costRows = useMemo(
    () =>
      protocol
        ? buildCostRows(protocol.materials, protocol.budget)
        : [],
    [protocol],
  );

  // Per-row inclusion state, driven by the LLM's "requirement" label:
  //   • "must"     → ON by default
  //   • "optional" → OFF by default
  // The user can flip any row from the table; their toggles override the
  // default. State is a Set of row indices currently INCLUDED.
  const [includedRows, setIncludedRows] = useState<Set<number> | null>(null);

  // Initialise / refresh the default selection whenever the underlying rows
  // change (i.e. a new protocol loads). Existing user toggles only persist
  // within the same protocol.
  useEffect(() => {
    if (costRows.length === 0) {
      setIncludedRows(new Set());
      return;
    }
    const initial = new Set<number>();
    costRows.forEach((r, idx) => {
      if (rowDefaultIncluded(r)) initial.add(idx);
    });
    setIncludedRows(initial);
    // Re-init only when the *identity* of the rows array changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [costRows]);

  const toggleRow = (idx: number) => {
    setIncludedRows((prev) => {
      const next = new Set(prev ?? []);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  // Live total: only rows currently in the included set contribute.
  const adjustedBudgetTotal = useMemo(() => {
    if (!includedRows) return 0;
    return costRows.reduce(
      (s, r, idx) => s + (includedRows.has(idx) ? r.total ?? 0 : 0),
      0,
    );
  }, [costRows, includedRows]);

  const derivedBudgetTotal =
    costRows.length > 0
      ? adjustedBudgetTotal
      : protocol?.budget_total ?? null;

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-6 h-6 animate-spin text-slate-400" />
      </div>
    );
  }

  if (!protocol) {
    return (
      <div className="text-center text-slate-500 py-16">Protocol not found.</div>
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
        <AlertTriangle className="w-8 h-8 text-red-500 mx-auto mb-3" />
        <p className="text-slate-900 font-medium">Protocol generation failed</p>
        <p className="text-sm text-slate-500 mt-1">Please try again from the workspace.</p>
      </div>
    );
  }

  const navItems: NavItem[] = [
    { id: 'protocol', label: 'Protocol', icon: FlaskConical },
    // Budget and the procurement list (materials) live together — scientists
    // typically scan both in one pass when costing the experiment.
    { id: 'budget', label: 'Budget & Materials', icon: DollarSign },
    { id: 'timeline', label: 'Timeline', icon: Clock },
    { id: 'validation', label: 'Validation', icon: TrendingUp },
  ];

  const invalidate = () =>
    qc.invalidateQueries({ queryKey: ['protocol', protocolId] });

  return (
    <div className="max-w-7xl mx-auto">
      {/* Partial-failure banner: when one or more agent nodes failed, the
          protocol is still rendered (other nodes succeeded), but we tell the
          scientist which sections may be incomplete. */}
      {protocol.agent_errors && protocol.agent_errors.length > 0 && (
        <div className="flex gap-3 bg-amber-50 border border-amber-200 rounded-xl p-4 mb-6">
          <AlertTriangle className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-amber-800 mb-1">
              Partial generation — {protocol.agent_errors.length} agent
              {protocol.agent_errors.length > 1 ? 's' : ''} failed
            </p>
            <ul className="text-xs text-amber-700 space-y-0.5">
              {protocol.agent_errors.map((e, i) => (
                <li key={i} className="font-mono break-words">
                  • {e}
                </li>
              ))}
            </ul>
            <p className="text-xs text-amber-700/80 mt-2">
              The remaining sections were generated successfully — review them
              and re-run if needed.
            </p>
          </div>
        </div>
      )}

      {/* Two-column shell: sticky sidebar on lg+, full-width main on mobile. */}
      <div className="lg:grid lg:grid-cols-[280px_minmax(0,1fr)] lg:gap-8">
        <ProtocolSidebar
          items={navItems}
          activeTab={activeTab}
          onSelect={setActiveTab}
          backHref={`/workspace/${protocol.question_id}`}
        />

        <main className="min-w-0 pb-24 lg:pb-0">
          {/* Header */}
          <div className="flex items-start gap-4 mb-6 lg:mt-0">
            <Link
              to={`/workspace/${protocol.question_id}`}
              className="lg:hidden mt-1 text-slate-400 hover:text-slate-700 transition-colors"
              aria-label="Back to workspace"
            >
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                {protocol.domain && (
                  <span className="tag bg-brand-50 border border-brand-200 text-brand-700">
                    {protocol.domain}
                  </span>
                )}
                {derivedBudgetTotal != null && derivedBudgetTotal > 0 && (
                  <span className="tag bg-slate-100 text-slate-700 border border-slate-200">
                    Est. £{Math.round(derivedBudgetTotal).toLocaleString()}
                  </span>
                )}
                {derivedTotalWeeks && (
                  <span className="tag bg-slate-100 text-slate-700 border border-slate-200">
                    {derivedTotalWeeks} weeks
                  </span>
                )}
              </div>
              {protocol.overview && (
                <p className="mt-3 text-slate-700 text-sm leading-relaxed whitespace-pre-line">
                  {protocol.overview}
                </p>
              )}
              {protocol.hypothesis_restatement && (
                <p className="mt-2 text-slate-500 text-xs font-mono leading-relaxed break-words whitespace-pre-line">
                  H: {protocol.hypothesis_restatement}
                </p>
              )}
            </div>
          </div>

          {/* Animated tab content. AnimatePresence + key swap gives a
              clean fade-in + slide-up on every tab change. */}
          <AnimatePresence mode="wait">
            <motion.section
              key={activeTab}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              className="space-y-6"
            >
              {activeTab === 'protocol' && (
                <>
                  <ProtocolTab protocol={protocol} />
                  <SectionFeedbackPanel
                    protocolId={protocol.id}
                    section="protocol"
                    currentData={protocol.protocol}
                    onSaved={invalidate}
                  />
                </>
              )}
              {activeTab === 'budget' && (
                <>
                  <CostTable
                    rows={costRows}
                    includedRows={includedRows ?? new Set()}
                    onToggleRow={toggleRow}
                  />
                  <SectionFeedbackPanel
                    protocolId={protocol.id}
                    section="budget"
                    currentData={protocol.budget}
                    onSaved={invalidate}
                  />
                </>
              )}
              {activeTab === 'timeline' && (
                <>
                  <TimelineTab phases={protocol.timeline} />
                  <SectionFeedbackPanel
                    protocolId={protocol.id}
                    section="timeline"
                    currentData={protocol.timeline}
                    onSaved={invalidate}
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
                    onSaved={invalidate}
                  />
                </>
              )}

              {/* Feedback history sits inside the animated region so it
                  fades in alongside the active section. */}
              {protocol.feedback_history.length > 0 && (
                <FeedbackHistory entries={protocol.feedback_history} />
              )}
            </motion.section>
          </AnimatePresence>
        </main>
      </div>

      {/* Mobile bottom nav (lg breakpoint hides it). Stays fixed at bottom. */}
      <MobileBottomNav
        items={navItems}
        activeTab={activeTab}
        onSelect={setActiveTab}
      />
    </div>
  );
}

// ── Sidebar Navigation ────────────────────────────────────────────────────────

type NavItem = {
  id: Tab;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
};

function ProtocolSidebar({
  items,
  activeTab,
  onSelect,
  backHref,
}: {
  items: NavItem[];
  activeTab: Tab;
  onSelect: (id: Tab) => void;
  backHref: string;
}) {
  return (
    <aside
      // Desktop-only: width 280, sticky under the global header (h-14 = 56px).
      className="hidden lg:block w-[280px] shrink-0"
      aria-label="Protocol sections"
    >
      <div className="sticky top-20">
        <div className="rounded-2xl bg-slate-50/80 backdrop-blur-md border border-slate-200/70 p-3 shadow-sm">
          <Link
            to={backHref}
            className="flex items-center gap-2 px-3 py-2 mb-2 text-xs font-medium text-slate-500 hover:text-slate-900 transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to workspace
          </Link>

          <p className="px-3 pb-2 text-[10px] font-semibold tracking-[0.14em] uppercase text-slate-400">
            Sections
          </p>

          <nav className="flex flex-col gap-0.5">
            {items.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onSelect(item.id)}
                  className={clsx(
                    'relative flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors text-left',
                    isActive
                      ? 'text-slate-900'
                      : 'text-slate-500 hover:text-slate-900 hover:bg-white/60'
                  )}
                  aria-current={isActive ? 'page' : undefined}
                >
                  {/* Shared layoutId pill = animated background that
                      slides between active items. */}
                  {isActive && (
                    <motion.span
                      layoutId="sidebar-active-pill"
                      className="absolute inset-0 rounded-xl bg-white border border-slate-200 shadow-sm"
                      transition={{ type: 'spring', stiffness: 380, damping: 32 }}
                    />
                  )}
                  {/* Thick left-border accent on the active item. */}
                  {isActive && (
                    <motion.span
                      layoutId="sidebar-active-bar"
                      className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-slate-900"
                      transition={{ type: 'spring', stiffness: 380, damping: 32 }}
                    />
                  )}
                  <Icon className="relative w-4 h-4 shrink-0" />
                  <span className="relative truncate">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </div>
    </aside>
  );
}

// ── Mobile Bottom Navigation ──────────────────────────────────────────────────

function MobileBottomNav({
  items,
  activeTab,
  onSelect,
}: {
  items: NavItem[];
  activeTab: Tab;
  onSelect: (id: Tab) => void;
}) {
  return (
    <nav
      className="lg:hidden fixed bottom-0 inset-x-0 z-40 border-t border-slate-200 bg-white/85 backdrop-blur-md pb-[env(safe-area-inset-bottom)]"
      aria-label="Protocol sections"
    >
      <div className="grid grid-cols-4">
        {items.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          // Shorter label on small screens so 4 tabs always fit.
          const shortLabel =
            item.id === 'budget' ? 'Budget' : item.label;
          return (
            <button
              key={item.id}
              onClick={() => onSelect(item.id)}
              className={clsx(
                'relative flex flex-col items-center justify-center gap-1 py-2.5 text-[11px] font-medium transition-colors',
                isActive
                  ? 'text-slate-900'
                  : 'text-slate-500 hover:text-slate-900'
              )}
              aria-current={isActive ? 'page' : undefined}
            >
              {isActive && (
                <motion.span
                  layoutId="mobile-active-bar"
                  className="absolute top-0 left-4 right-4 h-[2px] rounded-full bg-slate-900"
                  transition={{ type: 'spring', stiffness: 380, damping: 32 }}
                />
              )}
              <Icon className="w-5 h-5" />
              <span className="leading-none">{shortLabel}</span>
            </button>
          );
        })}
      </div>
    </nav>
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
        <div className="flex gap-3 bg-amber-50 border border-amber-200 rounded-xl p-4">
          <ShieldAlert className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-amber-800 mb-1">Safety Precautions</p>
            <ul className="text-sm text-amber-800/80 space-y-1">
              {safety.map((s, i) => (
                <li key={i} className="flex gap-2">
                  <span className="text-amber-500">•</span> {s}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {steps.map((step) => (
        <ProtocolStepCard
          key={step.step_number}
          protocolId={protocol.id}
          step={step}
          phaseInfo={stepPhaseMap.get(step.step_number)}
        />
      ))}

      {protocol.protocol?.references_used && protocol.protocol.references_used.length > 0 && (
        <div className="phase-card">
          <p className="section-header flex items-center gap-2">
            <BookOpen className="w-3 h-3" /> Protocol References
          </p>
          <ul className="text-sm text-slate-600 space-y-1">
            {protocol.protocol.references_used.map((r, i) => (
              <li key={i} className="flex gap-2">
                <span className="text-slate-400">[{i + 1}]</span> {r}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ProtocolStepCard({
  protocolId,
  step,
  phaseInfo,
}: {
  protocolId: string;
  step: ProtocolStep;
  phaseInfo?: { start: number; end: number; phase: string };
}) {
  const [open, setOpen] = useState(true);
  const [editing, setEditing] = useState(false);

  // Prefer the timeline-derived range so this card agrees with the Timeline tab.
  const durationLabel = phaseInfo
    ? phaseInfo.start === phaseInfo.end
      ? `Wk ${phaseInfo.start}`
      : `Wk ${phaseInfo.start}–${phaseInfo.end}`
    : step.duration;

  return (
    <div className="phase-card">
      <div className="w-full flex items-start gap-3 text-left">
        <button
          onClick={() => setOpen((o) => !o)}
          className="flex items-start gap-3 flex-1 text-left"
        >
          <span className="w-6 h-6 rounded-md bg-slate-900 text-white text-xs font-bold flex items-center justify-center flex-shrink-0 mt-0.5">
            {step.step_number}
          </span>
          <div className="flex-1">
            <span className="font-medium text-slate-900 text-sm">{step.title}</span>
            {durationLabel && (
              <span className="ml-2 tag bg-slate-100 text-slate-700 border border-slate-200">{durationLabel}</span>
            )}
            {phaseInfo?.phase && (
              <span className="ml-1 text-xs text-slate-400">· {phaseInfo.phase}</span>
            )}
          </div>
        </button>
        <div className="flex items-center gap-1 flex-shrink-0">
          {!editing && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                setOpen(true);
                setEditing(true);
              }}
              title="Edit this step (your correction is saved as scientist feedback for future generations)"
              className="p-1 rounded-md text-slate-400 hover:text-slate-900 hover:bg-slate-100 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
            </button>
          )}
          <button
            onClick={() => setOpen((o) => !o)}
            className="p-1 rounded-md text-slate-400 hover:text-slate-700"
          >
            {open ? (
              <ChevronDown className="w-4 h-4" />
            ) : (
              <ChevronRight className="w-4 h-4" />
            )}
          </button>
        </div>
      </div>

      {open && !editing && (
        <div className="mt-3 ml-9 space-y-3">
          <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-line">
            {step.description}
          </p>

          {step.materials_needed.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 mb-1">Materials needed</p>
              <div className="flex flex-wrap gap-1.5">
                {step.materials_needed.map((m) => (
                  <span key={m} className="tag bg-slate-100 text-slate-700 border border-slate-200">{m}</span>
                ))}
              </div>
            </div>
          )}

          {step.critical_notes.length > 0 && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-2.5">
              <p className="text-xs font-medium text-red-700 mb-1">Critical Notes</p>
              {step.critical_notes.map((n, i) => (
                <p key={i} className="text-xs text-red-700/90 flex gap-2">
                  <span className="text-red-500">!</span> {n}
                </p>
              ))}
            </div>
          )}

          {step.expected_outcome && (
            <p className="text-xs text-emerald-700 flex gap-2">
              <CheckCircle2 className="w-3 h-3 mt-0.5 flex-shrink-0" />
              {step.expected_outcome}
            </p>
          )}
        </div>
      )}

      {open && editing && (
        <div className="mt-3 ml-9">
          <StepEditor
            protocolId={protocolId}
            step={step}
            onCancel={() => setEditing(false)}
            onSaved={() => setEditing(false)}
          />
        </div>
      )}
    </div>
  );
}

// ── Inline step editor — saves to backend and feeds the learning loop ────────
//
// On save we call PATCH /protocols/{id}/step/{step_number} with the edited
// fields plus a mandatory `change_reason`. The backend persists the
// before/after diff via FeedbackService so the next time a similar protocol
// is generated, the biologist agent sees this scientist correction as a
// few-shot example in its prompt context.

interface StepEditorProps {
  protocolId: string;
  step: ProtocolStep;
  onCancel: () => void;
  onSaved: () => void;
}

function StepEditor({ protocolId, step, onCancel, onSaved }: StepEditorProps) {
  const [title, setTitle] = useState(step.title);
  const [description, setDescription] = useState(step.description);
  const [duration, setDuration] = useState(step.duration ?? '');
  const [materials, setMaterials] = useState((step.materials_needed ?? []).join('\n'));
  const [criticalNotes, setCriticalNotes] = useState(
    (step.critical_notes ?? []).join('\n'),
  );
  const [expectedOutcome, setExpectedOutcome] = useState(step.expected_outcome ?? '');
  const [reason, setReason] = useState('');
  const [rating, setRating] = useState(0);
  const [hovered, setHovered] = useState(0);
  const [saved, setSaved] = useState(false);

  const queryClient = useQueryClient();

  // Build a partial patch — only fields the scientist actually changed are
  // sent. Empty strings → omitted (we don't want to clobber a value with "").
  const buildPatch = () => {
    const patch: Record<string, unknown> = { change_reason: reason.trim() };
    if (rating > 0) patch.rating = rating;
    if (title.trim() && title !== step.title) patch.title = title.trim();
    if (description.trim() && description !== step.description) {
      patch.description = description.trim();
    }
    if (duration !== (step.duration ?? '')) {
      patch.duration = duration.trim() || null;
    }
    const newMaterials = materials
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    if (JSON.stringify(newMaterials) !== JSON.stringify(step.materials_needed ?? [])) {
      patch.materials_needed = newMaterials;
    }
    const newCritical = criticalNotes
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    if (JSON.stringify(newCritical) !== JSON.stringify(step.critical_notes ?? [])) {
      patch.critical_notes = newCritical;
    }
    if (expectedOutcome !== (step.expected_outcome ?? '')) {
      patch.expected_outcome = expectedOutcome.trim() || null;
    }
    return patch;
  };

  const mutation = useMutation({
    mutationFn: () =>
      protocolsApi.updateStep(protocolId, step.step_number, buildPatch() as never),
    onSuccess: () => {
      setSaved(true);
      queryClient.invalidateQueries({ queryKey: ['protocol', protocolId] });
      setTimeout(() => onSaved(), 900);
    },
  });

  // Disable Save until there's a reason AND at least one field actually changed.
  const patchPreview = buildPatch();
  const hasChange =
    Object.keys(patchPreview).filter((k) => k !== 'change_reason' && k !== 'rating')
      .length > 0;
  const canSave = reason.trim().length >= 3 && hasChange && !mutation.isPending;

  const starLabels = ['', 'Poor', 'Fair', 'Good', 'Very good', 'Excellent'];

  return (
    <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-slate-900">
          Edit step {step.step_number}
        </p>
        <button
          onClick={onCancel}
          className="text-slate-400 hover:text-slate-700"
          title="Discard changes"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="sm:col-span-2">
          <label className="text-xs text-slate-500 block mb-1">Title</label>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="input-field text-sm"
          />
        </div>
        <div>
          <label className="text-xs text-slate-500 block mb-1">Duration</label>
          <input
            type="text"
            value={duration}
            onChange={(e) => setDuration(e.target.value)}
            placeholder="e.g. 3 days, 2 weeks"
            className="input-field text-sm"
          />
        </div>
      </div>

      <div>
        <label className="text-xs text-slate-500 block mb-1">Description</label>
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          rows={4}
          className="input-field text-sm resize-y leading-relaxed"
        />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="text-xs text-slate-500 block mb-1">
            Materials needed{' '}
            <span className="text-slate-400">(one per line)</span>
          </label>
          <textarea
            value={materials}
            onChange={(e) => setMaterials(e.target.value)}
            rows={4}
            className="input-field text-sm resize-y font-mono"
          />
        </div>
        <div>
          <label className="text-xs text-slate-500 block mb-1">
            Critical notes{' '}
            <span className="text-slate-400">(one per line)</span>
          </label>
          <textarea
            value={criticalNotes}
            onChange={(e) => setCriticalNotes(e.target.value)}
            rows={4}
            className="input-field text-sm resize-y"
          />
        </div>
      </div>

      <div>
        <label className="text-xs text-slate-500 block mb-1">Expected outcome</label>
        <input
          type="text"
          value={expectedOutcome}
          onChange={(e) => setExpectedOutcome(e.target.value)}
          className="input-field text-sm"
        />
      </div>

      <div className="border-t border-slate-200 pt-4 space-y-3">
        <div>
          <label className="text-xs text-slate-500 block mb-1.5">
            Why did you change this step?{' '}
            <span className="text-red-600">*</span>
          </label>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={2}
            placeholder="e.g. Dose should be 10 mg/kg not 5 — 5 mg/kg is sub-therapeutic in C57BL/6 mice."
            className="input-field text-sm resize-none"
          />
          <p className="text-xs text-slate-400 mt-1">
            This reason is stored as scientist feedback and re-injected into
            the next protocol generation as a few-shot example.
          </p>
        </div>

        <div>
          <p className="text-xs text-slate-500 mb-1.5">
            How good was the original AI step? (optional)
          </p>
          <div className="flex items-center gap-1.5">
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                onMouseEnter={() => setHovered(n)}
                onMouseLeave={() => setHovered(0)}
                onClick={() => setRating(n === rating ? 0 : n)}
                className="focus:outline-none"
                title={starLabels[n]}
              >
                <Star
                  className={clsx(
                    'w-5 h-5 transition-colors',
                    n <= (hovered || rating)
                      ? 'text-amber-500 fill-amber-500'
                      : 'text-slate-300',
                  )}
                />
              </button>
            ))}
            {(hovered || rating) > 0 && (
              <span className="text-xs text-slate-600 ml-2">
                {starLabels[hovered || rating]}
              </span>
            )}
          </div>
        </div>
      </div>

      {mutation.isError && (
        <p className="text-xs text-red-600">
          {(mutation.error as Error).message}
        </p>
      )}

      <div className="flex items-center justify-end gap-2 pt-1">
        {saved ? (
          <span className="flex items-center gap-1.5 text-sm text-emerald-700">
            <CheckCircle2 className="w-4 h-4" /> Saved — feedback recorded
          </span>
        ) : (
          <>
            <button
              onClick={onCancel}
              className="btn-secondary text-sm py-1.5"
              disabled={mutation.isPending}
            >
              Cancel
            </button>
            <button
              onClick={() => mutation.mutate()}
              disabled={!canSave}
              className="btn-primary text-sm py-1.5 inline-flex items-center gap-1.5"
            >
              <Save className="w-3.5 h-3.5" />
              {mutation.isPending ? 'Saving…' : 'Save changes'}
            </button>
          </>
        )}
      </div>
    </div>
  );
}

// ── Tab: Budget & Materials — single unified cost table ──────────────────────
//
// One professional table that combines per-item materials (with catalog #s
// and suppliers) and the rolled-up budget categories (personnel, animals,
// equipment, etc.) into a single view, grouped by category. Avoids
// double-counting by hiding budget lines whose category overlaps with the
// materials list (Reagents/Materials/Consumables). The grand total comes from
// the materials' total prices plus the non-overlapping budget lines.

const MATERIAL_BUDGET_CATEGORIES = new Set([
  'Reagents',
  'Materials',
  'Consumables',
  'Reagents & Consumables',
]);

// Heuristic fallback for protocols generated before the LLM started emitting
// `requirement`. Anything matching these signals is treated as "optional"
// (default OFF); everything else falls back to "must" (default ON).
const OPTIONAL_KEYWORDS = [
  'spectrometer',
  'spectrophotometer',
  'fluorospectrometer',
  'fluorometer',
  'luminometer',
  'microscope',
  'centrifuge',
  'incubator',
  'plate reader',
  'sequencer',
  'cytometer',
  'pcr machine',
  'thermocycler',
  'sonicator',
  'shaker',
  'autoclave',
  'gel imager',
  'gel doc',
  'analyzer',
  'electroporator',
  'rheometer',
  'imaging system',
];

function inferRequirement(row: CostRow): Requirement {
  if (row.requirement === 'optional' || row.requirement === 'must') {
    return row.requirement;
  }
  const cat = row.category.toLowerCase();
  if (cat.includes('equipment') || cat.includes('instrument')) return 'optional';
  const item = row.item.toLowerCase();
  if (OPTIONAL_KEYWORDS.some((k) => item.includes(k))) return 'optional';
  if (row.quantity && row.quantity.toLowerCase().includes('rental')) return 'optional';
  return 'must';
}

// Default-on/off rule: "must" rows are checked by default, "optional" rows
// start unchecked (the user opts each one in from the table).
function rowDefaultIncluded(row: CostRow): boolean {
  return inferRequirement(row) === 'must';
}

interface CostRow {
  category: string;
  item: string;
  catalog: string | null;
  supplier: string | null;
  url: string | null;
  quantity: string;
  unitCost: number | null;
  total: number | null;
  notes: string | null;
  requirement?: Requirement;
}

// Pure helper: build the table's flat row list from materials + budget.
// Lives outside the component so ProtocolPage can also use it (to compute
// the live "Estimated total" badge in the header).
export function buildCostRows(
  materials: MaterialItem[],
  budget: BudgetLine[],
): CostRow[] {
  return [
    ...materials.map<CostRow>((m) => ({
      category: 'Reagents & Materials',
      item: m.name,
      catalog: m.catalog_number,
      supplier: m.supplier,
      url: m.url,
      quantity: m.quantity,
      unitCost: m.unit_price,
      total: m.total_price,
      notes: cleanMaterialNote(m.notes),
      requirement: m.requirement,
    })),
    ...budget
      .filter((b) => !MATERIAL_BUDGET_CATEGORIES.has(b.category))
      .map<CostRow>((b) => ({
        category: b.category,
        item: b.description,
        catalog: null,
        supplier: null,
        url: null,
        quantity: `${b.quantity} ${b.unit}`.trim(),
        unitCost: b.unit_cost,
        total: b.total_cost,
        notes: b.notes,
        requirement: b.requirement,
      })),
  ];
}

function CostTable({
  rows,
  includedRows,
  onToggleRow,
}: {
  rows: CostRow[];
  includedRows: Set<number>;
  onToggleRow: (idx: number) => void;
}) {
  // Group rows by category, preserving each row's original index so
  // checkbox state can be addressed by a stable key across renders.
  const byCategory = new Map<string, { row: CostRow; idx: number }[]>();
  rows.forEach((r, idx) => {
    const list = byCategory.get(r.category) ?? [];
    list.push({ row: r, idx });
    byCategory.set(r.category, list);
  });

  const grandTotal = rows.reduce(
    (s, r, idx) => s + (includedRows.has(idx) ? r.total ?? 0 : 0),
    0,
  );

  if (rows.length === 0) {
    return (
      <div className="phase-card text-center text-sm text-slate-500 py-10">
        No cost data available for this protocol.
      </div>
    );
  }

  return (
    <div className="phase-card overflow-hidden !p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50">
                <Th className="text-left">Item</Th>
                <Th className="text-left">Catalog #</Th>
                <Th className="text-left">Supplier</Th>
                <Th className="text-left">Quantity</Th>
                <Th className="text-right">Unit cost</Th>
                <Th className="text-right">Total</Th>
              </tr>
            </thead>
            <tbody>
              {Array.from(byCategory.entries()).map(([category, catRows]) => {
                const categorySubtotal = catRows.reduce(
                  (s, { row, idx }) =>
                    s + (includedRows.has(idx) ? row.total ?? 0 : 0),
                  0,
                );
                return (
                  <CategoryGroup
                    key={category}
                    category={category}
                    rows={catRows}
                    subtotal={categorySubtotal}
                    includedRows={includedRows}
                    onToggleRow={onToggleRow}
                  />
                );
              })}
              <tr className="border-t-2 border-slate-300 bg-slate-50">
                <td
                  colSpan={5}
                  className="py-3 px-3 text-right text-xs uppercase tracking-wider text-slate-500 font-medium"
                >
                  Estimated total
                </td>
                <td className="py-3 px-3 text-right font-semibold text-slate-900 tabular-nums">
                  £{grandTotal.toLocaleString(undefined, {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
  );
}

function CategoryGroup({
  category,
  rows,
  subtotal,
  includedRows,
  onToggleRow,
}: {
  category: string;
  rows: { row: CostRow; idx: number }[];
  subtotal: number;
  includedRows: Set<number>;
  onToggleRow: (idx: number) => void;
}) {
  return (
    <>
      <tr className="bg-slate-50 border-t border-slate-200">
        <td
          colSpan={5}
          className="py-2 px-3 text-xs uppercase tracking-wider text-slate-500 font-medium"
        >
          {category}
        </td>
        <td className="py-2 px-3 text-right text-xs text-slate-500 tabular-nums">
          £{subtotal.toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          })}
        </td>
      </tr>
      {rows.map(({ row: r, idx }) => {
        const requirement = inferRequirement(r);
        const included = includedRows.has(idx);
        const isOptional = requirement === 'optional';
        return (
          <tr
            key={`${category}-${idx}`}
            className={clsx(
              'border-t border-slate-100 hover:bg-slate-50 transition-colors',
              !included && 'bg-slate-50/40',
            )}
          >
            <td className="py-2.5 px-3 align-top">
              <div className="flex items-start gap-2">
                <label
                  className="mt-0.5 inline-flex items-center cursor-pointer"
                  title={
                    included
                      ? 'Included in total — click to exclude'
                      : 'Excluded from total — click to add'
                  }
                >
                  <input
                    type="checkbox"
                    checked={included}
                    onChange={() => onToggleRow(idx)}
                    className="w-3.5 h-3.5 rounded border-slate-300 text-slate-900 focus:ring-1 focus:ring-slate-900 cursor-pointer"
                    aria-label={`Include ${r.item} in total`}
                  />
                </label>
                <div className="min-w-0">
                  <div
                    className={clsx(
                      'font-medium leading-snug',
                      included ? 'text-slate-900' : 'text-slate-500',
                    )}
                  >
                    {r.item}
                    <span
                      className={clsx(
                        'ml-2 inline-block text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded border align-middle',
                        isOptional
                          ? included
                            ? 'border-amber-300 text-amber-700 bg-amber-50'
                            : 'border-slate-200 text-slate-400 bg-slate-50'
                          : 'border-slate-300 text-slate-600 bg-white',
                      )}
                    >
                      {isOptional ? 'Optional' : 'Required'}
                    </span>
                  </div>
                  {r.notes && (
                    <div className="text-xs text-slate-500 mt-0.5 leading-snug">
                      {r.notes}
                    </div>
                  )}
                </div>
              </div>
            </td>
            <td className="py-2.5 px-3 align-top">
              {r.catalog ? (
                r.url ? (
                  <a
                    href={r.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-mono text-brand-600 hover:text-brand-700 text-xs"
                  >
                    {r.catalog}
                  </a>
                ) : (
                  <span className="font-mono text-slate-700 text-xs">{r.catalog}</span>
                )
              ) : (
                <span className="text-slate-300">—</span>
              )}
            </td>
            <td className="py-2.5 px-3 align-top text-slate-600 text-xs">
              {r.supplier ?? <span className="text-slate-300">—</span>}
            </td>
            <td className="py-2.5 px-3 align-top text-slate-600 text-xs whitespace-nowrap">
              {r.quantity || <span className="text-slate-300">—</span>}
            </td>
            <td className="py-2.5 px-3 align-top text-right text-slate-600 text-xs tabular-nums whitespace-nowrap">
              {r.unitCost != null ? `£${r.unitCost.toFixed(2)}` : <span className="text-slate-300">—</span>}
            </td>
            <td
              className={clsx(
                'py-2.5 px-3 align-top text-right tabular-nums whitespace-nowrap',
                included ? 'text-slate-900' : 'text-slate-400 line-through',
              )}
            >
              {r.total != null ? `£${r.total.toFixed(2)}` : <span className="text-slate-300">—</span>}
            </td>
          </tr>
        );
      })}
    </>
  );
}

function Th({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <th
      className={clsx(
        'py-2.5 px-3 text-slate-500 font-medium text-xs uppercase tracking-wider',
        className,
      )}
    >
      {children}
    </th>
  );
}

// Strips the legacy verification prefixes/suffixes that older protocols may
// have stored in the materials notes, so the table itself stays clean.
function cleanMaterialNote(note: string | null): string | null {
  if (!note) return null;
  const cleaned = note
    .replace(/^\[Web-verified\]\s*/i, '')
    .replace(/[⚠✓]\s*Catalog # from AI training data — verify at supplier before ordering\.?\s*/gi, '')
    .replace(/[⚠✓]/g, '')
    .trim();
  return cleaned.length > 0 ? cleaned : null;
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
              <span className="w-6 h-6 rounded-md bg-slate-900 text-white text-xs font-bold flex items-center justify-center flex-shrink-0">
                {phase.phase_number}
              </span>
              <div className="flex-1">
                <span className="font-medium text-slate-900">{phase.name}</span>
                <span className="ml-2 tag bg-slate-100 text-slate-700 border border-slate-200">{phase.duration}</span>
                <span className="ml-1 text-xs text-slate-400">
                  Wk {phase.start_week}–{phase.end_week}
                </span>
              </div>
            </div>

            {/* Gantt bar */}
            <div className="relative h-2 bg-slate-100 rounded-full mb-3">
              <div
                className="absolute top-0 h-full bg-slate-900 rounded-full"
                style={{ left: `${startPct}%`, width: `${widthPct}%` }}
              />
            </div>

            <div className="grid grid-cols-2 gap-4 text-sm">
              {phase.tasks.length > 0 && (
                <div>
                  <p className="text-xs text-slate-500 mb-1">Tasks</p>
                  <ul className="space-y-1">
                    {phase.tasks.map((t, i) => (
                      <li key={i} className="text-slate-700 flex gap-2 text-xs">
                        <span className="text-slate-400">•</span> {t}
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
                      <li key={i} className="text-emerald-700 flex gap-2 text-xs">
                        <CheckCircle2 className="w-3 h-3 mt-0.5 flex-shrink-0" /> {d}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {phase.dependencies.length > 0 && (
              <p className="text-xs text-slate-400 mt-2">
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
          <h3 className="font-medium text-slate-900">{m.metric_name}</h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <p className="text-xs text-slate-500 mb-1">Method</p>
              <p className="text-slate-700">{m.method}</p>
            </div>
            {m.statistical_test && (
              <div>
                <p className="text-xs text-slate-500 mb-1">Statistical Test</p>
                <p className="text-slate-700">{m.statistical_test}</p>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3 text-sm">
              <p className="text-xs text-emerald-700 mb-1 font-medium uppercase tracking-wider">Success</p>
              <p className="text-emerald-800">{m.success_threshold}</p>
            </div>
            <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm">
              <p className="text-xs text-red-700 mb-1 font-medium uppercase tracking-wider">Failure</p>
              <p className="text-red-800">{m.failure_threshold}</p>
            </div>
          </div>

          {m.sample_size_justification && (
            <div className="text-xs text-slate-500">
              <span className="text-slate-400">Sample size: </span>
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
          <span className="font-medium text-slate-700 text-sm">
            Change History ({entries.length})
          </span>
        </div>
        {open ? (
          <ChevronDown className="w-4 h-4 text-slate-400" />
        ) : (
          <ChevronRight className="w-4 h-4 text-slate-400" />
        )}
      </button>

      {open && (
        <div className="mt-4 space-y-2">
          {entries.map((e, i) => (
            <div
              key={i}
              className="bg-slate-50 rounded-lg p-3 text-sm border border-slate-200"
            >
              <div className="flex items-center gap-2 mb-1">
                <span className="tag bg-slate-200 text-slate-700 capitalize">
                  {e.section}
                </span>
                <span className="text-xs text-slate-400">
                  {new Date(e.created_at).toLocaleDateString()}
                </span>
              </div>
              <p className="text-slate-700">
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
    agent: 'Designer',
    role: 'Protocol design',
    activity: 'Drafting workflow steps grounded in published methods',
    icon: <FlaskConical className="w-4 h-4" />,
    weightSec: 14,
  },
  {
    id: 'chemist',
    agent: 'Sourcing',
    role: 'Materials sourcing',
    activity: 'Resolving items to live catalog numbers and prices',
    icon: <Beaker className="w-4 h-4" />,
    weightSec: 16,
  },
  {
    id: 'timeline',
    agent: 'Scheduler',
    role: 'Scheduling',
    activity: 'Sequencing phases, tasks and milestones',
    icon: <Clock className="w-4 h-4" />,
    weightSec: 7,
  },
  {
    id: 'budget',
    agent: 'Estimator',
    role: 'Cost estimation',
    activity: 'Building line-item budget across categories',
    icon: <DollarSign className="w-4 h-4" />,
    weightSec: 7,
  },
  {
    id: 'validator',
    agent: 'Validator',
    role: 'Quality control',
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

  return (
    <div className="phase-card animate-fade-in">
      {/* Header */}
      <div className="flex items-start gap-3 mb-5">
        <div className="flex items-center gap-3 min-w-0">
          <div className="relative w-10 h-10 flex-shrink-0">
            <div className="absolute inset-0 rounded-full bg-slate-200 animate-ping" />
            <div className="absolute inset-0 rounded-full bg-slate-900 flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
          </div>
          <div className="min-w-0">
            <h2 className="font-semibold text-slate-900 tracking-tight">
              Generating your protocol
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Multi-agent pipeline · runs sequentially
            </p>
          </div>
        </div>
      </div>

      {/* Overall progress bar */}
      <div className="relative h-1.5 bg-slate-100 rounded-full overflow-hidden mb-6">
        <div
          className="absolute inset-y-0 left-0 bg-slate-900 rounded-full transition-all duration-700 ease-out"
          style={{ width: `${overallPct}%` }}
        />
        {/* Shimmer overlay for liveness */}
        <div
          className="absolute inset-y-0 w-24 bg-gradient-to-r from-transparent via-white/40 to-transparent animate-shimmer"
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

      <p className="text-xs text-slate-400 mt-6 text-center">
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
        status === 'done' && 'bg-emerald-50 border-emerald-200',
        status === 'active' && 'bg-slate-50 border-slate-300',
        status === 'pending' && 'bg-white border-slate-200 opacity-60',
      )}
    >
      <div
        className={clsx(
          'w-7 h-7 rounded-md flex items-center justify-center flex-shrink-0 mt-0.5 border transition-colors',
          status === 'done' && 'bg-emerald-100 border-emerald-200 text-emerald-700',
          status === 'active' && 'bg-slate-900 border-slate-900 text-white',
          status === 'pending' && 'bg-white border-slate-200 text-slate-400',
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
              status === 'done' && 'text-emerald-800',
              status === 'active' && 'text-slate-900',
              status === 'pending' && 'text-slate-500',
            )}
          >
            {stage.agent}
          </span>
          <span className="text-[10px] uppercase tracking-wider text-slate-400">
            {stage.role}
          </span>
        </div>
        <p
          className={clsx(
            'text-xs mt-0.5 leading-relaxed transition-colors',
            status === 'done' && 'text-emerald-700/80',
            status === 'active' && 'text-slate-700',
            status === 'pending' && 'text-slate-400',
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
