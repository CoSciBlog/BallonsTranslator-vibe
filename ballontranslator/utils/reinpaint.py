from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional, Sequence

import cv2
import numpy as np

if TYPE_CHECKING:
    from ballontranslator.modules.inpaint.base import InpainterBase
    from ballontranslator.modules.textdetector.base import TextDetectorBase
    from .proj_imgtrans import ProjImgTrans


def expand_inpaint_mask(mask: np.ndarray, dilate: int) -> np.ndarray:
    """Apply the rectangle tool's elliptical dilation at page resolution."""
    if type(dilate) is not int or not 0 <= dilate <= 100:
        raise ValueError('Mask expansion must be an integer from 0 to 100.')
    if not dilate:
        return mask
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1),
    )
    return cv2.dilate(mask, kernel)


def normalize_inpaint_mask(
    mask: Optional[np.ndarray], shape: Sequence[int], dilate: int = 0,
) -> Optional[np.ndarray]:
    """Normalize a saved/detected mask and optionally grow it by a pixel radius.

    >>> normalize_inpaint_mask(np.ones((1, 1), np.uint8), (2, 3)).shape
    (2, 3)
    """
    if mask is None:
        return None
    if mask.ndim == 3:
        mask = mask[..., 0]
    mask = (mask > 0).astype(np.uint8) * 255
    height, width = shape[:2]
    if mask.shape != (height, width):
        mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)
    return expand_inpaint_mask(mask, dilate)


def _mask_inpaint_regions(
    mask: np.ndarray,
) -> list[tuple[tuple[int, int, int, int], np.ndarray]]:
    """Build local context crops while keeping nearby glyphs together.

    The saved mask remains unchanged. A temporary dilation is used only to
    group neighbouring character strokes, after which each group receives
    enough surrounding artwork for reconstruction. Group masks stay isolated
    even when their context crops overlap; otherwise a chain of overlaps can
    accidentally turn many local groups back into a near-full-page request.

    >>> mask = np.zeros((100, 200), np.uint8)
    >>> mask[10:20, 10:20] = mask[70:80, 170:180] = 255
    >>> len(_mask_inpaint_regions(mask))
    2
    """

    height, width = mask.shape[:2]
    join_radius = max(8, min(32, round(min(height, width) * 0.02)))
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (2 * join_radius + 1, 2 * join_radius + 1),
    )
    grouped_mask = cv2.dilate((mask > 0).astype(np.uint8), kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        grouped_mask, connectivity=8,
    )
    regions: list[tuple[tuple[int, int, int, int], np.ndarray]] = []
    for label in range(1, count):
        x, y, group_width, group_height, _ = stats[label]
        context = max(24, min(256, round(max(group_width, group_height) * 0.5)))
        bounds = (
            max(0, int(x) - context),
            max(0, int(y) - context),
            min(width, int(x + group_width) + context),
            min(height, int(y + group_height) + context),
        )
        x1, y1, x2, y2 = bounds
        region_mask = mask[y1:y2, x1:x2].copy()
        # Context may overlap another group, but inference ownership may not.
        region_mask[labels[y1:y2, x1:x2] != label] = 0
        regions.append((bounds, region_mask))
    return sorted(regions, key=lambda region: (region[0][1], region[0][0]))


def _inpaint_complete_mask(
    inpainter: InpainterBase,
    image: np.ndarray,
    mask: np.ndarray,
    stop_requested: Optional[Callable[[], bool]],
    *,
    mask_repaired: bool = False,
    full_page_radius: Optional[int] = None,
) -> Optional[np.ndarray]:
    """Apply the prepared mask with either whole-page or local context."""

    prepare_mask = getattr(inpainter, 'prepare_inpaint_mask', None)
    dilate_mask = getattr(inpainter, 'dilate_inpaint_mask', None)
    if full_page_radius is not None:
        mask = expand_inpaint_mask(mask, full_page_radius)
    if mask_repaired and callable(dilate_mask):
        effective_mask = dilate_mask(mask)
    else:
        effective_mask = prepare_mask(mask) if callable(prepare_mask) else mask
    inpainted = image.copy()
    if full_page_radius is not None:
        height, width = mask.shape
        regions = [((0, 0, width, height), effective_mask)]
    else:
        regions = _mask_inpaint_regions(effective_mask)
    for (x1, y1, x2, y2), crop_mask in regions:
        if stop_requested is not None and stop_requested():
            return None
        crop = inpainted[y1:y2, x1:x2]
        kwargs = {'mask_prepared': True} if callable(prepare_mask) else {}
        repaired = inpainter.inpaint(crop.copy(), crop_mask.copy(), None, **kwargs)
        if repaired.shape != crop.shape:
            raise ValueError(
                'Inpainter returned an image with a different shape for a mask crop.'
            )
        selected = crop_mask > 0
        crop[selected] = repaired[selected]
    return inpainted


