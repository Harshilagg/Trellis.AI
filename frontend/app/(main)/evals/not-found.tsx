import Link from 'next/link';
import { Empty } from '@/components/dashboard/title';

export default function NotFound() {
  return (
    <>
      <h1 className="sr">Not found</h1>
      <Empty
        title="There is nothing here"
        about="The address may be wrong, or what was here has been removed."
      >
        <Link className="btn" href="/evals">
          Go to Home
        </Link>
      </Empty>
    </>
  );
}
