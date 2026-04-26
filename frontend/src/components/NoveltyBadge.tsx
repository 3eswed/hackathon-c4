import { clsx } from 'clsx';
import { AlertTriangle, CheckCircle2, XCircle } from 'lucide-react';
import type { NoveltySignal } from '../types/api';

interface Props {
  signal: NoveltySignal;
  large?: boolean;
}

const config: Record<NoveltySignal, { label: string; icon: React.ReactNode; cls: string }> = {
  not_found: {
    label: 'Novel — Not Found',
    icon: <CheckCircle2 className="w-4 h-4" />,
    cls: 'bg-emerald-50 border-emerald-200 text-emerald-700',
  },
  similar_work_exists: {
    label: 'Similar Work Exists',
    icon: <AlertTriangle className="w-4 h-4" />,
    cls: 'bg-amber-50 border-amber-200 text-amber-700',
  },
  exact_match_found: {
    label: 'Exact Match Found',
    icon: <XCircle className="w-4 h-4" />,
    cls: 'bg-red-50 border-red-200 text-red-700',
  },
};

export default function NoveltyBadge({ signal, large = false }: Props) {
  const { label, icon, cls } = config[signal];
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 border rounded-lg font-medium',
        large ? 'px-4 py-2 text-sm' : 'px-2.5 py-1 text-xs',
        cls
      )}
    >
      {icon}
      {label}
    </span>
  );
}
