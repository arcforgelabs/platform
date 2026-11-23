#!/usr/bin/env python3
"""The team server layout plan: one known layout gives one action, all else refuses."""
import importlib.util
from pathlib import Path
import unittest
import yaml

ROLE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('team_layout_plan', ROLE / 'files/team-layout-plan.py')
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)

GIB = 1024 ** 3
DISK = 480 * GIB


def part(name, size, children=None, fstype=None, mount=None, label=None):
    return {'name': name, 'path': '/dev/' + name, 'size': size, 'type': 'part', 'fstype': fstype,
            'label': label, 'mountpoints': [mount], 'children': children or []}


def disk(name, children=None, size=DISK, fstype=None, label=None):
    return {'name': name, 'path': '/dev/' + name, 'size': size, 'type': 'disk', 'fstype': fstype,
            'label': label, 'mountpoints': [None], 'children': children or []}


def md_root(size):
    return {'name': 'md0', 'path': '/dev/md0', 'size': size, 'type': 'raid1', 'fstype': 'ext4',
            'label': None, 'mountpoints': ['/'], 'children': []}


def mirrored(root_size=DISK - GIB, extra=()):
    """Two disks, each with a boot part and a raid member; the array holds root."""
    disks = [disk(n, [part(n + '1', GIB, fstype='vfat'), part(n + '2', root_size, [md_root(root_size)], 'linux_raid_member')])
             for n in ('sda', 'sdb')]
    zram = {'name': 'zram0', 'path': '/dev/zram0', 'size': 0, 'type': 'disk', 'fstype': None, 'mountpoints': [None]}
    return {'blockdevices': disks + list(extra) + [zram]}


