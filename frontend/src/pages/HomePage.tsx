import { useMutation } from '@tanstack/react-query';
import { ArrowRight, FlaskConical, Microscope, Zap } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { questionsApi } from '../api/client';

const EXAMPLE_HYPOTHESES = [
  'Supplementing C57BL/6 mice with Lactobacillus rhamnosus GG for 4 weeks will reduce intestinal permeability by at least 30% compared to controls, measured by FITC-dextran assay, due to upregulation of tight junction proteins claudin-1 and occludin.',
  'Treatment of MCF-7 breast cancer cells with 10 µM curcumin for 48h will induce apoptosis in >40% of cells via Bcl-2 downregulation, measured by Annexin V/PI flow cytometry.',
  'CRISPR-Cas9 knockout of the PCSK9 gene in HepG2 cells will reduce LDL receptor degradation by 60%, measured by western blot and flow cytometry after 72h incubation with LDL.',
];

export default function HomePage() {
  const navigate = useNavigate();
  const [text, setText] = useState('');

  const mutation = useMutation({
    mutationFn: questionsApi.create,
    onSuccess: (data) => {
      navigate(`/workspace/${data.id}`);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (text.trim().length < 20) return;
    mutation.mutate({ text: text.trim() });
  };

  return (
    <div className="max-w-3xl mx-auto">
      {/* Hero */}
      <div className="text-center mb-12 pt-4">
        <div className="inline-flex items-center gap-2 bg-brand-950 border border-brand-800 rounded-full px-4 py-1.5 text-xs text-brand-300 mb-6">
          <Zap className="w-3 h-3" />
          Multi-agent AI protocol generation
        </div>
        <h1 className="text-4xl font-bold text-slate-50 tracking-tight mb-4">
          From hypothesis to{' '}
          <span className="text-brand-400">experiment-ready</span>
          <br />
          protocol in minutes
        </h1>
        <p className="text-slate-400 text-lg leading-relaxed">
          Describe your scientific hypothesis in plain language. Our AI analyses it,
          checks for prior art, then generates a complete protocol — with materials,
          budget, and timeline your lab can start on Monday.
        </p>
      </div>

      {/* Input */}
      <form onSubmit={handleSubmit} className="phase-card mb-6">
        <div className="flex items-center gap-2 mb-4">
          <div className="w-6 h-6 rounded-md bg-brand-600 flex items-center justify-center flex-shrink-0">
            <FlaskConical className="w-3.5 h-3.5 text-white" />
          </div>
          <span className="text-sm font-medium text-slate-300">
            Enter your scientific hypothesis
          </span>
        </div>

        <textarea
          className="input-field resize-none text-sm leading-relaxed mb-4"
          rows={5}
          placeholder="Describe your experimental hypothesis clearly: include the subject/model, intervention, expected outcome, and measurement method..."
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={mutation.isPending}
        />

        <div className="flex items-center justify-between">
          <span className="text-xs text-slate-600">
            {text.length} chars{text.length < 20 && text.length > 0 && ' (min 20)'}
          </span>
          <button
            type="submit"
            disabled={text.trim().length < 20 || mutation.isPending}
            className="btn-primary flex items-center gap-2"
          >
            {mutation.isPending ? (
              <>
                <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                Analyzing...
              </>
            ) : (
              <>
                Analyze & Start
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </div>

        {mutation.isError && (
          <p className="mt-3 text-sm text-red-400">
            {(mutation.error as Error).message}
          </p>
        )}
      </form>

      {/* Examples */}
      <div>
        <p className="section-header">Example hypotheses</p>
        <div className="space-y-2">
          {EXAMPLE_HYPOTHESES.map((hyp, i) => (
            <button
              key={i}
              onClick={() => setText(hyp)}
              className="w-full text-left phase-card hover:border-slate-700 transition-colors group"
            >
              <div className="flex gap-3">
                <Microscope className="w-4 h-4 text-slate-500 mt-0.5 flex-shrink-0 group-hover:text-brand-400 transition-colors" />
                <p className="text-sm text-slate-400 group-hover:text-slate-300 transition-colors leading-relaxed">
                  {hyp}
                </p>
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Feature highlights */}
      <div className="grid grid-cols-3 gap-4 mt-10">
        {[
          { label: 'Literature QC', desc: 'Novelty signal + 1-3 references' },
          { label: 'Multi-agent AI', desc: 'Biologist, Chemist, Statistician' },
          { label: 'Full protocol', desc: 'Steps, materials, budget, timeline' },
        ].map((f) => (
          <div key={f.label} className="text-center p-4 rounded-lg bg-slate-900/50 border border-slate-800/50">
            <div className="text-sm font-medium text-slate-300 mb-1">{f.label}</div>
            <div className="text-xs text-slate-500">{f.desc}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
