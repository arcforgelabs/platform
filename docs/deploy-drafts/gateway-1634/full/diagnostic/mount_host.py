"""One admitted diagnostic boot; a valid refusal is a diagnosis, never qualification."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'qualify')]
import admit
import boot_tcg
import codes
import mount_seed
import image
import job
from safeio import need

PARENT = '4cdb5b8020c8b0499f2378f548f4648ff54aa2fc'


def main():
    need(len(sys.argv) == 1, 'no arguments accepted')
    admit.hosted(diagnostic=True)
    run_id = os.environ['GITHUB_RUN_ID']
    need(re.fullmatch('[1-9][0-9]{0,19}', run_id), 'invalid run ID')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP'], prefix='admission-diagnostic-1634-') as tmp:
        verdict = job.boot_once(Path(tmp), mount_seed.build, codes.parse)
    print(json.dumps(dict(schema='guest-mount-1634-v1', scope='mount-check-only', parent=PARENT,
                          head=os.environ['GITHUB_SHA'], run_id=run_id, attempt=1,
                          image_sha256=boot_tcg.IMAGE_SHA, image_signer=image.IMAGE_SIGNER,
                          reason=verdict['reason']), sort_keys=True, separators=(',', ':')))
    return 0 if verdict['reason'] == 'mounts-match' else 1


if __name__ == '__main__':
    try:
        result = main()
    except Exception:
        sys.exit('Admission diagnostic refused: no verified receipt')
    sys.exit(result)
