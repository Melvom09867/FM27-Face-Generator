"""Nachbearbeitung: Gesicht finden, zentriert zuschneiden, optional freistellen, auf 250x250 skalieren."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

try:
    import cv2
except Exception:  # noqa: BLE001  – läuft auch ohne OpenCV (dann ohne Gesichtserkennung)
    cv2 = None

OUTPUT_SIZE = 250


@dataclass
class ProcessOptions:
    size: int = OUTPUT_SIZE
    zoom: float = 2.1           # Bildbreite = Gesichtsbreite * zoom (1.6 = eng/FM-Cut-out, 2.1 = mit Schultern)
    face_y: float = 0.5         # vertikale Position der Gesichtsmitte (0 = oben, 1 = unten)
    transparent: bool = False
    crop_bottom: float = 0.0    # Anteil unten abschneiden (z. B. Wasserzeichen)
    sharpen: bool = True


_cascade = None


def _get_cascade():
    global _cascade
    if _cascade is None:
        if cv2 is None or not hasattr(cv2, "CascadeClassifier"):
            _cascade = False
            return None
        path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        c = cv2.CascadeClassifier(str(path))
        _cascade = c if not c.empty() else False
    return _cascade or None


def detect_face(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Größtes Gesicht als (x, y, w, h) oder None."""
    cascade = _get_cascade()
    if cascade is None:
        return None
    gray = cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    gray = cv2.equalizeHist(gray)
    min_side = max(40, min(gray.shape) // 8)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(min_side, min_side))
    if len(faces) == 0:
        return None
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    return int(x), int(y), int(w), int(h)


def _border_color(arr: np.ndarray) -> np.ndarray:
    band = np.concatenate([arr[:4].reshape(-1, 3), arr[:, :4].reshape(-1, 3), arr[:, -4:].reshape(-1, 3)])
    return np.median(band, axis=0)


def remove_background(img: Image.Image, face: tuple[int, int, int, int] | None) -> Image.Image:
    """Stellt die Person frei. Ergebnis: RGBA.

    Bevorzugt das KI-Freistellmodell (segment.py); ohne Modell einfache Farb-Methode als Notlösung.
    """
    from . import segment
    mask = segment.person_mask(img)
    if mask is not None:
        rgb = np.asarray(img.convert("RGB"))
        alpha = np.asarray(mask).astype(np.float32) / 255.0
        if segment.mask_kind() != "isnet":
            # Nur für die grobe u2net-Maske (320 px). Bei IS-Net schnitten diese Regeln dunkle Haare und
            # dunkle Shirts heraus (1.8.8.1: weiße Haare/Löcher) – die IS-Net-Maske ist bereits sauber.
            alpha = _clean_alpha(img, alpha, face)
        alpha = _close_shirt(alpha, face)
        rgb, alpha = _decontaminate(rgb, alpha, face)
        out = Image.fromarray(defringe(rgb, alpha, _grey_rim(rgb, alpha, face)), "RGB").convert("RGBA")
        out.putalpha(Image.fromarray((alpha * 255).astype(np.uint8)))
        return out
    return _remove_background_simple(img, face)


def _local_background(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Hintergrundfarbe an jeder Stelle – auch hinter der Person (aus sicherem Hintergrund 'hineingewischt').
    Studio-Hintergründe haben Verläufe/Vignetten, deshalb lokal statt einer einzigen Farbe."""
    h, w = alpha.shape
    scale = 256 / max(h, w)
    small = cv2.resize(rgb, (max(8, int(w * scale)), max(8, int(h * scale))), interpolation=cv2.INTER_AREA)
    sure = cv2.resize((alpha < 0.03).astype(np.float32), (small.shape[1], small.shape[0]),
                      interpolation=cv2.INTER_AREA) > 0.99
    if sure.sum() < 50:
        return np.broadcast_to(np.median(rgb.reshape(-1, 3), axis=0), rgb.shape).astype(np.float32)
    acc = small.astype(np.float32) * sure[..., None]
    wsum = sure.astype(np.float32)
    k = 9
    for _ in range(6):  # in die Person hineinwachsen lassen
        num = cv2.blur(acc, (k, k))
        den = cv2.blur(wsum, (k, k))[..., None]
        filled = np.where(den > 1e-3, num / np.maximum(den, 1e-3), 0)
        acc = np.where(wsum[..., None] > 0, acc, filled * (den > 1e-3))
        wsum = np.maximum(wsum, (den[..., 0] > 1e-3).astype(np.float32))
        k = k * 2 - 1
    bg = np.where(wsum[..., None] > 0, acc / np.maximum(wsum[..., None], 1e-3), np.median(small.reshape(-1, 3), 0))
    return cv2.resize(bg.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)


def _decontaminate(rgb: np.ndarray, alpha: np.ndarray, face) -> tuple[np.ndarray, np.ndarray]:
    """Grauer Schimmer an halbdurchsichtigen Rändern (Haare, Ohren, Schultern): ein Randpixel ist eine Mischung
    aus Person und Hintergrund: I = a·F + (1−a)·B. Mit der bekannten Hintergrundfarbe B lässt sich die reine
    Personenfarbe F zurückrechnen – der Rand behält seine Form, verliert aber das Grau. Sehr schwache Ränder
    (fast nur Hintergrund) werden ausgeblendet statt als grauer Dunst stehen zu bleiben."""
    if cv2 is None:
        return rgb, alpha
    B = _local_background(rgb, alpha)
    I = rgb.astype(np.float32)
    a = alpha.astype(np.float32)
    # 1) deckende graue Reste am äußeren Rand: Farbe (fast) genau wie der Hintergrund an DIESER Stelle
    if face is not None:
        fx, fy, fw, fh = face
        lab_i = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
        lab_b = cv2.cvtColor(np.clip(B, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
        dloc = np.linalg.norm(lab_i - lab_b, axis=2)
        depth = cv2.distanceTransform((a > 0.5).astype(np.uint8), cv2.DIST_L2, 3)
        outer = (depth > 0) & (depth < fh * 0.2)   # Modell-Maske reicht teils weit über die Haare hinaus
        outer[min(a.shape[0], fy + int(fh * 1.05)):, :] = False   # nur Kopf (Haare, Ohren) – nie Hals/Trikot
        protect = _chin_zone(a.shape, face)
        ix, iy = int(fw * 0.12), int(fh * 0.1)
        protect[max(fy + iy, 0): fy + fh, max(fx + ix, 0): fx + fw - ix] = True   # Gesicht selbst nie
        # Farbe praktisch gleich dem Hintergrund an dieser Stelle -> Hintergrund (Strähnen weichen deutlich ab)
        bgness = np.clip((10.0 - dloc) / 5.0, 0.0, 1.0)
        bgness = np.where(outer & ~protect, bgness, 0.0)
        a = a * (1.0 - bgness)
    # schwache Ränder (a < ~0,25) sind fast reiner Hintergrund -> weg; dazwischen weich hochziehen
    a2 = np.clip((a - 0.12) / 0.8, 0.0, 1.0)
    a2 = np.where(a >= 0.92, a, a2)
    edge = (a2 > 0.0) & (a2 < 0.98)
    F = (I - (1.0 - a[..., None]) * B) / np.maximum(a[..., None], 0.25)
    F = np.clip(F, 0, 255)
    out = I.copy()
    out[edge] = F[edge]
    return out.astype(np.uint8), a2


def _close_shirt(alpha: np.ndarray, face) -> np.ndarray:
    """Kerben/Löcher im Trikot schließen: unterhalb der Schultern gehören durchsichtige Stellen, die nicht mit dem
    seitlichen Hintergrund (linker/rechter Bildrand) verbunden sind, zur Person (z. B. V-Kerbe vom unteren Rand)."""
    if face is None or cv2 is None:
        return alpha
    fx, fy, fw, fh = face
    h, w = alpha.shape
    top = fy + int(fh * 1.5)
    if top >= h - 4:
        return alpha
    holes = (alpha[top:] < 0.5).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(holes, connectivity=4)
    fill = np.zeros_like(holes, bool)
    for i in range(1, n):
        x, _y, cw, _ch, _a = stats[i]
        if x > 0 and x + cw < w:  # berührt weder linken noch rechten Rand -> Kerbe/Loch im Trikot
            fill |= labels == i
    if fill.any():
        alpha = alpha.copy()
        part = alpha[top:]
        part[fill] = 1.0
        alpha[top:] = cv2.GaussianBlur(part, (3, 3), 0) if fill.sum() > 50 else part
    return alpha


def _grey_rim(rgb: np.ndarray, alpha: np.ndarray, face) -> np.ndarray | None:
    """Äußerster Rand der Person, der noch Hintergrundfarbe trägt (grauer Schimmer an Haaren, Ohren, Hals,
    Schultern). Diese Pixel bekommen beim Entsäumen die Farbe der Person daneben – die Deckkraft bleibt, es
    entstehen also keine Lücken."""
    if cv2 is None:
        return None
    size = face[3] if face is not None else rgb.shape[0] // 2
    inside = (alpha > 0.5).astype(np.uint8)
    depth = cv2.distanceTransform(inside, cv2.DIST_L2, 3)
    band = (alpha > 0.0) & (depth <= max(2.0, size * 0.006))
    dist = _bg_distance(rgb, alpha < 0.03)
    return band & (dist < 16.0)


def defringe(rgb: np.ndarray, alpha: np.ndarray, force: np.ndarray | None = None) -> np.ndarray:
    """Entfernt den grauen Saum: halbtransparente Randpixel (Haarspitzen, Schultern) tragen noch die Farbe des
    alten Hintergrunds. Sie bekommen die Farbe der benachbarten Person (Haar/Haut). Auch unsichtbare Pixel werden
    so eingefärbt, damit beim Verkleinern kein Grau von außen in die Kante läuft."""
    if cv2 is None:
        return rgb
    keep = alpha > 0.92
    if force is not None:
        keep &= ~force  # grauer Rand: wie halbtransparent behandeln -> Personenfarbe von innen
    solid = keep.astype(np.float32)
    if solid.sum() < 100:
        return rgb
    src = rgb.astype(np.float32)
    fill = np.zeros_like(src)
    have = np.zeros(alpha.shape, np.float32)
    for k in (3, 7, 15, 31, 63, 127):  # von nah nach fern: nächstgelegene Personenfarbe
        w = cv2.GaussianBlur(solid, (k, k), 0)
        c = cv2.GaussianBlur(src * solid[..., None], (k, k), 0)
        new = (w > 1e-3) & (have == 0)
        fill[new] = c[new] / w[new, None]
        have[new] = 1
    fill[have == 0] = src[have == 0]
    out = np.where(keep[..., None], src, fill)
    return np.clip(out, 0, 255).astype(np.uint8)


def _bg_distance(rgb: np.ndarray, bg_sure: np.ndarray | None = None) -> np.ndarray:
    """Farbabstand (Lab) jedes Pixels zur Hintergrundfarbe.

    Die Hintergrundfarben werden aus sicherem Hintergrund gelernt (``bg_sure``, z. B. vom KI-Modell),
    sonst aus oberem Rand und oberen Seitenrändern.
    """
    h = rgb.shape[0]
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    if bg_sure is not None and bg_sure.sum() > 500:
        band = lab[bg_sure]
        if len(band) > 20000:
            band = band[np.random.default_rng(0).choice(len(band), 20000, replace=False)]
    else:
        side_h = int(h * 0.5)
        band = np.concatenate([lab[:6].reshape(-1, 3), lab[:side_h, :6].reshape(-1, 3), lab[:side_h, -6:].reshape(-1, 3)])
    _, _, centers = cv2.kmeans(band.astype(np.float32), 6, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0),
                               2, cv2.KMEANS_PP_CENTERS)
    return np.min(np.stack([np.linalg.norm(lab - c, axis=2) for c in centers]), axis=0)


def _smoothness(rgb: np.ndarray, face) -> np.ndarray:
    """1 = glatt wie Studio-Hintergrund, 0 = Struktur (Haarsträhnen, Hautporen, Stoff). Hintergrundreste sind
    glatt; helle Strähnen oder der Schatten unter dem Kinn haben zwar eine ähnliche Farbe, aber Struktur."""
    lum = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
    size = face[3] if face is not None else rgb.shape[0] // 2
    k = max(5, int(size * 0.025)) | 1
    mean = cv2.blur(lum, (k, k))
    std = np.sqrt(np.maximum(cv2.blur(lum * lum, (k, k)) - mean * mean, 0.0))
    return np.clip((6.0 - std) / 3.0, 0.0, 1.0)


def _chin_zone(shape, face) -> np.ndarray:
    """Kinn, Kiefer und Halsansatz: hier nie Hintergrund-Regeln anwenden (Schatten unter dem Kinn ist gräulich)."""
    fx, fy, fw, fh = face
    h, w = shape
    zone = np.zeros((h, w), bool)
    zone[max(0, fy + int(fh * 0.65)): min(h, fy + int(fh * 1.25)),
         max(0, fx + int(fw * 0.1)): min(w, fx + int(fw * 0.9))] = True
    return zone


def _clean_alpha(img: Image.Image, alpha: np.ndarray, face) -> np.ndarray:
    """Entfernt Hintergrundreste (z. B. zwischen Haaren oder am oberen Rand), die das Modell stehen lässt."""
    if cv2 is None:
        return alpha
    rgb = np.asarray(img.convert("RGB"))
    dist = _bg_distance(rgb)
    smooth = _smoothness(rgb, face)
    keep = np.clip((dist - 7.0) / 9.0, 0.0, 1.0)  # hintergrundfarbig -> 0, deutlich anders -> 1
    if face is not None:  # im Gesicht nie etwas wegnehmen
        fx, fy, fw, fh = face
        keep[max(fy, 0): fy + fh, max(fx, 0): fx + fw] = 1.0
    # Nur an unsicheren Stellen eingreifen: sicher erkannte Person (z. B. Glanzlichter im Haar) bleibt
    alpha = np.where(alpha >= 0.9, alpha, alpha * keep)
    # Neben Haaren und Ohren (oberhalb des Kinns, außerhalb des Gesichts) hält das Modell manchmal ganze Flecken
    # Hintergrund für "Person" – Pixel fast genau in Hintergrundfarbe dort immer entfernen. Unterhalb des Kinns
    # nicht (weißes Trikot kann dem Hintergrund ähneln).
    if face is not None:
        fx, fy, fw, fh = face
        h, w = alpha.shape
        region = np.zeros((h, w), bool)
        region[: min(h, fy + int(fh * 1.02)), :] = True
        mx, my = int(fw * 0.04), int(fh * 0.04)
        region[max(fy + my, 0): fy + fh - my, max(fx + mx, 0): fx + fw - mx] = False
        region &= ~_chin_zone((h, w), face)
        strict = np.clip((dist - 10.0) / 8.0, 0.0, 1.0)
        # nur glatte Flächen (echte Hintergrundreste) – helle Haarsträhnen haben Struktur und bleiben
        strict = np.maximum(strict, 1.0 - smooth)
        alpha = np.where(region, alpha * strict, alpha)
        # Hals/Kragen bis 0,7 Gesichtshöhe unter dem Kinn: nur Pixel fast exakt in Hintergrundfarbe
        # (ein weißes Trikot liegt deutlich weiter weg und bleibt)
        neck = np.zeros((h, w), bool)
        neck[min(h, fy + int(fh * 1.02)): min(h, fy + int(fh * 1.7)), :] = True
        neck &= ~_chin_zone((h, w), face)
        very = np.maximum(np.clip((dist - 5.0) / 5.0, 0.0, 1.0), 1.0 - smooth)
        alpha = np.where(neck, alpha * very, alpha)
        alpha = _unmix_edges(rgb, alpha, face, smooth)
    # kleine abgetrennte Inseln entfernen, Kanten leicht glätten
    binary = (alpha > 0.5).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
    if n > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        small = [i + 1 for i, a in enumerate(areas) if a < 0.02 * areas.max()]
        if small:
            alpha[np.isin(labels, small)] = 0.0
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    # Kante minimal enger: kaum sichtbare Reste am Rand (der helle Schimmer) verschwinden ganz
    return np.clip((alpha - 0.06) / 0.9, 0.0, 1.0)


def _fill_from(src: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Füllt jedes Pixel mit der Farbe der nächstgelegenen Pixel aus 'mask' (grob, schnell, mehrstufig)."""
    m = mask.astype(np.float32)
    out = np.zeros_like(src, dtype=np.float32)
    have = np.zeros(mask.shape, bool)
    for k in (5, 11, 23, 47, 95, 191):
        w = cv2.GaussianBlur(m, (k, k), 0)
        c = cv2.GaussianBlur(src * m[..., None], (k, k), 0)
        new = (w > 1e-3) & ~have
        out[new] = c[new] / w[new, None]
        have |= new
    if (~have).any():  # weit weg von allen Masken-Pixeln: deren Durchschnittsfarbe (nie die eigene Farbe!)
        out[~have] = src[mask].mean(axis=0) if mask.any() else src[~have]
    return out


def _unmix_edges(rgb: np.ndarray, alpha: np.ndarray, face, smooth: np.ndarray | None = None) -> np.ndarray:
    """Grauer Schimmer an Ohren/Wangen: Randpixel sind eine Mischung aus Person und Hintergrund. Im schmalen
    Streifen an der Kontur (oberhalb des Kinns) wird geschätzt, wie viel davon wirklich Person ist
    (Farbe zwischen Hintergrund B und Person F), und die Deckkraft darauf begrenzt."""
    if face is None or cv2 is None:
        return alpha
    fx, fy, fw, fh = face
    h, w = alpha.shape
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    k = max(3, int(fh * 0.02)) | 1
    fg = cv2.erode((alpha > 0.95).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    bg = alpha < 0.03
    if fg.sum() < 100 or bg.sum() < 100:
        return alpha
    F = _fill_from(lab, fg)
    B = _fill_from(lab, bg)
    # Streifen an der Kontur: höchstens ~6 % der Gesichtshöhe nach innen
    inside = (alpha > 0.5).astype(np.uint8)
    depth = cv2.distanceTransform(inside, cv2.DIST_L2, 3)
    band = (alpha > 0.0) & (depth <= max(3.0, fh * 0.08))
    region = np.zeros((h, w), bool)
    # nur Höhe Schläfe bis Kinn (Ohren, Wangen) – am Oberkopf wären helle Strähnen sonst "Mischfarbe"
    region[max(0, fy + int(fh * 0.12)): min(h, fy + int(fh * 1.3)), :] = True
    ix, iy = int(fw * 0.14), int(fh * 0.12)
    region[max(fy + iy, 0): fy + fh - iy, max(fx + ix, 0): fx + fw - ix] = False  # Gesicht selbst nie
    region &= ~_chin_zone((h, w), face)
    d = F - B
    dd = (d ** 2).sum(axis=2)
    valid = dd > 12.0 ** 2  # Person und Hintergrund müssen sich farblich unterscheiden
    est = np.clip(((lab - B) * d).sum(axis=2) / np.maximum(dd, 1e-3), 0.0, 1.0)
    est = np.clip((est - 0.08) / 0.92, 0.0, 1.0)
    use = band & region & valid
    alpha = np.where(use, np.minimum(alpha, est), alpha)
    # Eingeschlossene Hintergrund-Lücken (z. B. zwischen Haaransatz und Ohr): farblos und fast wie der
    # Hintergrund daneben -> weg. Haare (dunkel) und Haut (farbig) liegen weit davon entfernt.
    chroma = np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    near_bg = (np.sqrt(((lab - B) ** 2).sum(axis=2)) < 14) & (chroma < 10) & region
    if smooth is not None:
        near_bg &= smooth > 0.5  # Hintergrundlücken sind glatt, Haare nicht
    near_bg = near_bg.astype(np.uint8)
    # nur größere Flächen – kleine helle Punkte wie silberne Ohrstecker bleiben
    n, labels, stats, _ = cv2.connectedComponentsWithStats(near_bg)
    min_area = (fh * 0.05) ** 2
    big = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_area]
    if big:
        alpha = np.where(np.isin(labels, big), 0.0, alpha)
    return alpha.astype(np.float32)


def _remove_background_simple(img: Image.Image, face: tuple[int, int, int, int] | None) -> Image.Image:
    """Notlösung für einfarbige Hintergründe (ohne KI-Modell)."""
    rgb = np.asarray(img.convert("RGB"))
    h, w = rgb.shape[:2]
    if cv2 is None:
        return img.convert("RGBA")

    # Hintergrund-Modell: mehrere Farbcluster aus dem Bildrand (deckt Verläufe/Vignetten ab)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    side_h = int(h * 0.55)  # nur obere Seitenränder – unten sind oft schon die Schultern
    band = np.concatenate([lab[:6].reshape(-1, 3), lab[:side_h, :6].reshape(-1, 3),
                           lab[:side_h, -6:].reshape(-1, 3)])
    k = 6
    _, _, centers = cv2.kmeans(band, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0),
                               2, cv2.KMEANS_PP_CENTERS)
    dist = np.min(np.stack([np.linalg.norm(lab - c, axis=2) for c in centers]), axis=0)
    similar = (dist < 14).astype(np.uint8)

    # nur Bereiche, die mit dem Rand verbunden sind, gelten sicher als Hintergrund
    n, labels = cv2.connectedComponents(similar)
    edge_labels = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])))
    edge_labels.discard(0)
    sure_bg = np.isin(labels, list(edge_labels)) & (similar == 1)

    mask = np.full((h, w), cv2.GC_PR_FGD, np.uint8)
    mask[dist < 28] = cv2.GC_PR_BGD
    mask[sure_bg] = cv2.GC_BGD
    if face is not None:
        fx, fy, fw, fh = face
        mask[fy + fh // 6: fy + fh - fh // 8, fx + fw // 6: fx + fw - fw // 6] = cv2.GC_FGD
    try:
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(rgb, mask, None, bgd, fgd, 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        pass
    alpha = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)

    # größte zusammenhängende Fläche behalten, Löcher schließen, Kanten weich
    n, labels, stats, _ = cv2.connectedComponentsWithStats(alpha)
    if n > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        keep = [i + 1 for i, a in enumerate(areas) if a >= 0.15 * areas.max()]
        alpha = np.where(np.isin(labels, keep), 255, 0).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, kernel, iterations=2)
    alpha = cv2.GaussianBlur(alpha, (5, 5), 0)

    out = Image.fromarray(rgb).convert("RGBA")
    out.putalpha(Image.fromarray(alpha))
    return out


