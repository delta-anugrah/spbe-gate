import en from "../../messages/en.json";
import id from "../../messages/id.json";

export const MESSAGES = { en, id };
export type Locale = keyof typeof MESSAGES;
