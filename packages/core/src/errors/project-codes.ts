// Project-owned: add this project's error codes and safe messages here; copier update keeps this file.
export const PROJECT_ERROR_CODES = {} as const satisfies Record<string, number>;

export const PROJECT_SAFE_MESSAGES: Record<keyof typeof PROJECT_ERROR_CODES, string> = {};
