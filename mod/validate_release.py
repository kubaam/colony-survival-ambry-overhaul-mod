"""Check Ambry Colonists release ZIP integrity before publishing.

Usage: python mod/validate_release.py <release.zip>
       python mod/validate_release.py --self-test
Exit 0 = required files and CRC OK, 1 = missing files, 2 = invalid ZIP.
Scope: manifest JSON/DLL, local meshes, icons, animations, audio and texture folders; not game QA.
Ambry Colonists uses ./ references; other prefixes are rejected for these fields.
A missing manifest JSON makes its nested references unknown, not zero.
"""
import argparse
import io
import json
import posixpath
import stat
import sys
import unittest
import warnings
import zipfile

PREFIX = 'AmbryColonists/'


def safe_path(p):
    p = p.replace('\\', '/')
    if not p or any(x in ('', '.', '..') or ':' in x for x in p.split('/')):
        raise ValueError(f'Invalid archive path: {p!r}')
    return p


def index(z):
    files, entries = {}, {}
    for info in z.infolist():
        n = info.filename.replace('\\', '/')
        directory = n.endswith('/')
        safe_path(n.rstrip('/') if directory else n)
        if stat.S_IFMT(info.external_attr >> 16) == stat.S_IFLNK:
            raise ValueError(f'Symlink archive entry: {n!r}')
        if not n.startswith(PREFIX):
            continue
        p = n[len(PREFIX):]
        if not p:
            continue
        p = safe_path(p.rstrip('/') if directory else p)
        key = p.casefold()
        if key in entries:
            raise ValueError(f'Duplicate or case-colliding archive entries: {entries[key]!r}, {p!r}')
        entries[key] = p
        if not directory:
            files[p] = info
    folded_files = {k.casefold() for k in files}
    for p in files:
        parent = posixpath.dirname(p)
        while parent:
            if parent.casefold() in folded_files:
                raise ValueError(f'File used as directory: {parent!r}')
            parent = posixpath.dirname(parent)
    return files


def refs(obj, directory, source=''):
    if isinstance(obj, dict):
        for k, v in obj.items():
            file_key = k in ('mesh', 'icon', 'animation') or (source == 'audio/audioFiles.json' and k == 'path')
            folder_key = source == 'texturemapping.json' and k in ('folderAlbedo', 'folderHeight', 'folderNormal')
            if (file_key or folder_key) and isinstance(v, str):
                if not v.startswith('./'):
                    raise ValueError(f'Unsupported local reference in {source}: {k}={v!r}; expected ./')
                yield safe_path(posixpath.normpath(posixpath.join(directory, v))), folder_key
            else:
                yield from refs(v, directory, source)
    elif isinstance(obj, list):
        for v in obj:
            yield from refs(v, directory, source)


def gate(z):
    m = index(z)
    if 'modInfo.json' not in m:
        raise ValueError('Missing modInfo.json')
    d = json.loads(z.read(m['modInfo.json']))[0]
    required = {safe_path(d['dllpath'])}
    directories = set()
    missing_json = []
    for entry in d['jsonFiles']:
        p = safe_path(entry['relativePath'])
        required.add(p)
        if p in m:
            for path, is_folder in refs(json.loads(z.read(m[p])), posixpath.dirname(p), p):
                (directories if is_folder else required).add(path)
        else:
            missing_json.append(p)
    empty = sorted(p for p in required & m.keys() if m[p].file_size == 0)
    if empty:
        raise ValueError('Empty required files: ' + ', '.join(empty))
    missing = sorted(required - m.keys())
    for folder in sorted(directories):
        if not any(path.startswith(folder + '/') for path in m):
            missing.append(folder + '/')
    return len(required) + len(directories), missing, missing_json


def fixture(extra=(), ref='./icon.png', dll=b'x'):
    buffer = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(buffer, 'w') as z:
        warnings.simplefilter('ignore', UserWarning)
        z.writestr(PREFIX + 'modInfo.json', json.dumps([{'dllpath': 'a.dll', 'jsonFiles': [{'relativePath': 'blocks.json'}]}]))
        z.writestr(PREFIX + 'a.dll', dll)
        z.writestr(PREFIX + 'blocks.json', json.dumps({'icon': ref}))
        for path, data in extra:
            z.writestr(PREFIX + path, data)
    return zipfile.ZipFile(buffer)


