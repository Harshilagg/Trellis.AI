import nextVitals from 'eslint-config-next/core-web-vitals';
import nextTs from 'eslint-config-next/typescript';

const config = [
  ...nextVitals,
  ...nextTs,
  {
    // answers of tested systems are shown here: they must stay text
    rules: { 'react/no-danger': 'error' },
  },
  {
    // the home page is a document of its own: links between it and the rest load a new page
    files: ['components/home/**', 'components/site/nav.tsx'],
    rules: { '@next/next/no-html-link-for-pages': 'off' },
  },
  {
    ignores: [
      '.next/**',
      'out/**',
      'node_modules/**',
      'test-results/**',
      'playwright-report/**',
      'next-env.d.ts',
    ],
  },
];

export default config;
