import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: [".next/", "out/", "next-env.d.ts"] },
  js.configs.recommended,
  tseslint.configs.recommended,
);