def crop_to_face(img: Image.Image, face: tuple[int, int, int, int] | None, opts: ProcessOptions) -> Image.Image:
    w, h = img.size
    if face is None:
        side = min(w, h)
        left, top = (w - side) // 2, max(0, (h - side) // 2 - int(side * 0.03))
        return img.crop((left, top, left + side, top + side))

    fx, fy, fw, fh = face
    side = int(round(max(fw, fh) * opts.zoom))
    cx = fx + fw / 2
    cy = fy + fh / 2
    transparent = img.mode == "RGBA"
    if transparent:
        # Freigestellt: seitlich darf transparent aufgefüllt werden -> Gesicht bleibt mittig.
        # Oben nicht (sonst wären angeschnittene Haare mit leerem Streifen darüber zu sehen),
        # unten nicht (sonst würde der Körper mitten im Bild abbrechen).
        side = max(32, min(side, h))
        left = int(round(cx - side / 2))
        top = min(max(int(round(cy - side * opts.face_y)), 0), h - side)
    else:
        side = max(32, min(side, w, h))  # nie größer als das Bild -> kein grauer Rand
        left = int(round(cx - side / 2))
        top = int(round(cy - side * opts.face_y))
        left = min(max(left, 0), w - side)
        top = min(max(top, 0), h - side)

    if img.mode == "RGBA":
        fill = (0, 0, 0, 0)
    else:
        fill = tuple(int(v) for v in _border_color(np.asarray(img.convert("RGB"))))
    canvas = Image.new(img.mode, (side, side), fill)
    canvas.paste(img.crop((max(left, 0), max(top, 0), min(left + side, w), min(top + side, h))),
                 (max(-left, 0), max(-top, 0)))
    return canvas


