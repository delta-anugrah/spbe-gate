// managed by project-template: change it upstream
import { existsSync, mkdirSync, readdirSync, realpathSync, renameSync, rmSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const STATIC_DIR = ".next/static";
const MAPS_DIR = ".sourcemaps";

/** @param {string} dir @returns {string[]} every .map file under dir */
function findMaps(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return findMaps(path);
    return entry.name.endsWith(".map") ? [path] : [];
  });
}

/** Moves every source map out of the folder Next serves, so none can be fetched. @param {string} staticDir @param {string} mapsDir @returns {number} how many moved */
export function moveSourceMaps(staticDir, mapsDir) {
  if (!existsSync(staticDir)) throw new Error(`${staticDir} does not exist: build first`);
  rmSync(mapsDir, { recursive: true, force: true });
  const maps = findMaps(staticDir);
  for (const file of maps) {
    const target = join(mapsDir, relative(staticDir, file));
    mkdirSync(dirname(target), { recursive: true });
    renameSync(file, target);
  }
  const left = findMaps(staticDir);
  if (left.length > 0)
    throw new Error(`source maps are still served from ${staticDir}: ${left.join(", ")}`);
  return maps.length;
}

// realpath: the service runs it through the /opt/spbe-gate/app symlink, while import.meta.url is the real path
if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    process.stdout.write(
      `move-source-maps: moved ${moveSourceMaps(STATIC_DIR, MAPS_DIR)} maps to ${MAPS_DIR}\n`,
    );
  } catch (error) {
    process.stderr.write(
      `move-source-maps: ${error instanceof Error ? error.message : String(error)}\n`,
    );
    process.exitCode = 1;
  }
}
