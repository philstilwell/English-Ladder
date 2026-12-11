# Publishing size and storage

GitHub Pages and Cloudflare publish this repository separately. The December 11,
2026 Pages timeout exposed duplicate production PDFs and print-size cover images
in the Pages package. `_config.yml` now omits those files, matching Cloudflare's
existing treatment of production-only assets. The Pages upload fell from about
938 MB to 503 MB; the retained source files total about 808 MB uncompressed.

The **GitHub Pages size check** runs on every push to `main`, pull request, and
manual dispatch. It uses GitHub's file-size metadata and downloads only small text
files, without checking out the PDFs or images or storing another build artifact.
It fails at 900 MB, leaving 100 MB below the published-site limit for generated
HTML and packaging overhead. This is a conservative source-size estimate, not a
measurement of Jekyll's finished output. It runs alongside the legacy Pages
workflow; it flags a problem but does not stop that separate deployment.

The check also rejects incomplete file listings, excluded public book downloads,
and excluded source PDFs that lack byte-identical copies under `pdf/efsp/`.
The separately named Leadership PDF, HTML, and EPUB review files remain published.
If Pages starts using a different source directory, update the check first.

Keep `output/pdf/` and the print masters in version control: book production and
verification still use them. Identical PDF contents at two paths share one Git
object, although a full local working copy and an unfiltered published site each
materialize both copies. Removing one path does not recover the equivalent amount
from Git's stored history. Do not delete book sources to reduce deployment size.

GitHub Pages build packages currently expire after one day. Older, larger packages
therefore age out automatically. The size check creates no downloadable package.
Changing repository history or removing old local working copies is separate work
and is not required for this publishing fix.
