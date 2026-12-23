import { formatGreeting as greet } from "./utils.js";
import { getMessage } from "./messages.ts";

export function render() {
  return greet(getMessage("developer"));
}
render();
