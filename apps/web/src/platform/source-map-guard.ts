// managed by project-template: change it upstream
import "server-only";

/** True for a path that asks for a source map, which the proxy answers with 404 (maps are private). */
export function isSourceMapPath(pathname: string): boolean {
  return pathname.toLowerCase().endsWith(".map");
}