class GateTests(unittest.TestCase):
    def test_exact(self):
        with fixture([('icon.png', b'x')]) as z:
            self.assertEqual(gate(z), (3, [], []))

    def test_missing(self):
        with fixture() as z:
            self.assertEqual(gate(z), (3, ['icon.png'], []))

    def test_empty_required_icon(self):
        with fixture([('icon.png', b'')]) as z:
            with self.assertRaisesRegex(ValueError, 'Empty required files: icon.png'):
                gate(z)

    def test_empty_required_dll(self):
        with fixture([('icon.png', b'x')], dll=b'') as z:
            with self.assertRaisesRegex(ValueError, 'Empty required files: a.dll'):
                gate(z)

    def test_optional_empty_file(self):
        with fixture([('icon.png', b'x'), ('optional.txt', b'')]) as z:
            self.assertEqual(gate(z), (3, [], []))

    def test_duplicate(self):
        with fixture([('icon.png', b'x'), ('icon.png', b'y')]) as z:
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                gate(z)

    def test_case_collision(self):
        with fixture([('icon.png', b'x'), ('ICON.PNG', b'y')]) as z:
            with self.assertRaisesRegex(ValueError, 'case-colliding'):
                gate(z)

    def test_directory_entry(self):
        with fixture([('icon.png/', b'')]) as z:
            self.assertEqual(gate(z), (3, ['icon.png'], []))

    def test_wrong_case(self):
        with fixture([('ICON.PNG', b'x')]) as z:
            self.assertEqual(gate(z), (3, ['icon.png'], []))

    def test_windows_separator_and_directory(self):
        with fixture([('images/', b''), ('images\\icon.png', b'x')], './images/icon.png') as z:
            self.assertEqual(gate(z), (3, [], []))

    def test_traversal(self):
        with fixture([('../icon.png', b'x')]) as z:
            with self.assertRaisesRegex(ValueError, 'Invalid archive path'):
                gate(z)

    def test_bare_reference_rejected(self):
        with fixture(ref='icon.png') as z:
            with self.assertRaisesRegex(ValueError, 'Unsupported local reference'):
                gate(z)

    def test_audio_animation_folders_and_missing_manifest(self):
        buffer = io.BytesIO()
        entries = ['npctypes.json', 'audio/audioFiles.json', 'texturemapping.json', 'missing.json']
        with zipfile.ZipFile(buffer, 'w') as z:
            z.writestr(PREFIX + 'modInfo.json', json.dumps([{'dllpath': 'a.dll', 'jsonFiles': [{'relativePath': p} for p in entries]}]))
            z.writestr(PREFIX + 'a.dll', b'x')
            z.writestr(PREFIX + 'npctypes.json', json.dumps([{'animation':'./an/walk.glb'}]))
            z.writestr(PREFIX + 'audio/audioFiles.json', json.dumps([{'path':'./sound.ogg'}]))
            z.writestr(PREFIX + 'texturemapping.json', json.dumps({'folderAlbedo':'./tex/albedo/','folderNormal':'./tex/normal/'}))
            z.writestr(PREFIX + 'tex/albedo/texture.png', b'x')
        with zipfile.ZipFile(buffer) as z:
            count, missing, unknown = gate(z)
            self.assertEqual(count, 9)
            self.assertEqual(set(missing), {'an/walk.glb','audio/sound.ogg','missing.json','tex/normal/'})
            self.assertEqual(unknown, ['missing.json'])

    def test_file_directory_conflict(self):
        with fixture([('images', b'x'), ('images/icon.png', b'x')], './images/icon.png') as z:
            with self.assertRaisesRegex(ValueError, 'File used as directory'):
                gate(z)

    def test_malformed_manifest(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as z:
            z.writestr(PREFIX + 'modInfo.json', '{broken')
        with zipfile.ZipFile(buffer) as z:
            with self.assertRaises(json.JSONDecodeError):
                gate(z)

    def test_absolute_entry(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as z:
            z.writestr('/absolute', b'x')
        with zipfile.ZipFile(buffer) as z:
            with self.assertRaisesRegex(ValueError, 'Invalid archive path'):
                gate(z)

    def test_symlink_entry(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as z:
            info = zipfile.ZipInfo(PREFIX + 'link')
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, 'outside.txt')
        with zipfile.ZipFile(buffer) as z:
            with self.assertRaisesRegex(ValueError, 'Symlink'):
                gate(z)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', nargs='?')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(GateTests)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if not args.archive:
        parser.error('Provide a release ZIP or --self-test')
    try:
        with zipfile.ZipFile(args.archive) as z:
            total, missing, unknown = gate(z)
            bad = z.testzip()
            if bad is not None:
                raise ValueError(f'CRC failure: {bad}')
    except (OSError, ValueError, KeyError, TypeError, IndexError, zipfile.BadZipFile) as exc:
        print(f'Invalid ZIP: {exc}', file=sys.stderr)
        return 2
    print(f'References {total}, missing {len(missing)}, CRC OK')
    for p in missing:
        print(p)
    if unknown:
        print('Nested references unknown because manifest JSON is missing: ' + ', '.join(unknown), file=sys.stderr)
    return int(bool(missing))


if __name__ == '__main__':
    sys.exit(main())
