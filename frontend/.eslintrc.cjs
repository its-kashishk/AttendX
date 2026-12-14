/* ESLint configuration for the React + TypeScript frontend.
 * TypeScript performs type-checking; ESLint focuses on correctness and hooks rules.
 */
module.exports = {
  root: true,
  env: { browser: true, es2021: true, node: true },
  parser: '@typescript-eslint/parser',
  parserOptions: { ecmaVersion: 'latest', sourceType: 'module', ecmaFeatures: { jsx: true } },
  settings: { react: { version: 'detect' } },
  plugins: ['@typescript-eslint', 'react-hooks', 'react-refresh'],
  extends: [
    'eslint:recommended',
    'plugin:@typescript-eslint/recommended',
    'plugin:react-hooks/recommended',
  ],
  ignorePatterns: ['dist', 'node_modules', 'vite.config.ts', '*.cjs'],
  rules: {
    // The codebase intentionally uses `any` at API boundaries.
    '@typescript-eslint/no-explicit-any': 'off',
    // Unused symbols are already reported by TypeScript where it matters.
    '@typescript-eslint/no-unused-vars': 'off',
    'no-unused-vars': 'off',
    // TypeScript resolves globals; the core rule gives false positives.
    'no-undef': 'off',
    'no-empty': 'off',
    // Several components intentionally run effects on mount or on a narrow key
    // (e.g. a session id) rather than on every callback identity. The rule is
    // disabled here instead of silencing it inline throughout the codebase.
    'react-hooks/exhaustive-deps': 'off',
    'react-refresh/only-export-components': 'off',
  },
}
