# Permanent daily story archive

The December 9, 2026 edition is the first scheduled edition. The Mac produces the normal site, including the lesson-plan PDFs. Cloudflare R2 holds the learner-facing editions. Backblaze B2 holds checksummed copies of the original production materials. The main site keeps its rolling window.

## R2

The repository workflow publishes to the dedicated R2 bucket `english-ladder-public-archive`. Its account token has Object Read & Write on this bucket only. Store the S3 access key ID and secret key as encrypted repository secrets `ENGLISH_LADDER_R2_ACCESS_KEY_ID` and `ENGLISH_LADDER_R2_SECRET_ACCESS_KEY`. The public catalog is https://archive.englishladder.com/index.html.

The workflow reconciles editions from the current live window on each edition push. It verifies primary-site bytes before uploading, verifies each public file through the archive hostname, then publishes the dated manifest and catalog. A retry uses the saved edition. A correction updates the permanent date links. To retry manually, run **Publish English Ladder public story archive** on main with the edition date. A blank input runs the normal reconciliation.

## Private preservation

On the producer Mac, create the private B2 bucket `english-ladder-preservation-philstilwell` or choose an available private name. Its application key needs permission to list this bucket and its files, upload files and read them for restoration. Use a key restricted to this bucket. Keep all file versions and leave lifecycle expiry disabled. From the production checkout, run:

```sh
.venv/bin/python story_archive_b2.py --configure
```

The prompt accepts the bucket name and scoped key locally, confirms that B2 reports the bucket as private, and stores the credentials in a file readable only by the Mac account owner outside Git. It then delivers queued revisions. The Mac publisher can also read the dedicated login-keychain item `English Ladder B2 preservation` for account `nightly-producer`. Its secure value contains the bucket name, application key ID and application key as JSON fields `bucket`, `id` and `key`. If macOS requests permission, authorize the publisher's use of this one item through `/usr/bin/security`. Private files and B2 credentials stay off GitHub.

Finishing normal publication stages a private ZIP per distinct revision under `.daily-agent/archive-queue/YYYY-MM-DD/`. It contains the exact lesson sources, reviewed translations, image metadata, print packets, public pages and their dependencies, and saved production JSON, prompts and original artwork. Each ZIP has an internal SHA-256 manifest. A B2 receipt is written only after an authenticated download by file ID matches the local ZIP. Network or setup failures leave that revision queued for the existing producer's recovery opportunities. Run `.venv/bin/python story_archive_b2.py` for an immediate retry. The production builder checks both archive destinations before allowing a covered edition to expire.

To restore, download the ZIP identified by the B2 receipt, compare its SHA-256 with the receipt, and validate its member checksums with `story_archive.verify_private(path)` using the original revision filename. Archives of earlier dates can be inventoried separately in Git history.
