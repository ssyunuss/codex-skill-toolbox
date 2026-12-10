import { spawnSync } from 'node:child_process';
import { statSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const [project, ...extra] = process.argv.slice(2);
if (!project || extra.length) {
    console.error('Usage: node inspect-theme.mjs "<WordPress project directory>"');
    process.exit(2);
}
const cwd = resolve(project);
if (!statSync(cwd, {throwIfNoEntry:false})?.isDirectory()) {
    console.error('Hedef proje klasörü bulunamadı.');
    process.exit(2);
}
const scripts = {
    project: 'detect_wp_project.mjs',
    themes: 'detect_block_themes.mjs',
};
const report = {};
for (const [key, script] of Object.entries(scripts)) {
    const tool = fileURLToPath(new URL('../runtime/' + script, import.meta.url));
    const child = spawnSync(process.execPath, [tool], {cwd, encoding:'utf8', windowsHide:true});
    if (child.error || child.status !== 0) {
        console.error(child.error?.message || child.stderr);
        process.exit(1);
    }
    report[key] = JSON.parse(child.stdout);
}
console.log(JSON.stringify(report, null, 2));
