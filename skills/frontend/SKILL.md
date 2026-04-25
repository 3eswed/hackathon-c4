---
name: frontend
description: >-
  Core architecture, coding conventions, and component patterns for React +
  TypeScript frontend applications. Use when starting a new frontend, reviewing
  component structure, setting up React Query, Vite proxy configuration, or
  applying consistent patterns for state management, API calls, and TypeScript
  typing. Keywords: React, TypeScript, Vite, React Query, components, frontend
  conventions, hooks.
metadata:
  author: mo
  version: "1.0"
---

# Frontend Development Skills & Standards

## Tech Stack & Tooling

*   **Language:** TypeScript (Strict Mode required)
*   **Package Management:** `yarn` (Mandatory)
*   **Web Framework:** React 18+ (via Vite or Next.js)
*   **Configuration:** YAML (for static app config/i18n) & `.env` (for public feature flags and API URLs)
*   **Database & Auth:** Supabase (Client SDK)
*   **Payments:** Stripe Elements / Stripe Checkout
*   **Styling:** Vanilla CSS & CSS Modules (Strict separation of styling from logic)
*   **State Management:** Zustand (Global) & React Context (Dependency Injection)
*   **Data Fetching:** TanStack Query (React Query)
*   **Design Paradigm:** Component-Driven Architecture / Container-Presentational Pattern

> [!TIP]
> **For UX/UI:** Always refer to the [UX UI Pro Max Skill](file:///d:/mo_skills/ux_ui_pro_max/SKILL.md) for premium design aesthetics, animation standards, and glassmorphism styling rules.


---

## Core Architecture: Modularity & Performance

Frontend code must be structured prioritizing reusability and explicit domain separation:
1.  **Separation of Concerns:** Business logic belongs in custom hooks. Components should primarily be responsible for rendering data and attaching event listeners.
2.  **Container / Presentational Pattern:** 
    - *Containers* ("Smart Components") fetch data, manage state, and pass props.
    - *Presentational* ("Dumb Components") render UI purely based on props, with no side effects.
3.  **Strict Typing:** The `any` type is strictly forbidden. Interfaces and Types must be explicitly defined for all components, API requests, and data structures.
4.  **Immutability:** State updates are immutable (no in-place mutation).

---

## Strict Coding Guidelines

### 1. Component Organization & Layout
A file containing a React component must flow in this exact sequence:
1.  **Imports:** External libraries first, local utilities second, styles last.
2.  **Types/Interfaces:** Explicitly export the props interface.
3.  **Component Function:** The main export.
4.  **Hooks / Local State:** Form interactions and side effects.
5.  **Derived State:** Values computed from state/props (e.g., using `useMemo`).
6.  **Event Handlers:** Callbacks defined (e.g., using `useCallback`).
7.  **Return Statement:** JSX structure.

### 2. Exports and Naming
Use **Named Exports** (unless a framework requires default exports, e.g. some Next.js pages).
*   **Pattern:** `export const ComponentName = ...`
*   **Interfaces:** Name them descriptively, e.g., `ComponentNameProps`.

### 3. Styling Rules
Use **CSS Modules** exclusively to prevent global style bleeding. Avoid inline styles unless managing dynamically calculated coordinate values (like animations).
*   **File Naming:** `ComponentName.module.css`
*   **Usage:** `import styles from './ComponentName.module.css';`

### 4. Custom Hooks
Extract shared logic and complex `useEffect` flows into custom hooks (`useFeatureName.ts`).

### 5. Docstrings
Keep the codebase concise. Use **single-line JSDoc comments** above components and complex logical blocks.
*   **Rule:** Use standard `/** description */` on a single line.
```typescript
/** Renders a standardized user profile card. */
export const UserProfile = ({ user }: UserProfileProps) => { ... }
```

### 6. Component Typing
Instead of using `React.FC` (which implicitly includes `children`), define props explicitly and type the function arguments directly.
```typescript
export const UserProfile = ({ user, onClick }: UserProfileProps) => { ... }
```

### 7. Application Configuration
Frontend applications must remain environment agnostic until build/runtime:
*   **Secrets:** Never commit secrets. Only public keys (like `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` or `VITE_SUPABASE_URL`) belong in the frontend `.env`. If a secret is required (e.g., Stripe secret key or Resend API key), the request *must* go through the Python Backend first.
*   **App Logic/Settings:** Use `.yaml` files for structural configurations, feature limits, or localization strings instead of hardcoding them in component files.

### 8. Localization & String Handling
*   **No Hardcoded Strings:** It is strictly prohibited to hardcode user-facing strings, labels, or error messages directly into components.
*   **i18n Implementation:** Every piece of text must be routed through a localization library (e.g., `react-i18next` or Next.js `next-intl`) and sourced from JSON/YAML dictionaries.

---

## Comprehensive Example
See [examples/](file:///d:/mo_skills/frontend/examples/) for a standard implementation of a Container-Presentational pattern using hooks and CSS Modules.
