#!/usr/bin/env python3
"""Verify the private catalogue size and provisioning task order."""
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
