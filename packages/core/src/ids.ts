// managed by project-template: change it upstream
import { v7, validate } from "uuid";

const UUID_LENGTH = 36;

export function newId(): string {
  return v7();
}

export function isUuid(value: string): boolean {
  return value.length === UUID_LENGTH && validate(value);
}
