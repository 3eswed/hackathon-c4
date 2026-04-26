// Auto-mirrored from backend OpenAPI schemas — keep in sync with backend/app/schemas/

export interface QuestionCreate {
  text: string;
}

export interface QuestionAnalysis {
  domain: string;
  subdomain: string;
  organism_or_subject: string | null;
  intervention: string;
  measurement: string;
  expected_outcome: string;
  key_variables: string[];
  keywords: string[];
  techniques: string[];
  complexity_score: number;
  safety_flags: string[];
}

export interface QuestionResponse {
  id: string;
  text: string;
  analysis: QuestionAnalysis;
  status: 'analyzing' | 'analyzed' | 'error';
  created_at: string;
  updated_at: string;
}

export type NoveltySignal = 'not_found' | 'similar_work_exists' | 'exact_match_found';

export interface Reference {
  title: string;
  authors: string[];
  year: number | null;
  abstract: string | null;
  url: string | null;
  source: string;
  relevance_score: number;
  similarity_type: string;
}

export interface SearchResponse {
  id: string;
  question_id: string;
  novelty_signal: NoveltySignal;
  novelty_explanation: string;
  references: Reference[];
  search_duration_ms: number;
  created_at: string;
  cached: boolean;
}

export interface ProtocolStep {
  step_number: number;
  title: string;
  description: string;
  duration: string | null;
  materials_needed: string[];
  critical_notes: string[];
  expected_outcome: string | null;
}

// "must" → essential; included in the cost total by default.
// "optional" → nice-to-have / lab probably owns it; excluded by default
// (the user opts it in from the Budget & Materials tab).
export type Requirement = 'must' | 'optional';

export interface MaterialItem {
  name: string;
  catalog_number: string | null;
  supplier: string | null;
  quantity: string;
  unit_price: number | null;
  total_price: number | null;
  notes: string | null;
  url: string | null;
  requirement?: Requirement;
}

export interface BudgetLine {
  category: string;
  description: string;
  quantity: number;
  unit: string;
  unit_cost: number;
  total_cost: number;
  notes: string | null;
  requirement?: Requirement;
}

export interface TimelinePhase {
  phase_number: number;
  name: string;
  duration: string;
  start_week: number;
  end_week: number;
  tasks: string[];
  dependencies: number[];
  deliverables: string[];
}

export interface ValidationMetric {
  metric_name: string;
  method: string;
  success_threshold: string;
  failure_threshold: string;
  statistical_test: string | null;
  sample_size_justification: string | null;
}

export interface ProtocolSection {
  steps: ProtocolStep[];
  safety_precautions: string[];
  references_used: string[];
}

export interface FeedbackEntry {
  section: string;
  original_value: unknown;
  new_value: unknown;
  reason: string;
  rating: number | null;
  created_at: string;
}

export interface ProtocolResponse {
  id: string;
  question_id: string;
  search_result_id: string | null;
  status: 'generating' | 'ready' | 'error';
  overview: string | null;
  hypothesis_restatement: string | null;
  protocol: ProtocolSection | null;
  materials: MaterialItem[];
  budget: BudgetLine[];
  budget_total: number | null;
  timeline: TimelinePhase[];
  timeline_total_weeks: number | null;
  validation: ValidationMetric[];
  domain: string | null;
  feedback_history: FeedbackEntry[];
  agent_reasoning: string | null;
  agent_errors: string[] | null;
  created_at: string;
  updated_at: string;
}

export interface ProtocolListItem {
  id: string;
  question_id: string;
  status: string;
  overview: string | null;
  domain: string | null;
  budget_total: number | null;
  timeline_total_weeks: number | null;
  created_at: string;
  updated_at: string;
}

export interface ProtocolUpdateSection {
  section: 'protocol' | 'materials' | 'budget' | 'timeline' | 'validation';
  data: unknown;
  change_reason: string;
  rating?: number;
}

export interface ProtocolStepUpdate {
  title?: string;
  description?: string;
  duration?: string | null;
  materials_needed?: string[];
  critical_notes?: string[];
  expected_outcome?: string | null;
  change_reason: string;
  rating?: number;
}