class Plan(unittest.TestCase):
    def test_existing_btrfs_mount_needs_nothing_and_another_filesystem_is_refused(self):
        self.assertEqual(layout.plan(mirrored(), 400 * GIB, 'btrfs')['action'], 'none')
        self.assertEqual(layout.plan(mirrored(), 400 * GIB, 'ext4')['action'], 'refuse')

    def test_two_empty_disks_of_one_size_get_btrfs_raid1(self):
        got = layout.plan(mirrored(extra=[disk('nvme1n1'), disk('nvme0n1')]), 400 * GIB, None)
        self.assertEqual((got['layout'], got['action']), ('spare-disks', 'make'))
        self.assertEqual(got['mkfs'], ['mkfs.btrfs', '--label', 'openclaw-worktrees', '--data', 'raid1',
                                       '--metadata', 'raid1', '/dev/nvme0n1', '/dev/nvme1n1'])
        self.assertEqual(got['fstab'], 'LABEL=openclaw-worktrees /srv/openclaw-worktrees btrfs noatime 0 0')
        self.assertNotIn('image', got)

    def test_a_disk_that_holds_anything_is_never_formatted(self):
        used = [disk('sdc'), disk('sdd', fstype='xfs')]
        parted = [disk('sdc'), disk('sdd', [part('sdd1', GIB)])]
        uneven = [disk('sdc'), disk('sdd', size=DISK * 2)]
        for extra in (used, parted, uneven, [disk('sdc')]):
            got = layout.plan(mirrored(extra=extra), 400 * GIB, None)
            self.assertEqual((got['layout'], got['action']), ('unknown', 'refuse'), got)
            self.assertNotIn('mkfs', got)

    def test_root_without_raid1_is_refused(self):
        plain = {'blockdevices': [disk('sda', [part('sda1', DISK - GIB, fstype='ext4', mount='/')]), disk('sdb')]}
        got = layout.plan(plain, 400 * GIB, None, image_gib=100)
        self.assertEqual((got['layout'], got['action']), ('not-mirrored', 'refuse'))

    def test_full_mirrored_root_needs_an_approved_size_and_keeps_the_root_reserve(self):
        self.assertEqual(layout.plan(mirrored(), 400 * GIB, None)['layout'], 'full-root')
        self.assertEqual(layout.plan(mirrored(), 400 * GIB, None)['action'], 'refuse')
        self.assertEqual(layout.plan(mirrored(), 400 * GIB, None, image_gib=8)['action'], 'refuse')
        self.assertEqual(layout.plan(mirrored(), 131 * GIB, None, image_gib=100)['action'], 'refuse')
        got = layout.plan(mirrored(), 132 * GIB, None, image_gib=100)
        self.assertEqual((got['layout'], got['action']), ('full-root', 'make'))
        self.assertEqual(got['image'], {'path': '/var/lib/openclaw-worktrees.img', 'bytes': 100 * GIB})
        self.assertEqual(got['mkfs'], ['mkfs.btrfs', '--label', 'openclaw-worktrees', '/var/lib/openclaw-worktrees.img.new'])
        self.assertEqual(got['fstab'], '/var/lib/openclaw-worktrees.img /srv/openclaw-worktrees btrfs loop,noatime 0 0')

    def test_the_catalogue_plan_gets_the_approved_image(self):
        # vbm-6c-32gb-amd: 2 x 960 GB NVMe; Vultr raid1 puts root on the whole disks.
        nvme = 960 * 10 ** 9
        host = mirrored(root_size=nvme - GIB)
        for d in host['blockdevices'][:2]:
            d['size'] = nvme
        approved = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())['openclaw_gateway_team_worktrees_image_gib']
        got = layout.plan(host, 850 * GIB, None, image_gib=approved)
        self.assertEqual((got['layout'], got['action']), ('full-root', 'make'))
        self.assertEqual(got['image']['bytes'], 400 * GIB)
        # A root that is already full refuses; nothing is made.
        self.assertEqual(layout.plan(host, 420 * GIB, None, image_gib=approved)['action'], 'refuse')

    def test_unpartitioned_space_on_the_root_disks_is_reported_not_used(self):
        got = layout.plan(mirrored(root_size=100 * GIB), 80 * GIB, None, image_gib=20)
        self.assertEqual((got['layout'], got['action']), ('spare-space', 'refuse'))

    def test_a_made_filesystem_is_mounted_and_never_made_again(self):
        made = [disk('sdc', fstype='btrfs', label='openclaw-worktrees'), disk('sdd', fstype='btrfs', label='openclaw-worktrees')]
        got = layout.plan(mirrored(extra=made), 400 * GIB, None)
        self.assertEqual((got['layout'], got['action']), ('made', 'mount'))
        self.assertNotIn('mkfs', got)
        got = layout.plan(mirrored(), 300 * GIB, None, image_gib=100, image_exists=True)
        self.assertEqual((got['action'], got['fstab']), ('mount', '/var/lib/openclaw-worktrees.img /srv/openclaw-worktrees btrfs loop,noatime 0 0'))
        self.assertNotIn('mkfs', got)

    def test_a_team_cloud_box_gets_btrfs_on_its_one_block_volume_only_with_the_flag(self):
        # tofu/modules/team-cloud: one root disk plus one empty Vultr block volume.
        cloud = {'blockdevices': [disk('vda', [part('vda1', 120 * GIB, fstype='ext4', mount='/')], size=120 * GIB),
                                  disk('vdb', size=40 * GIB)]}
        got = layout.plan(cloud, 100 * GIB, None, single_volume=True)
        self.assertEqual((got['layout'], got['action']), ('block-volume', 'make'))
        self.assertEqual(got['mkfs'], ['mkfs.btrfs', '--label', 'openclaw-worktrees', '/dev/vdb'])
        self.assertEqual(got['fstab'], 'LABEL=openclaw-worktrees /srv/openclaw-worktrees btrfs noatime 0 0')
        self.assertNotIn('image', got)
        self.assertEqual(layout.plan(cloud, 100 * GIB, None)['action'], 'refuse')
        # A volume that holds anything, or two volumes of other sizes, is never formatted.
        used = {'blockdevices': cloud['blockdevices'][:1] + [disk('vdb', size=40 * GIB, fstype='ext4')]}
        self.assertEqual(layout.plan(used, 100 * GIB, None, single_volume=True)['action'], 'refuse')
        # Made once, it is mounted on the next run and never made again.
        made = {'blockdevices': cloud['blockdevices'][:1] + [disk('vdb', size=40 * GIB, fstype='btrfs', label='openclaw-worktrees')]}
        self.assertEqual(layout.plan(made, 100 * GIB, None, single_volume=True)['action'], 'mount')

    def test_no_root_disk_is_refused(self):
        self.assertEqual(layout.plan({'blockdevices': []}, 0, None, image_gib=100)['action'], 'refuse')


