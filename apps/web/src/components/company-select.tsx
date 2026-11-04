import type { Company } from "@/lib/api";

interface CompanySelectProps {
  label: string;
  company: string;
  setCompany: (code: string) => void;
  companies: Company[];
}

/** The companies a vehicle or crew can belong to (already filtered to the fitting kind). */
export function CompanySelect({ label, company, setCompany, companies }: CompanySelectProps) {
  return (
    <select
      name="company"
      autoComplete="off"
      aria-label={label}
      value={company}
      onChange={(e) => setCompany(e.target.value)}
    >
      {companies.map((c) => (
        <option key={c.code} value={c.code}>
          {c.name}
        </option>
      ))}
    </select>
  );
}
