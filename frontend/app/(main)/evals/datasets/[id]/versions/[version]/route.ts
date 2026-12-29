import { download } from '@/lib/api/file';

export async function GET(
  _: Request,
  { params }: { params: Promise<{ id: string; version: string }> },
) {
  const { id, version } = await params;
  return download(
    `/api/v1/packs/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}/export`,
  );
}
