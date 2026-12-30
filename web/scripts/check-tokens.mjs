import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const COLOR = /#[0-9a-f]{3,8}\b|\b(?:rgb|hsl|oklch)a?\(/i;
const EXEMPT = new Set(['tokens.css', 'schema.d.ts']);

const problems = readdirSync('src', { recursive: true, withFileTypes: true })
  .filter((entry) => entry.isFile() && /\.(css|tsx?)$/.test(entry.name) && !EXEMPT.has(entry.name))
  .flatMap((entry) => {
    const path = join(entry.parentPath, entry.name);
    return readFileSync(path, 'utf8')
      .split('\n')
      .flatMap((line, i) => (COLOR.test(line) ? [`${path}:${i + 1}: ${line.trim()}`] : []));
  });

for (const problem of problems) console.error(problem);
console.log(`tokens: ${problems.length} hard-coded colour(s)`);
process.exit(problems.length > 0 ? 1 : 0);