def reinpaint_project_page(
    project: Optional[ProjImgTrans],
    inpainter: Optional[InpainterBase],
    page_name: str,
    *,
    allow_maskless: bool = False,
    full_page: bool = False,
    dilate: int = 0,
    textdetector: Optional[TextDetectorBase] = None,
    stop_requested: Optional[Callable[[], bool]] = None,
) -> bool:
    """Re-run the selected inpainter over the complete saved page mask.

    Full-page touch-up uses the saved background if available and expands
    the working mask temporarily. Local rebuilding starts from the original
    and retains its historical behavior of saving expanded and repaired masks.
    Optional residual detection repairs the fresh result once more and adds
    missed text to the saved mask, preserving OCR and translations.
    ``False`` means there was no reusable input or cancellation was requested.

    >>> reinpaint_project_page(None, None, '001.png')
    False
    """

    if project is None or inpainter is None or page_name not in project.pages:
        return False
    if stop_requested is not None and stop_requested():
        return False

    saved_mask = project.load_mask_by_imgname(page_name)
    blocks = project.pages.get(page_name, [])
    if saved_mask is None and not (allow_maskless and blocks):
        return False

    source_image = None
    if full_page and saved_mask is not None:
        source_image = project.load_inpainted_by_imgname(page_name)
    if source_image is None:
        source_image = project.read_img(page_name)
    saved_radius = 0 if full_page else dilate
    full_page_radius = dilate if full_page else None
    mask = normalize_inpaint_mask(saved_mask, source_image.shape, saved_radius)
    # Local rebuilds persist stable repairs. A touch-up keeps its working
    # dilation and the model's mask preparation out of the reusable mask.
    repair_mask = None if full_page else getattr(inpainter, 'repair_inpaint_mask', None)
    if mask is not None and np.any(mask):
        if callable(repair_mask):
            mask = repair_mask(mask)
        inpainted = _inpaint_complete_mask(
            inpainter,
            source_image,
            mask,
            stop_requested,
            mask_repaired=callable(repair_mask),
            full_page_radius=full_page_radius,
        )
        if inpainted is None:
            return False
    elif allow_maskless and blocks:
        inpainted = inpainter.inpaint(source_image, None, blocks)
    else:
        return False
    if stop_requested is not None and stop_requested():
        return False
    if textdetector is not None:
        residual, _ = textdetector.detect(inpainted, project)
        if stop_requested is not None and stop_requested():
            return False
        residual = normalize_inpaint_mask(residual, source_image.shape, saved_radius)
        if residual is not None and np.any(residual):
            if callable(repair_mask):
                residual = repair_mask(residual)
            mask = residual if mask is None else cv2.bitwise_or(mask, residual)
            # Repair the fresh result so text inside the original mask can
            # improve too, rather than repeating identical inference on source.
            # Keep the complete residual mask, including pixels outside OCR crops.
            repaired = _inpaint_complete_mask(
                inpainter,
                inpainted,
                residual,
                stop_requested,
                mask_repaired=callable(repair_mask),
                full_page_radius=full_page_radius,
            )
            if repaired is None:
                return False
            inpainted = repaired
    if stop_requested is not None and stop_requested():
        return False
    project.save_inpainted(page_name, inpainted)
    if mask is not None and not np.array_equal(mask, saved_mask):
        project.save_mask(page_name, mask)
    if page_name == getattr(project, 'current_img', None):
        project.inpainted_array = inpainted
        if mask is not None:
            project.mask_array = mask
    return True
