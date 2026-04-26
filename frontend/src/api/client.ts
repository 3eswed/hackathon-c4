/**
 * API client — single integration point for all backend calls.
 * Contract mirrors backend OpenAPI spec at /openapi.json
 */
import axios, { AxiosInstance } from 'axios';
import type {
  ProtocolListItem,
  ProtocolResponse,
  ProtocolStepUpdate,
  ProtocolUpdateSection,
  QuestionCreate,
  QuestionResponse,
  SearchResponse,
} from '../types/api';

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1';

function createAxiosInstance(): AxiosInstance {
  const instance = axios.create({
    baseURL: BASE_URL,
    headers: { 'Content-Type': 'application/json' },
    timeout: 120_000,
  });

  instance.interceptors.response.use(
    (res) => res,
    (err) => {
      const message =
        err.response?.data?.detail ??
        err.response?.data?.message ??
        err.message ??
        'Unknown error';
      return Promise.reject(new Error(message));
    }
  );

  return instance;
}

const http = createAxiosInstance();

// ── Phase 1: Questions ────────────────────────────────────────────────────────

export const questionsApi = {
  create: (body: QuestionCreate) =>
    http.post<QuestionResponse>('/questions', body).then((r) => r.data),

  get: (id: string) =>
    http.get<QuestionResponse>(`/questions/${id}`).then((r) => r.data),

  list: (skip = 0, limit = 20) =>
    http.get<QuestionResponse[]>('/questions', { params: { skip, limit } }).then((r) => r.data),
};

// ── Phase 2: Literature Search ────────────────────────────────────────────────

export const searchApi = {
  run: (question_id: string) =>
    http.post<SearchResponse>('/search', { question_id }).then((r) => r.data),

  getForQuestion: (question_id: string) =>
    http.get<SearchResponse>(`/search/question/${question_id}`).then((r) => r.data),
};

// ── Phase 3: Protocol Generation & Management ─────────────────────────────────

export const protocolsApi = {
  generate: (question_id: string, search_result_id?: string) =>
    http
      .post<ProtocolResponse>('/protocols/generate', { question_id, search_result_id })
      .then((r) => r.data),

  get: (id: string) =>
    http.get<ProtocolResponse>(`/protocols/${id}`).then((r) => r.data),

  list: (question_id?: string, skip = 0, limit = 20) =>
    http
      .get<ProtocolListItem[]>('/protocols', { params: { question_id, skip, limit } })
      .then((r) => r.data),

  updateSection: (id: string, body: ProtocolUpdateSection) =>
    http.patch<ProtocolResponse>(`/protocols/${id}/section`, body).then((r) => r.data),

  updateStep: (id: string, stepNumber: number, body: ProtocolStepUpdate) =>
    http
      .patch<ProtocolResponse>(`/protocols/${id}/step/${stepNumber}`, body)
      .then((r) => r.data),

  getFeedback: (id: string) =>
    http.get(`/protocols/${id}/feedback`).then((r) => r.data),
};
