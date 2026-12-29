import { download } from '@/lib/api/file';

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  return download(`/api/v1/reports/${encodeURIComponent((await params).id)}/download`);
}
