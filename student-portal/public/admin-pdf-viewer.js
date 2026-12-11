import { getDocument, GlobalWorkerOptions } from './pdfjs/pdf.min.mjs';

GlobalWorkerOptions.workerSrc = '/pdfjs/pdf.worker.min.mjs';
const canvas = document.getElementById('page'), status = document.getElementById('status');
const previous = document.getElementById('previous'), next = document.getElementById('next'), label = document.getElementById('page-label');
let pdf = null, pageNumber = 1, rendering = false, closed = false, renderTask = null, resizeTimer;
const loading = getDocument({ url: '/api/admin/documents/How-a-Lesson-Reaches-the-Web.pdf', disableFontFace: true, isEvalSupported: false, useWasm: false });
function controls() { previous.disabled = rendering || !pdf || pageNumber <= 1; next.disabled = rendering || !pdf || pageNumber >= pdf.numPages; }
async function render() {
  if (!pdf || closed || rendering) return;
  rendering = true; controls();
  try {
    const page = await pdf.getPage(pageNumber);
    if (closed) return;
    const width = Math.max(240, document.querySelector('main').clientWidth - 24);
    const scale = width / page.getViewport({ scale: 1 }).width;
    const viewport = page.getViewport({ scale: scale * Math.min(window.devicePixelRatio || 1, 2) });
    canvas.width = Math.ceil(viewport.width); canvas.height = Math.ceil(viewport.height);
    canvas.style.width = width + 'px'; canvas.hidden = false;
    renderTask = page.render({ canvasContext: canvas.getContext('2d'), viewport });
    await renderTask.promise;
    if (closed) return;
    canvas.setAttribute('aria-label', 'How a lesson reaches the web, page ' + pageNumber + ' of ' + pdf.numPages);
    label.textContent = 'Page ' + pageNumber + ' of ' + pdf.numPages; status.textContent = '';
  } catch (error) {
    if (!closed) status.textContent = 'This page could not display. Use Download PDF to open the original.';
  } finally { rendering = false; controls(); }
}
previous.addEventListener('click', () => { if (!rendering && pageNumber > 1) { pageNumber--; void render(); window.scrollTo(0, 0); } });
next.addEventListener('click', () => { if (!rendering && pdf && pageNumber < pdf.numPages) { pageNumber++; void render(); window.scrollTo(0, 0); } });
window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => void render(), 150); });
window.addEventListener('pagehide', () => { closed = true; clearTimeout(resizeTimer); renderTask?.cancel(); void loading.destroy(); });
try { pdf = await loading.promise; if (!closed) await render(); }
catch { if (!closed) { label.textContent = 'PDF unavailable'; status.textContent = 'Please sign in to the administrator page and open Technical notes again.'; } }
