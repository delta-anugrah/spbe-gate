/** The documents (SPA, LO, DO, SPP, BPPK) as /api/documents gives and takes them; api.ts re-exports these. */

export type DocumentType = "SPA" | "LO" | "DO" | "SPP" | "BPPK";

export type Document = {
  id: string;
  type: DocumentType;
  number: string;
  company_code: string;
  company_name: string;
  vehicle_plate: string | null; // an SPA's skid tank; null: any truck of the company
  vehicle_type: string | null; // that vehicle's; null with it
  qty: number;
  uom: "KG" | "CYL";
  product: string;
  valid_from: string; // UTC ISO-8601
  valid_to: string;
  status: "OPEN" | "IN_USE" | "CONSUMED" | "CANCELLED";
  source: "CLOUD" | "GATE"; // CLOUD: issued in BPT Auto and pulled; GATE: made here by hand with a reason
  created_at: string;
  created_by_name: string | null;
  reason: string | null;
  cloud_checked: boolean; // a gate-made number the cloud confirmed free when it was saved
  conflict: boolean; // Nomor ganda: the number is also live at another SPBE
  edited_by_name: string | null;
  edit_reason: string | null;
  edited_at: string | null;
  gate_edited: boolean; // edited here at least once
};

export type DocumentEdit = {
  id: string; // document_edits.id
  at: string; // UTC ISO-8601
  by_name: string;
  origin: "CLOUD" | "GATE";
  reason: string;
  changes: { field: string; lama: string; baru: string }[];
};

export type DocumentInput = {
  type: DocumentType;
  number: string;
  company_code?: string;
  vehicle_plate?: string;
  qty: number;
  product: string;
  valid_from: string;
  valid_to: string;
  reason: string;
};

export type DocumentChanges = {
  reason: string;
  company_code?: string;
  vehicle_plate?: string | null; // null: any truck of the company
  qty?: number;
  valid_from?: string;
  valid_to?: string;
};
