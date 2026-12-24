import { call } from "./call";

const remove = (path: string) => call<void>(path, { method: "DELETE" });

/** The Developer's deletes of test data (soft; the server refuses every other role). */
export const deletes = {
  document: (id: string) => remove(`/documents/${id}`),
  visit: (id: string) => remove(`/visits/${id}`),
  pass: (attempt: string) => remove(`/logbook/${attempt}`), // one that became no visit
};
