"""Offline verifier entry. Derive the status digest BEFORE opening any candidate data."""
import json
import os
from pathlib import Path
import sys
import tempfile

import apt_pkg
import control_schema
import controls
import job
import signed
import verify

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'stage'))
import image
import keyrings
import original
import incoming


def status_from_image(work, input_dir, cloud, mark=lambda _: None, inspect=None):
    mark('image-signature')
    signed.verify_image(work, input_dir, job.IMAGE_SHA, cloud, signed.IMAGE_SIGNER)
    status = work/'original-status'
    # extract() rehashes the fresh input before qemu-img, checks both GPT copies and selects
    # the clean ext root without using ANY candidate offset, inode, status, lock or receipt.
    mark('image-extract')
    extraction = image.extract(work, input_dir/job.IMAGE_NAME, job.IMAGE_SHA, status, mark, inspect)
    return signed.digest(status), extraction


def run(work, input_dir, mark=lambda _: None):
    mark('keys')
    for ring in keyrings.PINS:
        keyrings.checked_bytes(keyrings.ROOT/ring, anchor=True)
    archive, cloud = map(Path, (keyrings.ARCHIVE, keyrings.CLOUD))
    mark('plan')
    apt_pkg.init_system()
    plan = verify.inputs.plan()
    signed.need(verify.plan_digest(plan) == verify.PLAN_SHA256 and plan['image_sha256'] == job.IMAGE_SHA, 'original pins changed')
    bundle = input_dir/'candidate.zip'
    observed = {}
    def inspect(part, status):
        mark('original-controls')
        try:
            signed.need(signed.digest(status)==controls.STATUS,'not the accepted original status')
            rows = controls.packages(bundle, plan)
            observed['rows'] = rows
            observed['original'] = original.collect(work, part, {v['name'] for v in rows.values()})
        except Exception as exc:
            mark('refused-' + control_schema.original_reason(exc))
            raise
    status_sha, extraction = status_from_image(work, input_dir, cloud, mark, inspect)
    mark('zip')
    bundle = input_dir/'candidate.zip'
    signed.need(bundle.stat().st_size == job.ZIP_SIZE, 'wrong fixed artifact size')
    verify.unpack(bundle, work, plan, job.ZIP_SHA)
    result = verify.review(work, plan, status_sha, archive, cloud, signed.IMAGE_SIGNER, mark)
    mark('incoming-controls')
    signed.need(result['lock_sha256']==controls.LOCK and result['locked_ubuntu_debs']==9,'wrong reviewed transaction')
    rows = observed['rows']
    scans = {name: incoming.inspect_deb(work,work/'ubuntu'/name) for name in rows}
    report = controls.assemble(rows, controls.installed(work/'original-status'), observed['original'], scans)
    return dict(result, control_inventory=report, stage_run=job.RUN, stage_commit=job.COMMIT, artifact_id=job.ARTIFACT,
                artifact_sha256=job.ZIP_SHA, artifact_bytes=job.ZIP_SIZE, independent_extraction=extraction)


if __name__ == '__main__':
    signed.need(os.geteuid() != 0, 'unprivileged audit required')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir='/work') as tmp:
        tempfile.tempdir = tmp
        # Print only derived, bounded fields on success (no URLs with tokens, guest bytes or raw tool output).
        def checkpoint(name):
            print('audit:' + name, flush=True)
        result = run(Path(tmp), Path('/input'), checkpoint)
    checkpoint('receipt')
    print(json.dumps(result, sort_keys=True))
