import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const root = path.resolve('dist');
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const index = fs.readFileSync(path.join(root, 'index.html'));
if (!index.toString().includes('<title>CRM</title>') || !index.toString().includes('/api/company/brand-logo')) {
  throw new Error('Runtime company identity entry is missing');
}
const assets = {};
let javascript = '';
function visit(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const file = path.join(directory, entry.name);
    if (entry.isSymbolicLink()) throw new Error('UI assets must not contain symlinks');
    if (entry.isDirectory()) visit(file);
    else {
      const bytes = fs.readFileSync(file);
      assets[path.relative(root, file).split(path.sep).join('/')] = sha(bytes);
      if (file.endsWith('.js')) javascript += bytes.toString();
    }
  }
}
visit(path.join(root, 'assets'));
for (const field of ['/api/config', 'company_name', 'coordinator_name']) {
  if (!javascript.includes(field)) throw new Error('Compiled company identity bootstrap is missing');
}
fs.writeFileSync(path.join(root, 'company-ui.json'), JSON.stringify({
  format: 'runtime-company-branding-v1', index_sha256: sha(index), assets,
}, null, 2));
