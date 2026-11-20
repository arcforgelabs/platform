import unittest,json,hashlib,os
from pathlib import Path
class VendorRetention(unittest.TestCase):
 def test_retained_vendor_images_and_source_notes(self):
  root=Path(os.environ.get('EXPLAINER_TEST_ROOT',Path(__file__).resolve().parents[1]))
  expected=json.loads((Path(__file__).parent/'vendor-retention.json').read_text())
  index=json.loads((root/'assets/vendors/index.json').read_text())
  self.assertEqual(len(expected),83)
  for key,value in expected.items():
   entry=index['entries'][key]
   with self.subTest(vendor=key):
    self.assertEqual(entry['source'],value['source'])
    self.assertEqual(hashlib.sha256((root/'assets/vendors'/entry['file']).read_bytes()).hexdigest(),value['sha256'])
