import { readFileSync } from 'node:fs';
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const views = [...new Set([...read('../../templates/admin.html').matchAll(/data-view="([\w-]+)"/g)].map(m => m[1]))].sort();
const pages = new Map([...read('../src/App.tsx').matchAll(/^  \['([\w-]+)', '(\/[^']*)', t\(/gm)].map(m => [m[1],m[2]]));
export {views, pages};
