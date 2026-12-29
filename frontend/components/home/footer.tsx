import { hasLicence } from '@/lib/site/docs';
import { Flower } from './flower';
import { Mark } from './symbols';

const COLUMNS = [
  ['Menu', [['#see', 'See it work'], ['#how', 'Why AI fails'], ['#products', 'Products'], ['#steps', 'How it works'], ['#questions', 'Questions']]],
  ['Products', [['/products/evals', 'Evals'], ['/products/data', 'Data'], ['/products/security', 'Security (coming soon)'], ['/solutions/bfsi', 'For BFSI'], ['/solutions/healthcare', 'For healthcare']]],
  ['Resources', [['/docs', 'Docs'], ['/sample-report', 'Sample report'], ['/trust', 'Trust'], ['/evals', 'Open app']]],
] as const;

/** The last call to start, and the footer. */
export function Footer() {
  return (
    <footer className="foot" id="join">
      <i className="ln" aria-hidden="true"></i>
      <div className="in">
        <div className="jc">
          <Flower />
          <h2>Get started with your first eval</h2>
          <div className="jf">
            <p className="jt">On your own computer</p>
            <a className="btn" href="/get-started">
              Get started
            </a>
          </div>
          <p className="jm">Your cases, answers and keys are stored there too.</p>
        </div>
        <div className="fg">
          <Mark />
          {COLUMNS.map(([title, links]) => (
            <div key={title}>
              <h3>{title}</h3>
              <ul>
                {links.map(([href, name]) => (
                  <li key={href}>
                    <a href={href}>{name}</a>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <p className="cr">© 2026.{hasLicence() && ' The code is open source under Apache 2.0.'}</p>
      </div>
    </footer>
  );
}
