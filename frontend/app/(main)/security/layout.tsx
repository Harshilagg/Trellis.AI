import { Links } from '@/components/dashboard/links';
import { Shell } from '@/components/dashboard/shell';

export default function SecurityLayout({ children }: { children: React.ReactNode }) {
  const menu = [
    { href: '/security', name: 'Overview' },
    { href: '/products/security', name: 'What is planned' },
  ];
  return (
    <Shell home="/security" name="Security" menu={<Links items={menu} root="/security" />}>
      {children}
    </Shell>
  );
}