class Tasks(unittest.TestCase):
    def test_the_step_runs_only_for_a_catalogue_team_server_and_before_the_storage_check(self):
        preflight = yaml.safe_load((ROLE / 'tasks/preflight.yml').read_text())
        files = [task['ansible.builtin.import_tasks'] for task in preflight]
        self.assertLess(files.index('team-disks.yml'), files.index('team-layout.yml'))
        self.assertLess(files.index('team-layout.yml'), files.index('team-storage.yml'))
        step = next(task for task in preflight if task['ansible.builtin.import_tasks'] == 'team-layout.yml')
        self.assertEqual(step['when'], "(openclaw_gateway_customer | default({})).build | default('standard') in ['team-server', 'team-cloud']")
        plan_cmd = yaml.safe_load((ROLE / 'tasks/team-layout.yml').read_text())[0]['ansible.builtin.script']['cmd']
        self.assertIn("' --single-volume' if (openclaw_gateway_customer | default({})).build | default('standard') == 'team-cloud' else ''", plan_cmd)
        self.assertEqual(yaml.safe_load((ROLE / 'defaults/main.yml').read_text())['openclaw_gateway_team_worktrees_image_gib'], 400)

    def test_a_refusal_stops_before_any_change_and_mkfs_has_no_force(self):
        tasks = yaml.safe_load((ROLE / 'tasks/team-layout.yml').read_text())
        names = [task['name'] for task in tasks]
        self.assertEqual(names[:3], ['Plan the team worktree filesystem', 'Show the team worktree plan',
                                     'Refuse a disk layout with no reviewed step'])
        self.assertEqual(len(tasks), 7)
        self.assertEqual(tasks[3]['when'], "team_layout.action in ['make', 'mount']")
        text = (ROLE / 'tasks/team-layout.yml').read_text() + (ROLE / 'files/team-layout-plan.py').read_text()
        for word in ("'--force'", "'-f'", 'wipefs', 'sgdisk', 'parted'):
            self.assertNotIn(word, text)

    def test_root_gets_noatime_at_boot_and_now_as_the_storage_check_needs(self):
        # #1459: the storage check refused c235hc; nobody runs a command on a customer box.
        import re
        tasks = yaml.safe_load((ROLE / 'tasks/team-layout.yml').read_text())
        fstab, remount = tasks[5]['ansible.builtin.replace'], tasks[6]
        self.assertEqual(fstab['path'], '/etc/fstab')
        rx = re.compile(fstab['regexp'], re.M)
        def edit(line):
            return rx.sub(fstab['replace'], line)
        self.assertEqual(edit('UUID=a / ext4 errors=remount-ro 0 1'), 'UUID=a / ext4 errors=remount-ro,noatime 0 1')
        self.assertEqual(edit('/dev/md2\t/\text4\tdefaults\t0\t1'), '/dev/md2\t/\text4\tdefaults,noatime\t0\t1')
        for same in ('UUID=a / ext4 defaults,noatime 0 1', 'UUID=a /boot ext4 defaults 0 2',
                     'UUID=a /srv/openclaw-worktrees btrfs loop 0 0'):
            self.assertEqual(edit(same), same)
        self.assertEqual(remount['ansible.builtin.command']['argv'], ['mount', '-o', 'remount,noatime', '/'])
        self.assertIn("'noatime' not in", remount['when'])
        storage = (ROLE / 'tasks/team-storage.yml').read_text()
        self.assertIn("'noatime' in root_fs.options.split(',')", storage)


if __name__ == '__main__':
    unittest.main()
