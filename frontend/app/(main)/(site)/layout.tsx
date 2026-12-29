import Link from 'next/link';
import { Nav } from '@/components/site/nav';
import { hasLicence } from '@/lib/site/docs';

const FOOT = [
  [
    'Products',
    [
      ['/products/evals', 'Evals'],
      ['/products/security', 'Security (coming soon)'],
      ['/products/data', 'Data'],
    ],
  ],
  [
    'Solutions',
    [
      ['/solutions/ai-apps', 'AI apps'],
      ['/solutions/models', 'Models'],
      ['/solutions/bfsi', 'BFSI'],
      ['/solutions/healthcare', 'Healthcare'],
    ],
  ],
  [
    'Resources',
    [
      ['/get-started', 'Get started'],
      ['/docs', 'Docs'],
      ['/sample-report', 'Sample report'],
      ['/trust', 'Trust'],
    ],
  ],
] as const;

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="site">
      <a className="skip" href="#main">
        Skip to the content
      </a>
      <Nav />
      <main id="main" tabIndex={-1}>
        {children}
      </main>
      <footer className="foot">
        <div className="in">
          <div>
            <h2>Your own copy</h2>
            <p className="soft">
              Runs on your own computer, with your own model keys.
              {hasLicence() && ' The code is open source under Apache 2.0.'}
            </p>
          </div>
          {FOOT.map(([title, links]) => (
            <nav key={title} aria-label={title}>
              <h2>{title}</h2>
              <ul>
                {links.map(([href, name]) => (
                  <li key={href}>
                    <Link href={href}>{name}</Link>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>
      </footer>
    </div>
  );
}
