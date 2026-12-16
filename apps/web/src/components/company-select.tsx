import type { Company } from "@/lib/api";
import { Select } from "./inputs";

interface CompanySelectProps {
  label: string;
  company: string;
  setCompany: (code: string) => void;
  companies: Company[];
}

/** The companies a vehicle or crew can belong to (already filtered to the fitting kind). */
export function CompanySelect({ label, company, setCompany, companies }: CompanySelectProps) {
  return (
    <Select name="company" aria-label={label} value={company} onValue={(v) => setCompany(v)}>
      {companies.map((c) => (
        <option key={c.code} value={c.code}>
          {c.name}
        </option>
      ))}
    </Select>
  );
}
