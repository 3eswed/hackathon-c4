/**
 * SectionFeedbackPanel — appears at the bottom of every protocol tab.
 * Lets scientists rate (1–5 stars) and annotate the AI-generated content,
 * feeding the learning loop.
 */
import { useMutation } from '@tanstack/react-query';
import { clsx } from 'clsx';
import { CheckCircle2, MessageSquarePlus, Star, X } from 'lucide-react';
import { useState } from 'react';
import { protocolsApi } from '../api/client';
import type { ProtocolUpdateSection } from '../types/api';

interface Props {
  protocolId: string;
  section: ProtocolUpdateSection['section'];
  currentData: unknown;
  onSaved: () => void;
}

export default function SectionFeedbackPanel({ protocolId, section, currentData, onSaved }: Props) {
  const [open, setOpen] = useState(false);
  const [rating, setRating] = useState<number>(0);
  const [hovered, setHovered] = useState<number>(0);
  const [reason, setReason] = useState('');
  const [saved, setSaved] = useState(false);

  const mutation = useMutation({
    mutationFn: () =>
      protocolsApi.updateSection(protocolId, {
        section,
        data: currentData,
        change_reason: reason,
        rating: rating || undefined,
      }),
    onSuccess: () => {
      setSaved(true);
      setTimeout(() => {
        setOpen(false);
        setSaved(false);
        setRating(0);
        setReason('');
        onSaved();
      }, 1200);
    },
  });

  const starLabel = ['', 'Poor', 'Fair', 'Good', 'Very good', 'Excellent'];

  if (!open) {
    return (
      <div className="mt-6 pt-4 border-t border-slate-800/60 flex items-center justify-between gap-3">
        <span className="text-xs text-slate-600">
          Rate or annotate the <span className="text-slate-400 capitalize">{section}</span>
          {' '}to improve future generations
        </span>
        <button
          onClick={() => setOpen(true)}
          className="btn-ghost flex items-center gap-1.5 text-xs whitespace-nowrap"
        >
          <MessageSquarePlus className="w-3.5 h-3.5" />
          Annotate {section}
        </button>
      </div>
    );
  }

  return (
    <div className="mt-6 pt-4 border-t border-slate-700/60">
      <div className="bg-slate-800/40 border border-slate-700/50 rounded-xl p-4 space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <span className="text-sm font-medium text-slate-300 capitalize">
            Rate &amp; annotate — {section}
          </span>
          <button onClick={() => setOpen(false)} className="text-slate-500 hover:text-slate-300">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Star rating */}
        <div>
          <p className="text-xs text-slate-500 mb-2">
            How good was the AI-generated {section}?
          </p>
          <div className="flex items-center gap-1.5">
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                onMouseEnter={() => setHovered(n)}
                onMouseLeave={() => setHovered(0)}
                onClick={() => setRating(n)}
                className="focus:outline-none"
              >
                <Star
                  className={clsx(
                    'w-6 h-6 transition-colors',
                    n <= (hovered || rating)
                      ? 'text-amber-400 fill-amber-400'
                      : 'text-slate-600'
                  )}
                />
              </button>
            ))}
            {(hovered || rating) > 0 && (
              <span className="text-xs text-slate-400 ml-2">
                {starLabel[hovered || rating]}
              </span>
            )}
          </div>
        </div>

        {/* Annotation / correction reason */}
        <div>
          <label className="text-xs text-slate-500 block mb-1.5">
            Corrections or comments (will guide future plan generation)
          </label>
          <textarea
            className="input-field text-sm resize-none"
            rows={3}
            placeholder={`What was wrong or could be improved in the ${section}? e.g. "The timeline underestimates IACUC approval — allow 6–8 weeks, not 2."`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </div>

        {/* Save */}
        <div className="flex items-center justify-between">
          {mutation.isError && (
            <p className="text-xs text-red-400">
              {(mutation.error as Error).message}
            </p>
          )}
          <div className="ml-auto flex items-center gap-2">
            {saved ? (
              <span className="flex items-center gap-1.5 text-sm text-emerald-400">
                <CheckCircle2 className="w-4 h-4" /> Saved — thank you!
              </span>
            ) : (
              <button
                onClick={() => mutation.mutate()}
                disabled={(!rating && !reason.trim()) || mutation.isPending}
                className="btn-primary text-sm py-1.5"
              >
                {mutation.isPending ? 'Saving...' : 'Save feedback'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
