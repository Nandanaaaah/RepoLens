// Source-only folder selection: inspect File metadata before reading contents.
// A standard stored ZIP is assembled locally, so the server uses its existing
// archive validation. No third-party service or compression dependency.
export const ZIP_LIMIT = 250 * 1024 * 1024;
const FILE_LIMIT = 2 * 1024 * 1024, SOURCE_LIMIT = 32 * 1024 * 1024, COUNT_LIMIT = 1000;
const ignored = new Set(".git .hg .svn .venv venv env node_modules __pycache__ .mypy_cache .pytest_cache site-packages dist build .tox .nox .idea .aws .ssh .next .nuxt .cache .ruff_cache coverage .coverage .ipynb_checkpoints .turbo".split(" "));
const privateStems = new Set("credentials credential secrets secret passwords private_keys api_keys local_settings settings_local".split(" "));
const sourceExtensions = new Set("py js mjs cjs jsx ts mts cts tsx html htm css".split(" "));

function supported(path) {
  const parts = path.toLowerCase().split('/');
  const filename = parts.at(-1);
  const dot = filename.lastIndexOf('.');
  if (parts.slice(1).some(p => ignored.has(p) || p.startsWith('.env'))) return false;
  if (privateStems.has(dot < 0 ? filename : filename.slice(0, dot))) return false;
  if (filename.endsWith('.min.js') || filename.endsWith('.min.css')) return false;
  return filename === 'manifest.json' || filename === 'package.json' || sourceExtensions.has(filename.slice(dot + 1)) && dot >= 0;
}

const crcTable = Uint32Array.from({length: 256}, (_, n) => {
  for (let i = 0; i < 8; i++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n >>> 0;
});
function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) crc = crcTable[(crc ^ byte) & 255] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}
function record(size, fields) {
  const buffer = new Uint8Array(size), view = new DataView(buffer.buffer);
  for (const [offset, value, width] of fields) {
    if (width === 4) view.setUint32(offset, value, true);
    else view.setUint16(offset, value, true);
  }
  return buffer;
}

export async function prepareFolder(files, onProgress = () => {}, limits = {}) {
  const fileLimit = limits.file_bytes ?? FILE_LIMIT, sourceLimit = limits.source_bytes ?? SOURCE_LIMIT, countLimit = limits.files ?? COUNT_LIMIT;
  const selected = Array.from(files);
  const folder = selected[0]?.webkitRelativePath.split('/')[0];
  if (!folder) throw new Error('Choose a project folder using the folder picker.');
  let skipped = 0, oversized = 0, total = 0;
  const accepted = [];
  for (const file of selected) {
    const path = file.webkitRelativePath;
    if (!path.startsWith(folder + '/') || !supported(path)) { skipped++; continue; }
    if (file.size > fileLimit) { skipped++; oversized++; continue; }
    accepted.push({file, path});
    total += file.size;
    if (accepted.length > countLimit || total > sourceLimit) {
      throw new Error('This folder exceeds '+countLimit.toLocaleString()+' supported files or '+sourceLimit/1024**2+' MiB of source. Choose a smaller source folder, such as src or scripts.');
    }
  }
  if (!accepted.length) throw new Error('No eligible source files in this folder. Choose the project root containing Python, JavaScript, TypeScript, HTML, CSS or supported JSON config files.');
  const wrapper = accepted.some(({path}) => path === folder + '/__init__.py') ? folder : 'repository';
  const local = [], central = [], encoder = new TextEncoder();
  let offset = 0, centralSize = 0, count = 0;
  for (const {file, path} of accepted) {
    onProgress('Preparing source files (' + (++count) + '/' + accepted.length + ')…');
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.length !== file.size) throw new Error('A source file changed during selection. Choose the folder again.');
    // Use a safe wrapper, then preserve all source paths relative to that root.
    const name = encoder.encode(wrapper + '/' + path.slice(folder.length + 1));
    if (name.length > 512) throw new Error('A source filename is too long.');
    const checksum = crc32(bytes);
    const entry = record(30, [[0,0x04034b50,4],[4,20],[6,0x800],[12,0x21],[14,checksum,4],[18,bytes.length,4],[22,bytes.length,4],[26,name.length]]);
    const directory = record(46, [[0,0x02014b50,4],[4,20],[6,20],[8,0x800],[14,0x21],[16,checksum,4],[20,bytes.length,4],[24,bytes.length,4],[28,name.length],[42,offset,4]]);
    local.push(entry,name,bytes); central.push(directory,name);
    offset += entry.length + name.length + bytes.length;
    centralSize += directory.length + name.length;
  }
  const end = record(22, [[0,0x06054b50,4],[8,accepted.length],[10,accepted.length],[12,centralSize,4],[16,offset,4]]);
  const zip = new File([...local,...central,end], folder.slice(0,116)+'.zip', {type:'application/zip'});
  return {zip, skipped, oversized, count: accepted.length};
}
