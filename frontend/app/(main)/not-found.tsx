import Link from 'next/link';

export default function NotFound() {
  return (
    <main className="work">
      <div className="empty">
        <h1>There is nothing here</h1>
        <p>The address may be wrong, or what was here has been removed.</p>
        <Link className="btn" href="/">
          Go to Home
        </Link>
      </div>
    </main>
  );
}
