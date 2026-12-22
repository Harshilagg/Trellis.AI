import { COPYRIGHT, FOOTER_LINKS } from '@/content/site-content';
import { Mark } from '../Symbols';

export function Footer() {
  return (
    <footer className="in end">
      <Mark />
      {FOOTER_LINKS.map(({ href, label }) => (
        <a key={href} href={href}>
          {label}
        </a>
      ))}
      <span>{COPYRIGHT}</span>
    </footer>
  );
}
