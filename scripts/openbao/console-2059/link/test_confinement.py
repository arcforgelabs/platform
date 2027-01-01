import unittest
from confinement import FLAGS,verify
class Test(unittest.TestCase):
    def test_mounts(self):
        fields = ["Uid: 65532 65532 65532 65532","Gid: 65532 65532 65532 65532",
                  "NoNewPrivs: 1"]+[k+": 000000" for k in FLAGS]
        status = "\n".join(fields)
        mounts = ("1 2 0:44 / /inputs ro,nodev,nosuid,noexec - tmpfs tmpfs rw\n"
                  "2 3 0:45 / /private rw,nodev,nosuid,noexec - tmpfs tmpfs rw")
        def invoke(data=status,fs=mounts,swap="Filename Type"):
            verify(data,swap,fs,"/inputs","/private")
        invoke()
        for field in FLAGS:
            with self.assertRaises(ValueError):
                invoke(status.replace(field+": 000000",field+": 000001"))
        for fs in (mounts.replace("/inputs ro","/inputs rw"),mounts.replace("tmpfs","ext4"),
                   mounts+"\n3 4 0:46 / /inputs/sub rw - tmpfs tmpfs rw"):
            with self.assertRaises(ValueError): invoke(fs=fs)
        with self.assertRaises(ValueError): invoke(swap="Filename Type\n/dev/swap")
