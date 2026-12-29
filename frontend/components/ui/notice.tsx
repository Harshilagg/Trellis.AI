/** Something to know or do. `strong` is for what needs attention now. */
export function Notice({
  title,
  children,
  action,
  strong = false,
}: {
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
  strong?: boolean;
}) {
  return (
    <div className={strong ? 'notice strong' : 'notice'} role={strong ? 'alert' : undefined}>
      <div>
        <b>{title}</b>
        {children && <p>{children}</p>}
      </div>
      {action}
    </div>
  );
}
