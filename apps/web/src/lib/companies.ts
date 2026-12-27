export type Company = {
  id: string;
  code: string; // TRP-001, AGT-001, …
  name: string;
  kind: "TRANSPORTER" | "AGENT";
  created_at: string; // UTC ISO-8601: when it was registered; a row from the cloud, when it first reached this PC
  vehicles: number; // what still belongs to it: vehicles and crews in use, open documents
  crews: number;
  documents: number;
};

/** A company with what belongs to it, for its detail (Perusahaan). */
export type CompanyDetail = Company & {
  vehicle_list: { plate: string; type: string; status: string }[];
  crew_list: { code: string; name: string; role: string }[];
};
