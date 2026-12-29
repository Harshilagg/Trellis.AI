import { Icon, type IconName } from './icons';

export function Tag({
  icon,
  strong = false,
  children,
}: {
  icon: IconName;
  strong?: boolean;
  children: React.ReactNode;
}) {
  return (
    <span className={strong ? 'tag strong' : 'tag'}>
      <Icon name={icon} />
      {children}
    </span>
  );
}

export const ComingSoon = () => <Tag icon="clock">Coming soon</Tag>;

const OUTCOME: Record<string, { icon: IconName; name: string }> = {
  passed: { icon: 'yes', name: 'Passed' },
  failed: { icon: 'no', name: 'Failed' },
  error: { icon: 'no', name: 'Failed: error in the reply' },
  skipped: { icon: 'dash', name: 'Not checked' },
  not_answered: { icon: 'dash', name: 'Not answered' },
};

export function Outcome({ verdict }: { verdict: string }) {
  const { icon, name } = OUTCOME[verdict] ?? { icon: 'dash' as const, name: verdict };
  return <Tag icon={icon}>{name}</Tag>;
}
