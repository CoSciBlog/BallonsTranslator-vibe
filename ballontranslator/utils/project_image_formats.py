from __future__ import annotations

import os
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path

import cv2
from PIL import Image

from .io_utils import IMG_EXT, imread, imwrite
from .logger import logger as LOGGER


def _file_identity(path: Path) -> tuple[int, int, int, int]:
    info = os.stat(path, follow_symlinks=False)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _convert_image_group(
    variants: list[Path], backup_dir: Path, extension: str, quality: int, grayscale: bool,
) -> None:
    identities = {path: _file_identity(path) for path in variants}
    source = max(variants, key=lambda path: (
        identities[path][3], path.suffix == extension, path.name,
    ))
    destination = source.with_suffix(extension)
    if os.path.lexists(destination) and destination not in identities:
        raise FileExistsError(destination)

    # Validate the chosen source even when an existing preferred-format file wins.
    image = imread(
        source, cv2.IMREAD_GRAYSCALE if grayscale else cv2.IMREAD_COLOR,
        max_retry_limit=1,
    )
    if image is None:
        raise OSError(f'Unable to read image: {source}')

    with tempfile.TemporaryDirectory(prefix='.format_staging_', dir=source.parent) as staging:
        staged = Path(staging, destination.name)
        install = source.name != destination.name
        if install:
            source_extension = source.suffix.lower()
            if source_extension == extension or {source_extension, extension} <= {'.jpg', '.jpeg'}:
                shutil.copy2(source, staged)
            else:
                imwrite(str(staged), image, ext=extension, quality=quality)
                with Image.open(staged) as encoded:
                    encoded.verify()

        if any(_file_identity(path) != identity for path, identity in identities.items()):
            raise OSError(f'Images changed during conversion: {source}')

        backup_dir.mkdir(parents=True, exist_ok=True)
        moved = []
        try:
            for path in variants:
                if install or path != source:
                    backup = backup_dir / path.name
                    os.replace(path, backup)
                    moved.append((path, backup))
            if install:
                if os.path.lexists(destination):
                    raise FileExistsError(destination)
                os.replace(staged, destination)
        except Exception:
            for path, backup in reversed(moved):
                try:
                    if os.path.lexists(path):
                        raise FileExistsError(path)
                    os.replace(backup, path)
                except OSError:
                    LOGGER.exception('Could not restore %s. Backup retained at %s.', path, backup)
            raise


def migrate_generated_images(
    project_dir: str,
    formats: tuple[tuple[str, str, int, bool], ...],
) -> list[str]:
    """Match generated image folders to their configured formats on project open.

    Each tuple describes a folder, target extension, quality, and grayscale
    decoding flag. The latest variant wins, with ties preferring the target
    suffix. The project-local rollback backup is removed after a successful run.

    >>> with tempfile.TemporaryDirectory() as directory:
    ...     migrate_generated_images(directory, ((str(Path(directory, 'result')), '.webp', 88, False),))
    []
    """
    root = Path(project_dir).resolve()
    backup_dir = None
    failures = []
    for folder_path, extension, quality, grayscale in formats:
        folder = Path(folder_path)
        try:
            if not os.path.lexists(folder):
                continue
            if folder.is_symlink() or folder.resolve() != root / folder.name:
                raise OSError(f'Generated-image folder is a link: {folder}')
            variants_by_stem: dict[str, list[Path]] = defaultdict(list)
            with os.scandir(folder) as entries:
                for entry in entries:
                    path = Path(entry.path)
                    if (
                        not entry.name.startswith('.')
                        and path.suffix.lower() in IMG_EXT
                        and entry.is_file(follow_symlinks=False)
                    ):
                        variants_by_stem[os.path.normcase(path.stem)].append(path)
        except OSError as error:
            failures.append(f'{folder.name}: {error}')
            continue

        for stem, variants in variants_by_stem.items():
            if all(path.suffix == extension for path in variants):
                continue
            try:
                if backup_dir is None:
                    backup_dir = Path(tempfile.mkdtemp(prefix='.image_format_backup_', dir=root))
                _convert_image_group(variants, backup_dir / folder.name, extension, quality, grayscale)
            except Exception as error:
                failures.append(f'{folder.name}/{stem}: {error}')

    if backup_dir is not None:
        if not failures:
            try:
                # Only remove the directory allocated by this conversion.
                if backup_dir.resolve(strict=True) != backup_dir or backup_dir.parent != root:
                    raise OSError(f'Unexpected image format backup path: {backup_dir}')
                shutil.rmtree(backup_dir)
            except OSError as error:
                failures.append(f'{backup_dir.name}: {error}')
        if failures:
            LOGGER.warning('Project image format backup retained at %s.', backup_dir)
    return failures
