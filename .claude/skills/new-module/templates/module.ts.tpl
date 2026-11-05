export interface {{Name}} {
  readonly id: string;
}

export function create{{Name}}(id: string): {{Name}} {
  if (id === "") {
    throw new Error("{{name}} needs an id");
  }
  return { id };
}