def process(img: Image.Image, opts: ProcessOptions) -> Image.Image:
    """Komplette Nachbearbeitung -> fertiges FM-Facepack-Bild."""
    img = img.convert("RGB")
    if opts.crop_bottom > 0:
        w, h = img.size
        img = img.crop((0, 0, w, h - int(h * opts.crop_bottom)))
    face = detect_face(img)
    if opts.transparent:
        img = remove_background(img, face)
    out = crop_to_face(img, face, opts)
    out = out.resize((opts.size, opts.size), Image.Resampling.LANCZOS)
    if opts.sharpen:
        if out.mode == "RGBA":
            # nur die Farben schärfen – geschärfte Transparenz erzeugt einen dunklen/grauen Rand
            a = out.getchannel("A")
            out = out.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
            out.putalpha(a)
        else:
            out = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
            out = ImageEnhance.Contrast(out).enhance(1.03)
    return out


def save_png(img: Image.Image, path: Path, info: dict[str, str] | None = None) -> Path:
    """Speichert als PNG; ``info`` wird als unsichtbarer Text-Block eingebettet (FM/FaceDrop ignorieren ihn)."""
    from PIL.PngImagePlugin import PngInfo
    path.parent.mkdir(parents=True, exist_ok=True)
    pnginfo = None
    if info:
        pnginfo = PngInfo()
        for key, value in info.items():
            pnginfo.add_itxt(key, value)
    img.save(path, format="PNG", optimize=True, pnginfo=pnginfo)
    return path
