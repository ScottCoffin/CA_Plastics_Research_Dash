import type { Region } from "./eligibility";

/** Explicit parent workspaces; registry geography alone does not grant membership. */
export const PARENT_REGION: Partial<Record<Region, Region>> = { california: "united-states" };

export type MemberAccess = { access: "direct" } | { access: "derived"; derivedFrom: Region };

/** Check current direct authority first, then one active direct child row. Never cache this result. */
export async function memberAccess(db: D1Database, ambassadorId: string, region: Region): Promise<MemberAccess | null> {
  const direct = await db.prepare(
    "SELECT 1 AS ok FROM ambassador_regions WHERE ambassador_id = ?1 AND region = ?2 AND status = 'active'",
  ).bind(ambassadorId, region).first();
  if (direct) return { access: "direct" };

  const children = (Object.entries(PARENT_REGION) as [Region, Region][])
    .filter(([, parent]) => parent === region).map(([child]) => child);
  if (children.length === 0) return null;
  const placeholders = children.map((_, i) => `?${i + 2}`).join(", ");
  const child = await db.prepare(
    `SELECT region FROM ambassador_regions WHERE ambassador_id = ?1 AND region IN (${placeholders}) AND status = 'active' ORDER BY region LIMIT 1`,
  ).bind(ambassadorId, ...children).first<{ region: Region }>();
  return child ? { access: "derived", derivedFrom: child.region } : null;
}
