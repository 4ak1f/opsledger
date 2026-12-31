export type Verdict = "approve" | "reject" | "query";
export interface Review { decision: Verdict; note: string; at: string }
export interface Suggestion { billed_sku: string; po_sku: string; po_description: string; score: number }
export interface Issue {
  key: string; code: string; sku: string; message: string; evidence: string[];
  amount: string; suggestion: Suggestion | null; review: Review | null; stale: boolean;
  sources: Source[];
}
export interface Source { file_id: number; page: number; line: number }
export interface PageLine { page: number; line: number; text: string; box: [number, number, number, number] | null }
export interface Correction { page: number; line: number; action: string; quantity: string; unit_price: string; description: string; sku: string; at: string }
export interface Line {
  sku: string; description: string; ordered: string; received: string; billed: string;
  agreed_price: string | null; billed_price: string | null;
}
export interface Doc { id: number; name: string; kind: "po" | "delivery" | "invoice"; number: string; lines: number; supplier: string }
export interface Supplier {
  supplier: string; orders: number; orders_with_findings: number; open: number; at_risk: string;
  findings: Record<string, number>;
}
export interface Order {
  key: string; supplier: string; po: string; documents: Doc[]; lines: Line[]; links: Record<string, string>;
  issues: Issue[]; open: number; at_risk: string;
}

export async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  const response = await fetch(path, {
    method,
    body: form ? body : body ? JSON.stringify(body) : undefined,
    headers: body && !form ? { "Content-Type": "application/json" } : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail ?? `Request failed (${response.status})`);
  return data as T;
}
