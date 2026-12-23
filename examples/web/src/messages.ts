import { trimName } from "./normalize.ts";

export function getMessage(name: string): string {
  return trimName(name);
}
