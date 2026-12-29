export type Query = Record<string, string | string[] | undefined>;
export type QueryProps = { searchParams: Promise<Query> };

/** One value of an address's query. */
export const one = (query: Query, name: string): string => {
  const value = query[name];
  return (Array.isArray(value) ? value[0] : value) ?? '';
};

const SIZE = 50;
export interface Paged<T> {
  items: T[];
  page: number;
  pages: number;
  total: number;
}
export function paged<T>(all: T[], wanted: string): Paged<T> {
  const pages = Math.max(1, Math.ceil(all.length / SIZE));
  const page = Math.min(pages, Math.max(1, Math.trunc(Number(wanted)) || 1));
  return { items: all.slice((page - 1) * SIZE, page * SIZE), page, pages, total: all.length };
}
