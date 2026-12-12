import { getDocument, GlobalWorkerOptions } from './pdfjs/pdf.min.mjs';

GlobalWorkerOptions.workerSrc = '/pdfjs/pdf.worker.min.mjs';
const $ = id => document.getElementById(id);
const canvas = $('page'), status = $('status'), main = document.querySelector('main');
const previous = $('previous'), next = $('next'), label = $('page-label');
const report = document.body.classList.contains('cefr');
const title = report ? 'Estimated CEFR level' : 'How a lesson reaches the web';
let pdf, loading, renderTask, resizeTimer, downloadURL;
let pageNumber = 1, rendering = false, closed = false, historyPage = null;

function controls() {
  previous.disabled = rendering || !pdf || pageNumber <= 1;
  next.disabled = rendering || !pdf || pageNumber >= pdf.numPages;
  if (report) {
    $('history').disabled = rendering || !historyPage;
    $('zoom').disabled = rendering || !pdf;
  }
}

function pageWidth(size) {
  const available = main.clientWidth - (window.innerWidth <= 480 ? 12 : 24);
  if (!report) return Math.max(240, available);
  const zoom = $('zoom').value;
  if (zoom === 'page') return Math.min(available, (main.clientHeight - 26) * size.width / size.height);
  if (zoom === 'auto') return Math.min(available, 790);
  return available * (Number(zoom) || 1);
}

async function render(jumpToHistory = false) {
  if (!pdf || closed || rendering) return;
  rendering = true;
  controls();
  try {
    const page = await pdf.getPage(pageNumber);
    if (closed) return;
    const size = page.getViewport({scale:1});
    const width = pageWidth(size), scale = width / size.width;
    const density = report ? Math.min(2, 3000 / width) : Math.min(window.devicePixelRatio || 1, 2);
    const viewport = page.getViewport({scale:scale * density});
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    canvas.style.width = width + 'px';
    canvas.hidden = false;
    if (report) $('page-text').textContent = '';
    renderTask = page.render({canvasContext:canvas.getContext('2d'),viewport});
    await renderTask.promise;
    if (closed) return;
    canvas.setAttribute('aria-label', title + ', page ' + pageNumber + ' of ' + pdf.numPages);
    label.textContent = 'Page ' + pageNumber + ' of ' + pdf.numPages;
    status.textContent = '';
    if (report) {
      main.scrollTo(0, jumpToHistory ? Math.max(0, (size.height-historyPage.y)*scale-16) : 0);
      const text = await page.getTextContent();
      if (!closed) $('page-text').textContent = text.items.map(item=>item.str).join(' ');
    }
  } catch {
    if (!closed) status.textContent = 'This page could not display. Use Download PDF to open the original.';
  } finally {
    rendering = false;
    controls();
  }
}

function turn(number, jumpToHistory = false) {
  if (!pdf || rendering || number < 1 || number > pdf.numPages) return;
  pageNumber = number;
  window.scrollTo(0,0);
  void render(jumpToHistory);
}
previous.addEventListener('click', () => turn(pageNumber-1));
next.addEventListener('click', () => turn(pageNumber+1));
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => void render(), 150);
});
window.addEventListener('pagehide', () => {
  closed = true;
  clearTimeout(resizeTimer);
  renderTask?.cancel();
  void loading?.destroy();
  if (downloadURL) URL.revokeObjectURL(downloadURL);
  canvas.width = canvas.height = 0;
  if (report) {
    $('download').removeAttribute('href');
    $('page-text').textContent = '';
    $('share').onclick = null;
  }
});

async function openPDF(source, openHistory = false) {
  loading = getDocument({...source,disableFontFace:true,isEvalSupported:false,useWasm:false});
  pdf = await loading.promise;
  if (closed) return;
  if (report) {
    const dest = await pdf.getDestination('history');
    if (dest) {
      historyPage = {number:1 + await pdf.getPageIndex(dest[0]),y:dest[3]};
      if (openHistory) pageNumber = historyPage.number;
    }
  }
  await render(openHistory && Boolean(historyPage));
}

function unavailable() {
  if (closed) return;
  label.textContent = 'PDF unavailable';
  status.textContent = report ? ($('download').hidden
    ? 'The report could not be prepared. Use Refresh report to try again.'
    : 'Use Download PDF to view this report on your device.')
    : 'Please sign in to the administrator page and open Technical notes again.';
}

async function prepareReport(data) {
  const {makeReport} = await import('./cefr-report.mjs');
  if (closed) return;
  const blob = await makeReport(window.pdfMake, data);
  if (closed) return;
  const name = 'English-Ladder-CEFR-' + data.cefr.assessedOn + '.pdf';
  const download = $('download');
  downloadURL = URL.createObjectURL(blob);
  download.href = downloadURL;
  download.download = name;
  download.hidden = false;
  if (navigator.share && navigator.canShare && typeof File === 'function') {
    const file = new File([blob], name, {type:'application/pdf'});
    if (navigator.canShare({files:[file]})) {
      $('share').hidden = false;
      $('share').onclick = async () => {
        try { await navigator.share({files:[file]}); }
        catch (error) {
          if (!closed && error.name !== 'AbortError') status.textContent = 'Use Download PDF to save and share this report.';
        }
      };
    }
  }
  const bytes = await blob.arrayBuffer();
  if (!closed) await openPDF({data:bytes}, data.openHistory);
}

if (report) {
  $('zoom').addEventListener('change', () => void render());
  $('history').addEventListener('click', () => turn(historyPage.number,true));
  // Only the containing administrator page can supply a report. This shell
  // has no student identifier and cannot look up an account by itself.
  window.addEventListener('message',function receive(event) {
    if (closed || parent === window || event.origin !== location.origin ||
        event.source !== parent || event.data?.type !== 'cefr-report') return;
    window.removeEventListener('message',receive);
    void prepareReport(event.data).catch(unavailable);
  });
  if (parent === window) status.textContent = 'Sign in and open the report from the student’s account in the administrator directory.';
} else {
  void openPDF({url:'/api/admin/documents/How-a-Lesson-Reaches-the-Web.pdf'}).catch(unavailable);
}
